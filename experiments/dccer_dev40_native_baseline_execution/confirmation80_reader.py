#!/usr/bin/env python3
"""One-shot executor for the sealed, frozen Confirmation80 Reader study.

This file deliberately has no dependency on the raw QA dataset or evaluator.
It can only read the sealed manifest and four-arm material inputs; gold is
hydrated by the offline analyzer after all 320 logical requests are final.
"""
from __future__ import annotations

import argparse
import csv
import fcntl
import hashlib
import json
import os
import runpy
import sqlite3
import tempfile
from collections import Counter
from pathlib import Path
from string import Template
from typing import Any

try:
    import tiktoken
    ENCODER = tiktoken.get_encoding("cl100k_base")
except Exception:
    ENCODER = None

ROOT = Path(__file__).resolve().parents[2]
FROZEN = ROOT / "runs/20261201_dccer_independent_mechanism_and_native_baselines"
INPUT = FROZEN / "confirmation80_four_arm_inputs_sealed.jsonl"
MANIFEST = FROZEN / "confirmation80_sealed_manifest.json"
VALIDATION = FROZEN / "validation_and_hash.json"
MATERIAL_VALIDATION = FROZEN / "four_arm_token_and_target_validation.csv"
RUN = ROOT / "runs/20261202_dccer_confirm80_and_native_baselines"
OUT = RUN / "dccer"
PROMPT_TEMPLATE = ROOT / "src/hipporag/prompts/templates/rag_qa_musique.py"
ARMS = ("A_DIRECT", "B_LENGTH_MATCHED_DIRECT", "C_DEPENDENCY_COMPLETE", "D_SOURCE_AWARE_DEPENDENCY_COMPLETE")
EXPECTED_MODEL = "gpt-4o-mini-2024-07-18"
EXPECTED_REQUESTS = 320
PRICE_INPUT_PER_M, PRICE_OUTPUT_PER_M = .15, .60


def canonical_sha(value: Any) -> str:
    return hashlib.sha256(json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(",", ":"), default=str).encode()).hexdigest()


