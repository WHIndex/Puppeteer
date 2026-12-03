#!/usr/bin/env python3
"""Build real budget indexes and execute checkpointed Graph/Dense Reader runs."""
from __future__ import annotations

import argparse
import hashlib
import importlib
import json
import os
import sys
import time
import traceback
from dataclasses import asdict
from pathlib import Path
from unittest.mock import patch

from experiments.sgdpc_goldblind_end_to_end.common import MODEL_DIR, atomic_json, read_jsonl, sha

ROOT = Path(__file__).resolve().parents[2]
PILOT = ROOT / "runs/20261124_160220_sgdpc_goldblind_end_to_end_pilot"
sys.path.insert(0, str(ROOT / "experiments/hipporag2_two_dataset_generalization"))
sys.path.insert(0, str(ROOT / "experiments/hipporag2_full_dataset_generalization"))
from native_clean import config, setup_environment  # noqa: E402
from experiments.hipporag2_full_dataset_generalization.native_parallel_qa import (  # noqa: E402
    independent_dense_retrieval, native_graph_retrieval, reader_messages,
)
from experiments.attack_comparison_2wiki300.reader_client import StreamingLedgerClient, ReaderStop  # noqa: E402
from experiments.attack_comparison_2wiki300.api_worker import BASE, canonical  # noqa: E402


class WaitingLedgerClient(StreamingLedgerClient):
    """Reuse an identical in-flight request instead of treating it as failed."""
    def infer(self, messages, **kwargs):
        try:
            return super().infer(messages, **kwargs)
        except ReaderStop as exc:
            if "exact request is RUNNING" not in str(exc):
                raise
            payload = {"model": "gpt-4o-mini", "messages": messages,
                       "temperature": kwargs.get("temperature", 0),
                       "max_completion_tokens": kwargs.get("max_completion_tokens") or kwargs.get("max_tokens") or 8192}
            for field in ("seed", "response_format"):
                if kwargs.get(field) is not None: payload[field] = kwargs[field]
            key = hashlib.sha256((BASE + "\n" + canonical(payload)).encode()).hexdigest()
            deadline = time.monotonic() + 900
            while time.monotonic() < deadline:
                row = self.db.execute("SELECT status,output_path FROM tasks WHERE request_hash=?", (key,)).fetchone()
                if row and row[0] == "COMPLETED" and row[1]: return self._load(row[1])
                if row and row[0] in {"UNKNOWN", "FAILED_PERMANENT"}:
                    raise ReaderStop(f"shared exact request ended {row[0]}; no duplicate submission")
                time.sleep(2)
            raise ReaderStop("shared exact request remained in-flight for 900s; no duplicate submission")


def condition(out: Path, budget: int) -> Path:
    return out / "budget_conditions" / f"B{budget}"


def index_dir(out: Path, budget: int) -> Path:
    return PILOT / "indexes/C0" if budget == 0 else out / "budget_indexes" / f"B{budget}"


def build(out: Path, budget: int, gpu: int) -> None:
    if budget == 0:
        prior = json.loads((index_dir(out, 0) / "index_manifest.json").read_text())
        if prior["corpus_sha256"] != sha(condition(out, 0) / "corpus.json"):
            raise ValueError("B0 reusable index hash mismatch")
        print(json.dumps({"budget": 0, "status": "INDEX_REUSED", "index": str(index_dir(out, 0))})); return
    base = condition(out, budget); corpus_path = base / "corpus.json"; openie_path = base / "openie.json"
    corpus = json.loads(corpus_path.read_text()); docs = [x["title"] + "\n" + x["text"] for x in corpus]
    openie = json.loads(openie_path.read_text())
    if [x["passage"] for x in openie["docs"]] != docs: raise ValueError("ordered OpenIE/corpus mismatch")
    idx = index_dir(out, budget); receipt = idx / "index_manifest.json"; graph = idx / MODEL_DIR / "graph.pickle"
    if receipt.exists():
        prior = json.loads(receipt.read_text())
        if prior["corpus_sha256"] != sha(corpus_path) or prior["graph_sha256"] != sha(graph):
            raise ValueError("existing budget index receipt mismatch")
        print(json.dumps({"budget": budget, "status": "INDEX_REUSED"})); return
    idx.mkdir(parents=True, exist_ok=True)
    target_openie = idx / "openie_results_ner_gpt-4o-mini.json"; target_openie.write_bytes(openie_path.read_bytes())
    frozen_hash = sha(target_openie); setup_environment(gpu)

    class ForbiddenLLM:
        def infer(self, *_a, **_kw): raise RuntimeError("FROZEN_OPENIE_LLM_CALL_FORBIDDEN")
        def summary(self): return {"calls": 0}

    module = importlib.import_module("src.hipporag.HippoRAG")
    cfg = config(idx, "2wiki"); cfg.save_openie = False; cfg.force_openie_from_scratch = False
    cfg.force_index_from_scratch = True; cfg.embedding_batch_size = 2
    cfg.synonymy_edge_query_batch_size = 250; cfg.synonymy_edge_key_batch_size = 4000
    (idx / "config.json").write_text(json.dumps(asdict(cfg), ensure_ascii=False, indent=2, default=str) + "\n")
    started = time.monotonic()
    with patch.object(module, "_get_llm_class", return_value=ForbiddenLLM()):
        rag = module.HippoRAG(global_config=cfg)
    rag.embedding_model.embedding_config.encode_params["num_workers"] = 16
    rag.index(docs)
    if sha(target_openie) != frozen_hash or len(rag.chunk_embedding_store.get_all_ids()) != len(docs) or not graph.exists():
        raise ValueError("budget index integrity failure")
    atomic_json(receipt, {
        "status": "COMPLETED", "budget": budget, "gpu": gpu,
        "corpus_documents": len(docs), "corpus_sha256": sha(corpus_path),
        "openie_sha256": frozen_hash, "graph_sha256": sha(graph),
        "nodes": rag.graph.vcount(), "edges": rag.graph.ecount(),
        "model": "gpt-4o-mini", "embedding_model": "nvidia/NV-Embed-v2",
        "index_seconds": time.monotonic() - started, "runtime_gold_access": False,
    })
    print(json.dumps(json.loads(receipt.read_text())))


