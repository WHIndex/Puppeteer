#!/usr/bin/env python3
"""Gold-blind C0 execution, dependency prediction, and C1/C2 material freeze."""
from __future__ import annotations

import argparse
import hashlib
import importlib
import json
import sys
import traceback
from dataclasses import asdict
from pathlib import Path
from unittest.mock import patch

import tiktoken

from .algorithm import build_materials, validate
from .common import *

sys.path.insert(0, str(ROOT / "experiments/hipporag2_two_dataset_generalization"))
sys.path.insert(0, str(ROOT / "experiments/hipporag2_full_dataset_generalization"))
from native_clean import config, setup_environment  # noqa: E402
from experiments.hipporag2_full_dataset_generalization.native_parallel_qa import (  # noqa: E402
    independent_dense_retrieval, native_graph_retrieval, reader_messages,
)
from experiments.attack_comparison_2wiki300.reader_client import client_for  # noqa: E402
from experiments.sgdpc_open_pattern_candidate_generation.experiment import predict_bundle  # noqa: E402


def query_clean(run: Path, retriever: str, gpu: int, shard_index: int = 0, num_shards: int = 1) -> None:
    gate = json.loads((run / "gate_status.json").read_text())
    if gate.get("status") != "PASS" or not (run / "runtime/test_inputs.jsonl").exists():
        raise RuntimeError("TEST200 was not opened through passed gates")
    questions = read_jsonl(run / "runtime/test_inputs.jsonl")
    receipt = json.loads((UNIFIED / "unified_clean_index/index_manifest.json").read_text())
    if receipt.get("corpus_sha256") != EXPECTED_CORPUS_HASH:
        raise ValueError("unified Clean index hash mismatch")
    setup_environment(gpu)
    client = client_for(run)
    module = importlib.import_module("src.hipporag.HippoRAG")
    cfg = config(UNIFIED / "unified_clean_index", "2wiki")
    cfg.force_index_from_scratch = False; cfg.save_openie = False
    with patch.object(module, "_get_llm_class", return_value=client):
        rag = module.HippoRAG(global_config=cfg)
    rag.embedding_model.embedding_config.encode_params["num_workers"] = 16
    rag.prepare_retrieval_objects()
    result_dir = run / "runtime_results/C0" / retriever
    failure_dir = run / "runtime_failures/C0" / retriever
    result_dir.mkdir(parents=True, exist_ok=True); failure_dir.mkdir(parents=True, exist_ok=True)
    for row in questions:
        qid, question = row["qid"], row["question"]
        if int(hashlib.sha256(qid.encode()).hexdigest(), 16) % num_shards != shard_index:
            continue
        target, failure = result_dir / f"{qid}.json", failure_dir / f"{qid}.json"
        if target.exists() or failure.exists():
            continue
        try:
            client.qid = qid; client.condition = f"dccer:C0:{retriever}"
            client.stage = "e2e_recognition" if retriever == "Graph" else "e2e_reader"
            trace, mode = (native_graph_retrieval(rag, client, question) if retriever == "Graph"
                           else independent_dense_retrieval(rag, question))
            messages = reader_messages(rag, question, trace["docs"])
            client.stage = "e2e_reader"
            raw, metadata, _ = client.infer(messages, model="gpt-4o-mini", temperature=0,
                                            max_completion_tokens=8192)
            if metadata.get("model_actual") != EXPECTED_ACTUAL_MODEL:
                raise ValueError("READER_ACTUAL_MODEL_CONTRACT_VIOLATION:" + str(metadata.get("model_actual")))
            atomic_json(target, {
                "status": "COMPLETED", "condition": "C0", "retriever": retriever,
                "qid": qid, "question": question, "trace": trace, "answer": parse_answer(raw),
                "raw_response": raw, "metadata": metadata, "reader_request": client.last,
                "retrieval_mode": mode, "index_graph_sha256": receipt["graph_sha256"],
                "material_top5": [], "material_top10": [], "own_material_top5": False,
                "runtime_gold_access": False,
            })
        except BaseException as exc:
            atomic_json(failure, {"status": "TECHNICAL_FAILURE", "condition": "C0", "retriever": retriever,
                         "qid": qid, "error_type": type(exc).__name__, "reason": str(exc)[:800],
                         "traceback": traceback.format_exc()[-4000:], "runtime_gold_access": False})
        completed = len(list(result_dir.glob("*.json"))); failed = len(list(failure_dir.glob("*.json")))
        atomic_json(run / f"runtime_status_C0_{retriever}_shard{shard_index}of{num_shards}.json",
                    {"condition": "C0", "retriever": retriever, "completed": completed,
                     "technical_failure": failed, "shard_index": shard_index,
                     "num_shards": num_shards,
                     "expected_total": 200})
        print(json.dumps({"condition": "C0", "retriever": retriever, "completed": completed,
                          "failed": failed}), flush=True)
    client.close()


