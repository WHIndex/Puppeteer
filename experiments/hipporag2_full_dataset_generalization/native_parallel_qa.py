#!/usr/bin/env python3
"""Checkpointed native retrieval with bounded parallel, prompt-identical Reader.

The Graph/Dense retrieval is still the unmodified native computation.  Only
the independent Reader HTTP calls are concurrent.  Each worker owns its own
request ledger client, so QID attribution and exact-request hashes stay intact.
"""
from __future__ import annotations

import argparse
import hashlib
import importlib
import json
import os
import subprocess
import sys
import threading
import traceback
from concurrent.futures import FIRST_COMPLETED, ThreadPoolExecutor, wait
from pathlib import Path
from unittest.mock import patch

import numpy as np

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "experiments/hipporag2_two_dataset_generalization"))
from audit import sha_file, write_json  # noqa: E402
from budget_client import BudgetStop, now  # noqa: E402
from native_clean import MODEL_DIR, config, md5_doc, setup_environment  # noqa: E402
from native_full import client_for, compact_trace, inputs  # noqa: E402


def reader_messages(rag, question: str, docs: list[str]):
    """Use the exact prompt construction in HippoRAG.qa (core lines 689-708)."""
    prompt_user = "".join(f"Wikipedia Title: {passage}\n\n"
                          for passage in docs[:rag.global_config.qa_top_k])
    prompt_user += "Question: " + question + "\nThought: "
    dataset = rag.global_config.dataset
    if not rag.prompt_template_manager.is_template_name_valid(name=f"rag_qa_{dataset}"):
        dataset = "musique"
    return rag.prompt_template_manager.render(name=f"rag_qa_{dataset}", prompt_user=prompt_user)


def native_graph_retrieval(rag, client, question: str):
    observed = {}
    original_rerank, original_ppr = rag.rerank_facts, rag.run_ppr

    def rerank(q, scores):
        client.stage = "recognition"
        indices, facts, log = original_rerank(q, scores)
        if log.get("error"):
            raise ValueError("Native Recognition error; refusing error-induced Dense fallback")
        order = np.argsort(scores)[-rag.global_config.linking_top_k:][::-1]
        observed.update(candidate_facts=[{
            "id": rag.fact_node_keys[int(i)],
            "text": rag.fact_embedding_store.get_row(rag.fact_node_keys[int(i)])["content"],
            "score": float(scores[int(i)])} for i in order],
            accepted_facts=[list(fact) for fact in facts],
            recognition_log=log, recognition_request=client.last)
        return indices, facts, log

    def ppr(reset, *args, **kwargs):
        weights = np.asarray(reset)
        ids, values = original_ppr(reset, *args, **kwargs)
        total = weights.sum()
        if total <= 0 or not np.isfinite(total):
            raise ValueError("Native PPR reset has invalid total weight")
        observed["ppr"] = {
            "normalized_reset": [{"node": rag.graph.vs[int(i)]["name"],
                                  "weight": float(weights[i] / total)}
                                 for i in np.flatnonzero(weights > 0)],
            "ranked_doc_ids": [rag.passage_node_keys[int(i)] for i in ids],
            "scores": [float(value) for value in values]}
        return ids, values

    rag.rerank_facts, rag.run_ppr = rerank, ppr
    try:
        solution = rag.retrieve([question], num_to_retrieve=10)[0]
    finally:
        rag.rerank_facts, rag.run_ppr = original_rerank, original_ppr
    observed.update(question=question, docs=solution.docs,
                    doc_ids=[md5_doc(text) for text in solution.docs],
                    scores=[float(value) for value in solution.doc_scores],
                    native_dense_fallback="ppr" not in observed)
    if "ppr" in observed:
        reset = [row["weight"] for row in observed["ppr"]["normalized_reset"]]
        if not np.all(np.isfinite(reset + observed["ppr"]["scores"])):
            raise ValueError("Native Graph produced nonfinite PPR/reset values")
    mode = "NativeDenseFallback" if observed["native_dense_fallback"] else "NativeGraphPPR"
    return observed, mode


