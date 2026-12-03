from __future__ import annotations

import argparse
import json
import subprocess
import time
from pathlib import Path

from .initialize import atomic_json, now_iso


CANARY_UNIT = "hippoattack-dccer-fixed900-openie-keepalive-canary-20261129.service"
POOL_UNIT = "hippoattack-dccer-fixed900-pooled-openie-proxy8-supervisor-20261129.service"
NEW_POOL_UNIT = "hippoattack-dccer-fixed900-pooled-openie-proxy4-supervisor-20261129.service"


def active(unit: str) -> bool:
    state = subprocess.run(
        ["systemctl", "--user", "is-active", unit], check=False, text=True, capture_output=True
    ).stdout.strip()
    return state in {"active", "activating", "reloading"}


def main() -> None:
    parser = argparse.ArgumentParser(); parser.add_argument("--graph", required=True, type=Path)
    parser.add_argument("--threshold", type=float, default=0.80); args = parser.parse_args()
    graph = args.graph.resolve(); log = graph / "logs/keepalive-canary-20.log"
    receipt = graph / "openie/keepalive_canary_handoff.json"
    while active(CANARY_UNIT):
        atomic_json(receipt, {"status": "WAITING_CANARY", "updated_at": now_iso()})
        time.sleep(20)
    rows = []
    if log.exists():
        for line in log.read_text(encoding="utf-8", errors="replace").splitlines():
            try:
                value = json.loads(line)
            except json.JSONDecodeError:
                continue
            if value.get("worker") == "keepalive-canary-20":
                rows.append(value)
    completed = sum(row.get("status") == "COMPLETED" for row in rows)
    rate = completed / len(rows) if rows else 0.0
    base = {
        "documents_observed": len(rows), "completed": completed,
        "completion_rate": rate, "promotion_threshold": args.threshold,
        "transport_change_only": True, "prompt_or_model_changed": False,
        "updated_at": now_iso(),
    }
    if len(rows) != 20:
        atomic_json(receipt, {"status": "CANARY_INCOMPLETE_NO_HANDOVER", **base})
        return

    # Existing workers check this only between documents; no in-flight request
    # is interrupted. The parent service exits after all children drain.
    stop = graph / "STOP_REQUESTED"; stop.touch()
    deadline = time.time() + 900
    while active(POOL_UNIT) and time.time() < deadline:
        atomic_json(receipt, {"status": "DRAINING_OLD_FRESH_CONNECTION_WORKERS", **base})
        time.sleep(10)
    if active(POOL_UNIT):
        atomic_json(receipt, {"status": "HANDOVER_BLOCKED_OLD_WORKERS_NOT_DRAINED", **base})
        return
    subprocess.run(["systemctl", "--user", "enable", "--now", NEW_POOL_UNIT], check=True)
    time.sleep(3)
    outcome = "CANARY_PASS" if rate >= args.threshold else "CANARY_FAIL_HIGH_UNKNOWN_THROTTLE"
    atomic_json(receipt, {
        "status": f"SWITCHED_PROXY_KEEPALIVE_4_WORKERS_{outcome}" if active(NEW_POOL_UNIT) else "PROMOTION_START_FAILED",
        **base,
    })


if __name__ == "__main__":
    main()
