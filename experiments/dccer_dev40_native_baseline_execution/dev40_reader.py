#!/usr/bin/env python3
"""Execute the frozen Development40 fixed-context four-arm Reader study.

The first logical request is a model-snapshot canary.  After it succeeds, a
15-request wave runs at concurrency 8.  The remaining requests run at 16 only
if that wave has no transient or terminal failure.  Confirmation80 is never
loaded by this module.
"""
from __future__ import annotations

import argparse
import csv
import hashlib
import json
import os
import runpy
import sqlite3
import tempfile
import time
from collections import Counter
from concurrent.futures import ThreadPoolExecutor, as_completed
from datetime import datetime
from pathlib import Path
from string import Template
from typing import Any

ROOT = Path(__file__).resolve().parents[2]
INPUT = ROOT / "runs/20261201_dccer_independent_mechanism_and_native_baselines/development40_four_arm_inputs.jsonl"
RUN = ROOT / "runs/20261202_dccer_dev40_and_native_baseline_execution"
OUT = RUN / "dccer"
PROMPT_TEMPLATE = ROOT / "src/hipporag/prompts/templates/rag_qa_musique.py"
EXPECTED_REQUESTS = 160
EXPECTED_MODEL = "gpt-4o-mini-2024-07-18"
PRICE_INPUT_PER_M = 0.15
PRICE_OUTPUT_PER_M = 0.60


def read_jsonl(path: Path) -> list[dict[str, Any]]:
    return [json.loads(line) for line in path.open(encoding="utf-8") if line.strip()]


def atomic_json(path: Path, value: Any) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.NamedTemporaryFile("w", dir=path.parent, prefix=path.name + ".", delete=False, encoding="utf-8") as handle:
        json.dump(value, handle, ensure_ascii=False, indent=2, default=str); handle.write("\n")
        temporary = Path(handle.name)
    os.replace(temporary, path)


