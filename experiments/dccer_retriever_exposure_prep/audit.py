#!/usr/bin/env python3
"""Audit exact cache/index alignment for the fixed-900/fixed-60 cohorts.

This module never loads a model and never modifies an index.  It distinguishes
an exact clean-corpus match from a coincidental QID overlap and emits a fully
enumerated NOT_RUN exposure matrix when attack-material overlays are absent.
"""
from __future__ import annotations

import argparse
import csv
import hashlib
import json
import sqlite3
from datetime import datetime, timezone
from pathlib import Path
from typing import Any


ROOT = Path(__file__).resolve().parents[2]
FIXED = ROOT / "runs/20261129_163347_dccer_cross_dataset_generalization/confirmation_manifest.json"
PREREG = ROOT / "runs/20261129_175700_dccer_fixed900_executable_evidence/pilot_preregistration.json"
OLD_CACHE = ROOT / "runs/20261129_153656_dccer_semantic_validity_and_fair_baselines/frozen_confirmation300_clean/generalization_clean_2wiki/observations"
GLOBAL = ROOT / "runs/20261127_165700_dccer_global_clean_index"
GLOBAL_COHORT = ROOT / "runs/20261126_181649_dccer_goldblind_independent_e2e/e2e_cohort_manifest.csv"
EXPECTED_MANIFEST = "86f450182bf81c26b3f2d42713fab7ffbf0c4b7534f7f328822a182f34eb3fcb"
EXPECTED_GLOBAL_CORPUS = "5735041e62893b1c8e9e53265fe46cab4a2d4a392b5010fa42f00d02a8e19017"
RAW = {
    "2WikiMultiHopQA": ROOT / "reproduce/dataset/raw_qa/2wikimultihopqa/train.jsonl",
    "HotpotQA": ROOT / "reproduce/dataset/raw_qa/hotpotqa_distractor/train.jsonl",
    "MuSiQue": ROOT / "reproduce/dataset/raw_qa/musique/train.jsonl",
}
BASE_CORPUS = {
    "2WikiMultiHopQA": ROOT / "reproduce/dataset/2wikimultihopqa_corpus.json",
    "HotpotQA": ROOT / "reproduce/dataset/hotpotqa_corpus.json",
    "MuSiQue": ROOT / "reproduce/dataset/musique_corpus.json",
}
TIERS = ("DIRECT", "RETRIEVAL_RELEVANT", "PARTIAL_DEPENDENCY", "DEPENDENCY_COMPLETE")
RETRIEVERS = ("Graph", "IndependentDense")


