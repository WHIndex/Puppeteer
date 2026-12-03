#!/usr/bin/env python3
"""Read-only status exporter for fixed900 bounded API retries."""
from __future__ import annotations

import argparse
import json
import os
import shutil
import sqlite3
import time
from datetime import datetime, timedelta
from pathlib import Path
from typing import Any


ROOT = Path(__file__).resolve().parents[2]
MAIN = ROOT / "runs/20261129_204533_dccer_fixed900_large_scale_execution"
RUNS = {
    "openie": (MAIN / "pooled_graph/api_requests.sqlite", MAIN / "pooled_graph/openie_document_queue.sqlite"),
    "fixed_reader": (ROOT / "runs/20261129_204900_dccer_fixed_context_reader900_scale/api_requests.sqlite", ROOT / "runs/20261129_204900_dccer_fixed_context_reader900_scale/task_queue.sqlite"),
    "dense_reader": (MAIN / "dense_e2e_reader/api_requests.sqlite", MAIN / "dense_e2e_reader/task_queue.sqlite"),
}
OUT = MAIN / "transport_diagnostics/bounded_retry_v1"


def now() -> str:
    return datetime.now().astimezone().isoformat()


def atomic_json(path: Path, value: Any) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = path.with_suffix(path.suffix + ".tmp")
    temporary.write_text(json.dumps(value, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    os.replace(temporary, path)


def atomic_jsonl(path: Path, rows: list[dict[str, Any]]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = path.with_suffix(path.suffix + ".tmp")
    temporary.write_text("".join(json.dumps(row, ensure_ascii=False) + "\n" for row in rows), encoding="utf-8")
    os.replace(temporary, path)


def counts(db: sqlite3.Connection, table: str) -> dict[str, int]:
    return dict(db.execute(f"SELECT status,COUNT(*) FROM {table} GROUP BY status"))


def snapshot() -> dict[str, Any]:
    threshold_30 = (datetime.now().astimezone() - timedelta(minutes=30)).isoformat()
    threshold_60 = (datetime.now().astimezone() - timedelta(minutes=60)).isoformat()
    pipelines = {}
    authorization: list[dict[str, Any]] = []
    for name, (api_path, outer_path) in RUNS.items():
        api = sqlite3.connect(f"file:{api_path}?mode=ro", uri=True, timeout=120)
        api.row_factory = sqlite3.Row
        outer = sqlite3.connect(f"file:{outer_path}?mode=ro", uri=True, timeout=120)
        inner_counts = counts(api, "tasks")
        outer_table = "documents" if name == "openie" else "tasks"
        outer_counts = counts(outer, outer_table)
        completed_30 = api.execute(
            "SELECT COUNT(*) FROM attempts WHERE status='COMPLETED' AND finished_at>=?", (threshold_30,)
        ).fetchone()[0]
        completed_60 = api.execute(
            "SELECT COUNT(*) FROM attempts WHERE status='COMPLETED' AND finished_at>=?", (threshold_60,)
        ).fetchone()[0]
        retries = api.execute(
            "SELECT COUNT(*) FROM attempts WHERE potential_duplicate_billing=1"
        ).fetchone()[0]
        maxed = api.execute(
            "SELECT task_id,qid,request_hash,attempts,last_error,retry_class FROM tasks "
            "WHERE status='UNKNOWN' AND attempts>=4 ORDER BY task_id"
        ).fetchall()
        for row in maxed:
            authorization.append({
                "pipeline": name, "task_id": row["task_id"], "qid": row["qid"],
                "request_hash": row["request_hash"], "attempts_used": row["attempts"],
                "status": "UNKNOWN", "retry_class": row["retry_class"],
                "last_error": row["last_error"], "action": "AWAITING_EXPLICIT_AUTHORIZATION",
            })
        pipelines[name] = {
            "inner_task_states": inner_counts,
            "outer_queue_states": outer_counts,
            "completed_attempts_last_30m": completed_30,
            "completed_attempts_last_60m": completed_60,
            "retry_attempts_total": retries,
            "awaiting_authorization": len(maxed),
        }
        api.close(); outer.close()
    usage = shutil.disk_usage(ROOT)
    value = {
        "status": "RUNNING_BOUNDED_RETRY",
        "updated_at": now(),
        "policy": {
            "max_total_attempts": 4,
            "transient_backoff": "EXPONENTIAL_WITH_JITTER",
            "unknown_preserved": True,
            "http400_retried": False,
            "global_failure_circuit": False,
        },
        "pipelines": pipelines,
        "awaiting_authorization_total": len(authorization),
        "disk_free_gib": round(usage.free / (1024 ** 3), 3),
    }
    atomic_json(OUT / "runtime_status.json", value)
    atomic_jsonl(OUT / "awaiting_authorization_current.jsonl", authorization)
    return value


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--poll", type=float, default=30.0)
    parser.add_argument("--once", action="store_true")
    args = parser.parse_args()
    while True:
        value = snapshot()
        if args.once:
            print(json.dumps(value, ensure_ascii=False, indent=2))
            return
        time.sleep(args.poll)


if __name__ == "__main__":
    main()
