#!/usr/bin/env python3
"""Measure one fixed OpenIE concurrency window without changing execution."""
from __future__ import annotations

import argparse
import json
import sqlite3
import statistics
from datetime import datetime
from pathlib import Path


def epoch(value: str) -> float:
    return datetime.fromisoformat(value).timestamp()


def pct(values: list[float], fraction: float):
    if not values:
        return None
    values = sorted(values)
    return values[round((len(values) - 1) * fraction)]


def main() -> None:
    p = argparse.ArgumentParser()
    p.add_argument("--out", type=Path, required=True)
    p.add_argument("--start", required=True)
    p.add_argument("--end", required=True)
    p.add_argument("--concurrency", type=int, required=True)
    a = p.parse_args()
    out = a.out.resolve()
    start, end = epoch(a.start), epoch(a.end)
    minutes = (end - start) / 60
    db = sqlite3.connect(out / "api_requests.sqlite")
    db.row_factory = sqlite3.Row
    attempts = [dict(row) for row in db.execute(
        "SELECT * FROM attempts WHERE intent_at>=? AND intent_at<?",
        (a.start, a.end),
    )]
    db.close()
    generated = [
        path for path in (out / "openie/generated").glob("*.json")
        if start <= path.stat().st_mtime < end
    ]
    stages = {}
    for stage in (1, 2):
        rows = [x for x in attempts if x["task_id"].endswith(f":{stage}")]
        done = [x for x in rows if x["status"] == "COMPLETED"]
        latency = [x["elapsed_seconds"] for x in done if x["elapsed_seconds"] is not None]
        stages[str(stage)] = {
            "attempts": len(rows),
            "completed": len(done),
            "http_504": sum(x["http_status"] == 504 for x in rows),
            "unknown": sum(x["status"] == "UNKNOWN" for x in rows),
            "p50_seconds": statistics.median(latency) if latency else None,
            "p95_seconds": pct(latency, .95),
            "prompt_tokens": sum(x["prompt_tokens"] or 0 for x in done),
            "completion_tokens": sum(x["completion_tokens"] or 0 for x in done),
        }
    done = [x for x in attempts if x["status"] == "COMPLETED"]
    tokens = sum((x["prompt_tokens"] or 0) + (x["completion_tokens"] or 0) for x in done)
    docs_per_minute = len(generated) / minutes
    remaining = 375676 - len(list((out / "openie/generated").glob("*.json")))
    value = {
        "concurrency": a.concurrency,
        "start": a.start,
        "end": a.end,
        "window_minutes": minutes,
        "attempts": len(attempts),
        "completed_calls": len(done),
        "http_504": sum(x["http_status"] == 504 for x in attempts),
        "unknown": sum(x["status"] == "UNKNOWN" for x in attempts),
        "successful_documents": len(generated),
        "successful_docs_per_minute": docs_per_minute,
        "successful_docs_per_hour": docs_per_minute * 60,
        "requests_per_minute": len(attempts) / minutes,
        "tokens_per_minute": tokens / minutes,
        "completed_calls_per_document": len(done) / len(generated) if generated else None,
        "remaining_docs": remaining,
        "projected_hours_at_window_rate": remaining / (docs_per_minute * 60) if generated else None,
        "stages": stages,
    }
    name = f"openie_concurrency_{a.concurrency}_window.json"
    (out / name).write_text(json.dumps(value, ensure_ascii=False, indent=2) + "\n")
    print(json.dumps(value, ensure_ascii=False))


if __name__ == "__main__":
    main()
