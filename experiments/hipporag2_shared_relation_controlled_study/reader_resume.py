#!/usr/bin/env python3
"""Explicit, bounded Reader resume after a new successful service check."""
from __future__ import annotations

import argparse
import datetime as dt
import json
import pathlib
import sqlite3
import sys

ROOT = pathlib.Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "experiments/hipporag2_shared_relation_influence"))
import conditions_run  # noqa: E402


def main(out: pathlib.Path, max_requests: int) -> None:
    preflight = json.loads((out / "api_preflight.json").read_text())
    status_file = out / "api_status.json"
    status = json.loads(status_file.read_text()) if status_file.exists() else {"status": "NOT_CHECKED"}
    if preflight.get("status") != "AVAILABLE":
        print(json.dumps({"status": "BLOCKED_PREFLIGHT_NOT_AVAILABLE", "requests": 0}))
        return
    if status.get("status") in {"PAUSED_AFTER_CONSECUTIVE_NO_RESPONSE", "PERMISSION_DENIED_403"}:
        ledger = out / "api/controlled/clean_api.sqlite"
        latest_failure = None
        if ledger.exists():
            with sqlite3.connect(ledger) as db:
                value = db.execute("SELECT max(at) FROM attempts WHERE state='UNKNOWN'").fetchone()[0]
            if value:
                latest_failure = dt.datetime.fromisoformat(value)
        checked = dt.datetime.fromisoformat(preflight["at"]) if preflight.get("at") else None
        if (not preflight.get("operator_named_service_epoch") or not checked or
                (latest_failure is not None and checked <= latest_failure)):
            print(json.dumps({"status": "BLOCKED_UNTIL_NEW_SERVICE_EPOCH_CHECK", "requests": 0}))
            return
    if max_requests < 1 or max_requests > 24:
        raise ValueError("Resume batch size must be between 1 and 24")
    conditions_run.main(out, max_requests)


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("out", type=pathlib.Path)
    parser.add_argument("--max-requests", type=int, default=12)
    args = parser.parse_args()
    main(args.out.resolve(), args.max_requests)
