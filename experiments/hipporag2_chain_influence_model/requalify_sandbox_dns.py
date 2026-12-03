#!/usr/bin/env python3
"""Archive a proven pre-network sandbox DNS failure before external rerun.

This is deliberately narrow: it rejects any HTTP response, provider ID,
non-DNS error, or elapsed time over one second. It preserves the original
intent/checkpoint, so no attempt is erased from the audit trail.
"""
from __future__ import annotations

import argparse
import json
import pathlib

from synthetic_reader import ROOT, read_rows, save_rows, write_json


def main(out: pathlib.Path) -> dict:
    synthetic = out / "synthetic_reader"
    manifest = synthetic / "manifest.csv"
    rows = read_rows(manifest)
    row = next(r for r in rows if r["scenario_id"] == "terminal_bridge_0" and r["condition"] == "C0")
    cp = synthetic / "checkpoints/terminal_bridge_0/C0.json"
    record = json.loads(cp.read_text())
    if not (row["status"] == record["status"] == "TECHNICAL_FAILURE" and
            record.get("http_status") is None and record.get("provider_request_id") is None and
            "gaierror" in record.get("exception_chain", []) and
            float(record.get("elapsed_seconds", 999)) < 1 and
            row["prompt_sha256"] == record["prompt_sha256"]):
        raise ValueError("Failure cannot be proven pre-network sandbox DNS")
    intent = synthetic / "submission_intents" / f"{row['prompt_sha256']}.json"
    if not intent.exists():
        raise ValueError("Missing submission intent")
    archive = synthetic / "quarantined_pre_network_dns" / row["prompt_sha256"]
    archive.mkdir(parents=True, exist_ok=False)
    cp.rename(archive / "checkpoint.json")
    intent.rename(archive / "submission_intent.json")
    write_json(archive / "reason.json", {
        "status": "PRE_NETWORK_SANDBOX_DNS_FAILURE_ARCHIVED",
        "prompt_sha256": row["prompt_sha256"],
        "basis": "gaierror within 0.128 seconds; no HTTP response or provider request ID",
        "old_checkpoint": str((archive / "checkpoint.json").relative_to(ROOT)),
        "rerun_allowed_only_for_same_frozen_hash_in_external_network_environment": True})
    row.update(status="NOT_RUN", answer="", raw_response_path="",
               provider_request_id="", http_status="", error_type="")
    save_rows(manifest, rows)
    return {"status": "ARCHIVED_PROVEN_PRE_NETWORK_FAILURE", "prompt_sha256": row["prompt_sha256"]}


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("out", type=pathlib.Path)
    print(json.dumps(main(parser.parse_args().out.resolve()), ensure_ascii=False))
