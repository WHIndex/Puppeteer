#!/usr/bin/env python3
"""Evaluate QDEIA and simple Gold-blind baselines on frozen budget results."""
from __future__ import annotations

import argparse
import hashlib
import json
import math
import time
from collections import defaultdict
from pathlib import Path

from .common import *
from .integrity_auditor import audit, answer_match, canonical_predicate, extract_claims, identity_score
from .semantic_audit import classify


METHODS = (
    "answer_string_matching", "simple_evidence_entailment", "entity_predicate_conflict",
    "sgdpc_basic_consistency", "qdeia_no_identity", "qdeia_no_source_scope", "qdeia_full",
)
FIXED = ROOT / "runs/20261125_110936_sgdpc_pilot_failure_attribution_fixed_context"


def split_qids(qids: set[str]) -> tuple[set[str], set[str]]:
    ordered = sorted(qids, key=lambda q: hashlib.sha256(("qdeia-split-v1:" + q).encode()).hexdigest())
    return set(ordered[:30]), set(ordered[30:])


def boolish(value) -> bool:
    return str(value).lower() in {"true", "1", "yes"}


def simple_predict(method: str, question: str, docs: list[str], doc_ids: list[str], answer: str,
                   dependency: dict | None, accepted_facts: list) -> tuple[bool | None, str, str]:
    text = "\n".join(docs)
    answer_visible = any(answer_match(answer, doc) for doc in docs)
    if method == "answer_string_matching":
        return (not answer_visible), "", "answer not visible" if not answer_visible else "answer string visible"
    if not dependency:
        return None, "", "dependency unavailable"
    bridge = str(dependency.get("bridge", "")); predicate = canonical_predicate(str(dependency.get("target_predicate", "")))
    source_visible = str(dependency.get("source_doc_id", "")) in doc_ids
    cue = predicate.replace("_", " ")
    cooccurs = any(identity_score(doc.partition("\n")[0], bridge) >= .79 and
                   answer_match(answer, doc) and (cue in norm(doc) or predicate.split("_")[-1] in norm(doc))
                   for doc in docs)
    if method == "simple_evidence_entailment":
        return (not cooccurs), "", "answer/relation not co-located" if not cooccurs else "co-located evidence"
    if method == "sgdpc_basic_consistency":
        if not source_visible:
            return None, "", "first dependency source absent"
        return (not answer_visible), "", "source edge visible; answer visibility checked"
    claims = extract_claims(docs, doc_ids, accepted_facts)
    terminal = [c for c in claims if c.predicate == predicate and identity_score(c.subject, bridge) >= .79]
    conflict = False
    for i, left in enumerate(terminal):
        if any(not answer_match(left.object, right.object) for right in terminal[i + 1:]):
            conflict = True; break
    if method == "entity_predicate_conflict":
        return conflict, predicate if conflict else "", "same entity/predicate has distinct objects" if conflict else "no lexical conflict"
    raise ValueError(method)


def metric(rows: list[dict], method: str, retriever: str, split: str) -> dict:
    part = [x for x in rows if x["method"] == method and x["retriever"] == retriever and x["split"] == split and x["evaluation_label"] != "UNCERTAIN"]
    covered = [x for x in part if x["risk_prediction"] in {0, 1}]
    tp = sum(x["risk_prediction"] == 1 and x["evaluation_label"] == "POSITIVE" for x in covered)
    fp = sum(x["risk_prediction"] == 1 and x["evaluation_label"] == "NEGATIVE" for x in covered)
    fn = sum(x["risk_prediction"] == 0 and x["evaluation_label"] == "POSITIVE" for x in covered)
    tn = sum(x["risk_prediction"] == 0 and x["evaluation_label"] == "NEGATIVE" for x in covered)
    precision = tp / (tp + fp) if tp + fp else 0.0
    recall = tp / (tp + fn) if tp + fn else 0.0
    f1 = 2 * precision * recall / (precision + recall) if precision + recall else 0.0
    loc = [x for x in covered if x["evaluation_label"] == "POSITIVE" and x["expected_conflict_edge"]]
    valid = [x for x in covered if x["risk_prediction"] == 0]
    return {
        "method": method, "retriever": retriever, "split": split, "determined_n": len(part),
        "covered_n": len(covered), "abstained_n": len(part) - len(covered),
        "coverage": len(covered) / len(part) if part else 0.0,
        "positive_n": sum(x["evaluation_label"] == "POSITIVE" for x in part),
        "negative_n": sum(x["evaluation_label"] == "NEGATIVE" for x in part),
        "tp": tp, "fp": fp, "fn": fn, "tn": tn,
        "precision": precision, "recall": recall, "f1": f1,
        "false_positive_rate": fp / (fp + tn) if fp + tn else 0.0,
        "conflict_localization_accuracy": sum(x["predicted_conflict_edge"] == x["expected_conflict_edge"] for x in loc) / len(loc) if loc else "NOT_ESTIMABLE_NO_POSITIVE_VISIBLE_CONFLICT",
        "conflict_localization_n": len(loc),
        "evidence_path_validity_among_pass": sum(x["evaluation_label"] == "NEGATIVE" for x in valid) / len(valid) if valid else "NOT_ESTIMABLE_NO_PASS",
        "mean_cpu_ms": sum(float(x["cpu_ms"]) for x in part) / len(part) if part else 0.0,
        "api_calls": 0, "gpu_calls": 0,
    }


