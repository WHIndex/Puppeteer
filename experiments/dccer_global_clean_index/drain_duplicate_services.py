#!/usr/bin/env python3
"""Drain duplicate fixed-shard services without interrupting remote calls."""
from __future__ import annotations

import argparse
import json
import sqlite3
import subprocess
import time
from pathlib import Path


def main() -> None:
    p = argparse.ArgumentParser()
    p.add_argument("--out", type=Path, required=True)
    p.add_argument("--unit", action="append", required=True)
    p.add_argument("--timeout", type=int, default=480)
    a = p.parse_args()
    out = a.out.resolve()
    db = sqlite3.connect(out / "api_requests.sqlite", timeout=120, isolation_level=None)
    trigger_insert = "dccer_controlled_drain_insert"
    trigger_update = "dccer_controlled_drain_update"
    started = time.time()
    stopped = False
    try:
        db.executescript(f"""
        DROP TRIGGER IF EXISTS {trigger_insert};
        DROP TRIGGER IF EXISTS {trigger_update};
        CREATE TRIGGER {trigger_insert} BEFORE INSERT ON tasks
          BEGIN SELECT RAISE(ABORT,'DCCER_CONTROLLED_DRAIN'); END;
        CREATE TRIGGER {trigger_update} BEFORE UPDATE OF status ON tasks
          WHEN NEW.status='RUNNING' AND OLD.status!='RUNNING'
          BEGIN SELECT RAISE(ABORT,'DCCER_CONTROLLED_DRAIN'); END;
        """)
        while time.time() - started < a.timeout:
            running = db.execute(
                "SELECT COUNT(*) FROM tasks WHERE status='RUNNING'"
            ).fetchone()[0]
            print(json.dumps({"running": running, "elapsed": round(time.time()-started, 1)}), flush=True)
            if running == 0:
                for unit in a.unit:
                    subprocess.run(["systemctl", "--user", "stop", unit], check=False)
                stopped = True
                break
            time.sleep(2)
    finally:
        db.executescript(
            f"DROP TRIGGER IF EXISTS {trigger_insert};"
            f"DROP TRIGGER IF EXISTS {trigger_update};"
        )
        db.close()
    print(json.dumps({"status": "DRAINED" if stopped else "TIMEOUT_NO_STOP",
                      "elapsed": round(time.time()-started, 1), "units": a.unit}), flush=True)
    if not stopped:
        raise SystemExit(2)


if __name__ == "__main__":
    main()
