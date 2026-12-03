"""One crash-recoverable SQLite budget for all batch conditions.

The database is authoritative. The JSONL ledger and summary are atomically
exported views. No API credentials or prompt contents are logged.
"""
import asyncio
import hashlib
import json
import os
import sqlite3
from pathlib import Path

from batch_common import now, read, sha, write, write_text

class BudgetStop(RuntimeError): pass

class SharedBudget:
    def __init__(self, run, client=None):
        self.run = Path(run).resolve(); self.policy = read(self.run / "api_budget_policy.json")
        self.client = client; self.phase = "index"; self.owner = None
        self.sem = asyncio.Semaphore(self.policy["concurrent"])
        self.db = sqlite3.connect(self.run / "api_usage.sqlite", timeout=60, isolation_level=None)
        self.db.execute("PRAGMA journal_mode=WAL"); self.db.execute("PRAGMA synchronous=FULL")
        self.db.execute("CREATE TABLE IF NOT EXISTS meta (key TEXT PRIMARY KEY, value TEXT NOT NULL)")
        self.db.execute("CREATE TABLE IF NOT EXISTS attempts (id INTEGER PRIMARY KEY AUTOINCREMENT, prompt_hash TEXT NOT NULL, stage TEXT NOT NULL, owner TEXT, model TEXT NOT NULL, status TEXT NOT NULL, reserved_tokens INTEGER NOT NULL, charged_tokens INTEGER, usage_json TEXT, response_model TEXT, error_type TEXT, http_status INTEGER, retry_number INTEGER NOT NULL, created_at TEXT NOT NULL, settled_at TEXT)")
        self.db.execute("CREATE TABLE IF NOT EXISTS cache (prompt_hash TEXT PRIMARY KEY, response_text TEXT NOT NULL, response_model TEXT NOT NULL, attempt_id INTEGER NOT NULL)")
        self.db.execute("CREATE TABLE IF NOT EXISTS events (id INTEGER PRIMARY KEY AUTOINCREMENT, event_json TEXT NOT NULL)")
        self._begin()
        existing = self.db.execute("SELECT value FROM meta WHERE key='policy_sha256'").fetchone()
        digest = sha(self.run / "api_budget_policy.json")
        if existing and existing[0] != digest:
            self.db.execute("ROLLBACK"); raise BudgetStop("Frozen run-level policy changed")
        if not existing: self.db.execute("INSERT INTO meta VALUES ('policy_sha256',?)", (digest,))
        self.db.execute("COMMIT")
        self.recover_inflight()
        self.export()

    def _begin(self): self.db.execute("BEGIN IMMEDIATE")
    def _event(self, payload):
        self.db.execute("INSERT INTO events(event_json) VALUES (?)", (json.dumps(payload, ensure_ascii=False, sort_keys=True),))

    def _usage(self):
        row = self.db.execute("SELECT count(*), coalesce(sum(CASE WHEN status='in_flight' THEN reserved_tokens ELSE charged_tokens END),0), coalesce(sum(CASE WHEN stage IN ('entity_summary','relationship_summary') THEN 1 ELSE 0 END),0), coalesce(sum(CASE WHEN status='in_flight' THEN 1 ELSE 0 END),0), coalesce(sum(CASE WHEN status='completed' THEN 1 ELSE 0 END),0), coalesce(sum(CASE WHEN status NOT IN ('completed','in_flight') THEN 1 ELSE 0 END),0) FROM attempts").fetchone()
        return dict(zip(("attempts", "charged_plus_reserved_tokens", "summary_attempts", "in_flight", "completed", "failed_or_unknown"), row))

    def recover_inflight(self):
        self._begin()
        pending = self.db.execute("SELECT id,prompt_hash,reserved_tokens FROM attempts WHERE status='in_flight'").fetchall()
        for ident, digest, reserved in pending:
            self.db.execute("UPDATE attempts SET status='interrupted_unknown',charged_tokens=?,error_type='InterruptedUnknownUsage',settled_at=? WHERE id=?", (reserved, now(), ident))
            self._event({"event": "recovered_unknown", "attempt_id": ident, "prompt_hash": digest,
                         "charged_tokens": reserved, "at": now()})
        self.db.execute("COMMIT")

    def summary(self):
        used = self._usage()
        halted = self.db.execute("SELECT value FROM meta WHERE key='halted_reason'").fetchone()
        return {"at": now(), **used,
            "remaining_attempts": self.policy["attempts"] - used["attempts"],
            "remaining_tokens": self.policy["tokens"] - used["charged_plus_reserved_tokens"],
            "remaining_summaries": self.policy["summaries"] - used["summary_attempts"],
            "policy_sha256": sha(self.run / "api_budget_policy.json"),
            "halted_reason": halted[0] if halted else None,
            "authoritative_db": str(self.run / "api_usage.sqlite")}

    def export(self):
        events = [json.loads(row[0]) for row in self.db.execute("SELECT event_json FROM events ORDER BY id")]
        write_text(self.run / "api_usage_ledger.jsonl", "".join(json.dumps(x, ensure_ascii=False) + "\n" for x in events))
        write(self.run / "api_usage_summary.json", self.summary())

    def _audited_local_init_retry(self, prior, prompt_hash):
        """Permit one exact replay only for a verified pre-network SDK failure."""
        audit = self.run / "local_sdk_retry_authorization.json"
        if not audit.exists(): return False
        try:
            record = read(audit)
            log = (self.run / record["log"]).resolve()
            return (prior[0] == record["attempt_id"] and prior[2] == "OpenAIError"
                    and prior[3] is None and record["prompt_hash"] == prompt_hash
                    and log.is_relative_to(self.run) and sha(log) == record["log_sha256"]
                    and "API SDK initialization failed" in log.read_text())
        except (KeyError, OSError, ValueError, TypeError):
            return False

    def _audited_corrected_credential_retry(self, prior, prompt_hash):
        """One 401 replay after a verified switch to the run's intended key."""
        audit = self.run / "credential_retry_authorization.json"
        if not audit.exists(): return False
        try:
            record = read(audit)
            log = (self.run / record["log"]).resolve()
            key = os.environ.get("OPENAI_API_KEY", "")
            return (prior[0] == record["attempt_id"] and prior[2] == "AuthenticationError"
                    and prior[3] == 401 and record["prompt_hash"] == prompt_hash
                    and bool(key) and hashlib.sha256(key.encode()).hexdigest() == record["expected_key_sha256"]
                    and log.is_relative_to(self.run) and sha(log) == record["log_sha256"]
                    and "AuthenticationError" in log.read_text())
        except (KeyError, OSError, ValueError, TypeError):
            return False

    def _reserve(self, prompt_hash, stage, bound, retry_number):
        self._begin()
        halted = self.db.execute("SELECT value FROM meta WHERE key='halted_reason'").fetchone()
        if halted:
            self.db.execute("ROLLBACK"); raise BudgetStop("Run-level API halted: " + halted[0])
        cached = self.db.execute("SELECT response_text,response_model FROM cache WHERE prompt_hash=?", (prompt_hash,)).fetchone()
        if cached:
            self._event({"event": "cache_hit", "prompt_hash": prompt_hash, "owner": self.owner,
                "stage": stage, "at": now(), "network_call": False})
            self.db.execute("COMMIT"); self.export(); return None, cached[0]
        prior = self.db.execute("SELECT id,status,error_type,http_status FROM attempts WHERE prompt_hash=? ORDER BY id", (prompt_hash,)).fetchall()
        if len(prior) >= self.policy["max_transient_attempts_per_payload"]:
            self.db.execute("ROLLBACK"); raise BudgetStop("Exact payload retry limit exhausted across run")
        if prior and prior[-1][1] == "failed" and prior[-1][3] not in self.policy["transient_http_statuses"]:
            if not (self._audited_local_init_retry(prior[-1], prompt_hash)
                    or self._audited_corrected_credential_retry(prior[-1], prompt_hash)):
                self.db.execute("ROLLBACK"); raise BudgetStop("Prior nontransient failure forbids exact payload replay")
            self._event({"event": "audited_exact_retry", "prior_attempt_id": prior[-1][0],
                         "prompt_hash": prompt_hash, "at": now(), "network_call": False})
        usage = self._usage()
        if usage["attempts"] + 1 > self.policy["attempts"] or usage["charged_plus_reserved_tokens"] + bound > self.policy["tokens"]:
            self.db.execute("ROLLBACK"); raise BudgetStop("Run-level request/token budget exhausted before request")
        if stage in ("entity_summary", "relationship_summary") and usage["summary_attempts"] + 1 > self.policy["summaries"]:
            self.db.execute("ROLLBACK"); raise BudgetStop("Run-level summary budget exhausted before request")
        cursor = self.db.execute("INSERT INTO attempts(prompt_hash,stage,owner,model,status,reserved_tokens,retry_number,created_at) VALUES (?,?,?,?,?,?,?,?)",
            (prompt_hash, stage, json.dumps(self.owner, ensure_ascii=False), self.policy["model"], "in_flight", bound, len(prior)+1, now()))
        ident = cursor.lastrowid
        self._event({"event": "reserved", "attempt_id": ident, "prompt_hash": prompt_hash,
            "owner": self.owner, "stage": stage, "model": self.policy["model"],
            "reserved_tokens": bound, "retry_number": len(prior)+1, "network_call": True, "at": now()})
        self.db.execute("COMMIT"); self.export(); return ident, None

    def _settle(self, ident, status, charged, usage, response_model, error_type, http_status, text=None):
        self._begin()
        record = self.db.execute("SELECT prompt_hash,stage,reserved_tokens FROM attempts WHERE id=? AND status='in_flight'", (ident,)).fetchone()
        if not record: self.db.execute("ROLLBACK"); raise BudgetStop("Reservation lost before settlement")
        digest, stage, reserved = record
        if charged > reserved: status = "failed"; error_type = "UsageExceedsConservativeReservation"
        self.db.execute("UPDATE attempts SET status=?,charged_tokens=?,usage_json=?,response_model=?,error_type=?,http_status=?,settled_at=? WHERE id=?",
            (status, charged, json.dumps(usage) if usage else None, response_model, error_type, http_status, now(), ident))
        if error_type in {"ModelIdentityOrResponseInvalid", "UsageExceedsConservativeReservation"}:
            self.db.execute("INSERT OR REPLACE INTO meta VALUES ('halted_reason',?)", (error_type,))
        if status == "completed" and text is not None:
            self.db.execute("INSERT OR REPLACE INTO cache VALUES (?,?,?,?)", (digest, text, response_model, ident))
        self._event({"event": "settled", "attempt_id": ident, "prompt_hash": digest, "stage": stage,
            "status": status, "charged_tokens": charged, "actual_usage": usage,
            "response_model": response_model, "error_type": error_type, "http_status": http_status, "at": now()})
        self.db.execute("COMMIT"); self.export()
        if error_type == "UsageExceedsConservativeReservation": raise BudgetStop(error_type)

    async def __call__(self, prompt, system_prompt=None, history_messages=None, **kwargs):
        stage = kwargs.pop("_audit_stage", "other")
        if stage == "extract": stage = "gleaning" if history_messages else "extraction"
        if self.phase == "query" and stage != "query_keywords": raise BudgetStop("Answer-generation LLM call forbidden")
        if stage not in {"extraction", "gleaning", "entity_summary", "relationship_summary", "query_keywords"}:
            raise BudgetStop("Unexpected LLM stage: " + stage)
        messages = ([{"role": "system", "content": system_prompt}] if system_prompt else []) + list(history_messages or []) + [{"role": "user", "content": prompt}]
        maxout = min(int(kwargs.get("max_tokens") or self.policy["max_output_tokens"]), self.policy["max_output_tokens"])
        payload = {"model": self.policy["model"], "messages": messages, "temperature": 0, "seed": 42, "max_tokens": maxout}
        if kwargs.get("response_format"): payload["response_format"] = kwargs["response_format"]
        encoded = json.dumps(payload, ensure_ascii=False, sort_keys=True).encode("utf-8")
        digest = hashlib.sha256(encoded).hexdigest()
        bound = len(json.dumps(messages, ensure_ascii=False).encode("utf-8")) + 1024 + maxout
        async with self.sem:
            for attempt in range(1, self.policy["max_transient_attempts_per_payload"] + 1):
                ident, cached = self._reserve(digest, stage, bound, attempt)
                if cached is not None: return cached
                if self.client is None:
                    try:
                        from openai import AsyncOpenAI
                        self.client = AsyncOpenAI(max_retries=0, timeout=120)
                    except Exception as exc:
                        self._settle(ident, "failed", bound, None, None, type(exc).__name__, None)
                        raise BudgetStop("API SDK initialization failed") from None
                try:
                    response = await self.client.chat.completions.create(**payload)
                    use = response.usage.model_dump() if response.usage else None
                    reliable = bool(use and all(isinstance(use.get(k), int) and use[k] >= 0 for k in ("prompt_tokens", "completion_tokens", "total_tokens")) and use["prompt_tokens"] + use["completion_tokens"] == use["total_tokens"])
                    charged = use["total_tokens"] if reliable else bound
                    model = response.model; content = response.choices[0].message.content
                    valid = model == self.policy["expected_response_model"] and bool(content) and response.choices[0].finish_reason == "stop"
                    self._settle(ident, "completed" if valid else "failed", charged, use, model,
                                 None if valid else "ModelIdentityOrResponseInvalid", None, content if valid else None)
                    if not valid: raise BudgetStop("Model identity or response invalid; no automatic switch")
                    return content
                except BudgetStop: raise
                except BaseException as exc:
                    code = getattr(exc, "status_code", None)
                    self._settle(ident, "failed", bound, None, None, type(exc).__name__, code)
                    if code not in self.policy["transient_http_statuses"] or attempt >= self.policy["max_transient_attempts_per_payload"]:
                        raise BudgetStop("API request failed: " + type(exc).__name__) from None
                    await asyncio.sleep(min(10 * (2 ** (attempt - 1)), 60))
        raise BudgetStop("No valid response")

    async def close(self):
        if self.client is not None and hasattr(self.client, "close"): await self.client.close()
        self.export(); self.db.close()

def initialize(run):
    b = SharedBudget(run); b.export(); b.db.close()