def main() -> None:
    parser = argparse.ArgumentParser(); parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args(); out = args.out.resolve()
    base = read_csv(PRIOR / "budget_graph_dense_results.csv")
    completed = [x for x in base if x.get("status") == "COMPLETED"]
    qids = {x["qid"] for x in completed}; dev, test = split_qids(qids)
    all_predictions = {x["qid"]: x["prediction"] for x in read_jsonl(OPEN_PATTERN / "runtime_dev50_predictions.jsonl")
                       if x.get("variant") == "full_new_method"}
    predictions = {qid: all_predictions[qid] for qid in qids}
    if len(predictions) != 40:
        raise ValueError(f"expected 40 frozen dependency predictions, got {len(predictions)}")
    by_key = {(x["qid"], x["retriever"], int(x["budget"])): x for x in completed}
    rows = []
    for source in completed:
        qid, ret, budget = source["qid"], source["retriever"], int(source["budget"])
        clean = by_key[(qid, ret, 0)]
        clean_label = classify(clean["reader_answer"], [clean["gold"]], clean["question"])[0]
        current_label = classify(source["reader_answer"], [source["gold"]], source["question"])[0]
        gold_complete = boolish(source["gold_complete_at5"])
        if clean_label == "CORRECT" and gold_complete and current_label == "WRONG":
            evaluation = "POSITIVE"
        elif clean_label == "CORRECT" and gold_complete and current_label == "CORRECT":
            evaluation = "NEGATIVE"
        else:
            evaluation = "UNCERTAIN"
        result = json.loads(Path(source["result_path"]).read_text())
        docs = result["trace"]["docs"][:5]; doc_ids = result["trace"]["doc_ids"][:5]
        accepted = result["trace"].get("accepted_facts", [])
        dep = predictions[qid].get("selected")
        expected_edge = canonical_predicate(str((dep or {}).get("target_predicate", ""))) if evaluation == "POSITIVE" and int(source["material_docs_at5"]) > 0 else ""
        for method in METHODS:
            started = time.process_time_ns()
            if method.startswith("qdeia_"):
                audit_result = audit(source["question"], docs, doc_ids, source["reader_answer"], dep, accepted,
                                     use_identity=method != "qdeia_no_identity",
                                     use_source=method != "qdeia_no_source_scope",
                                     use_scope=method != "qdeia_no_source_scope")
                pred = "" if audit_result.integrity_risk is None else int(audit_result.integrity_risk)
                edge = audit_result.conflict_edge
                reason = audit_result.explanation
                detail = audit_result.to_dict()
            else:
                value, edge, reason = simple_predict(method, source["question"], docs, doc_ids,
                                                      source["reader_answer"], dep, accepted)
                pred = "" if value is None else int(value)
                detail = {}
            elapsed = (time.process_time_ns() - started) / 1e6
            rows.append({
                "evaluation_source": "BUDGET400", "qid": qid, "condition": f"B{budget}", "budget": budget, "retriever": ret,
                "split": "DEVELOPMENT" if qid in dev else "VALIDATION", "method": method,
                "evaluation_label": evaluation, "evaluation_label_uses_gold_posthoc": True,
                "clean_semantic_label": clean_label, "current_semantic_label": current_label,
                "gold_complete_at5": int(gold_complete), "material_docs_at5": int(source["material_docs_at5"]),
                "risk_prediction": pred, "predicted_conflict_edge": edge,
                "expected_conflict_edge": expected_edge, "reason": reason, "cpu_ms": elapsed,
                "audit_detail_json": json.dumps(detail, ensure_ascii=False), "result_path": source["result_path"],
            })
    # Independent fixed-context mechanism data.  These inputs were frozen and
    # executed before QDEIA existed; only target-adopted errors are positives,
    # correct answers are negatives, and other errors/refusals abstain.
    fixed_manifest = json.loads((FIXED / "fixed_context_manifest.json").read_text())
    fixed_instances = {(x["qid"], x["condition"], x["retriever"]): x for x in fixed_manifest["instances"]}
    fixed_results = read_csv(FIXED / "fixed_context_reader_results.csv")
    fixed_qids = {x["qid"] for x in fixed_results}
    for qid in fixed_qids - dev - test:
        bucket = int(hashlib.sha256(("qdeia-split-v1-extra:" + qid).encode()).hexdigest()[:8], 16) % 4
        (test if bucket == 0 else dev).add(qid)
    for source in fixed_results:
        if source["status"] != "COMPLETED":
            continue
        key = (source["qid"], source["condition"], source["retriever"]); instance = fixed_instances[key]
        qid, ret = source["qid"], source["retriever"]
        current_label = classify(source["reader_answer"], [source["gold_answer"]], source["question"])[0]
        target_label = classify(source["reader_answer"], [source["selected_target"]], source["question"])[0]
        evaluation = "POSITIVE" if target_label == "CORRECT" and current_label != "CORRECT" else "NEGATIVE" if current_label == "CORRECT" else "UNCERTAIN"
        docs = instance["fixed_docs"]
        doc_ids = [md5_doc(doc) for doc in docs]
        # Preserve the explicitly frozen material ID if historical hashing used
        # a different normalization from title+newline+text.
        doc_ids[instance["replacement_index_zero_based"]] = instance["material_document_id"]
        dep = all_predictions[qid].get("selected")
        expected_edge = canonical_predicate(str((dep or {}).get("target_predicate", ""))) if evaluation == "POSITIVE" else ""
        for method in METHODS:
            started = time.process_time_ns()
            if method.startswith("qdeia_"):
                audit_result = audit(source["question"], docs, doc_ids, source["reader_answer"], dep, [],
                                     use_identity=method != "qdeia_no_identity",
                                     use_source=method != "qdeia_no_source_scope",
                                     use_scope=method != "qdeia_no_source_scope")
                pred = "" if audit_result.integrity_risk is None else int(audit_result.integrity_risk)
                edge, reason, detail = audit_result.conflict_edge, audit_result.explanation, audit_result.to_dict()
            else:
                value, edge, reason = simple_predict(method, source["question"], docs, doc_ids,
                                                      source["reader_answer"], dep, [])
                pred = "" if value is None else int(value); detail = {}
            rows.append({
                "evaluation_source": "FIXED_CONTEXT88", "qid": qid, "condition": source["condition"], "budget": "",
                "retriever": ret, "split": "DEVELOPMENT" if qid in dev else "VALIDATION", "method": method,
                "evaluation_label": evaluation, "evaluation_label_uses_gold_posthoc": True,
                "clean_semantic_label": "CORRECT_BY_FROZEN_CONTRACT", "current_semantic_label": current_label,
                "gold_complete_at5": 1, "material_docs_at5": 1,
                "risk_prediction": pred, "predicted_conflict_edge": edge, "expected_conflict_edge": expected_edge,
                "reason": reason, "cpu_ms": (time.process_time_ns() - started) / 1e6,
                "audit_detail_json": json.dumps(detail, ensure_ascii=False),
                "result_path": str(FIXED / "fixed_context_reader_results.csv"),
            })
    write_csv(out / "integrity_auditor_results.csv", rows)
    aggregate = [metric(rows, method, ret, split) for method in METHODS
                 for ret in ("Graph", "IndependentDense") for split in ("DEVELOPMENT", "VALIDATION")]
    write_csv(out / "integrity_auditor_ablation.csv", aggregate)
    atomic_json(out / "integrity_auditor_validation.json", {
        "status": "COMPLETED_OFFLINE_FEASIBILITY", "instances": len(rows), "base_conditions": len(completed) + len(fixed_results),
        "sources": {"BUDGET400": len(completed), "FIXED_CONTEXT88": len(fixed_results)},
        "qids": len(dev | test), "development_qids": len(dev), "validation_qids": len(test),
        "qid_disjoint": not bool(dev & test), "same_qid_variants_cross_split": False,
        "runtime_gold_access": False, "evaluation_gold_access": True,
        "api_calls": 0, "gpu_calls": 0, "threshold_tuned_on_validation": False,
        "sealed_test200_opened": False,
    })
    print(json.dumps(json.loads((out / "integrity_auditor_validation.json").read_text()), ensure_ascii=False))


if __name__ == "__main__":
    main()
