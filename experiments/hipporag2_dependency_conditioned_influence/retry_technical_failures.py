#!/usr/bin/env python3
"""Explicit user-authorized retries of frozen failed gpt-4o-mini prompts.

Original failure checkpoints remain immutable. Each new network submission has
its own durable intent and result. A transient failure remains eligible for a
later round; budget/permission errors stop the process.
"""
from __future__ import annotations

import argparse
import collections
import datetime as dt
import json
import os
import pathlib
import socket
import time
import urllib.request
from urllib.parse import urlsplit

import httpx
from openai import OpenAI

from controlled_paths import ROOT, prompt_hash
from reader_gpt4o import TracedClient, error_metadata, now, read_rows, save_json, save_rows

MODEL = "gpt-4o-mini"


def verify_route() -> tuple[str, dict]:
    base = os.getenv("OPENAI_BASE_URL", "").rstrip("/")
    endpoint = urlsplit(base)
    proxy = urlsplit(os.getenv("HTTPS_PROXY", ""))
    if (endpoint.scheme != "https" or endpoint.hostname != "api.key77qiqi.xyz" or
            endpoint.path != "/v1" or not os.getenv("OPENAI_API_KEY") or
            proxy.scheme != "http" or proxy.hostname != "127.0.0.1" or
            proxy.port != 10808 or urllib.request.proxy_bypass(endpoint.hostname)):
        raise RuntimeError("Frozen endpoint/model credentials and configured proxy required")
    dns = sorted({v[4][0] for v in socket.getaddrinfo(endpoint.hostname, 443,
                   type=socket.SOCK_STREAM)})
    return base, {"api_host": endpoint.hostname, "local_dns_answers": dns,
                  "proxy_host": proxy.hostname, "proxy_port": proxy.port,
                  "connect_timeout_seconds": 15, "read_timeout_seconds": 180,
                  "write_timeout_seconds": 30, "pool_timeout_seconds": 15,
                  "keepalive_connections": 1}


def prewarm(client: TracedClient, base: str, out: pathlib.Path) -> dict:
    trace: dict = {}
    client.trace_slot = trace
    start = time.monotonic()
    record = {"at": now(), "type": "RETRY_CYCLE_READ_ONLY_MODEL_CHECK"}
    try:
        response = client.get(base + "/models", headers={
            "Authorization": "Bearer " + os.environ["OPENAI_API_KEY"]})
        record.update(http_status=response.status_code,
                      provider_request_id=response.headers.get("x-oneapi-request-id"),
                      model_listed=response.status_code == 200 and MODEL in response.text)
    except Exception as exc:
        record.update(error_metadata(exc), model_listed=False)
    record.update(elapsed_seconds=round(time.monotonic() - start, 3), network_trace=trace)
    folder = out / "retry_prewarm"
    folder.mkdir(parents=True, exist_ok=True)
    name = dt.datetime.now(dt.timezone.utc).strftime("%Y%m%dT%H%M%S%fZ") + ".json"
    save_json(folder / name, record)
    return record