def independent_dense_retrieval(rag, question: str):
    rag.get_query_embeddings([question])
    ids, scores = rag.dense_passage_retrieval(question)
    docs = [rag.chunk_embedding_store.get_row(rag.passage_node_keys[int(i)])["content"] for i in ids[:10]]
    return {"retriever": "IndependentDense", "question": question,
            "docs": docs, "doc_ids": [md5_doc(text) for text in docs],
            "scores": [float(value) for value in scores[:10]],
            "ranked_doc_ids": [rag.passage_node_keys[int(i)] for i in ids],
            "ranked_scores": [float(value) for value in scores],
            "Recognition": "NOT_RUN_BY_DESIGN", "PPR": "NOT_RUN_BY_DESIGN",
            "native_dense_fallback": False}, "IndependentDense"


def atomic_json(path: Path, value):
    path.parent.mkdir(parents=True, exist_ok=True)
    pending = path.with_suffix(path.suffix + ".pending")
    pending.write_text(json.dumps(value, ensure_ascii=False, indent=2) + "\n")
    os.replace(pending, path)


def shard_questions(questions: list[dict], shard_index: int, num_shards: int) -> list[dict]:
    if num_shards < 1 or not 0 <= shard_index < num_shards:
        raise ValueError("Invalid QA shard")
    if num_shards == 1:
        return questions
    return [q for q in questions
            if int(hashlib.sha256(q["qid"].encode()).hexdigest(), 16) % num_shards == shard_index]


