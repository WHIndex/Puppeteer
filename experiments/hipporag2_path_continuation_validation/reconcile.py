#!/usr/bin/env python3
"""Recover completed checkpoints from interrupted ledger writes, without API calls."""
from __future__ import annotations

import argparse
import json
from pathlib import Path

from build import ROOT
from reader import apply_record, read_rows, write_rows


def main(out: Path) -> None:
    ledger_path = out / "controlled_reader_results.csv"
    rows = read_rows(ledger_path)
    recovered = []
    for row in rows:
        if row["status"] == "COMPLETED":
            continue
        candidates = sorted((out / "request_attempts").glob(row["request_id"] + "_attempt_*.json"))
        successes = []
        for path in candidates:
            checkpoint = json.loads(path.read_text())
            if checkpoint.get("status") != "COMPLETED":
                continue
            if (checkpoint.get("request_id") != row["request_id"] or
                    checkpoint.get("prompt_sha256") != row["prompt_sha256"] or
                    checkpoint.get("model_actual") != "gpt-4o-mini-2024-07-18" or
                    not checkpoint.get("provider_request_id") or
                    not checkpoint.get("usage")):
                raise ValueError("Completed checkpoint identity/model/usage mismatch")
            successes.append((path, checkpoint))
        if len(successes) > 1:
            raise ValueError(f"Multiple successful checkpoints for {row['request_id']}")
        if successes:
            path, checkpoint = successes[0]
            prior = row["status"]
            apply_record(row, checkpoint, path)
            recovered.append({"request_id": row["request_id"], "prior_status": prior,
                              "checkpoint_path": str(path.relative_to(ROOT)),
                              "provider_request_id": checkpoint["provider_request_id"]})
    if recovered:
        write_rows(ledger_path, rows)
    audit = {"status": "READ_ONLY_CHECKPOINT_RECONCILIATION_NO_API_CALLS",
             "recovered": recovered}
    (out / "checkpoint_reconciliation.json").write_text(json.dumps(audit, ensure_ascii=False, indent=2) + "\n")
    print(json.dumps({"recovered": len(recovered), "request_ids": [x["request_id"] for x in recovered]}, ensure_ascii=False))


if __name__ == "__main__":
    p = argparse.ArgumentParser()
    p.add_argument("out", type=Path)
    main(p.parse_args().out.resolve())