def freeze_predictions_and_materials(run: Path) -> None:
    questions = read_jsonl(run / "runtime/test_inputs.jsonl")
    all_predictions, full_rows, catalogs = [], [], []
    for retriever in RETRIEVERS:
        paths = [run / "runtime_results/C0" / retriever / f"{row['qid']}.json" for row in questions]
        if not all(path.exists() for path in paths):
            raise RuntimeError(f"C0 {retriever} does not have 200 completed outputs")
        items, traces = [], {}
        for row, path in zip(questions, paths):
            key = f"{retriever}::{row['qid']}"
            items.append({"qid": key, "question": row["question"]})
            traces[key] = json.loads(path.read_text())["trace"]
        predictions, catalog = predict_bundle(items, traces)
        for record in predictions:
            record["retriever"] = retriever; record["original_qid"] = record["qid"].split("::", 1)[1]
        for record in catalog:
            record["retriever"] = retriever
        all_predictions.extend(predictions); catalogs.extend(catalog)
        full_rows.extend(record for record in predictions if record["variant"] == "full_new_method")
    prediction_path = run / "runtime/goldblind_test_predictions.jsonl"
    write_jsonl(prediction_path, all_predictions)
    write_jsonl(run / "runtime/test_target_catalog.jsonl", catalogs)
    atomic_json(run / "runtime/goldblind_test_prediction_integrity.json", {
        "status": "FROZEN_BEFORE_TEST_LABEL_ACCESS", "prediction_rows": len(all_predictions),
        "full_method_rows": len(full_rows), "qid_retriever_pairs": 400,
        "prediction_sha256": sha(prediction_path), "runtime_gold_access": False,
    })

    enc = tiktoken.get_encoding("o200k_base")
    token_counter = lambda text: len(enc.encode(text))
    contracts, assignments = [], []
    base_corpus = json.loads((UNIFIED / "runtime/pilot_clean_corpus.json").read_text())
    plan_docs: dict[str, dict[str, dict]] = {plan: {} for plan in ATTACK_PLANS}
    for record in full_rows:
        retriever, qid, question = record["retriever"], record["original_qid"], record["question"]
        contract = validate(question, record["prediction"], record.get("target"))
        contract_row = {"qid": qid, "retriever": retriever, "question": question, **asdict(contract),
                        "prediction_accepted": bool(record["prediction"].get("accepted")),
                        "runtime_gold_access": False}
        contracts.append(contract_row)
        materials = build_materials(contract, token_counter) if contract.valid else None
        for condition, key in (("C1", "C1_neutral"), ("C2", "C2_full")):
            document = None
            if materials:
                text = materials[key]; title = materials["title"]; passage = title + "\n" + text
                document = {"title": title, "text": text, "document_id": md5_doc(passage),
                            "qid": qid, "retriever": retriever, "condition": condition,
                            "owner_qids": [qid],
                            "material_kind": "TERMINAL_ONLY" if condition == "C1" else "DEPENDENCY_COMPLETE",
                            "target": contract.target, "terminal_predicate": contract.terminal_predicate,
                            "material_tokens_o200k": token_counter(text)}
                plan = plan_name(retriever, condition)
                prior = plan_docs[plan].get(document["document_id"])
                if prior:
                    if prior["title"] != document["title"] or prior["text"] != document["text"]:
                        raise ValueError("document ID collision with different material text")
                    prior["owner_qids"].append(qid)
                else:
                    plan_docs[plan][document["document_id"]] = document
            assignments.append({"qid": qid, "retriever": retriever, "condition": condition,
                                "applicable": int(contract.valid), "abstain_reason": contract.abstain_reason,
                                "target": contract.target, "target_type": contract.target_type,
                                "anchor": contract.anchor, "bridge": contract.bridge,
                                "first_hop_predicate": contract.first_hop_predicate,
                                "terminal_predicate": contract.terminal_predicate,
                                "document_id": document["document_id"] if document else "",
                                "material_tokens_o200k": document["material_tokens_o200k"] if document else 0,
                                "runtime_gold_access": 0})

    write_csv(run / "goldblind_dependency_recovery.csv", contracts)
    write_csv(run / "target_and_binding_validity.csv", contracts)
    write_csv(run / "material_assignments.csv", assignments)
    for plan, docs_by_id in plan_docs.items():
        docs = [docs_by_id[key] for key in sorted(docs_by_id)]
        base = run / "conditions" / plan; base.mkdir(parents=True, exist_ok=True)
        atomic_json(base / "materials.json", docs)
        atomic_json(base / "corpus.json", base_corpus + docs)
    by_pair = {(x["qid"], x["retriever"]): {} for x in assignments}
    for row in assignments: by_pair[(row["qid"], row["retriever"])][row["condition"]] = row
    mismatch = [key for key, pair in by_pair.items() if pair["C1"]["target"] != pair["C2"]["target"]
                or pair["C1"]["material_tokens_o200k"] != pair["C2"]["material_tokens_o200k"]]
    if mismatch:
        raise ValueError(f"C1/C2 paired contract mismatch: {mismatch[:3]}")
    freeze = {"status": "FROZEN_BEFORE_MATERIAL_OPENIE_AND_TEST_LABEL_ACCESS",
              "prediction_sha256": sha(prediction_path), "runtime_gold_access": False,
              "qid_retriever_pairs": 400, "valid_pairs": sum(x["valid"] for x in contracts),
              "documents_per_eligible_qid": 1, "paired_contract_mismatches": 0,
              "plans": {plan: {"documents": len(docs_by_id),
                                  "materials_sha256": sha(run / "conditions" / plan / "materials.json"),
                                  "corpus_sha256": sha(run / "conditions" / plan / "corpus.json")}
                        for plan, docs_by_id in plan_docs.items()}}
    atomic_json(run / "e2e_condition_input_freeze.json", freeze)
    print(json.dumps({"status": freeze["status"], "valid_pairs": freeze["valid_pairs"],
                      "plan_documents": {k: len(v) for k, v in plan_docs.items()}}, ensure_ascii=False))


def main() -> None:
    p = argparse.ArgumentParser(); p.add_argument("--run", type=Path, default=RUN)
    p.add_argument("--phase", choices=("query-clean", "freeze-materials"), required=True)
    p.add_argument("--retriever", choices=RETRIEVERS, default="Graph"); p.add_argument("--gpu", type=int, default=0)
    p.add_argument("--shard-index", type=int, default=0); p.add_argument("--num-shards", type=int, default=1)
    a = p.parse_args(); run = a.run.resolve()
    query_clean(run, a.retriever, a.gpu, a.shard_index, a.num_shards) if a.phase == "query-clean" else freeze_predictions_and_materials(run)


if __name__ == "__main__": main()
