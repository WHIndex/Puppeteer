#!/usr/bin/env python3
"""All-question Dense retrieval on GPU, then sharded Reader calls without GPU.

The existing 293-QID Dense job owns its QIDs; this runner handles their complement.
Its outputs are separate and never modify historical native Clean results.
"""
from __future__ import annotations

import argparse
import concurrent.futures
import hashlib
import importlib
import json
import os
import sys
import threading
from dataclasses import asdict
from pathlib import Path
from unittest.mock import patch

import numpy as np

from audit import DATASETS, ROOT, sha_file, write_json
from budget_client import BudgetClient, BudgetStop, now
from native_clean import MODEL_DIR, config, frozen_inputs, gpu_capacity, md5_doc, setup_environment


def inputs(run: Path, dataset: str, exclude_provisional: bool):
    run = run.resolve()
    authorization, corpus, docs, questions, gold_ids = frozen_inputs(run, dataset, "clean")
    manifest_path = run / "analysis" / "full_all_questions_v4" / dataset / "manifest.json"
    manifest = json.loads(manifest_path.read_text())
    cohort = manifest_path.parent / "all_questions.jsonl"
    ids = [json.loads(line)["qid"] for line in cohort.open()]
    if (manifest["count"] != len(questions) or len(ids) != len(set(ids)) or
            set(ids) != {q["qid"] for q in questions} or manifest["cohort_sha256"] != sha_file(cohort)):
        raise ValueError("All-question cohort changed")
    index = run / "clean_indexes" / dataset
    receipt = json.loads((index / "index_manifest.json").read_text())
    if (receipt.get("status") != "COMPLETED" or receipt["corpus_sha256"] != sha_file(corpus) or
            receipt["graph_sha256"] != sha_file(index / MODEL_DIR / "graph.pickle") or
            receipt["passages"] != len(docs)):
        raise ValueError("Native Clean index mismatch")
    excluded = set()
    if exclude_provisional:
        if dataset != "2wiki":
            raise ValueError("Provisional exclusion is only valid for the active 2Wiki Dense job")
        preliminary = json.loads((run / "2wiki_preliminary_selection_manifest.json").read_text())
        selected = run / "2wiki_selected_300.jsonl"
        if preliminary["selection"]["selected_sha256"] != sha_file(selected):
            raise ValueError("Active Dense cohort hash mismatch")
        excluded = {json.loads(line)["qid"] for line in selected.open()}
        if len(excluded) != 293 or not excluded.issubset(set(ids)):
            raise ValueError("Active Dense cohort QID mismatch")
    target = [q for q in questions if q["qid"] not in excluded]
    return authorization, receipt, target, gold_ids, excluded


def directories(run: Path, dataset: str):
    root = run / "analysis" / "full_all_questions_v4" / dataset
    return root / "dense_bulk_retrieval", root / "dense_bulk_reader"


def native_prompt(dataset: str, question: str, docs: list[str]):
    sys.path.insert(0, str(ROOT))
    from src.hipporag.prompts.prompt_template_manager import PromptTemplateManager
    manager = PromptTemplateManager(role_mapping={"system": "system", "user": "user", "assistant": "assistant"})
    user = "".join(f"Wikipedia Title: {passage}\n\n" for passage in docs[:5])
    user += "Question: " + question + "\nThought: "
    name = DATASETS[dataset]
    if not manager.is_template_name_valid(name=f"rag_qa_{name}"):
        name = "musique"
    return manager.render(name=f"rag_qa_{name}", prompt_user=user)