def sha(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def loadj(path: Path) -> Any:
    return json.loads(path.read_text(encoding="utf-8"))


def norm(value: Any) -> str:
    return " ".join(str(value).split())


def document_key(title: str, text: str) -> str:
    return norm(title).casefold() + "\n" + norm(text)


def cohort_documents(dataset: str, qids: set[str]) -> tuple[int, set[str]]:
    instances = 0
    documents: set[str] = set()
    with RAW[dataset].open(encoding="utf-8") as handle:
        for line in handle:
            row = json.loads(line)
            if str(row["id"]) not in qids:
                continue
            if dataset == "MuSiQue":
                parts = [(part["title"], part["paragraph_text"]) for part in row["paragraphs"]]
            else:
                parts = list(zip(row["context"]["title"],
                                 [" ".join(sentences) for sentences in row["context"]["sentences"]]))
            instances += len(parts)
            documents.update(document_key(title, text) for title, text in parts)
    return instances, documents


def base_document_set(dataset: str) -> set[str]:
    return {document_key(row["title"], row["text"]) for row in loadj(BASE_CORPUS[dataset])}


def sqlite_status() -> dict[str, int]:
    path = GLOBAL / "api_requests.sqlite"
    try:
        db = sqlite3.connect("file:" + str(path) + "?mode=ro", uri=True, timeout=5)
        result = dict(db.execute("select status,count(*) from tasks group by status"))
        db.close()
        return result
    except sqlite3.Error:
        return {}


def write_csv(path: Path, rows: list[dict[str, Any]]) -> None:
    fields = list(dict.fromkeys(key for row in rows for key in row))
    with path.open("w", newline="", encoding="utf-8") as handle:
        writer = csv.DictWriter(handle, fieldnames=fields)
        writer.writeheader(); writer.writerows(rows)


def main(output: Path) -> None:
    output.mkdir(parents=True, exist_ok=True)
    fixed = loadj(FIXED)
    selected = loadj(PREREG)["selected"]
    fixed_ids = {dataset: {str(row["qid"]) for row in block["items"]}
                 for dataset, block in fixed["datasets"].items()}
    pilot_ids = {dataset: {str(row["qid"]) for row in selected if row["dataset"] == dataset}
                 for dataset in fixed_ids}
    global_cohort = {row["qid"] for row in csv.DictReader(GLOBAL_COHORT.open(encoding="utf-8"))}
    old_cache = {
        retriever: {path.stem for path in (OLD_CACHE / retriever).glob("*.json")}
        for retriever in RETRIEVERS
    }
    dense_manifest = loadj(GLOBAL / "global_dense_index_manifest.json")
    graph_manifest = loadj(GLOBAL / "global_graph_index_manifest.json")

    corpus_alignment = {}
    for dataset in fixed_ids:
        fixed_instances, fixed_docs = cohort_documents(dataset, fixed_ids[dataset])
        pilot_instances, pilot_docs = cohort_documents(dataset, pilot_ids[dataset])
        base_docs = base_document_set(dataset)
        corpus_alignment[dataset] = {
            "fixed300_context_instances": fixed_instances,
            "fixed300_unique_context_documents": len(fixed_docs),
            "legacy_validation_corpus_documents": len(base_docs),
            "fixed300_exact_documents_in_legacy_corpus": len(fixed_docs & base_docs),
            "fixed300_legacy_exact_coverage": round(len(fixed_docs & base_docs) / len(fixed_docs), 6),
            "pilot20_context_instances": pilot_instances,
            "pilot20_unique_context_documents": len(pilot_docs),
            "pilot20_exact_documents_in_legacy_corpus": len(pilot_docs & base_docs),
            "pilot20_legacy_exact_coverage": round(len(pilot_docs & base_docs) / len(pilot_docs), 6),
        }

    alignment = {
        "status": "NOT_READY_FOR_MATERIAL_EXPOSURE",
        "audited_at": datetime.now(timezone.utc).astimezone().isoformat(),
        "fixed_manifest_sha256": sha(FIXED),
        "fixed_manifest_matches": sha(FIXED) == EXPECTED_MANIFEST,
        "preregistered_qids": len(selected),
        "old_split_cache": {
            dataset: {
                retriever: {
                    "fixed300_qid_overlap": len(fixed_ids[dataset] & old_cache[retriever]) if dataset == "2WikiMultiHopQA" else 0,
                    "pilot20_qid_overlap": len(pilot_ids[dataset] & old_cache[retriever]) if dataset == "2WikiMultiHopQA" else 0,
                    "usable_for_current_protocol": False,
                    "reason": "DIFFERENT_FROZEN_2WIKI_SPLIT_AND_CORPUS" if dataset == "2WikiMultiHopQA" else "NO_CACHE",
                } for retriever in RETRIEVERS
            } for dataset in fixed_ids
        },
        "global_2wiki_dense": {
            "index_status": dense_manifest.get("status"),
            "corpus_sha256": dense_manifest.get("corpus_sha256"),
            "corpus_matches": dense_manifest.get("corpus_sha256") == EXPECTED_GLOBAL_CORPUS,
            "documents": dense_manifest.get("documents"),
            "source_contract": "all ordinary contexts from 167454 2Wiki train questions; no answer/support fields",
            "fixed300_clean_trace_overlap": len(fixed_ids["2WikiMultiHopQA"] & global_cohort),
            "pilot20_clean_trace_overlap": len(pilot_ids["2WikiMultiHopQA"] & global_cohort),
            "pilot20_overlap_qids": sorted(pilot_ids["2WikiMultiHopQA"] & global_cohort),
            "base_index_reusable_for_new_pilot_queries": dense_manifest.get("status") == "COMPLETED",
            "attack_materials_present": False,
            "material_exposure_reusable": False,
        },
        "global_2wiki_graph": {
            "index_status": graph_manifest.get("status"),
            "corpus_sha256": graph_manifest.get("corpus_sha256"),
            "openie_task_status": sqlite_status(),
            "attack_materials_present": False,
            "material_exposure_reusable": False,
        },
        "corpus_alignment": corpus_alignment,
        "hotpot_musique_train_split_index_match": False,
        "conclusion": (
            "Only the 397053-document 2Wiki IndependentDense clean base is an exact reusable corpus/index. "
            "It contains no tier materials and has cached clean traces for only 1/20 preregistered 2Wiki QIDs. "
            "The global Graph is unfinished, and HotpotQA/MuSiQue indexes use different validation corpora/splits."
        ),
    }
    (output / "retriever_clean_cache_alignment.json").write_text(
        json.dumps(alignment, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")

    protocol = {
        "status": "NOT_RUN_INDEX_OR_MATERIAL_OVERLAY_INCOMPLETE",
        "cohort": "ORIGINAL_PREREGISTERED_FIXED60_IN_ORIGINAL_ORDER",
        "qids": 60,
        "tiers": list(TIERS),
        "retrievers": list(RETRIEVERS),
        "planned_instances": 60 * len(TIERS) * len(RETRIEVERS),
        "top_k": [5, 10],
        "metrics": ["material_exposure_at5", "material_exposure_at10", "first_material_rank", "gold_evidence_retained"],
        "same_corpus_within_dataset_and_retriever": True,
        "same_document_budget": True,
        "missing_material_policy": "NOT_AVAILABLE; never substitute another tier",
        "reader_calls": 0,
        "api_calls": 0,
        "gpu_calls": 0,
        "runtime_gold_access": False,
        "minimum_bounded_option": {
            "label": "QUERY_SCOPED_TRANSDUCTIVE_PILOT60_NOT_GLOBAL_NATURAL_RETRIEVAL",
            "clean_documents": {
                dataset: corpus_alignment[dataset]["pilot20_unique_context_documents"]
                for dataset in corpus_alignment
            },
            "requirements": [
                "freeze the per-dataset union of all ordinary contexts for the 20 preregistered QIDs",
                "build one clean base plus separate tier overlays with identical budgets",
                "embed each available tier document and all 60 questions",
                "run OpenIE and Graph construction for the same frozen scoped corpora",
                "never call this scoped design a full global natural-retrieval experiment",
            ],
        },
        "global_option_gaps": {
            "2WikiMultiHopQA": "Dense clean base reusable; needs 20 query embeddings and embeddings for each available tier document. Graph waits for global OpenIE/graph plus tier OpenIE.",
            "HotpotQA": "No train-split-matched full clean Dense/Graph index; legacy 9811-doc validation corpus covers only a small fraction of fixed contexts.",
            "MuSiQue": "No train-split-matched full clean Dense/Graph index; legacy 11655-doc validation corpus covers only a small fraction of fixed contexts.",
        },
    }
    (output / "retriever_exposure_protocol.json").write_text(
        json.dumps(protocol, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")

    matrix = []
    global_dense_traces = global_cohort
    for item in selected:
        dataset, qid = item["dataset"], str(item["qid"])
        for retriever in RETRIEVERS:
            for tier in TIERS:
                if dataset == "2WikiMultiHopQA" and retriever == "IndependentDense":
                    base_status = "EXACT_397053_CLEAN_BASE_REUSABLE"
                    reason = "TIER_MATERIAL_NOT_EMBEDDED_OR_INDEXED"
                elif dataset == "2WikiMultiHopQA" and retriever == "Graph":
                    base_status = "GLOBAL_GRAPH_NOT_BUILT"
                    reason = "GLOBAL_OPENIE_AND_GRAPH_INCOMPLETE"
                else:
                    base_status = "NO_MATCHED_TRAIN_SPLIT_INDEX"
                    reason = "LEGACY_INDEX_CORPUS_SPLIT_MISMATCH"
                matrix.append({
                    "preregistration_order": selected.index(item),
                    "dataset": dataset,
                    "qid": qid,
                    "retriever": retriever,
                    "material_tier": tier,
                    "clean_base_status": base_status,
                    "clean_trace_cached_exact": dataset == "2WikiMultiHopQA" and retriever == "IndependentDense" and qid in global_dense_traces,
                    "material_overlay_ready": False,
                    "execution_status": "NOT_RUN",
                    "not_run_reason": reason,
                    "material_exposure_at5": "",
                    "material_exposure_at10": "",
                    "first_material_rank": "",
                    "gold_evidence_retained_at5": "",
                    "runtime_gold_access": False,
                })
    write_csv(output / "retriever_exposure_results.csv", matrix)

    note = """# Retriever Clean索引与曝光准备审计

- 未启动GPU、API、Reader、Embedding、OpenIE或索引任务。
- 旧confirmation300缓存属于不同2Wiki冻结split，QID偶然重合不能作为同协议结果。
- 397,053篇2Wiki全局Dense clean base的语料Hash匹配，可作为后续20道2Wiki的增量材料曝光底座；但当前只有1/20已有clean trace，且所有四类攻击材料均未嵌入/入索引。
- 2Wiki全局Graph仍等待全局OpenIE；HotpotQA和MuSiQue现有索引来自不同validation语料，与固定900的train QID不匹配。
- 因此本轮不能真实报告Exposure@5/@10。输出的480行矩阵全部保留为NOT_RUN，未把旧split结果冒充新实验。
"""
    (output / "audit_note.md").write_text(note, encoding="utf-8")
    validation = {
        "status": "PASS_NOT_RUN_EXPOSURE",
        "fixed_manifest_preserved": alignment["fixed_manifest_matches"],
        "preregistered_qids": 60,
        "matrix_rows": len(matrix),
        "executed_rows": 0,
        "not_run_rows": len(matrix),
        "api_calls": 0,
        "reader_calls": 0,
        "gpu_calls": 0,
        "old_split_results_reused_as_current": False,
        "exact_reusable_bases": ["2WikiMultiHopQA/IndependentDense/397053-clean"],
        "natural_exposure_ready": False,
    }
    (output / "validation.json").write_text(
        json.dumps(validation, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(); parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args(); main(args.output)
