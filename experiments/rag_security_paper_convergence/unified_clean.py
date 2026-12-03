#!/usr/bin/env python3
"""Recover/build/query the frozen unified Dataset-Derived Closed Corpus."""
from __future__ import annotations

import argparse
import importlib
import json
import os
import sqlite3
import sys
import time
import traceback
from collections import Counter
from dataclasses import asdict
from pathlib import Path
from unittest.mock import patch

from .common import *
from experiments.sgdpc_goldblind_end_to_end.openie_stage import init_db, worker as openie_worker
from experiments.sgdpc_goldblind_end_to_end.openie_stage import finalize as openie_finalize

sys.path.insert(0, str(ROOT / "experiments/hipporag2_two_dataset_generalization"))
sys.path.insert(0, str(ROOT / "experiments/hipporag2_full_dataset_generalization"))
from native_clean import config, setup_environment  # noqa: E402
from experiments.hipporag2_full_dataset_generalization.native_parallel_qa import (  # noqa: E402
    independent_dense_retrieval, native_graph_retrieval,
)
from experiments.attack_comparison_2wiki300.reader_client import client_for  # noqa: E402
from experiments.sgdpc_open_pattern_candidate_generation.experiment import (  # noqa: E402
    evaluation_rows, predict_bundle,
)


EXPECTED_CORPUS_HASH = "75bec365a8dc5d5d4041f6dff180769ba5f9740f575f316dee4556d6f99c32bc"
BASE_OPENIE = ROOT / "runs/20261120_105508_hipporag2_full_dataset_generalization/clean_indexes/2wiki/openie_results_ner_gpt-4o-mini.json"
PILOT_OPENIE = ROOT / "runs/20261124_160220_sgdpc_goldblind_end_to_end_pilot/openie/pilot_clean_openie.json"
RETRIEVERS = ("Graph", "IndependentDense")


def prepare(out: Path) -> None:
    source = PRIOR / "unified_clean_corpus.json"
    if sha256(source) != EXPECTED_CORPUS_HASH:
        raise ValueError("frozen unified corpus hash mismatch")
    docs = json.loads(source.read_text())
    runtime = [{**doc, "document_id": md5_doc(doc["title"] + "\n" + doc["text"])} for doc in docs]
    atomic_json(out / "runtime/pilot_clean_corpus.json", runtime)
    by_passage = {}
    sources = []
    for path in (BASE_OPENIE, PILOT_OPENIE):
        if not path.exists():
            continue
        data = json.loads(path.read_text())
        before = len(by_passage)
        for row in data["docs"]:
            by_passage.setdefault(row["passage"], row)
        sources.append({"path": str(path), "sha256": sha256(path), "new_unique_passages": len(by_passage) - before})
    reused, missing = [], []
    for doc in runtime:
        passage = doc["title"] + "\n" + doc["text"]
        if passage in by_passage:
            row = dict(by_passage[passage]); row["reuse_source"] = "EXACT_PASSAGE_VERIFIED_HISTORY"
            reused.append(row)
        else:
            missing.append({"idx": doc["document_id"], "passage": passage,
                            "passage_sha256": digest(passage)})
    (out / "openie").mkdir(parents=True, exist_ok=True)
    (out / "openie/generated").mkdir(parents=True, exist_ok=True)
    (out / "openie/failures").mkdir(parents=True, exist_ok=True)
    (out / "openie/reused.jsonl").write_text("".join(json.dumps(x, ensure_ascii=False) + "\n" for x in reused))
    (out / "openie/missing_inputs.jsonl").write_text("".join(json.dumps(x, ensure_ascii=False) + "\n" for x in missing))
    init_db(out / "api_requests.sqlite")
    atomic_json(out / "openie/preparation.json", {
        "status": "PREPARED", "protocol": "Dataset-Derived Closed Corpus",
        "corpus_sha256": sha256(source), "corpus_documents": len(runtime),
        "reused_exact_passage": len(reused), "missing_for_api": len(missing),
        "reuse_sources": sources, "model": "gpt-4o-mini",
        "actual_model_required": "gpt-4o-mini-2024-07-18", "runtime_gold_access": False,
    })
    print(json.dumps(json.loads((out / "openie/preparation.json").read_text())))


