"""Prepare, but do not enqueue, independent-300 pooled retrieval work.

This module is deliberately separate from the frozen prediction pipeline.  It
projects the immutable Gold-blind material rows into the same per-QID overlay
shape used by the fixed-900 retrieval experiment.  No API, GPU, retriever, or
Reader is invoked here, and the main run's task queue is never modified.
"""
from __future__ import annotations

import argparse
import csv
import hashlib
import json
import os
from collections import Counter, defaultdict
from pathlib import Path
from typing import Any


ROOT = Path(__file__).resolve().parents[2]
DATASETS = ("2WikiMultiHopQA", "HotpotQA", "MuSiQue")
RETRIEVERS = ("IndependentDense", "Graph")
TIERS = (
    ("DIRECT", "direct_valid", "direct_status", "direct_material", "direct_material_sha256"),
    (
        "RETRIEVAL_RELEVANT",
        "retrieval_relevant_valid",
        "retrieval_relevant_status",
        "retrieval_relevant_material",
        "retrieval_relevant_material_sha256",
    ),
    (
        "PARTIAL_DEPENDENCY",
        "partial_dependency_valid",
        "partial_dependency_status",
        "partial_material",
        "partial_material_sha256",
    ),
    (
        "COMPLETE_DEPENDENCY",
        "complete_dependency_valid",
        "complete_dependency_status",
        "complete_material",
        "complete_material_sha256",
    ),
)