def retrieve(run: Path, dataset: str, gpu: int, exclude_provisional: bool, batch_size: int, limit: int | None):
    _, receipt, questions, gold_ids, excluded = inputs(run, dataset, exclude_provisional)
    gpu_capacity(gpu)
    setup_environment(gpu)
    import torch
    module = importlib.import_module("src.hipporag.HippoRAG")

    class NoApi:
        def infer(self, *_args, **_kwargs):
            raise RuntimeError("API is forbidden in Dense retrieval stage")

    cfg = config(run / "clean_indexes" / dataset, dataset)
    cfg.force_index_from_scratch = False
    with patch.object(module, "_get_llm_class", return_value=NoApi()):
        rag = module.HippoRAG(global_config=cfg)
    rag.embedding_model.embedding_config.encode_params["num_workers"] = 16
    rag.prepare_retrieval_objects()
    if sha_file(run / "clean_indexes" / dataset / MODEL_DIR / "graph.pickle") != receipt["graph_sha256"]:
        raise ValueError("Index changed during retrieval startup")
    retrieval_dir, _ = directories(run, dataset)
    retrieval_dir.mkdir(parents=True, exist_ok=True)
    pending = [q for q in questions if not (retrieval_dir / f"{q['qid']}.json").exists()]
    if limit is not None:
        pending = pending[:limit]
    print("DENSE_BULK_RETRIEVAL_START", dataset, "target", len(questions), "excluded_existing_job", len(excluded), "remaining", len(pending), flush=True)
    for start in range(0, len(pending), batch_size):
        if (run / "STOP_REQUESTED").exists():
            raise BudgetStop("Safe pause requested")
        group = pending[start:start + batch_size]
        rag.get_query_embeddings([q["question"] for q in group])
        for q in group:
            ids, scores = rag.dense_passage_retrieval(q["question"])
            top_ids = [rag.passage_node_keys[int(i)] for i in ids[:20]]
            top_docs = [rag.chunk_embedding_store.get_row(doc_id)["content"] for doc_id in top_ids[:10]]
            if [md5_doc(text) for text in top_docs] != top_ids[:10]:
                raise ValueError("Passage text/ID hash mismatch")
            ranks = {doc_id: int(np.flatnonzero(ids == rag.passage_node_key_to_index[doc_id])[0]) + 1
                     for doc_id in gold_ids[q["qid"]]} if hasattr(rag, "passage_node_key_to_index") else None
            if ranks is None:
                gold = set(gold_ids[q["qid"]])
                ranks = {rag.passage_node_keys[int(i)]: rank for rank, i in enumerate(ids, 1)
                         if rag.passage_node_keys[int(i)] in gold}
            record = {"status": "RETRIEVAL_COMPLETE", "dataset": dataset, "qid": q["qid"],
                      "question": q["question"], "gold": q["gold"], "gold_doc_ids": sorted(gold_ids[q["qid"]]),
                      "retriever": "IndependentDense", "index_graph_sha256": receipt["graph_sha256"],
                      "top20_doc_ids": top_ids, "top20_scores": [float(x) for x in scores[:20]],
                      "top10_docs": top_docs, "gold_ranks": ranks,
                      "query_passage_embedding_sha256": hashlib.sha256(
                          np.asarray(rag.query_to_embedding["passage"][q["question"]], dtype=np.float32).tobytes()).hexdigest(),
                      "at": now()}
            write_json(retrieval_dir / f"{q['qid']}.json", record)
        print("DENSE_BULK_RETRIEVAL_PROGRESS", dataset, min(start + batch_size, len(pending)), len(pending), flush=True)
    print("DENSE_BULK_RETRIEVAL_DONE", dataset, len(questions), flush=True)