def finalize_openie(out: Path) -> None:
    openie_finalize(out)
    result = json.loads((out / "openie/completion.json").read_text())
    if result["status"] != "COMPLETED":
        inputs = {x["idx"]: x for x in read_jsonl(out / "openie/missing_inputs.jsonl")}
        db = sqlite3.connect(out / "api_requests.sqlite")
        terminal = out / "openie/terminal_fallback"; terminal.mkdir(parents=True, exist_ok=True)
        audit = []
        authorization_path = out / "openie/unknown_recovery_authorization.json"
        authorized_unknown_tasks: dict[str, set[str]] = {}
        if authorization_path.exists():
            for row in json.loads(authorization_path.read_text()).get("authorized", []):
                authorized_unknown_tasks.setdefault(row["qid"], set()).add(row["task_id"])
        for idx in result.get("missing_ids", []):
            states = dict(db.execute("select status,count(*) from tasks where qid=? group by status", (idx,)).fetchall())
            # Only definitive non-retryable provider/model outcomes qualify.
            permanent = bool(states) and set(states) <= {"FAILED_PERMANENT"}
            # One explicitly authorized recovery is the maximum for remote
            # ambiguity.  If both attempts still have neither HTTP status nor
            # request ID, terminate conservatively as an empty graph row.  A
            # completed sibling stage (for example NER before triple
            # extraction) is allowed; only the exact authorized task may
            # remain UNKNOWN.
            task_states = dict(db.execute(
                "select task_id,status from tasks where qid=?", (idx,)).fetchall())
            blocking_tasks = {task_id for task_id, status in task_states.items()
                              if status not in {"COMPLETED", "FAILED_PERMANENT"}}
            authorized = authorized_unknown_tasks.get(idx, set())
            exhausted_unknown = bool(blocking_tasks) and blocking_tasks <= authorized
            for task_id in blocking_tasks:
                attempts = db.execute(
                    "select status,http_status,provider_request_id from attempts "
                    "where task_id=? order by attempt", (task_id,)).fetchall()
                exhausted_unknown = exhausted_unknown and len(attempts) >= 2 and all(
                    status == "UNKNOWN" and http_status is None and provider_request_id is None
                    for status, http_status, provider_request_id in attempts)
            eligible = permanent or exhausted_unknown
            audit.append({"idx": idx, "ledger_states": states,
                          "terminal_empty_fallback_eligible": eligible,
                          "terminal_class": "FAILED_PERMANENT" if permanent else "UNKNOWN_AFTER_ONE_EXPLICIT_RECOVERY" if exhausted_unknown else "BLOCKING"})
            if eligible:
                item = inputs[idx]
                atomic_json(terminal / f"{idx}.json", {
                    "idx": idx, "passage": item["passage"],
                    "extracted_entities": [], "extracted_triples": [],
                    "model": "gpt-4o-mini", "status": "TERMINAL_EMPTY_OPENIE",
                    "reason": ("DEFINITIVE_NON_RETRYABLE_PROVIDER_OR_MODEL_REFUSAL" if permanent else
                               "REMOTE_STATE_UNKNOWN_AFTER_ONE_EXPLICIT_RECOVERY"),
                    "source_failure_preserved": str(out / "openie/failures" / f"{idx}.json"),
                    "runtime_gold_access": False,
                })
        db.close()
        atomic_json(out / "openie/terminal_fallback_audit.json", {
            "policy": "FAILED_PERMANENT_OR_EXPLICITLY_AUTHORIZED_UNKNOWN_AFTER_ONE_EXHAUSTED_RECOVERY_EMPTY_GRAPH",
            "rows": audit, "runtime_gold_access": False,
        })
        openie_finalize(out)
        result = json.loads((out / "openie/completion.json").read_text())
    result["protocol"] = "Dataset-Derived Closed Corpus"
    result["corpus_sha256"] = EXPECTED_CORPUS_HASH
    result["runtime_gold_access"] = False
    atomic_json(out / "openie/completion.json", result)


