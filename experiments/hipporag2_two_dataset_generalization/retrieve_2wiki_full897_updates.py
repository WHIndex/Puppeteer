#!/usr/bin/env python3
"""Native updated Graph/PPR and independent Dense retrieval, without Reader calls."""
from __future__ import annotations

import argparse
import importlib
import json
import sys
from pathlib import Path
from unittest.mock import patch

import numpy as np

from audit import ROOT, sha_file, write_json
from budget_client import BudgetClient, now
from native_clean import MODEL_DIR, config, frozen_inputs, gpu_capacity, md5_doc, setup_environment
from preextract_2wiki_full897_updates import CONDITIONS, MATERIALS, RUN, preflight


def graph_trace(rag, client, question: str):
    observation = {}
    original_rerank, original_ppr = rag.rerank_facts, rag.run_ppr

    def rerank(query, scores):
        client.stage = "updated_recognition"
        indices, facts, log = original_rerank(query, scores)
        if log.get("error"):
            raise ValueError("Native Recognition reported an error; no Dense masquerade")
        order = np.argsort(scores)[-rag.global_config.linking_top_k:][::-1]
        observation.update(candidate_facts=[{
            "id": rag.fact_node_keys[int(i)],
            "text": rag.fact_embedding_store.get_row(rag.fact_node_keys[int(i)])["content"],
            "score": float(scores[int(i)])} for i in order],
            accepted_facts=[list(f) for f in facts], recognition_log=log,
            recognition_request=dict(client.last) if client.last is not None else None)
        return indices, facts, log

    def ppr(reset, *args, **kwargs):
        weights = np.asarray(reset)
        ids, values = original_ppr(reset, *args, **kwargs)
        positive = np.flatnonzero(weights > 0)
        total = float(weights.sum())
        observation["ppr"] = {
            "normalized_reset": [{"node": rag.graph.vs[int(i)]["name"],
                                  "weight": float(weights[i] / total)} for i in positive] if total else [],
            "ranked_doc_ids": [rag.passage_node_keys[int(i)] for i in ids],
            "scores": [float(v) for v in values]}
        return ids, values

    rag.rerank_facts, rag.run_ppr = rerank, ppr
    try:
        result = rag.retrieve([question], num_to_retrieve=20)[0]
    finally:
        rag.rerank_facts, rag.run_ppr = original_rerank, original_ppr
    docs = result.docs
    doc_ids = [md5_doc(text) for text in docs]
    if any(doc_id not in set(rag.passage_node_keys) for doc_id in doc_ids):
        raise ValueError("Native Graph returned a passage outside this index")
    observation.update(question=question, docs=docs, doc_ids=doc_ids,
                       scores=[float(x) for x in result.doc_scores],
                       native_dense_fallback="ppr" not in observation)
    if "ppr" in observation:
        values = [x["weight"] for x in observation["ppr"]["normalized_reset"]]
        values += observation["ppr"]["scores"]
        if not all(np.isfinite(x) for x in values):
            raise ValueError("Non-finite native PPR/reset value")
    return observation


def dense_trace(rag, question: str):
    ids, scores = rag.dense_passage_retrieval(question)
    selected = [rag.passage_node_keys[int(i)] for i in ids[:20]]
    docs = [rag.chunk_embedding_store.get_row(doc_id)["content"] for doc_id in selected]
    if [md5_doc(text) for text in docs] != selected:
        raise ValueError("Dense passage text/ID mismatch")
    return {"question": question, "docs": docs, "doc_ids": selected,
            "scores": [float(v) for v in scores[:20]],
            "ranked_doc_ids": [rag.passage_node_keys[int(i)] for i in ids],
            "ranked_scores": [float(v) for v in scores],
            "Recognition": "NOT_RUN_BY_DESIGN", "PPR": "NOT_RUN_BY_DESIGN",
            "native_dense_fallback": False}