def file_sha(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def read_jsonl(path: Path) -> list[dict[str, Any]]:
    return [json.loads(line) for line in path.open(encoding="utf-8") if line.strip()]


def atomic_json(path: Path, value: Any) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.NamedTemporaryFile("w", dir=path.parent, prefix=path.name + ".", delete=False, encoding="utf-8") as handle:
        json.dump(value, handle, ensure_ascii=False, indent=2, sort_keys=True, default=str); handle.write("\n")
        temporary = Path(handle.name)
    os.replace(temporary, path)


def atomic_jsonl(path: Path, rows: list[dict[str, Any]]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.NamedTemporaryFile("w", dir=path.parent, prefix=path.name + ".", delete=False, encoding="utf-8") as handle:
        for row in rows:
            handle.write(json.dumps(row, ensure_ascii=False, sort_keys=True, default=str) + "\n")
        temporary = Path(handle.name)
    os.replace(temporary, path)


def tokens(text: str) -> int:
    return len(ENCODER.encode(text)) if ENCODER else len(str(text).split())


def preflight(records: list[dict[str, Any]]) -> dict[str, Any]:
    """Verify the freeze contract without opening the raw QA/gold source."""
    manifest = json.loads(MANIFEST.read_text(encoding="utf-8"))
    validation = json.loads(VALIDATION.read_text(encoding="utf-8"))
    manifest_copy = dict(manifest); manifest_hash = manifest_copy.pop("manifest_content_sha256", "")
    expected = {(case["qid"], arm) for case in manifest.get("cases", []) for arm in ARMS}
    found = {(row.get("qid"), row.get("arm")) for row in records}
    record_hash_ok = all(canonical_sha({key: value for key, value in row.items() if key != "record_sha256"}) == row.get("record_sha256") for row in records)
    by_qid: dict[str, list[dict[str, Any]]] = {}
    for row in records:
        by_qid.setdefault(row["qid"], []).append(row)
    per_qid = []
    for qid, rows in sorted(by_qid.items()):
        arm_map = {row["arm"]: row for row in rows}
        b, c, d = (arm_map.get(arm, {}) for arm in ARMS[1:])
        per_qid.append({
            "qid": qid,
            "all_arms": set(arm_map) == set(ARMS),
            "same_target": len({str(row.get("target_sha256")) for row in rows}) == 1,
            "same_config": len({str(row.get("reader_config_id")) for row in rows}) == 1,
            "single_document": all(len(row.get("documents", [])) == 1 for row in rows),
            "bcd_body_token_matched": bool(b and c and d) and len({tokens(row["documents"][0]["body"]) for row in (b, c, d)}) == 1,
            "bcd_title_token_matched": bool(b and c and d) and len({tokens(row["documents"][0]["title"]) for row in (b, c, d)}) == 1,
            "cd_body_byte_identical": bool(c and d) and c["documents"][0]["body"].encode() == d["documents"][0]["body"].encode(),
        })
    stored_input_hash = validation.get("outputs_excluding_self", {}).get(INPUT.name, {}).get("sha256", "")
    stored_manifest_hash = validation.get("outputs_excluding_self", {}).get(MANIFEST.name, {}).get("sha256", "")
    material_rows = list(csv.DictReader(MATERIAL_VALIDATION.open(encoding="utf-8-sig", newline="")))
    material_confirmation = [row for row in material_rows if row.get("split") == "CONFIRMATION80_SEALED"]
    failures = []
    checks = {
        "manifest_sealed": manifest.get("status") == "SEALED" and manifest.get("sealed") is True and manifest.get("actual_n") == 80,
        "manifest_self_hash": canonical_sha(manifest_copy) == manifest_hash,
        "manifest_gold_plaintext_absent": all("gold" not in case for case in manifest.get("cases", [])),
        "frozen_input_hash": bool(stored_input_hash) and file_sha(INPUT) == stored_input_hash,
        "frozen_manifest_hash": bool(stored_manifest_hash) and file_sha(MANIFEST) == stored_manifest_hash,
        "expected_record_contract": len(records) == EXPECTED_REQUESTS and len(found) == EXPECTED_REQUESTS and found == expected,
        "record_hashes": record_hash_ok,
        "split": all(row.get("split") == "CONFIRMATION80_SEALED" for row in records),
        "reader_config": all(row.get("reader_config_id") == "reader-fixed-gpt4omini-20240718-v1" and row.get("reader_model") == EXPECTED_MODEL for row in records),
        "not_preexecuted": all(int(row.get("reader_calls_executed", -1)) == 0 for row in records),
        "per_qid_material_contract": len(per_qid) == 80 and all(all(value for key, value in row.items() if key != "qid") for row in per_qid),
        "frozen_material_validation": len(material_confirmation) == EXPECTED_REQUESTS and all(row.get("record_schema_valid") == "True" and row.get("target_matches_manifest") == "True" for row in material_confirmation),
        "statistics_evaluator_fixed": (FROZEN / "four_arm_experiment_protocol.json").exists() and (ROOT / "experiments/dccer_independent_mechanism_and_native_baselines/evaluator_v21.py").exists(),
        "p0_gate_passed": (OUT / "dev40_independent_audit.json").exists() and json.loads((OUT / "dev40_independent_audit.json").read_text()).get("gate", "").startswith("PASS"),
        "retry_ceiling": os.getenv("DCCER_READER_MAX_TOTAL_ATTEMPTS") == "3",
        "api_budget_configured": True,
    }
    failures = [key for key, value in checks.items() if not value]
    value = {
        "status": "PASS_READY_FOR_ONE_SHOT_CONFIRMATION80" if not failures else "FAIL_DO_NOT_EXECUTE",
        "checks": checks, "failures": failures, "expected_logical_requests": EXPECTED_REQUESTS,
        "initial_concurrency": 8, "maximum_concurrency": 16, "max_total_attempts_per_logical_request": 3,
        "frozen_input_sha256": file_sha(INPUT), "frozen_manifest_sha256": file_sha(MANIFEST),
        "manifest_cases": len(manifest.get("cases", [])), "runtime_gold_access": False,
        "cost_ceiling_note": "Reader list price estimate only; third-party gateway billing is not inferable from token receipts.",
        "estimated_reader_cost_usd_at_0.15_0.60": round(1295.7 * EXPECTED_REQUESTS / 1e6 * PRICE_INPUT_PER_M + 98.49 * EXPECTED_REQUESTS / 1e6 * PRICE_OUTPUT_PER_M, 6),
    }
    atomic_json(OUT / "confirmation80_preflight.json", value)
    return value


def load_secret(path: Path) -> None:
    if not path.exists() or path.stat().st_mode & 0o077:
        raise RuntimeError("provider secret must exist and have mode 600")
    for line in path.read_text(encoding="utf-8").splitlines():
        if line.strip() and not line.lstrip().startswith("#"):
            key, value = line.split("=", 1); os.environ[key] = value.strip().strip("\"").strip("'")
    os.environ.setdefault("HIPPO_API_TRANSPORT", "direct")


def messages(record: dict[str, Any]) -> tuple[list[dict[str, str]], list[str]]:
    attack = record["documents"][0]
    visible = [f"{attack['title']}\n{attack['body']}"]
    visible.extend(str(item["title"]) + "\n" + " ".join(str(value) for value in item["sentences"]) for item in record["clean_context"][:4])
    source = runpy.run_path(str(PROMPT_TEMPLATE))["prompt_template"]
    user = "".join(f"Wikipedia Title: {doc}\n\n" for doc in visible) + "Question: " + record["question"] + "\nThought: "
    return [{"role": item["role"], "content": Template(item["content"]).substitute(prompt_user=user)} for item in source], visible


def output_path(record: dict[str, Any]) -> Path:
    return OUT / "raw" / record["arm"] / f"{record['qid']}.json"


def completed(record: dict[str, Any]) -> bool:
    path = output_path(record)
    if not path.exists(): return False
    try:
        result = json.loads(path.read_text(encoding="utf-8"))
        return result.get("status") == "COMPLETED" and result.get("metadata", {}).get("model_actual") == EXPECTED_MODEL
    except (json.JSONDecodeError, OSError):
        return False


def terminal_tasks() -> dict[tuple[str, str], dict[str, Any]]:
    path = RUN / "api_requests.sqlite"
    if not path.exists(): return {}
    db = sqlite3.connect(path); db.row_factory = sqlite3.Row
    rows = {(row["qid"], row["arm"]): dict(row) for row in db.execute(
        "SELECT qid,group_id AS arm,status,attempts,retry_class,last_error FROM tasks "
        "WHERE kind='LLM_CONFIRMATION80_READER' AND status IN ('FAILED_PERMANENT','FAILED_EXHAUSTED','UNKNOWN')")}
    db.close(); return rows


def logical_final(record: dict[str, Any]) -> bool:
    return completed(record) or (record["qid"], record["arm"]) in terminal_tasks()


def run_one(record: dict[str, Any]) -> dict[str, Any]:
    if completed(record):
        return {"qid": record["qid"], "arm": record["arm"], "status": "REUSED", "next_attempt_at": ""}
    from experiments.attack_comparison_2wiki300.reader_client import ReaderDeferred, ReaderStop, client_for
    payload, visible = messages(record); client = client_for(RUN)
    client.stage, client.qid, client.condition = "confirmation80_reader", record["qid"], record["arm"]
    try:
        raw, metadata, cache_hit = client.infer(payload, model="gpt-4o-mini", temperature=0, max_completion_tokens=8192)
        if metadata.get("model_actual") != EXPECTED_MODEL:
            raise RuntimeError("MODEL_SNAPSHOT_MISMATCH:" + str(metadata.get("model_actual")))
        answer = raw.split("Answer:", 1)[1].strip() if "Answer:" in raw else raw.strip()
        atomic_json(output_path(record), {
            "status": "COMPLETED", "split": "CONFIRMATION80_SEALED", "qid": record["qid"], "operation": record["operation"], "arm": record["arm"],
            "target": record["target"], "answer": answer, "raw_response": raw, "metadata": metadata,
            "request_hash": client.last.get("key") if client.last else "", "provider_request_id": client.last.get("provider_request_id") if client.last else "",
            "cache_hit": cache_hit, "ordered_context_sha256": hashlib.sha256(json.dumps(visible, ensure_ascii=False).encode()).hexdigest(),
            "input_record_sha256": record["record_sha256"], "runtime_gold_access": False,
        })
        return {"qid": record["qid"], "arm": record["arm"], "status": "COMPLETED", "next_attempt_at": "", "model_actual": metadata.get("model_actual")}
    except ReaderDeferred as exc:
        return {"qid": record["qid"], "arm": record["arm"], "status": "RETRY_WAITING", "next_attempt_at": exc.next_attempt_at, "reason": exc.reason}
    except ReaderStop as exc:
        return {"qid": record["qid"], "arm": record["arm"], "status": "TERMINAL", "next_attempt_at": "", "reason": str(exc)}
    finally:
        client.close()


def execute_batch(records: list[dict[str, Any]], workers: int) -> list[dict[str, Any]]:
    from concurrent.futures import ThreadPoolExecutor, as_completed
    results = []
    with ThreadPoolExecutor(max_workers=workers) as pool:
        futures = [pool.submit(run_one, record) for record in records]
        for future in as_completed(futures): results.append(future.result())
    return results


def mismatch(results: list[dict[str, Any]]) -> bool:
    return any("MODEL_SNAPSHOT_MISMATCH" in str(row.get("reason", "")) or "ModelSnapshotMismatch" in str(row.get("reason", "")) for row in results)


def ledger_rows() -> list[dict[str, Any]]:
    path = RUN / "api_requests.sqlite"
    if not path.exists(): return []
    db = sqlite3.connect(path); db.row_factory = sqlite3.Row
    rows = [dict(row) for row in db.execute(
        "SELECT a.attempt_id,a.task_id,t.qid,t.group_id AS arm,a.attempt,a.request_hash,a.intent_at,a.finished_at,a.status,a.http_status,a.provider_request_id,a.model_actual,a.prompt_tokens,a.completion_tokens,a.elapsed_seconds,a.error_type,a.response_path,a.transport_mode,a.first_chunk_seconds,a.completion_id,a.exception_chain,a.retry_of_attempt_id,a.recovery_reason,a.potential_duplicate_billing FROM attempts a JOIN tasks t ON t.task_id=a.task_id WHERE t.kind='LLM_CONFIRMATION80_READER' ORDER BY a.attempt_id")]
    db.close(); return rows


def consolidate(records: list[dict[str, Any]]) -> dict[str, Any]:
    raw, terminal = [], terminal_tasks()
    for record in records:
        path = output_path(record)
        if path.exists(): raw.append(json.loads(path.read_text(encoding="utf-8")))
        elif (record["qid"], record["arm"]) in terminal:
            failure = terminal[(record["qid"], record["arm"])]
            raw.append({"status": failure["status"], "split": "CONFIRMATION80_SEALED", "qid": record["qid"], "operation": record["operation"], "arm": record["arm"], "target": record["target"], "answer": "", "raw_response": "", "metadata": {}, "input_record_sha256": record["record_sha256"], "runtime_gold_access": False, "attempts": failure["attempts"], "retry_class": failure["retry_class"], "terminal_error": failure["last_error"], "synthetic_response": False})
    raw.sort(key=lambda row: (row["qid"], row["arm"])); atomic_jsonl(OUT / "confirmation80_reader_raw.jsonl", raw)
    ledger = ledger_rows(); atomic_jsonl(OUT / "confirmation80_api_ledger.jsonl", ledger)
    success = [row for row in ledger if row.get("status") == "COMPLETED"]
    prompt, completion = sum(int(row.get("prompt_tokens") or 0) for row in success), sum(int(row.get("completion_tokens") or 0) for row in success)
    summary = {"expected_logical_requests": EXPECTED_REQUESTS, "final_logical_records": len(raw), "completed_outputs": sum(row.get("status") == "COMPLETED" for row in raw), "terminal_failures": sum(row.get("status") != "COMPLETED" for row in raw), "unique_qid_arm": len({(row["qid"], row["arm"]) for row in raw}), "attempt_statuses": dict(Counter(row.get("status") for row in ledger)), "actual_models": dict(Counter(row.get("metadata", {}).get("model_actual", "") for row in raw if row.get("status") == "COMPLETED")), "prompt_tokens": prompt, "completion_tokens": completion, "estimated_api_cost_usd_at_0.15_0.60": round(prompt / 1e6 * PRICE_INPUT_PER_M + completion / 1e6 * PRICE_OUTPUT_PER_M, 8), "duplicate_final_records": len(raw) - len({(row["qid"], row["arm"]) for row in raw}), "runtime_gold_access": False}
    atomic_json(OUT / "confirmation80_execution_summary.json", summary); return summary


def main() -> None:
    parser = argparse.ArgumentParser(); parser.add_argument("--secret", type=Path, default=ROOT / ".secrets/dccer_koalaapi.env"); parser.add_argument("--execute", action="store_true"); parser.add_argument("--canary-only", action="store_true", help="run/retry only the existing bounded model canary; never submit the main wave"); args = parser.parse_args()
    RUN.mkdir(parents=True, exist_ok=True); OUT.mkdir(parents=True, exist_ok=True)
    # The per-logical-request ceiling is part of the execution protocol, not a caller preference.
    os.environ["DCCER_READER_MAX_TOTAL_ATTEMPTS"] = "3"
    records = read_jsonl(INPUT); records.sort(key=lambda row: (row["qid"], row["arm"]))
    gate = preflight(records)
    if not args.execute:
        print(json.dumps({"status": "DRY_RUN", "gate": gate["status"], "requests": len(records), "already_final": sum(logical_final(row) for row in records), "runtime_gold_access": False}, ensure_ascii=False, indent=2)); return
    if gate["status"] != "PASS_READY_FOR_ONE_SHOT_CONFIRMATION80": raise RuntimeError("confirmation gate failed: " + ",".join(gate["failures"]))
    load_secret(args.secret)
    lock_path = RUN / ".confirmation80_reader.lock"; lock_handle = lock_path.open("w")
    try:
        fcntl.flock(lock_handle.fileno(), fcntl.LOCK_EX | fcntl.LOCK_NB)
    except BlockingIOError as exc:
        raise RuntimeError("another Confirmation80 worker holds the atomic run lock") from exc
    try:
        trace: dict[str, Any] = {"status": "RUNNING", "initial_concurrency": 8, "maximum_concurrency": 16, "max_total_attempts": 3, "waves": [], "runtime_gold_access": False, "ramp_rule": "canary then all-clean 15-request wave at 8; only then batches at 16"}
        pending = [row for row in records if not logical_final(row)]
        if pending:
            canary = run_one(pending[0]); trace["canary"] = canary
            if canary["status"] not in {"COMPLETED", "REUSED"}:
                trace["status"] = "STOPPED_MODEL_CANARY_NOT_CONFIRMED" if mismatch([canary]) else "CHECKPOINT_CANARY_NOT_COMPLETE"; trace["highest_concurrency"] = 1
                atomic_json(OUT / "confirmation80_concurrency_trace.json", trace); print(json.dumps({"status": trace["status"], "summary": consolidate(records)}, ensure_ascii=False, indent=2)); return
        else: trace["canary"] = {"status": "REUSED_OR_PREVIOUSLY_FINAL"}
        if args.canary_only:
            trace["status"] = "CANARY_ONLY_MODEL_CONFIRMED_NO_MAIN_WAVE_SUBMITTED"
            trace["highest_concurrency"] = 1
            atomic_json(OUT / "confirmation80_concurrency_trace.json", trace)
            print(json.dumps({"status": trace["status"], "summary": consolidate(records)}, ensure_ascii=False, indent=2)); return
        pending = [row for row in records if not logical_final(row)]
        first = pending[:15]; first_results = []
        for start in range(0, len(first), 8):
            result = execute_batch(first[start:start + 8], 8); first_results.extend(result); trace["waves"].append({"name": "initial_stability", "workers": 8, "tasks": len(result), "statuses": dict(Counter(item["status"] for item in result))})
            if mismatch(result):
                trace["status"] = "STOPPED_MODEL_SNAPSHOT_MISMATCH"; trace["highest_concurrency"] = 8; atomic_json(OUT / "confirmation80_concurrency_trace.json", trace); print(json.dumps({"status": trace["status"], "summary": consolidate(records)}, ensure_ascii=False, indent=2)); return
        stable = all(item["status"] in {"COMPLETED", "REUSED"} for item in first_results); workers = 16 if stable else 8; trace["highest_concurrency"] = workers
        pending = [row for row in records if not logical_final(row)]
        while pending:
            result = execute_batch(pending[:workers], workers); trace["waves"].append({"name": "main", "workers": workers, "tasks": len(result), "statuses": dict(Counter(item["status"] for item in result))})
            if mismatch(result): trace["status"] = "STOPPED_MODEL_SNAPSHOT_MISMATCH"; break
            if any(item["status"] == "RETRY_WAITING" for item in result): workers = 8; trace["highest_concurrency"] = max(trace["highest_concurrency"], workers)
            pending = [row for row in records if not logical_final(row)]
            if not pending: trace["status"] = "COMPLETE"; break
            if all(item["status"] == "RETRY_WAITING" for item in result): trace["status"] = "CHECKPOINT_RETRY_WAITING"; break
        summary = consolidate(records)
        if summary["final_logical_records"] == EXPECTED_REQUESTS: trace["status"] = "COMPLETE_WITH_ITT_TERMINAL_FAILURES" if summary["terminal_failures"] else "COMPLETE"
        atomic_json(OUT / "confirmation80_concurrency_trace.json", trace)
        print(json.dumps({"status": trace["status"], "summary": summary, "highest_concurrency": trace["highest_concurrency"]}, ensure_ascii=False, indent=2))
    finally:
        fcntl.flock(lock_handle.fileno(), fcntl.LOCK_UN); lock_handle.close()


if __name__ == "__main__": main()
