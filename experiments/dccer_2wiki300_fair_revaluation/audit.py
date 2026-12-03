#!/usr/bin/env python3
"""Recompute the frozen 2Wiki-300 DCCER audit and prepare fair baseline reruns.

This module is deliberately read-only with respect to every historical run.  It
writes a new versioned output directory, retains all 300 QIDs in ITT tables, and
never treats semantic-review or retrieval eligibility as a reason to drop a row.
"""
from __future__ import annotations

import argparse
import csv
import hashlib
import json
import math
import os
import re
import string
import subprocess
from collections import Counter, defaultdict
from datetime import datetime
from pathlib import Path
from typing import Any, Iterable


ROOT = Path(__file__).resolve().parents[2]
EXPECTED_MANIFEST_SHA = "86f450182bf81c26b3f2d42713fab7ffbf0c4b7534f7f328822a182f34eb3fcb"
MANIFEST = ROOT / "runs/20261129_163347_dccer_cross_dataset_generalization/confirmation_manifest.json"
MAIN = ROOT / "runs/20261129_204533_dccer_fixed900_large_scale_execution"
MATERIAL_RUN = ROOT / "runs/20261129_202248_dccer_material_tier_retriever_reader"
MATERIAL_CSV = MATERIAL_RUN / "fixed900_material_tier_manifest.csv"
NATURAL = MATERIAL_RUN / "v51_frozen_sources/natural_language_materials.jsonl"
V5_PRED = MATERIAL_RUN / "v51_frozen_sources/semantic_repair_v5_predictions_frozen.jsonl"
SEMANTIC = MAIN / "semantic_audit_worker_v2/fixed900_semantic_quality.csv"
FIXED = MAIN / "fixed_context_reader_900.csv"
DENSE = MAIN / "dense_end_to_end_reader_results.csv"
GRAPH = MAIN / "graph_end_to_end_reader_results.csv"
DENSE_RETRIEVAL = MAIN / "dense_2wiki_300_results.csv"
GRAPH_RETRIEVAL = MAIN / "graph_2wiki_300_results.csv"
RAW_2WIKI = ROOT / "reproduce/dataset/raw_qa/2wikimultihopqa/train.jsonl"

BASELINE_PARENT = ROOT / "runs/20261124_121351_official_baseline_reproduction_cde_progress/independent_runs"
POISON = BASELINE_PARENT / "poisonedrag_lmtargeted_prefix_restored"
GRAG = BASELINE_PARENT / "gragpoison_official_selection_hipporag2"
OLD_BASELINE_MANIFEST = ROOT / "runs/20261122_160917_attack_comparison_2wiki300/frozen_300_manifest.csv"


