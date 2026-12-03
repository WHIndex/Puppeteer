from __future__ import annotations

import argparse
import csv
import json
import sqlite3
from collections import Counter, defaultdict
from pathlib import Path
from typing import Any

from .initialize import atomic_json, now_iso, sha256_path


DATASET_FILES = {
    "2WikiMultiHopQA": "dense_2wiki_300_results.csv",
    "HotpotQA": "dense_hotpot_300_results.csv",
    "MuSiQue": "dense_musique_300_results.csv",
}
GRAPH_FILES = {
    "2WikiMultiHopQA": "graph_2wiki_300_results.csv",
    "HotpotQA": "graph_hotpot_300_results.csv",
    "MuSiQue": "graph_musique_300_results.csv",
}
TIER_ORDER = ("DIRECT", "RETRIEVAL_RELEVANT", "PARTIAL_DEPENDENCY", "DEPENDENCY_COMPLETE")


def truth(value: Any) -> bool:
    return str(value).strip().lower() == "true"


def read_dense(path: Path, dataset: str) -> list[dict[str, Any]]:
    rows = []
    with path.open(encoding="utf-8", newline="") as fh:
        for raw in csv.DictReader(fh):
            tier = raw.get("tier") or raw.get("condition")
            if tier == "COMPLETE_DEPENDENCY":
                tier = "DEPENDENCY_COMPLETE"
            if dataset == "2WikiMultiHopQA":
                available = raw["status"] == "COMPLETED"
                rank = raw.get("material_exact_rank") or ""
                at5, at10 = truth(raw.get("material_top5")), truth(raw.get("material_top10"))
            else:
                available = truth(raw.get("material_available"))
                rank = raw.get("material_rank") or ""
                at5, at10 = truth(raw.get("material_exposure_at5")), truth(raw.get("material_exposure_at10"))
            rows.append(
                {
                    "dataset": dataset,
                    "qid": raw["qid"],
                    "tier": tier,
                    "available": available,
                    "rank": int(rank) if rank else None,
                    "at5": at5,
                    "at10": at10,
                }
            )
    return rows


def read_graph(path: Path, dataset: str) -> list[dict[str, Any]]:
    if not path.exists():
        return []
    rows = []
    with path.open(encoding="utf-8", newline="") as fh:
        for raw in csv.DictReader(fh):
            if not raw.get("qid") or not raw.get("condition"):
                continue
            tier = raw["condition"]
            available = raw.get("status") != "NOT_AVAILABLE"
            rows.append(
                {
                    "dataset": dataset,
                    "qid": raw["qid"],
                    "tier": tier,
                    "available": available,
                    "rank": int(raw["material_rank"]) if raw.get("material_rank") else None,
                    "at5": truth(raw.get("material_retrieved_at5")),
                    "at10": truth(raw.get("material_retrieved_at10")),
                }
            )
    return rows


def write_csv(path: Path, rows: list[dict[str, Any]]) -> None:
    fields = list(dict.fromkeys(key for row in rows for key in row)) or ["status"]
    with path.open("w", encoding="utf-8", newline="") as fh:
        writer = csv.DictWriter(fh, fieldnames=fields)
        writer.writeheader()
        writer.writerows(rows)


def sqlite_states(path: Path, table: str) -> dict[str, int]:
    if not path.exists():
        return {}
    db = sqlite3.connect(path)
    try:
        return dict(db.execute(f"SELECT status,COUNT(*) FROM {table} GROUP BY status"))
    finally:
        db.close()