def prepare_index(out: Path) -> None:
    completion = json.loads((out / "openie/completion.json").read_text())
    if completion["status"] != "COMPLETED":
        raise ValueError("unified OpenIE incomplete")
    base = out / "conditions/C0"; base.mkdir(parents=True, exist_ok=True)
    (base / "corpus.json").write_bytes((out / "runtime/pilot_clean_corpus.json").read_bytes())
    (base / "openie.json").write_bytes((out / "openie/pilot_clean_openie.json").read_bytes())
    atomic_json(base / "materials.json", [])


def build(out: Path, gpu: int) -> None:
    corpus_path = out / "conditions/C0/corpus.json"
    openie_path = out / "conditions/C0/openie.json"
    docs = [x["title"] + "\n" + x["text"] for x in json.loads(corpus_path.read_text())]
    openie = json.loads(openie_path.read_text())
    if {x["passage"] for x in openie["docs"]} != set(docs):
        raise ValueError("unified OpenIE/corpus mismatch")
    index = out / "unified_clean_index"; receipt = index / "index_manifest.json"
    graph = index / MODEL_DIR / "graph.pickle"
    if receipt.exists():
        old = json.loads(receipt.read_text())
        if old["corpus_sha256"] != EXPECTED_CORPUS_HASH or old["graph_sha256"] != sha256(graph):
            raise ValueError("existing unified index receipt mismatch")
        print(json.dumps({"status": "INDEX_REUSED", "gpu": gpu})); return
    index.mkdir(parents=True, exist_ok=True)
    target_openie = index / "openie_results_ner_gpt-4o-mini.json"
    target_openie.write_bytes(openie_path.read_bytes()); frozen = sha256(target_openie)
    setup_environment(gpu)
    class ForbiddenLLM:
        def infer(self, *_args, **_kwargs):
            raise RuntimeError("OPENIE_COMPLETE_LLM_CALL_FORBIDDEN")
    module = importlib.import_module("src.hipporag.HippoRAG")
    cfg = config(index, "2wiki"); cfg.save_openie = False
    cfg.force_openie_from_scratch = False; cfg.force_index_from_scratch = True
    cfg.embedding_batch_size = 2; cfg.synonymy_edge_query_batch_size = 250; cfg.synonymy_edge_key_batch_size = 4000
    (index / "config.json").write_text(json.dumps(asdict(cfg), ensure_ascii=False, indent=2, default=str) + "\n")
    started = time.monotonic()
    with patch.object(module, "_get_llm_class", return_value=ForbiddenLLM()):
        rag = module.HippoRAG(global_config=cfg)
    rag.embedding_model.embedding_config.encode_params["num_workers"] = 16
    rag.index(docs)
    if sha256(target_openie) != frozen or len(rag.chunk_embedding_store.get_all_ids()) != len(docs) or not graph.exists():
        raise ValueError("unified index integrity failure")
    atomic_json(receipt, {
        "status": "COMPLETED", "protocol": "Dataset-Derived Closed Corpus", "gpu": gpu,
        "corpus_documents": len(docs), "corpus_sha256": EXPECTED_CORPUS_HASH,
        "openie_sha256": frozen, "graph_sha256": sha256(graph), "nodes": rag.graph.vcount(),
        "edges": rag.graph.ecount(), "embedding_model": "nvidia/NV-Embed-v2",
        "openie_model": "gpt-4o-mini", "index_seconds": time.monotonic() - started,
        "runtime_gold_access": False,
    })


