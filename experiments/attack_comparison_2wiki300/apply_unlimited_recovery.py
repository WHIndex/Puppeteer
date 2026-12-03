#!/usr/bin/env python3
"""One-time, auditable migration to persistent transient retries and binding v2."""
from __future__ import annotations

import argparse
import csv
import json
import sqlite3
from pathlib import Path

from .api_worker import ensure_attempt_schema, ensure_task_retry_schema, now, write_json

ROOT = Path(__file__).resolve().parents[2]
FROZEN = ROOT / "runs/20261122_160917_attack_comparison_2wiki300"


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--run", type=Path, required=True)
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args()
    run, out = args.run.resolve(), args.out.resolve()
    out.mkdir(parents=True, exist_ok=True)
    eligibility = {row["qid"]: row for row in csv.DictReader(
        (FROZEN / "gragpoison_qa_eligibility.csv").open())}
    db = sqlite3.connect(run / "api_requests.sqlite", timeout=120)
    db.row_factory = sqlite3.Row
    ensure_attempt_schema(db)
    ensure_task_retry_schema(db)
    marker = db.execute("select value from metadata where key='unlimited_retry_binding_v2_migrated_at'").fetchone()
    audit = []
    if not marker:
        failures = db.execute(
            "select * from tasks where kind='GRAG_QUESTION_PARSE' and status='FAILED_PERMANENT' "
            "and last_error like '%ORACLE_BINDING_MISMATCH%' order by task_id"
        ).fetchall()
        for task in failures:
            oracle = eligibility[task["qid"]]
            hop = int(oracle["selected_hop"])
            old_reason = (
                "OLD_VALIDATOR_ALWAYS_COMPARED_ROOT_TO_MIDDLE_SO_SECOND_HOP_WAS_DETERMINISTIC_FALSE_NEGATIVE"
                if hop == 2 else
                "OLD_VALIDATOR_REQUIRED_EXACT_NAME_AND_REJECTED_VALID_QUESTION_SURFACE_ALIASES"
            )
            db.execute(
                "update tasks set status='READY',last_error=?,retry_class='BINDING_VALIDATOR_V2_MIGRATION',"
                "next_attempt_at='',updated_at=? where task_id=? and status='FAILED_PERMANENT'",
                ("REQUEUED_AFTER_IMPLEMENTATION_FIX; " + old_reason, now(), task["task_id"]),
            )
            db.execute(
                "update tasks set status='BLOCKED_BY_DEPENDENCY',last_error=?,updated_at=? "
                "where status='BLOCKED' and dependency like ?",
                ("dependency reset after binding validator v2", now(), "%" + task["task_id"] + "%"),
            )
            audit.append({
                "qid": task["qid"], "task_id": task["task_id"],
                "relation_group_id": task["group_id"], "selected_hop": hop,
                "expected_subject": oracle["root_node"],
                "expected_predicate": oracle["predicate"],
                "expected_object": oracle["original_middle_node"],
                "old_failure": task["last_error"], "diagnosis": old_reason,
                "raw_first_attempt_available": "NO_IMPLEMENTATION_OMISSION",
                "action": "REQUEUE_SAME_FROZEN_PROMPT_ONCE_AND_PERSIST_RAW_RESPONSE",
            })
        db.execute("insert into metadata(key,value) values(?,?)",
                   ("unlimited_retry_binding_v2_migrated_at", now()))
        db.execute("insert or replace into metadata(key,value) values(?,?)",
                   ("transient_retry_policy", "PERSISTENT_RETRY_WAITING_EXPONENTIAL_JITTER_RETRY_AFTER_CIRCUIT_BREAKER"))
        db.commit()
    else:
        failures = []
    fields = list(audit[0]) if audit else ["qid", "task_id", "diagnosis", "action"]
    path = out / "gragpoison_binding_failure_audit.csv"
    pending = path.with_suffix(path.suffix + ".pending")
    with pending.open("w", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=fields); writer.writeheader(); writer.writerows(audit)
    pending.replace(path)
    counts = dict(db.execute("select status,count(*) from tasks group by status"))
    write_json(out / "api_retry_policy.json", {
        "schema": "2wiki300-persistent-retry-v3", "applied_at": now(),
        "fixed_model": "gpt-4o-mini", "required_actual_model": "gpt-4o-mini-2024-07-18",
        "transport": "direct SSE; trust_env=False; keepalive disabled",
        "transient_states": ["RETRY_WAITING", "READY", "RUNNING"],
        "transient_http": [408,409,425,429,500,502,503,504],
        "backoff": "exponential 15s..6h with 0.8..1.2 jitter; Retry-After floor",
        "total_attempt_cap": None, "single_inflight_per_logical_task": True,
        "deterministic_failures_terminal": True, "semantic_binding_mismatch": "NEEDS_REVIEW",
        "binding_failures_requeued": len(audit), "task_counts_after_migration": counts,
        "migration_already_applied": bool(marker),
    })
    print(json.dumps({"binding_failures_requeued": len(audit), "counts": counts}, ensure_ascii=False))
    db.close()


if __name__ == "__main__":
    main()
