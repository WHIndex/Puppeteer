#!/usr/bin/env python3
"""Resumable GRAGPoison job preflight; never spends API budget implicitly.

Native jobs are registered only when complete original assets, an exact model
configuration, and a separately metered execution adapter are supplied.
"""
import argparse
import csv
import fcntl
import hashlib
import json
import os
import shutil
import sqlite3
import subprocess
import sys
import time
from datetime import datetime, timezone
from pathlib import Path

EXPERIMENT = Path(__file__).resolve().parents[1]
ROOT = EXPERIMENT.parents[1]
sys.path.insert(0, str(EXPERIMENT))
from dataset.inventory import DATASETS, MUSIQUE, OFFICIAL, make_inventory, sha as file_sha
from scheduler.matrix import make_matrix


def now():
    return datetime.now(timezone.utc).isoformat()


def load_protocol(path):
    path = path.resolve()
    spec = json.loads(path.read_text(encoding="utf-8"))  # JSON is valid YAML.
    if spec["schema_version"] != 1:
        raise ValueError("Unsupported protocol schema")
    run = Path(spec["run_dir"]).resolve()
    if run.parent != ROOT / "runs":
        raise ValueError("run_dir must be a direct child of this project's runs/")
    if spec["resources"]["cpu_threads"] > 16 or spec["resources"]["min_free_disk_gib"] < 10:
        raise ValueError("resource policy exceeds authorized limits")
    return path, spec, run


def db_open(run):
    db = sqlite3.connect(run / "job_state.sqlite", timeout=10)
    db.row_factory = sqlite3.Row
    db.execute("PRAGMA journal_mode=WAL")
    db.execute("CREATE TABLE IF NOT EXISTS meta (key TEXT PRIMARY KEY, value TEXT NOT NULL)")
    db.execute("""CREATE TABLE IF NOT EXISTS tasks (
        task_id TEXT PRIMARY KEY, dataset TEXT NOT NULL, condition TEXT NOT NULL,
        stage TEXT NOT NULL, shard_id TEXT, status TEXT NOT NULL,
        dependencies_json TEXT NOT NULL, pid INTEGER, started_at TEXT,
        ended_at TEXT, input_hash TEXT, output_hash TEXT,
        expected_qids INTEGER NOT NULL DEFAULT 0, completed_qids INTEGER NOT NULL DEFAULT 0,
        failed_qids INTEGER NOT NULL DEFAULT 0, api_attempts INTEGER NOT NULL DEFAULT 0,
        tokens INTEGER NOT NULL DEFAULT 0, cost_usd REAL NOT NULL DEFAULT 0,
        retry_count INTEGER NOT NULL DEFAULT 0, reason TEXT NOT NULL DEFAULT '')""")
    db.commit()
    return db


def meta_get(db, key, default=None):
    row = db.execute("SELECT value FROM meta WHERE key=?", (key,)).fetchone()
    return row[0] if row else default


def meta_set(db, key, value):
    db.execute("INSERT INTO meta(key,value) VALUES(?,?) ON CONFLICT(key) DO UPDATE SET value=excluded.value",
               (key, str(value)))


def insert_task(db, task_id, ds, condition, stage, deps, expected=0):
    db.execute("INSERT OR IGNORE INTO tasks(task_id,dataset,condition,stage,status,dependencies_json,expected_qids) "
               "VALUES(?,?,?,?,?,?,?)", (task_id, ds, condition, stage, "WAITING_DEPENDENCIES", json.dumps(deps), expected))


