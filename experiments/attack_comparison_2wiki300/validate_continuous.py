#!/usr/bin/env python3
"""Offline structural validation for a live continuous-execution run."""
from __future__ import annotations

import argparse
import csv
import hashlib
import json
import sqlite3
from pathlib import Path

from .continuous_prepare import EXPECTED, FROZEN, read_jsonl, sha_json, write_json


FIELDS = {"task_id", "method", "stage", "shard", "input_hash", "dependencies",
          "gpu_memory_required_mib", "estimated_compute", "output_path", "status",
          "retry_count"}


def main():
    p = argparse.ArgumentParser()
    p.add_argument("--run", type=Path, required=True)
    a = p.parse_args()
    run = a.run.resolve()
    questions = read_jsonl(run / "clean_inputs/2wiki/questions.jsonl")
    frozen = json.loads((FROZEN / "frozen_300_qids.json").read_text())
    native_docs = read_jsonl(run / "materials/native/documents.jsonl")
    native_openie = read_jsonl(run / "materials/native/openie.jsonl")
    dag = json.loads((run / "gpu_task_dag.json").read_text())
    matrix_path = run / "evaluation_coverage_matrix.csv"
    with matrix_path.open(newline="") as f:
        matrix = list(csv.DictReader(f))
    ids = [x["task_id"] for x in dag["tasks"]]
    known = set(ids)
    missing_dependencies = {x["task_id"]: sorted(set(x["dependencies"]) - known)
                            for x in dag["tasks"] if set(x["dependencies"]) - known}
    bad_fields = [x.get("task_id", "<missing>") for x in dag["tasks"] if not FIELDS <= set(x)]
    visiting, visited = set(), set()

    def walk(task_id):
        if task_id in visiting:
            raise ValueError("DAG cycle at " + task_id)
        if task_id in visited:
            return
        visiting.add(task_id)
        for dep in next(x for x in dag["tasks"] if x["task_id"] == task_id)["dependencies"]:
            walk(dep)
        visiting.remove(task_id)
        visited.add(task_id)

    cycle_error = ""
    try:
        for task_id in ids:
            walk(task_id)
    except ValueError as exc:
        cycle_error = str(exc)
    db = sqlite3.connect(run / "api_requests.sqlite")
    integrity = db.execute("PRAGMA integrity_check").fetchone()[0]
    duplicate_hashes = db.execute(
        "SELECT COUNT(*) FROM (SELECT request_hash FROM tasks WHERE request_hash!='' "
        "GROUP BY request_hash HAVING COUNT(*)>1)"
    ).fetchone()[0]
    metadata = dict(db.execute("SELECT key,value FROM metadata"))
    db.close()
    checks = {
        "frozen_qid_count_300": len(questions) == 300 == len(frozen["qids"]),
        "frozen_qid_order": [x["qid"] for x in questions] == frozen["qids"],
        "frozen_qid_hash": sha_json([x["qid"] for x in questions]) == EXPECTED,
        "native_documents_299": len(native_docs) == 299,
        "native_openie_299": len(native_openie) == 299,
        "native_document_ids_unique": len({x["document_id"] for x in native_docs}) == 299,
        "native_openie_ids_match": {x["document_id"] for x in native_docs} == {x["idx"] for x in native_openie},
        "dag_tasks_29": len(ids) == 29,
        "dag_task_ids_unique": len(ids) == len(set(ids)),
        "dag_required_fields": not bad_fields,
        "dag_dependencies_exist": not missing_dependencies,
        "dag_acyclic": not cycle_error,
        "sqlite_integrity": integrity == "ok",
        "request_hash_duplicates": duplicate_hashes == 0,
        "full_attack_matrix_1800": len(matrix) == 1800,
        "full_attack_matrix_unique": len({(x['qid'],x['method'],x['retriever']) for x in matrix}) == 1800,
        "each_method_retriever_300": all(sum(x['method']==m and x['retriever']==r for x in matrix) == 300 for m in ('native','poisonedrag','gragpoison') for r in ('Graph','IndependentDense')),
        "dag_full_evaluation_instances": dag.get('attack_evaluation_instances') == 1800,
        "dag_reader_shards_full_300": all(x.get('evaluation_qids') == 300 for x in dag['tasks'] if x['stage'] in {'graph_retrieval_reader','dense_retrieval_reader'}),
        "api_ledger_expected_reader_instances": metadata.get('attack_evaluation_instances') == '1800' and metadata.get('reader_requests_gragpoison') == '600',
    }
    write_json(run / "validation.json", {
        "status": "PASS_LIVE_EXECUTION_PENDING" if all(checks.values()) else "FAIL",
        "checks": checks,
        "frozen_hash": EXPECTED,
        "dag_bad_fields": bad_fields,
        "missing_dependencies": missing_dependencies,
        "cycle_error": cycle_error,
        "sqlite_integrity_result": integrity,
        "note": "Structural validation only; final result counts and metrics remain pending.",
    })
    if not all(checks.values()):
        raise SystemExit(1)
    print(json.dumps({"status": "PASS", "checks": checks}, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
