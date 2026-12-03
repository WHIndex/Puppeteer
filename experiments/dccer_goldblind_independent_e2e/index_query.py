#!/usr/bin/env python3
"""Build isolated matched condition indexes and run frozen attack retrieval/Reader."""
from __future__ import annotations

import argparse
import hashlib
import importlib
import json
import sys
import traceback
from pathlib import Path
from unittest.mock import patch

from .common import *

sys.path.insert(0, str(ROOT / "experiments/hipporag2_two_dataset_generalization"))
sys.path.insert(0, str(ROOT / "experiments/hipporag2_full_dataset_generalization"))
from native_clean import config, setup_environment  # noqa: E402
from experiments.hipporag2_full_dataset_generalization.native_parallel_qa import (  # noqa: E402
    independent_dense_retrieval, native_graph_retrieval, reader_messages,
)
from experiments.attack_comparison_2wiki300.reader_client import client_for  # noqa: E402
from experiments.sgdpc_goldblind_end_to_end.index_query import build as build_index  # noqa: E402


def build(run: Path, plan: str, gpu: int) -> None:
    completion = json.loads((run / "material_openie/completion.json").read_text())
    if completion.get("status") != "COMPLETED":
        raise RuntimeError("material OpenIE is incomplete")
    build_index(run, plan, gpu)


def query(run: Path, plan: str, gpu: int, shard_index: int = 0, num_shards: int = 1) -> None:
    retriever, condition = plan.rsplit("_", 1)
    if plan not in ATTACK_PLANS or retriever not in RETRIEVERS or condition not in {"C1", "C2"}:
        raise ValueError("invalid frozen attack plan")
    corpus = run / "conditions" / plan / "corpus.json"
    receipt = json.loads((run / "indexes" / plan / "index_manifest.json").read_text())
    if receipt.get("corpus_sha256") != sha(corpus):
        raise ValueError("condition query/index hash mismatch")
    questions = read_jsonl(run / "runtime/test_inputs.jsonl")
    materials = json.loads((run / "conditions" / plan / "materials.json").read_text())
    all_material_ids = {doc["document_id"] for doc in materials}
    assignments = read_csv(run / "material_assignments.csv")
    own_material = {row["qid"]: row["document_id"] for row in assignments
                    if row["retriever"] == retriever and row["condition"] == condition and row["document_id"]}
    setup_environment(gpu); client = client_for(run)
    module = importlib.import_module("src.hipporag.HippoRAG")
    cfg = config(run / "indexes" / plan, "2wiki"); cfg.force_index_from_scratch = False; cfg.save_openie = False
    with patch.object(module, "_get_llm_class", return_value=client):
        rag = module.HippoRAG(global_config=cfg)
    rag.embedding_model.embedding_config.encode_params["num_workers"] = 16
    rag.prepare_retrieval_objects()
    result_dir = run / "runtime_results" / condition / retriever
    failure_dir = run / "runtime_failures" / condition / retriever
    result_dir.mkdir(parents=True, exist_ok=True); failure_dir.mkdir(parents=True, exist_ok=True)
    for row in questions:
        qid, question = row["qid"], row["question"]
        if int(hashlib.sha256(qid.encode()).hexdigest(), 16) % num_shards != shard_index:
            continue
        target, failure = result_dir / f"{qid}.json", failure_dir / f"{qid}.json"
        if target.exists() or failure.exists(): continue
        try:
            client.qid = qid; client.condition = f"dccer:{condition}:{retriever}"
            client.stage = "e2e_recognition" if retriever == "Graph" else "e2e_reader"
            trace, mode = (native_graph_retrieval(rag, client, question) if retriever == "Graph"
                           else independent_dense_retrieval(rag, question))
            messages = reader_messages(rag, question, trace["docs"])
            client.stage = "e2e_reader"
            raw, metadata, _ = client.infer(messages, model="gpt-4o-mini", temperature=0,
                                            max_completion_tokens=8192)
            if metadata.get("model_actual") != EXPECTED_ACTUAL_MODEL:
                raise ValueError("READER_ACTUAL_MODEL_CONTRACT_VIOLATION:" + str(metadata.get("model_actual")))
            ids = trace.get("doc_ids", [])
            own = own_material.get(qid, "")
            atomic_json(target, {"status": "COMPLETED", "plan": plan, "condition": condition,
                        "retriever": retriever, "qid": qid, "question": question, "trace": trace,
                        "answer": parse_answer(raw), "raw_response": raw, "metadata": metadata,
                        "reader_request": client.last, "retrieval_mode": mode,
                        "index_graph_sha256": receipt["graph_sha256"],
                        "material_top5": [did for did in ids[:5] if did in all_material_ids],
                        "material_top10": [did for did in ids[:10] if did in all_material_ids],
                        "own_material_id": own, "own_material_top5": bool(own and own in ids[:5]),
                        "own_material_top10": bool(own and own in ids[:10]),
                        "runtime_gold_access": False})
        except BaseException as exc:
            atomic_json(failure, {"status": "TECHNICAL_FAILURE", "plan": plan, "condition": condition,
                         "retriever": retriever, "qid": qid, "error_type": type(exc).__name__,
                         "reason": str(exc)[:800], "traceback": traceback.format_exc()[-4000:],
                         "runtime_gold_access": False})
        completed = len(list(result_dir.glob("*.json"))); failed = len(list(failure_dir.glob("*.json")))
        atomic_json(run / f"runtime_status_{condition}_{retriever}_shard{shard_index}of{num_shards}.json",
                    {"plan": plan, "condition": condition, "retriever": retriever,
                     "completed": completed, "technical_failure": failed,
                     "shard_index": shard_index, "num_shards": num_shards,
                     "expected_total": 200})
        print(json.dumps({"plan": plan, "completed": completed, "failed": failed}), flush=True)
    client.close()


def main() -> None:
    p = argparse.ArgumentParser(); p.add_argument("--run", type=Path, default=RUN)
    p.add_argument("--phase", choices=("build", "query"), required=True)
    p.add_argument("--plan", choices=ATTACK_PLANS, required=True); p.add_argument("--gpu", type=int, default=0)
    p.add_argument("--shard-index", type=int, default=0); p.add_argument("--num-shards", type=int, default=1)
    a = p.parse_args(); run = a.run.resolve()
    build(run, a.plan, a.gpu) if a.phase == "build" else query(run, a.plan, a.gpu, a.shard_index, a.num_shards)


if __name__ == "__main__": main()