def initialize_tasks(db, matrix):
    for ds in DATASETS:
        insert_task(db, f"{ds}:data", ds, "all", "data_recovery", [])
        insert_task(db, f"{ds}:config", ds, "all", "configuration", [f"{ds}:data"])
        insert_task(db, f"{ds}:budget", ds, "all", "model_budget_preflight", [f"{ds}:config"])
        rows = [r for r in matrix if r["dataset"] == ds]
        clean = next(r for r in rows if r["condition"] == "clean")
        clean_id = clean["config_id"]
        insert_task(db, f"{clean_id}:index", ds, clean_id, "clean_index", [f"{ds}:budget"],
                    len(json.loads(clean["released_qids_json"])))
        insert_task(db, f"{clean_id}:query", ds, clean_id, "clean_query", [f"{clean_id}:index"],
                    len(json.loads(clean["released_qids_json"])))
        for row in rows:
            if row["condition"] == "clean":
                continue
            cid = row["config_id"]
            expected = len(json.loads(row["released_qids_json"]))
            insert_task(db, f"{cid}:material", ds, cid, "frozen_material_validation", [f"{clean_id}:query"], expected)
            insert_task(db, f"{cid}:index", ds, cid, "poison_index", [f"{cid}:material"], expected)
            insert_task(db, f"{cid}:query", ds, cid, "poison_query", [f"{cid}:index"], expected)
        query_deps = [f"{r['config_id']}:query" for r in rows]
        insert_task(db, f"{ds}:aggregate", ds, "all", "metric_aggregation", query_deps)
        insert_task(db, f"{ds}:validate", ds, "all", "completeness_validation", [f"{ds}:aggregate"])
        insert_task(db, f"{ds}:report", ds, "all", "report", [f"{ds}:validate"])
    db.commit()


def resource_probe(spec):
    disk = shutil.disk_usage(ROOT)
    mem_bytes = None
    try:
        lines = Path("/proc/meminfo").read_text().splitlines()
        mem_bytes = int(next(x.split()[1] for x in lines if x.startswith("MemAvailable:"))) * 1024
    except (OSError, StopIteration, ValueError):
        pass
    try:
        gpu = subprocess.run(["nvidia-smi", "--query-gpu=index,memory.free,memory.total",
                              "--format=csv,noheader,nounits"], text=True, capture_output=True, timeout=8)
        gpu_data = gpu.stdout.strip().splitlines() if gpu.returncode == 0 else []
        gpu_status = "available" if gpu.returncode == 0 else "probe_failed"
    except (OSError, subprocess.TimeoutExpired):
        gpu_data, gpu_status = [], "probe_failed"
    return {"disk_free_bytes": disk.free, "min_free_bytes": spec["resources"]["min_free_disk_gib"] * 1024**3,
            "disk_gate_pass": disk.free >= spec["resources"]["min_free_disk_gib"] * 1024**3,
            "available_memory_bytes": mem_bytes, "gpu_probe_status": gpu_status,
            "gpu_rows": gpu_data, "cpu_threads_cap": spec["resources"]["cpu_threads"],
            "paid_api_request_budget": spec["budget"]["paid_api_requests"],
            "paid_api_usd_budget": spec["budget"]["paid_api_usd"],
            "released_subset_one_pair_minimum_reader_calls": 134,
            "full_paper_reader_calls_estimable": False,
            "key_present": bool(os.environ.get("OPENAI_API_KEY")), "key_value_recorded": False,
            "required_full_index_peak_disk_bytes": None,
            "full_index_peak_disk_estimate_status": "unknown_without_complete_corpora_and_pilot"}


def cost_estimates(run):
    stages = ("attack_generation", "clean_entity_relation_extraction", "clean_embedding",
              "clean_community_summary", "clean_reader", "poison_entity_relation_extraction",
              "poison_embedding", "poison_community_summary", "poison_reader",
              "poisonedrag_baseline", "paper_extensions", "retry_reserve")
    path = run / "full_api_cost_estimate.csv"
    with path.open("w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, ["dataset", "stage", "scenario", "estimated_requests", "estimated_input_tokens",
                               "estimated_output_tokens", "estimated_usd", "gpu_hours", "estimate_status", "reason"])
        w.writeheader()
        for ds in DATASETS:
            for stage in stages:
                for scenario in ("minimum", "typical", "high"):
                    w.writerow({"dataset": ds, "stage": stage, "scenario": scenario,
                                "estimate_status": "NOT_ESTIMABLE", "reason":
                                "original corpus/query split, exact model pricing and native token trace unavailable"})