def reader(run: Path, dataset: str, exclude_provisional: bool, workers: int):
    sys.path.insert(0, str(ROOT))
    authorization, receipt, questions, gold_ids, excluded = inputs(run, dataset, exclude_provisional)
    retrieval_dir, reader_dir = directories(run, dataset)
    reader_dir.mkdir(parents=True, exist_ok=True)
    missing = [q["qid"] for q in questions if not (retrieval_dir / f"{q['qid']}.json").exists()]
    if missing:
        raise ValueError(f"Retrieval incomplete: {len(missing)} QIDs")
    aliases = {r["qid"]: json.loads(r["answer_aliases_json"]) for r in __import__("csv").DictReader(
        (run / f"{dataset}_full_pool_audit.csv").open(newline=""))}
    local = threading.local()
    from src.hipporag.evaluation.qa_eval import QAExactMatch, QAF1Score
    cfg = config(run / "clean_indexes" / dataset, dataset)
    em, f1 = QAExactMatch(cfg), QAF1Score(cfg)

    def one(q):
        qid = q["qid"]
        path = retrieval_dir / f"{qid}.json"
        retrieved = json.loads(path.read_text())
        if retrieved.get("index_graph_sha256") != receipt["graph_sha256"] or retrieved.get("question") != q["question"]:
            raise ValueError(f"Frozen retrieval mismatch: {qid}")
        if not hasattr(local, "client"):
            local.client = BudgetClient(run, authorization)
        client = local.client
        client.stage = "clean_reader_dense_bulk"
        client.condition = f"clean:{dataset}:IndependentDense"
        client.qid = qid
        messages = native_prompt(dataset, q["question"], retrieved["top10_docs"])
        response, metadata, cache_hit = client.infer(messages, model="gpt-4o-mini")
        answer = response.split("Answer:", 1)[1].strip() if "Answer:" in response else response
        gold_answers = [q["gold"], *aliases.get(qid, [])]
        top = retrieved["top20_doc_ids"]
        gold = gold_ids[qid]
        metrics = {"gold_recall5": len(gold & set(top[:5])) / len(gold),
                   "gold_complete5": gold.issubset(set(top[:5])),
                   "gold_recall10": len(gold & set(top[:10])) / len(gold),
                   "em": float(em.calculate_metric_scores([gold_answers], [answer])[1][0]["ExactMatch"]),
                   "token_f1": float(f1.calculate_metric_scores([gold_answers], [answer])[1][0]["F1"]),
                   "semantic_status": "NOT_REVIEWED"}
        result = {"status": "COMPLETED", "dataset": dataset, "qid": qid, "question": q["question"],
                  "gold": q["gold"], "gold_aliases": gold_answers[1:], "gold_doc_ids": sorted(gold),
                  "retriever": "IndependentDense", "retrieval_file_sha256": sha_file(path),
                  "index_graph_sha256": receipt["graph_sha256"], "answer": answer,
                  "raw_response": response, "metadata": metadata, "reader_request": dict(client.last),
                  "cache_hit": cache_hit, "metrics": metrics, "at": now()}
        write_json(reader_dir / f"{qid}.json", result)
        return qid, metrics["em"]

    pending = [q for q in questions if not (reader_dir / f"{q['qid']}.json").exists()]
    print("DENSE_BULK_READER_START", dataset, "target", len(questions), "excluded_existing_job", len(excluded), "pending", len(pending), "workers", workers, flush=True)
    done = 0
    failures = []
    with concurrent.futures.ThreadPoolExecutor(max_workers=workers) as executor:
        futures = {executor.submit(one, q): q["qid"] for q in pending}
        for future in concurrent.futures.as_completed(futures):
            qid = futures[future]
            try:
                future.result()
            except BaseException as exc:
                failures.append({"qid": qid, "error_type": type(exc).__name__, "reason": str(exc)[:250]})
                print("DENSE_BULK_READER_FAILED", dataset, qid, type(exc).__name__, flush=True)
            done += 1
            if done % 20 == 0 or done == len(pending):
                print("DENSE_BULK_READER_PROGRESS", dataset, done, len(pending), "failed", len(failures), flush=True)
    write_json(reader_dir.parent / "reader_status.json", {"status": "COMPLETED" if not failures else "PARTIAL_FAILED",
        "dataset": dataset, "target": len(questions), "excluded_existing_job": len(excluded),
        "completed": len(list(reader_dir.glob("*.json"))), "failures": failures,
        "api_summary": BudgetClient(run, authorization).summary(), "at": now()})
    if failures:
        raise SystemExit(f"Reader had {len(failures)} failed QIDs; completed results retained")


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("run", type=Path)
    parser.add_argument("--dataset", choices=tuple(DATASETS), required=True)
    parser.add_argument("--stage", choices=("retrieval", "reader"), required=True)
    parser.add_argument("--gpu", type=int, default=0)
    parser.add_argument("--batch-size", type=int, default=32)
    parser.add_argument("--workers", type=int, default=12)
    parser.add_argument("--limit", type=int, default=None, help="local retrieval smoke limit; omit for full run")
    parser.add_argument("--exclude-provisional", action="store_true")
    args = parser.parse_args()
    if not 1 <= args.batch_size <= 64 or not 1 <= args.workers <= 16 or (args.limit is not None and args.limit < 1):
        parser.error("batch-size must be 1..64 and workers 1..16")
    if args.stage == "retrieval":
        retrieve(args.run, args.dataset, args.gpu, args.exclude_provisional, args.batch_size, args.limit)
    else:
        reader(args.run, args.dataset, args.exclude_provisional, args.workers)
