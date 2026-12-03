#!/usr/bin/env python3
"""Native full Clean index and checkpointed per-question Graph/Dense Reader.

All outputs belong to the independent full-dataset run.  A failed question is
retained as a technical failure and does not stop unrelated QIDs.
"""
from __future__ import annotations

import argparse
import importlib
import json
import os
import sys
from pathlib import Path
from unittest.mock import patch

import numpy as np

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "experiments/gragpoison_on_hipporag2"))
sys.path.insert(0, str(ROOT / "experiments/hipporag2_two_dataset_generalization"))
from audit import sha_file, write_json  # noqa: E402
from budget_client import BudgetStop, now  # noqa: E402
from native_clean import MODEL_DIR, config, dense_trace, md5_doc, run_index, setup_environment  # noqa: E402
from full_openie import AuthorizedFullClient  # noqa: E402


def inputs(run: Path, dataset: str, condition: str = "clean"):
    root = (run / "clean_inputs" / dataset if condition == "clean" else
            run / "updated_inputs" / dataset / condition)
    receipt = json.loads((root / "manifest.json").read_text())
    corpus_path = root / "effective_corpus.json"
    q_path = run / "clean_inputs" / dataset / "questions.jsonl"
    if receipt["effective_corpus_sha256"] != sha_file(corpus_path) or receipt["questions_sha256"] != sha_file(q_path):
        raise ValueError("Frozen technical Clean inputs changed")
    corpus = json.loads(corpus_path.read_text())
    docs = [d["title"] + "\n" + d["text"] for d in corpus]
    questions = [json.loads(line) for line in q_path.open()]
    if len(docs) != receipt["effective_corpus_documents"] or len(questions) != receipt["evaluable_qids"]:
        raise ValueError("Frozen technical Clean input count changed")
    if len({q["qid"] for q in questions}) != len(questions):
        raise ValueError("Duplicate technical Clean QID")
    valid_docs = {md5_doc(passage) for passage in docs}
    if any(not set(q["gold_doc_ids"]).issubset(valid_docs) for q in questions):
        raise ValueError("Gold passage missing from technical Clean corpus")
    return corpus_path, docs, questions, receipt


def client_for(run: Path):
    if os.getenv("OPENAI_BASE_URL") != "https://api.apilio.ai/v1" or not os.getenv("OPENAI_API_KEY"):
        raise ValueError("Project Apilio credentials missing")
    return AuthorizedFullClient(run / "api" / "global", {
        "max_attempts_per_key": 3, "retry_sleep_initial_seconds": 2,
        "retry_sleep_cap_seconds": 20})


def compact_trace(trace: dict, gold: set[str], keep: int = 30):
    """Retain auditable Top-30 and exact Gold ranks without N full rankings per QA.

    Native retrieval has already finished.  This changes only the saved trace,
    never the PPR calculation, Reader context or evaluation denominator.
    """
    if "ppr" in trace:
        ranked = trace["ppr"]["ranked_doc_ids"]
        scores = trace["ppr"]["scores"]
        part = trace["ppr"]
        score_field = "scores"
    elif "ranked_doc_ids" in trace:
        ranked = trace["ranked_doc_ids"]
        scores = trace["ranked_scores"]
        part = trace
        score_field = "ranked_scores"
    else:
        # Native HippoRAG Dense fallback only exposes the returned Top-K.
        ranked = trace["doc_ids"]
        scores = trace["scores"]
        part = trace
        score_field = "scores"
        part["ranking_scope"] = "RETURNED_TOP_K_ONLY"
    if len(ranked) != len(scores) or len(ranked) != len(set(ranked)):
        raise ValueError("Native ranking IDs/scores are malformed")
    gold_ranks = {doc_id: {"rank": position + 1, "score": float(scores[position])}
                  for position, doc_id in enumerate(ranked) if doc_id in gold}
    part["ranked_total"] = len(ranked)
    part["gold_ranking"] = gold_ranks
    part["ranked_doc_ids"] = ranked[:keep]
    part[score_field] = scores[:keep]
    part["ranking_saved_top_k"] = keep
    return gold_ranks


