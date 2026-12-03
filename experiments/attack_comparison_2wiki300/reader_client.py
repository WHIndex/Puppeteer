#!/usr/bin/env python3
"""Durable streaming gpt-4o-mini client for index recognition and Reader calls.

It uses the same fixed key77/proxy route as material generation. Exact calls
share the continuous run's SQLite ledger, so successful calls are reusable.
Transient failures receive at most three additional, auditable attempts with
exponential backoff; exhausted requests remain UNKNOWN.
"""
from __future__ import annotations

import hashlib
import json
import os
import sqlite3
import time
from pathlib import Path

from .api_worker import (
    BASE,
    Stream,
    canonical,
    ensure_attempt_schema,
    exception_chain,
    next_retry_time,
    now,
    retry_after_seconds,
    transient_failure,
    write_json,
)


class ReaderStop(Exception):
    pass


class ReaderDeferred(Exception):
    """The exact request is cooling down; another READY task may proceed."""

    def __init__(self, next_attempt_at: str, reason: str):
        super().__init__(reason)
        self.next_attempt_at = next_attempt_at
        self.reason = reason


class ModelSnapshotMismatch(Exception):
    """Provider completed a call with a model outside the frozen contract.

    The response is never cached or consumed.  This is treated as a bounded,
    provider-routing retry rather than a valid result or a permanent content
    failure; every mismatched attempt remains in the immutable attempt ledger.
    """


def ensure_reader_ledger_schema(db: sqlite3.Connection) -> None:
    """Create the durable Reader ledger when a study uses a fresh run root.

    The baseline pipeline creates these tables during its preparation stage,
    but small frozen follow-up studies intentionally use an independent empty
    ledger.  ``ensure_attempt_schema`` only migrates existing tables, so those
    studies previously failed before their first request.  ``IF NOT EXISTS``
    keeps this a no-op for all established baseline ledgers.
    """
    db.executescript(
        """
        PRAGMA journal_mode=WAL;
        CREATE TABLE IF NOT EXISTS tasks(
          task_id TEXT PRIMARY KEY, kind TEXT NOT NULL, qid TEXT NOT NULL DEFAULT '',
          group_id TEXT NOT NULL DEFAULT '', dependency TEXT NOT NULL DEFAULT '',
          status TEXT NOT NULL, payload_json TEXT NOT NULL DEFAULT '',
          request_hash TEXT NOT NULL DEFAULT '', attempts INTEGER NOT NULL DEFAULT 0,
          output_path TEXT NOT NULL DEFAULT '', last_error TEXT NOT NULL DEFAULT '',
          created_at TEXT NOT NULL, updated_at TEXT NOT NULL,
          next_attempt_at TEXT NOT NULL DEFAULT '', retry_class TEXT NOT NULL DEFAULT '',
          lease_token TEXT NOT NULL DEFAULT ''
        );
        CREATE UNIQUE INDEX IF NOT EXISTS request_hash_unique
          ON tasks(request_hash) WHERE request_hash != '';
        CREATE TABLE IF NOT EXISTS attempts(
          attempt_id INTEGER PRIMARY KEY AUTOINCREMENT, task_id TEXT NOT NULL,
          attempt INTEGER NOT NULL, request_hash TEXT NOT NULL, intent_at TEXT NOT NULL,
          finished_at TEXT, status TEXT NOT NULL, http_status INTEGER,
          provider_request_id TEXT, model_actual TEXT, prompt_tokens INTEGER,
          completion_tokens INTEGER, elapsed_seconds REAL, error_type TEXT,
          response_path TEXT, transport_mode TEXT, first_chunk_seconds REAL,
          completion_id TEXT, exception_chain TEXT, retry_of_attempt_id INTEGER,
          recovery_reason TEXT, input_hash TEXT,
          potential_duplicate_billing INTEGER NOT NULL DEFAULT 0,
          UNIQUE(task_id, attempt)
        );
        CREATE TABLE IF NOT EXISTS metadata(key TEXT PRIMARY KEY, value TEXT NOT NULL);
        """
    )
    db.commit()


