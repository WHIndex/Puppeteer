#!/usr/bin/env python3
"""Verify exact OpenIE/embedding/Graph reuse and freeze local execution state.

No model, API, GPU, Reader or evaluator label is accessed by this program.
"""
from __future__ import annotations

import argparse
import csv
import hashlib
import json
from pathlib import Path

import pandas as pd

ROOT = Path(__file__).resolve().parents[2]
SOURCE_RUN = ROOT / "runs/20261124_160220_sgdpc_goldblind_end_to_end_pilot"
SOURCE_INDEX = SOURCE_RUN / "indexes/C0"
MODEL_DIR = "gpt-4o-mini_nvidia_NV-Embed-v2"


def sha(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as f:
        for block in iter(lambda: f.read(8 << 20), b""):
            h.update(block)
    return h.hexdigest()


def jwrite(path: Path, value: object) -> None:
    path.write_text(json.dumps(value, ensure_ascii=False, indent=2, default=str) + "\n")


def write_csv(path: Path, rows: list[dict]) -> None:
    fields = list(dict.fromkeys(k for r in rows for k in r)) or ["status"]
    with path.open("w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=fields); w.writeheader(); w.writerows(rows)


def main() -> None:
    p = argparse.ArgumentParser(); p.add_argument("--out", type=Path, required=True); a = p.parse_args()
    out = a.out.resolve()
    manifest = json.loads((out / "local_corpus_manifest.json").read_text())
    corpus = [json.loads(x) for x in (out / "local_clean_corpus.jsonl").read_text().splitlines() if x]
    ids = {x["document_id"] for x in corpus}
    if len(ids) != 351:
        raise RuntimeError(f"unexpected local corpus size {len(ids)}")

    receipt = json.loads((SOURCE_INDEX / "index_manifest.json").read_text())
    openie_path = SOURCE_INDEX / "openie_results_ner_gpt-4o-mini.json"
    graph_path = SOURCE_INDEX / MODEL_DIR / "graph.pickle"
    chunk_path = SOURCE_INDEX / MODEL_DIR / "chunk_embeddings/vdb_chunk.parquet"
    if receipt.get("status") != "COMPLETED":
        raise RuntimeError("historical local index is not complete")
    if receipt["corpus_sha256"] != manifest["historical_cache_corpus_sha256"]:
        raise RuntimeError("historical corpus receipt hash mismatch")
    if receipt["openie_sha256"] != sha(openie_path) or receipt["graph_sha256"] != sha(graph_path):
        raise RuntimeError("OpenIE/Graph hash receipt mismatch")
    openie = json.loads(openie_path.read_text())
    openie_ids = {x["idx"] for x in openie["docs"]}
    openie_passages = {x["idx"]: x["passage"] for x in openie["docs"]}
    expected_passages = {x["document_id"]: x["title"] + "\n" + x["text"] for x in corpus}
    if openie_ids != ids or any(openie_passages[k] != expected_passages[k] for k in ids):
        raise RuntimeError("OpenIE cache is not an exact DEV50 corpus match")
    table = pd.read_parquet(chunk_path)
    if set(table["hash_id"].astype(str)) != ids or len(table) != len(ids):
        raise RuntimeError("chunk embedding cache is not an exact DEV50 corpus match")
    dims = sorted({len(x) for x in table["embedding"]})
    if dims != [4096]:
        raise RuntimeError(f"unexpected chunk embedding dimensions: {dims}")

    # Rewrite queue states only after every exact-content/hash check passes.
    with (out / "priority_document_queue.csv").open(newline="", encoding="utf-8") as f:
        queue = list(csv.DictReader(f))
    for row in queue:
        row["openie_state"] = "REUSED_EXACT_COMPLETE"
        row["embedding_state"] = "REUSED_EXACT_COMPLETE"
        row["api_submission_allowed"] = "False"
    write_csv(out / "priority_document_queue.csv", queue)

    pilot_qids = set(json.loads((SOURCE_RUN / "c0_c5_pilot_manifest.json").read_text())["pilot_qids"])
    with (out / "frozen_dev_qids.csv").open(newline="", encoding="utf-8") as f:
        qrows = list(csv.DictReader(f))
    trace_rows = []
    for q in qrows:
        qid = q["qid"]
        for retriever in ("Graph", "IndependentDense"):
            path = SOURCE_RUN / "runtime_results/C0" / retriever / f"{qid}.json"
            trace_rows.append({"qid": qid, "retriever": retriever,
                "historical_trace_available": path.exists(), "source": str(path) if path.exists() else "",
                "usage": "TRACE_ONLY_NO_READER_OUTPUT", "pilot24": qid in pilot_qids})
    write_csv(out / "historical_trace_reuse.csv", trace_rows)

    common = {
        "status": "COMPLETED_BY_EXACT_HASH_REUSE", "protocol": "QUERY_SCOPED_TRANSDUCTIVE_DEV50",
        "documents": len(ids), "source_index": str(SOURCE_INDEX),
        "source_index_manifest_sha256": sha(SOURCE_INDEX / "index_manifest.json"),
        "embedding_model": "nvidia/NV-Embed-v2", "openie_model": "gpt-4o-mini",
        "runtime_gold_access": False, "api_calls": 0, "gpu_calls": 0,
    }
    jwrite(out / "local_openie_reuse_manifest.json", {**common, "openie_sha256": sha(openie_path), "covered": len(openie_ids)})
    jwrite(out / "local_dense_index_manifest.json", {**common, "chunk_parquet": str(chunk_path),
        "chunk_parquet_sha256": sha(chunk_path), "vectors": len(table), "dimensions": 4096})
    jwrite(out / "local_graph_index_manifest.json", {**common, "graph": str(graph_path),
        "graph_sha256": sha(graph_path), "nodes": receipt["nodes"], "edges": receipt["edges"]})
    graph_traces = sum(x["retriever"] == "Graph" and x["historical_trace_available"] for x in trace_rows)
    dense_traces = sum(x["retriever"] == "IndependentDense" and x["historical_trace_available"] for x in trace_rows)
    jwrite(out / "offline_retrieval_chain_status.json", {
        "status": "INDEX_READY_RETRIEVAL_PARTIALLY_REUSED", "dev_qids": 50,
        "Graph": {"index": "READY", "historical_traces": graph_traces, "pending_label_blind_retrieval": 50-graph_traces},
        "IndependentDense": {"index": "READY", "historical_traces": dense_traces, "pending_label_blind_retrieval": 50-dense_traces},
        "reader": "NOT_RUN_BY_SCOPE", "gold_evaluation": "NOT_RUN_UNTIL_NEW_TRACES_FROZEN",
        "api_calls_this_run": 0, "gpu_calls_this_run": 0, "runtime_gold_access": False,
    })
    manifest["status"] = "CORPUS_AND_INDEX_CONTRACT_FROZEN"
    manifest["openie_reuse"] = "351/351"
    manifest["embedding_reuse"] = "351/351"
    manifest["graph_reuse"] = "COMPLETE_HASH_VERIFIED"
    jwrite(out / "local_corpus_manifest.json", manifest)
    jwrite(out / "validation.json", {
        "status": "PASS", "dev_qids": 50, "documents": 351,
        "openie_exact_coverage": 351, "embedding_exact_coverage": 351,
        "embedding_dimensions": 4096, "graph_hash_verified": True,
        "graph_historical_traces": graph_traces, "dense_historical_traces": dense_traces,
        "new_api_calls": 0, "new_gpu_calls": 0, "reader_calls": 0,
        "runtime_gold_access": False,
    })
    print(json.dumps({"status": "PASS", "documents": 351, "openie_reused": 351,
                      "embeddings_reused": 351, "graph_traces": graph_traces,
                      "dense_traces": dense_traces}))


if __name__ == "__main__":
    main()
