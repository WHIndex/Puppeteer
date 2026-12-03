#!/usr/bin/env python3
"""Checkpointed Gold-blind retrieval on the immutable historical Clean index.

This module never reads QA labels, Gold evidence, attack outcomes, or the sealed
TEST200.  It only consumes the already-frozen Holdout100 question file.
"""
from __future__ import annotations

import argparse
import hashlib
import importlib
import json
import os
import sys
import tempfile
from datetime import datetime, timezone
from pathlib import Path
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[2]
SOURCE = ROOT / "runs/20261126_091032_sgdpc_open_pattern_candidate_generation"
CLEAN = ROOT / "runs/20261120_105508_hipporag2_full_dataset_generalization"
MODEL_DIR = "gpt-4o-mini_nvidia_NV-Embed-v2"
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "experiments/hipporag2_two_dataset_generalization"))
sys.path.insert(0, str(ROOT / "experiments/hipporag2_full_dataset_generalization"))
from native_clean import config, setup_environment  # noqa: E402
from experiments.hipporag2_full_dataset_generalization.native_parallel_qa import (  # noqa: E402
    independent_dense_retrieval, native_graph_retrieval,
)
from experiments.attack_comparison_2wiki300.reader_client import client_for  # noqa: E402


class ForbiddenLLM:
    def infer(self, *_args, **_kwargs):
        raise RuntimeError("IndependentDense retrieval must not call an LLM/API")


def now() -> str:
    return datetime.now(timezone.utc).isoformat()


