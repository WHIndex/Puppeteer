#!/usr/bin/env python3
"""Freeze every reduced-corpus Clean question without answer-based selection."""
from __future__ import annotations

import argparse
import collections
import json
from pathlib import Path

from audit import sha_file, write_json
from freeze_clean_targets import is_native_graph_result

DATASET_COUNTS = {"2wiki": 897, "musique": 1199}


def freeze(run: Path, dataset: str) -> dict:
    run = run.resolve()
    if not run.name.endswith("_skip9_two_dataset_generalization"):
        raise ValueError("Expected the isolated skip-nine run")
    pool_path = run / "clean_prebaseline_pool.jsonl"
    manifest = json.loads((run / "clean_prebaseline_manifest.json").read_text())
    if sha_file(pool_path) != manifest["pool_file_sha256"]:
        raise ValueError("Frozen structural pool changed")
    index = json.loads((run / "clean_indexes" / dataset / "index_manifest.json").read_text())
    if index.get("status") != "COMPLETED":
        raise ValueError("Native Clean index incomplete")
    status = json.loads((run / f"clean_status_clean_{dataset}.json").read_text())
    n = DATASET_COUNTS[dataset]
    if status.get("phase") != "PAUSED_AFTER_QA" or status.get("completed") != n or status.get("total") != n:
        raise ValueError(f"Native Clean Graph QA incomplete: {dataset}")
    rows = []
    for line in pool_path.open():
        row = json.loads(line)
        if row["dataset"] == dataset:
            rows.append(row)
    if len(rows) != n or len({row["qid"] for row in rows}) != n:
        raise ValueError("Frozen QID count or uniqueness mismatch")
    out = run / "analysis" / "full_all_questions_v4" / dataset
    cohort = out / "all_questions.jsonl"
    receipt_path = out / "manifest.json"
    # Idempotent verification is safe for the watcher and manual preflight.
    if receipt_path.exists():
        receipt = json.loads(receipt_path.read_text())
        if receipt.get("cohort_sha256") != sha_file(cohort) or receipt.get("count") != n or receipt.get("pool_sha256") != sha_file(pool_path):
            raise ValueError("Existing full-pool receipt mismatch")
        return receipt
    if out.exists() and any(out.iterdir()):
        raise FileExistsError("Partial full-pool output exists; review before retry")
    records = []
    modes = collections.Counter()
    clean_correct = 0
    components = set()
    for row in rows:
        qid = row["qid"]
        path = run / "native_clean_results" / "clean" / dataset / "Graph" / f"{qid}.json"
        result = json.loads(path.read_text())
        if result.get("status") != "COMPLETED" or result.get("index_graph_sha256") != index["graph_sha256"] or result.get("question") != row["question"]:
            raise ValueError(f"Graph result provenance mismatch: {dataset}/{qid}")
        metrics = result["metrics"]
        clean_correct += metrics["em"] == 1.0
        mode = "NativeGraphPPR" if is_native_graph_result(result) else "NativeDenseFallback"
        explicit = result.get("retrieval_mode")
        if explicit is not None and explicit != mode:
            raise ValueError(f"Graph retrieval-mode mismatch: {dataset}/{qid}")
        modes[mode] += 1
        components.add(row["source_component_proxy_id"])
        records.append({"dataset": dataset, "qid": qid, "question": row["question"], "gold": row["gold"],
                        "type": row["type"], "hops_or_evidence_count": row["hops_or_evidence_count"],
                        "source_component_proxy_id": row["source_component_proxy_id"],
                        "clean_graph_result": str(path), "clean_graph_result_sha256": sha_file(path),
                        "clean_graph_em": metrics["em"], "clean_graph_token_f1": metrics["token_f1"],
                        "clean_graph_gold_recall5": metrics["gold_recall5"],
                        "clean_graph_retrieval_mode": mode,
                        "status": "FROZEN_ALL_QUESTIONS_BEFORE_UPDATED_CONDITIONS"})
    out.mkdir(parents=True)
    cohort.write_text("".join(json.dumps(r, ensure_ascii=False) + "\n" for r in records))
    receipt = {"status": "FROZEN_ALL_QUESTIONS", "dataset": dataset, "count": n,
               "clean_graph_correct": clean_correct, "clean_graph_incorrect": n - clean_correct,
               "retrieval_modes": dict(modes), "conservative_proxy_components": len(components),
               "pool_sha256": sha_file(pool_path), "cohort_sha256": sha_file(cohort),
               "clean_graph_sha256": index["graph_sha256"],
               "selection": "all structurally frozen reduced-corpus QIDs; no Clean correctness or update outcome filtering",
               "historical_300_status": "separate pilot cohort, not the execution denominator",
               "update_results_read": False}
    write_json(receipt_path, receipt)
    print(json.dumps(receipt, ensure_ascii=False), flush=True)
    return receipt


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("run", type=Path)
    parser.add_argument("--dataset", choices=tuple(DATASET_COUNTS), required=True)
    args = parser.parse_args()
    freeze(args.run, args.dataset)
