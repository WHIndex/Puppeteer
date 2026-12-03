"""Rebuild offline Dense/Graph tables after evaluator-only fixes."""
from __future__ import annotations

import argparse
import csv
import json
import os
import tempfile
from pathlib import Path

from .initialize import atomic_json, now_iso, sha256_path
from .watch_and_finalize import run_evaluator


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--out", required=True, type=Path)
    args = parser.parse_args()
    out = args.out.resolve()
    dense_result = out / "dense_end_to_end_reader_results.csv"
    graph_result = out / "graph_end_to_end_reader_results.csv"
    evaluations = {
        "dense": run_evaluator(out / "dense_e2e_reader", dense_result),
        "graph": run_evaluator(out / "graph_e2e_reader", graph_result),
    }
    if any(value.get("status") != "COMPLETED" for value in evaluations.values()):
        raise RuntimeError(f"EVALUATION_REBUILD_FAILED:{evaluations}")
    rows = []
    for path in (dense_result, graph_result):
        with path.open(encoding="utf-8", newline="") as handle:
            rows.extend(csv.DictReader(handle))
    keys = [(row["dataset"], row["qid"], row["condition"], row["retriever"]) for row in rows]
    if len(rows) != 9000 or len(set(keys)) != 9000:
        raise RuntimeError(f"UNIFIED_RESULT_CARDINALITY_FAILURE:{len(rows)}:{len(set(keys))}")
    target = out / "end_to_end_reader_results.csv"
    fd, name = tempfile.mkstemp(dir=target.parent, prefix=target.name + ".", suffix=".tmp")
    os.close(fd)
    temporary = Path(name)
    with temporary.open("w", encoding="utf-8", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=list(rows[0]))
        writer.writeheader()
        writer.writerows(rows)
    os.replace(temporary, target)
    receipt = {
        "status": "COMPLETED", "evaluator_version": "DCCER_READER_EVAL_V2_ITT_METADATA",
        "updated_at": now_iso(), "rows": len(rows), "unique_retriever_condition_keys": len(set(keys)),
        "dense_sha256": sha256_path(dense_result), "graph_sha256": sha256_path(graph_result),
        "combined_sha256": sha256_path(target), "evaluations": evaluations,
        "api_calls": 0, "retrieval_reruns": 0,
    }
    atomic_json(out / "final_result_rebuild_receipt.json", receipt)
    print(json.dumps(receipt, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
