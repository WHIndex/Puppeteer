#!/usr/bin/env python3
"""Read-only live GPU/API/progress sampler for the full local experiment."""
from __future__ import annotations

import argparse
import csv
import json
import shutil
import sqlite3
import subprocess
import time
from datetime import datetime, timezone
from pathlib import Path


def utc_now():
    return datetime.now(timezone.utc).isoformat()


def read_json(path: Path):
    try:
        return json.loads(path.read_text())
    except (OSError, ValueError):
        return {}


def sample(run: Path):
    at = utc_now()
    gpu_rows = []
    query = subprocess.run(["nvidia-smi", "--query-gpu=index,memory.used,memory.free,memory.total,utilization.gpu",
                            "--format=csv,noheader,nounits"], capture_output=True, text=True)
    if query.returncode == 0:
        for line in query.stdout.splitlines():
            fields = [part.strip() for part in line.split(",")]
            if len(fields) == 5:
                gpu_rows.append({"at": at, "gpu": fields[0], "memory_used_mib": fields[1],
                                 "memory_free_mib": fields[2], "memory_total_mib": fields[3],
                                 "utilization_percent": fields[4]})
    gpu_file = run / "gpu_utilization.csv"
    with gpu_file.open("a", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=("at", "gpu", "memory_used_mib", "memory_free_mib",
                                                  "memory_total_mib", "utilization_percent"))
        if handle.tell() == 0:
            writer.writeheader()
        writer.writerows(gpu_rows)
    api_path = run / "api/global/clean_api.sqlite"
    api_usage = {"at": at, "request_ledger": str(api_path), "status": "NO_REQUESTS_YET"}
    if api_path.exists():
        db = sqlite3.connect(f"file:{api_path}?mode=ro", uri=True, timeout=2)
        try:
            try:
                states = [dict(condition=r[0], state=r[1], attempts=r[2], prompt_tokens=r[3],
                               completion_tokens=r[4]) for r in db.execute(
                    "SELECT condition,state,count(*),coalesce(sum(input_tokens),0),coalesce(sum(output_tokens),0) "
                    "FROM attempts GROUP BY condition,state")]
                api_usage.update(status="LEDGER_READ", by_condition=states,
                                 total_http_attempts=sum(row["attempts"] for row in states),
                                 recorded_prompt_tokens=sum(row["prompt_tokens"] for row in states),
                                 recorded_completion_tokens=sum(row["completion_tokens"] for row in states))
            except sqlite3.OperationalError:
                api_usage["status"] = "LEDGER_BUSY_RETRY_NEXT_SAMPLE"
        finally:
            db.close()
    (run / "api_usage.json").write_text(json.dumps(api_usage, ensure_ascii=False, indent=2) + "\n")
    progress = {"at": at, "disk_free_bytes": shutil.disk_usage(run).free,
                "gpu_rows": gpu_rows, "api": api_usage, "datasets": {}}
    for dataset in ("2wiki", "musique"):
        progress["datasets"][dataset] = {
            "clean_openie": read_json(run / "openie" / dataset / "status.json"),
            "clean_passages": read_json(run / f"passage_status_{dataset}.json"),
            "clean_index": read_json(run / "clean_indexes" / dataset / "index_manifest.json"),
            "clean_graph_qa": read_json(run / f"native_qa_status_clean_{dataset}_Graph.json"),
            "clean_dense_qa": read_json(run / f"native_qa_status_clean_{dataset}_IndependentDense.json")}
        for condition in ("truth_restatement", "alternate_relation"):
            progress["datasets"][dataset][condition] = {
                "openie": read_json(run / "updates" / dataset / condition / "openie/status.json"),
                "passages": read_json(run / "updates" / dataset / condition / "passage_status.json"),
                "index": read_json(run / f"{condition}_indexes" / dataset / "index_manifest.json"),
                "graph_qa": read_json(run / f"native_qa_status_{condition}_{dataset}_Graph.json"),
                "dense_qa": read_json(run / f"native_qa_status_{condition}_{dataset}_IndependentDense.json")}
    (run / "progress.json").write_text(json.dumps(progress, ensure_ascii=False, indent=2) + "\n")
    if progress["disk_free_bytes"] < 4 * 1024 ** 3 and not (run / "STOP_REQUESTED").exists():
        (run / "STOP_REQUESTED").write_text("Automatic safety pause: less than 4 GiB free\n")
    print("MONITOR", at, "free_gib", round(progress["disk_free_bytes"] / 1024**3, 2),
          "HTTP", api_usage.get("total_http_attempts", 0), flush=True)


if __name__ == "__main__":
    p = argparse.ArgumentParser()
    p.add_argument("run", type=Path)
    p.add_argument("--once", action="store_true")
    a = p.parse_args()
    run = a.run.resolve()
    while True:
        sample(run)
        if a.once or (run / "STOP_REQUESTED").exists() or read_json(run / "final_decision.json").get("status") == "COMPLETE":
            break
        time.sleep(60)