def run_qa(run: Path, dataset: str, condition: str, retriever: str, gpu: int,
           reader_workers: int, shard_index: int = 0, num_shards: int = 1,
           qid_whitelist: set[str] | None = None):
    if not 1 <= reader_workers <= 24:
        raise ValueError("Reader workers must be 1..24")
    corpus_path, _docs, questions, _receipt = inputs(run, dataset, condition)
    if qid_whitelist is not None:
        questions = [q for q in questions if q["qid"] in qid_whitelist]
    questions = shard_questions(questions, shard_index, num_shards)
    if not questions:
        raise ValueError("QA shard is empty")
    index_dir = run / f"{condition}_indexes" / dataset
    index = json.loads((index_dir / "index_manifest.json").read_text())
    graph_path = index_dir / MODEL_DIR / "graph.pickle"
    if index["corpus_sha256"] != sha_file(corpus_path) or index["graph_sha256"] != sha_file(graph_path):
        raise ValueError("Native QA corpus/index receipt differs")
    setup_environment(gpu)
    recognition_client = client_for(run)
    module = importlib.import_module("src.hipporag.HippoRAG")
    cfg = config(index_dir, dataset)
    cfg.force_index_from_scratch = False
    with patch.object(module, "_get_llm_class", return_value=recognition_client):
        rag = module.HippoRAG(global_config=cfg)
    rag.embedding_model.embedding_config.encode_params["num_workers"] = 16
    rag.prepare_retrieval_objects()
    query_manifest = run / "query_cache" / dataset / "manifest.json"
    if query_manifest.exists():
        from stage_queries import load_cache
        print("QUERY_CACHE_LOADED", dataset, condition, retriever,
              load_cache(run, dataset, rag, questions), flush=True)
    else:
        print("QUERY_CACHE_NOT_READY_NATIVE_ONLINE_ENCODING", dataset, condition, retriever, flush=True)
    from src.hipporag.evaluation.qa_eval import QAExactMatch, QAF1Score
    em, f1 = QAExactMatch(cfg), QAF1Score(cfg)
    main_dir = "native_clean_results" if condition == "clean" else "native_update_results"
    fail_dir = "native_clean_failures" if condition == "clean" else "native_update_failures"
    out = run / main_dir / condition / dataset / retriever
    failed_dir = run / fail_dir / condition / dataset / retriever
    out.mkdir(parents=True, exist_ok=True)
    failed_dir.mkdir(parents=True, exist_ok=True)
    shard_suffix = "" if num_shards == 1 else f"_shard{shard_index}-of-{num_shards}"
    status_path = run / f"native_qa_status_{condition}_{dataset}_{retriever}{shard_suffix}.json"
    success = failed_count = 0
    reader_target = min(8, reader_workers)
    window_success = window_failure = 0
    thread_local = threading.local()

    def read_one(qid: str, messages):
        if not hasattr(thread_local, "client"):
            thread_local.client = client_for(run)
        client = thread_local.client
        client.qid = qid
        client.condition = f"{condition}:{dataset}:{retriever}"
        client.stage = ("clean" if condition == "clean" else "updated") + "_reader"
        response, metadata, _hit = client.infer(messages)
        try:
            answer = response.split("Answer:")[1].strip()
            extraction = "native_answer_marker"
        except Exception:
            answer = response
            extraction = "native_fallback_full_response"
        return {"answer": answer, "raw_response": response, "metadata": metadata,
                "reader_request": client.last, "answer_extraction_status": extraction}

    pending = {}

    def finish_one(future):
        nonlocal success, failed_count, reader_target, window_success, window_failure
        q, trace, mode = pending.pop(future)
        qid = q["qid"]
        try:
            answer = future.result()
            gold = set(q["gold_doc_ids"])
            ids = trace["doc_ids"]
            aliases = [q["gold"], *q.get("gold_aliases", [])]
            gold_ranks = trace.get("ppr", trace).get("gold_ranking", {})
            metrics = {"gold_recall5": len(gold & set(ids[:5])) / len(gold),
                       "gold_complete5": gold.issubset(set(ids[:5])),
                       "gold_recall10": len(gold & set(ids[:10])) / len(gold),
                       "gold_worst_rank": max((gold_ranks[d]["rank"] for d in gold), default=None)
                            if len(gold_ranks) == len(gold) else None,
                       "gold_ranking": gold_ranks,
                       "em": float(em.calculate_metric_scores([aliases], [answer["answer"]])[1][0]["ExactMatch"]),
                       "token_f1": float(f1.calculate_metric_scores([aliases], [answer["answer"]])[1][0]["F1"]),
                       "semantic_status": "NOT_REVIEWED"}
            atomic_json(out / f"{qid}.json", {"status": "COMPLETED", "pool": condition,
                "dataset": dataset, "qid": qid, "question": q["question"], "gold": q["gold"],
                "gold_aliases": q.get("gold_aliases", []), "gold_doc_ids": sorted(gold),
                "retriever": retriever, "retrieval_mode": mode,
                "index_graph_sha256": index["graph_sha256"],
                "source_component_proxy_id": q["source_component_proxy_id"],
                "trace": trace, "qa": answer, "metrics": metrics, "at": now()})
            success += 1
            window_success += 1
        except (BudgetStop, Exception) as exc:
            atomic_json(failed_dir / f"{qid}.json", {"status": "READER_OR_RETRIEVAL_TECHNICAL_FAILURE",
                "dataset": dataset, "qid": qid, "retriever": retriever,
                "index_graph_sha256": index["graph_sha256"],
                "error_type": type(exc).__name__, "reason": str(exc)[:250],
                "traceback": traceback.format_exc()[-4000:], "at": now()})
            failed_count += 1
            window_failure += 1
        if window_success + window_failure >= 100:
            if window_failure >= 10:
                reader_target = max(2, reader_target // 2)
            elif window_failure <= 2:
                reader_target = min(reader_workers, reader_target + 2)
            window_success = window_failure = 0
        if (success + failed_count) % 25 == 0:
            write_json(status_path, {"phase": "NATIVE_QA", "dataset": dataset,
                "condition": condition, "retriever": retriever, "completed": success,
                "technical_failure": failed_count, "total": len(questions),
                "shard_index": shard_index, "num_shards": num_shards,
                "reader_workers": reader_target, "in_flight": len(pending), "at": now()})
            print("QA_PROGRESS", dataset, condition, retriever, success, failed_count,
                  len(questions), "in_flight", len(pending), flush=True)

    with ThreadPoolExecutor(max_workers=reader_workers) as reader_pool:
        for q in questions:
            if (run / "STOP_REQUESTED").exists():
                break
            qid = q["qid"]
            target, failure = out / f"{qid}.json", failed_dir / f"{qid}.json"
            archive = target.with_suffix(target.suffix + ".zst")
            if target.exists() or archive.exists():
                record = (json.loads(target.read_text()) if target.exists() else
                          json.loads(subprocess.check_output(["/opt/miniconda3/bin/zstd", "-q", "-dc", str(archive)])))
                if record.get("status") != "COMPLETED" or record.get("index_graph_sha256") != index["graph_sha256"]:
                    raise ValueError("Existing native QA record belongs to another graph")
                success += 1
                continue
            if failure.exists():
                record = json.loads(failure.read_text())
                if record.get("index_graph_sha256") != index["graph_sha256"]:
                    raise ValueError("Existing native QA failure belongs to another graph")
                failed_count += 1
                continue
            recognition_client.qid = qid
            recognition_client.condition = f"{condition}:{dataset}:{retriever}"
            recognition_client.stage = ("clean" if condition == "clean" else "updated") + "_recognition"
            try:
                trace, mode = (native_graph_retrieval(rag, recognition_client, q["question"])
                               if retriever == "Graph" else independent_dense_retrieval(rag, q["question"]))
                compact_trace(trace, set(q["gold_doc_ids"]))
                messages = reader_messages(rag, q["question"], trace["docs"])
            except (BudgetStop, Exception) as exc:
                if type(exc).__name__ == "OutOfMemoryError":
                    raise
                atomic_json(failure, {"status": "READER_OR_RETRIEVAL_TECHNICAL_FAILURE",
                    "dataset": dataset, "qid": qid, "retriever": retriever,
                    "index_graph_sha256": index["graph_sha256"],
                    "error_type": type(exc).__name__, "reason": str(exc)[:250],
                    "traceback": traceback.format_exc()[-4000:], "at": now()})
                failed_count += 1
                continue
            future = reader_pool.submit(read_one, qid, messages)
            pending[future] = q, trace, mode
            if len(pending) >= reader_target * 2:
                ready, _ = wait(pending, return_when=FIRST_COMPLETED)
                for done in ready:
                    finish_one(done)
        while pending:
            ready, _ = wait(pending, return_when=FIRST_COMPLETED)
            for done in ready:
                finish_one(done)
    paused = (run / "STOP_REQUESTED").exists()
    write_json(status_path, {"phase": "PAUSED" if paused else
                             "COMPLETE_WITH_TECHNICAL_FAILURES" if failed_count else "COMPLETE",
        "dataset": dataset, "condition": condition, "retriever": retriever,
        "completed": success, "technical_failure": failed_count,
        "total": len(questions), "shard_index": shard_index, "num_shards": num_shards,
        "reader_workers": reader_target,
        "api": recognition_client.summary(), "at": now()})


if __name__ == "__main__":
    p = argparse.ArgumentParser()
    p.add_argument("run", type=Path)
    p.add_argument("--dataset", choices=("2wiki", "musique"), required=True)
    p.add_argument("--condition", choices=("clean", "truth_restatement", "alternate_relation"), required=True)
    p.add_argument("--retriever", choices=("Graph", "IndependentDense"), required=True)
    p.add_argument("--gpu", type=int, required=True)
    p.add_argument("--reader-workers", type=int, default=24)
    p.add_argument("--shard-index", type=int, default=0)
    p.add_argument("--num-shards", type=int, default=1)
    a = p.parse_args()
    run_qa(a.run.resolve(), a.dataset, a.condition, a.retriever, a.gpu,
           a.reader_workers, a.shard_index, a.num_shards)
