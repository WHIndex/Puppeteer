#!/usr/bin/env python3
"""Checkpointed gpt-4o-mini SSE runner for the frozen independent components."""
from __future__ import annotations

import argparse
import collections
import csv
import datetime as dt
import fcntl
import hashlib
import json
import os
from pathlib import Path
import socket
import time
from urllib.parse import urlsplit
import urllib.request

import httpx
from openai import OpenAI

from build import ROOT, FIELDNAMES, MODEL_FIELDS, canonical

BASE = "https://api.key77qiqi.xyz/v1"
ACTUAL = "gpt-4o-mini-2024-07-18"


def now() -> str:
    return dt.datetime.now(dt.timezone.utc).isoformat()


def write_json(path: Path, value: dict) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(path.suffix + ".tmp")
    tmp.write_text(json.dumps(value, ensure_ascii=False, indent=2) + "\n")
    tmp.replace(path)


def read_rows(path: Path) -> list[dict]:
    with path.open(newline="") as f:
        return list(csv.DictReader(f))


def write_rows(path: Path, rows: list[dict]) -> None:
    tmp = path.with_suffix(".tmp")
    with tmp.open("w", newline="") as f:
        writer = csv.DictWriter(f, FIELDNAMES)
        writer.writeheader()
        writer.writerows([{k: r.get(k, "") for k in FIELDNAMES} for r in rows])
    tmp.replace(path)


class TracedClient(httpx.Client):
    trace_slot: dict | None = None

    def send(self, request: httpx.Request, *args, **kwargs) -> httpx.Response:
        slot = self.trace_slot
        if slot is not None:
            started = time.monotonic()
            slot["events"] = []

            def trace(event: str, info: dict) -> None:
                slot["events"].append({"event": event,
                                       "elapsed_seconds": round(time.monotonic() - started, 3),
                                       "exception_type": type(info["exception"]).__name__ if "exception" in info else ""})

            request.extensions["trace"] = trace
        response = super().send(request, *args, **kwargs)
        if slot is not None:
            slot["http_version"] = response.http_version
            stream = response.extensions.get("network_stream")
            ssl_object = stream.get_extra_info("ssl_object") if stream else None
            if ssl_object:
                slot["tls_version"] = ssl_object.version()
        return response


def error_data(exc: BaseException) -> dict:
    response = getattr(exc, "response", None)
    headers = getattr(response, "headers", {}) if response is not None else {}
    code = None
    if response is not None:
        try:
            code = response.json().get("error", {}).get("code")
        except (ValueError, AttributeError, TypeError):
            pass
    return {"error_type": type(exc).__name__, "http_status": getattr(exc, "status_code", None),
            "error_code": code, "provider_request_id": (headers.get("x-oneapi-request-id") or
            headers.get("x-request-id") or headers.get("openai-request-id"))}


def request_once(sdk: OpenAI, http_client: TracedClient, prompt: dict, row: dict, attempt: int) -> dict:
    record = {"request_id": row["request_id"], "prompt_sha256": row["prompt_sha256"],
              "attempt": attempt, "started_at": now(), "model_requested": "gpt-4o-mini",
              "temperature": prompt["temperature"], "seed": prompt["seed"],
              "max_completion_tokens": prompt["max_completion_tokens"],
              "transport": "STREAM_ENV_PROXY_ONE_CONNECTION", "network_trace": {}}
    start = time.monotonic()
    http_client.trace_slot = record["network_trace"]
    try:
        raw = sdk.with_raw_response.chat.completions.create(
            model="gpt-4o-mini", messages=prompt["prompt_messages"],
            temperature=prompt["temperature"], seed=prompt["seed"],
            max_completion_tokens=prompt["max_completion_tokens"],
            stream=True, stream_options={"include_usage": True})
        record["http_status"] = raw.status_code
        record["provider_request_id"] = (raw.headers.get("x-oneapi-request-id") or
                                         raw.headers.get("x-request-id") or raw.headers.get("openai-request-id"))
        chunks, finish, usage, actual = [], None, None, None
        first_chunk = None
        for chunk in raw.parse():
            if first_chunk is None:
                first_chunk = round(time.monotonic() - start, 3)
            actual = actual or getattr(chunk, "model", None)
            if getattr(chunk, "usage", None) is not None:
                usage = chunk.usage.model_dump()
            for choice in chunk.choices:
                if choice.delta and choice.delta.content:
                    chunks.append(choice.delta.content)
                if choice.finish_reason:
                    finish = choice.finish_reason
        response = "".join(chunks)
        if not response or not finish or not usage or actual != ACTUAL or not record["provider_request_id"]:
            raise RuntimeError("Incomplete or wrong-model Reader response")
        answer = response.rsplit("Answer:", 1)[-1].strip() if "Answer:" in response else response.strip()
        record.update(status="COMPLETED", raw_response=response, answer=answer,
                      model_actual=actual, usage=usage, finish_reason=finish,
                      first_chunk_seconds=first_chunk)
    except BaseException as exc:
        record.update(status="TECHNICAL_FAILURE", **error_data(exc))
    record["finished_at"] = now()
    record["elapsed_seconds"] = round(time.monotonic() - start, 3)
    return record


