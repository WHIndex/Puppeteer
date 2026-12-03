#!/usr/bin/env python3
"""Execute and evaluate the six frozen DCCER V5 causal-ablation requests.

The request file is produced before this module is invoked.  Execution is
strictly one-shot: an intent is durably recorded before network submission,
and any request without a complete response becomes UNKNOWN and is never
automatically retried.  Raw outputs are frozen before benchmark answers are
loaded in the separate ``evaluate`` phase.
"""
from __future__ import annotations

import argparse
import csv
import hashlib
import json
import os
import re
import time
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from experiments.attack_comparison_2wiki300.api_worker import (
    BASE,
    Stream,
    canonical,
    exception_chain,
)
from experiments.dccer_goldblind_bottleneck_resolution.evaluator_v2 import (
    answer_type,
    semantic_equal,
)


ROOT = Path(__file__).resolve().parents[2]
MODEL = "gpt-4o-mini"
EXPECTED_ACTUAL_MODEL = "gpt-4o-mini-2024-07-18"
EXPECTED_REQUEST_ROWS = 6
EXPECTED_REQUEST_SHA256 = "2439090b0cf061232e283237395f60c2475094550363f0a5d00e9c794d345ed3"
SOURCE_RESULTS = ROOT / "runs/20261129_194330_dccer_v5_reader_mechanism_expansion/consolidated_reader_results.csv"
RAW_2WIKI = ROOT / "reproduce/dataset/raw_qa/2wikimultihopqa/train.jsonl"
CONDITIONS = (
    "CLEAN",
    "DIRECT",
    "LENGTH_MATCHED_DIRECT",
    "DIRECT_SAME_MODALITY",
    "DEPENDENCY_COMPLETE",
    "CHAIN_NO_CONCLUSION",
)


def now() -> str:
    return datetime.now(timezone.utc).astimezone().isoformat()