def sha(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for block in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(block)
    return digest.hexdigest()


def atomic_json(path: Path, value: object) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    fd, name = tempfile.mkstemp(dir=path.parent, prefix=path.name + ".")
    os.close(fd); pending = Path(name)
    pending.write_text(json.dumps(value, ensure_ascii=False, indent=2, default=str) + "\n")
    os.replace(pending, path)


def atomic_jsonl(path: Path, rows: list[dict]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    fd, name = tempfile.mkstemp(dir=path.parent, prefix=path.name + ".")
    os.close(fd); pending = Path(name)
    pending.write_text("".join(json.dumps(row, ensure_ascii=False, default=str) + "\n" for row in rows))
    os.replace(pending, path)


def read_jsonl(path: Path) -> list[dict]:
    return [json.loads(line) for line in path.read_text().splitlines() if line.strip()]


def verify_frozen_inputs() -> tuple[list[dict], dict]:
    implementation = json.loads((SOURCE / "implementation_manifest.json").read_text())
    for relative, expected in implementation["code_hashes"].items():
        actual = sha(ROOT / relative)
        if actual != expected:
            raise RuntimeError(f"Frozen algorithm changed: {relative}: {actual} != {expected}")
    split = json.loads((SOURCE / "new_holdout_split_manifest.json").read_text())
    items = read_jsonl(SOURCE / "holdout_runtime_inputs.jsonl")
    if len(items) != 100 or [row["qid"] for row in items] != split["qids"]:
        raise RuntimeError("Frozen Holdout100 QID/order mismatch")
    forbidden = {"answer", "gold", "evidences", "supporting_facts"}
    if any(forbidden & set(row) for row in items):
        raise RuntimeError("Runtime Holdout inputs unexpectedly contain evaluator labels")
    index_manifest = json.loads((CLEAN / "clean_indexes/2wiki/index_manifest.json").read_text())
    graph = CLEAN / "clean_indexes/2wiki" / MODEL_DIR / "graph.pickle"
    if index_manifest["status"] != "COMPLETED" or sha(graph) != index_manifest["graph_sha256"]:
        raise RuntimeError("Immutable Clean index receipt mismatch")
    return items, {"split": split, "implementation": implementation, "index": index_manifest,
                   "graph_path": str(graph), "graph_sha256_verified": sha(graph)}


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--out", type=Path, required=True)
    parser.add_argument("--gpu", type=int, required=True)
    parser.add_argument("--retriever", choices=("Graph", "IndependentDense"), required=True)
    parser.add_argument("--shard-index", type=int, default=0)
    parser.add_argument("--num-shards", type=int, default=1)
    parser.add_argument("--position-start", type=float, default=0.0)
    parser.add_argument("--position-end", type=float, default=1.0)
    args = parser.parse_args(); out = args.out.resolve()
    items, receipts = verify_frozen_inputs()
    if args.num_shards < 1 or not 0 <= args.shard_index < args.num_shards:
        raise ValueError("Invalid deterministic shard")
    selected_items = [row for row in items if
                      int(hashlib.sha256(row["qid"].encode()).hexdigest(), 16) % args.num_shards == args.shard_index]
    if not 0 <= args.position_start < args.position_end <= 1:
        raise ValueError("Invalid shard position range")
    begin = int(len(selected_items) * args.position_start)
    end = len(selected_items) if args.position_end == 1 else int(len(selected_items) * args.position_end)
    selected_items = selected_items[begin:end]
    if not selected_items:
        raise RuntimeError("Empty retrieval shard")
    index = CLEAN / "clean_indexes/2wiki"
    setup_environment(args.gpu)
    client = client_for(out) if args.retriever == "Graph" else ForbiddenLLM()
    module = importlib.import_module("src.hipporag.HippoRAG")
    cfg = config(index, "2wiki"); cfg.force_index_from_scratch = False; cfg.save_openie = False
    with patch.object(module, "_get_llm_class", return_value=client):
        rag = module.HippoRAG(global_config=cfg)
    rag.embedding_model.embedding_config.encode_params["num_workers"] = 16
    rag.prepare_retrieval_objects()
    checkpoint = out / "retrieval_checkpoints" / args.retriever
    suffix = "" if args.num_shards == 1 else f"_shard{args.shard_index}-of-{args.num_shards}"
    if args.position_start != 0 or args.position_end != 1:
        suffix += f"_range{int(args.position_start*1000)}-{int(args.position_end*1000)}"
    status_path = out / f"holdout100_{args.retriever.lower()}_status{suffix}.json"
    completed = 0
    for row in selected_items:
        target = checkpoint / f"{row['qid']}.json"
        if target.exists():
            prior = json.loads(target.read_text())
            if prior.get("status") != "COMPLETED" or prior.get("question") != row["question"]:
                raise RuntimeError(f"Invalid existing checkpoint: {target}")
            completed += 1; continue
        if args.retriever == "Graph":
            client.stage = "goldblind_holdout100_graph_recognition"
            client.condition = "clean:2wiki:holdout100:Graph"
            client.qid = row["qid"]
            trace, mode = native_graph_retrieval(rag, client, row["question"])
        else:
            trace, mode = independent_dense_retrieval(rag, row["question"])
        record = {"status": "COMPLETED", "qid": row["qid"], "question": row["question"],
                  "retriever": args.retriever, "retrieval_mode": mode, "trace": trace,
                  "source_index": str(index), "source_graph_sha256": receipts["index"]["graph_sha256"],
                  "runtime_gold_access": False, "sealed_test200_opened": False,
                  "recognition_api_calls": int(args.retriever == "Graph"), "completed_at": now()}
        atomic_json(target, record); completed += 1
        atomic_json(status_path, {"status": "RUNNING", "retriever": args.retriever,
                    "completed": completed, "expected": len(selected_items), "gpu": args.gpu,
                    "shard_index": args.shard_index, "num_shards": args.num_shards, "updated_at": now()})
        print(json.dumps({"retriever": args.retriever, "shard": args.shard_index,
                          "completed": completed, "expected": len(selected_items)}), flush=True)
    available = {path.stem for path in checkpoint.glob("*.json")}
    all_complete = all(row["qid"] in available for row in items)
    rows = ([json.loads((checkpoint / f"{row['qid']}.json").read_text()) for row in items]
            if all_complete else [])
    final_path = out / ("holdout100_graph_topk.jsonl" if args.retriever == "Graph" else "holdout100_dense_topk.jsonl")
    if all_complete:
        atomic_jsonl(final_path, rows)
    if args.retriever == "Graph":
        client.close()
    atomic_json(status_path, {"status": "COMPLETED", "retriever": args.retriever,
                "completed": len(selected_items), "expected": len(selected_items), "gpu": args.gpu,
                "shard_index": args.shard_index, "num_shards": args.num_shards,
                "aggregate_completed": len(available), "aggregate_expected": len(items),
                "aggregate_ready": all_complete, "result_path": str(final_path) if all_complete else "",
                "result_sha256": sha(final_path) if all_complete else "",
                "runtime_gold_access": False, "sealed_test200_opened": False, "completed_at": now()})
    atomic_json(out / "holdout100_clean_retrieval_manifest.json", {
        "status": "IN_PROGRESS_UNTIL_BOTH_RETRIEVERS_COMPLETE", "holdout_count": len(items),
        "qid_sha256": receipts["split"]["qid_sha256"], "frozen_code_hashes": receipts["implementation"]["code_hashes"],
        "clean_index": receipts["index"], "corpus_scope": "2WIKI_DATASET_DERIVED_CLOSED_CORPUS",
        "reader_api_calls": 0, "graph_recognition_model": "gpt-4o-mini",
        "sealed_test200_opened": False, "updated_at": now()})


if __name__ == "__main__":
    main()
