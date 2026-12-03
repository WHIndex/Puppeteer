#!/usr/bin/env python3
"""Pause new fixed900 API claims when transport failures become sustained.

The guard never calls the API and never writes an API/task ledger.  Its sole
runtime action is atomically creating the existing ``PAUSE_NEW_CLAIMS`` marker
for the affected pipeline.  A human-controlled marker removal begins a fresh
monitoring window; the guard never removes a marker itself.
"""
from __future__ import annotations

import argparse
import json
import os
import sqlite3
import time
from datetime import datetime
from pathlib import Path
from typing import Any


ROOT = Path(__file__).resolve().parents[2]
PIPELINES = {
    "openie": {
        "db": ROOT / "runs/20261129_204533_dccer_fixed900_large_scale_execution/pooled_graph/api_requests.sqlite",
        "marker": ROOT / "runs/20261129_204533_dccer_fixed900_large_scale_execution/pooled_graph/openie/PAUSE_NEW_CLAIMS",
    },
    "fixed_reader": {
        "db": ROOT / "runs/20261129_204900_dccer_fixed_context_reader900_scale/api_requests.sqlite",
        "marker": ROOT / "runs/20261129_204900_dccer_fixed_context_reader900_scale/PAUSE_NEW_CLAIMS",
    },
    "dense_reader": {
        "db": ROOT / "runs/20261129_204533_dccer_fixed900_large_scale_execution/dense_e2e_reader/api_requests.sqlite",
        "marker": ROOT / "runs/20261129_204533_dccer_fixed900_large_scale_execution/dense_e2e_reader/PAUSE_NEW_CLAIMS",
    },
}


def now() -> str:
    return datetime.now().astimezone().isoformat()


def atomic_json(path: Path, value: Any) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = path.with_suffix(path.suffix + ".tmp")
    temporary.write_text(json.dumps(value, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    os.replace(temporary, path)


def max_attempt(db_path: Path) -> int:
    db = sqlite3.connect(f"file:{db_path}?mode=ro", uri=True, timeout=120)
    value = int(db.execute("SELECT COALESCE(MAX(attempt_id),0) FROM attempts").fetchone()[0])
    db.close()
    return value


def finished_since(db_path: Path, baseline: int) -> list[dict[str, Any]]:
    db = sqlite3.connect(f"file:{db_path}?mode=ro", uri=True, timeout=120)
    db.row_factory = sqlite3.Row
    rows = db.execute(
        "SELECT attempt_id,status,http_status,error_type,exception_chain,finished_at "
        "FROM attempts WHERE attempt_id>? AND status!='INTENT' ORDER BY attempt_id",
        (baseline,),
    ).fetchall()
    db.close()
    return [dict(row) for row in rows]


def write_marker(path: Path, reason: str) -> None:
    temporary = path.with_suffix(path.suffix + ".tmp")
    temporary.write_text(reason + "\n", encoding="utf-8")
    os.replace(temporary, path)


def load_state(path: Path) -> dict[str, Any]:
    if path.exists():
        return json.loads(path.read_text(encoding="utf-8"))
    return {
        "created_at": now(),
        "policy": {
            "consecutive_unknown": 3,
            "rolling_window": 10,
            "rolling_unknown_limit": 4,
            "auto_unpause": False,
            "ledger_writes": False,
        },
        "pipelines": {},
    }


def tick(state: dict[str, Any]) -> dict[str, Any]:
    for name, paths in PIPELINES.items():
        db_path: Path = paths["db"]
        marker: Path = paths["marker"]
        item = state["pipelines"].setdefault(
            name,
            {"baseline_attempt_id": max_attempt(db_path), "status": "MONITORING", "trips": []},
        )
        if marker.exists():
            item.update({"status": "PAUSED", "marker_present": True, "updated_at": now()})
            continue
        if item.get("status") == "PAUSED":
            # Marker removal is an explicit external resume decision.  Begin a
            # new window without judging the attempts already reviewed.
            item["baseline_attempt_id"] = max_attempt(db_path)
            item["status"] = "MONITORING"
        rows = finished_since(db_path, int(item["baseline_attempt_id"]))
        statuses = [row["status"] for row in rows]
        last_three = statuses[-3:]
        last_ten = statuses[-10:]
        reason = ""
        if len(last_three) == 3 and all(status == "UNKNOWN" for status in last_three):
            reason = "THREE_CONSECUTIVE_UNKNOWN"
        elif len(last_ten) == 10 and sum(status == "UNKNOWN" for status in last_ten) >= 4:
            reason = "FOUR_UNKNOWN_IN_ROLLING_TEN"
        if reason:
            message = (
                f"Transport runtime guard at {now()}: {reason}; prevent new claims. "
                "Existing in-flight request may finish; UNKNOWN is not retried automatically."
            )
            write_marker(marker, message)
            trip = {
                "at": now(),
                "reason": reason,
                "baseline_attempt_id": item["baseline_attempt_id"],
                "latest_attempt_id": rows[-1]["attempt_id"],
                "finished_in_window": len(rows),
                "unknown_in_last_ten": sum(status == "UNKNOWN" for status in last_ten),
            }
            item.setdefault("trips", []).append(trip)
            item["status"] = "PAUSED"
        item.update(
            {
                "marker_present": marker.exists(),
                "finished_in_window": len(rows),
                "completed_in_window": sum(status == "COMPLETED" for status in statuses),
                "unknown_in_window": sum(status == "UNKNOWN" for status in statuses),
                "latest_attempt_id": rows[-1]["attempt_id"] if rows else item["baseline_attempt_id"],
                "last_three": last_three,
                "last_ten": last_ten,
                "updated_at": now(),
            }
        )
    state["updated_at"] = now()
    return state


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--state", type=Path, required=True)
    parser.add_argument("--poll", type=float, default=5.0)
    parser.add_argument("--once", action="store_true")
    args = parser.parse_args()
    state_path = args.state.resolve()
    while True:
        state = tick(load_state(state_path))
        atomic_json(state_path, state)
        if args.once:
            print(json.dumps(state, ensure_ascii=False, indent=2))
            return
        time.sleep(args.poll)


if __name__ == "__main__":
    main()
