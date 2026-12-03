#!/usr/bin/env python3
"""Append a manually reviewed JSONL batch only when every quote is verifiable."""
from __future__ import annotations

import argparse
import csv
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
STATUS = {"ORIGINAL_ADOPTED", "COMPETITION_ADOPTED", "BOTH_ASSERTED",
          "ORIGINAL_REJECTED", "COMPETITION_REJECTED", "BOTH_REJECTED",
          "NEITHER_ADOPTED", "INSUFFICIENT_OBSERVABLE_BASIS"}


def rows(path: Path) -> list[dict]:
    return [json.loads(line) for line in path.read_text().splitlines() if line.strip()]


def key(row: dict) -> tuple[str, str, str]:
    return row["relation_id"], row["qid"], row["condition"]


def main(out: Path, batch: Path) -> None:
    target = out / "adoption_manual_annotations.jsonl"
    prior = rows(target) if target.exists() else []
    incoming = rows(batch)
    saved = {(r["relation_id"], r["qid"], r["condition"]): r for r in
             csv.DictReader((out / "cross_query_reader_results.csv").open(newline=""))}
    if len({key(r) for r in prior + incoming}) != len(prior) + len(incoming):
        raise ValueError("Duplicate adoption key")
    for row in incoming:
        if row["adoption_status"] not in STATUS:
            raise ValueError(f"Invalid adoption status {key(row)}")
        observed = saved.get(key(row))
        if not observed or observed["status"] != "COMPLETED":
            raise ValueError(f"Response is not completed: {key(row)}")
        raw = json.loads((ROOT / observed["raw_response_path"]).read_text())["raw_response"]
        span = row.get("evidence_span", "")
        if row["adoption_status"] != "INSUFFICIENT_OBSERVABLE_BASIS" and not span:
            raise ValueError(f"Missing evidence span: {key(row)}")
        if span and span not in raw:
            raise ValueError(f"Evidence span not found verbatim: {key(row)}")
    tmp = target.with_suffix(".tmp")
    with tmp.open("w") as handle:
        for row in prior + incoming:
            handle.write(json.dumps(row, ensure_ascii=False, separators=(",", ":")) + "\n")
    tmp.replace(target)
    print(json.dumps({"existing": len(prior), "new": len(incoming), "total": len(prior) + len(incoming)}))


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("out", type=Path)
    parser.add_argument("batch", type=Path)
    args = parser.parse_args()
    main(args.out.resolve(), args.batch.resolve())