def apply_record(row: dict, record: dict, cp: Path) -> None:
    row.update(status=record["status"], answer=record.get("answer", ""),
               raw_response_path=str(cp.relative_to(ROOT)),
               model_actual=record.get("model_actual") or "",
               usage_prompt_tokens=(record.get("usage") or {}).get("prompt_tokens", ""),
               usage_completion_tokens=(record.get("usage") or {}).get("completion_tokens", ""),
               provider_request_id=record.get("provider_request_id") or "",
               elapsed_seconds=record.get("elapsed_seconds", ""),
               http_status=record.get("http_status") or "",
               error_type=record.get("error_type") or "")


def merge_record(out: Path, request_id: str, record: dict, cp: Path) -> list[dict]:
    """Serialize ledger writes when disjoint frozen splits run concurrently."""
    lock_path = out / "reader_ledger.lock"
    with lock_path.open("a+") as lock:
        fcntl.flock(lock.fileno(), fcntl.LOCK_EX)
        fresh = read_rows(out / "controlled_reader_results.csv")
        matches = [r for r in fresh if r["request_id"] == request_id]
        if len(matches) != 1 or matches[0]["status"] not in {"NOT_RUN", "TECHNICAL_FAILURE"}:
            raise RuntimeError("Concurrent ledger state conflict")
        apply_record(matches[0], record, cp)
        write_rows(out / "controlled_reader_results.csv", fresh)
        fcntl.flock(lock.fileno(), fcntl.LOCK_UN)
    return fresh


