#!/usr/bin/env python3
"""Merge disjoint native QA shard statuses into the canonical stage status."""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "experiments/hipporag2_two_dataset_generalization"))
from audit import write_json  # noqa: E402
from budget_client import now  # noqa: E402


def merge(run: Path, dataset: str, condition: str, retriever: str, num_shards: int):
    rows = []
    for index in range(num_shards):
        path = run / f"native_qa_status_{condition}_{dataset}_{retriever}_shard{index}-of-{num_shards}.json"
        row = json.loads(path.read_text())
        if row.get("phase") not in ("COMPLETE", "COMPLETE_WITH_TECHNICAL_FAILURES"):
            raise ValueError(f"Shard is not complete: {path}")
        if row.get("shard_index") != index or row.get("num_shards") != num_shards:
            raise ValueError(f"Shard identity mismatch: {path}")
        rows.append(row)
    completed = sum(row["completed"] for row in rows)
    failed = sum(row["technical_failure"] for row in rows)
    total = sum(row["total"] for row in rows)
    if completed + failed != total:
        raise ValueError("Merged shard counts are incomplete")
    result = {"phase": "COMPLETE_WITH_TECHNICAL_FAILURES" if failed else "COMPLETE",
              "dataset": dataset, "condition": condition, "retriever": retriever,
              "completed": completed, "technical_failure": failed, "total": total,
              "merged_disjoint_shards": num_shards,
              "shards": [{"shard_index": row["shard_index"], "completed": row["completed"],
                          "technical_failure": row["technical_failure"], "total": row["total"]}
                         for row in rows], "at": now()}
    target = run / f"native_qa_status_{condition}_{dataset}_{retriever}.json"
    write_json(target, result)
    print(json.dumps(result, ensure_ascii=False), flush=True)


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("run", type=Path)
    parser.add_argument("--dataset", choices=("2wiki", "musique"), required=True)
    parser.add_argument("--condition", choices=("truth_restatement", "alternate_relation"), required=True)
    parser.add_argument("--retriever", choices=("Graph", "IndependentDense"), required=True)
    parser.add_argument("--num-shards", type=int, required=True)
    args = parser.parse_args()
    merge(args.run.resolve(), args.dataset, args.condition, args.retriever, args.num_shards)
