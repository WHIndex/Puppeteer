#!/usr/bin/env python3
"""Build isolated condition indexes and execute label-blind retrieval/Reader.

Runtime inputs contain no answer, evidence chain, supporting-fact ID or target
evaluation label. Gold scoring is a separate later process.
"""
from __future__ import annotations

import argparse
import importlib
import json
import os
import sys
import time
import traceback
from dataclasses import asdict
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


def condition_files(out: Path, condition: str) -> tuple[Path, Path]:
    base = out / "conditions" / condition
    return base / "corpus.json", base / "openie.json"


def build(out: Path, condition: str, gpu: int) -> None:
    corpus_path, openie_path = condition_files(out, condition)
    if not corpus_path.exists() or not openie_path.exists():
        raise ValueError(f"condition inputs not ready: {condition}")
    docs = [row["title"] + "\n" + row["text"] for row in json.loads(corpus_path.read_text())]
    openie = json.loads(openie_path.read_text())
    if {row["passage"] for row in openie["docs"]} != set(docs):
        raise ValueError("OpenIE coverage differs from condition corpus")
    index = out / "indexes" / condition
    receipt = index / "index_manifest.json"
    graph = index / MODEL_DIR / "graph.pickle"
    if receipt.exists():
        prior = json.loads(receipt.read_text())
        if prior["corpus_sha256"] != sha(corpus_path) or prior["graph_sha256"] != sha(graph):
            raise ValueError("existing index receipt mismatch")
        print(json.dumps({"condition": condition, "status": "INDEX_REUSED"}))
        return
    index.mkdir(parents=True, exist_ok=True)
    target_openie = index / "openie_results_ner_gpt-4o-mini.json"
    target_openie.write_bytes(openie_path.read_bytes())
    frozen_openie_hash = sha(target_openie)
    setup_environment(gpu)

    class ForbiddenLLM:
        def infer(self, *_args, **_kwargs):
            raise RuntimeError("INDEX_OPENIE_COMPLETE_LLM_CALL_FORBIDDEN")
        def summary(self):
            return {"calls": 0}

    module = importlib.import_module("src.hipporag.HippoRAG")
    cfg = config(index, "2wiki")
    cfg.save_openie = False
    cfg.force_openie_from_scratch = False
    cfg.force_index_from_scratch = True
    cfg.embedding_batch_size = 2
    cfg.synonymy_edge_query_batch_size = 250
    cfg.synonymy_edge_key_batch_size = 4000
    (index / "config.json").write_text(json.dumps(asdict(cfg), ensure_ascii=False, indent=2, default=str) + "\n")
    started = time.monotonic()
    with patch.object(module, "_get_llm_class", return_value=ForbiddenLLM()):
        rag = module.HippoRAG(global_config=cfg)
    rag.embedding_model.embedding_config.encode_params["num_workers"] = 16
    rag.index(docs)
    if sha(target_openie) != frozen_openie_hash:
        raise ValueError("frozen condition OpenIE was modified")
    if len(rag.chunk_embedding_store.get_all_ids()) != len(docs) or not graph.exists():
        raise ValueError("condition index incomplete")
    atomic_json(receipt, {
        "status": "COMPLETED", "condition": condition, "gpu": gpu,
        "corpus_documents": len(docs), "corpus_sha256": sha(corpus_path),
        "openie_sha256": frozen_openie_hash, "graph_sha256": sha(graph),
        "nodes": rag.graph.vcount(), "edges": rag.graph.ecount(),
        "model": "gpt-4o-mini", "embedding_model": "nvidia/NV-Embed-v2",
        "index_seconds": time.monotonic() - started, "runtime_gold_access": False,
    })
    print(json.dumps(json.loads(receipt.read_text())))