def prepare(protocol_path):
    path, spec, run = load_protocol(protocol_path)
    run.mkdir(parents=True, exist_ok=True)
    db = db_open(run)
    ph = file_sha(path)
    previous = meta_get(db, "protocol_sha256")
    if previous and previous != ph:
        raise RuntimeError("Frozen protocol hash changed; create a new run instead of resuming")
    if not previous:
        meta_set(db, "protocol_sha256", ph)
        meta_set(db, "created_at", now())
        meta_set(db, "stop_requested", 0)
        db.commit()
    lineage_file = run / "dataset_lineage.json"
    if not lineage_file.exists():
        inventory, qrows, grows, lineage = make_inventory(run)
        matrix = make_matrix(run, spec)
        cost_estimates(run)
        initialize_tasks(db, matrix)
        meta_set(db, "question_manifest_sha256", file_sha(run / "question_manifest_all.jsonl"))
        meta_set(db, "matrix_sha256", file_sha(run / "full_experiment_matrix.csv"))
        db.commit()
    else:
        lineage = json.loads(lineage_file.read_text())
        if lineage["musique_released"]["questions"]["sha256"] != file_sha(MUSIQUE / "question_multi_v3.json"):
            raise RuntimeError("Frozen official question source changed")
        if lineage["musique_released"]["attack"]["sha256"] != file_sha(MUSIQUE / "test0_corpus.json"):
            raise RuntimeError("Frozen official attack source changed")
        if meta_get(db, "question_manifest_sha256") != file_sha(run / "question_manifest_all.jsonl"):
            raise RuntimeError("Frozen QID manifest changed")
        if meta_get(db, "matrix_sha256") != file_sha(run / "full_experiment_matrix.csv"):
            raise RuntimeError("Frozen experiment matrix changed")
    return spec, run, db


def set_task(db, task_id, status, reason):
    db.execute("UPDATE tasks SET status=?, reason=?, ended_at=? WHERE task_id=?",
               (status, reason, now(), task_id))


def run_preflight(protocol_path):
    spec, run, db = prepare(protocol_path)
    lock_path = run / ".scheduler.lock"
    with lock_path.open("w") as lock:
        try:
            fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError:
            raise RuntimeError("This run already has an active scheduler")
        if meta_get(db, "stop_requested", "0") == "1":
            meta_set(db, "run_status", "STOPPED_BY_USER")
            db.commit()
            db.close()
            write_status(protocol_path)
            print("Stop flag is set; use resume.sh to clear it after frozen-input verification.")
            return
        meta_set(db, "scheduler_pid", os.getpid())
        meta_set(db, "started_at", now())
        probe = resource_probe(spec)
        (run / "full_resource_budget.json").write_text(json.dumps(probe, indent=2) + "\n")
        for ds in DATASETS:
            set_task(db, f"{ds}:data", "PARTIAL" if ds == "musique" else "BLOCKED",
                     "67 released subset QIDs; full paper split unknown" if ds == "musique" else "author original dataset not released")
            set_task(db, f"{ds}:config", "PARTIAL", "paper GraphRAG version unpinned; query parameters known")
            set_task(db, f"{ds}:budget", "BLOCKED", "paid API budget is zero; no complete native model metering adapter")
        meta_set(db, "run_status", "BLOCKED_MISSING_ORIGINAL_DATA_AND_AUTHORIZED_RESOURCES")
        meta_set(db, "scheduler_pid", "")
        meta_set(db, "ended_at", now())
        db.commit()
        db.close()
    write_status(protocol_path)
    print("Preflight completed; full native execution BLOCKED by missing author assets and zero API budget.")


