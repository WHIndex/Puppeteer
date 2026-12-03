from __future__ import annotations

import argparse
import json
import sqlite3
from pathlib import Path

from .initialize import ROOT, atomic_json, now_iso


RUN = ROOT / "runs/20261129_204533_dccer_fixed900_large_scale_execution"
QUEUES = {
    "fixed_context": ROOT / "runs/20261129_204900_dccer_fixed_context_reader900_scale/task_queue.sqlite",
    "dense_e2e": RUN / "dense_e2e_reader/task_queue.sqlite",
    "semantic": RUN / "semantic_audit_worker_v2/task_queue.sqlite",
}
PAUSE_PLAN = {
    "fixed_context": ["service-w1", "service-w2", "service-w3"],
    "dense_e2e": ["dense-e2e-1"],
    "semantic": ["semantic-v2-0", "semantic-v2-1"],
}


def configure(path: Path, workers: list[str], pause: bool) -> dict:
    db = sqlite3.connect(path, timeout=120)
    db.executescript(
        """
        CREATE TABLE IF NOT EXISTS api_worker_control(
          worker_id TEXT PRIMARY KEY, paused INTEGER NOT NULL,
          reason TEXT NOT NULL, updated_at TEXT NOT NULL
        );
        CREATE TRIGGER IF NOT EXISTS api_worker_pause_before_claim
        BEFORE UPDATE OF status,lease_token ON tasks
        WHEN OLD.status='READY' AND NEW.status='RUNNING'
          AND EXISTS(
            SELECT 1 FROM api_worker_control c
            WHERE c.paused=1 AND NEW.lease_token LIKE c.worker_id || ':%'
          )
        BEGIN
          SELECT RAISE(IGNORE);
        END;
        """
    )
    for worker in workers:
        db.execute(
            "INSERT INTO api_worker_control(worker_id,paused,reason,updated_at) VALUES(?,?,?,?) "
            "ON CONFLICT(worker_id) DO UPDATE SET paused=excluded.paused,reason=excluded.reason,updated_at=excluded.updated_at",
            (worker, int(pause), "HIGH_UNKNOWN_RATE_SUCCESS_THROUGHPUT_PROTECTION", now_iso()),
        )
    db.commit()
    controls = [dict(zip(("worker_id", "paused", "reason", "updated_at"), row)) for row in db.execute(
        "SELECT worker_id,paused,reason,updated_at FROM api_worker_control ORDER BY worker_id"
    )]
    running = db.execute("SELECT COUNT(*) FROM tasks WHERE status='RUNNING'").fetchone()[0]
    db.close()
    return {"controls": controls, "running_inflight_not_interrupted": running}


def main() -> None:
    parser = argparse.ArgumentParser(); parser.add_argument("action", choices=("pause", "resume", "status"))
    args = parser.parse_args(); result = {}
    for name, path in QUEUES.items():
        if args.action == "status":
            result[name] = configure(path, [], False)
        else:
            result[name] = configure(path, PAUSE_PLAN[name], args.action == "pause")
    receipt = {
        "status": "APPLIED" if args.action != "status" else "OBSERVED",
        "action": args.action, "queues": result,
        "does_not_interrupt_inflight": True,
        "does_not_change_requests_or_results": True,
        "created_at": now_iso(),
    }
    atomic_json(RUN / "api_claim_throttle.json", receipt)
    print(json.dumps(receipt, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
