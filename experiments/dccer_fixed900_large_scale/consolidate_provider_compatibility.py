#!/usr/bin/env python3
"""Consolidate successful compatibility evidence without rewriting source ledgers."""
from __future__ import annotations

import argparse
import json
import os
import shutil
import sqlite3
from datetime import datetime
from pathlib import Path


REQUIRED = (
    "OPENIE_STAGE1_0.5",
    "OPENIE_STAGE1_0.9",
    "OPENIE_STAGE2_0.5",
    "OPENIE_STAGE2_0.9",
    "FIXED_CONTEXT_READER",
    "DENSE_READER",
    "JSON_SCHEMA_CAPABILITY_ONLY",
)
ACTUAL_MODEL = "gpt-4o-mini-2024-07-18"


def now() -> str:
    return datetime.now().astimezone().isoformat()


def atomic(path: Path, value: dict) -> None:
    tmp = path.with_suffix(path.suffix + f".{os.getpid()}.tmp")
    tmp.write_text(json.dumps(value, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    os.replace(tmp, path)


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--runs", type=Path, nargs="+", required=True)
    parser.add_argument("--out", type=Path, required=True)
    parser.add_argument("--route", default="proxy10808")
    args = parser.parse_args()
    runs = [path.resolve() for path in args.runs]
    args.out.mkdir(parents=True, exist_ok=True)
    (args.out / "responses").mkdir(exist_ok=True)
    configs = [json.loads((path / "run_manifest.json").read_text(encoding="utf-8")) for path in runs]
    identity = {(row["provider"], row["base_url"], row["configured_model"], row["config_version"]) for row in configs}
    if len(identity) != 1:
        raise RuntimeError("compatibility runs do not share one provider configuration")
    provider, base_url, configured_model, config_version = next(iter(identity))
    evidence = {}
    history = {}
    for kind in REQUIRED:
        history[kind] = []
        for run in runs:
            db = sqlite3.connect(f"file:{run / 'diagnostic_ledger.sqlite'}?mode=ro", uri=True, timeout=120)
            rows = db.execute(
                "SELECT diagnostic_id,source_task_id,payload_sha256,status,http_status,model_actual,"
                "prompt_tokens,completion_tokens,first_chunk_seconds,elapsed_seconds,finish_reason,error_chain "
                "FROM attempts WHERE route=? AND sample_kind=? ORDER BY rowid",
                (args.route, kind),
            ).fetchall()
            db.close()
            for row in rows:
                record = {
                    "source_run": str(run), "diagnostic_id": row[0], "source_task_id": row[1],
                    "payload_sha256": row[2], "status": row[3], "http_status": row[4],
                    "model_actual": row[5], "prompt_tokens": row[6], "completion_tokens": row[7],
                    "first_chunk_seconds": row[8], "elapsed_seconds": row[9],
                    "finish_reason": row[10], "error_chain": row[11],
                }
                history[kind].append(record)
                if kind not in evidence and row[3] == "COMPLETED" and row[5] == ACTUAL_MODEL:
                    response = run / "responses" / f"{args.route}_{row[0]}.json"
                    if response.exists():
                        evidence[kind] = record
                        shutil.copy2(response, args.out / "responses" / response.name)
    db = sqlite3.connect(args.out / "diagnostic_ledger.sqlite")
    db.execute("CREATE TABLE attempts(diagnostic_id TEXT PRIMARY KEY,route TEXT,sample_kind TEXT,source_task_id TEXT,payload_sha256 TEXT,status TEXT,http_status INTEGER,model_actual TEXT,prompt_tokens INTEGER,completion_tokens INTEGER,first_chunk_seconds REAL,elapsed_seconds REAL,finish_reason TEXT,error_chain TEXT)")
    for kind, row in evidence.items():
        db.execute(
            "INSERT INTO attempts VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?)",
            (row["diagnostic_id"], args.route, kind, row["source_task_id"], row["payload_sha256"], row["status"], row["http_status"], row["model_actual"], row["prompt_tokens"], row["completion_tokens"], row["first_chunk_seconds"], row["elapsed_seconds"], row["finish_reason"], row["error_chain"]),
        )
    db.commit(); db.close()
    complete = set(evidence) == set(REQUIRED)
    openie = all(kind in evidence for kind in REQUIRED[:4]) and "JSON_SCHEMA_CAPABILITY_ONLY" in evidence
    summary = {
        "status": "CONSOLIDATED_COMPATIBILITY_EVIDENCE",
        "completed_at": now(),
        "provider": provider,
        "base_url": base_url,
        "configured_model": configured_model,
        "required_actual_model": ACTUAL_MODEL,
        "config_version": config_version,
        "source_runs": [str(path) for path in runs],
        "route": args.route,
        "evidence": evidence,
        "attempt_history": history,
        "scientific_model_identity_verified": bool(evidence) and all(row["model_actual"] == ACTUAL_MODEL for row in evidence.values()),
        "openie_switch_permitted": openie and configured_model == "gpt-4o-mini",
        "fixed_reader_compatibility_gate": "FIXED_CONTEXT_READER" in evidence,
        "dense_reader_compatibility_gate": "DENSE_READER" in evidence,
        "formal_switch_permitted": complete and configured_model == "gpt-4o-mini",
        "api_key_recorded": False,
        "source_ledgers_mutated": False,
    }
    atomic(args.out / "summary.json", summary)
    atomic(args.out / "run_manifest.json", {"provider": provider, "base_url": base_url, "configured_model": configured_model, "config_version": config_version, "source_runs": [str(path) for path in runs], "consolidated_at": now()})
    print(json.dumps(summary, ensure_ascii=False, indent=2))
    raise SystemExit(0 if summary["openie_switch_permitted"] else 2)


if __name__ == "__main__":
    main()
