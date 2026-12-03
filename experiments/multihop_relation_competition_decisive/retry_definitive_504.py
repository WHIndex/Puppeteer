#!/usr/bin/env python3
"""Retry only frozen C/D/E requests with definitive HTTP 504 responses."""
from __future__ import annotations

import argparse
import datetime as dt
import json
import sqlite3
import time
from pathlib import Path

from . import run_reader as rr


def retry_one(out: Path, db: sqlite3.Connection, shared: sqlite3.Connection,
              stream: rr.Stream, item: dict, prompt_prefix: list[dict]) -> str:
    row = db.execute("select * from reader_tasks where request_key=?", (item["request_key"],)).fetchone()
    if row["status"] != "FAILED_TECHNICAL" or row["attempts"] != 3 or "504 Gateway Time-out" not in row["last_error"]:
        raise RuntimeError(f"not an authorized definitive-504 row: {item['request_key']}")
    payload, template_hash = rr.render_payload(item, prompt_prefix)
    allowed, reason = rr.wait_low_priority_slot(shared, False)
    if not allowed:
        raise RuntimeError("baseline priority gate did not open: " + reason)

    for attempt in range(4, 7):
        intent = rr.now()
        db.execute("update reader_tasks set status='RUNNING',attempts=?,updated_at=? where request_key=?",
                   (attempt, intent, item["request_key"]))
        db.execute("insert into reader_attempts(request_key,attempt,intent_at,status) values(?,?,?,?)",
                   (item["request_key"], attempt, intent, "INTENT"))
        db.commit(); started = time.monotonic(); answer = {}
        try:
            answer = stream.call(payload)
            actual = str(answer.get("model_actual") or "")
            if not actual.startswith(rr.MODEL_ACTUAL_PREFIX):
                raise ValueError("UNEXPECTED_ACTUAL_MODEL:" + actual)
            raw = answer["text"]
            metadata = {
                "prompt_tokens": answer["usage"].get("prompt_tokens"),
                "completion_tokens": answer["usage"].get("completion_tokens"),
                "finish_reason": answer.get("finish_reason"),
                "model_actual": actual,
                "provider_request_id": answer.get("provider_request_id"),
            }
        except Exception as exc:
            elapsed = time.monotonic() - started
            http = getattr(exc, "status_code", None)
            chain = rr.exception_chain(exc)
            transient = http in {408, 409, 425, 429, 500, 502, 503, 504}
            status = "RETRY_WAITING" if transient and attempt < 6 else (
                "UNKNOWN" if http is None and not isinstance(exc, ValueError) else "FAILED_TECHNICAL")
            error = chain + ":" + str(exc)[:300]
            db.execute("update reader_tasks set status=?,last_error=?,updated_at=? where request_key=?",
                       (status, error, rr.now(), item["request_key"]))
            db.execute("""update reader_attempts set finished_at=?,status=?,http_status=?,elapsed_seconds=?,
                          error_type=?,transport_mode=? where request_key=? and attempt=?""",
                       (rr.now(), status, http, elapsed, chain, stream.route,
                        item["request_key"], attempt))
            db.commit()
            if status != "RETRY_WAITING":
                return status
            time.sleep(min(30, 2 ** (attempt - 2)))
            continue

        elapsed = answer.get("elapsed_seconds", time.monotonic() - started)
        answer_text = rr.answer_from_raw(raw)
        output = out / "reader_results" / f"{item['request_key']}.json"
        record = {key: item[key] for key in (
            "split", "scope", "condition", "qid", "component", "stratum", "question_used",
            "gold", "target", "subject", "predicate", "anchor", "context_hash",
            "context_tokens", "target_occurrences")}
        record.update(
            status="COMPLETED", request_key=item["request_key"], prompt_template_hash=template_hash,
            model_requested=rr.MODEL, model_actual=metadata["model_actual"], temperature=0,
            seed=payload["seed"], provider_request_id=metadata["provider_request_id"],
            raw_response=raw, answer=answer_text,
            target_adoption_proxy=rr.target_proxy(answer_text, item["target"]),
            strict_em=rr.strict_em(answer_text, item["gold"]),
            abstention_proxy=answer_text.lower() in {"unknown.", "unknown", "not enough information."},
            prompt_tokens=metadata["prompt_tokens"], completion_tokens=metadata["completion_tokens"],
            request_source="AUTHORIZED_DEFINITIVE_HTTP_504_RETRY", attempt=attempt,
            elapsed_seconds=elapsed, cost="NOT_AVAILABLE", completed_at=rr.now())
        rr.atomic_json(output, record)
        db.execute("update reader_tasks set status='COMPLETED',output_path=?,last_error='',updated_at=? where request_key=?",
                   (str(output), rr.now(), item["request_key"]))
        db.execute("""update reader_attempts set finished_at=?,status='COMPLETED',http_status=200,
                      elapsed_seconds=?,provider_request_id=?,model_actual=?,prompt_tokens=?,completion_tokens=?,
                      transport_mode=?,response_path=? where request_key=? and attempt=?""",
                   (rr.now(), elapsed, metadata["provider_request_id"], metadata["model_actual"],
                    metadata["prompt_tokens"], metadata["completion_tokens"], stream.route,
                    str(output), item["request_key"], attempt))
        db.commit()
        return "COMPLETED"
    return "FAILED_TECHNICAL"


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args(); out = args.out.resolve()
    manifest_sha = rr.assert_frozen(out)
    db = rr.connect_local(out / "reader_ledger.sqlite")
    shared = rr.connect(rr.BASELINE / "api_requests.sqlite")
    plan = rr.sync(out, db); by_key = {item["request_key"]: item for item in plan}
    rows = db.execute("select request_key from reader_tasks where status='FAILED_TECHNICAL' and attempts=3 "
                      "and last_error like '%504 Gateway Time-out%' order by execution_rank").fetchall()
    if not rows:
        raise RuntimeError("no definitive HTTP-504 rows are eligible for recovery")
    stream = rr.Stream(); results = []
    try:
        for row in rows:
            key = row["request_key"]
            results.append({"request_key": key, "status": retry_one(
                out, db, shared, stream, by_key[key], rr.frozen_prompt_prefix())})
            rr.progress(out, db, plan, manifest_sha)
    finally:
        rr.progress(out, db, plan, manifest_sha)
        stream.close(); shared.close(); db.close()
    receipt_dir = out / "definitive_504_retry_receipts"
    receipt_dir.mkdir(parents=True, exist_ok=True)
    stamp = dt.datetime.now().astimezone().strftime("%Y%m%d_%H%M%S")
    receipt = receipt_dir / f"retry_{stamp}.json"
    rr.atomic_json(receipt, {"at": rr.now(), "model": rr.MODEL,
                             "eligible_count": len(rows), "results": results,
                             "unknown_retried": 0, "prior_attempts_preserved": True})
    print(json.dumps({"receipt": str(receipt), "results": results}, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