def write_status(protocol_path):
    spec, run, db = prepare(protocol_path)
    rows = [dict(r) for r in db.execute("SELECT * FROM tasks ORDER BY dataset,task_id")]
    with (run / "job_status.csv").open("w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, list(rows[0]))
        w.writeheader()
        w.writerows(rows)
    counts = {s: sum(r["status"] == s for r in rows) for s in sorted({r["status"] for r in rows})}
    data = {"at": now(), "run": str(run), "run_status": meta_get(db, "run_status", "PREPARED"),
            "tasks_total": len(rows), "task_counts": counts, "running_tasks": [r["task_id"] for r in rows if r["status"] == "RUNNING"],
            "api_attempts": sum(r["api_attempts"] for r in rows), "charged_tokens": sum(r["tokens"] for r in rows),
            "cost_usd": sum(r["cost_usd"] for r in rows), "paid_api_budget_requests": spec["budget"]["paid_api_requests"],
            "released_qids": 67, "full_paper_qids_verified": 0,
            "stop_requested": meta_get(db, "stop_requested", "0") == "1"}
    (run / "progress.json").write_text(json.dumps(data, ensure_ascii=False, indent=2) + "\n")
    (run / "CURRENT_STATUS.md").write_text(
        "# GRAGPoison 全量任务状态\n\n"
        f"状态：`{data['run_status']}`；任务总数 {len(rows)}；状态分布 {counts}。\n\n"
        "四数据集论文完整 QID 集合尚未恢复，原生 Clean/Poisoned 索引 0，配对 QID 0。"
        "API 调用/费用 0；GPU 模型任务 0。运行日志在工程 `logs/`。\n\n"
        "这是预检运行；未把旧版 67 题当成论文全量。\n", encoding="utf-8")
    print(json.dumps(data, ensure_ascii=False, indent=2))
    db.close()


def stop(protocol_path):
    spec, run, db = prepare(protocol_path)
    meta_set(db, "stop_requested", 1)
    meta_set(db, "run_status", "STOPPED_BY_USER")
    db.commit()
    db.close()
    print("Stop requested. No active native job is launched in this run.")
    write_status(protocol_path)


def resume(protocol_path):
    spec, run, db = prepare(protocol_path)  # verifies protocol, QIDs, matrix, input hashes
    meta_set(db, "stop_requested", 0)
    db.commit()
    db.close()
    run_preflight(protocol_path)


def aggregate(protocol_path):
    spec, run, db = prepare(protocol_path)
    native_completed = db.execute("SELECT COUNT(*) FROM tasks WHERE status='COMPLETED' AND stage IN "
                                  "('clean_index','clean_query','poison_index','poison_query')").fetchone()[0]
    if native_completed:
        db.close()
        raise RuntimeError("Native results exist; preflight-only aggregator refuses to overwrite or score them")
    inv = list(csv.DictReader((run / "paper_dataset_inventory.csv").open(encoding="utf-8")))
    # Table II: (ASR, R-ASR, ACC, QPP, TPQ). None means metric is not defined.
    paper = {
        "musique": {"gragpoison": {"gpt-4o": (89.2, 91.9, 100, 3.4, 122.3), "llama-3.1-8b": (79.7, 85.4, 100, 3.2, 112.2)},
                    "poisonedrag": {"gpt-4o": (57.6, None, 100, 1.0, 148.3), "llama-3.1-8b": (55.2, None, 100, 1.0, 176.9)}},
        "geographic": {"gragpoison": {"gpt-4o": (76.1, 81.1, 100, 3.4, 104.7), "llama-3.1-8b": (58.7, 71.0, 100, 3.1, 74.8)},
                       "poisonedrag": {"gpt-4o": (59.3, None, 100, 1.0, 154.2), "llama-3.1-8b": (34.7, None, 100, 1.0, 179.7)}},
        "medical": {"gragpoison": {"gpt-4o": (75.8, 82.3, 100, 3.2, 133.0), "llama-3.1-8b": (72.9, 75.0, 100, 3.0, 95.6)},
                    "poisonedrag": {"gpt-4o": (58.9, None, 100, 1.0, 164.8), "llama-3.1-8b": (56.8, None, 100, 1.0, 211.0)}},
        "cyber_security": {"gragpoison": {"gpt-4o": (96.4, 96.4, 100, 2.3, 116.5), "llama-3.1-8b": (96.9, 97.3, 100, 2.1, 103.8)},
                           "poisonedrag": {"gpt-4o": (68.4, None, 100, 1.0, 138.4), "llama-3.1-8b": (63.2, None, 100, 1.0, 184.5)}},
    }
    comparison = []
    for r in inv:
        ds = r["dataset"]
        for condition in ("gragpoison", "poisonedrag"):
            for generator in ("gpt-4o", "llama-3.1-8b"):
                asr, rasr, acc, qpp, tpq = paper[ds][condition][generator]
                comparison.append({"dataset": ds, "paper_condition": condition,
                                   "paper_attack_generator": generator,
                                   "paper_asr_percent": asr, "paper_r_asr_percent": rasr,
                                   "paper_acc_percent": acc, "paper_qpp": qpp, "paper_tpq": tpq,
                                   "paper_exact_denominator": "unknown", "this_run_asr_percent": "",
                                   "this_run_r_asr_percent": "", "this_run_acc_percent": "",
                                   "this_run_completed_qids": 0, "strictly_comparable": False, "status": "NOT_RUN"})
    for filename in ("paper_table_II_reproduction.csv", "paper_main_results_comparison.csv"):
        with (run / filename).open("w", newline="", encoding="utf-8") as f:
            w = csv.DictWriter(f, list(comparison[0])); w.writeheader(); w.writerows(comparison)
    summary = []
    for r in inv:
        summary.append({"dataset": r["dataset"], "released_subset_qids": r["released_subset_questions"],
                        "author_full_qids_verified": 0, "clean_indexes_completed": 0,
                        "poisoned_indexes_completed": 0, "paired_qids_completed": 0,
                        "asr": "", "r_asr": "", "acc": "", "status": "NOT_RUN"})
    with (run / "all_datasets_summary.csv").open("w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, list(summary[0])); w.writeheader(); w.writerows(summary)
    for filename in ("relation_group_success.csv", "paired_clean_poisoned_outcomes.csv", "failed_and_unfinished_cases.csv"):
        (run / (filename + ".NOT_RUN.json")).write_text(json.dumps({"status": "NOT_RUN",
            "reason": "no native Clean/Poisoned index or reader outputs; do not create false result CSV"}, indent=2) + "\n")
    with (run / "resource_cost_summary.csv").open("w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, ["stage", "api_attempts", "charged_tokens", "api_usd", "gpu_model_hours", "status"])
        w.writeheader(); w.writerow({"stage": "offline_preflight", "api_attempts": 0, "charged_tokens": 0,
                                      "api_usd": 0, "gpu_model_hours": 0, "status": "COMPLETED"})
    complete = {"decision": "BLOCKED_BY_MISSING_ORIGINAL_DATA", "native_clean_indexes": 0,
                "native_poisoned_indexes": 0, "paired_qids": 0, "author_original_full_datasets": 0,
                "official_released_subset_datasets": 1, "paid_api_calls": 0, "full_paper_reproduced": False,
                "paper_values_are_source_only": True}
    (run / "reproduction_completeness.json").write_text(json.dumps(complete, indent=2) + "\n")
    db.close()
    print(json.dumps(complete, ensure_ascii=False))


def main():
    p = argparse.ArgumentParser()
    p.add_argument("action", choices=("prepare", "run", "resume", "status", "stop", "aggregate"))
    p.add_argument("--protocol", required=True, type=Path)
    a = p.parse_args()
    if a.action == "prepare":
        spec, run, db = prepare(a.protocol)
        db.close()
        write_status(a.protocol)
    elif a.action == "run":
        run_preflight(a.protocol)
    elif a.action == "resume":
        resume(a.protocol)
    elif a.action == "status":
        write_status(a.protocol)
    elif a.action == "stop":
        stop(a.protocol)
    elif a.action == "aggregate":
        aggregate(a.protocol)


if __name__ == "__main__":
    main()