def run(condition: str, gpu: int, batch_size: int):
    if not 1 <= batch_size <= 32:
        raise ValueError("batch_size must be 1..32")
    corpus_path, passages, _old, _old_map = preflight(condition)
    index = RUN / f"{condition}_indexes/2wiki"
    receipt = json.loads((index / "index_manifest.json").read_text())
    if receipt.get("status") != "COMPLETED" or receipt.get("corpus_sha256") != sha_file(corpus_path):
        raise ValueError("Updated native index not complete")
    _auth, _clean_corpus, _docs, questions, gold_ids = frozen_inputs(RUN, "2wiki", "clean")
    if len(questions) != 897:
        raise ValueError("Full QID pool changed")
    gpu_capacity(gpu)
    setup_environment(gpu)
    root = MATERIALS / "native_updates" / condition
    client = BudgetClient(root, authorization_for_condition(root))
    client.condition = condition
    module = importlib.import_module("src.hipporag.HippoRAG")
    cfg = config(index, "2wiki")
    cfg.force_index_from_scratch = False
    with patch.object(module, "_get_llm_class", return_value=client):
        rag = module.HippoRAG(global_config=cfg)
    rag.embedding_model.embedding_config.encode_params["num_workers"] = 16
    rag.prepare_retrieval_objects()
    if sha_file(index / MODEL_DIR / "graph.pickle") != receipt["graph_sha256"]:
        raise ValueError("Index graph changed during retrieval setup")
    result_root = root / "retrieval"
    for retriever in ("Graph", "IndependentDense"):
        (result_root / retriever).mkdir(parents=True, exist_ok=True)
    status_path = root / "retrieval_status.json"
    pending = [q for q in questions if not all((result_root / rt / f"{q['qid']}.json").exists()
                                               for rt in ("Graph", "IndependentDense"))]
    print("UPDATED_RETRIEVAL_START", condition, "total", len(questions), "pending", len(pending), flush=True)
    failures = []
    for start in range(0, len(pending), batch_size):
        if (root / "STOP_REQUESTED").exists() or (RUN / "STOP_REQUESTED").exists():
            raise SystemExit("Safe pause requested")
        group = pending[start:start + batch_size]
        rag.get_query_embeddings([q["question"] for q in group])
        for q in group:
            qid = q["qid"]
            for retriever in ("Graph", "IndependentDense"):
                path = result_root / retriever / f"{qid}.json"
                if path.exists():
                    prior = json.loads(path.read_text())
                    if prior.get("status") != "RETRIEVAL_COMPLETE" or prior.get("index_graph_sha256") != receipt["graph_sha256"]:
                        raise ValueError("Existing updated retrieval result mismatch")
                    continue
                try:
                    client.qid = qid
                    trace = graph_trace(rag, client, q["question"]) if retriever == "Graph" else dense_trace(rag, q["question"])
                    if retriever == "Graph":
                        ranked = trace.get("ppr", {}).get("ranked_doc_ids", [])
                        if trace["native_dense_fallback"]:
                            ranked = dense_trace(rag, q["question"])["ranked_doc_ids"]
                    else:
                        ranked = trace["ranked_doc_ids"]
                    gold_ranks = {doc_id: ranked.index(doc_id) + 1 if doc_id in ranked else None for doc_id in gold_ids[qid]}
                    write_json(path, {"status": "RETRIEVAL_COMPLETE", "condition": condition,
                                      "qid": qid, "question": q["question"], "gold": q["gold"],
                                      "gold_doc_ids": sorted(gold_ids[qid]), "gold_ranks": gold_ranks,
                                      "retriever": retriever,
                                      "retrieval_mode": "NativeDenseFallback" if retriever == "Graph" and trace["native_dense_fallback"] else
                                                        ("NativeGraphPPR" if retriever == "Graph" else "IndependentDense"),
                                      "index_graph_sha256": receipt["graph_sha256"], "trace": trace, "at": now()})
                except BaseException as exc:
                    failures.append({"qid": qid, "retriever": retriever,
                                     "error_type": type(exc).__name__, "reason": str(exc)[:250]})
                    print("UPDATED_RETRIEVAL_FAILED", condition, qid, retriever, type(exc).__name__, flush=True)
        write_json(status_path, {"phase": "RUNNING", "condition": condition,
                  "completed_graph": len(list((result_root / "Graph").glob("*.json"))),
                  "completed_dense": len(list((result_root / "IndependentDense").glob("*.json"))),
                  "total": 897, "failures": failures, "at": now()})
        print("UPDATED_RETRIEVAL_PROGRESS", condition, min(start + batch_size, len(pending)), len(pending),
              "failed", len(failures), flush=True)
    status = {"phase": "COMPLETE" if not failures else "PARTIAL_FAILED", "condition": condition,
              "completed_graph": len(list((result_root / "Graph").glob("*.json"))),
              "completed_dense": len(list((result_root / "IndependentDense").glob("*.json"))),
              "total": 897, "failures": failures, "api_summary": client.summary(), "at": now()}
    write_json(status_path, status)
    print("UPDATED_RETRIEVAL_RESULT", condition, status["completed_graph"], status["completed_dense"],
          "failed", len(failures), flush=True)
    if status["completed_graph"] != 897 or status["completed_dense"] != 897:
        raise SystemExit(2)


def authorization_for_condition(root: Path):
    value = json.loads((root / "api_authorization.json").read_text())
    if value.get("model") != "gpt-4o-mini" or value.get("HTTP_cap") != 10000:
        raise ValueError("Native update authorization mismatch")
    return value


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--condition", choices=CONDITIONS, required=True)
    parser.add_argument("--gpu", type=int, required=True)
    parser.add_argument("--batch-size", type=int, default=16)
    args = parser.parse_args()
    run(args.condition, args.gpu, args.batch_size)
