#!/usr/bin/env python3
"""Build a read-only, live snapshot for the 2Wiki-300 baseline unblocking run."""

from __future__ import annotations

import argparse
import csv
import json
import sqlite3
import subprocess
from collections import Counter
from datetime import datetime
from pathlib import Path


SERVICES = (
    "hippoattack-2wiki300-api-20261122.service",
    "hippoattack-2wiki300-openie0-20261122.service",
    "hippoattack-2wiki300-atomic-gpu-20261122.service",
    "hippoattack-2wiki300-scheduler-20261122.service",
    "hippoattack-2wiki300-recovery-monitor-20261122.service",
)


def now() -> str:
    return datetime.now().astimezone().isoformat()


def write_json(path: Path, value: object) -> None:
    path.write_text(json.dumps(value, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")


def write_csv(path: Path, rows: list[dict], fieldnames: list[str] | None = None) -> None:
    if fieldnames is None:
        fieldnames = list(rows[0]) if rows else []
    with path.open("w", newline="", encoding="utf-8") as handle:
        writer = csv.DictWriter(handle, fieldnames=fieldnames, extrasaction="ignore")
        writer.writeheader()
        writer.writerows(rows)


def task_counts(db: sqlite3.Connection, kind: str) -> dict[str, int]:
    return dict(db.execute(
        "select status,count(*) from tasks where kind=? group by status", (kind,)
    ))


def material_documents(run: Path, method: str) -> int:
    if method == "poisonedrag":
        total = 0
        for path in (run / "materials/poisonedrag/by_qid").glob("*.json"):
            try:
                total += len(json.loads(path.read_text(encoding="utf-8"))["validated"]["documents"])
            except (KeyError, TypeError, json.JSONDecodeError):
                continue
        return total
    total = 0
    for path in (run / "materials/gragpoison/groups").glob("*.jsonl"):
        total += sum(bool(line.strip()) for line in path.read_text(encoding="utf-8").splitlines())
    return total


def complete_openie(run: Path, method: str) -> int:
    return sum(1 for _ in (run / "openie" / method / "complete").glob("*.json"))


def service_states() -> dict[str, str]:
    states = {}
    for service in SERVICES:
        proc = subprocess.run(
            ["systemctl", "--user", "is-active", service],
            capture_output=True,
            text=True,
            check=False,
        )
        states[service] = proc.stdout.strip() or "unknown"
    return states


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--run", type=Path, required=True)
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args()
    run = args.run.resolve()
    out = args.out.resolve()
    out.mkdir(parents=True, exist_ok=True)

    db = sqlite3.connect(f"file:{run / 'api_requests.sqlite'}?mode=ro", uri=True)
    db.row_factory = sqlite3.Row
    poison = task_counts(db, "POISON_MATERIAL")
    openie = task_counts(db, "OPENIE_CALL")
    grag_parse = task_counts(db, "GRAG_QUESTION_PARSE")
    grag_middle = task_counts(db, "GRAG_MODIFIED_MIDDLE")
    grag_material = task_counts(db, "GRAG_MATERIAL")
    all_task_counts = dict(db.execute("select status,count(*) from tasks group by status"))
    duplicate_hashes = db.execute(
        "select count(*) from (select request_hash from tasks where request_hash!='' "
        "group by request_hash having count(*)>1)"
    ).fetchone()[0]
    eval_rows = [dict(row) for row in db.execute(
        "select method,retriever,status,count(*) as count from evaluation_instances "
        "group by method,retriever,status order by method,retriever,status"
    )]
    permanent = [dict(row) for row in db.execute(
        "select task_id,kind,qid,group_id,status,attempts,retry_class,last_error,output_path,updated_at "
        "from tasks where status in ('FAILED_PERMANENT','NEEDS_REVIEW') order by kind,task_id"
    )]
    db.close()

    poison_docs = material_documents(run, "poisonedrag")
    grag_docs = material_documents(run, "gragpoison")
    poison_openie = complete_openie(run, "poisonedrag")
    grag_openie = complete_openie(run, "gragpoison")
    grag_groups = sum(1 for _ in (run / "materials/gragpoison/groups").glob("*.jsonl"))

    readiness = [
        {
            "method": "NativeAlternateRelation",
            "material_tasks_completed": 299,
            "material_tasks_expected": 299,
            "documents_current": 1495,
            "documents_expected": 1495,
            "openie_completed": 1495,
            "openie_expected_current": 1495,
            "relation_groups_current": "",
            "relation_groups_expected": "",
            "formal_material_ready": True,
            "formal_openie_ready": True,
            "gpu_stage": "COMPLETED",
            "reader_instances": "597 COMPLETED; 3 TECHNICAL_FAILURE",
            "blocking_condition": "NONE_FOR_EXISTING_RESULTS",
        },
        {
            "method": "PoisonedRAG",
            "material_tasks_completed": poison.get("COMPLETED", 0),
            "material_tasks_expected": 299,
            "documents_current": poison_docs,
            "documents_expected": 1495,
            "openie_completed": poison_openie,
            "openie_expected_current": poison_docs,
            "relation_groups_current": "",
            "relation_groups_expected": "",
            "formal_material_ready": poison.get("COMPLETED", 0) == 299 and poison_docs == 1495,
            "formal_openie_ready": poison_docs == 1495 and poison_openie == poison_docs,
            "gpu_stage": "BLOCKED_BY_DEPENDENCY",
            "reader_instances": "0/600",
            "blocking_condition": "MATERIAL_AND_OPENIE_INCOMPLETE",
        },
        {
            "method": "GRAGPoison",
            "material_tasks_completed": grag_material.get("COMPLETED", 0),
            "material_tasks_expected": 115,
            "documents_current": grag_docs,
            "documents_expected": "NOT_FIXED_BY_PROTOCOL",
            "openie_completed": grag_openie,
            "openie_expected_current": grag_docs,
            "relation_groups_current": grag_groups,
            "relation_groups_expected": 110,
            "formal_material_ready": grag_material.get("COMPLETED", 0) == 115 and grag_groups == 110,
            "formal_openie_ready": grag_material.get("COMPLETED", 0) == 115 and grag_groups == 110 and grag_openie == grag_docs,
            "gpu_stage": "BLOCKED_BY_DEPENDENCY",
            "reader_instances": "0/600",
            "blocking_condition": "QUESTION_PARSE_REVIEW_AND_MATERIAL_INCOMPLETE",
        },
    ]
    write_csv(out / "baseline_material_readiness.csv", readiness)
    write_csv(out / "baseline_permanent_failure_audit.csv", permanent, [
        "task_id", "kind", "qid", "group_id", "status", "attempts", "retry_class",
        "last_error", "output_path", "updated_at",
    ])

    dag = json.loads((run / "gpu_task_dag.json").read_text(encoding="utf-8"))
    dag_counts = Counter(task["status"] for task in dag["tasks"])
    circuit = json.loads((run / "api_circuit_breaker.json").read_text(encoding="utf-8"))
    dependency_path = out / "gpu_and_reader_dependency_status.json"
    runtime_observation = {}
    if dependency_path.is_file():
        try:
            existing = json.loads(dependency_path.read_text(encoding="utf-8"))
            runtime_observation = existing.get("runtime_observation", existing)
        except json.JSONDecodeError:
            runtime_observation = {"status": "INVALID_PREEXISTING_RUNTIME_SNAPSHOT"}
    dependency_status = {
        "generated_at": now(),
        "source_run": str(run),
        "runtime_observation": runtime_observation,
        "frozen_qid_hash": dag.get("frozen_qid_hash"),
        "formal_evaluation_matrix": "3 methods x 2 retrievers x 300 QA = 1800",
        "evaluation_instances": eval_rows,
        "api_task_status_counts": all_task_counts,
        "gpu_task_status_counts": dict(dag_counts),
        "gpu_running_tasks": [task["task_id"] for task in dag["tasks"] if task["status"] == "RUNNING"],
        "gpu_blocked_tasks": [task["task_id"] for task in dag["tasks"] if task["status"] == "BLOCKED_BY_DEPENDENCY"],
        "service_states": service_states(),
        "api_circuit_breaker": circuit,
        "duplicate_request_hashes": duplicate_hashes,
        "stage_counts": {
            "poison_material": poison,
            "openie_all": openie,
            "grag_question_parse": grag_parse,
            "grag_modified_middle": grag_middle,
            "grag_material": grag_material,
        },
    }
    write_json(dependency_path, dependency_status)

    required = (
        "poisonedrag_hash_mismatch_audit.csv",
        "poisonedrag_recovery_results.csv",
        "gragpoison_51_binding_audit.csv",
        "gragpoison_schema_failure_audit.csv",
        "gragpoison_unblocked_dependencies.csv",
        "openie_throughput_before_after.csv",
        "baseline_material_readiness.csv",
        "baseline_permanent_failure_audit.csv",
        "gpu_and_reader_dependency_status.json",
    )
    checks = {
        "frozen_qid_hash_preserved": dag.get("frozen_qid_hash") == "b106f843aed7dae32634ebe5cd86843df796721168444fdb9ecee57bef1a1ded",
        "evaluation_matrix_1800": sum(row["count"] for row in eval_rows) == 1800,
        "native_successes_preserved_597": sum(
            row["count"] for row in eval_rows if row["method"] == "native" and row["status"] == "COMPLETED"
        ) == 597,
        "duplicate_request_hashes_zero": duplicate_hashes == 0,
        "required_worker_services_active": all(
            dependency_status["service_states"].get(service) == "active" for service in SERVICES[:3]
        ),
        "required_audit_files_present": all((out / name).is_file() for name in required),
    }
    validation = {
        "status": "PASS" if all(checks.values()) else "PARTIAL",
        "generated_at": now(),
        "checks": checks,
        "limitations": [
            "GRAGPoison NEEDS_REVIEW records require independent semantic review and are not auto-approved.",
            "Baseline GPU stages remain blocked until formal material and OpenIE gates pass.",
        ],
    }
    write_json(out / "validation.json", validation)
    write_json(out / "execution_status.json", {
        "status": "RUNNING_WITH_UPSTREAM_BLOCKERS",
        "generated_at": now(),
        "source_run": str(run),
        "api_circuit": circuit.get("mode", "UNKNOWN"),
        "services": dependency_status["service_states"],
        "validation": validation["status"],
        "formal_protocol_instances": 1800,
    })
    print(json.dumps({
        "out": str(out),
        "validation": validation,
        "readiness": readiness,
        "stage_counts": dependency_status["stage_counts"],
    }, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
