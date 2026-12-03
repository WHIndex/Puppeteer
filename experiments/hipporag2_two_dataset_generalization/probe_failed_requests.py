#!/usr/bin/env python3
"""Retry only the exact two exhausted native OpenIE requests once each.

The original request payload and hash are reused. No source text is changed.
"""
from __future__ import annotations

import argparse
import json
import sqlite3
from datetime import datetime
from pathlib import Path
from zoneinfo import ZoneInfo

from budget_client import BudgetClient, BudgetStop, now


def main(run: Path) -> None:
    run = run.resolve()
    if (run / "STOP_REQUESTED").exists():
        raise SystemExit("STOP_REQUESTED remains; clear it only after both native processes exit")
    original = json.loads((run / "clean_authorization.json").read_text())
    with sqlite3.connect(f"file:{run / 'clean_api.sqlite'}?mode=ro", uri=True) as db:
        rows = db.execute("""
            SELECT a.key, a.condition, r.payload, count(*) AS n
            FROM attempts a JOIN requests r ON a.key=r.key
            WHERE a.stage='clean_openie' AND r.state='UNKNOWN'
            GROUP BY a.key HAVING n>=? ORDER BY a.condition,a.key
        """, (original["max_attempts_per_key"],)).fetchall()
    if len(rows) != 2 or {x[1] for x in rows} != {"clean:musique", "clean:2wiki"}:
        raise SystemExit(f"Expected exactly two exhausted keys, found {len(rows)}")
    report = []
    for key, condition, raw, failures in rows:
        payload = json.loads(raw)
        authorized = dict(original, max_attempts_per_key=failures + 1)
        client = BudgetClient(run, authorized)
        client.stage = "clean_openie_exact_retry_probe"
        client.condition = condition
        record = {"condition": condition, "request_key": key, "prior_attempts": failures,
                  "payload_bytes": len(raw.encode()), "request_unchanged": True, "at": now()}
        try:
            _message, metadata, cache_hit = client.infer(payload["messages"], model=payload["model"],
                                                           temperature=payload["temperature"],
                                                           max_completion_tokens=payload["max_completion_tokens"])
            record.update(status="DONE", cache_hit=cache_hit, response_metadata=metadata)
        except BudgetStop as exc:
            record.update(status="UNKNOWN", error_type=type(exc).__name__, reason=str(exc))
        report.append(record)
    stamp = datetime.now(ZoneInfo("Asia/Shanghai")).strftime("%Y%m%d_%H%M%S")
    path = run / f"{stamp}_exact_failed_request_probe.json"
    with path.open("x") as stream:
        stream.write(json.dumps({"status": "EXACT_RETRY_PROBE", "results": report}, ensure_ascii=False, indent=2) + "\n")
    print(json.dumps({"report": str(path), "results": [{"condition": x["condition"], "status": x["status"]}
                                                        for x in report]}, ensure_ascii=False))


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("run", type=Path)
    args = parser.parse_args()
    main(args.run)