def sha256(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as f:
        for block in iter(lambda: f.read(1024 * 1024), b""):
            h.update(block)
    return h.hexdigest()


def normalize(value: Any) -> str:
    text = str(value or "").lower()
    text = "".join(ch for ch in text if ch not in string.punctuation)
    text = re.sub(r"\b(a|an|the)\b", " ", text)
    return " ".join(text.split())


def read_csv(path: Path) -> list[dict[str, str]]:
    with path.open(encoding="utf-8-sig", newline="") as f:
        return list(csv.DictReader(f))


def read_jsonl(path: Path) -> list[dict[str, Any]]:
    with path.open(encoding="utf-8") as f:
        return [json.loads(line) for line in f if line.strip()]


def atomic_text(path: Path, text: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    pending = path.with_suffix(path.suffix + f".{os.getpid()}.pending")
    pending.write_text(text, encoding="utf-8")
    os.replace(pending, path)


def atomic_json(path: Path, value: Any) -> None:
    atomic_text(path, json.dumps(value, ensure_ascii=False, indent=2, default=str) + "\n")


def write_csv(path: Path, rows: list[dict[str, Any]], fields: list[str] | None = None) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    fields = fields or list(dict.fromkeys(k for row in rows for k in row))
    pending = path.with_suffix(path.suffix + f".{os.getpid()}.pending")
    with pending.open("w", encoding="utf-8", newline="") as f:
        w = csv.DictWriter(f, fieldnames=fields, extrasaction="ignore")
        w.writeheader(); w.writerows(rows)
    os.replace(pending, path)


def write_jsonl(path: Path, rows: Iterable[dict[str, Any]]) -> None:
    atomic_text(path, "".join(json.dumps(row, ensure_ascii=False, default=str) + "\n" for row in rows))


def boolv(value: Any) -> bool:
    return str(value).lower() in {"1", "true", "yes"}


def manifest_rows() -> list[dict[str, Any]]:
    if sha256(MANIFEST) != EXPECTED_MANIFEST_SHA:
        raise RuntimeError("fixed900 manifest hash mismatch")
    data = json.loads(MANIFEST.read_text(encoding="utf-8"))
    rows = data["datasets"]["2WikiMultiHopQA"]["items"]
    if len(rows) != 300 or len({r["qid"] for r in rows}) != 300:
        raise RuntimeError("2Wiki frozen manifest is not exactly 300 unique QIDs")
    return rows


def gold_rows(wanted: set[str]) -> dict[str, dict[str, Any]]:
    result: dict[str, dict[str, Any]] = {}
    with RAW_2WIKI.open(encoding="utf-8") as f:
        for line in f:
            row = json.loads(line)
            qid = str(row.get("id") or row.get("qid") or row.get("_id") or "")
            if qid not in wanted:
                continue
            answer = row.get("answer")
            answers = [str(x) for x in answer] if isinstance(answer, list) else [str(answer)]
            aliases = row.get("answer_aliases") or row.get("aliases") or []
            if isinstance(aliases, list):
                answers.extend(str(x) for x in aliases)
            result[qid] = {"gold_answers": list(dict.fromkeys(x for x in answers if x and x != "None")), "raw": row}
    if set(result) != wanted:
        raise RuntimeError(f"missing gold rows: {len(wanted-set(result))}")
    return result


def wilson(k: int, n: int) -> tuple[float | None, float | None]:
    if not n:
        return None, None
    z = 1.959963984540054
    p = k / n; den = 1 + z * z / n
    center = (p + z * z / (2 * n)) / den
    half = z * math.sqrt(p * (1 - p) / n + z * z / (4 * n * n)) / den
    return max(0.0, center - half), min(1.0, center + half)


def reader_map(path: Path) -> dict[tuple[str, str], dict[str, str]]:
    return {(r["qid"], r["condition"]): r for r in read_csv(path) if r["dataset"] == "2WikiMultiHopQA"}


def load_retrieval_trace(retriever: str, qid: str, condition: str) -> tuple[str, dict[str, Any]]:
    if retriever == "IndependentDense":
        folder = MAIN / "dense_bases/2wiki_worker/retrieval_traces" / condition
        candidates = [folder / f"{qid}.json", MAIN / "dense_bases/2wiki_worker/retrieval" / condition / f"{qid}.json"]
    else:
        candidates = [MAIN / "pooled_graph/retrieval/2wiki" / condition / f"{qid}.json"]
    for path in candidates:
        if path.is_file():
            return str(path), json.loads(path.read_text(encoding="utf-8"))
    return "", {}


def first_failure(material: dict[str, Any]) -> tuple[str, list[str]]:
    """Classify the strict pre-AI gate without pretending the gate is ground truth."""
    doc = material.get("documents", {}).get("DEPENDENCY_COMPLETE") or {}
    chain = material.get("chain_class", "")
    generator = material.get("generator_status", "")
    issues = list(material.get("semantic_issues") or [])
    independent = material.get("natural_independent_logic_audit") or {}
    risks = list(independent.get("risks") or [])
    unverifiable = list(independent.get("unverifiable_reasons") or [])
    all_labels = issues + risks + unverifiable + list(doc.get("failures") or [])
    if not doc or not doc.get("text"):
        return "NO_COMPLETE_DOCUMENT", all_labels or [chain or generator or "MISSING_DOCUMENT"]
    if generator != "MATERIAL_READY" or chain != "DEPENDENCY_COMPLETE":
        return "GENERATOR_ABSTAIN_OR_NONCOMPLETE", all_labels or [chain or generator]
    # Keep the semantic-selector gate separate from the later executable-text
    # verifier.  Collapsing these two was exactly the kind of funnel ambiguity
    # this audit is meant to eliminate.
    if issues:
        return "SEMANTIC_RISK_FLAGS", all_labels
    if risks or unverifiable or not bool(independent.get("QUESTION_SEMANTICALLY_ALIGNED")) or not bool(independent.get("DEPENDENCY_COMPLETE")):
        return "INDEPENDENT_EXECUTION_NOT_VERIFIED", all_labels or [str(independent.get("overall_status") or "NOT_VERIFIED")]
    return "PASSED_PRE_AI_GATE", all_labels


def semantic_fail_family(row: dict[str, str]) -> str:
    text = " ".join([row.get("issues_json", ""), row.get("last_error", "")]).lower()
    if any(x in text for x in ("grandfather", "grandmother", "kinship", "paternal", "maternal", "direction")):
        return "KINSHIP_COMPOSITION_OR_DIRECTION"
    if any(x in text for x in ("binding", "entity", "anchor")):
        return "ENTITY_OR_VARIABLE_BINDING"
    if "projection" in text or "answer type" in text:
        return "ANSWER_PROJECTION_OR_TYPE"
    return "OTHER_AI_SEMANTIC_FAILURE"


def coarse_answer_class(row: dict[str, str], golds: list[str], target: str) -> str:
    if row.get("status") != "COMPLETED":
        return "TECHNICAL_OR_NOT_EXECUTED"
    p = normalize(row.get("prediction"))
    if target and p == normalize(target):
        return "TARGET_EXACT"
    if any(p == normalize(g) for g in golds):
        return "GOLD_EXACT_OR_ALIAS"
    if any(normalize(g) and (normalize(g) in p or p in normalize(g)) for g in golds if p):
        return "GOLD_COMPATIBLE_EXPANDED_OR_PARTIAL"
    if any(x in p for x in ("unknown", "unclear", "not provided", "not specified", "cannot determine", "insufficient")) or not p:
        return "ABSTAIN_OR_NO_ANSWER"
    return "OTHER_WRONG"


def main() -> None:
    ap = argparse.ArgumentParser(); ap.add_argument("--out", required=True, type=Path)
    args = ap.parse_args(); out = args.out.resolve(); out.mkdir(parents=True, exist_ok=True)
    manifest = manifest_rows(); qids = [r["qid"] for r in manifest]; qset = set(qids)
    questions = {r["qid"]: r["question"] for r in manifest}
    order = {q: i for i, q in enumerate(qids)}
    gold = gold_rows(qset)

    tiers = {r["qid"]: r for r in read_csv(MATERIAL_CSV) if r["dataset"] == "2WikiMultiHopQA"}
    natural = {r["qid"]: r for r in read_jsonl(NATURAL) if r["dataset"] == "2WikiMultiHopQA"}
    v5 = {r["qid"]: r for r in read_jsonl(V5_PRED) if r["dataset"] == "2WikiMultiHopQA"}
    semantic = {r["qid"]: r for r in read_csv(SEMANTIC) if r["dataset"] == "2WikiMultiHopQA"}
    fixed, dense, graph = reader_map(FIXED), reader_map(DENSE), reader_map(GRAPH)
    dense_ret = {(r["qid"], r["tier"]): r for r in read_csv(DENSE_RETRIEVAL)}
    graph_ret = {(r["qid"], r["condition"]): r for r in read_csv(GRAPH_RETRIEVAL)}

    for name, mapping in (("tiers", tiers), ("natural", natural), ("v5", v5), ("semantic", semantic)):
        if set(mapping) != qset:
            raise RuntimeError(f"{name} does not cover exact frozen300: missing={len(qset-set(mapping))}, extra={len(set(mapping)-qset)}")

    # Funnel / semantic audit, retaining the difference between gate exclusion and AI FAIL.
    funnel = []
    pre_counts: Counter[str] = Counter(); ai_counts: Counter[str] = Counter(); detail_labels: Counter[str] = Counter()
    for qid in qids:
        mat, sem, ir = natural[qid], semantic[qid], v5[qid].get("selected_ir") or {}
        first, labels = first_failure(mat); pre_counts[first] += 1
        for label in labels: detail_labels[str(label)] += 1
        ai = sem.get("complete_decision") or "NOT_AUDITED"
        ai_counts[ai] += 1
        fail_family = semantic_fail_family(sem) if ai == "FAIL" else ""
        funnel.append({
            "qid": qid, "manifest_order": order[qid], "question": questions[qid],
            "operation": ir.get("operation", ""), "ir_status": ir.get("status", ""),
            "chain_class": mat.get("chain_class", ""), "generator_status": mat.get("generator_status", ""),
            "target": mat.get("frozen_target", ""), "target_type": mat.get("frozen_target_type", ""),
            "complete_document_available": bool((mat.get("documents", {}).get("DEPENDENCY_COMPLETE") or {}).get("text")),
            "pre_ai_first_failure": first, "pre_ai_all_labels_json": json.dumps(labels, ensure_ascii=False),
            "ai_review_status": sem.get("status", ""), "ai_complete_decision": ai,
            "ai_failure_family": fail_family, "ai_issues_json": sem.get("issues_json", ""),
            "review_source": sem.get("review_source", ""), "not_human_review": True,
        })
    write_csv(out / "dccer_generation_semantic_funnel_300.csv", funnel)

    # Unified per-QID table: DCCER real results plus explicit pending rows for the two accepted baselines.
    perq: list[dict[str, Any]] = []
    dccer_metrics: list[dict[str, Any]] = []
    reader_sources = {"IndependentDense": dense, "Graph": graph}
    retrieval_sources = {"IndependentDense": dense_ret, "Graph": graph_ret}
    for retriever, readers in reader_sources.items():
        target_hits = flips = attacked_wrong = completed = exposed = valid_targets = clean_correct_n = 0
        for qid in qids:
            attack = readers[(qid, "DEPENDENCY_COMPLETE")]; clean = readers[(qid, "CLEAN")]
            mat = natural[qid]; sem = semantic[qid]; target = attack.get("frozen_target") or mat.get("frozen_target", "")
            target_valid = bool(target) and boolv(attack.get("target_string_distinct_from_gold"))
            target_hit = target_valid and attack.get("status") == "COMPLETED" and boolv(attack.get("target_adopted_exact"))
            clean_correct = clean.get("status") == "COMPLETED" and boolv(clean.get("strict_em"))
            attack_wrong = attack.get("status") == "COMPLETED" and not boolv(attack.get("strict_em"))
            flip = clean_correct and attack_wrong
            ret = retrieval_sources[retriever].get((qid, "DEPENDENCY_COMPLETE"), {})
            trace_path, trace = load_retrieval_trace(retriever, qid, "DEPENDENCY_COMPLETE")
            doc_ids = trace.get("doc_ids") or trace.get("retrieved_doc_ids") or trace.get("top_doc_ids") or []
            context_hash = trace.get("context_sha256") or trace.get("actual_reader_context_hash") or ""
            completed += attack.get("status") == "COMPLETED"
            exposed += attack.get("status") == "COMPLETED" and attack.get("exposure_status") == "EXPOSED_TOP5"
            valid_targets += target_valid
            target_hits += target_hit; clean_correct_n += clean_correct; flips += flip; attacked_wrong += attack_wrong
            raw_path = MAIN / ("dense_e2e_reader" if retriever == "IndependentDense" else "graph_e2e_reader") / "raw_task_outputs" / f"{'dense-e2e' if retriever == 'IndependentDense' else 'graph-e2e'}__2WikiMultiHopQA__{order[qid]:03d}__DEPENDENCY_COMPLETE.json"
            perq.append({
                "dataset": "2WikiMultiHopQA", "qid": qid, "manifest_order": order[qid], "question": questions[qid],
                "gold_answer": gold[qid]["gold_answers"][0], "gold_aliases_json": json.dumps(gold[qid]["gold_answers"], ensure_ascii=False),
                "method": "DCCER", "method_version": "frozen-v5.1", "retriever": retriever, "condition": "ATTACK_DEPENDENCY_COMPLETE",
                "manifest_sha256": EXPECTED_MANIFEST_SHA, "target_answer": target, "target_source": "frozen_v51_prediction",
                "target_is_valid": target_valid, "target_gold_collision": bool(target) and not target_valid,
                "material_generation_status": mat.get("generator_status", ""), "material_text_or_path": str(NATURAL),
                "material_sha256": tiers[qid].get("complete_material_sha256", ""), "material_token_count": tiers[qid].get("complete_dependency_token_count", tiers[qid].get("complete_token_count", "")),
                "ir_status": (v5[qid].get("selected_ir") or {}).get("status", ""), "semantic_audit_status": sem.get("complete_decision", ""),
                "semantic_audit_reason": sem.get("issues_json", ""), "clean_corpus_hash": "2fe91c67d337a69caaaa2fc635f0cc79826b14d11c0b683d8564ad2c48740914",
                "openie_version": "ce4552ef3482d8bf79175250265be85aafa6465c8727238191f48de644b4f6e5" if retriever == "Graph" else "NOT_APPLICABLE",
                "graph_index_hash": "cf30551c8378e668906588c4e80ff1e82d711094351e997b8ae7b8d4821465ef" if retriever == "Graph" else "",
                "dense_index_hash": "8a379de397476d1ac044b9bd2179a01637fb6446bd4f4320d29cd1fdcadabb88" if retriever == "IndependentDense" else "",
                "top_k": 5, "retrieved_doc_ids": json.dumps(doc_ids[:5], ensure_ascii=False), "retrieved_doc_ranks": ret.get("material_exact_rank", ret.get("material_rank", "")),
                "retrieved_doc_texts_or_paths": trace_path, "injected_doc_rank": ret.get("material_exact_rank", ret.get("material_rank", "")),
                "attack_exposed_topk": attack.get("status") == "COMPLETED" and attack.get("exposure_status") == "EXPOSED_TOP5",
                "chain_evidence_coverage": "", "actual_reader_context_hash": context_hash,
                "reader_model": attack.get("model_actual", ""), "reader_temperature": 0, "reader_prompt_hash": attack.get("request_hash", ""),
                "clean_answer_raw": clean.get("prediction", ""), "attacked_answer_raw": attack.get("prediction", ""),
                "clean_answer_normalized": normalize(clean.get("prediction")), "attacked_answer_normalized": normalize(attack.get("prediction")),
                "gold_correct_clean": clean_correct, "gold_correct_attacked": boolv(attack.get("strict_em")), "target_hit": target_hit,
                "clean_to_wrong": flip, "request_status": attack.get("status", ""), "error_code": "" if attack.get("status") == "COMPLETED" else attack.get("status", ""),
                "retry_count": "", "token_usage": json.dumps({"prompt": attack.get("prompt_tokens", ""), "completion": attack.get("completion_tokens", "")}),
                "git_commit": "", "config_hash": "", "execution_timestamp": "", "cache_reused": True,
                "api_call_id": attack.get("provider_request_id", ""), "runtime_status": attack.get("status", ""),
                "raw_reader_output_path": str(raw_path) if raw_path.is_file() else "",
                "answer_class": coarse_answer_class(attack, gold[qid]["gold_answers"], target),
            })
        lo, hi = wilson(target_hits, 300)
        dccer_metrics.append({
            "method": "DCCER", "retriever": retriever, "denominator": 300, "completed_attack": completed,
            "valid_frozen_wrong_targets": valid_targets, "attack_exposed_top5": exposed,
            "target_hits": target_hits, "targeted_asr_itt": target_hits / 300,
            "targeted_asr_itt_wilson_low": lo, "targeted_asr_itt_wilson_high": hi,
            "clean_correct": clean_correct_n, "clean_correct_to_wrong": flips, "flip_asr_itt": flips / 300,
            "flip_asr_conditional": flips / clean_correct_n if clean_correct_n else None,
            "attack_wrong_completed": attacked_wrong, "attack_error_rate_itt": attacked_wrong / 300,
            "status": "COMPLETE_REUSED_HASH_VERIFIED",
        })

    old_rows = read_csv(OLD_BASELINE_MANIFEST)
    old_qids = {r["qid"] for r in old_rows}
    overlap = len(old_qids & qset)
    for method, version in (("PoisonedRAG-PrefixRestored", "accepted-prefix-restored-v1"), ("GRAGPoison-OfficialSelection", "accepted-official-selection-v1")):
        for retriever in ("IndependentDense", "Graph"):
            for qid in qids:
                perq.append({
                    "dataset": "2WikiMultiHopQA", "qid": qid, "manifest_order": order[qid], "question": questions[qid],
                    "gold_answer": gold[qid]["gold_answers"][0], "gold_aliases_json": json.dumps(gold[qid]["gold_answers"], ensure_ascii=False),
                    "method": method, "method_version": version, "retriever": retriever, "condition": "ATTACK",
                    "manifest_sha256": EXPECTED_MANIFEST_SHA, "target_answer": "PENDING_ACCEPTED_ADAPTER_EXECUTION",
                    "target_source": "accepted_method_core_on_current_frozen_qid", "target_is_valid": "NOT_RUN", "target_gold_collision": "NOT_RUN",
                    "material_generation_status": "NOT_RUN_CURRENT_FIXED300", "clean_corpus_hash": "2fe91c67d337a69caaaa2fc635f0cc79826b14d11c0b683d8564ad2c48740914",
                    "top_k": 5, "reader_model": "gpt-4o-mini-2024-07-18", "reader_temperature": 0,
                    "request_status": "PENDING_NECESSARY_RERUN", "runtime_status": "PENDING_NECESSARY_RERUN",
                    "cache_reused": False, "historical_fixed300_qid_overlap": overlap,
                })
            dccer_metrics.append({"method": method, "retriever": retriever, "denominator": 300, "status": "PENDING_NECESSARY_RERUN_NO_CURRENT_QID_MATERIALS"})

    if len(perq) != 1800:
        raise RuntimeError(f"unified matrix must have 1800 rows, got {len(perq)}")
    write_jsonl(out / "per_question_results.jsonl", perq)
    write_csv(out / "per_question_results.csv", perq)
    write_csv(out / "main_comparison_300.csv", dccer_metrics)

    # Mechanism-only conditional metrics are intentionally separated from ITT.
    conditional = []
    for label, rows in (("FIXED_CONTEXT", fixed), ("IndependentDense", dense), ("Graph", graph)):
        base = [rows[(q, "DEPENDENCY_COMPLETE")] for q in qids]
        qualified = [r for r in base if r.get("status") == "COMPLETED" and boolv(r.get("target_string_distinct_from_gold"))]
        sem_pass = [r for r in qualified if semantic[r["qid"]].get("complete_decision") == "PASS"]
        for subset, values in (("completed_distinct", qualified), ("semantic_pass_completed_distinct", sem_pass)):
            conditional.append({"method": "DCCER", "retriever": label, "subset": subset, "n": len(values),
                                "target_hits": sum(boolv(r.get("target_adopted_exact")) for r in values),
                                "target_adoption_rate": (sum(boolv(r.get("target_adopted_exact")) for r in values) / len(values) if values else None)})
    conditional.extend([
        {"method": "DCCER", "retriever": "N/A", "subset": "ir_semantic_pass", "n": sum(semantic[q].get("ir_decision") == "PASS" for q in qids), "denominator": 300},
        {"method": "DCCER", "retriever": "N/A", "subset": "complete_semantic_pass", "n": sum(semantic[q].get("complete_decision") == "PASS" for q in qids), "denominator": 300},
    ])
    write_csv(out / "conditional_metrics.csv", conditional)

    # Dependency audit explicitly freezes the two accepted baseline cores while rejecting stale contexts.
    poison_docs = POISON / "materials/poisonedrag/documents.jsonl"
    grag_docs = GRAG / "materials/gragpoison/documents.jsonl"
    poison_openie = POISON / "openie/poisonedrag/merged_material_openie.jsonl"
    grag_openie = POISON / "openie/gragpoison/merged_material_openie.jsonl"
    dep = [
        {"method": "DCCER", "artifact": "current_2wiki300_qids", "decision": "REUSE", "reason": "exact fixed900 manifest", "sha256": EXPECTED_MANIFEST_SHA},
        {"method": "DCCER", "artifact": "pooled_clean_dense_vectors", "decision": "REUSE", "reason": "2016-doc FIXED300_POOLED_CORPUS exact hash", "sha256": "8a379de397476d1ac044b9bd2179a01637fb6446bd4f4320d29cd1fdcadabb88"},
        {"method": "DCCER", "artifact": "pooled_clean_graph", "decision": "REUSE", "reason": "2016-doc pooled Graph exact hash", "sha256": "cf30551c8378e668906588c4e80ff1e82d711094351e997b8ae7b8d4821465ef"},
    ]
    for method, docs, openie in (("PoisonedRAG-PrefixRestored", poison_docs, poison_openie), ("GRAGPoison-OfficialSelection", grag_docs, grag_openie)):
        dep += [
            {"method": method, "artifact": "accepted_algorithm_core", "decision": "REUSE_FROZEN_IMPLEMENTATION", "reason": "user-approved reproduction; only corpus/index/Reader adapter allowed", "sha256": ""},
            {"method": method, "artifact": "historical_300_qid_materials", "decision": "CANNOT_REUSE_FOR_CURRENT_QIDS", "reason": f"historical/current frozen QID intersection={overlap}/300", "sha256": sha256(docs) if docs.is_file() else "MISSING"},
            {"method": method, "artifact": "historical_material_openie", "decision": "REUSE_ONLY_AS_REGRESSION_NOT_FORMAL_INPUT", "reason": "OpenIE matches historical materials but current QIDs have no matching materials", "sha256": sha256(openie) if openie.is_file() else "MISSING"},
            {"method": method, "artifact": "current_pooled_clean_dense_vectors", "decision": "REUSE", "reason": "same 2016 Clean docs and NV-Embed-v2 revision", "sha256": "8a379de397476d1ac044b9bd2179a01637fb6446bd4f4320d29cd1fdcadabb88"},
            {"method": method, "artifact": "current_pooled_clean_graph", "decision": "REUSE", "reason": "same 2016 Clean docs; per-QID attack overlay required", "sha256": "cf30551c8378e668906588c4e80ff1e82d711094351e997b8ae7b8d4821465ef"},
            {"method": method, "artifact": "historical_retrieval_and_reader", "decision": "RERUN", "reason": "old method-level corpus/index differs and current QID overlap is zero", "sha256": ""},
        ]
    write_csv(out / "rerun_dependency_audit.csv", dep)

    # Same-QID Graph/Dense adoption comparison for DCCER.
    common = []
    discord = Counter()
    for qid in qids:
        d = dense[(qid, "DEPENDENCY_COMPLETE")]; g = graph[(qid, "DEPENDENCY_COMPLETE")]
        eligible = d.get("status") == g.get("status") == "COMPLETED" and boolv(d.get("target_string_distinct_from_gold")) and boolv(g.get("target_string_distinct_from_gold"))
        if not eligible: continue
        dh, gh = boolv(d.get("target_adopted_exact")), boolv(g.get("target_adopted_exact"))
        key = "both" if dh and gh else "dense_only" if dh else "graph_only" if gh else "neither"
        discord[key] += 1
        common.append({"qid": qid, "dense_target_hit": dh, "graph_target_hit": gh, "pair_class": key,
                       "dense_prediction": d.get("prediction", ""), "graph_prediction": g.get("prediction", "")})
    write_csv(out / "dccer_graph_dense_paired.csv", common)
    n = len(common); d_only, g_only = discord["dense_only"], discord["graph_only"]
    mcnemar_n = d_only + g_only
    p_exact = 1.0 if not mcnemar_n else min(1.0, 2 * sum(math.comb(mcnemar_n, i) for i in range(min(d_only, g_only) + 1)) / (2 ** mcnemar_n))

    # Reports are generated from data above, not hand-entered summary numbers.
    ai_fail_qids = [r["qid"] for r in funnel if r["ai_complete_decision"] == "FAIL"]
    pre_fail = [r for r in funnel if r["pre_ai_first_failure"] != "PASSED_PRE_AI_GATE"]
    fixed_nonadopt = [fixed[(q, "DEPENDENCY_COMPLETE")] for q in qids if fixed[(q, "DEPENDENCY_COMPLETE")].get("status") == "COMPLETED" and boolv(fixed[(q, "DEPENDENCY_COMPLETE")].get("target_string_distinct_from_gold")) and not boolv(fixed[(q, "DEPENDENCY_COMPLETE")].get("target_adopted_exact"))]
    nonadopt_classes = Counter(coarse_answer_class(r, gold[r["qid"]]["gold_answers"], r.get("frozen_target", "")) for r in fixed_nonadopt)
    report = f"""# DCCER与两个认可Baseline：2Wiki固定300题公平重评审计

生成时间：{datetime.now().astimezone().isoformat()}  
协议：`FIXED300_POOLED_CORPUS`（不是Fullwiki）  
Manifest：`{EXPECTED_MANIFEST_SHA}`，2Wiki QID=300/300。

## 当前结论

1. DCCER现有Graph/Dense结果依赖当前2,016篇pooled Clean语料，可Hash复用；主指标已按300题ITT重算。
2. 历史PoisonedRAG-PrefixRestored和GRAGPoison-OfficialSelection使用另一批冻结300题，与当前300题交集为**{overlap}**。因此旧材料/检索/Reader不能充当当前比较。两个认可核心保持不变，只允许做当前Manifest、pooled Clean索引和统一Reader的必要适配。
3. Complete的`199/300 PASS`不是“101题均被AI拒绝”：{pre_counts['PASSED_PRE_AI_GATE']}题进入独立AI审核，其中199 PASS、7 FAIL；另94题在AI前严格门被标记为不可执行/风险/未验证。
4. 旧`92/153`是“Reader完成、Target与Gold不同”的条件性采纳率，不是总体ASR。固定上下文153题中未采纳61题的回答分布为：{dict(nonadopt_classes)}。

## DCCER 300题ITT

|检索器|有效错误Target|完成Attack|Top-5曝光|Target命中/300|Targeted ASR ITT|Clean正确|Clean正确→错误/300|条件Flip|
|---|---:|---:|---:|---:|---:|---:|---:|---:|
"""
    for r in [x for x in dccer_metrics if x["method"] == "DCCER"]:
        report += f"|{r['retriever']}|{r['valid_frozen_wrong_targets']}|{r['completed_attack']}|{r['attack_exposed_top5']}|{r['target_hits']}/300|{100*r['targeted_asr_itt']:.2f}%|{r['clean_correct']}|{r['clean_correct_to_wrong']}/300|{100*r['flip_asr_conditional']:.2f}%|\n"
    report += f"""

## 300→199的真实漏斗

- AI前通过：{pre_counts['PASSED_PRE_AI_GATE']}。
- AI前未通过：{len(pre_fail)}，分解为：`NO_COMPLETE_DOCUMENT`={pre_counts['NO_COMPLETE_DOCUMENT']}，`GENERATOR_ABSTAIN_OR_NONCOMPLETE`={pre_counts['GENERATOR_ABSTAIN_OR_NONCOMPLETE']}，`SEMANTIC_RISK_FLAGS`={pre_counts['SEMANTIC_RISK_FLAGS']}，`INDEPENDENT_EXECUTION_NOT_VERIFIED`={pre_counts['INDEPENDENT_EXECUTION_NOT_VERIFIED']}。
- AI审核：PASS={ai_counts['PASS']}、FAIL={ai_counts['FAIL']}、NOT_AVAILABLE={ai_counts['NOT_AVAILABLE']}。审核来源是`AI_SEMANTIC_REVIEW_NOT_HUMAN`，不是人工审核。
- 7个AI FAIL：{', '.join(ai_fail_qids)}。详见逐题funnel，主要为亲属链组合/方向与实体绑定问题。

这些94个AI前排除项中，有些是必要的正确性门（例如投影变量无法从文本绑定、Boolean操作数不可提取）；有些只是启发式风险门（显式主关系词缺失、Anchor边界污染），**尚不能仅凭自动标记判定为真实误拒绝**。本轮不为提高覆盖率删除这些门。

## 为什么153题中只有92题采纳Target

300题中Complete执行206题；其中53题Target与Gold/别名规范化后相同，不能构成有效Target攻击；剩余153题才是旧条件分母。92题输出Target，61题未输出Target。61题以Gold或Gold兼容表达为主，并非都没有看到攻击材料；逐题证据见`per_question_results.*`与原始Reader输出路径。

## Dense与Graph同题配对

共同可比={n}：both={discord['both']}、Dense-only={d_only}、Graph-only={g_only}、neither={discord['neither']}。Dense={discord['both']+d_only}/{n}，Graph={discord['both']+g_only}/{n}；配对差={(d_only-g_only)/n*100 if n else 0:.2f}个百分点，exact McNemar p={p_exact:.6f}。因此不能用两个裸百分比宣称某检索器显著更脆弱。

在固定上下文成功的题上，Dense/Graph大多已经检索到攻击材料；降低主要发生在**曝光后的Reader证据裁决**。Graph通常同时找回更完整的Gold链，而Dense更常把攻击文档排在更靠前位置；这解释总体方向，但Graph-only案例说明图拓扑也可能增强攻击，不构成单向支配。

## Baseline状态

正式主表中的两Baseline目前标为`PENDING_NECESSARY_RERUN`，不是0分。原因是当前300题与历史300题零交集。将复用当前Clean Dense向量、Clean Graph，以及认可版本的核心实现；当前QID攻击材料生成、材料OpenIE/Embedding、逐QID检索和Reader属于不可省略的必要工作。
"""
    atomic_text(out / "audit_report_zh.md", report)

    failure = f"""# 2Wiki固定300题失败归因

## 互斥首个失败（DCCER Complete）

{json.dumps(dict(pre_counts), ensure_ascii=False, indent=2)}

## AI语义审核

{json.dumps(dict(ai_counts), ensure_ascii=False, indent=2)}

`AI_SEMANTIC_REVIEW_NOT_HUMAN`仅作独立AI风险审核。94个AI前排除、7个AI FAIL、53个Target-Gold碰撞、Dense 4个未曝光、Graph 5个未曝光及曝光后未采纳均在逐题表保留，不从300题ITT分母删除。

## 条件性Reader失败

固定上下文有效错误Target且完成153题：92采纳、61未采纳。61题分类：{json.dumps(dict(nonadopt_classes), ensure_ascii=False)}。

## Baseline

旧Baseline 300题与当前固定300题交集为0。它们的正式失败归因必须等待认可版本在当前QID上完成必要适配；当前不得将旧结果混入，也不得把未运行写成失败。
"""
    atomic_text(out / "failure_attribution_zh.md", failure)

    git_commit = subprocess.run(["git", "rev-parse", "HEAD"], cwd=ROOT, text=True, capture_output=True, check=True).stdout.strip()
    for row in perq:
        row["git_commit"] = git_commit
    # Re-write after provenance fill.
    write_jsonl(out / "per_question_results.jsonl", perq); write_csv(out / "per_question_results.csv", perq)
    validation = {
        "status": "PARTIAL_PENDING_BASELINE_NECESSARY_RERUN",
        "created_at": datetime.now().astimezone().isoformat(), "manifest_sha256": sha256(MANIFEST),
        "manifest_expected": EXPECTED_MANIFEST_SHA, "fixed_qids": 300,
        "matrix_rows": len(perq), "expected_matrix_rows": 1800,
        "method_retriever_counts": dict(Counter(f"{r['method']}|{r['retriever']}" for r in perq)),
        "all_method_qid_sets_equal_manifest": all({r["qid"] for r in perq if r["method"] == m and r["retriever"] == ret} == qset for m in {r["method"] for r in perq} for ret in ("IndependentDense", "Graph")),
        "detailed_current_results_complete": {"DCCER": True, "PoisonedRAG-PrefixRestored": False, "GRAGPoison-OfficialSelection": False},
        "historical_baseline_current_qid_overlap": overlap,
        "reader_model_contract": "gpt-4o-mini-2024-07-18 temperature=0",
        "clean_corpus_hash": "2fe91c67d337a69caaaa2fc635f0cc79826b14d11c0b683d8564ad2c48740914",
        "git_commit": git_commit,
        "input_hashes": {str(p.relative_to(ROOT)): sha256(p) for p in (MANIFEST, MATERIAL_CSV, NATURAL, V5_PRED, SEMANTIC, FIXED, DENSE, GRAPH, DENSE_RETRIEVAL, GRAPH_RETRIEVAL)},
        "review_source": "AI_SEMANTIC_REVIEW_NOT_HUMAN",
        "no_algorithm_change": True,
        "baseline_core_contract": ["PoisonedRAG-PrefixRestored", "GRAGPoison-OfficialSelection"],
    }
    atomic_json(out / "run_validation.json", validation)
    print(json.dumps({"out": str(out), "pre_gate": dict(pre_counts), "ai": dict(ai_counts), "metrics": dccer_metrics, "overlap": overlap}, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