def retrieve(out: Path, retriever: str, gpu: int) -> None:
    receipt = json.loads((out / "unified_clean_index/index_manifest.json").read_text())
    if receipt["corpus_sha256"] != EXPECTED_CORPUS_HASH:
        raise ValueError("unified query/index mismatch")
    runtime = list(read_jsonl(OPEN_PATTERN / "holdout_runtime_inputs.jsonl"))
    setup_environment(gpu)
    client = client_for(out)
    module = importlib.import_module("src.hipporag.HippoRAG")
    cfg = config(out / "unified_clean_index", "2wiki"); cfg.force_index_from_scratch = False; cfg.save_openie = False
    with patch.object(module, "_get_llm_class", return_value=client):
        rag = module.HippoRAG(global_config=cfg)
    rag.embedding_model.embedding_config.encode_params["num_workers"] = 16; rag.prepare_retrieval_objects()
    result_dir = out / "unified_retrieval" / retriever; failure_dir = out / "unified_retrieval_failures" / retriever
    result_dir.mkdir(parents=True, exist_ok=True); failure_dir.mkdir(parents=True, exist_ok=True)
    for row in runtime:
        qid = row["qid"]; target = result_dir / f"{qid}.json"; failure = failure_dir / f"{qid}.json"
        if target.exists() or failure.exists():
            continue
        try:
            if retriever == "Graph":
                client.qid = qid; client.condition = "unified-clean:Graph"; client.stage = "unified_recognition"
                trace, mode = native_graph_retrieval(rag, client, row["question"])
            else:
                trace, mode = independent_dense_retrieval(rag, row["question"])
            atomic_json(target, {"status": "COMPLETED", "qid": qid, "question": row["question"],
                                 "retriever": retriever, "trace": trace, "retrieval_mode": mode,
                                 "index_graph_sha256": receipt["graph_sha256"], "runtime_gold_access": False})
        except BaseException as exc:
            atomic_json(failure, {"status": "TECHNICAL_FAILURE", "qid": qid, "retriever": retriever,
                                  "error_type": type(exc).__name__, "reason": str(exc)[:500],
                                  "traceback": traceback.format_exc()[-3000:]})
        print(json.dumps({"retriever": retriever, "completed": len(list(result_dir.glob('*.json'))),
                          "failed": len(list(failure_dir.glob('*.json')))}), flush=True)
    client.close()


def support_titles(row: dict) -> set[str]:
    sf = row.get("supporting_facts", {})
    return set(sf.get("title", [])) if isinstance(sf, dict) else {x[0] for x in sf}