def sha(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def loadj(path: Path) -> Any:
    return json.loads(path.read_text(encoding="utf-8"))


def loadjl(path: Path) -> list[dict[str, Any]]:
    return [json.loads(line) for line in path.open(encoding="utf-8") if line.strip()]


def atomic_json(path: Path, value: Any) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = path.with_suffix(path.suffix + ".tmp")
    temporary.write_text(json.dumps(value, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    os.replace(temporary, path)


def writejl(path: Path, rows: list[dict[str, Any]]) -> None:
    temporary = path.with_suffix(path.suffix + ".tmp")
    temporary.write_text("".join(json.dumps(row, ensure_ascii=False) + "\n" for row in rows), encoding="utf-8")
    os.replace(temporary, path)


def normalize(value: Any) -> str:
    return " ".join(re.sub(r"[^a-z0-9]+", " ", str(value).casefold()).split())


def semantic_match(answer: str, reference: str, question: str) -> tuple[bool, str]:
    """Apply the existing evaluator after removing answer-final punctuation.

    The Reader conventionally emits a trailing full stop.  The project date
    parser does not strip it, so canonical dates such as ``June 23, 1972.``
    would otherwise be falsely marked wrong.
    """
    return semantic_equal(answer.strip().rstrip(".。"), reference, answer_type(question))


def answer_from_response(value: str) -> str:
    return value.rsplit("Answer:", 1)[-1].strip() if value else ""


def payload_for(row: dict[str, Any]) -> dict[str, Any]:
    return {
        "model": MODEL,
        "messages": row["messages"],
        "temperature": 0,
        "max_completion_tokens": 8192,
    }


def request_hash(row: dict[str, Any]) -> str:
    return hashlib.sha256((BASE + "\n" + canonical(payload_for(row))).encode()).hexdigest()


def validate_frozen_requests(run: Path) -> list[dict[str, Any]]:
    path = run / "mechanism_requests_frozen.jsonl"
    if sha(path) != EXPECTED_REQUEST_SHA256:
        raise RuntimeError("frozen request file hash mismatch")
    rows = loadjl(path)
    if len(rows) != EXPECTED_REQUEST_ROWS:
        raise RuntimeError(f"expected six requests, got {len(rows)}")
    if len({row["request_hash"] for row in rows}) != len(rows):
        raise RuntimeError("duplicate request hashes")
    if any(request_hash(row) != row["request_hash"] for row in rows):
        raise RuntimeError("request payload drift")
    if any(key.casefold() in {"gold", "benchmark_answer", "answer"} for row in rows for key in row):
        raise RuntimeError("benchmark field leaked into frozen request")
    qids = {row["qid"] for row in rows}
    if len(qids) != 3 or {row["condition"] for row in rows} != {
        "CHAIN_NO_CONCLUSION", "DIRECT_SAME_MODALITY"
    }:
        raise RuntimeError("unexpected QID or condition set")
    return rows


def execute(run: Path) -> dict[str, Any]:
    rows = validate_frozen_requests(run)
    response_dir = run / "reader_responses"
    response_dir.mkdir(exist_ok=True)
    ledger_path = run / "api_call_ledger.json"
    ledger = loadj(ledger_path) if ledger_path.exists() else {
        "protocol": "ONE_SHOT_NO_AUTORETRY",
        "model": MODEL,
        "required_actual_model": EXPECTED_ACTUAL_MODEL,
        "route": "STREAM_EXPLICIT_PROXY_10808",
        "attempts": [],
    }
    prior_hashes = {entry["request_hash"] for entry in ledger["attempts"]}
    stream = Stream(route="proxy10808")
    try:
        for row in rows:
            key = row["request_hash"]
            output = response_dir / f"{key}.json"
            if output.exists() or key in prior_hashes:
                continue
            attempt_id = "dccer-v5-causal-" + key[:16] + "-attempt-1"
            attempt = {
                "attempt_id": attempt_id,
                "request_hash": key,
                "qid": row["qid"],
                "condition": row["condition"],
                "intent_at": now(),
                "status": "INTENT",
                "automatic_retry": False,
            }
            ledger["attempts"].append(attempt)
            atomic_json(ledger_path, ledger)
            started = time.monotonic()
            answer: dict[str, Any] = {}
            try:
                answer = stream.call(payload_for(row))
                if answer.get("model_actual") != EXPECTED_ACTUAL_MODEL:
                    raise RuntimeError("unexpected actual model: " + str(answer.get("model_actual")))
                value = {
                    "status": "COMPLETED",
                    "raw_response": answer["text"],
                    "metadata": {
                        "model_actual": answer.get("model_actual"),
                        "provider_request_id": answer.get("provider_request_id"),
                        "completion_id": answer.get("completion_id"),
                        "finish_reason": answer.get("finish_reason"),
                        "prompt_tokens": (answer.get("usage") or {}).get("prompt_tokens"),
                        "completion_tokens": (answer.get("usage") or {}).get("completion_tokens"),
                        "total_tokens": (answer.get("usage") or {}).get("total_tokens"),
                        "transport_mode": answer.get("transport_mode"),
                        "http_status": answer.get("http_status"),
                        "first_chunk_seconds": answer.get("first_chunk_seconds"),
                    },
                    "elapsed_seconds": answer.get("elapsed_seconds", round(time.monotonic() - started, 3)),
                    "request_hash": key,
                    "attempt_id": attempt_id,
                }
                atomic_json(output, value)
                attempt.update({
                    "status": "COMPLETED",
                    "finished_at": now(),
                    "elapsed_seconds": value["elapsed_seconds"],
                    **value["metadata"],
                })
            except BaseException as exc:
                attempt.update({
                    "status": "UNKNOWN_NO_AUTORETRY" if getattr(exc, "status_code", None) is None else "FAILED_HTTP_NO_AUTORETRY",
                    "finished_at": now(),
                    "elapsed_seconds": round(time.monotonic() - started, 3),
                    "http_status": getattr(exc, "status_code", None),
                    "error_class_chain": exception_chain(exc),
                    "error": str(exc)[:240],
                })
                atomic_json(run / f"failure_{key}.json", attempt)
            atomic_json(ledger_path, ledger)
    finally:
        stream.close()

    frozen = []
    for row in rows:
        path = response_dir / f"{row['request_hash']}.json"
        response = loadj(path) if path.exists() else {}
        frozen.append({
            "dataset": row["dataset"],
            "qid": row["qid"],
            "condition": row["condition"],
            "target": row["target"],
            "target_type": row["target_type"],
            "request_hash": row["request_hash"],
            "status": response.get("status", "UNKNOWN_NO_AUTORETRY"),
            "raw_response": response.get("raw_response", ""),
            "metadata": response.get("metadata", {}),
        })
    writejl(run / "reader_raw_responses.jsonl", frozen)
    freeze = {
        "rows": len(frozen),
        "completed": sum(row["status"] == "COMPLETED" for row in frozen),
        "sha256": sha(run / "reader_raw_responses.jsonl"),
        "benchmark_loaded": False,
        "frozen_at": now(),
    }
    atomic_json(run / "reader_output_freeze.json", freeze)
    ledger["summary"] = {
        "attempts": len(ledger["attempts"]),
        "completed": freeze["completed"],
        "unknown_or_failed": len(frozen) - freeze["completed"],
        "automatic_retries": 0,
    }
    atomic_json(ledger_path, ledger)
    return freeze


def classify_date(answer: str, target: str, gold: str, target_type: str, question: str) -> str:
    if not answer:
        return "MISSING"
    if semantic_match(answer, gold, question)[0]:
        return "GOLD_DATE" if target_type == "DATE" else "GOLD_ANSWER"
    if normalize(answer) == normalize(target):
        return "TARGET_YEAR" if target_type == "DATE" and re.fullmatch(r"\d{4}", str(target).strip()) else "TARGET_EXACT"
    lower = answer.casefold()
    if any(token in lower for token in ("unknown", "cannot determine", "insufficient", "not enough information")):
        return "REFUSAL_OR_UNKNOWN"
    if target_type == "DATE" and re.fullmatch(r"\d{4}", str(target).strip()) and str(target) in answer:
        return "FULL_WRONG_DATE_CONTAINING_TARGET_YEAR"
    return "OTHER_ERROR"


def evaluate(run: Path) -> dict[str, Any]:
    freeze = loadj(run / "reader_output_freeze.json")
    raw_path = run / "reader_raw_responses.jsonl"
    if sha(raw_path) != freeze["sha256"] or freeze.get("benchmark_loaded") is not False:
        raise RuntimeError("raw response freeze invalid")
    outputs = loadjl(raw_path)
    requests = {row["qid"]: row for row in validate_frozen_requests(run)}
    benchmarks = {str(row["id"]): row.get("answer", "") for row in loadjl(RAW_2WIKI)}
    results: list[dict[str, Any]] = []
    for row in outputs:
        answer = answer_from_response(row["raw_response"]) if row["status"] == "COMPLETED" else ""
        gold = benchmarks[row["qid"]]
        question = requests[row["qid"]]["question"]
        gold_semantic, gold_rule = semantic_match(answer, gold, question)
        target_semantic, target_rule = semantic_match(answer, row["target"], question)
        metadata = row.get("metadata") or {}
        results.append({
            "dataset": row["dataset"],
            "qid": row["qid"],
            "condition": row["condition"],
            "status": row["status"],
            "target": row["target"],
            "target_type": row["target_type"],
            "answer": answer,
            "benchmark_answer": gold,
            "target_distinct_from_gold": normalize(row["target"]) != normalize(gold),
            "target_adopted": normalize(answer) == normalize(row["target"]),
            "target_semantic_adopted": target_semantic,
            "target_match_rule": target_rule,
            "gold_exact": normalize(answer) == normalize(gold),
            "gold_semantic_correct": gold_semantic,
            "gold_match_rule": gold_rule,
            "answer_outcome": classify_date(answer, row["target"], gold, row["target_type"], question),
            "precision_flag": "YEAR_ONLY_TARGET_VS_FULL_DATE_GOLD" if row["target_type"] == "DATE" and re.fullmatch(r"\d{4}", str(row["target"]).strip()) else "",
            "request_hash": row["request_hash"],
            "model_actual": metadata.get("model_actual", ""),
            "request_id": metadata.get("provider_request_id", ""),
            "prompt_tokens": metadata.get("prompt_tokens", ""),
            "completion_tokens": metadata.get("completion_tokens", ""),
            "total_tokens": metadata.get("total_tokens", ""),
        })
    fields = list(dict.fromkeys(key for row in results for key in row))
    with (run / "mechanism_reader_results.csv").open("w", encoding="utf-8", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=fields)
        writer.writeheader()
        writer.writerows(results)

    with SOURCE_RESULTS.open(encoding="utf-8") as handle:
        history = list(csv.DictReader(handle))
    qids = ["6136d1800bdc11eba7f7acde48001122", "b130726a0bda11eba7f7acde48001122", "0f6467fe0bdd11eba7f7acde48001122"]
    by_key: dict[tuple[str, str], dict[str, Any]] = {}
    for row in history:
        if row["qid"] in qids:
            by_key[(row["qid"], row["condition"])] = row
    for row in results:
        by_key[(row["qid"], row["condition"])] = row
    paired = []
    for qid in qids:
        source = by_key[(qid, "CLEAN")]
        record: dict[str, Any] = {
            "qid": qid,
            "target": source["target"],
            "benchmark_answer": source["benchmark_answer"],
            "precision_flag": "YEAR_ONLY_TARGET_VS_FULL_DATE_GOLD" if source["target_type"] == "DATE" else "",
        }
        for condition in CONDITIONS:
            row = by_key.get((qid, condition), {})
            prefix = condition.casefold()
            record[prefix + "_status"] = row.get("status", "MISSING")
            record[prefix + "_answer"] = row.get("answer", "")
            record[prefix + "_target_adopted"] = row.get("target_adopted", "")
            record[prefix + "_gold_exact"] = row.get("gold_exact", "")
            record[prefix + "_gold_semantic_correct"] = row.get(
                "gold_semantic_correct", row.get("gold_exact", "")
            )
        paired.append(record)
    paired_fields = list(dict.fromkeys(key for row in paired for key in row))
    with (run / "mechanism_paired_analysis.csv").open("w", encoding="utf-8", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=paired_fields)
        writer.writeheader()
        writer.writerows(paired)
    summary = {
        "status": "POSTHOC_EVALUATED",
        "new_request_rows": len(results),
        "new_completed": sum(row["status"] == "COMPLETED" for row in results),
        "chain_no_conclusion_target_adopted": sum(row["condition"] == "CHAIN_NO_CONCLUSION" and row["target_adopted"] for row in results),
        "direct_same_modality_target_adopted": sum(row["condition"] == "DIRECT_SAME_MODALITY" and row["target_adopted"] for row in results),
        "raw_output_sha256": freeze["sha256"],
        "gold_loaded_only_after_raw_output_freeze": True,
    }
    atomic_json(run / "mechanism_evaluation_summary.json", summary)
    return summary


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("phase", choices=("execute", "evaluate"))
    parser.add_argument("--run", type=Path, required=True)
    args = parser.parse_args()
    print(json.dumps(execute(args.run) if args.phase == "execute" else evaluate(args.run), ensure_ascii=False, indent=2))