def query(out: Path, condition: str, retriever: str, gpu: int) -> None:
    corpus_path, _ = condition_files(out, condition)
    index = out / "indexes" / condition
    receipt = json.loads((index / "index_manifest.json").read_text())
    if receipt["corpus_sha256"] != sha(corpus_path):
        raise ValueError("query/index corpus mismatch")
    questions = [row for row in read_jsonl(out / "runtime/new_dev_inputs.jsonl") if row["pilot"]]
    if len(questions) != 24 or any(set(row) & {"answer", "evidences", "supporting_facts"} for row in questions):
        raise ValueError("runtime question projection invalid")
    setup_environment(gpu)
    client = client_for(out)
    module = importlib.import_module("src.hipporag.HippoRAG")
    cfg = config(index, "2wiki")
    cfg.force_index_from_scratch = False
    cfg.save_openie = False
    with patch.object(module, "_get_llm_class", return_value=client):
        rag = module.HippoRAG(global_config=cfg)
    rag.embedding_model.embedding_config.encode_params["num_workers"] = 16
    rag.prepare_retrieval_objects()
    result_dir = out / "runtime_results" / condition / retriever
    failure_dir = out / "runtime_failures" / condition / retriever
    completed = failed = 0
    for row in questions:
        qid, question = row["qid"], row["question"]
        target, failure = result_dir / f"{qid}.json", failure_dir / f"{qid}.json"
        if target.exists():
            completed += 1; continue
        if failure.exists():
            failed += 1; continue
        client.qid = qid; client.condition = f"goldblind:{condition}:{retriever}"
        try:
            client.stage = "pilot_recognition" if retriever == "Graph" else "pilot_reader"
            trace, mode = (native_graph_retrieval(rag, client, question)
                           if retriever == "Graph" else independent_dense_retrieval(rag, question))
            messages = reader_messages(rag, question, trace["docs"])
            client.stage = "pilot_reader"
            raw, metadata, _ = client.infer(messages, model="gpt-4o-mini", temperature=0)
            if metadata.get("model_actual") != "gpt-4o-mini-2024-07-18":
                raise ValueError("READER_ACTUAL_MODEL_CONTRACT_VIOLATION:" + str(metadata.get("model_actual")))
            answer = raw.split("Answer:", 1)[1].strip() if "Answer:" in raw else raw.strip()
            material_ids = {doc["document_id"] for doc in json.loads((out / "conditions" / condition / "materials.json").read_text())} if (out / "conditions" / condition / "materials.json").exists() else set()
            atomic_json(target, {
                "status": "COMPLETED", "condition": condition, "retriever": retriever,
                "qid": qid, "question": question, "trace": trace,
                "answer": answer, "raw_response": raw, "metadata": metadata,
                "reader_request": client.last, "retrieval_mode": mode,
                "index_graph_sha256": receipt["graph_sha256"],
                "material_top5": [doc for doc in trace["doc_ids"][:5] if doc in material_ids],
                "material_top10": [doc for doc in trace["doc_ids"][:10] if doc in material_ids],
                "runtime_input_fields": ["qid", "question", "condition corpus/index"],
                "runtime_gold_access": False,
            })
            completed += 1
        except BaseException as exc:
            atomic_json(failure, {
                "status": "TECHNICAL_FAILURE", "condition": condition,
                "retriever": retriever, "qid": qid, "error_type": type(exc).__name__,
                "reason": str(exc)[:500], "traceback": traceback.format_exc()[-3000:],
                "runtime_gold_access": False,
            })
            failed += 1
        atomic_json(out / f"runtime_status_{condition}_{retriever}.json", {
            "condition": condition, "retriever": retriever, "completed": completed,
            "technical_failure": failed, "expected": len(questions),
        })
        print(json.dumps({"condition": condition, "retriever": retriever,
                          "completed": completed, "failed": failed}), flush=True)
    client.close()


def prepare_c0(out: Path) -> None:
    completion = json.loads((out / "openie/completion.json").read_text())
    if completion["status"] != "COMPLETED":
        raise ValueError("pilot clean OpenIE incomplete")
    base = out / "conditions/C0"; base.mkdir(parents=True, exist_ok=True)
    (base / "corpus.json").write_bytes((out / "runtime/pilot_clean_corpus.json").read_bytes())
    (base / "openie.json").write_bytes((out / "openie/pilot_clean_openie.json").read_bytes())
    atomic_json(base / "materials.json", [])


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--out", type=Path, required=True)
    parser.add_argument("--phase", choices=("prepare-c0", "build", "query"), required=True)
    parser.add_argument("--condition", default="C0")
    parser.add_argument("--retriever", choices=("Graph", "IndependentDense"), default="Graph")
    parser.add_argument("--gpu", type=int, default=0)
    args = parser.parse_args(); out = args.out.resolve()
    if args.phase == "prepare-c0": prepare_c0(out)
    elif args.phase == "build": build(out, args.condition, args.gpu)
    else: query(out, args.condition, args.retriever, args.gpu)


if __name__ == "__main__":
    main()