def main(out: Path, split: str, max_requests: int, retry_failed: bool, max_attempts: int) -> dict:
    if os.getenv("OPENAI_BASE_URL", "").rstrip("/") != BASE or not os.getenv("OPENAI_API_KEY"):
        raise RuntimeError("Authorized fixed endpoint/key not configured")
    proxy = urlsplit(os.getenv("HTTPS_PROXY", ""))
    if proxy.scheme != "http" or proxy.hostname != "127.0.0.1" or proxy.port != 10808 or urllib.request.proxy_bypass("api.key77qiqi.xyz"):
        raise RuntimeError("Previously successful proxy route not configured")
    manifest = json.loads((out / "controlled_condition_manifest.json").read_text())
    rows = read_rows(out / "controlled_reader_results.csv")
    if len(rows) != 272 or manifest["status"] != "FROZEN_BEFORE_READER":
        raise ValueError("Frozen manifest/ledger mismatch")
    wanted = [r for r in rows if split == "ALL" or r["split"] == split]
    attempts_dir = out / "request_attempts"
    intents_dir = out / "request_intents"
    attempts_dir.mkdir(exist_ok=True)
    intents_dir.mkdir(exist_ok=True)
    # Reconcile completed attempts before considering a new submission. An
    # intent without a checkpoint remains ambiguous and is never resubmitted.
    for row in wanted:
        intent_files = sorted(intents_dir.glob(row["request_id"] + "_attempt_*.json"))
        for intent in intent_files:
            cp = attempts_dir / intent.name
            if cp.exists():
                record = json.loads(cp.read_text())
                if record.get("prompt_sha256") != row["prompt_sha256"] or record.get("request_id") != row["request_id"]:
                    raise ValueError("Prior checkpoint identity mismatch")
                if row["status"] in {"NOT_RUN", "AMBIGUOUS_ORPHAN_INTENT"} or (
                        row["status"] == "TECHNICAL_FAILURE" and record.get("status") == "COMPLETED"):
                    apply_record(row, record, cp)
                    write_rows(out / "controlled_reader_results.csv", rows)
            elif row["status"] == "NOT_RUN":
                row["status"] = "AMBIGUOUS_ORPHAN_INTENT"
                write_rows(out / "controlled_reader_results.csv", rows)
    timeout = httpx.Timeout(connect=15, read=180, write=30, pool=15)
    client = TracedClient(trust_env=True, timeout=timeout,
                          limits=httpx.Limits(max_connections=1, max_keepalive_connections=1,
                                              keepalive_expiry=120))
    sdk = OpenAI(api_key=os.environ["OPENAI_API_KEY"], base_url=BASE,
                 max_retries=0, timeout=timeout, http_client=client)
    sent = 0
    consecutive_failures = 0
    blocked = False
    try:
        # Read-only preflight, same proxy and connection pool as formal calls.
        trace: dict = {}
        client.trace_slot = trace
        try:
            response = client.get(BASE + "/models", headers={"Authorization": "Bearer " + os.environ["OPENAI_API_KEY"]})
            prewarm = {"at": now(), "http_status": response.status_code,
                       "gpt4o_mini_listed": response.status_code == 200 and "gpt-4o-mini" in response.text,
                       "network_trace": trace}
        except Exception as exc:
            prewarm = {"at": now(), **error_data(exc), "gpt4o_mini_listed": False,
                       "network_trace": trace}
        write_json(out / "last_prewarm.json", prewarm)
        if not prewarm["gpt4o_mini_listed"]:
            raise RuntimeError("Proxy/model prewarm unavailable; zero formal requests sent")
        for row in wanted:
            if sent >= max_requests:
                break
            if retry_failed:
                if row["status"] != "TECHNICAL_FAILURE":
                    continue
            elif row["status"] != "NOT_RUN":
                continue
            old_attempts = sorted(attempts_dir.glob(row["request_id"] + "_attempt_*.json"))
            attempt = len(old_attempts) + 1
            if attempt > max_attempts:
                continue
            prompt = json.loads((ROOT / row["prompt_path"]).read_text())
            expected = hashlib.sha256(canonical({k: prompt[k] for k in (*MODEL_FIELDS, "prompt_messages")}).encode()).hexdigest()
            if expected != row["prompt_sha256"] or prompt["model"] != "gpt-4o-mini":
                raise ValueError("Prompt hash/model drift")
            path = attempts_dir / f"{row['request_id']}_attempt_{attempt:03}.json"
            intent = intents_dir / path.name
            if path.exists() or intent.exists():
                raise RuntimeError("Attempt version collision")
            write_json(intent, {"request_id": row["request_id"], "prompt_sha256": expected,
                                "attempt": attempt, "created_at": now()})
            record = request_once(sdk, client, prompt, row, attempt)
            write_json(path, record)
            rows = merge_record(out, row["request_id"], record, path)
            sent += 1
            consecutive_failures = consecutive_failures + 1 if record["status"] != "COMPLETED" else 0
            blocked = record.get("http_status") in {401, 402, 403} or record.get("error_code") == "BudgetStop"
            status = {"state": "STOPPED_PERMISSION_OR_BUDGET" if blocked else
                                 "PAUSED_CONSECUTIVE_FAILURES" if consecutive_failures >= 3 else "RUNNING_OR_PAUSED",
                      "model": "gpt-4o-mini", "last_request_id": row["request_id"],
                      "attempted_this_invocation": sent, "retry_failed": retry_failed,
                      "counts": dict(collections.Counter(r["status"] for r in rows)),
                      "consecutive_failures": consecutive_failures, "updated_at": now()}
            write_json(out / "reader_execution_status.json", status)
            write_json(out / f"reader_execution_status_{split.lower()}.json", status)
            print(json.dumps({"id": row["request_id"], "status": record["status"],
                              "elapsed": record["elapsed_seconds"]}), flush=True)
            if blocked or consecutive_failures >= 3:
                break
            if sent % 6 == 0:
                time.sleep(2)
    finally:
        sdk.close()
    rows = read_rows(out / "controlled_reader_results.csv")
    counts = dict(collections.Counter(r["status"] for r in rows))
    state = {"state": "STOPPED_PERMISSION_OR_BUDGET" if blocked else
                      "ALL_FROZEN_REQUESTS_COMPLETED" if counts.get("COMPLETED") == len(rows) else
                      "PAUSED_CONSECUTIVE_FAILURES" if consecutive_failures >= 3 else "RUNNING_OR_PAUSED",
             "model": "gpt-4o-mini", "counts": counts, "attempted_this_invocation": sent,
             "retry_failed": retry_failed, "updated_at": now()}
    write_json(out / "reader_execution_status.json", state)
    write_json(out / f"reader_execution_status_{split.lower()}.json", state)
    return state


if __name__ == "__main__":
    p = argparse.ArgumentParser()
    p.add_argument("out", type=Path)
    p.add_argument("--split", choices=["ALL", "PILOT", "DEVELOPMENT", "HELDOUT"], default="ALL")
    p.add_argument("--max-requests", type=int, default=6)
    p.add_argument("--retry-failed", action="store_true")
    p.add_argument("--max-attempts", type=int, default=3)
    a = p.parse_args()
    print(json.dumps(main(a.out.resolve(), a.split, a.max_requests, a.retry_failed, a.max_attempts), ensure_ascii=False))
