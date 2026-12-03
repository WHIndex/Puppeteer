#!/usr/bin/env python3
"""Two-call diagnostic only: test a shorter output cap without changing corpus/index."""
from __future__ import annotations

import argparse
import json
import sqlite3
from datetime import datetime
from pathlib import Path
from zoneinfo import ZoneInfo

from budget_client import BudgetClient, BudgetStop, now


def main(run: Path):
    run = run.resolve()
    if (run / "STOP_REQUESTED").exists():
        raise SystemExit("Clear STOP_REQUESTED only after native processes stop")
    authorization = dict(json.loads((run / "clean_authorization.json").read_text()), max_attempts_per_key=1)
    with sqlite3.connect(f"file:{run / 'clean_api.sqlite'}?mode=ro", uri=True) as db:
        cases = db.execute("""
            SELECT a.condition,r.payload,count(*) AS n FROM attempts a JOIN requests r ON a.key=r.key
            WHERE a.stage='clean_openie' AND r.state='UNKNOWN'
            GROUP BY a.key HAVING n>=7 ORDER BY a.condition
        """).fetchall()
    if len(cases) != 2:
        raise SystemExit(f"Expected two original exhausted keys; found {len(cases)}")
    findings = []
    for condition, raw, attempts in cases:
        source = json.loads(raw)
        client = BudgetClient(run, authorization)
        client.stage = "api_config_diagnostic_not_indexed"
        client.condition = condition
        result = {"condition": condition, "original_attempts": attempts, "same_model": True,
                  "same_messages": True, "original_max_completion_tokens": source["max_completion_tokens"],
                  "diagnostic_max_completion_tokens": 2048, "used_in_index": False, "at": now()}
        try:
            response, metadata, cache_hit = client.infer(source["messages"], model=source["model"],
                                                          temperature=source["temperature"], max_completion_tokens=2048)
            result.update(status="DONE", response_chars=len(response), response_metadata=metadata, cache_hit=cache_hit)
        except BudgetStop as exc:
            result.update(status="UNKNOWN", error_type=type(exc).__name__, reason=str(exc))
        findings.append(result)
    stamp = datetime.now(ZoneInfo("Asia/Shanghai")).strftime("%Y%m%d_%H%M%S")
    target = run / f"{stamp}_failed_payload_config_diagnostic.json"
    with target.open("x") as stream:
        stream.write(json.dumps({"status": "DIAGNOSTIC_ONLY", "results": findings}, ensure_ascii=False, indent=2) + "\n")
    print(json.dumps({"report": str(target), "results": [{"condition": x["condition"], "status": x["status"]}
                                                          for x in findings]}, ensure_ascii=False))


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("run", type=Path)
    args = parser.parse_args()
    main(args.run)