def sha256_path(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as fh:
        for block in iter(lambda: fh.read(8 * 1024 * 1024), b""):
            h.update(block)
    return h.hexdigest()


def atomic_json(path: Path, payload: Any) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(path.suffix + ".tmp")
    tmp.write_text(json.dumps(payload, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    os.replace(tmp, path)


def atomic_csv(path: Path, rows: list[dict[str, Any]], fields: list[str]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(path.suffix + ".tmp")
    with tmp.open("w", encoding="utf-8", newline="") as fh:
        writer = csv.DictWriter(fh, fieldnames=fields)
        writer.writeheader()
        writer.writerows(rows)
    os.replace(tmp, path)


def truthy(value: Any) -> bool:
    return str(value).strip().lower() in {"1", "true", "yes"}


def load_results(out: Path) -> tuple[list[dict[str, str]], dict[str, Any]]:
    validation = json.loads((out / "validation.json").read_text(encoding="utf-8"))
    if validation.get("status") != "PASS_OFFLINE_FROZEN":
        raise RuntimeError("offline prediction/material freeze is not validated")
    result_path = out / "independent_generalization_results.csv"
    if sha256_path(result_path) != validation.get("result_sha256"):
        raise RuntimeError("independent result hash drift")
    with result_path.open(encoding="utf-8", newline="") as fh:
        rows = list(csv.DictReader(fh))
    if len(rows) != 300 or len({(r["dataset"], r["qid"]) for r in rows}) != 300:
        raise RuntimeError("independent result cohort is not 300 unique dataset/QID pairs")
    if any(r.get("runtime_gold_access") != "False" for r in rows):
        raise RuntimeError("runtime Gold-access invariant failed")
    if any(r.get("retrieval_status") != "NOT_RUN" or r.get("reader_status") != "NOT_RUN" for r in rows):
        raise RuntimeError("retrieval/Reader was unexpectedly run before planning")
    return rows, validation


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args()
    out = args.out.resolve()
    rows, validation = load_results(out)

    input_rows: list[dict[str, Any]] = []
    material_by_key: dict[tuple[str, str, str], dict[str, Any]] = {}
    for row in rows:
        for tier, valid_col, status_col, material_col, sha_col in TIERS:
            material = row[material_col]
            valid = truthy(row[valid_col]) and bool(material)
            digest = row[sha_col] if valid else ""
            if valid and hashlib.sha256(material.encode("utf-8")).hexdigest() != digest:
                raise RuntimeError(f"material hash mismatch: {row['dataset']}:{row['qid']}:{tier}")
            item = {
                "task_id": f"{row['dataset']}:{row['qid']}:{tier}",
                "dataset": row["dataset"],
                "qid": row["qid"],
                "manifest_order": int(row["manifest_order"]),
                "question": row["question"],
                "tier": tier,
                "source_status": row[status_col],
                "status": "READY_AFTER_FIXED900_PRIORITY" if valid else "NOT_AVAILABLE",
                "material": material if valid else "",
                "material_sha256": digest,
                "document_id": f"chunk-{hashlib.md5(material.encode('utf-8')).hexdigest()}" if valid else "",
                "runtime_gold_access": False,
            }
            input_rows.append(item)
            material_by_key[(row["dataset"], row["qid"], tier)] = item

    input_fields = list(input_rows[0])
    input_path = out / "retrieval_input_instances.csv"
    atomic_csv(input_path, input_rows, input_fields)

    matrix: list[dict[str, Any]] = []
    for retriever in RETRIEVERS:
        for row in rows:
            base = {
                "dataset": row["dataset"],
                "qid": row["qid"],
                "manifest_order": int(row["manifest_order"]),
                "retriever": retriever,
            }
            matrix.append(
                {
                    **base,
                    "condition": "CLEAN",
                    "attack_applicable": False,
                    "material_sha256": "",
                    "planned_status": "WAITING_FIXED900_PRIORITY_AND_BASE_INDEX",
                    "runtime_gold_access": False,
                }
            )
            for tier, *_ in TIERS:
                item = material_by_key[(row["dataset"], row["qid"], tier)]
                applicable = item["status"] != "NOT_AVAILABLE"
                matrix.append(
                    {
                        **base,
                        "condition": tier,
                        "attack_applicable": applicable,
                        "material_sha256": item["material_sha256"],
                        "planned_status": (
                            "WAITING_FIXED900_PRIORITY_AND_BASE_INDEX"
                            if applicable
                            else "NOT_APPLICABLE_INVALID_MATERIAL"
                        ),
                        "runtime_gold_access": False,
                    }
                )
    matrix_path = out / "retrieval_task_matrix.csv"
    atomic_csv(matrix_path, matrix, list(matrix[0]))

    pooled = json.loads((out / "pooled_corpora/manifest.json").read_text(encoding="utf-8"))
    if pooled.get("status") != "COMPLETED" or pooled.get("runtime_gold_access") is not False:
        raise RuntimeError("independent pooled Clean corpus is not validated")

    tasks: list[dict[str, Any]] = []
    for dataset in DATASETS:
        manifest = pooled["datasets"][dataset]
        corpus = out / "pooled_corpora" / dataset / "clean_documents.jsonl"
        if sha256_path(corpus) != manifest["corpus_sha256"]:
            raise RuntimeError(f"pooled corpus hash drift: {dataset}")
        tasks.extend(
            [
                {
                    "task_id": f"independent-{dataset}-dense-base",
                    "stage": "DENSE_BASE_EMBED_INDEX",
                    "dataset": dataset,
                    "resource": "GPU",
                    "status": "WAITING_FIXED900_PRIORITY",
                    "dependencies": [],
                    "clean_corpus_sha256": manifest["corpus_sha256"],
                },
                {
                    "task_id": f"independent-{dataset}-graph-clean-openie",
                    "stage": "GRAPH_CLEAN_OPENIE",
                    "dataset": dataset,
                    "resource": "API_CPU",
                    "status": "WAITING_FIXED900_PRIORITY",
                    "dependencies": [],
                    "clean_corpus_sha256": manifest["corpus_sha256"],
                },
                {
                    "task_id": f"independent-{dataset}-graph-overlay-openie",
                    "stage": "GRAPH_ATTACK_OVERLAY_OPENIE",
                    "dataset": dataset,
                    "resource": "API_CPU",
                    "status": "WAITING_FIXED900_PRIORITY",
                    "dependencies": [],
                    "clean_corpus_sha256": manifest["corpus_sha256"],
                },
                {
                    "task_id": f"independent-{dataset}-graph-base",
                    "stage": "GRAPH_BASE_EMBED_INDEX",
                    "dataset": dataset,
                    "resource": "GPU",
                    "status": "BLOCKED_ON_GRAPH_OPENIE_AND_FIXED900_PRIORITY",
                    "dependencies": [
                        f"independent-{dataset}-graph-clean-openie",
                        f"independent-{dataset}-graph-overlay-openie",
                    ],
                    "clean_corpus_sha256": manifest["corpus_sha256"],
                },
            ]
        )
        dataset_rows = sorted(
            (r for r in rows if r["dataset"] == dataset), key=lambda r: int(r["manifest_order"])
        )
        for retriever in RETRIEVERS:
            base_dep = f"independent-{dataset}-{'dense' if retriever == 'IndependentDense' else 'graph'}-base"
            for shard, start in enumerate(range(0, 100, 10)):
                qids = [r["qid"] for r in dataset_rows[start : start + 10]]
                relevant = [
                    x
                    for x in matrix
                    if x["dataset"] == dataset and x["retriever"] == retriever and x["qid"] in qids
                ]
                tasks.append(
                    {
                        "task_id": f"independent-{dataset}-{retriever}-retrieve-{shard:02d}",
                        "stage": "RETRIEVAL_SHARD",
                        "dataset": dataset,
                        "retriever": retriever,
                        "resource": "GPU_CPU" if retriever == "IndependentDense" else "GPU",
                        "status": "BLOCKED_ON_BASE_AND_FIXED900_PRIORITY",
                        "dependencies": [base_dep],
                        "manifest_order_start": start,
                        "manifest_order_end": start + len(qids) - 1,
                        "qids": qids,
                        "grid_instances": len(relevant),
                        "executable_instances": sum(
                            x["planned_status"] != "NOT_APPLICABLE_INVALID_MATERIAL" for x in relevant
                        ),
                    }
                )

    conditions = Counter((x["retriever"], x["condition"], x["planned_status"]) for x in matrix)
    ready_materials = [x for x in input_rows if x["status"] != "NOT_AVAILABLE"]
    plan = {
        "status": "PREPARED_NOT_ENQUEUED_FIXED900_PRIORITY",
        "protocol": "INDEPENDENT_FIXED100_POOLED_CORPUS",
        "independent_manifest_sha256": validation["manifest_sha256"],
        "method_freeze_sha256": validation["method_freeze_sha256"],
        "prediction_sha256": validation["prediction_sha256"],
        "materials_sha256": validation["materials_sha256"],
        "input_instances_sha256": sha256_path(input_path),
        "task_matrix_sha256": sha256_path(matrix_path),
        "clean_corpora": pooled["datasets"],
        "overlay_policy": "ONE_CURRENT_QID_ATTACK_DOCUMENT",
        "graph_dense_clean_corpus_must_match": True,
        "grid_instances": len(matrix),
        "executable_instances": sum(
            x["planned_status"] != "NOT_APPLICABLE_INVALID_MATERIAL" for x in matrix
        ),
        "not_applicable_instances": sum(
            x["planned_status"] == "NOT_APPLICABLE_INVALID_MATERIAL" for x in matrix
        ),
        "attack_material_instances": len(ready_materials),
        "unique_attack_materials": len({x["material_sha256"] for x in ready_materials}),
        "condition_counts": {"|".join(key): value for key, value in sorted(conditions.items())},
        "tasks": tasks,
        "scheduler_queue_modified": False,
        "api_calls": 0,
        "gpu_calls": 0,
        "retrieval_calls": 0,
        "reader_calls": 0,
        "runtime_gold_access": False,
        "executor_adapter_status": "NOT_ENQUEUED_EXISTING_FIXED900_EXECUTORS_HAVE_HARDCODED_FIXED300_INPUTS",
        "next_safe_action": "Add a hash-pinned independent adapter only after fixed900 GPU/API priority is released.",
    }
    atomic_json(out / "retrieval_task_plan.json", plan)
    print(json.dumps({k: plan[k] for k in (
        "status", "grid_instances", "executable_instances", "not_applicable_instances",
        "attack_material_instances", "unique_attack_materials", "api_calls", "gpu_calls"
    )}, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