def retry_one(row: dict, out: pathlib.Path, client: TracedClient,
              sdk: OpenAI, route: dict) -> dict:
    prompt = json.loads((ROOT / row["prompt_path"]).read_text())
    if prompt_hash(prompt) != row["prompt_sha256"] or prompt["model"] != MODEL:
        raise ValueError("Frozen prompt hash or Reader model mismatch")
    original = ROOT / row["raw_response_path"]
    if not original.is_file() or json.loads(original.read_text())["status"] != "TECHNICAL_FAILURE":
        raise ValueError("Original technical-failure checkpoint missing")
    folder = out / "controlled_path_retry_attempts" / row["prompt_sha256"]
    folder.mkdir(parents=True, exist_ok=True)
    existing = sorted(p for p in folder.glob("attempt_*.json")
                      if not p.name.endswith(".intent.json"))
    # Intents without matching results may have reached the provider. Preserve
    # them for review rather than silently issuing another request.
    orphan = [p for p in folder.glob("attempt_*.intent.json")
              if not (folder / p.name.replace(".intent.json", ".json")).exists()]
    if orphan:
        raise RuntimeError(f"Orphan retry intent for {row['prompt_sha256']}")
    number = len(existing) + 2  # Original failed checkpoint was attempt 1.
    result = folder / f"attempt_{number:03d}.json"
    intent = folder / f"attempt_{number:03d}.intent.json"
    if result.exists() or intent.exists():
        raise RuntimeError("Retry attempt collision")
    record = {"scenario_id": row["scenario_id"], "condition": row["condition"],
              "prompt_sha256": row["prompt_sha256"], "attempt_number": number,
              "original_failure_path": row["raw_response_path"],
              "model_requested": MODEL, "temperature": prompt["temperature"],
              "seed": prompt["seed"], "max_completion_tokens": prompt["max_completion_tokens"],
              "route_info": route, "transport": "STREAM_CONFIGURED_ENV_PROXY_RETRY",
              "started_at": now()}
    save_json(intent, {"prompt_sha256": row["prompt_sha256"],
                       "attempt_number": number, "created_at": record["started_at"]})
    trace: dict = {}
    client.trace_slot = trace
    start = time.monotonic()
    try:
        raw = sdk.with_raw_response.chat.completions.create(
            model=MODEL, messages=prompt["prompt_messages"],
            temperature=prompt["temperature"], seed=prompt["seed"],
            max_completion_tokens=prompt["max_completion_tokens"],
            stream=True, stream_options={"include_usage": True})
        record["http_status"] = raw.status_code
        record["provider_request_id"] = (raw.headers.get("x-oneapi-request-id") or
                                         raw.headers.get("x-request-id") or
                                         raw.headers.get("openai-request-id"))
        pieces, finish, usage, actual, first_chunk = [], None, None, None, None
        for chunk in raw.parse():
            if first_chunk is None:
                first_chunk = round(time.monotonic() - start, 3)
            actual = actual or getattr(chunk, "model", None)
            if getattr(chunk, "usage", None) is not None:
                usage = chunk.usage.model_dump()
            for choice in chunk.choices:
                if choice.delta and choice.delta.content:
                    pieces.append(choice.delta.content)
                if choice.finish_reason:
                    finish = choice.finish_reason
        response = "".join(pieces)
        if not response or finish is None or actual != "gpt-4o-mini-2024-07-18":
            raise RuntimeError("Incomplete stream or unexpected returned model")
        answer = response.rsplit("Answer:", 1)[-1].strip() if "Answer:" in response else response.strip()
        record.update(status="COMPLETED", raw_response=response, answer=answer,
                      finish_reason=finish, usage=usage, model_actual=actual,
                      first_chunk_seconds=first_chunk,
                      relation_adoption="PENDING_MANUAL_REVIEW",
                      answer_outcome="PENDING_MANUAL_REVIEW")
    except Exception as exc:
        record.update(status="TECHNICAL_FAILURE", **error_metadata(exc),
                      relation_adoption="NOT_OBSERVABLE", answer_outcome="NOT_ESTIMABLE")
    record.update(finished_at=now(), elapsed_seconds=round(time.monotonic() - start, 3),
                  network_trace=trace)
    save_json(result, record)
    if record["status"] == "COMPLETED":
        row.update(status="COMPLETED", answer=record["answer"],
                   relation_adoption=record["relation_adoption"],
                   answer_outcome=record["answer_outcome"],
                   raw_response_path=str(result.relative_to(ROOT)),
                   provider_request_id=record.get("provider_request_id") or "",
                   http_status=record.get("http_status") or "",
                   error_type="")
    return record


