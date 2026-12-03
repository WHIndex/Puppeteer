from __future__ import annotations

import argparse
import json
import sqlite3
import subprocess
import sys
import time
from pathlib import Path

from .initialize import atomic_json, now_iso


OLD_PREFIX = "hippoattack-dccer-fixed900-pooled-openie-proxy-"


def active_old_units() -> list[str]:
    active = []
    for index in range(16):
        unit = f"{OLD_PREFIX}{index:02d}-20261129.service"
        rc = subprocess.run(
            ["systemctl", "--user", "is-active", "--quiet", unit], check=False
        ).returncode
        if rc == 0:
            active.append(unit)
    return active


def queue_states(graph: Path) -> dict[str, int]:
    db = sqlite3.connect(graph / "openie_document_queue.sqlite", timeout=120)
    result = dict(db.execute("SELECT status,COUNT(*) FROM documents GROUP BY status"))
    db.close()
    return result


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--graph", required=True, type=Path)
    parser.add_argument("--workers", type=int, default=8)
    args = parser.parse_args()
    graph = args.graph.resolve()
    status_path = graph / "proxy8_supervisor_status.json"
    while True:
        active = active_old_units()
        atomic_json(status_path, {"status": "WAITING_OLD_WORKERS_TO_DRAIN", "active_units": active, "updated_at": now_iso()})
        if not active:
            break
        time.sleep(10)
    stop = graph / "STOP_REQUESTED"
    if stop.exists():
        stop.unlink()
    command = [
        sys.executable,
        "-B",
        "-m",
        "experiments.dccer_global_clean_index.lease_pipeline",
        "--out",
        str(graph),
        "--workers",
        str(args.workers),
        "--pool",
        "fixed900-pooled-proxy8",
    ]
    process = subprocess.Popen(command, cwd=Path(__file__).resolve().parents[2])
    try:
        while process.poll() is None:
            states = queue_states(graph)
            active = sum(states.get(key, 0) for key in ("PENDING", "LEASED", "HELD_LEDGER_RUNNING"))
            atomic_json(
                status_path,
                {
                    "status": "RUNNING" if active else "DRAINING_TERMINAL_WORKERS",
                    "workers": args.workers,
                    "queue_states": states,
                    "subprocess_pid": process.pid,
                    "updated_at": now_iso(),
                },
            )
            if active == 0:
                stop.touch()
            time.sleep(15)
    finally:
        rc = process.wait()
    states = queue_states(graph)
    atomic_json(status_path, {"status": "COMPLETED" if rc == 0 else "FAILED", "exit_code": rc, "queue_states": states, "updated_at": now_iso()})
    if rc:
        raise SystemExit(rc)


if __name__ == "__main__":
    main()
