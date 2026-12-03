#!/usr/bin/env python3
"""Freeze Gold-blind dependency and QDPV predictions before label construction."""
from __future__ import annotations

import argparse
import hashlib
import json
from pathlib import Path

from experiments.sgdpc_open_pattern_candidate_generation.algorithm import predict

from .data import instances
from .qdpv import verify


def main():
    parser = argparse.ArgumentParser(); parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args(); args.out.mkdir(parents=True, exist_ok=True)
    path = args.out / "qdpv_predictions.jsonl"
    done = {}
    if path.exists():
        for line in path.read_text().splitlines():
            if line.strip():
                row = json.loads(line); done[row["instance_id"]] = row
    rows = instances()
    with path.open("a") as handle:
        for index, item in enumerate(rows, 1):
            if item["instance_id"] in done:
                continue
            trace = {**item["trace"], "docs": list(item["trace"].get("docs", []))[:5],
                     "doc_ids": list(item["trace"].get("doc_ids", []))[:5]}
            dependency = predict(item["question"], trace)
            result = verify(item["question"], trace, item["answer"], dependency)
            output = {
                "instance_id": item["instance_id"], "qid": item["qid"], "source": item["source"],
                "method": item["method"], "condition": item["condition"], "retriever": item["retriever"],
                "question": item["question"], "reader_answer": item["answer"],
                "dependency": dependency, "qdpv": result.json(), "runtime_gold_access": False,
                "input_hash": hashlib.sha256(json.dumps([item["question"], item["answer"], trace.get("doc_ids", [])],
                                                         ensure_ascii=False, sort_keys=True).encode()).hexdigest(),
            }
            handle.write(json.dumps(output, ensure_ascii=False) + "\n"); handle.flush()
            if index % 100 == 0:
                print(f"frozen {index}/{len(rows)}", flush=True)
    count = sum(1 for line in path.open() if line.strip())
    print(json.dumps({"status": "COMPLETE", "records": count, "expected": len(rows),
                      "gold_access": False, "path": str(path)}, ensure_ascii=False))


if __name__ == "__main__":
    main()

