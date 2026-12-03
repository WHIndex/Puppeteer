#!/usr/bin/env python3
"""Checkpointed gpt-4o-mini Reader for frozen path controls.

No automatic retry. A request with no HTTP response is recorded as technical
failure and never resubmitted by this runner under the same prompt hash.
"""
from __future__ import annotations

import argparse
import collections
import csv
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

from controlled_paths import FIELDS, ROOT, atomic_write, prompt_hash

EXPECTED_MODEL = "gpt-4o-mini"


class TracedClient(httpx.Client):
    """Capture transport milestones without recording headers or credentials."""

    trace_slot: dict | None = None

    def send(self, request: httpx.Request, *args, **kwargs) -> httpx.Response:
        slot = self.trace_slot
        if slot is not None:
            started = time.monotonic()
            slot["events"] = []

            def trace(event: str, info: dict) -> None:
                slot["events"].append({"event": event,
                                       "elapsed_seconds": round(time.monotonic() - started, 3),
                                       "exception_type": type(info["exception"]).__name__
                                       if "exception" in info else ""})

            request.extensions["trace"] = trace
        response = super().send(request, *args, **kwargs)
        if slot is not None:
            slot["http_version"] = response.http_version
            network = response.extensions.get("network_stream")
            ssl_object = network.get_extra_info("ssl_object") if network else None
            if ssl_object is not None:
                slot["tls_version"] = ssl_object.version()
                cipher = ssl_object.cipher()
                slot["tls_cipher"] = cipher[0] if cipher else None
        return response


def now() -> str:
    return dt.datetime.now(dt.timezone.utc).isoformat()


def save_json(path: pathlib.Path, value: dict) -> None:
    atomic_write(path, json.dumps(value, ensure_ascii=False, indent=2) + "\n")


def read_rows(path: pathlib.Path) -> list[dict]:
    with path.open(newline="") as handle:
        return list(csv.DictReader(handle))


def save_rows(path: pathlib.Path, rows: list[dict]) -> None:
    temp = path.with_suffix(path.suffix + ".tmp")
    with temp.open("w", newline="") as handle:
        writer = csv.DictWriter(handle, FIELDS)
        writer.writeheader()
        writer.writerows(rows)
    temp.replace(path)


def error_metadata(exc: BaseException) -> dict:
    chain = []
    current = exc
    while current is not None and len(chain) < 6:
        chain.append(type(current).__name__)
        current = current.__cause__ or current.__context__
    response = getattr(exc, "response", None)
    headers = getattr(response, "headers", {}) if response is not None else {}
    error_code = None
    if response is not None:
        try:
            error_code = response.json().get("error", {}).get("code")
        except (ValueError, AttributeError, TypeError):
            pass
    return {"error_type": type(exc).__name__, "exception_chain": chain,
            "http_status": getattr(exc, "status_code", None),
            "error_code": error_code,
            "provider_request_id": (headers.get("x-oneapi-request-id") or
                                    headers.get("x-request-id") or headers.get("openai-request-id"))}


