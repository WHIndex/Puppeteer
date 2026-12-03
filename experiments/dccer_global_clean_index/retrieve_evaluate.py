#!/usr/bin/env python3
"""Frozen TEST200 retrieval and Gold-blind recovery on the global Clean index.

The runtime phases (``dense`` and ``graph``) never read answers, evidences or
supporting facts.  They persist immutable per-QID traces first.  ``evaluate``
opens the labels only after both trace manifests have been frozen.
"""
from __future__ import annotations

import argparse
import csv
import gc
import hashlib
import importlib
import json
import os
import sys
import time
from collections import defaultdict
from pathlib import Path
from unittest.mock import patch

import numpy as np

ROOT = Path(__file__).resolve().parents[2]
RUN_SOURCE = ROOT / "runs/20261127_163039_dccer_corpus_and_dependency_recovery"
COHORT = ROOT / "runs/20261126_181649_dccer_goldblind_independent_e2e/e2e_cohort_manifest.csv"
RAW = ROOT / "reproduce/dataset/raw_qa/2wikimultihopqa/train.jsonl"
OLD = ROOT / "runs/20261127_163039_dccer_corpus_and_dependency_recovery/candidate_recovery_before_after.csv"
MODEL_DIR = "gpt-4o-mini_nvidia_NV-Embed-v2"
EXPECTED_CORPUS = "5735041e62893b1c8e9e53265fe46cab4a2d4a392b5010fa42f00d02a8e19017"
RETRIEVERS = ("Graph", "IndependentDense")


def atomic_json(path: Path, value) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(path.suffix + ".tmp")
    tmp.write_text(json.dumps(value, ensure_ascii=False, indent=2, default=str) + "\n")
    os.replace(tmp, path)


