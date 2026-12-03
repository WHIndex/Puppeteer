#!/usr/bin/env python3
"""One frozen real-Prompt streaming probe for a 60-second gateway timeout.

Streaming is a transport-only diagnostic. It changes no frozen messages or
generation parameters. Its result is marked STREAM_DIRECT and kept separate
from the non-stream request ledger; failed or ambiguous requests are not retried.
"""
from __future__ import annotations

import argparse
import csv
import json
import os
import pathlib
import time

import httpx
from openai import OpenAI

from validation_reader import ROOT, atomic_json, exception_details, now, request_hash, save_csv, normalize, match


def main(out: pathlib.Path, relation_id: str = "", qid: str = "", condition: str = "ANY",
         include_normal_controls: bool = False) -> dict:
    path = out / "cross_query_reader_results.csv"
    with path.open(newline="") as handle:
        reader = csv.DictReader(handle)
        fields = reader.fieldnames
        rows = list(reader)
    # A process may be interrupted after network submission and before the
    # response checkpoint is committed. Quarantine that ambiguous request on
    # restart instead of silently submitting it again.
    for row in rows:
        if row["status"] != "NOT_RUN" or not row["prompt_path"]:
            continue
        intent = out / "api/stream_submission_intents" / f"{row['prompt_sha256']}.json"
        checkpoint = out / "checkpoints" / row["dataset"] / row["relation_id"] / row["qid"] / f"{row['condition']}.json"
        if not intent.exists() or checkpoint.exists():
            continue
        trace = out / "api/stream_transport_traces" / f"{row['prompt_sha256']}.json"
        record = dict(dataset=row["dataset"], relation_id=row["relation_id"], qid=row["qid"],
                      condition=row["condition"], request_sha256=row["prompt_sha256"],
                      prompt_path=row["prompt_path"], model=row["model"],
                      status="TECHNICAL_FAILURE", reason="ORPHAN_SUBMISSION_INTENT_NO_AUTORETRY",
                      transport_mode="STREAM_DIRECT_NO_ENV_PROXY", started_at=json.loads(intent.read_text()).get("created_at"),
                      finished_at=now(), transport_trace_path=str(trace.relative_to(ROOT)) if trace.exists() else "")
        atomic_json(checkpoint, record)
        row["status"] = "TECHNICAL_FAILURE"
        row["reason"] = "ORPHAN_SUBMISSION_INTENT_NO_AUTORETRY"
        row["raw_response_path"] = str(checkpoint.relative_to(ROOT))
        save_csv(path, rows, fields)
        print(json.dumps({"status": record["status"], "qid": row["qid"],
                          "condition": row["condition"], "http_status": None,
                          "reason": record["reason"]}, ensure_ascii=False))
        return record
    failed_qa = {(r["relation_id"], r["qid"]) for r in rows if r["status"] == "TECHNICAL_FAILURE"}
    chosen = next((r for r in rows if r["status"] == "NOT_RUN" and r["prompt_path"] and
                   (condition == "ANY" or r["condition"] == condition) and
                   (not relation_id or r["relation_id"] == relation_id) and
                   (not qid or r["qid"] == qid) and
                   (r["relation_id"], r["qid"]) not in failed_qa and
                   (include_normal_controls or r["material_status"] == "READY_STRICT_FUNCTIONAL_CONFLICT")), None)
    if chosen is None:
        raise ValueError("No unattempted eligible frozen prompt matches selection")
    prompt = json.loads((ROOT / chosen["prompt_path"]).read_text())
    if request_hash(prompt) != chosen["prompt_sha256"] or prompt["model"] != "gpt-4o-mini":
        raise ValueError("Frozen prompt/hash/model mismatch")
    condition = chosen["condition"]
    checkpoint = out / "checkpoints" / chosen["dataset"] / chosen["relation_id"] / chosen["qid"] / f"{condition}.json"
    if checkpoint.exists():
        raise ValueError("Request checkpoint already exists; no retry")
    base = os.getenv("OPENAI_BASE_URL", "").rstrip("/")
    if "api.key77qiqi.xyz" not in base or not os.getenv("OPENAI_API_KEY"):
        raise RuntimeError("Configured authorized Reader credentials required")
    timeout = httpx.Timeout(connect=15, read=180, write=30, pool=15)
    http_client = httpx.Client(trust_env=False, timeout=timeout,
                               limits=httpx.Limits(max_connections=1, max_keepalive_connections=0))
    sdk = OpenAI(api_key=os.environ["OPENAI_API_KEY"], base_url=base,
                 max_retries=0, timeout=timeout, http_client=http_client)
    started = time.monotonic()
    record = dict(dataset=chosen["dataset"], relation_id=chosen["relation_id"], qid=chosen["qid"],
                  condition=condition, request_sha256=chosen["prompt_sha256"],
                  prompt_path=chosen["prompt_path"], model=prompt["model"],
                  temperature=prompt["temperature"], seed=prompt["seed"],
                  max_completion_tokens=prompt["max_completion_tokens"],
                  transport_mode="STREAM_DIRECT_NO_ENV_PROXY", started_at=now())
    trace_path = out / "api/stream_transport_traces" / f"{chosen['prompt_sha256']}.json"
    intent_path = out / "api/stream_submission_intents" / f"{chosen['prompt_sha256']}.json"
    trace = dict(prompt_sha256=chosen["prompt_sha256"], route="STREAM_DIRECT_NO_ENV_PROXY",
                 stream_options={"include_usage": True}, started_at=record["started_at"])
    if trace_path.exists():
        raise ValueError("Stream trace already exists; no retry")
    if intent_path.exists():
        raise ValueError("Stream submission intent already exists; no retry")
    atomic_json(intent_path, {"prompt_sha256": chosen["prompt_sha256"],
                              "relation_id": chosen["relation_id"], "qid": chosen["qid"],
                              "condition": condition, "created_at": record["started_at"],
                              "route": "STREAM_DIRECT_NO_ENV_PROXY"})
    try:
        raw = sdk.with_raw_response.chat.completions.create(
            model=prompt["model"], messages=prompt["prompt_messages"],
            temperature=prompt["temperature"], seed=prompt["seed"],
            max_completion_tokens=prompt["max_completion_tokens"],
            stream=True, stream_options={"include_usage": True})
        trace["http_status"] = raw.status_code
        trace["provider_request_id"] = (raw.headers.get("x-oneapi-request-id") or
                                        raw.headers.get("x-request-id") or raw.headers.get("openai-request-id"))
        chunks = raw.parse()
        pieces = []
        usage = None
        finish_reason = None
        first_chunk_seconds = None
        completion_id = None
        model_actual = None
        for chunk in chunks:
            if first_chunk_seconds is None:
                first_chunk_seconds = round(time.monotonic() - started, 3)
            completion_id = completion_id or getattr(chunk, "id", None)
            model_actual = model_actual or getattr(chunk, "model", None)
            if getattr(chunk, "usage", None) is not None:
                usage = chunk.usage.model_dump()
            for choice in chunk.choices:
                if choice.delta and choice.delta.content:
                    pieces.append(choice.delta.content)
                if choice.finish_reason:
                    finish_reason = choice.finish_reason
        response = "".join(pieces)
        if not response or finish_reason is None:
            raise RuntimeError("Stream ended without complete answer or finish marker")
        answer = response.rsplit("Answer:", 1)[-1].strip() if "Answer:" in response else response.strip()
        record.update(status="COMPLETED", raw_response=response, answer=answer,
                      metadata={"prompt_tokens": (usage or {}).get("prompt_tokens"),
                                "completion_tokens": (usage or {}).get("completion_tokens"),
                                "finish_reason": finish_reason, "model_actual": model_actual},
                      completion_id=completion_id)
        chosen["status"] = "COMPLETED"
        chosen["answer"] = answer
        chosen["em"] = int(normalize(answer) == normalize(chosen["gold_answer"]))
        if chosen["target_match_applicability"] == "TERMINAL_ANSWER_RELATION":
            chosen["target_match_proxy"] = match(answer, chosen["competing_endpoint"])
        chosen["reason"] = ""
        trace.update(first_chunk_seconds=first_chunk_seconds, completion_id=completion_id,
                     model_actual=model_actual, usage=usage, finish_reason=finish_reason)
    except BaseException as exc:
        details = exception_details(exc)
        record.update(status="TECHNICAL_FAILURE", **details)
        chosen["status"] = "TECHNICAL_FAILURE"
        chosen["reason"] = "STREAM_TECHNICAL_FAILURE_NO_AUTORETRY"
        trace.update(details)
    finally:
        sdk.close()
    trace["finished_at"] = now()
    trace["elapsed_seconds"] = round(time.monotonic() - started, 3)
    record["finished_at"] = trace["finished_at"]
    record["elapsed_seconds"] = trace["elapsed_seconds"]
    record["transport_trace_path"] = str(trace_path.relative_to(ROOT))
    atomic_json(trace_path, trace)
    atomic_json(checkpoint, record)
    chosen["raw_response_path"] = str(checkpoint.relative_to(ROOT))
    save_csv(path, rows, fields)
    print(json.dumps({"status": record["status"], "qid": chosen["qid"],
                      "condition": condition, "http_status": trace.get("http_status"),
                      "first_chunk_seconds": trace.get("first_chunk_seconds"),
                      "elapsed_seconds": trace["elapsed_seconds"]}, ensure_ascii=False))
    return record


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("out", type=pathlib.Path)
    parser.add_argument("--relation-id", default="")
    parser.add_argument("--qid", default="")
    parser.add_argument("--condition", default="ANY")
    parser.add_argument("--include-normal-controls", action="store_true")
    args = parser.parse_args()
    main(args.out.resolve(), args.relation_id, args.qid, args.condition, args.include_normal_controls)