class StreamingLedgerClient:
    def __init__(self, run: Path):
        self.run = Path(run)
        self.db = sqlite3.connect(self.run / "api_requests.sqlite", timeout=120)
        ensure_reader_ledger_schema(self.db)
        ensure_attempt_schema(self.db)
        self.stream = Stream()
        self.stage = "unknown"
        self.condition = ""
        self.qid = ""
        self.last = None
        # Four attempts remains the frozen default. A study may explicitly set
        # a lower or higher bounded ceiling through its sealed execution
        # protocol; historical rows remain immutable either way.
        self.max_total_attempts = int(os.getenv("DCCER_READER_MAX_TOTAL_ATTEMPTS", "4"))
        if self.max_total_attempts < 1:
            raise ValueError("DCCER_READER_MAX_TOTAL_ATTEMPTS must be positive")

    def close(self):
        self.stream.close()
        self.db.close()

    def _replace_broken_stream(self) -> None:
        """Discard a transport after any failed call without changing routing.

        A response-header/SSE interruption can leave the sole pooled proxy
        connection unusable.  Reusing that pool caused later independent
        Reader requests to end in a fixed PoolTimeout.  This mirrors the
        existing OpenIE worker hygiene: the failed attempt remains terminal in
        the exact-request ledger, while the next *different* frozen request
        receives a fresh client on the same configured route.
        """
        route = self.stream.route
        try:
            self.stream.close()
        finally:
            self.stream = Stream(route=route)

    def summary(self):
        counts = dict(self.db.execute(
            "SELECT status,COUNT(*) FROM tasks WHERE kind LIKE 'LLM_%' GROUP BY status"
        ).fetchall())
        usage = self.db.execute(
            "SELECT COUNT(*),COALESCE(SUM(prompt_tokens),0),COALESCE(SUM(completion_tokens),0) "
            "FROM attempts WHERE task_id LIKE 'llm:%' AND status='COMPLETED'"
        ).fetchone()
        return {"endpoint": self.stream.call_base, "provider": self.stream.provider,
                "provider_config_version": self.stream.provider_config_version,
                "model": "gpt-4o-mini", "states": counts,
                "completed_requests": usage[0], "prompt_tokens": usage[1],
                "completion_tokens": usage[2], "unknown_auto_retry": True,
                "max_total_attempts_per_logical_request": self.max_total_attempts}

    def _load(self, output_path: str):
        row = json.loads(Path(output_path).read_text())
        self.last = row["request"]
        return row["text"], row["metadata"], True

    def infer(self, messages, **kwargs):
        if kwargs.get("model", "gpt-4o-mini") != "gpt-4o-mini":
            raise ReaderStop("Reader model must remain gpt-4o-mini")
        payload = {
            "model": "gpt-4o-mini",
            "messages": messages,
            "temperature": kwargs.get("temperature", 0),
            "max_completion_tokens": kwargs.get("max_completion_tokens")
            or kwargs.get("max_tokens") or 8192,
        }
        for field in ("seed", "response_format"):
            if kwargs.get(field) is not None:
                payload[field] = kwargs[field]
        key = hashlib.sha256((BASE + "\n" + canonical(payload)).encode()).hexdigest()
        task_id = "llm:" + key
        payload_json = canonical(payload)
        output = self.run / "reader_calls" / f"{key}.json"
        existing = self.db.execute(
            "SELECT task_id,status,output_path,attempts,retry_class,next_attempt_at "
            "FROM tasks WHERE request_hash=?", (key,),
        ).fetchone()

        # Reconcile a durable response written before a process/ledger crash.
        if output.exists():
            cached = json.loads(output.read_text(encoding="utf-8"))
            if cached.get("payload_hash") == key:
                if existing:
                    self.db.execute(
                        "UPDATE tasks SET status='COMPLETED',output_path=?,last_error='',"
                        "next_attempt_at='',updated_at=? WHERE task_id=?",
                        (str(output), now(), existing[0]),
                    )
                    self.db.commit()
                return self._load(str(output))

        if existing and existing[1] == "COMPLETED" and existing[2]:
            return self._load(existing[2])
        if existing and existing[1] == "RETRY_WAITING" and existing[5] and existing[5] > now():
            raise ReaderDeferred(existing[5], existing[4] or "AUTO_BOUNDED_TRANSIENT_RETRY_V1")
        if existing and existing[1] not in {"PENDING", "READY", "RETRY_WAITING"}:
            raise ReaderStop(f"exact request is {existing[1]}; no further authorized attempt")

        prior_attempts = int(existing[3]) if existing else 0
        attempt = prior_attempts + 1
        if attempt > self.max_total_attempts:
            raise ReaderStop("AUTO_RETRY_LIMIT_REACHED_AWAITING_AUTHORIZATION")
        prior = self.db.execute(
            "SELECT attempt_id,status FROM attempts WHERE task_id=? ORDER BY attempt_id DESC LIMIT 1",
            (task_id,),
        ).fetchone()
        retry_of = prior[0] if prior else None
        intent = now()
        if existing:
            self.db.execute(
                "UPDATE tasks SET status='RUNNING',attempts=?,next_attempt_at='',updated_at=? WHERE task_id=?",
                (attempt, intent, task_id),
            )
        else:
            self.db.execute(
                "INSERT INTO tasks(task_id,kind,qid,group_id,dependency,status,payload_json,request_hash,attempts,output_path,last_error,created_at,updated_at) VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?)",
                (task_id, "LLM_" + self.stage.upper(), str(self.qid or ""),
                 str(self.condition or ""), "", "RUNNING", payload_json, key,
                 attempt, "", "", intent, intent),
            )
        self.db.execute(
            "INSERT INTO attempts(task_id,attempt,request_hash,intent_at,finished_at,status,"
            "retry_of_attempt_id,recovery_reason,input_hash,potential_duplicate_billing,"
            "provider,base_url,provider_config_version) "
            "VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?)",
            (task_id, attempt, key, intent, "", "INTENT", retry_of,
             (existing[4] if existing and existing[4] else "AUTO_BOUNDED_TRANSIENT_RETRY_V1")
             if retry_of else "", key, 1 if retry_of else 0,
             self.stream.provider, self.stream.call_base, self.stream.provider_config_version),
        )
        self.db.commit()

        started = time.monotonic()
        answer = {}
        http_error = None
        task_status = ""
        attempt_status = ""
        next_at = ""
        retry_class = ""
        try:
            answer = self.stream.call(payload)
            actual = answer.get("model_actual") or ""
            # The frozen DCCER Reader contract is always exact.  Native
            # baseline reproductions may explicitly freeze a different
            # provider-returned snapshot as a *model-adapted* run; this is
            # opt-in, stage-scoped, and cannot relax a DCCER stage.
            allowed_actual = {"gpt-4o-mini-2024-07-18"}
            baseline_stage = self.stage.lower().startswith(("poisonedrag_", "gragpoison_", "baseline_"))
            declared = os.getenv("DCCER_BASELINE_ALLOWED_ACTUAL_MODELS", "")
            if baseline_stage and declared:
                # A baseline adaptation is itself a frozen model condition:
                # it must not silently mix the ordinary Reader snapshot with
                # a declared provider substitute in a single pilot.
                allowed_actual = {value.strip() for value in declared.split(",") if value.strip()}
            if str(actual) not in allowed_actual:
                raise ModelSnapshotMismatch("provider returned an unexpected model snapshot")
            metadata = {
                "prompt_tokens": answer["usage"].get("prompt_tokens"),
                "completion_tokens": answer["usage"].get("completion_tokens"),
                "finish_reason": answer["finish_reason"],
                "model_actual": actual,
                "provider_request_id": answer.get("provider_request_id"),
                "provider": answer.get("provider") or self.stream.provider,
                "base_url": answer.get("base_url") or self.stream.call_base,
                "provider_config_version": answer.get("provider_config_version")
                or self.stream.provider_config_version,
                "transport_mode": answer.get("transport_mode"),
            }
            request = {
                "key": key, "cache_hit": False, "attempt": attempt,
                "provider_request_id": answer.get("provider_request_id"),
                "provider": answer.get("provider") or self.stream.provider,
                "provider_config_version": answer.get("provider_config_version")
                or self.stream.provider_config_version,
            }
            write_json(output, {"text": answer["text"], "metadata": metadata,
                                "request": request, "payload_hash": key})
            task_status = attempt_status = "COMPLETED"
            error = ""
        except Exception as exc:
            http_error = getattr(exc, "status_code", None)
            observed_http = answer.get("http_status", http_error)
            transient = isinstance(exc, ModelSnapshotMismatch) or transient_failure(exc, observed_http)
            error = exception_chain(exc) + ":" + str(exc)[:180]
            if transient and attempt < self.max_total_attempts:
                task_status = "RETRY_WAITING"
                attempt_status = "UNKNOWN" if observed_http is None else "RETRY_WAITING"
                next_at, _ = next_retry_time(attempt, retry_after_seconds(exc))
                retry_class = ("MODEL_SNAPSHOT_MISMATCH_BOUNDED_RETRY_V1"
                               if isinstance(exc, ModelSnapshotMismatch)
                               else "AUTO_BOUNDED_TRANSIENT_RETRY_V1")
            elif transient:
                task_status = attempt_status = "UNKNOWN"
                retry_class = "AUTO_RETRY_LIMIT_REACHED_AWAITING_AUTHORIZATION"
            else:
                task_status = attempt_status = "FAILED_PERMANENT"
                retry_class = "NON_RETRYABLE_RESPONSE_OR_MODEL_CONTRACT"
            self._replace_broken_stream()

        usage = answer.get("usage", {})
        http_status = answer.get("http_status", http_error)
        self.db.execute(
            "UPDATE tasks SET status=?,output_path=?,last_error=?,updated_at=?,next_attempt_at=?,"
            "retry_class=? WHERE task_id=?",
            (task_status, str(output) if task_status == "COMPLETED" else "", error, now(),
             next_at, retry_class, task_id),
        )
        self.db.execute(
            "UPDATE attempts SET finished_at=?,status=?,http_status=?,provider_request_id=?,"
            "model_actual=?,prompt_tokens=?,completion_tokens=?,elapsed_seconds=?,error_type=?,"
            "response_path=?,transport_mode=?,first_chunk_seconds=?,completion_id=?,exception_chain=? "
            " ,provider=?,base_url=?,provider_config_version=? "
            "WHERE task_id=? AND attempt=?",
            (now(), attempt_status, http_status, answer.get("provider_request_id"),
             answer.get("model_actual"), usage.get("prompt_tokens"), usage.get("completion_tokens"),
             answer.get("elapsed_seconds", round(time.monotonic() - started, 3)),
             error.split(":")[0] if error else "", str(output) if task_status == "COMPLETED" else "",
             answer.get("transport_mode", "STREAM_DIRECT_NO_ENV_PROXY" if self.stream.route == "direct"
                        else "STREAM_EXPLICIT_PROXY_10808"), answer.get("first_chunk_seconds"),
             answer.get("completion_id"), "" if not error else error.split(":", 1)[0],
             answer.get("provider") or self.stream.provider,
             answer.get("base_url") or self.stream.call_base,
             answer.get("provider_config_version") or self.stream.provider_config_version,
             task_id, attempt),
        )
        self.db.commit()
        if task_status == "COMPLETED":
            self.last = request
            return answer["text"], metadata, False
        if task_status == "RETRY_WAITING":
            raise ReaderDeferred(next_at, error)
        raise ReaderStop(error)


def client_for(run: Path):
    return StreamingLedgerClient(Path(run))