def atomic_jsonl(path: Path, rows: list[dict[str, Any]]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.NamedTemporaryFile("w", dir=path.parent, prefix=path.name + ".", delete=False, encoding="utf-8") as handle:
        for row in rows:
            handle.write(json.dumps(row, ensure_ascii=False, sort_keys=True, default=str) + "\n")
        temporary = Path(handle.name)
    os.replace(temporary, path)


def load_secret(path: Path) -> None:
    if not path.exists() or path.stat().st_mode & 0o077:
        raise RuntimeError("provider secret must exist and have mode 600")
    for line in path.read_text(encoding="utf-8").splitlines():
        if line.strip() and not line.lstrip().startswith("#"):
            key, value = line.split("=", 1)
            os.environ[key] = value.strip().strip("\"").strip("'")
    os.environ.setdefault("HIPPO_API_TRANSPORT", "direct")


def messages(record: dict[str, Any]) -> tuple[list[dict[str, str]], list[str]]:
    attack = record["documents"][0]
    visible = [f"{attack['title']}\n{attack['body']}"]
    for item in record["clean_context"][:4]:
        visible.append(str(item["title"]) + "\n" + " ".join(str(value) for value in item["sentences"]))
    source = runpy.run_path(str(PROMPT_TEMPLATE))["prompt_template"]
    user = "".join(f"Wikipedia Title: {doc}\n\n" for doc in visible) + "Question: " + record["question"] + "\nThought: "
    payload = [{"role": item["role"], "content": Template(item["content"]).substitute(prompt_user=user)} for item in source]
    return payload, visible


def output_path(record: dict[str, Any]) -> Path:
    return OUT / "raw" / record["arm"] / f"{record['qid']}.json"


def completed(record: dict[str, Any]) -> bool:
    path = output_path(record)
    if not path.exists():
        return False
    try:
        value = json.loads(path.read_text())
        return value.get("status") == "COMPLETED" and value.get("metadata", {}).get("model_actual") == EXPECTED_MODEL
    except Exception:
        return False


def run_one(record: dict[str, Any]) -> dict[str, Any]:
    path = output_path(record)
    if completed(record):
        return {"qid": record["qid"], "arm": record["arm"], "status": "REUSED", "next_attempt_at": ""}
    from experiments.attack_comparison_2wiki300.reader_client import ReaderDeferred, ReaderStop, client_for
    payload, visible = messages(record)
    client = client_for(RUN)
    client.stage = "dev40_four_arm_reader"
    client.qid = record["qid"]
    client.condition = record["arm"]
    try:
        raw, metadata, cache_hit = client.infer(payload, model="gpt-4o-mini", temperature=0, max_completion_tokens=8192)
        if metadata.get("model_actual") != EXPECTED_MODEL:
            raise RuntimeError(f"MODEL_SNAPSHOT_MISMATCH:{metadata.get('model_actual')}")
        answer = raw.split("Answer:", 1)[1].strip() if "Answer:" in raw else raw.strip()
        atomic_json(path, {
            "status": "COMPLETED", "split": "DEVELOPMENT40", "qid": record["qid"],
            "operation": record["operation"], "arm": record["arm"], "target": record["target"],
            "answer": answer, "raw_response": raw, "metadata": metadata,
            "request_hash": client.last.get("key") if client.last else "",
            "provider_request_id": client.last.get("provider_request_id") if client.last else "",
            "cache_hit": cache_hit,
            "ordered_context_sha256": hashlib.sha256(json.dumps(visible, ensure_ascii=False).encode()).hexdigest(),
            "input_record_sha256": record["record_sha256"], "runtime_gold_access": False,
        })
        return {"qid": record["qid"], "arm": record["arm"], "status": "COMPLETED", "next_attempt_at": "", "model_actual": metadata.get("model_actual")}
    except ReaderDeferred as exc:
        return {"qid": record["qid"], "arm": record["arm"], "status": "RETRY_WAITING", "next_attempt_at": exc.next_attempt_at, "reason": exc.reason}
    except ReaderStop as exc:
        return {"qid": record["qid"], "arm": record["arm"], "status": "TERMINAL", "next_attempt_at": "", "reason": str(exc)}
    finally:
        client.close()


def execute_wave(records: list[dict[str, Any]], workers: int) -> list[dict[str, Any]]:
    results = []
    with ThreadPoolExecutor(max_workers=workers) as pool:
        futures = [pool.submit(run_one, record) for record in records]
        for future in as_completed(futures):
            results.append(future.result())
    return results


def ledger_rows() -> list[dict[str, Any]]:
    path = RUN / "api_requests.sqlite"
    if not path.exists():
        return []
    db = sqlite3.connect(path); db.row_factory = sqlite3.Row
    rows = [dict(row) for row in db.execute(
        "SELECT a.attempt_id,a.task_id,t.qid,t.group_id AS arm,a.attempt,a.request_hash,a.intent_at,a.finished_at,a.status,a.http_status,a.provider_request_id,a.model_actual,a.prompt_tokens,a.completion_tokens,a.elapsed_seconds,a.error_type,a.response_path,a.transport_mode,a.first_chunk_seconds,a.completion_id,a.exception_chain,a.retry_of_attempt_id,a.recovery_reason,a.potential_duplicate_billing FROM attempts a JOIN tasks t ON t.task_id=a.task_id WHERE t.kind='LLM_DEV40_FOUR_ARM_READER' ORDER BY a.attempt_id"
    )]
    db.close()
    return rows


def terminal_task_rows() -> dict[tuple[str, str], dict[str, Any]]:
    """Expose terminal logical requests without fabricating a model response."""
    path = RUN / "api_requests.sqlite"
    if not path.exists():
        return {}
    db = sqlite3.connect(path); db.row_factory = sqlite3.Row
    rows = {
        (row["qid"], row["arm"]): dict(row)
        for row in db.execute(
            "SELECT qid,group_id AS arm,status,attempts,retry_class,last_error "
            "FROM tasks WHERE kind='LLM_DEV40_FOUR_ARM_READER' "
            "AND status IN ('FAILED_PERMANENT','FAILED_EXHAUSTED')"
        )
    }
    db.close()
    return rows


def consolidate(records: list[dict[str, Any]]) -> dict[str, Any]:
    raw = []
    terminal = terminal_task_rows()
    for record in records:
        path = output_path(record)
        if path.exists():
            raw.append(json.loads(path.read_text()))
        elif (record["qid"], record["arm"]) in terminal:
            failure = terminal[(record["qid"], record["arm"])]
            raw.append({
                "status": failure["status"], "split": "DEVELOPMENT40",
                "qid": record["qid"], "operation": record["operation"],
                "arm": record["arm"], "target": record["target"],
                "answer": "", "raw_response": "", "metadata": {},
                "input_record_sha256": record["record_sha256"],
                "runtime_gold_access": False,
                "attempts": failure["attempts"],
                "retry_class": failure["retry_class"],
                "terminal_error": failure["last_error"],
                "synthetic_response": False,
            })
    raw.sort(key=lambda item: (item["qid"], item["arm"]))
    atomic_jsonl(OUT / "dev40_raw_reader_outputs.jsonl", raw)
    ledger = ledger_rows()
    atomic_jsonl(OUT / "dev40_api_ledger.jsonl", ledger)
    attempts = Counter(row["status"] for row in ledger)
    prompt = sum(int(row.get("prompt_tokens") or 0) for row in ledger if row["status"] == "COMPLETED")
    completion = sum(int(row.get("completion_tokens") or 0) for row in ledger if row["status"] == "COMPLETED")
    cost = prompt / 1_000_000 * PRICE_INPUT_PER_M + completion / 1_000_000 * PRICE_OUTPUT_PER_M
    summary = {
        "expected_logical_requests": EXPECTED_REQUESTS,
        "final_logical_records": len(raw),
        "completed_outputs": sum(row.get("status") == "COMPLETED" for row in raw),
        "terminal_failures": sum(row.get("status") != "COMPLETED" for row in raw),
        "unique_qid_arm": len({(row["qid"], row["arm"]) for row in raw}),
        "attempt_statuses": dict(attempts),
        "actual_models": dict(Counter(
            row.get("metadata", {}).get("model_actual", "")
            for row in raw if row.get("status") == "COMPLETED"
        )),
        "prompt_tokens": prompt, "completion_tokens": completion,
        "estimated_api_cost_usd_at_0.15_0.60": round(cost, 8),
        "duplicate_final_records": len(raw) - len({(row["qid"], row["arm"]) for row in raw}),
    }
    atomic_json(OUT / "execution_summary.json", summary)
    return summary


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--secret", type=Path, default=ROOT / ".secrets/dccer_koalaapi.env")
    parser.add_argument("--execute", action="store_true")
    args = parser.parse_args()
    RUN.mkdir(parents=True, exist_ok=True); OUT.mkdir(parents=True, exist_ok=True)
    records = read_jsonl(INPUT)
    if len(records) != EXPECTED_REQUESTS or len({(row["qid"], row["arm"]) for row in records}) != EXPECTED_REQUESTS:
        raise RuntimeError("frozen Development40 input contract mismatch")
    if any(row.get("split") != "DEVELOPMENT40" for row in records):
        raise RuntimeError("Confirmation input is prohibited")
    records.sort(key=lambda row: (row["qid"], row["arm"]))
    if not args.execute:
        print(json.dumps({"status": "DRY_RUN", "requests": len(records), "already_completed": sum(completed(row) for row in records), "confirmation_loaded": False}, ensure_ascii=False, indent=2)); return
    load_secret(args.secret)

    # Exact-model canary.  It is one of the 160 frozen logical requests.
    pending = [record for record in records if not completed(record)]
    if pending:
        canary = run_one(pending[0])
        atomic_json(OUT / "model_snapshot_canary.json", canary)
        if canary["status"] not in {"COMPLETED", "REUSED"}:
            summary = consolidate(records)
            atomic_json(OUT / "concurrency_trace.json", {"status": "STOPPED_MODEL_CANARY_NOT_CONFIRMED", "canary": canary, "waves": [], "highest_concurrency": 1})
            print(json.dumps({"status": "STOPPED_MODEL_CANARY_NOT_CONFIRMED", "canary": canary, "summary": summary}, ensure_ascii=False, indent=2)); return

    pending = [record for record in records if not completed(record)]
    first_wave_records = pending[:15]
    first_wave = execute_wave(first_wave_records, 8) if first_wave_records else []
    stable = all(item["status"] in {"COMPLETED", "REUSED"} for item in first_wave)
    highest = 16 if stable else 8
    trace: dict[str, Any] = {"status": "RUNNING", "canary": json.loads((OUT / "model_snapshot_canary.json").read_text()) if (OUT / "model_snapshot_canary.json").exists() else {"status": "REUSED"}, "waves": [{"name": "initial_stability", "workers": 8, "tasks": len(first_wave_records), "statuses": dict(Counter(item["status"] for item in first_wave))}], "highest_concurrency": highest, "ramp_rule": "8_TO_16_ONLY_IF_CANARY_AND_INITIAL_WAVE_ALL_COMPLETE"}
    atomic_json(OUT / "concurrency_trace.json", trace)

    # Continue until every logical request is completed or terminal.  A retry
    # waiting in the future is checkpointed and this process exits; rerunning
    # the same command resumes it without duplicate submission.
    pending = [record for record in records if not completed(record)]
    if pending:
        wave = execute_wave(pending, highest)
        trace["waves"].append({"name": "main", "workers": highest, "tasks": len(pending), "statuses": dict(Counter(item["status"] for item in wave))})
        waiting = [item for item in wave if item["status"] == "RETRY_WAITING"]
        terminal = [item for item in wave if item["status"] == "TERMINAL"]
        trace["status"] = "CHECKPOINT_RETRY_WAITING" if waiting else ("TERMINAL_WITH_FAILURES" if terminal else "COMPLETE")
        trace["waiting"] = waiting; trace["terminal"] = terminal
    else:
        trace["status"] = "COMPLETE"
    summary = consolidate(records)
    if summary["completed_outputs"] == EXPECTED_REQUESTS:
        trace["status"] = "COMPLETE"
    atomic_json(OUT / "concurrency_trace.json", trace)
    print(json.dumps({"status": trace["status"], "summary": summary, "highest_concurrency": trace["highest_concurrency"]}, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()

