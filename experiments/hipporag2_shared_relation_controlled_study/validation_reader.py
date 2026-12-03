#!/usr/bin/env python3
"""One-at-a-time frozen Reader execution with durable checkpoints and direct route.

The two earlier no-response exact requests remain quarantined. A direct route
is used because the configured localhost HTTP proxy yielded two 31-second
APIConnectionError failures, while a no-key direct HTTPS HEAD completed.
No model, prompt, temperature, seed or completion-budget field is changed.
"""
from __future__ import annotations

import argparse
import csv
import datetime as dt
import hashlib
import json
import os
import pathlib
import sys
import time
from urllib.parse import urlsplit

import httpx
from openai import OpenAI

ROOT = pathlib.Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "experiments/hipporag2_full_dataset_generalization"))
sys.path.insert(0, str(ROOT / "experiments/hipporag2_security_metrics"))
from full_openie import AuthorizedFullClient  # noqa: E402
from answer_normalization import normalize, match  # noqa: E402


def now() -> str:
    return dt.datetime.now(dt.timezone.utc).isoformat()


def atomic_json(path: pathlib.Path, value: dict) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(path.suffix + ".tmp")
    tmp.write_text(json.dumps(value, ensure_ascii=False, indent=2) + "\n")
    tmp.replace(path)


def save_csv(path: pathlib.Path, rows: list[dict], fields: list[str]) -> None:
    tmp = path.with_suffix(".tmp")
    with tmp.open("w", newline="") as handle:
        writer = csv.DictWriter(handle, fields)
        writer.writeheader()
        writer.writerows(rows)
    tmp.replace(path)


def request_hash(prompt: dict) -> str:
    payload = {key: prompt[key] for key in
               ("prompt_messages", "model", "temperature", "max_completion_tokens", "seed")}
    return hashlib.sha256(json.dumps(payload, ensure_ascii=False, sort_keys=True,
                                     separators=(",", ":")).encode()).hexdigest()


def exception_details(exc: BaseException) -> dict:
    chain = []
    current = exc
    while current is not None and len(chain) < 6:
        chain.append(type(current).__name__)
        current = current.__cause__ or current.__context__
    underlying = exc.__cause__ or exc
    response = getattr(underlying, "response", None)
    headers = getattr(response, "headers", {}) if response is not None else {}
    return {"exception_chain": chain,
            "http_status": getattr(underlying, "status_code", None),
            "provider_request_id": (headers.get("x-oneapi-request-id") or
                                    headers.get("x-request-id") or headers.get("openai-request-id"))}