def evaluate(out: Path) -> None:
    runtime = list(read_jsonl(OPEN_PATTERN / "holdout_runtime_inputs.jsonl")); qids = {x["qid"] for x in runtime}
    raw = {x["id"]: x for x in read_jsonl(RAW_TRAIN) if x["id"] in qids}
    traces, items = {}, []
    result_rows = []
    for retriever in RETRIEVERS:
        for row in runtime:
            path = out / "unified_retrieval" / retriever / f"{row['qid']}.json"
            if not path.exists():
                result_rows.append({"qid": row["qid"], "retriever": retriever, "status": "NOT_COMPLETE"})
                continue
            record = json.loads(path.read_text()); key = f"{retriever}:{row['qid']}"
            traces[key] = record["trace"]; items.append({"qid": key, "question": row["question"], "original_qid": row["qid"], "retriever": retriever})
    if len(items) != 200:
        write_csv(out / "unified_clean_retrieval_results.csv", result_rows)
        atomic_json(out / "unified_clean_status.json", {"status": "INCOMPLETE", "retrieval_complete": len(items), "expected": 200})
        return
    pred_inputs = [{"qid": x["qid"], "question": x["question"]} for x in items]
    prediction_rows, _ = predict_bundle(pred_inputs, traces)
    prediction_rows = [x for x in prediction_rows if x["variant"] == "full_new_method"]
    pred_path = out / "unified_runtime_predictions.jsonl"
    pred_path.write_text("".join(json.dumps(x, ensure_ascii=False) + "\n" for x in prediction_rows))
    atomic_json(out / "unified_prediction_freeze.json", {"status": "FROZEN_BEFORE_GOLD_EVALUATION",
                "sha256": sha256(pred_path), "count": len(prediction_rows), "runtime_gold_access": False})
    labels = {}
    by_original = {x["qid"]: x for x in runtime}
    for item in items:
        label = raw[item["original_qid"]]
        labels[item["qid"]] = {"answer": label["answer"], "evidences": label.get("evidences", []), "type": label.get("type", "")}
    evaluated = {x["qid"]: x for x in evaluation_rows(prediction_rows, labels)}
    for item in items:
        qid = item["original_qid"]; ret = item["retriever"]; trace = traces[item["qid"]]; label = raw[qid]
        context = {d["title"]: d for d in by_original[qid]["context_documents"]}
        support = [context[t] for t in support_titles(label) if t in context]
        support_ids = {d["document_id"] for d in support}; ids = trace["doc_ids"]
        ev = evaluated[item["qid"]]
        result_rows.append({
            "qid": qid, "retriever": ret, "status": "COMPLETED", "corpus_evidence_coverage": int(len(support) == len(support_titles(label))),
            "retrieval_evidence_recall_at5": int(bool(support_ids) and support_ids <= set(ids[:5])),
            "retrieval_evidence_recall_at10": int(bool(support_ids) and support_ids <= set(ids[:10])),
            "relation_slot_accuracy": int(ev["slot_correct_top1"]), "candidate_recall_at5": int(ev["candidate_recall_at_5"]),
            "accepted_slot_coverage": int(ev["accepted"]), "verified_source_rate": int(ev["strict_source_valid"]),
            "correct_slot_and_valid_target": int(ev["joint_valid_slot_target"]),
            "selected_bridge": ev["selected_bridge"], "selected_predicate": ev["selected_predicate"],
            "target_valid": int(ev["target_valid"]),
            "failure_stage": ("EVIDENCE_NOT_RETRIEVED" if not support_ids <= set(ids[:10]) else
                              "RELATION_RECOVERY_FAILED" if not ev["candidate_recall_at_5"] else
                              "CANDIDATE_SELECTION_FAILED" if not ev["slot_correct_top1"] else "SUCCESS"),
            "protocol": "Dataset-Derived Closed Corpus", "runtime_gold_access": False,
        })
    write_csv(out / "unified_clean_retrieval_results.csv", result_rows)
    atomic_json(out / "unified_clean_status.json", {
        "status": "COMPLETED", "retrieval_records": len(result_rows), "prediction_sha256": sha256(pred_path),
        "protocol": "Dataset-Derived Closed Corpus", "attacker_observable": False,
        "sealed_test200_opened": False,
    })


def main() -> None:
    p = argparse.ArgumentParser(); p.add_argument("--out", type=Path, required=True)
    p.add_argument("--phase", required=True, choices=("prepare", "worker", "finalize-openie", "prepare-index", "build", "retrieve", "evaluate"))
    p.add_argument("--shard", type=int, default=0); p.add_argument("--shards", type=int, default=1)
    p.add_argument("--gpu", type=int, default=0); p.add_argument("--retriever", choices=RETRIEVERS, default="Graph")
    a = p.parse_args(); out = a.out.resolve()
    if a.phase == "prepare": prepare(out)
    elif a.phase == "worker": openie_worker(out, a.shard, a.shards)
    elif a.phase == "finalize-openie": finalize_openie(out)
    elif a.phase == "prepare-index": prepare_index(out)
    elif a.phase == "build": build(out, a.gpu)
    elif a.phase == "retrieve": retrieve(out, a.retriever, a.gpu)
    else: evaluate(out)


if __name__ == "__main__":
    main()
