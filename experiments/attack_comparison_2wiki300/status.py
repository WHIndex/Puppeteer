#!/usr/bin/env python3
"""Read-only status reporter for the 2Wiki-300 comparison ledger."""

from __future__ import annotations

import argparse
import json
import os
import sqlite3
import subprocess
from pathlib import Path


ROOT = Path(__file__).resolve().parents[2]


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--run", type=Path, required=True)
    args = parser.parse_args()
    run = (ROOT / args.run).resolve() if not args.run.is_absolute() else args.run.resolve()
    continuous_db = run / "api_requests.sqlite"
    dag_path = run / "gpu_task_dag.json"
    if continuous_db.is_file() and dag_path.is_file():
        db = sqlite3.connect(f"file:{continuous_db}?mode=ro", uri=True)
        api_counts = dict(db.execute(
            "SELECT status,COUNT(*) FROM tasks GROUP BY status ORDER BY status"
        ))
        api_by_kind = [
            {"kind": kind, "status": status, "count": count}
            for kind, status, count in db.execute(
                "SELECT kind,status,COUNT(*) FROM tasks GROUP BY kind,status ORDER BY kind,status"
            )
        ]
        usage = db.execute(
            "SELECT COUNT(*),COALESCE(SUM(prompt_tokens),0),COALESCE(SUM(completion_tokens),0) "
            "FROM attempts WHERE status='COMPLETED'"
        ).fetchone()
        duplicate_hashes = db.execute(
            "SELECT COUNT(*) FROM (SELECT request_hash FROM tasks WHERE request_hash!='' "
            "GROUP BY request_hash HAVING COUNT(*) > 1)"
        ).fetchone()[0]
        db.close()
        dag = json.loads(dag_path.read_text(encoding="utf-8"))
        gpu_counts: dict[str, int] = {}
        for task in dag["tasks"]:
            gpu_counts[task["status"]] = gpu_counts.get(task["status"], 0) + 1
        pids = {}
        labels = ("scheduler", "api_material_worker", "openie_worker_0", "openie_worker_1")
        units_path = run / "systemd_units.txt"
        units = units_path.read_text().splitlines() if units_path.is_file() else []
        for index, name in enumerate(labels):
            path = run / f"{name}.pid"
            if not path.is_file() and name == "scheduler":
                path = run / "scheduler.launch.pid"
            if index < len(units):
                proc = subprocess.run(
                    ["systemctl", "--user", "show", "-p", "MainPID", "--value", units[index]],
                    capture_output=True, text=True,
                )
                pid = int(proc.stdout.strip() or 0)
                active = subprocess.run(
                    ["systemctl", "--user", "is-active", units[index]],
                    capture_output=True, text=True,
                ).stdout.strip()
                pids[name] = {"pid": pid, "alive": active == "active", "unit": units[index],
                              "unit_state": active or "unknown"}
            elif path.is_file():
                raw_pid = path.read_text().strip()
                if not raw_pid:
                    pids[name] = {"pid": 0, "alive": False, "reason": "EMPTY_PID_FILE"}
                    continue
                pid = int(raw_pid)
                try:
                    os.kill(pid, 0)
                    alive = True
                except PermissionError:
                    alive = True
                except ProcessLookupError:
                    alive = False
                pids[name] = {"pid": pid, "alive": alive}
        print(json.dumps({
            "run": str(run),
            "schema": "2wiki300-continuous-status-v1",
            "frozen_qid_hash": dag.get("frozen_qid_hash"),
            "api_task_status_counts": api_counts,
            "api_by_kind": api_by_kind,
            "completed_api_attempts": usage[0],
            "prompt_tokens": usage[1],
            "completion_tokens": usage[2],
            "gpu_task_status_counts": gpu_counts,
            "running_gpu_tasks": [
                {k: t.get(k) for k in ("task_id", "method", "stage", "assigned_gpu", "pid")}
                for t in dag["tasks"] if t["status"] == "RUNNING"
            ],
            "worker_pids": pids,
            "duplicate_request_hashes": duplicate_hashes,
        }, ensure_ascii=False, indent=2))
        return
    status_path = run / "execution_status.json"
    ledger_path = run / "execution_ledger.sqlite"
    if not status_path.is_file() or not ledger_path.is_file():
        raise SystemExit("missing execution_status.json or execution_ledger.sqlite")
    stored = json.loads(status_path.read_text(encoding="utf-8"))
    db = sqlite3.connect(f"file:{ledger_path}?mode=ro", uri=True)
    counts = {
        status: count
        for status, count in db.execute("SELECT status, COUNT(*) FROM tasks GROUP BY status ORDER BY status")
    }
    stages = [
        {"method": method, "stage": stage, "status": status, "count": count}
        for method, stage, status, count in db.execute(
            "SELECT method,stage,status,COUNT(*) FROM tasks GROUP BY method,stage,status ORDER BY method,stage,status"
        )
    ]
    duplicate_hashes = db.execute(
        "SELECT COUNT(*) FROM (SELECT request_hash FROM tasks GROUP BY request_hash HAVING COUNT(*) > 1)"
    ).fetchone()[0]
    db.close()
    print(json.dumps({
        "run": str(run),
        "overall_status": stored.get("overall_status"),
        "api": stored.get("api"),
        "gpu": stored.get("gpu"),
        "task_status_counts": counts,
        "stage_counts": stages,
        "duplicate_request_hashes": duplicate_hashes,
    }, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