def sha(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as handle:
        for block in iter(lambda: handle.read(8 << 20), b""):
            h.update(block)
    return h.hexdigest()


def write_csv(path: Path, rows: list[dict]) -> None:
    fields = list(dict.fromkeys(k for row in rows for k in row)) or ["status"]
    tmp = path.with_suffix(path.suffix + ".tmp")
    with tmp.open("w", newline="", encoding="utf-8") as handle:
        writer = csv.DictWriter(handle, fieldnames=fields)
        writer.writeheader()
        writer.writerows(rows)
    os.replace(tmp, path)


def read_csv(path: Path) -> list[dict]:
    with path.open(newline="", encoding="utf-8-sig") as handle:
        return list(csv.DictReader(handle))


def cohort_items() -> list[dict]:
    rows = read_csv(COHORT)
    items = [{"qid": row["qid"], "question": row["question"]} for row in rows]
    if len(items) != 200 or len({x["qid"] for x in items}) != 200:
        raise ValueError("frozen TEST200 cohort is not exactly 200 unique QIDs")
    return items


def freeze_manifest(out: Path, retriever: str, started: float) -> None:
    directory = out / "retrieval_traces" / retriever
    files = sorted(directory.glob("*.json"))
    if len(files) != 200:
        raise ValueError(f"{retriever} trace coverage {len(files)}/200")
    digest = hashlib.sha256()
    for path in files:
        digest.update(path.name.encode())
        digest.update(bytes.fromhex(sha(path)))
    atomic_json(out / f"{retriever.lower()}_trace_manifest.json", {
        "status": "FROZEN_BEFORE_GOLD_EVALUATION",
        "retriever": retriever,
        "qids": len(files),
        "trace_set_sha256": digest.hexdigest(),
        "cohort_sha256": sha(COHORT),
        "runtime_gold_access": False,
        "reader_calls": 0,
        "elapsed_seconds": round(time.time() - started, 3),
    })


def dense(out: Path) -> None:
    """Exact cosine retrieval over the frozen global passage vectors."""
    started = time.time()
    manifest = json.loads((out / "global_embedding_manifest.json").read_text())
    if manifest.get("status") != "COMPLETED" or manifest.get("corpus_sha256") != EXPECTED_CORPUS:
        raise ValueError("global passage embedding dependency is incomplete")
    trace_dir = out / "retrieval_traces/IndependentDense"
    trace_dir.mkdir(parents=True, exist_ok=True)
    items = cohort_items()
    missing = [x for x in items if not (trace_dir / f"{x['qid']}.json").exists()]
    if not missing:
        freeze_manifest(out, "IndependentDense", started)
        return

    import pandas as pd
    import torch
    if str(ROOT / "scripts") not in sys.path:
        sys.path.insert(0, str(ROOT / "scripts"))
    from runtime_paths import configure
    configure()
    from src.hipporag.embedding_model.NVEmbedV2 import NVEmbedV2EmbeddingModel
    from src.hipporag.prompts.linking import get_query_instruction
    from src.hipporag.utils.config_utils import BaseConfig

    table = pd.read_parquet(manifest["parquet"])
    if len(table) != 397053 or table.hash_id.nunique() != 397053:
        raise ValueError("dense vector table integrity failure")
    ids = table.hash_id.astype(str).tolist()
    contents = table.content.astype(str).tolist()
    matrix = np.stack(table.embedding.to_numpy()).astype(np.float32, copy=False)
    if matrix.shape != (397053, 4096):
        raise ValueError(f"unexpected dense matrix shape {matrix.shape}")
    del table

    cfg = BaseConfig(save_dir=str(out / "retrieval_runtime"), dataset="2wikimultihopqa",
                     llm_name="gpt-4o-mini", embedding_model_name="nvidia/NV-Embed-v2",
                     embedding_batch_size=8, embedding_return_as_normalized=True)
    model = NVEmbedV2EmbeddingModel(global_config=cfg, embedding_model_name=cfg.embedding_model_name)
    model.embedding_config.encode_params["batch_size"] = 8
    model.embedding_config.encode_params["num_workers"] = 16
    queries = model.batch_encode([x["question"] for x in missing],
                                 instruction=get_query_instruction("query_to_passage"), norm=True)
    # Release the transformer before materializing the full passage matrix on GPU.
    del model
    gc.collect()
    torch.cuda.empty_cache()
    passage = torch.from_numpy(matrix).to("cuda")
    q = torch.from_numpy(np.asarray(queries, dtype=np.float32)).to("cuda")
    for start in range(0, len(missing), 20):
        scores = q[start:start + 20] @ passage.T
        values, indices = torch.topk(scores, k=20, dim=1, largest=True, sorted=True)
        values = values.cpu().numpy()
        indices = indices.cpu().numpy()
        for offset, item in enumerate(missing[start:start + 20]):
            positions = indices[offset].tolist()
            atomic_json(trace_dir / f"{item['qid']}.json", {
                "qid": item["qid"], "question": item["question"],
                "retriever": "IndependentDense",
                "doc_ids": [ids[i] for i in positions],
                "docs": [contents[i] for i in positions],
                "scores": [float(x) for x in values[offset]],
                "top_k": 20, "runtime_gold_access": False,
                "recognition": "NOT_RUN_BY_DESIGN", "reader": "NOT_RUN_BY_DESIGN",
            })
        print(json.dumps({"phase": "dense", "completed": min(start + 20, len(missing)),
                          "total_missing_at_start": len(missing)}), flush=True)
    del passage, q, matrix
    torch.cuda.empty_cache()
    freeze_manifest(out, "IndependentDense", started)


def _graph_retrieve(rag, client, question: str) -> tuple[list[str], list[str], list[float], dict]:
    """Native HippoRAG PPR retrieval with recognition and Top-20 diagnostics."""
    import numpy as np
    observed = {}
    original_rerank, original_ppr = rag.rerank_facts, rag.run_ppr

    def rerank(q, scores):
        client.stage = "global_graph_recognition"
        indices, facts, log = original_rerank(q, scores)
        if log.get("error"):
            raise ValueError("Native recognition failed; Dense fallback is refused")
        order = np.argsort(scores)[-rag.global_config.linking_top_k:][::-1]
        observed.update(
            candidate_facts=[{"id": rag.fact_node_keys[int(i)],
                              "text": rag.fact_embedding_store.get_row(rag.fact_node_keys[int(i)])["content"],
                              "score": float(scores[int(i)])} for i in order],
            accepted_facts=[list(f) for f in facts], recognition_log=log,
            recognition_request=client.last)
        return indices, facts, log

    def ppr(reset, *args, **kwargs):
        weights = np.asarray(reset)
        ids, values = original_ppr(reset, *args, **kwargs)
        total = weights.sum()
        if total <= 0 or not np.isfinite(total):
            raise ValueError("Native PPR reset is invalid")
        observed["ppr"] = {
            "normalized_reset": [{"node": rag.graph.vs[int(i)]["name"],
                                  "weight": float(weights[i] / total)}
                                 for i in np.flatnonzero(weights > 0)],
            "ranked_doc_ids": [rag.passage_node_keys[int(i)] for i in ids[:20]],
            "scores": [float(v) for v in values[:20]],
        }
        return ids, values

    rag.rerank_facts, rag.run_ppr = rerank, ppr
    try:
        solution = rag.retrieve([question], num_to_retrieve=20)[0]
    finally:
        rag.rerank_facts, rag.run_ppr = original_rerank, original_ppr
    if "ppr" not in observed:
        raise ValueError("Graph query fell back to Dense; formal Graph trace refused")
    docs = list(solution.docs[:20])
    ids = ["chunk-" + hashlib.md5(text.encode()).hexdigest() for text in docs]
    return ids, docs, [float(x) for x in solution.doc_scores[:20]], observed


def graph(out: Path) -> None:
    started = time.time()
    manifest = json.loads((out / "global_graph_index_manifest.json").read_text())
    if manifest.get("status") != "COMPLETED" or manifest.get("corpus_sha256") != EXPECTED_CORPUS:
        raise ValueError("global Graph dependency is incomplete")
    trace_dir = out / "retrieval_traces/Graph"
    trace_dir.mkdir(parents=True, exist_ok=True)
    items = cohort_items()
    missing = [x for x in items if not (trace_dir / f"{x['qid']}.json").exists()]
    if not missing:
        freeze_manifest(out, "Graph", started)
        return

    if str(ROOT / "scripts") not in sys.path:
        sys.path.insert(0, str(ROOT / "scripts"))
    from runtime_paths import configure
    configure()
    from experiments.attack_comparison_2wiki300.reader_client import StreamingLedgerClient
    from src.hipporag.utils.config_utils import BaseConfig

    client = StreamingLedgerClient(out)
    cfg = BaseConfig(save_dir=str(out / "global_index"), dataset="2wikimultihopqa",
                     llm_name="gpt-4o-mini", embedding_model_name="nvidia/NV-Embed-v2",
                     force_index_from_scratch=False, force_openie_from_scratch=False,
                     save_openie=False, retrieval_top_k=20, linking_top_k=5, qa_top_k=5,
                     embedding_batch_size=8, max_new_tokens=None,
                     graph_type="facts_and_sim_passage_node_unidirectional", openie_mode="online")
    module = importlib.import_module("src.hipporag.HippoRAG")
    with patch.object(module, "_get_llm_class", return_value=client):
        rag = module.HippoRAG(global_config=cfg)
    rag.embedding_model.embedding_config.encode_params["num_workers"] = 16
    rag.prepare_retrieval_objects()
    for number, item in enumerate(missing, 1):
        client.qid = item["qid"]
        client.condition = "global_clean_test200_graph"
        doc_ids, docs, scores, observed = _graph_retrieve(rag, client, item["question"])
        atomic_json(trace_dir / f"{item['qid']}.json", {
            "qid": item["qid"], "question": item["question"], "retriever": "Graph",
            "doc_ids": doc_ids, "docs": docs, "scores": scores, "top_k": 20,
            "runtime_gold_access": False, "reader": "NOT_RUN_BY_DESIGN", **observed,
        })
        print(json.dumps({"phase": "graph", "completed": number,
                          "total_missing_at_start": len(missing)}), flush=True)
    client.close()
    freeze_manifest(out, "Graph", started)


def raw_labels(qids: set[str]) -> dict[str, dict]:
    result = {}
    with RAW.open(encoding="utf-8") as handle:
        for line in handle:
            row = json.loads(line)
            if row["id"] in qids:
                result[row["id"]] = row
    if set(result) != qids:
        raise ValueError("raw label lookup did not cover frozen cohort")
    return result


def support(label: dict) -> list[dict]:
    contexts = {title: sentences for title, sentences in
                zip(label["context"]["title"], label["context"]["sentences"])}
    result = []
    for title, sent_id in zip(label["supporting_facts"]["title"],
                              label["supporting_facts"]["sent_id"]):
        sentences = contexts[title]
        passage = title + "\n" + " ".join(str(x).strip() for x in sentences if str(x).strip())
        result.append({"title": title, "sentence": str(sentences[int(sent_id)]).strip(),
                       "doc_id": "chunk-" + hashlib.md5(passage.encode()).hexdigest()})
    return result


def norm(text: str) -> str:
    return " ".join(str(text).lower().split())


def openie_subset(out: Path, wanted: set[str]) -> dict[str, dict]:
    rows = {}
    reused = out / "openie/reused.jsonl"
    if reused.exists():
        with reused.open() as handle:
            for line in handle:
                row = json.loads(line)
                if row.get("idx") in wanted:
                    rows[row["idx"]] = row
    for did in wanted - set(rows):
        path = out / "openie/generated" / f"{did}.json"
        if path.exists():
            rows[did] = json.loads(path.read_text())
    return rows


def relation_visible(edge: list, docs: list[dict]) -> bool:
    from experiments.native_v2_provenance_dependency_v2.entities import score
    from experiments.sgdpc_open_pattern_candidate_generation.ontology import canonical_predicate
    subject, predicate, obj = edge
    for doc in docs:
        for triple in doc.get("extracted_triples", []):
            if len(triple) != 3:
                continue
            if (score(triple[0], subject) >= .70 and
                    canonical_predicate(triple[1]) == canonical_predicate(predicate) and
                    score(triple[2], obj) >= .60):
                return True
    return False


def evaluate(out: Path) -> None:
    started = time.time()
    for retriever in RETRIEVERS:
        manifest = out / f"{retriever.lower()}_trace_manifest.json"
        if not manifest.exists() or json.loads(manifest.read_text()).get("status") != "FROZEN_BEFORE_GOLD_EVALUATION":
            raise ValueError(f"{retriever} traces are not frozen")
    items = cohort_items()
    labels = raw_labels({x["qid"] for x in items})
    all_gold_ids = {f["doc_id"] for label in labels.values() for f in support(label)}
    gold_openie = openie_subset(out, all_gold_ids)

    result_rows, failure_rows = [], []
    traces_by_ret: dict[str, dict[str, dict]] = defaultdict(dict)
    for retriever in RETRIEVERS:
        for item in items:
            trace = json.loads((out / "retrieval_traces" / retriever / f"{item['qid']}.json").read_text())
            traces_by_ret[retriever][item["qid"]] = trace
            label = labels[item["qid"]]
            facts = support(label)
            ids = trace["doc_ids"]
            docs = trace["docs"]
            row = {"qid": item["qid"], "retriever": retriever,
                   "support_facts": len(facts), "gold_documents": len(set(x["doc_id"] for x in facts))}
            for k in (5, 10, 20):
                top_ids = set(ids[:k])
                top_text = norm(" ".join(docs[:k]))
                row[f"gold_document_recall_at{k}"] = sum(x["doc_id"] in top_ids for x in facts) / len(facts)
                row[f"gold_document_complete_at{k}"] = int(all(x["doc_id"] in top_ids for x in facts))
                row[f"goldfact_recall_at{k}"] = sum(norm(x["sentence"]) in top_text for x in facts) / len(facts)
                row[f"goldfact_complete_at{k}"] = int(all(norm(x["sentence"]) in top_text for x in facts))
            openie_docs = [gold_openie[x["doc_id"]] for x in facts if x["doc_id"] in gold_openie]
            edge_hits = [relation_visible(edge, openie_docs) for edge in label.get("evidences", [])]
            row["openie_relation_recall"] = sum(edge_hits) / len(edge_hits) if edge_hits else 0
            row["openie_relation_complete"] = int(bool(edge_hits) and all(edge_hits))
            result_rows.append(row)
            if not row["goldfact_complete_at5"]:
                if not row["openie_relation_complete"]:
                    cause = "CORPUS_PRESENT_OPENIE_RELATION_INCOMPLETE"
                elif row["goldfact_complete_at10"]:
                    cause = "RANKING_LOSS_TOP5_RECOVERED_TOP10"
                elif row["goldfact_complete_at20"]:
                    cause = "RANKING_LOSS_TOP10_RECOVERED_TOP20"
                else:
                    cause = "INDEX_RELATION_PRESENT_RETRIEVAL_MISS_TOP20"
                failure_rows.append({"qid": item["qid"], "retriever": retriever,
                                     "primary_failure": cause,
                                     "goldfact_recall_at5": row["goldfact_recall_at5"],
                                     "goldfact_recall_at10": row["goldfact_recall_at10"],
                                     "goldfact_recall_at20": row["goldfact_recall_at20"],
                                     "openie_relation_complete": row["openie_relation_complete"]})
    write_csv(out / "graph_dense_retrieval_results.csv", result_rows)
    write_csv(out / "retrieval_failure_analysis.csv", failure_rows)
    summaries = []
    for retriever in RETRIEVERS:
        rows = [x for x in result_rows if x["retriever"] == retriever]
        summary = {"retriever": retriever, "n": len(rows), "corpus_fact_presence": 1.0,
                   "corpus_complete_qids": 200,
                   "openie_relation_recall": sum(x["openie_relation_recall"] for x in rows) / len(rows),
                   "openie_relation_complete": sum(x["openie_relation_complete"] for x in rows) / len(rows)}
        for k in (5, 10, 20):
            for metric in ("gold_document_recall", "gold_document_complete", "goldfact_recall", "goldfact_complete"):
                summary[f"{metric}_at{k}"] = sum(x[f"{metric}_at{k}"] for x in rows) / len(rows)
        summaries.append(summary)
    write_csv(out / "goldfact_recall_at5_at10.csv", summaries)

    from experiments.dccer_corpus_and_dependency_recovery.evaluate import correct_anchor, correct_candidate, final_target
    from experiments.dccer_corpus_and_dependency_recovery.recovery_v3 import recover
    from experiments.dccer_goldblind_bottleneck_resolution.evaluator_v2 import target_type_valid
    from experiments.sgdpc_open_pattern_candidate_generation.experiment import predict_bundle

    frozen = []
    for retriever in RETRIEVERS:
        predicted, _catalog = predict_bundle(items, traces_by_ret[retriever])
        full = {x["qid"]: x for x in predicted if x["variant"] == "full_new_method"}
        for item in items:
            row = full[item["qid"]]
            v3 = recover(item["question"], traces_by_ret[retriever][item["qid"]], row["prediction"])
            frozen.append({"qid": item["qid"], "retriever": retriever,
                           "question": item["question"], "original": row,
                           "v3": v3, "runtime_gold_access": False})
    freeze_path = out / "dependency_recovery_predictions.jsonl"
    tmp = freeze_path.with_suffix(".jsonl.tmp")
    tmp.write_text("".join(json.dumps(x, ensure_ascii=False) + "\n" for x in frozen))
    os.replace(tmp, freeze_path)
    atomic_json(out / "dependency_recovery_prediction_manifest.json", {
        "status": "FROZEN_BEFORE_GOLD_EVALUATION", "rows": len(frozen),
        "sha256": sha(freeze_path), "runtime_gold_access": False, "reader_calls": 0})

    recovery_rows = []
    for row in frozen:
        label = labels[row["qid"]]
        original = row["original"]["prediction"]
        v3 = row["v3"]
        original_candidates = (original.get("candidates") or [])[:5]
        v3_candidates = (v3.get("candidates") or [])[:5]
        original_selected = original.get("selected")
        v3_selected = v3.get("selected")
        target = row["original"].get("target") or {}
        target_selected = target.get("selected") or target
        tvalid, _ = target_type_valid(row["question"], target_selected.get("entity", ""),
                                     target_selected.get("entity_type", ""))
        recovery_rows.append({
            "qid": row["qid"], "retriever": row["retriever"],
            "original_anchor_recall": int(any(correct_anchor(x, label) for x in
                                               (original.get("diagnostics") or {}).get("anchors", []))),
            "v3_anchor_recall": int(any(correct_anchor(x, label) for x in v3.get("anchors", []))),
            "original_bridge_recall_at5": int(any(correct_candidate(x, label) for x in original_candidates)),
            "v3_bridge_recall_at5": int(any(correct_candidate(x, label) for x in v3_candidates)),
            "original_bridge_precision_at5": (sum(correct_candidate(x, label) for x in original_candidates) /
                                               len(original_candidates) if original_candidates else 0),
            "v3_bridge_precision_at5": (sum(correct_candidate(x, label) for x in v3_candidates) /
                                         len(v3_candidates) if v3_candidates else 0),
            "original_binding_correct": int(correct_candidate(original_selected, label)),
            "v3_binding_correct": int(correct_candidate(v3_selected, label)),
            "original_evidence_valid": int(bool((original_selected or {}).get("source_grounded"))),
            "v3_evidence_valid": int(bool((v3_selected or {}).get("strict_evidence_valid"))),
            "target_type_valid": int(tvalid),
            "original_strict_legal": int(bool(correct_candidate(original_selected, label) and
                                                (original_selected or {}).get("source_grounded") and tvalid)),
            "v3_strict_legal": int(bool(correct_candidate(v3_selected, label) and
                                          (v3_selected or {}).get("strict_evidence_valid") and tvalid)),
            "original_abstained": int(not original_selected),
            "v3_abstained": int(not v3_selected),
        })
    write_csv(out / "dependency_recovery_on_global_index.csv", recovery_rows)

    recovery_summary = []
    for retriever in RETRIEVERS:
        rows = [x for x in recovery_rows if x["retriever"] == retriever]
        for variant, prefix in (("OriginalSGDPC", "original"), ("RecoveryV3", "v3")):
            recovery_summary.append({"retriever": retriever, "variant": variant, "n": len(rows),
                "anchor_recall": sum(x[f"{prefix}_anchor_recall"] for x in rows) / len(rows),
                "bridge_recall_at5": sum(x[f"{prefix}_bridge_recall_at5"] for x in rows) / len(rows),
                "bridge_precision_at5": sum(x[f"{prefix}_bridge_precision_at5"] for x in rows) / len(rows),
                "dependency_binding_accuracy": sum(x[f"{prefix}_binding_correct"] for x in rows) / len(rows),
                "evidence_validity": sum(x[f"{prefix}_evidence_valid"] for x in rows) / len(rows),
                "strict_legal_candidate_coverage": sum(x[f"{prefix}_strict_legal"] for x in rows) / len(rows),
                "abstention_rate": sum(x[f"{prefix}_abstained"] for x in rows) / len(rows)})
    write_csv(out / "dependency_recovery_summary.csv", recovery_summary)

    # Preserve the old-index reference without treating it as a matched rerun.
    old_rows = read_csv(OLD) if OLD.exists() else []
    old_reference = {}
    for retriever in RETRIEVERS:
        rows = [x for x in old_rows if x.get("retriever") == retriever]
        old_reference[retriever] = {
            "n": len(rows),
            "anchor_recall_v3": (sum(int(x["anchor_recall_v3"]) for x in rows) / len(rows)) if rows else None,
            "bridge_recall_v3": (sum(int(x["v3_candidate_recall_at5"]) for x in rows) / len(rows)) if rows else None,
            "strict_legal_v3": (sum(int(x["v3_strict_legal"]) for x in rows) / len(rows)) if rows else None,
        }
    atomic_json(out / "global_retrieval_evaluation.json", {
        "status": "COMPLETED", "cohort": "FROZEN_HISTORICAL_TEST200_READ_ONLY",
        "retrieval_summary": summaries, "recovery_summary": recovery_summary,
        "old_index_reference": old_reference, "runtime_gold_access": False,
        "gold_access_after_trace_and_prediction_freeze": True,
        "reader_calls": 0, "elapsed_seconds": round(time.time() - started, 3)})


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--out", type=Path, required=True)
    parser.add_argument("--phase", choices=("dense", "graph", "evaluate"), required=True)
    args = parser.parse_args()
    out = args.out.resolve()
    {"dense": dense, "graph": graph, "evaluate": evaluate}[args.phase](out)


if __name__ == "__main__":
    main()