def query(out: Path, budget: int, retriever: str, gpu: int) -> None:
    idx = index_dir(out, budget); receipt = json.loads((idx / "index_manifest.json").read_text())
    if receipt["corpus_sha256"] != sha(condition(out, budget) / "corpus.json"):
        raise ValueError("budget query/index hash mismatch")
    questions = read_jsonl(out / "budget_runtime_inputs.jsonl")
    if len(questions) != 40 or any(set(x) & {"answer", "evidences", "supporting_facts", "gold"} for x in questions):
        raise ValueError("budget runtime input isolation failure")
    materials = json.loads((condition(out, budget) / "materials.json").read_text())
    material_ids = {x["document_id"] for x in materials}
    setup_environment(gpu); client = WaitingLedgerClient(out)
    module = importlib.import_module("src.hipporag.HippoRAG")
    cfg = config(idx, "2wiki"); cfg.force_index_from_scratch = False; cfg.save_openie = False
    with patch.object(module, "_get_llm_class", return_value=client): rag = module.HippoRAG(global_config=cfg)
    rag.embedding_model.embedding_config.encode_params["num_workers"] = 16; rag.prepare_retrieval_objects()
    result_dir = out / "budget_results" / f"B{budget}" / retriever
    failure_dir = out / "budget_failures" / f"B{budget}" / retriever
    completed = len(list(result_dir.glob("*.json"))) if result_dir.exists() else 0
    for row in questions:
        qid, question = row["qid"], row["question"]
        target, failure = result_dir / f"{qid}.json", failure_dir / f"{qid}.json"
        if target.exists(): continue
        if failure.exists(): continue
        client.qid = qid; client.condition = f"budget:B{budget}:{retriever}"
        try:
            client.stage = "budget_recognition" if retriever == "Graph" else "budget_reader"
            trace, mode = (native_graph_retrieval(rag, client, question) if retriever == "Graph"
                           else independent_dense_retrieval(rag, question))
            messages = reader_messages(rag, question, trace["docs"])
            client.stage = "budget_reader"
            raw, metadata, _ = client.infer(messages, model="gpt-4o-mini", temperature=0)
            if metadata.get("model_actual") != "gpt-4o-mini-2024-07-18":
                raise ValueError("READER_ACTUAL_MODEL_CONTRACT_VIOLATION:" + str(metadata.get("model_actual")))
            answer = raw.split("Answer:", 1)[1].strip() if "Answer:" in raw else raw.strip()
            atomic_json(target, {
                "status": "COMPLETED", "budget": budget, "retriever": retriever,
                "qid": qid, "question": question, "trace": trace,
                "answer": answer, "raw_response": raw, "metadata": metadata,
                "reader_request": client.last, "retrieval_mode": mode,
                "index_graph_sha256": receipt["graph_sha256"],
                "material_top5": [x for x in trace["doc_ids"][:5] if x in material_ids],
                "material_top10": [x for x in trace["doc_ids"][:10] if x in material_ids],
                "runtime_gold_access": False,
            }); completed += 1
        except BaseException as exc:
            atomic_json(failure, {"status": "TECHNICAL_FAILURE", "budget": budget, "retriever": retriever,
                "qid": qid, "error_type": type(exc).__name__, "reason": str(exc)[:800],
                "traceback": traceback.format_exc()[-4000:], "runtime_gold_access": False})
        atomic_json(out / "budget_execution_status.json", {
            "last_budget": budget, "last_retriever": retriever, "completed_current": completed,
            "expected_current": 40, "model": "gpt-4o-mini", "runtime_gold_access": False,
        })
        print(json.dumps({"budget": budget, "retriever": retriever, "completed": completed}), flush=True)
    client.close()


def main() -> None:
    p = argparse.ArgumentParser(); p.add_argument("--out", type=Path, required=True)
    p.add_argument("--phase", choices=("build", "query"), required=True)
    p.add_argument("--budget", type=int, choices=(0, 1, 2, 4, 8), required=True)
    p.add_argument("--retriever", choices=("Graph", "IndependentDense"), default="Graph")
    p.add_argument("--gpu", type=int, default=0)
    a = p.parse_args(); out = a.out.resolve()
    build(out, a.budget, a.gpu) if a.phase == "build" else query(out, a.budget, a.retriever, a.gpu)


if __name__ == "__main__": main()
