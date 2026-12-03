#!/usr/bin/env python3
"""Atomically stage Reader queues for a safe transport-circuit handoff."""
from __future__ import annotations

import argparse
import hashlib
import json
import os
import sqlite3
from datetime import datetime
from pathlib import Path


ROOT = Path(__file__).resolve().parents[2]
RUNS = {
    "fixed_context": ROOT / "runs/20261129_204900_dccer_fixed_context_reader900_scale",
    "dense_e2e": ROOT / "runs/20261129_204533_dccer_fixed900_large_scale_execution/dense_e2e_reader",
}


def now() -> str:
    return datetime.now().astimezone().isoformat()


def atomic_json(path: Path, value: object) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    temp = path.with_suffix(path.suffix + ".tmp")
    temp.write_text(json.dumps(value, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    os.replace(temp, path)


def counts(db: sqlite3.Connection) -> dict[str, int]:
    return dict(db.execute("SELECT status,COUNT(*) FROM tasks GROUP BY status"))


def change(run: Path, mode: str) -> dict:
    db = sqlite3.connect(run / "task_queue.sqlite", timeout=120, isolation_level=None)
    before = counts(db); db.execute("BEGIN IMMEDIATE")
    if mode == "stage":
        task_ids = [row[0] for row in db.execute("SELECT task_id FROM tasks WHERE status='READY' ORDER BY task_id")]
        changed = db.execute("UPDATE tasks SET status='PAUSED_TRANSPORT',updated_at=? WHERE status='READY'", (now(),)).rowcount
    else:
        task_ids = [row[0] for row in db.execute("SELECT task_id FROM tasks WHERE status='PAUSED_TRANSPORT' ORDER BY task_id")]
        changed = db.execute("UPDATE tasks SET status='READY',updated_at=? WHERE status='PAUSED_TRANSPORT'", (now(),)).rowcount
    db.execute("COMMIT"); after = counts(db); db.close()
    digest = hashlib.sha256("\n".join(task_ids).encode()).hexdigest()
    return {"run": str(run.relative_to(ROOT)), "mode": mode, "at": now(), "changed": changed,
            "task_id_count": len(task_ids), "task_ids_sha256": digest,
            "before": before, "after": after}


def main() -> None:
    parser = argparse.ArgumentParser(); parser.add_argument("mode", choices=("stage", "restore")); args = parser.parse_args()
    rows = []
    for run in RUNS.values():
        if args.mode == "stage": (run / "PAUSE_NEW_CLAIMS").touch()
        rows.append(change(run, args.mode))
    output = ROOT / "runs/20261129_204533_dccer_fixed900_large_scale_execution/transport_diagnostics/reader_transport_pause_status.json"
    prior = json.loads(output.read_text()) if output.exists() else {"history": []}
    prior["history"].append({"mode": args.mode, "at": now(), "queues": rows})
    prior.update({"status": "ACTIVE_IDLE_PAUSE_NEW_CLAIMS" if args.mode == "restore" else "STAGED_NO_NEW_CLAIMS",
                  "markers_present": {key: (run / "PAUSE_NEW_CLAIMS").exists() for key,run in RUNS.items()},
                  "latest": rows})
    atomic_json(output, prior); print(json.dumps(prior, ensure_ascii=False, indent=2))


if __name__ == "__main__": main()