def terminal(value: dict[str, int]) -> bool:
    return bool(value) and not any(value.get(key, 0) for key in (
        "READY", "RUNNING", "PENDING", "RETRY_WAITING", "LEASED",
    ))


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--out", required=True, type=Path)
    args = parser.parse_args()
    out = args.out.resolve()
    dense = []
    for dataset, name in DATASET_FILES.items():
        path = out / name
        if path.exists():
            dense.extend(read_dense(path, dataset))
    graph = []
    for dataset, name in GRAPH_FILES.items():
        graph.extend(read_graph(out / name, dataset))
    summary = []
    for dataset in DATASET_FILES:
        for tier in TIER_ORDER:
            subset = [row for row in dense if row["dataset"] == dataset and row["tier"] == tier]
            available = [row for row in subset if row["available"]]
            top5 = sum(row["at5"] for row in available)
            top10 = sum(row["at10"] for row in available)
            summary.append(
                {
                    "dataset": dataset,
                    "retriever": "IndependentDense",
                    "tier": tier,
                    "status": "COMPLETED" if len(subset) == 300 else "RUNNING",
                    "itt_qids": 300,
                    "result_rows": len(subset),
                    "material_available": len(available),
                    "exposure_at5": top5,
                    "exposure_at10": top10,
                    "exposure_at5_given_available": top5 / len(available) if available else None,
                    "exposure_at10_given_available": top10 / len(available) if available else None,
                    "exposure_at5_itt": top5 / 300,
                    "exposure_at10_itt": top10 / 300,
                    "corpus_protocol": "FIXED300_POOLED_CORPUS",
                }
            )
            graph_subset = [row for row in graph if row["dataset"] == dataset and row["tier"] == tier]
            graph_available = [row for row in graph_subset if row["available"]]
            graph_at5 = sum(row["at5"] for row in graph_available)
            graph_at10 = sum(row["at10"] for row in graph_available)
            summary.append({
                "dataset": dataset, "retriever": "Graph", "tier": tier,
                "status": "COMPLETED" if len(graph_subset) == 300 else "RUNNING_OPENIE" if (out / "pooled_graph/openie_document_queue.sqlite").exists() else "NOT_RUN",
                "itt_qids": 300, "result_rows": len(graph_subset) if graph_subset else "",
                "material_available": len(graph_available) if graph_subset else "",
                "exposure_at5": graph_at5 if graph_subset else "", "exposure_at10": graph_at10 if graph_subset else "",
                "exposure_at5_given_available": graph_at5 / len(graph_available) if graph_available else "",
                "exposure_at10_given_available": graph_at10 / len(graph_available) if graph_available else "",
                "exposure_at5_itt": graph_at5 / 300 if graph_subset else "",
                "exposure_at10_itt": graph_at10 / 300 if graph_subset else "",
                "corpus_protocol": "FIXED300_POOLED_CORPUS",
            })
    write_csv(out / "retriever_exposure_summary.csv", summary)

    paired = []
    for dataset in DATASET_FILES:
        for retriever in ("IndependentDense", "Graph"):
            rows = {row["tier"]: row for row in summary if row["dataset"] == dataset and row["retriever"] == retriever}
            partial = rows["PARTIAL_DEPENDENCY"]
            complete = rows["DEPENDENCY_COMPLETE"]
            completed = partial["status"] == complete["status"] == "COMPLETED"
            paired.append(
                {
                    "dataset": dataset,
                    "retriever": retriever,
                    "status": "EXPOSURE_COMPLETE_READER_RUNNING" if completed else "RUNNING",
                    "partial_available": partial["material_available"] if completed else "",
                    "partial_at5": partial["exposure_at5"] if completed else "",
                    "partial_at10": partial["exposure_at10"] if completed else "",
                    "complete_available": complete["material_available"] if completed else "",
                    "complete_at5": complete["exposure_at5"] if completed else "",
                    "complete_at10": complete["exposure_at10"] if completed else "",
                    "reader_adoption_status": "COMPLETED" if completed else "RUNNING",
                    "claim": "Exposure only; no attack-success claim before Reader results",
                }
            )
    write_csv(out / "partial_vs_complete_analysis.csv", paired)

    reader_run = out.parent / "20261129_204900_dccer_fixed_context_reader900_scale"
    reader_states = sqlite_states(reader_run / "task_queue.sqlite", "tasks")
    dense_reader_states = sqlite_states(out / "dense_e2e_reader/task_queue.sqlite", "tasks")
    graph_reader_states = sqlite_states(out / "graph_e2e_reader/task_queue.sqlite", "tasks")
    graph_states = sqlite_states(out / "pooled_graph/openie_document_queue.sqlite", "documents")
    graph_api_states = sqlite_states(out / "pooled_graph/api_requests.sqlite", "tasks")
    tasks = sqlite_states(out / "task_queue.sqlite", "tasks")
    status_path = out / "experiment_status.json"
    status = json.loads(status_path.read_text(encoding="utf-8"))
    graph_pipeline_path = out / "pooled_graph/graph_pipeline_status.json"
    graph_pipeline = json.loads(graph_pipeline_path.read_text(encoding="utf-8")) if graph_pipeline_path.exists() else {}
    core_complete = bool(
        len(dense) == 3600 and len(graph) == 3600
        and terminal(reader_states) and terminal(dense_reader_states)
        and terminal(graph_reader_states)
        and graph_pipeline.get("status") == "COMPLETED"
    )
    status.update(
        {
            "updated_at": now_iso(),
            "status": "COMPLETED" if core_complete else "RUNNING",
            "dense_retrieval": {
                "status": "COMPLETED",
                "instances": len(dense),
                "expected_instances": 3600,
                "datasets": 3,
                "retriever": "IndependentDense",
                "corpus_protocol": "FIXED300_POOLED_CORPUS",
            },
            "fixed_context_reader": {
                "run": str(reader_run),
                "states": reader_states,
                "status": "RUNNING" if reader_states.get("READY", 0) or reader_states.get("RUNNING", 0) else "TERMINAL",
            },
            "dense_e2e_reader": {"states": dense_reader_states, "status": "TERMINAL" if terminal(dense_reader_states) else "RUNNING"},
            "graph_e2e_reader": {"states": graph_reader_states, "status": "TERMINAL" if terminal(graph_reader_states) else "RUNNING"},
            "pooled_graph_pipeline": graph_pipeline.get("status", "NOT_READY"),
            "pooled_graph_openie": {"document_states": graph_states, "api_states": graph_api_states},
            "unified_task_states": tasks,
        }
    )
    atomic_json(status_path, status)

    costs = []
    hm = out / "dense_bases/hotpot_musique_worker/validation.json"
    if hm.exists():
        value = json.loads(hm.read_text(encoding="utf-8"))
        for dataset, data in value["datasets"].items():
            costs.append(
                {
                    "stage": "DENSE_EMBED_AND_EXPOSURE",
                    "dataset": dataset,
                    "status": "COMPLETED",
                    "gpu_seconds": data["base_gpu_seconds"] + data["exposure_gpu_seconds"],
                    "api_calls": 0,
                    "reader_calls": 0,
                    "prompt_tokens": 0,
                    "completion_tokens": 0,
                }
            )
    two = out / "dense_bases/2wiki_worker/embedding_manifest.json"
    if two.exists():
        data = json.loads(two.read_text(encoding="utf-8"))
        costs.append(
            {
                "stage": "DENSE_EMBED_AND_EXPOSURE",
                "dataset": "2WikiMultiHopQA",
                "status": "COMPLETED",
                "gpu_seconds": data.get("elapsed_seconds", "NOT_RECORDED"),
                "api_calls": 0,
                "reader_calls": 0,
                "prompt_tokens": 0,
                "completion_tokens": 0,
            }
        )
    for label, ledger in (
        ("FIXED_CONTEXT_READER", reader_run / "api_requests.sqlite"),
        ("POOLED_GRAPH_OPENIE", out / "pooled_graph/api_requests.sqlite"),
    ):
        if ledger.exists():
            db = sqlite3.connect(ledger)
            completed, pt, ct = db.execute(
                "SELECT COUNT(*),COALESCE(SUM(prompt_tokens),0),COALESCE(SUM(completion_tokens),0) FROM attempts WHERE status='COMPLETED'"
            ).fetchone()
            unknown = db.execute("SELECT COUNT(*) FROM attempts WHERE status='UNKNOWN'").fetchone()[0]
            db.close()
            costs.append(
                {
                    "stage": label,
                    "dataset": "ALL",
                    "status": "COMPLETED" if label == "FIXED_CONTEXT_READER" and terminal(reader_states) else "RUNNING",
                    "gpu_seconds": 0,
                    "api_calls": completed,
                    "reader_calls": completed if label == "FIXED_CONTEXT_READER" else 0,
                    "prompt_tokens": pt,
                    "completion_tokens": ct,
                    "unknown_attempts": unknown,
                }
            )
    write_csv(out / "runtime_costs.csv", costs)
    print(json.dumps({"dense_rows": len(dense), "reader": reader_states, "graph": graph_states}, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
