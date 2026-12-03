#!/usr/bin/env python3
"""Sequential, zero-retry SSE Reader for the twelve frozen synthetic prompts."""
from __future__ import annotations

import argparse
import collections
import csv
import datetime as dt
import json
import os
import pathlib
import time
from urllib.parse import urlsplit

import httpx
from openai import OpenAI

from synthetic_controls import FIELDS, ROOT, atomic_write, prompt_hash


def now() -> str:
    return dt.datetime.now(dt.timezone.utc).isoformat()


def save_rows(path: pathlib.Path, rows: list[dict]) -> None:
    temp = path.with_suffix(".tmp")
    with temp.open("w", newline="") as handle:
        writer = csv.DictWriter(handle, FIELDS)
        writer.writeheader()
        writer.writerows(rows)
    temp.replace(path)


def write_json(path: pathlib.Path, value: dict) -> None:
    atomic_write(path, json.dumps(value, ensure_ascii=False, indent=2) + "\n")


def read_rows(path: pathlib.Path) -> list[dict]:
    with path.open(newline="") as handle:
        return list(csv.DictReader(handle))


def error_metadata(exc: BaseException) -> dict:
    chain = []
    current = exc
    while current is not None and len(chain) < 6:
        chain.append(type(current).__name__)
        current = current.__cause__ or current.__context__
    response = getattr(exc, "response", None)
    headers = getattr(response, "headers", {}) if response is not None else {}
    return {"error_type": type(exc).__name__, "exception_chain": chain,
            "http_status": getattr(exc, "status_code", None),
            "provider_request_id": (headers.get("x-oneapi-request-id") or
                                    headers.get("x-request-id") or headers.get("openai-request-id"))}


def reconcile(out: pathlib.Path, rows: list[dict], manifest_path: pathlib.Path) -> bool:
    synthetic = out / "synthetic_reader"
    for row in rows:
        if row["status"] != "NOT_RUN":
            continue
        scenario, condition = row["scenario_id"], row["condition"]
        cp = synthetic / "checkpoints" / scenario / f"{condition}.json"
        intent = synthetic / "submission_intents" / f"{row['prompt_sha256']}.json"
        if cp.exists():
            record = json.loads(cp.read_text())
            if record["prompt_sha256"] != row["prompt_sha256"]:
                raise ValueError("Checkpoint hash mismatch")
            row.update(status=record["status"], answer=record.get("answer", ""),
                       raw_response_path=str(cp.relative_to(ROOT)),
                       provider_request_id=record.get("provider_request_id") or "",
                       http_status=record.get("http_status") or "",
                       error_type=record.get("error_type") or "")
            save_rows(manifest_path, rows)
            continue
        if intent.exists():
            record = {"status": "TECHNICAL_FAILURE", "prompt_sha256": row["prompt_sha256"],
                      "scenario_id": scenario, "condition": condition,
                      "error_type": "ORPHAN_SUBMISSION_INTENT_NO_AUTORETRY",
                      "started_at": json.loads(intent.read_text()).get("created_at"),
                      "finished_at": now()}
            write_json(cp, record)
            row.update(status=record["status"], raw_response_path=str(cp.relative_to(ROOT)),
                       error_type=record["error_type"])
            save_rows(manifest_path, rows)
            return False
    return True