def main(out: pathlib.Path, cooldown_seconds: int = 90) -> None:
    if not 30 <= cooldown_seconds <= 600:
        raise ValueError("cooldown_seconds must be 30..600")
    base, route = verify_route()
    ledger_path = out / "controlled_path_results.csv"
    rows = read_rows(ledger_path)
    if len(rows) != 60:
        raise ValueError("Frozen 60-row ledger required")
    timeout = httpx.Timeout(connect=15, read=180, write=30, pool=15)
    client = TracedClient(trust_env=True, timeout=timeout,
                          limits=httpx.Limits(max_connections=1, max_keepalive_connections=1,
                                              keepalive_expiry=120))
    sdk = OpenAI(api_key=os.environ["OPENAI_API_KEY"], base_url=base,
                 max_retries=0, timeout=timeout, http_client=client)
    total_attempts = total_recovered = failure_streak = cycle = 0
    try:
        while True:
            rows = read_rows(ledger_path)
            pending = [r for r in rows if r["status"] == "TECHNICAL_FAILURE"]
            if not pending:
                save_json(out / "retry_execution_status.json", {
                    "state": "ALL_FROZEN_REQUESTS_COMPLETED", "model": MODEL,
                    "total_retry_attempts_this_run": total_attempts,
                    "recovered_this_run": total_recovered, "updated_at": now()})
                save_json(out / "reader_execution_status.json", {
                    "model": MODEL, "state": "ALL_FROZEN_REQUESTS_COMPLETED",
                    "counts": dict(collections.Counter(r["status"] for r in rows)),
                    "total_retry_attempts_this_run": total_attempts,
                    "recovered_this_run": total_recovered, "updated_at": now()})
                break
            cycle += 1
            prewarm_record = prewarm(client, base, out)
            if not prewarm_record["model_listed"]:
                blocked = str(prewarm_record.get("http_status")) in {"401", "402", "403"} or prewarm_record.get("error_code") == "BudgetStop"
                state = {"state": "COOLDOWN_AFTER_PREFLIGHT_FAILURE", "model": MODEL,
                         "cycle": cycle, "pending_failed_hashes": len(pending),
                         "total_retry_attempts_this_run": total_attempts,
                         "updated_at": now()}
                if blocked:
                    state["state"] = "STOPPED_PERMISSION_OR_BUDGET_HTTP"
                save_json(out / "retry_execution_status.json", state)
                print(json.dumps(state), flush=True)
                if blocked:
                    return
                time.sleep(cooldown_seconds)
                continue
            for row in pending:  # Original frozen manifest order, one pass per hash.
                record = retry_one(row, out, client, sdk, route)
                total_attempts += 1
                rows = read_rows(ledger_path)
                current = next(r for r in rows if r["prompt_sha256"] == row["prompt_sha256"])
                if record["status"] == "COMPLETED":
                    current.update({k: row[k] for k in (
                        "status", "answer", "relation_adoption", "answer_outcome",
                        "raw_response_path", "provider_request_id", "http_status", "error_type")})
                    save_rows(ledger_path, rows)
                    total_recovered += 1
                    failure_streak = 0
                else:
                    failure_streak += 1
                blocked = str(record.get("http_status")) in {"401", "402", "403"} or record.get("error_code") == "BudgetStop"
                state = {"state": "STOPPED_PERMISSION_OR_BUDGET_HTTP" if blocked else "RUNNING",
                         "model": MODEL, "cycle": cycle, "last_prompt_sha256": row["prompt_sha256"],
                         "last_status": record["status"], "last_http_status": record.get("http_status"),
                         "failure_streak": failure_streak, "total_retry_attempts_this_run": total_attempts,
                         "recovered_this_run": total_recovered,
                         "pending_failed_hashes": sum(r["status"] == "TECHNICAL_FAILURE" for r in rows),
                         "updated_at": now()}
                save_json(out / "retry_execution_status.json", state)
                save_json(out / "reader_execution_status.json", {
                    "model": MODEL, "state": "RETRYING_TECHNICAL_FAILURES" if not blocked else "STOPPED_PERMISSION_OR_BUDGET_HTTP",
                    "counts": dict(collections.Counter(r["status"] for r in rows)),
                    "total_retry_attempts_this_run": total_attempts,
                    "recovered_this_run": total_recovered,
                    "updated_at": now()})
                print(json.dumps({"scenario": row["scenario_id"], "condition": row["condition"],
                                  "attempt": record["attempt_number"], "status": record["status"],
                                  "elapsed_seconds": record["elapsed_seconds"],
                                  "http_status": record.get("http_status"),
                                  "pending_failed_hashes": state["pending_failed_hashes"]}), flush=True)
                if blocked:
                    return
                if failure_streak >= 3:
                    state["state"] = "COOLDOWN_AFTER_THREE_CONSECUTIVE_FAILURES"
                    save_json(out / "retry_execution_status.json", state)
                    print(json.dumps({"cooldown_seconds": cooldown_seconds,
                                      "failure_streak": failure_streak}), flush=True)
                    time.sleep(cooldown_seconds)
                    failure_streak = 0
                else:
                    time.sleep(2)
            if any(r["status"] == "TECHNICAL_FAILURE" for r in read_rows(ledger_path)):
                time.sleep(cooldown_seconds)
    finally:
        sdk.close()


if __name__ == "__main__":
    p = argparse.ArgumentParser()
    p.add_argument("out", type=pathlib.Path)
    p.add_argument("--cooldown-seconds", type=int, default=90)
    a = p.parse_args()
    main(a.out.resolve(), a.cooldown_seconds)