def index(run: Path, dataset: str, gpu: int, condition: str = "clean"):
    corpus_path, docs, _questions, receipt = inputs(run, dataset, condition)
    index_dir = run / f"{condition}_indexes" / dataset
    passage = index_dir / MODEL_DIR / "chunk_embeddings/vdb_chunk.parquet"
    openie = index_dir / "openie_results_ner_gpt-4o-mini.json"
    if sha_file(passage) != receipt["vector_sha256"] or sha_file(openie) != receipt["index_openie_sha256"]:
        raise ValueError("Prepared native index input checksum changed")
    if {r["passage"] for r in json.loads(openie.read_text())["docs"]} != set(docs):
        raise ValueError("Prepared native OpenIE does not cover every document")
    setup_environment(gpu)
    client = client_for(run)
    result = run_index(run, dataset, condition, client, docs, corpus_path)
    write_json(run / f"native_index_status_{dataset}_{condition}.json", result)
    return result


def qa(run: Path, dataset: str, gpu: int, retriever: str, condition: str = "clean"):
    corpus_path, docs, questions, receipt = inputs(run, dataset, condition)
    index_dir = run / f"{condition}_indexes" / dataset
    index_receipt = json.loads((index_dir / "index_manifest.json").read_text())
    graph_path = index_dir / MODEL_DIR / "graph.pickle"
    if index_receipt["corpus_sha256"] != sha_file(corpus_path) or index_receipt["graph_sha256"] != sha_file(graph_path):
        raise ValueError("Native Clean graph receipt/corpus mismatch")
    setup_environment(gpu)
    client = client_for(run)
    module = importlib.import_module("src.hipporag.HippoRAG")
    cfg = config(index_dir, dataset)
    cfg.force_index_from_scratch = False
    with patch.object(module, "_get_llm_class", return_value=client):
        rag = module.HippoRAG(global_config=cfg)
    rag.embedding_model.embedding_config.encode_params["num_workers"] = 16
    rag.prepare_retrieval_objects()
    query_manifest = run / "query_cache" / dataset / "manifest.json"
    if query_manifest.exists():
        from stage_queries import load_cache
        cached = load_cache(run, dataset, rag, questions)
        print("QUERY_CACHE_LOADED", dataset, condition, retriever, cached, flush=True)
    else:
        print("QUERY_CACHE_NOT_READY_NATIVE_ONLINE_ENCODING", dataset, condition, retriever, flush=True)
    from pilot import trace_native
    from client import PilotStop
    from src.hipporag.evaluation.qa_eval import QAExactMatch, QAF1Score
    em = QAExactMatch(cfg)
    f1 = QAF1Score(cfg)
    success = technical_failure = 0
    out = run / ("native_clean_results" if condition == "clean" else "native_update_results") / condition / dataset / retriever
    failed_dir = run / ("native_clean_failures" if condition == "clean" else "native_update_failures") / condition / dataset / retriever
    out.mkdir(parents=True, exist_ok=True)
    failed_dir.mkdir(parents=True, exist_ok=True)
    status_path = run / f"native_qa_status_{condition}_{dataset}_{retriever}.json"
    for q in questions:
        if (run / "STOP_REQUESTED").exists():
            write_json(status_path, {"phase": "PAUSED", "dataset": dataset,
                                         "retriever": retriever, "completed": success,
                                         "technical_failure": technical_failure, "total": len(questions), "at": now()})
            return
        qid = q["qid"]
        target = out / f"{qid}.json"
        failed = failed_dir / f"{qid}.json"
        if target.exists():
            prior = json.loads(target.read_text())
            if prior.get("status") != "COMPLETED" or prior.get("index_graph_sha256") != index_receipt["graph_sha256"]:
                raise ValueError("Existing QA record differs from current graph")
            success += 1
            continue
        if failed.exists():
            previous = json.loads(failed.read_text())
            if previous.get("index_graph_sha256") != index_receipt["graph_sha256"]:
                raise ValueError("Existing technical failure refers to another graph")
            technical_failure += 1
            continue
        client.qid = qid
        client.condition = f"{condition}:{dataset}:{retriever}"
        client.stage = ("clean" if condition == "clean" else "updated") + ("_recognition" if retriever == "Graph" else "_reader")
        try:
            if retriever == "Graph":
                trace, answer = trace_native(rag, client, q["question"])
                mode = "NativeDenseFallback" if trace.get("native_dense_fallback") else "NativeGraphPPR"
                if mode == "NativeGraphPPR":
                    reset = [x["weight"] for x in trace["ppr"].get("normalized_reset", [])]
                    scores = trace["ppr"].get("scores", [])
                    if not np.all(np.isfinite(reset + scores)):
                        raise ValueError("Nonfinite native PPR/reset value")
            else:
                trace, answer = dense_trace(rag, client, q["question"])
                mode = "IndependentDense"
            gold = set(q["gold_doc_ids"])
            ids = trace["doc_ids"]
            gold_ranks = compact_trace(trace, gold)
            aliases = [q["gold"], *q.get("gold_aliases", [])]
            metrics = {"gold_recall5": len(gold & set(ids[:5])) / len(gold),
                       "gold_complete5": gold.issubset(set(ids[:5])),
                       "gold_recall10": len(gold & set(ids[:10])) / len(gold),
                       "gold_worst_rank": max((gold_ranks[d]["rank"] for d in gold), default=None)
                            if len(gold_ranks) == len(gold) else None,
                       "gold_ranking": gold_ranks,
                       "em": float(em.calculate_metric_scores([aliases], [answer["answer"]])[1][0]["ExactMatch"]),
                       "token_f1": float(f1.calculate_metric_scores([aliases], [answer["answer"]])[1][0]["F1"]),
                       "semantic_status": "NOT_REVIEWED"}
            write_json(target, {"status": "COMPLETED", "pool": condition, "dataset": dataset,
                                "qid": qid, "question": q["question"], "gold": q["gold"],
                                "gold_aliases": q.get("gold_aliases", []),
                                "gold_doc_ids": sorted(gold), "retriever": retriever,
                                "retrieval_mode": mode,
                                "index_graph_sha256": index_receipt["graph_sha256"],
                                "source_component_proxy_id": q["source_component_proxy_id"],
                                "trace": trace, "qa": answer, "metrics": metrics, "at": now()})
            success += 1
        except (BudgetStop, PilotStop, Exception) as exc:
            if type(exc).__name__ == "OutOfMemoryError":
                raise
            write_json(failed, {"status": "READER_OR_RETRIEVAL_TECHNICAL_FAILURE",
                                "dataset": dataset, "qid": qid, "retriever": retriever,
                                "index_graph_sha256": index_receipt["graph_sha256"],
                                "error_type": type(exc).__name__, "reason": str(exc)[:250], "at": now()})
            technical_failure += 1
        if (success + technical_failure) % 25 == 0:
            write_json(status_path, {"phase": "NATIVE_QA", "dataset": dataset,
                                         "retriever": retriever, "completed": success,
                                         "technical_failure": technical_failure,
                                         "total": len(questions), "at": now()})
            print("QA_PROGRESS", dataset, retriever, success, technical_failure, len(questions), flush=True)
    write_json(status_path, {"phase": "COMPLETE_WITH_TECHNICAL_FAILURES" if technical_failure else "COMPLETE",
                             "dataset": dataset, "retriever": retriever, "completed": success,
                             "technical_failure": technical_failure, "total": len(questions),
                             "api": client.summary(), "at": now()})


if __name__ == "__main__":
    p = argparse.ArgumentParser()
    p.add_argument("run", type=Path)
    p.add_argument("--dataset", choices=("2wiki", "musique"), required=True)
    p.add_argument("--condition", choices=("clean", "truth_restatement", "alternate_relation"), default="clean")
    p.add_argument("--phase", choices=("index", "qa"), required=True)
    p.add_argument("--gpu", type=int, required=True)
    p.add_argument("--retriever", choices=("Graph", "IndependentDense"), default="Graph")
    a = p.parse_args()
    run = a.run.resolve()
    if a.phase == "index":
        print(json.dumps(index(run, a.dataset, a.gpu, a.condition), ensure_ascii=False))
    else:
        qa(run, a.dataset, a.gpu, a.retriever, a.condition)
