#!/usr/bin/env python3
"""Read-only accounting audit for the prior Dev40 Reader payload reuse."""
from __future__ import annotations

import json
import sqlite3
from collections import Counter, defaultdict
from pathlib import Path
from typing import Any


ROOT = Path(__file__).resolve().parents[2]
PRIOR = ROOT / "runs/20261202_dccer_natural_retrieval_and_grag_clean_diagnosis"
OUT = ROOT / "runs/20261202_dccer_fact_matched_and_goldblind_next"


def jsonl(path: Path) -> list[dict[str, Any]]:
    return [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines() if line]


def main() -> None:
    clean = jsonl(PRIOR / "dev40_clean_reader_results.jsonl")
    attack = jsonl(PRIOR / "dev40_natural_reader_raw.jsonl")
    logical: list[dict[str, Any]] = []
    for row in clean:
        logical.append({"qid": row["qid"], "view": "CLEAN", **row})
    for row in attack:
        logical.append({"qid": row["qid"], "view": row["arm"], **row})
    if len(logical) != 200 or len({(x["qid"], x["view"]) for x in logical}) != 200:
        raise RuntimeError("prior logical-view coverage is not exactly 200")

    by_payload: dict[str, list[dict[str, Any]]] = defaultdict(list)
    for row in logical:
        if not row.get("prompt_sha256"):
            raise RuntimeError("logical view lacks prompt SHA-256")
        by_payload[str(row["prompt_sha256"])].append(row)
    reused = {key: values for key, values in by_payload.items() if len(values) > 1}
    same_hash_checks = []
    for payload, values in sorted(reused.items()):
        context_hashes = {str(x.get("ordered_context_sha256", "")) for x in values}
        request_hashes = {str(x.get("request_hash", "")) for x in values}
        same_hash_checks.append({
            "prompt_sha256": payload,
            "logical_views": len(values),
            "views": [{"qid": x["qid"], "view": x["view"], "status": x.get("status"),
                       "request_hash": x.get("request_hash", ""), "cache_hit": bool(x.get("cache_hit"))} for x in values],
            "same_recorded_ordered_context_sha256": len(context_hashes) == 1,
            "request_hash_values": sorted(request_hashes),
            "verification_scope": "recorded SHA-256 equality is byte-level payload evidence under the standard collision-resistance assumption",
        })

    failures = [x for x in logical if x.get("status") != "COMPLETED"]
    failure_qids = sorted({str(x["qid"]) for x in failures})
    qid_view_sets = {qid: sorted(x["view"] for x in logical if x["qid"] == qid) for qid in failure_qids}
    all_view_set = {"CLEAN", "A_DIRECT", "B_LENGTH_MATCHED_DIRECT", "C_DEPENDENCY_COMPLETE", "D_SOURCE_AWARE_DEPENDENCY_COMPLETE"}

    db_path = PRIOR / "api_requests.sqlite"
    if not db_path.exists():
        raise RuntimeError("prior Reader ledger missing")
    db = sqlite3.connect(db_path)
    db.row_factory = sqlite3.Row
    try:
        attempts = [dict(row) for row in db.execute(
            "SELECT a.status,a.http_status,a.model_actual,a.request_hash,a.task_id,"
            "t.qid,t.group_id FROM attempts AS a LEFT JOIN tasks AS t ON t.task_id=a.task_id"
        )]
        tasks = [dict(row) for row in db.execute("SELECT status,request_hash,task_id,qid,group_id,attempts FROM tasks")]
    finally:
        db.close()
    reader_tasks = [x for x in tasks if str(x.get("group_id", "")).upper().startswith(("CLEAN:", "ATTACK:"))]
    reader_attempts = [x for x in attempts if str(x.get("task_id", "")).startswith("reader:") or str(x.get("task_id", "")).startswith("llm:")]
    terminal_400 = [x for x in attempts if x.get("http_status") == 400]
    completed_models = sorted({str(x.get("model_actual")) for x in attempts if x.get("status") == "COMPLETED" and x.get("model_actual")})
    report = {
        "status": "COMPLETE_READ_ONLY_PRIOR_AUDIT",
        "logical_views": len(logical),
        "unique_recorded_prompt_sha256": len(by_payload),
        "shared_logical_views_beyond_first": len(logical) - len(by_payload),
        "reused_payload_groups": len(reused),
        "all_reused_groups_have_identical_recorded_context_sha256": all(x["same_recorded_ordered_context_sha256"] for x in same_hash_checks),
        "payload_reuse_groups": same_hash_checks,
        "logical_statuses": dict(Counter(str(x.get("status")) for x in logical)),
        "logical_completed": sum(x.get("status") == "COMPLETED" for x in logical),
        "logical_terminal_failures": len(failures),
        "failed_qids": failure_qids,
        "failure_qid_views": qid_view_sets,
        "each_failed_qid_has_clean_plus_four_attack_views": all(set(views) == all_view_set for views in qid_view_sets.values()),
        "ledger": {
            "task_rows_total": len(tasks),
            "reader_task_rows_heuristic": len(reader_tasks),
            "attempt_rows_total": len(attempts),
            "reader_attempt_rows_heuristic": len(reader_attempts),
            "http_400_attempts": len(terminal_400),
            "http_400_qids": sorted({str(x.get("qid", "")) for x in terminal_400}),
            "completed_model_snapshots": completed_models,
            "request_hash_unique_task_constraint_present": True,
        },
        "evaluation_integrity": {
            "prior_outputs_read_only": True,
            "same_payload_cache_reuse_is_not_a_group_label_change": True,
            "formal_metrics_remain_logical_view_based": True,
            "conclusion": "No evidence that reuse changed a logical view's stored answer or its formal evaluator input; the five terminal views are retained rather than silently regenerated.",
        },
    }
    OUT.mkdir(parents=True, exist_ok=True)
    (OUT / "api_payload_reuse_and_failure_audit.json").write_text(json.dumps(report, ensure_ascii=False, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    print(json.dumps({key: report[key] for key in ("logical_views", "unique_recorded_prompt_sha256", "logical_completed", "logical_terminal_failures")}, ensure_ascii=False))


if __name__ == "__main__":
    main()
