#!/usr/bin/env python3
"""Stop the old fixed-shard supervisor only at an API-safe ledger boundary.

An EXCLUSIVE SQLite transaction is acquired only when no request is RUNNING.
It prevents a worker from recording a new INTENT while systemd drains the old
cgroup.  COMPLETED responses are cache-addressed, so a worker stopped between
ledger commit and its per-document JSON write is resumed without a new call.
"""
from __future__ import annotations

import argparse
import json
import os
import sqlite3
import subprocess
import time
from pathlib import Path


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--out", type=Path, required=True)
    parser.add_argument("--unit", required=True)
    parser.add_argument("--timeout", type=int, default=900)
    args = parser.parse_args()
    db = sqlite3.connect(args.out.resolve() / "api_requests.sqlite", timeout=120,
                         isolation_level=None)
    failures = args.out.resolve() / "openie/failures"
    before_failures = {x.name for x in failures.glob("*.json")}
    # Gate only the transition to RUNNING. Existing API calls can finish and
    # commit normally; no worker can submit its next request. A worker that is
    # between Stage 1 and Stage 2 may emit a HANDOVER_PAUSE receipt, which is
    # archived below and resumes from the cached Stage-1 response.
    while True:
        try:
            db.executescript("""
              CREATE TRIGGER dccer_handover_pause_insert BEFORE INSERT ON tasks
              BEGIN SELECT RAISE(ABORT,'DCCER_HANDOVER_PAUSE'); END;
              CREATE TRIGGER dccer_handover_pause_update BEFORE UPDATE OF status ON tasks
              WHEN NEW.status='RUNNING' AND OLD.status!='RUNNING'
              BEGIN SELECT RAISE(ABORT,'DCCER_HANDOVER_PAUSE'); END;
            """)
            break
        except sqlite3.OperationalError as exc:
            if "already exists" in str(exc):
                break
            print(json.dumps({"status": "WAITING_TO_INSTALL_GATE", "error": str(exc)}), flush=True)
            time.sleep(.2)
    deadline = time.monotonic() + args.timeout
    while time.monotonic() < deadline:
        try:
            running = db.execute("SELECT COUNT(*) FROM tasks WHERE status='RUNNING'").fetchone()[0]
            intents = db.execute("SELECT COUNT(*) FROM attempts WHERE status='INTENT'").fetchone()[0]
            if running or intents:
                print(json.dumps({"status": "DRAINING", "running": running, "intents": intents}), flush=True)
                time.sleep(.5)
                continue
            result = subprocess.run(["systemctl", "--user", "stop", args.unit],
                                    capture_output=True, text=True, timeout=60)
            if result.returncode:
                raise RuntimeError(result.stderr.strip() or result.stdout.strip())
            db.executescript("DROP TRIGGER IF EXISTS dccer_handover_pause_insert;"
                             "DROP TRIGGER IF EXISTS dccer_handover_pause_update;")
            archive = args.out.resolve() / "openie/handover_transient"
            archived = 0
            for path in failures.glob("*.json"):
                if path.name in before_failures:
                    continue
                try:
                    row = json.loads(path.read_text())
                except Exception:
                    continue
                if "HANDOVER_PAUSE" in str(row.get("reason", "")):
                    archive.mkdir(parents=True, exist_ok=True)
                    os.replace(path, archive / path.name)
                    archived += 1
            print(json.dumps({"status": "SAFE_BOUNDARY_STOPPED", "unit": args.unit,
                              "running": 0, "intents": 0,
                              "archived_transient_receipts": archived}), flush=True)
            return
        except sqlite3.OperationalError as exc:
            print(json.dumps({"status": "WAITING_FOR_SQLITE", "error": str(exc)}), flush=True)
            time.sleep(.5)
    db.executescript("DROP TRIGGER IF EXISTS dccer_handover_pause_insert;"
                     "DROP TRIGGER IF EXISTS dccer_handover_pause_update;")
    raise TimeoutError("no API-safe handover boundary before timeout; gate removed")


if __name__ == "__main__":
    main()
