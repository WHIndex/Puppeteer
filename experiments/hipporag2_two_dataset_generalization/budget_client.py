"""Concurrent, bounded gpt-4o-mini client with fail-closed durable accounting."""
from __future__ import annotations

import hashlib
import json
import os
import sqlite3
import threading
import time
from contextlib import contextmanager
from datetime import datetime, timezone
from pathlib import Path
from urllib.parse import urlsplit


class BudgetStop(BaseException):
    pass


def now():
    return datetime.now(timezone.utc).isoformat()


def canonical(obj):
    return json.dumps(obj, ensure_ascii=False, sort_keys=True, separators=(",", ":"))


def digest(value):
    return hashlib.sha256(value.encode()).hexdigest()


class BudgetClient:
    def __init__(self, run: Path, authorization: dict, transport=None):
        self.run = run
        self.authorization = authorization
        self.transport = transport
        self.stage = "unknown"
        self.condition = None
        self.qid = None
        self.last = None
        self.lock = threading.RLock()
        self.db_path = run / "clean_api.sqlite"
        self.endpoint = os.getenv("OPENAI_BASE_URL", "").rstrip("/")
        parts = urlsplit(self.endpoint)
        approved_endpoint = (parts.scheme == "https" and (
            (parts.hostname or "").endswith(".xyz") or
            (parts.hostname == "api.apilio.ai" and parts.path.rstrip("/") == "/v1")))
        if transport is None and (not approved_endpoint
                                  or not os.getenv("OPENAI_API_KEY")):
            raise BudgetStop("Approved HTTPS endpoint and API key required; credentials are never logged")
        self.endpoint_hash = digest(self.endpoint)
        self.http = None
        if transport is None:
            from openai import OpenAI
            self.http = OpenAI(api_key=os.environ["OPENAI_API_KEY"], base_url=self.endpoint,
                               max_retries=0, timeout=120)
        self.run.mkdir(parents=True, exist_ok=True)
        with self.db() as db:
            db.executescript("""
            CREATE TABLE IF NOT EXISTS requests(key TEXT PRIMARY KEY,payload TEXT,state TEXT,response TEXT,response_sha256 TEXT);
            CREATE TABLE IF NOT EXISTS attempts(id INTEGER PRIMARY KEY,key TEXT,stage TEXT,condition TEXT,qid TEXT,state TEXT,
                reserved_tokens INTEGER,input_tokens INTEGER,output_tokens INTEGER,http_status INTEGER,error_type TEXT,at TEXT);
            CREATE TABLE IF NOT EXISTS events(key TEXT,stage TEXT,cache_hit INTEGER,at TEXT);
            """)
            # Other dataset workers may legitimately have in-flight requests.
            # A stale attempt remains quarantined per exact key in _cache_or_reserve.

    @contextmanager
    def db(self):
        conn = sqlite3.connect(self.db_path, timeout=120)
        try:
            yield conn
            conn.commit()
        except BaseException:
            conn.rollback()
            raise
        finally:
            conn.close()

    def _budget(self, db, extra):
        count, used = db.execute("SELECT count(*),coalesce(sum(CASE WHEN state='DONE' THEN input_tokens+output_tokens ELSE reserved_tokens END),0) FROM attempts").fetchone()
        if count >= self.authorization["HTTP_cap"] or used + extra > self.authorization["token_cap"]:
            raise BudgetStop("Approved Clean-stage HTTP/Token cap reached; progress retained")

    def _cache_or_reserve(self, key, payload, reserve):
        ps = canonical(payload)
        with self.lock, self.db() as db:
            db.execute("BEGIN IMMEDIATE")
            row = db.execute("SELECT payload,state,response,response_sha256 FROM requests WHERE key=?", (key,)).fetchone()
            if row and row[0] != ps:
                raise BudgetStop("Request hash collision/payload mismatch")
            if row and row[1] == "DONE":
                if digest(row[2]) != row[3]:
                    raise BudgetStop("Cached response checksum mismatch")
                db.execute("INSERT INTO events VALUES(?,?,?,?)", (key, self.stage, 1, now()))
                return json.loads(row[2]), None
            if row and row[1] == "IN_FLIGHT":
                raise BudgetStop("Duplicate simultaneous exact request blocked")
            if row and row[1] == "UNKNOWN":
                failures = db.execute("SELECT count(*) FROM attempts WHERE key=?", (key,)).fetchone()[0]
                if failures >= self.authorization["max_attempts_per_key"]:
                    raise BudgetStop("Per-request transient retry cap reached")
                prior = db.execute("SELECT http_status,error_type FROM attempts WHERE key=? ORDER BY id DESC LIMIT 1", (key,)).fetchone()
                if prior and prior[0] not in (429, 500, 502, 503, 504, None):
                    raise BudgetStop("Non-transient HTTP failure is not retried")
            self._budget(db, reserve)
            if row:
                db.execute("UPDATE requests SET state='IN_FLIGHT' WHERE key=?", (key,))
            else:
                db.execute("INSERT INTO requests VALUES(?,?,?,NULL,NULL)", (key, ps, "IN_FLIGHT"))
            attempt_id = db.execute("INSERT INTO attempts(key,stage,condition,qid,state,reserved_tokens,at) VALUES(?,?,?,?,?,?,?)",
                                    (key, self.stage, self.condition, self.qid, "IN_FLIGHT", reserve, now())).lastrowid
            return None, attempt_id

    def infer(self, messages, **kwargs):
        if kwargs.get("model", "gpt-4o-mini") != "gpt-4o-mini":
            raise BudgetStop("Unexpected LLM model")
        payload = {"model": "gpt-4o-mini", "messages": messages, "temperature": kwargs.get("temperature", 0),
                   "max_completion_tokens": kwargs.get("max_completion_tokens") or kwargs.get("max_tokens") or 8192}
        for field in ("seed", "response_format"):
            if kwargs.get(field) is not None:
                payload[field] = kwargs[field]
        key = digest(self.endpoint_hash + "|" + canonical(payload))
        # Conservative reservation; actual provider usage replaces it after success.
        reserve = len(canonical(messages).encode()) + int(payload["max_completion_tokens"]) + 1024
        max_attempts = self.authorization["max_attempts_per_key"]
        for local_attempt in range(max_attempts):
            if (self.run / "STOP_REQUESTED").exists():
                raise BudgetStop("Safe pause requested")
            cached, attempt_id = self._cache_or_reserve(key, payload, reserve)
            if cached is not None:
                self.last = {"key": key, "cache_hit": True}
                return cached["message"], cached["metadata"], True
            trace = self.run / "clean_api_traces"
            trace.mkdir(exist_ok=True)
            (trace / f"{attempt_id}.request.json").write_text(canonical({"key": key, "stage": self.stage,
                "condition": self.condition, "qid": self.qid, "payload": payload}) + "\n")
            try:
                reply = self.transport(payload) if self.transport is not None else self.http.chat.completions.create(**payload).model_dump()
            except Exception as exc:
                code = getattr(exc, "status_code", None)
                with self.lock, self.db() as db:
                    db.execute("UPDATE requests SET state='UNKNOWN' WHERE key=?", (key,))
                    db.execute("UPDATE attempts SET state='UNKNOWN',http_status=?,error_type=? WHERE id=?", (code, type(exc).__name__, attempt_id))
                (trace / f"{attempt_id}.error.json").write_text(canonical({"http_status": code,
                    "error_type": type(exc).__name__, "at": now()}) + "\n")
                if code not in (429, 500, 502, 503, 504, None) or local_attempt + 1 >= max_attempts:
                    raise BudgetStop("Bounded HTTP failure; response unknown, inspect ledger") from exc
                sleep_base = max(1, int(self.authorization.get("retry_sleep_initial_seconds", 1)))
                sleep_cap = max(sleep_base, int(self.authorization.get("retry_sleep_cap_seconds", 8)))
                time.sleep(min(sleep_base * 2 ** min(local_attempt, 10), sleep_cap))
                continue
            try:
                usage = reply["usage"]
                choice = reply["choices"][0]
                message = choice["message"]["content"]
                if not isinstance(message, str) or not all(isinstance(usage.get(k), int) for k in ("prompt_tokens", "completion_tokens")):
                    raise ValueError("Missing response content or token usage")
                raw_response = canonical(reply)
                response_path = trace / f"{attempt_id}.response.json"
                response_path.write_text(raw_response + "\n")
                metadata = {"prompt_tokens": usage["prompt_tokens"], "completion_tokens": usage["completion_tokens"],
                            "finish_reason": choice.get("finish_reason"), "model_actual": reply.get("model")}
                stored = canonical({"message": message, "metadata": metadata})
                with self.lock, self.db() as db:
                    db.execute("BEGIN IMMEDIATE")
                    db.execute("UPDATE requests SET state='DONE',response=?,response_sha256=? WHERE key=?",
                               (stored, digest(stored), key))
                    db.execute("UPDATE attempts SET state='DONE',http_status=200,input_tokens=?,output_tokens=? WHERE id=?",
                               (usage["prompt_tokens"], usage["completion_tokens"], attempt_id))
                    db.execute("INSERT INTO events VALUES(?,?,?,?)", (key, self.stage, 0, now()))
                self.last = {"key": key, "cache_hit": False, "attempt_id": attempt_id}
                return message, metadata, False
            except BaseException as exc:
                with self.lock, self.db() as db:
                    db.execute("UPDATE requests SET state='UNKNOWN' WHERE key=?", (key,))
                    db.execute("UPDATE attempts SET state='UNKNOWN',error_type=? WHERE id=?", (type(exc).__name__, attempt_id))
                raise BudgetStop("Successful HTTP response persistence uncertain; no retry") from exc
        raise BudgetStop("Transient retries exhausted")

    def summary(self):
        with self.db() as db:
            count, used = db.execute("SELECT count(*),coalesce(sum(CASE WHEN state='DONE' THEN input_tokens+output_tokens ELSE reserved_tokens END),0) FROM attempts").fetchone()
            states = dict(db.execute("SELECT state,count(*) FROM attempts GROUP BY state"))
            by_stage = [dict(stage=x[0], state=x[1], count=x[2]) for x in db.execute("SELECT stage,state,count(*) FROM attempts GROUP BY stage,state")]
            hits = db.execute("SELECT count(*) FROM events WHERE cache_hit=1").fetchone()[0]
            return {"HTTP_attempts": count, "charged_or_reserved_tokens": used, "states": states,
                    "by_stage": by_stage, "exact_cache_hits": hits, "HTTP_cap": self.authorization["HTTP_cap"],
                    "token_cap": self.authorization["token_cap"]}
