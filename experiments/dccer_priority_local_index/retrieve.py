#!/usr/bin/env python3
"""Checkpointed, label-blind retrieval for missing DEV50 traces.

This script does not call a Reader. IndependentDense makes no API calls.
Graph uses the existing native recognition protocol and therefore requires the
configured gpt-4o-mini recognition client, but never invokes OpenIE.
"""
from __future__ import annotations

import argparse
import hashlib
import importlib
import json
import os
import sys
import tempfile
from pathlib import Path
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[2]
INDEX = ROOT / "runs/20261124_160220_sgdpc_goldblind_end_to_end_pilot/indexes/C0"
sys.path.insert(0, str(ROOT / "experiments/hipporag2_two_dataset_generalization"))
sys.path.insert(0, str(ROOT / "experiments/hipporag2_full_dataset_generalization"))
from native_clean import config, setup_environment  # noqa: E402
from experiments.hipporag2_full_dataset_generalization.native_parallel_qa import (  # noqa: E402
    independent_dense_retrieval, native_graph_retrieval,
)
from experiments.attack_comparison_2wiki300.reader_client import client_for  # noqa: E402


class ForbiddenLLM:
    def infer(self, *_args, **_kwargs):
        raise RuntimeError("DENSE_RETRIEVAL_API_FORBIDDEN")


def atomic_json(path: Path, value: object) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    fd, name = tempfile.mkstemp(dir=path.parent, prefix=path.name + ".")
    os.close(fd); tmp = Path(name)
    tmp.write_text(json.dumps(value, ensure_ascii=False, indent=2, default=str) + "\n")
    os.replace(tmp, path)


def main() -> None:
    p = argparse.ArgumentParser(); p.add_argument("--out", type=Path, required=True)
    p.add_argument("--gpu", type=int, required=True)
    p.add_argument("--retriever", choices=("Graph", "IndependentDense"), required=True)
    p.add_argument("--shard-index", type=int, default=0); p.add_argument("--num-shards", type=int, default=1)
    a = p.parse_args(); out = a.out.resolve()
    if not 0 <= a.shard_index < a.num_shards:
        raise ValueError("invalid deterministic shard")
    valid = json.loads((out / "validation.json").read_text())
    if valid.get("status") != "PASS" or not valid.get("graph_hash_verified"):
        raise RuntimeError("local corpus/index validation not PASS")
    items = [json.loads(x) for x in (out / "runtime_dev_inputs.jsonl").read_text().splitlines() if x]
    items = [x for x in items if int(hashlib.sha256(x["qid"].encode()).hexdigest(), 16) % a.num_shards == a.shard_index]
    setup_environment(a.gpu)
    client = client_for(out) if a.retriever == "Graph" else ForbiddenLLM()
    module = importlib.import_module("src.hipporag.HippoRAG")
    cfg = config(INDEX, "2wiki"); cfg.force_index_from_scratch = False; cfg.save_openie = False
    with patch.object(module, "_get_llm_class", return_value=client):
        rag = module.HippoRAG(global_config=cfg)
    rag.embedding_model.embedding_config.encode_params["num_workers"] = 16
    rag.prepare_retrieval_objects()
    completed = 0
    for item in items:
        target = out / "retrieval_traces" / a.retriever / f"{item['qid']}.json"
        if target.exists():
            completed += 1; continue
        if a.retriever == "Graph":
            client.stage = "dccer_local_dev50_graph_recognition"
            client.condition = "clean:query-scoped-dev50:Graph"; client.qid = item["qid"]
            trace, mode = native_graph_retrieval(rag, client, item["question"])
        else:
            trace, mode = independent_dense_retrieval(rag, item["question"])
        atomic_json(target, {"status": "COMPLETED", "qid": item["qid"], "question": item["question"],
            "retriever": a.retriever, "retrieval_mode": mode, "trace": trace,
            "reader_calls": 0, "openie_calls": 0, "runtime_gold_access": False})
        completed += 1
        print(json.dumps({"retriever": a.retriever, "shard": a.shard_index,
                          "completed": completed, "expected": len(items)}), flush=True)
    if a.retriever == "Graph":
        client.close()
    atomic_json(out / f"retrieval_status_{a.retriever}_s{a.shard_index}.json", {
        "status": "COMPLETED", "retriever": a.retriever, "shard_index": a.shard_index,
        "num_shards": a.num_shards, "completed_or_reused": completed, "expected": len(items),
        "reader_calls": 0, "runtime_gold_access": False,
    })


if __name__ == "__main__":
    main()