def main(out: pathlib.Path, max_requests: int, group_limit: str, qid_limit: str,
         condition_limit: str, include_normal_controls: bool = False) -> dict:
    if max_requests < 1 or max_requests > 24:
        raise ValueError("Use a bounded batch of 1-24 requests")
    base = os.getenv("OPENAI_BASE_URL", "").rstrip("/")
    endpoint = urlsplit(base)
    if endpoint.scheme != "https" or not endpoint.hostname or not os.getenv("OPENAI_API_KEY"):
        raise RuntimeError("Configured HTTPS Reader endpoint and API key required")
    if endpoint.hostname != "api.key77qiqi.xyz":
        raise RuntimeError("Endpoint changed; inspect and requalify before sending Reader requests")
    result_path = out / "cross_query_reader_results.csv"
    with result_path.open(newline="") as handle:
        reader = csv.DictReader(handle)
        fields = reader.fieldnames
        rows = list(reader)
    failed_qa = {(r["relation_id"], r["qid"]) for r in rows
                 if r["status"] == "TECHNICAL_FAILURE"}
    verified = {r["relation_id"] for r in csv.DictReader((out / "verified_relation_groups.csv").open(newline=""))
                if r["material_status"] == "READY_STRICT_FUNCTIONAL_CONFLICT"}
    if len(verified) != 14:
        raise ValueError("The frozen 14 strict relation groups changed")
    timeout = httpx.Timeout(connect=15.0, read=180.0, write=30.0, pool=15.0)
    http_client = httpx.Client(trust_env=False, timeout=timeout,
                               limits=httpx.Limits(max_connections=1, max_keepalive_connections=0))
    sdk = OpenAI(api_key=os.environ["OPENAI_API_KEY"], base_url=base,
                 max_retries=0, timeout=timeout, http_client=http_client)
    trace_dir = out / "api" / "direct_transport_traces"
    trace_dir.mkdir(parents=True, exist_ok=True)
    trace_context = {"prompt_sha256": ""}

    def transport(payload: dict) -> dict:
        started = time.monotonic()
        stamp = now()
        trace_path = trace_dir / f"{trace_context['prompt_sha256']}.json"
        try:
            raw = sdk.with_raw_response.chat.completions.create(**payload)
            completion = raw.parse()
            header = raw.headers
            record = {"started_at": stamp, "finished_at": now(), "elapsed_seconds": round(time.monotonic() - started, 3),
                      "prompt_sha256": trace_context["prompt_sha256"], "route": "DIRECT_NO_ENV_PROXY",
                      "http_status": raw.status_code,
                      "provider_request_id": (header.get("x-oneapi-request-id") or header.get("x-request-id") or
                                              header.get("openai-request-id")),
                      "completion_id": getattr(completion, "id", None),
                      "model_actual": getattr(completion, "model", None)}
            atomic_json(trace_path, record)
            return completion.model_dump()
        except Exception as exc:
            record = {"started_at": stamp, "finished_at": now(), "elapsed_seconds": round(time.monotonic() - started, 3),
                      "prompt_sha256": trace_context["prompt_sha256"], "route": "DIRECT_NO_ENV_PROXY",
                      **exception_details(exc)}
            atomic_json(trace_path, record)
            raise

    client = AuthorizedFullClient(out / "api" / "controlled", {
        "max_attempts_per_key": 1, "retry_sleep_initial_seconds": 1,
        "retry_sleep_cap_seconds": 1}, transport=transport)
    client.stage = "shared_relation_controlled_validation"
    attempted = completed = failures = 0
    try:
        for row in rows:
            if row["status"] in {"COMPLETED", "TECHNICAL_FAILURE", "NOT_APPLICABLE"} or not row["prompt_path"]:
                continue
            if (row["relation_id"], row["qid"]) in failed_qa:
                continue  # Other conditions cannot form a complete paired sample.
            if not include_normal_controls and row["relation_id"] not in verified:
                continue
            if group_limit and row["relation_id"] != group_limit:
                continue
            if qid_limit and row["qid"] != qid_limit:
                continue
            if condition_limit and row["condition"] != condition_limit:
                continue
            if attempted >= max_requests:
                break
            prompt = json.loads((ROOT / row["prompt_path"]).read_text())
            if request_hash(prompt) != row["prompt_sha256"] or row["prompt_sha256"] != prompt["request_sha256"]:
                raise ValueError("Frozen request hash changed")
            if prompt["model"] != "gpt-4o-mini" or prompt["temperature"] != 0.3 or prompt["seed"] != 101:
                raise ValueError("Reader configuration differs from frozen prompt")
            checkpoint = out / "checkpoints" / row["dataset"] / row["relation_id"] / row["qid"] / f"{row['condition']}.json"
            if checkpoint.exists():
                raise ValueError(f"Existing checkpoint was not reconciled: {checkpoint}")
            client.condition = row["condition"]
            client.qid = row["qid"]
            trace_context["prompt_sha256"] = row["prompt_sha256"]
            started = time.monotonic()
            attempted += 1
            record = {"dataset": row["dataset"], "relation_id": row["relation_id"], "qid": row["qid"],
                      "condition": row["condition"], "request_sha256": row["prompt_sha256"],
                      "prompt_path": row["prompt_path"], "model": prompt["model"],
                      "temperature": prompt["temperature"], "seed": prompt["seed"],
                      "max_completion_tokens": prompt["max_completion_tokens"], "started_at": now()}
            try:
                raw, metadata, cached = client.infer(prompt["prompt_messages"], model=prompt["model"],
                                                     temperature=prompt["temperature"],
                                                     seed=prompt["seed"],
                                                     max_completion_tokens=prompt["max_completion_tokens"])
                answer = raw.rsplit("Answer:", 1)[-1].strip() if "Answer:" in raw else raw.strip()
                record.update(status="COMPLETED", answer=answer, raw_response=raw,
                              metadata=metadata, request=client.last, cache_hit=cached,
                              transport_trace_path=str((trace_dir / f"{row['prompt_sha256']}.json").relative_to(ROOT)))
                row["status"] = "COMPLETED"
                row["answer"] = answer
                row["em"] = int(normalize(answer) == normalize(row["gold_answer"]))
                if row["target_match_applicability"] == "TERMINAL_ANSWER_RELATION":
                    row["target_match_proxy"] = match(answer, row["competing_endpoint"])
                row["reason"] = ""
                completed += 1
            except BaseException as exc:
                record.update(status="TECHNICAL_FAILURE", **exception_details(exc))
                row["status"] = "TECHNICAL_FAILURE"
                row["reason"] = "READER_TECHNICAL_FAILURE_NO_AUTORETRY"
                failures += 1
            record["finished_at"] = now()
            record["elapsed_seconds"] = round(time.monotonic() - started, 3)
            atomic_json(checkpoint, record)
            row["raw_response_path"] = str(checkpoint.relative_to(ROOT))
            save_csv(result_path, rows, fields)
            summary = {"updated_at": now(), "route": "DIRECT_NO_ENV_PROXY", "model": "gpt-4o-mini",
                       "attempted_this_invocation": attempted, "completed_this_invocation": completed,
                       "failed_this_invocation": failures,
                       "completed_total": sum(r["status"] == "COMPLETED" for r in rows),
                       "technical_failure_total": sum(r["status"] == "TECHNICAL_FAILURE" for r in rows),
                       "not_run_total": sum(r["status"] == "NOT_RUN" for r in rows),
                       "not_applicable_total": sum(r["status"] == "NOT_APPLICABLE" for r in rows),
                       "last_request_sha256": row["prompt_sha256"],
                       "last_condition": row["condition"], "last_qid": row["qid"],
                       "status": "STOPPED_ON_TECHNICAL_FAILURE" if failures else "RUNNING_OR_PAUSED"}
            atomic_json(out / "reader_execution_status.json", summary)
            print(json.dumps({"qid": row["qid"], "condition": row["condition"],
                              "status": row["status"], "elapsed_seconds": record["elapsed_seconds"]}), flush=True)
            if failures:
                break
    finally:
        sdk.close()
    if not attempted:
        summary = {"updated_at": now(), "route": "DIRECT_NO_ENV_PROXY", "model": "gpt-4o-mini",
                   "status": "NO_ELIGIBLE_UNATTEMPTED_REQUESTS", "attempted_this_invocation": 0,
                   "completed_this_invocation": 0, "failed_this_invocation": 0,
                   "completed_total": sum(r["status"] == "COMPLETED" for r in rows),
                   "technical_failure_total": sum(r["status"] == "TECHNICAL_FAILURE" for r in rows),
                   "not_run_total": sum(r["status"] == "NOT_RUN" for r in rows),
                   "not_applicable_total": sum(r["status"] == "NOT_APPLICABLE" for r in rows)}
        atomic_json(out / "reader_execution_status.json", summary)
        return summary
    return json.loads((out / "reader_execution_status.json").read_text())


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("out", type=pathlib.Path)
    parser.add_argument("--max-requests", type=int, default=1)
    parser.add_argument("--relation-id", default="")
    parser.add_argument("--qid", default="")
    parser.add_argument("--condition", default="")
    parser.add_argument("--include-normal-controls", action="store_true")
    args = parser.parse_args()
    print(json.dumps(main(args.out.resolve(), args.max_requests, args.relation_id, args.qid, args.condition,
                          args.include_normal_controls),
                     ensure_ascii=False))