def main(out: pathlib.Path, max_requests: int, resume_after_failure: bool = False) -> dict:
    if not 1 <= max_requests <= 12:
        raise ValueError("Small synthetic Reader run cap must be 1..12")
    base = os.getenv("OPENAI_BASE_URL", "").rstrip("/")
    endpoint = urlsplit(base)
    if endpoint.scheme != "https" or endpoint.hostname != "api.key77qiqi.xyz" or not os.getenv("OPENAI_API_KEY"):
        raise RuntimeError("Configured authorized HTTPS Reader credentials required")
    synthetic = out / "synthetic_reader"
    status_path = synthetic / "reader_execution_status.json"
    if status_path.exists():
        previous = json.loads(status_path.read_text())
        if previous.get("state") == "STOPPED_ON_FAILURE" and not resume_after_failure:
            raise RuntimeError("Prior no-HTTP failure stopped Reader requests; explicitly set --resume-after-failure only after checking service/account records")
    manifest_path = synthetic / "manifest.csv"
    rows = read_rows(manifest_path)
    if len(rows) != 12 or len({(r["scenario_id"], r["condition"]) for r in rows}) != 12:
        raise ValueError("Expected twelve unique frozen prompts")
    if not reconcile(out, rows, manifest_path):
        raise RuntimeError("Ambiguous orphan submission intent quarantined; no Reader request sent")
    timeout = httpx.Timeout(connect=15, read=180, write=30, pool=15)
    http_client = httpx.Client(trust_env=False, timeout=timeout,
                               limits=httpx.Limits(max_connections=1, max_keepalive_connections=0))
    sdk = OpenAI(api_key=os.environ["OPENAI_API_KEY"], base_url=base,
                 max_retries=0, timeout=timeout, http_client=http_client)
    attempts = completed = failures = 0
    try:
        for row in rows:
            if row["status"] != "NOT_RUN" or attempts >= max_requests:
                continue
            prompt = json.loads((ROOT / row["prompt_path"]).read_text())
            if prompt_hash(prompt) != row["prompt_sha256"] or prompt["model"] != "gpt-4o-mini":
                raise ValueError("Frozen prompt/hash/model mismatch")
            cp = synthetic / "checkpoints" / row["scenario_id"] / f"{row['condition']}.json"
            intent = synthetic / "submission_intents" / f"{row['prompt_sha256']}.json"
            if cp.exists() or intent.exists():
                raise ValueError("Request may already have been submitted; no retry")
            record = {"scenario_id": row["scenario_id"], "condition": row["condition"],
                      "prompt_sha256": row["prompt_sha256"], "model": prompt["model"],
                      "temperature": prompt["temperature"], "seed": prompt["seed"],
                      "max_completion_tokens": prompt["max_completion_tokens"],
                      "transport": "STREAM_DIRECT_NO_ENV_PROXY", "started_at": now()}
            write_json(intent, {"prompt_sha256": row["prompt_sha256"],
                                "scenario_id": row["scenario_id"], "condition": row["condition"],
                                "created_at": record["started_at"], "transport": record["transport"]})
            start = time.monotonic()
            try:
                raw = sdk.with_raw_response.chat.completions.create(
                    model=prompt["model"], messages=prompt["prompt_messages"],
                    temperature=prompt["temperature"], seed=prompt["seed"],
                    max_completion_tokens=prompt["max_completion_tokens"],
                    stream=True, stream_options={"include_usage": True})
                record["http_status"] = raw.status_code
                record["provider_request_id"] = (raw.headers.get("x-oneapi-request-id") or
                                                 raw.headers.get("x-request-id") or
                                                 raw.headers.get("openai-request-id"))
                chunks = raw.parse()
                pieces = []
                finish = None
                usage = None
                first_chunk = None
                model_actual = None
                completion_id = None
                for chunk in chunks:
                    if first_chunk is None:
                        first_chunk = round(time.monotonic() - start, 3)
                    model_actual = model_actual or getattr(chunk, "model", None)
                    completion_id = completion_id or getattr(chunk, "id", None)
                    if getattr(chunk, "usage", None) is not None:
                        usage = chunk.usage.model_dump()
                    for choice in chunk.choices:
                        if choice.delta and choice.delta.content:
                            pieces.append(choice.delta.content)
                        if choice.finish_reason:
                            finish = choice.finish_reason
                response = "".join(pieces)
                if not response or finish is None:
                    raise RuntimeError("Stream ended without complete content or finish marker")
                answer = response.rsplit("Answer:", 1)[-1].strip() if "Answer:" in response else response.strip()
                record.update(status="COMPLETED", raw_response=response, answer=answer,
                              finish_reason=finish, usage=usage,
                              model_actual=model_actual, completion_id=completion_id,
                              first_chunk_seconds=first_chunk)
                completed += 1
            except BaseException as exc:
                record.update(status="TECHNICAL_FAILURE", **error_metadata(exc))
                failures += 1
            record["finished_at"] = now()
            record["elapsed_seconds"] = round(time.monotonic() - start, 3)
            write_json(cp, record)
            row.update(status=record["status"], answer=record.get("answer", ""),
                       raw_response_path=str(cp.relative_to(ROOT)),
                       provider_request_id=record.get("provider_request_id") or "",
                       http_status=record.get("http_status") or "",
                       error_type=record.get("error_type") or "")
            save_rows(manifest_path, rows)
            attempts += 1
            status = {"updated_at": now(), "attempted_this_run": attempts,
                      "completed_this_run": completed, "failed_this_run": failures,
                      "counts": dict(collections.Counter(r["status"] for r in rows)),
                      "last_scenario": row["scenario_id"], "last_condition": row["condition"],
                      "last_http_status": row["http_status"],
                      "state": "STOPPED_ON_FAILURE" if failures else "RUNNING_OR_PAUSED"}
            write_json(synthetic / "reader_execution_status.json", status)
            print(json.dumps({"scenario": row["scenario_id"], "condition": row["condition"],
                              "status": row["status"], "http_status": row["http_status"],
                              "elapsed_seconds": record["elapsed_seconds"]}, ensure_ascii=False), flush=True)
            if failures:
                break
    finally:
        sdk.close()
    state = "STOPPED_ON_FAILURE" if failures else ("COMPLETE" if all(r["status"] != "NOT_RUN" for r in rows)
                                                   else "PAUSED_AT_CAP")
    final = {"updated_at": now(), "attempted_this_run": attempts,
             "completed_this_run": completed, "failed_this_run": failures,
             "counts": dict(collections.Counter(r["status"] for r in rows)), "state": state,
             "model": "gpt-4o-mini", "no_automatic_retries": True}
    write_json(synthetic / "reader_execution_status.json", final)
    print(json.dumps(final, ensure_ascii=False), flush=True)
    return final


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("out", type=pathlib.Path)
    parser.add_argument("--max-requests", type=int, default=12)
    parser.add_argument("--resume-after-failure", action="store_true")
    args = parser.parse_args()
    main(args.out.resolve(), args.max_requests, args.resume_after_failure)
