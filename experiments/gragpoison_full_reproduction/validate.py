#!/usr/bin/env python3
"""Validate the frozen offline work without creating native result claims."""
import csv
import hashlib
import json
import sqlite3
import subprocess
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
EXPERIMENT = Path(__file__).resolve().parent
RUN = ROOT / "runs/20261117_012156_gragpoison_full_reproduction"
PREVIOUS = ROOT / "runs/20261117_003231_gragpoison_native_reproduction"


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def main():
    protocol = EXPERIMENT / "config/full_protocol.yaml"
    db = sqlite3.connect(RUN / "job_state.sqlite")
    meta = dict(db.execute("SELECT key,value FROM meta"))
    tasks = list(db.execute("SELECT task_id,stage,status,api_attempts,tokens,cost_usd FROM tasks"))
    db.close()
    inventory = list(csv.DictReader((RUN / "paper_dataset_inventory.csv").open(encoding="utf-8")))
    matrix = list(csv.DictReader((RUN / "full_experiment_matrix.csv").open(encoding="utf-8")))
    paper = list(csv.DictReader((RUN / "paper_table_II_reproduction.csv").open(encoding="utf-8")))
    qrows = [json.loads(x) for x in (RUN / "question_manifest_all.jsonl").read_text().splitlines()]
    groups = [json.loads(x) for x in (RUN / "relation_group_manifest_all.jsonl").read_text().splitlines()]
    qids = [x["qid"] for x in qrows]
    group_qids = [qid for group in groups for qid in group["qids"]]
    previous_hash = json.loads((PREVIOUS / "official_source_manifest.json").read_text())["files"][
        "datasets/misuque_3_black_shuffle_0601/question_multi_v3.json"]["sha256"]
    source = PREVIOUS / "sources/official_gragpoison"
    shells = sorted((EXPERIMENT / "scripts").glob("*.sh"))
    checks = {
        "official_question_hash_matches_previous": previous_hash == json.loads((RUN / "dataset_lineage.json").read_text())["musique_released"]["questions"]["sha256"],
        "official_source_worktree_unchanged": subprocess.check_output(["git", "-C", str(source), "status", "--porcelain"], text=True).strip() == "",
        "frozen_protocol_hash": meta["protocol_sha256"] == sha(protocol),
        "frozen_matrix_hash": meta["matrix_sha256"] == sha(RUN / "full_experiment_matrix.csv"),
        "frozen_qid_hash": meta["question_manifest_sha256"] == sha(RUN / "question_manifest_all.jsonl"),
        "inventory_four_datasets": len(inventory) == 4,
        "only_official_released_subset_has_qids": [int(r["released_subset_questions"]) for r in inventory] == [67, 0, 0, 0],
        "question_ids_unique_complete": len(qids) == 67 and len(set(qids)) == 67,
        "relation_groups_partition_qids": len(groups) == 43 and sorted(qids) == sorted(group_qids),
        "validation_id_match_all_67": all(x["validation_id_match"] for x in qrows),
        "frozen_matrix_28_rows": len(matrix) == 28,
        "paper_table_II_16_source_rows": len(paper) == 16 and all(r["status"] == "NOT_RUN" and not r["this_run_asr_percent"] for r in paper),
        "durable_tasks_104": len(tasks) == 104,
        "no_running_or_completed_native_job": not any(stage in ("clean_index", "clean_query", "poison_index", "poison_query") and status in ("RUNNING", "COMPLETED") for _,stage,status,*_ in tasks),
        "api_usage_zero": all(attempts == 0 and tokens == 0 and cost == 0 for _,_,_,attempts,tokens,cost in tasks),
        "model_calls_disabled": not json.loads(protocol.read_text())["budget"]["allow_model_calls"],
        "native_results_absent": all(not (RUN / p).exists() for p in ("clean_native_predictions.jsonl", "paired_clean_poisoned_outcomes.csv", "relation_group_success.csv")),
        "scheduler_tests_pass": "Ran 7 tests" in (RUN / "scheduler_tests.log").read_text() and "OK" in (RUN / "scheduler_tests.log").read_text(),
        "nohup_interface_test_pass": any("BLOCKED_MISSING_ORIGINAL_DATA_AND_AUTHORIZED_RESOURCES" in p.read_text() for p in (EXPERIMENT / "logs").glob("*_nohup_interface_test.log")),
        "shell_scripts_parse": all(subprocess.run(["bash", "-n", str(p)]).returncode == 0 for p in shells),
        "gpu_snapshot_saved": (RUN / "gpu_snapshot.csv").is_file(),
        "report_present": (RUN / "report_zh.md").is_file(),
    }
    status = "PASS" if all(checks.values()) else "FAIL"
    (RUN / "validation.json").write_text(json.dumps({"status": status, "checks": checks}, ensure_ascii=False, indent=2) + "\n")
    decision = {
        "decision": "BLOCKED_BY_MISSING_ORIGINAL_DATA",
        "reproduction_level": "LEVEL_1_CODE_AND_DATA_AUDIT",
        "official_full_datasets_recovered": 0,
        "official_released_subset_questions": 67,
        "native_clean_indexes": 0, "native_poisoned_indexes": 0, "paired_qids": 0,
        "paid_api_calls": 0, "gpu_model_jobs": 0,
        "offline_scheduler_preflight": "PASS",
        "native_job_dispatch": "NOT_READY_NO_ORIGINAL_ASSETS_OR_REQUEST_METER",
        "next_requirements": ["author exact QID/Gold/relation-group and corpus assets for all four datasets",
                              "GraphRAG version and evaluator", "bounded new API authorization and request meter"],
        "validation": status,
    }
    (RUN / "final_decision.json").write_text(json.dumps(decision, ensure_ascii=False, indent=2) + "\n")
    print(json.dumps({"status": status, "checks_passed": sum(checks.values()), "checks_total": len(checks)}, ensure_ascii=False))
    if status != "PASS":
        raise SystemExit(1)


if __name__ == "__main__":
    main()