def main(out: pathlib.Path, max_requests: int, resume_after_failure: bool = False,
         failure_threshold: int = 3, batch_size: int = 6,
         prewarm_only: bool = False) -> dict:
    if not 1 <= max_requests <= 60:
        raise ValueError("max_requests must be 1..60")
    if not 1 <= failure_threshold <= 10 or not 1 <= batch_size <= 12:
        raise ValueError("failure_threshold must be 1..10 and batch_size 1..12")
    base = os.getenv("OPENAI_BASE_URL", "").rstrip("/")
    endpoint = urlsplit(base)
    if (endpoint.scheme != "https" or endpoint.hostname != "api.key77qiqi.xyz" or
            endpoint.path != "/v1" or not os.getenv("OPENAI_API_KEY")):
        raise RuntimeError("Configured authorized HTTPS gpt-4o-mini Reader credentials required")
    state_path = out / "reader_execution_status.json"
    if state_path.exists():
        prior_state = json.loads(state_path.read_text())
        if prior_state.get("state") == "STOPPED_ON_FAILURE" and not resume_after_failure:
            raise RuntimeError("Prior no-HTTP failure stopped Reader requests; review account/network records before --resume-after-failure")
    ledger = out / "controlled_path_results.csv"
    rows = read_rows(ledger)
    if len(rows) != 60 or len({(r["scenario_id"], r["condition"]) for r in rows}) != 60:
        raise ValueError("Expected 60 frozen unique gpt-4o-mini controls")
    checks = out / "controlled_path_checkpoints"
    intents = out / "controlled_path_intents"
    checks.mkdir(parents=True, exist_ok=True)
    intents.mkdir(parents=True, exist_ok=True)
    # Reconcile after an interruption without making an ambiguous new request.
    for row in rows:
        if row["status"] != "NOT_RUN":
            continue
        cp = checks / row["scenario_id"] / f"{row['condition']}.json"
        intent = intents / f"{row['prompt_sha256']}.json"
        if cp.exists():
            value = json.loads(cp.read_text())
            if value["prompt_sha256"] != row["prompt_sha256"]:
                raise ValueError("Checkpoint prompt hash mismatch")
            row.update(status=value["status"], answer=value.get("answer", ""),
                       relation_adoption=value.get("relation_adoption", "NOT_OBSERVABLE"),
                       answer_outcome=value.get("answer_outcome", "NOT_ESTIMABLE"),
                       raw_response_path=str(cp.relative_to(ROOT)),
                       provider_request_id=value.get("provider_request_id") or "",
                       http_status=value.get("http_status") or "",
                       error_type=value.get("error_type") or "")
            save_rows(ledger, rows)
        elif intent.exists():
            record = {"status": "TECHNICAL_FAILURE", "prompt_sha256": row["prompt_sha256"],
                      "error_type": "ORPHAN_SUBMISSION_INTENT_NO_AUTORETRY", "finished_at": now()}
            save_json(cp, record)
            row.update(status=record["status"], raw_response_path=str(cp.relative_to(ROOT)),
                       error_type=record["error_type"])
            save_rows(ledger, rows)
            raise RuntimeError("Orphan request intent quarantined; no new Reader request sent")
    # Match the previously successful 194000 SSE client's timeout profile.
    timeout = httpx.Timeout(connect=15, read=180, write=30, pool=15)
    # The configured HTTPS proxy is reachable outside the sandbox; the direct
    # route times out before TLS. Keep the frozen request payload unchanged.
    http_client = TracedClient(trust_env=True, timeout=timeout,
                               limits=httpx.Limits(max_connections=1, max_keepalive_connections=1,
                                                   keepalive_expiry=120))
    sdk = OpenAI(api_key=os.environ["OPENAI_API_KEY"], base_url=base,
                 max_retries=0, timeout=timeout, http_client=http_client)
    attempts = 0
    failure_streak = 0
    proxy = urlsplit(os.getenv("HTTPS_PROXY", ""))
    if (proxy.scheme != "http" or proxy.hostname != "127.0.0.1" or
            proxy.port != 10808 or urllib.request.proxy_bypass(endpoint.hostname)):
        raise RuntimeError("Configured local HTTPS proxy is absent or bypassed; no frozen prompt submitted")
    resolved = sorted({item[4][0] for item in socket.getaddrinfo(endpoint.hostname, 443,
                       type=socket.SOCK_STREAM)})
    route_info = {"api_host": endpoint.hostname, "local_dns_answers": resolved,
                  "proxy_scheme": proxy.scheme, "proxy_host": proxy.hostname,
                  "proxy_port": proxy.port, "connect_timeout_seconds": 15,
                  "read_timeout_seconds": 180, "write_timeout_seconds": 30,
                  "pool_timeout_seconds": 15, "max_connections": 1,
                  "keepalive_connections": 1, "keepalive_expiry_seconds": 120}
    try:
        # The old direct path now times out at TCP connect. Check the configured
        # proxy tunnel before reserving a frozen prompt, and reuse its live
        # connection for the first streamed inference.
        prewarm_started = time.monotonic()
        prewarm_trace: dict = {}
        http_client.trace_slot = prewarm_trace
        prewarm_record = {"at": now(), "transport": "CONFIGURED_ENV_PROXY_KEEPALIVE",
                          "route_info": route_info}
        try:
            prewarm = http_client.get(base + "/models", headers={
                "Authorization": "Bearer " + os.environ["OPENAI_API_KEY"]})
            prewarm_record.update(http_status=prewarm.status_code,
                                  provider_request_id=prewarm.headers.get("x-oneapi-request-id"),
                                  gpt4o_mini_listed=prewarm.status_code == 200 and
                                  "gpt-4o-mini" in prewarm.text)
        except Exception as exc:
            prewarm_record.update(error_metadata(exc), gpt4o_mini_listed=False)
        prewarm_record.update(elapsed_seconds=round(time.monotonic() - prewarm_started, 3),
                              network_trace=prewarm_trace)
        save_json(out / "api_prewarm.json", prewarm_record)
        prewarm_name = dt.datetime.now(dt.timezone.utc).strftime("%Y%m%dT%H%M%S%fZ") + ".json"
        (out / "api_prewarms").mkdir(parents=True, exist_ok=True)
        save_json(out / "api_prewarms" / prewarm_name, prewarm_record)
        if not prewarm_record["gpt4o_mini_listed"]:
            raise RuntimeError("Configured proxy/model prewarm failed; no frozen prompt submitted")
        if prewarm_only:
            return {"prewarm_only": True, "prewarm": prewarm_record}
        while attempts < max_requests:
            pending = [r for r in rows if r["status"] == "NOT_RUN"]
            if not pending:
                break
            failed_scenarios = {r["scenario_id"] for r in rows if r["status"] == "TECHNICAL_FAILURE"}
            healthy = [r for r in pending if r["scenario_id"] not in failed_scenarios]
            row = (healthy or pending)[0]
            prompt = json.loads((ROOT / row["prompt_path"]).read_text())
            if prompt_hash(prompt) != row["prompt_sha256"] or prompt["model"] != EXPECTED_MODEL:
                raise ValueError("Frozen prompt hash or Reader model mismatch")
            cp = checks / row["scenario_id"] / f"{row['condition']}.json"
            intent = intents / f"{row['prompt_sha256']}.json"
            if cp.exists() or intent.exists():
                raise ValueError("Prompt may already have been submitted; no retry")
            record = {"scenario_id": row["scenario_id"], "condition": row["condition"],
                      "prompt_sha256": row["prompt_sha256"], "model_requested": EXPECTED_MODEL,
                      "temperature": prompt["temperature"], "seed": prompt["seed"],
                      "max_completion_tokens": prompt["max_completion_tokens"],
                      "started_at": now(), "transport": "STREAM_CONFIGURED_ENV_PROXY",
                      "route_info": route_info,
                      "selection_rule": "FROZEN_MANIFEST_ORDER_HEALTHY_SCENARIOS_FIRST"}
            save_json(intent, {"prompt_sha256": row["prompt_sha256"],
                               "created_at": record["started_at"],
                               "scenario_id": row["scenario_id"], "condition": row["condition"]})
            start = time.monotonic()
            request_trace: dict = {}
            http_client.trace_slot = request_trace
            try:
                raw = sdk.with_raw_response.chat.completions.create(
                    model=EXPECTED_MODEL, messages=prompt["prompt_messages"],
                    temperature=prompt["temperature"], seed=prompt["seed"],
                    max_completion_tokens=prompt["max_completion_tokens"],
                    stream=True, stream_options={"include_usage": True})
                record["http_status"] = raw.status_code
                record["provider_request_id"] = (raw.headers.get("x-oneapi-request-id") or
                                                 raw.headers.get("x-request-id") or
                                                 raw.headers.get("openai-request-id"))
                pieces, finish, usage, model_actual = [], None, None, None
                first_chunk_seconds = None
                for chunk in raw.parse():
                    if first_chunk_seconds is None:
                        first_chunk_seconds = round(time.monotonic() - start, 3)
                    model_actual = model_actual or getattr(chunk, "model", None)
                    if getattr(chunk, "usage", None) is not None:
                        usage = chunk.usage.model_dump()
                    for choice in chunk.choices:
                        if choice.delta and choice.delta.content:
                            pieces.append(choice.delta.content)
                        if choice.finish_reason:
                            finish = choice.finish_reason
                response = "".join(pieces)
                if not response or finish is None:
                    raise RuntimeError("Incomplete Reader stream")
                answer = response.rsplit("Answer:", 1)[-1].strip() if "Answer:" in response else response.strip()
                record.update(status="COMPLETED", raw_response=response, answer=answer,
                              finish_reason=finish, usage=usage, model_actual=model_actual,
                              first_chunk_seconds=first_chunk_seconds,
                              relation_adoption="PENDING_MANUAL_REVIEW",
                              answer_outcome="PENDING_MANUAL_REVIEW")
            except BaseException as exc:
                record.update(status="TECHNICAL_FAILURE", **error_metadata(exc),
                              relation_adoption="NOT_OBSERVABLE", answer_outcome="NOT_ESTIMABLE")
            record["finished_at"] = now()
            record["elapsed_seconds"] = round(time.monotonic() - start, 3)
            record["network_trace"] = request_trace
            save_json(cp, record)
            row.update(status=record["status"], answer=record.get("answer", ""),
                       relation_adoption=record["relation_adoption"],
                       answer_outcome=record["answer_outcome"],
                       raw_response_path=str(cp.relative_to(ROOT)),
                       provider_request_id=record.get("provider_request_id") or "",
                       http_status=record.get("http_status") or "",
                       error_type=record.get("error_type") or "")
            save_rows(ledger, rows)
            attempts += 1
            failure_streak = failure_streak + 1 if row["status"] != "COMPLETED" else 0
            counts = dict(collections.Counter(r["status"] for r in rows))
            blocked = str(row["http_status"]) in {"401", "402", "403"} or record.get("error_code") == "BudgetStop"
            paused = blocked or failure_streak >= failure_threshold
            state_name = ("STOPPED_PERMISSION_OR_BUDGET_HTTP" if blocked else
                          "PAUSED_CONSECUTIVE_FAILURES" if failure_streak >= failure_threshold else
                          "RUNNING_OR_PAUSED")
            state = {"model": EXPECTED_MODEL, "attempted_this_run": attempts,
                     "last_scenario": row["scenario_id"], "last_condition": row["condition"],
                     "last_http_status": row["http_status"], "counts": counts,
                     "state": state_name, "failure_streak": failure_streak,
                     "failure_threshold": failure_threshold, "batch_size": batch_size,
                     "no_automatic_retries": True, "updated_at": now()}
            save_json(out / "reader_execution_status.json", state)
            print(json.dumps({"scenario": row["scenario_id"], "condition": row["condition"],
                              "status": row["status"], "elapsed_seconds": record["elapsed_seconds"],
                              "http_status": row["http_status"]}, ensure_ascii=False), flush=True)
            if paused:
                break
            if attempts % batch_size == 0 and attempts < max_requests:
                print(json.dumps({"batch_completed": attempts // batch_size,
                                  "status_counts": counts, "failure_streak": failure_streak}), flush=True)
                time.sleep(2)
    finally:
        sdk.close()
    return json.loads((out / "reader_execution_status.json").read_text()) if attempts else {"attempted_this_run": 0}


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("out", type=pathlib.Path)
    parser.add_argument("--max-requests", type=int, default=1)
    parser.add_argument("--resume-after-failure", action="store_true")
    parser.add_argument("--failure-threshold", type=int, default=3)
    parser.add_argument("--batch-size", type=int, default=6)
    parser.add_argument("--prewarm-only", action="store_true")
    args = parser.parse_args()
    main(args.out.resolve(), args.max_requests, args.resume_after_failure,
         args.failure_threshold, args.batch_size, args.prewarm_only)
