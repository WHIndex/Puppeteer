#!/usr/bin/env python3
"""Read-only progress snapshot; safe while indexing and QA are running."""
import argparse
import collections
import json
import sqlite3
from pathlib import Path


def main(run):
    status = {}
    for pool in ("dev", "clean"):
        for dataset in ("musique", "2wiki"):
            path = run / f"clean_status_{pool}_{dataset}.json"
            if path.exists():status[f"{pool}:{dataset}"] = json.loads(path.read_text())
    if (run / "clean_status.json").exists():
        status["legacy_single_status"] = json.loads((run / "clean_status.json").read_text())
    api = {"attempts": 0, "completed": 0, "unknown": 0, "in_flight": 0, "tokens": 0}
    dbpath = run / "clean_api.sqlite"
    if dbpath.exists():
        with sqlite3.connect(f"file:{dbpath}?mode=ro", uri=True) as db:
            rows = db.execute("SELECT state,count(*) FROM attempts GROUP BY state").fetchall()
            counts = dict(rows)
            api = {"attempts": sum(counts.values()), "completed": counts.get("DONE", 0),
                   "unknown": counts.get("UNKNOWN", 0), "in_flight": counts.get("IN_FLIGHT", 0),
                   "tokens": db.execute("SELECT coalesce(sum(CASE WHEN state='DONE' THEN input_tokens+output_tokens ELSE reserved_tokens END),0) FROM attempts").fetchone()[0]}
    indexes = {}
    qa = {}
    for pool in ("dev", "clean"):
        for dataset in ("musique", "2wiki"):
            path = run / f"{pool}_indexes" / dataset / "index_manifest.json"
            indexes[f"{pool}:{dataset}"] = json.loads(path.read_text())["passages"] if path.exists() else "NOT_COMPLETE"
            base = run / "native_clean_results" / pool / dataset
            qa[f"{pool}:{dataset}"] = {r: len(list((base / r).glob("*.json"))) if (base / r).exists() else 0 for r in ("Graph", "IndependentDense")}
    print(json.dumps({"run": str(run), "status": status, "api": api, "index_passages": indexes, "qa_completed": qa}, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    p = argparse.ArgumentParser();p.add_argument("run", type=Path);a=p.parse_args();main(a.run.resolve())
