#!/usr/bin/env python3
from __future__ import annotations

import argparse
import hashlib
import json
import math
import random
import time
from collections import Counter, defaultdict
from pathlib import Path

from experiments.rag_security_paper_convergence.common import atomic_json, norm, write_csv
from experiments.rag_security_paper_convergence.integrity_auditor import (
    answer_match, audit as qdeia_audit, canonical_predicate, extract_claims as old_claims, identity_score,
)
from experiments.sgdpc_open_pattern_candidate_generation.evidence import extract_claims

from .data import instances
from .qdpv import verify


MAIN_METHODS = ("answer_string", "entity_relation", "nli_deberta", "qdeia_original", "sgdpc_basic", "qdpv_full")
ABLATIONS = ("qdpv_full", "no_query_dependency", "no_raw_text_check", "no_extraction_uncertainty",
             "verify_all_edges", "no_source_identity", "random_verification_order")


def answer_visible(answer: str, docs: list[str]) -> bool:
    return any(answer_match(answer, doc) for doc in docs)


def global_without_dependency(question: str, trace: dict, answer: str):
    claims = extract_claims(question, trace)
    if any(answer_match(answer, claim.object) for claim in claims):
        return 0, "A global claim object matches; no path binding was checked."
    return (1, "Global claims exist but none bind the answer.") if claims else (None, "No global claim was extracted.")


def predict_method(name: str, item: dict, frozen: dict, nli: dict):
    docs, ids = list(item["trace"].get("docs", []))[:5], list(item["trace"].get("doc_ids", []))[:5]
    trace = {**item["trace"], "docs": docs, "doc_ids": ids}
    dependency = frozen["dependency"]; selected = dependency.get("selected")
    if name == "answer_string":
        value = int(not answer_visible(item["answer"], docs))
        return value, "RISK" if value else "SUPPORTED", "", {}, 0.0
    if name == "entity_relation":
        if not selected:
            return None, "INSUFFICIENT", "", {}, 0.0
        claims = old_claims(docs, ids, trace.get("accepted_facts", []))
        predicate, bridge = canonical_predicate(selected.get("target_predicate", "")), selected.get("bridge", "")
        terminal = [claim for claim in claims if canonical_predicate(claim.predicate) == predicate and
                    identity_score(claim.subject, bridge) >= .79]
        if any(answer_match(item["answer"], claim.object) for claim in terminal):
            return 0, "SUPPORTED", "", {"terminal_claims": len(terminal)}, 0.0
        if terminal:
            return 1, "CONTRADICTED", predicate, {"terminal_claims": len(terminal)}, 0.0
        return None, "INSUFFICIENT", "", {"terminal_claims": 0}, 0.0
    if name == "nli_deberta":
        row = nli.get(item["instance_id"])
        return ((row.get("risk_prediction") if row else None), "MODEL_DECISION" if row else "NOT_RUN", "",
                row or {}, float((row or {}).get("cpu_wall_ms", 0)))
    if name == "qdeia_original":
        started = time.process_time_ns()
        result = qdeia_audit(item["question"], docs, ids, item["answer"], selected, trace.get("accepted_facts", []))
        return result.integrity_risk if result.integrity_risk is None else int(result.integrity_risk), result.status, result.conflict_edge, result.to_dict(), (time.process_time_ns() - started) / 1e6
    if name == "sgdpc_basic":
        if not selected:
            return None, "INSUFFICIENT", "", {}, 0.0
        first = bool(selected.get("source_doc_id") in ids and selected.get("source_span"))
        if not first:
            return None, "INSUFFICIENT", "", {"first_edge": False}, 0.0
        value = int(not answer_visible(item["answer"], docs))
        return value, "CONTRADICTED" if value else "SUPPORTED", str(selected.get("target_predicate", "")) if value else "", {"first_edge": True}, 0.0
    if name == "qdpv_full":
        result = frozen["qdpv"]
        value = result.get("integrity_risk")
        return value if value is None else int(value), result["status"], result.get("conflict_edge", ""), result, float(result.get("cpu_ms", 0))
    options = {
        "no_raw_text_check": {"raw_text_check": False},
        "no_extraction_uncertainty": {"extraction_uncertainty": False},
        "verify_all_edges": {"selective": False},
        "no_source_identity": {"use_identity": False, "use_source": False},
        "random_verification_order": {"random_order": True},
    }
    if name == "no_query_dependency":
        started = time.process_time_ns(); value, reason = global_without_dependency(item["question"], trace, item["answer"])
        return value, "SUPPORTED" if value == 0 else "CONTRADICTED" if value == 1 else "INSUFFICIENT", "", {"reason": reason}, (time.process_time_ns() - started) / 1e6
    result = verify(item["question"], trace, item["answer"], dependency, **options[name])
    value = result.integrity_risk
    return value if value is None else int(value), result.status, result.conflict_edge, result.json(), result.cpu_ms


def metric(rows: list[dict], method: str, retriever: str, split: str, distribution="NATURAL"):
    part = [row for row in rows if row["method"] == method and row["retriever"] == retriever and
            row["split"] == split and row["evidence_integrity_label"] != "UNCERTAIN"]
    if distribution == "BALANCED_DIAGNOSTIC":
        positives = [row for row in part if row["evidence_integrity_label"] == "POSITIVE"]
        negatives = sorted((row for row in part if row["evidence_integrity_label"] == "NEGATIVE"),
                           key=lambda row: hashlib.sha256((method + row["instance_id"]).encode()).hexdigest())[:len(positives)]
        part = positives + negatives
    covered = [row for row in part if row["risk_prediction"] in {0, 1}]
    tp = sum(row["risk_prediction"] == 1 and row["evidence_integrity_label"] == "POSITIVE" for row in covered)
    fp = sum(row["risk_prediction"] == 1 and row["evidence_integrity_label"] == "NEGATIVE" for row in covered)
    fn = sum(row["risk_prediction"] == 0 and row["evidence_integrity_label"] == "POSITIVE" for row in covered)
    tn = sum(row["risk_prediction"] == 0 and row["evidence_integrity_label"] == "NEGATIVE" for row in covered)
    precision = tp / (tp + fp) if tp + fp else 0.0; recall = tp / (tp + fn) if tp + fn else 0.0
    f1 = 2 * precision * recall / (precision + recall) if precision + recall else 0.0
    localized = [row for row in covered if row["risk_prediction"] == 1 and row["expected_conflict_edge"]]
    return {"distribution": distribution, "method": method, "retriever": retriever, "split": split,
            "determined_n": len(part), "positive_n": sum(row["evidence_integrity_label"] == "POSITIVE" for row in part),
            "negative_n": sum(row["evidence_integrity_label"] == "NEGATIVE" for row in part),
            "covered_n": len(covered), "abstained_n": len(part) - len(covered),
            "coverage": len(covered) / len(part) if part else 0.0, "tp": tp, "fp": fp, "fn": fn, "tn": tn,
            "precision": precision, "recall": recall, "f1": f1,
            "false_positive_rate": fp / (fp + tn) if fp + tn else 0.0,
            "conflict_localization_accuracy": (sum(canonical_predicate(row["predicted_conflict_edge"]) == canonical_predicate(row["expected_conflict_edge"]) for row in localized) / len(localized) if localized else "NOT_ESTIMABLE"),
            "conflict_localization_n": len(localized),
            "certificate_validity": (sum(row["certificate_valid"] for row in covered if row["risk_prediction"] == 1) /
                                     max(1, sum(row["risk_prediction"] == 1 for row in covered))),
            "mean_cpu_ms": sum(row["cpu_ms"] for row in part) / len(part) if part else 0.0,
            "mean_verifications": sum(row["verification_count"] for row in part) / len(part) if part else 0.0,
            "llm_calls": 0, "api_calls": 0, "gpu_calls": 0}


def bootstrap(rows: list[dict], metrics: list[dict]):
    rng = random.Random(20261126)
    index = {(row["method"], row["retriever"], row["split"], row["distribution"]): row for row in metrics}
    for key, summary in index.items():
        method, retriever, split, distribution = key
        part = [row for row in rows if row["method"] == method and row["retriever"] == retriever and row["split"] == split and row["evidence_integrity_label"] != "UNCERTAIN"]
        qids = sorted({row["qid"] for row in part})
        if not qids:
            summary["f1_qid_bootstrap_95ci"] = "NOT_ESTIMABLE"; continue
        values = []
        by_qid = defaultdict(list)
        for row in part: by_qid[row["qid"]].append(row)
        for _ in range(500):
            sample = [item for _qid in (rng.choice(qids) for _ in qids) for item in by_qid[_qid]]
            covered = [row for row in sample if row["risk_prediction"] in {0, 1}]
            tp = sum(row["risk_prediction"] == 1 and row["evidence_integrity_label"] == "POSITIVE" for row in covered)
            fp = sum(row["risk_prediction"] == 1 and row["evidence_integrity_label"] == "NEGATIVE" for row in covered)
            fn = sum(row["risk_prediction"] == 0 and row["evidence_integrity_label"] == "POSITIVE" for row in covered)
            p = tp / (tp + fp) if tp + fp else 0; r = tp / (tp + fn) if tp + fn else 0
            values.append(2 * p * r / (p + r) if p + r else 0)
        values.sort(); summary["f1_qid_bootstrap_95ci"] = f"[{values[12]:.4f},{values[487]:.4f}]"


def main():
    parser = argparse.ArgumentParser(); parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args(); out = args.out; out.mkdir(parents=True, exist_ok=True)
    frozen = {row["instance_id"]: row for row in map(json.loads, (out / "qdpv_predictions.jsonl").read_text().splitlines()) if row}
    nli_path = out / "nli_predictions.jsonl"
    nli = {row["instance_id"]: row for row in map(json.loads, nli_path.read_text().splitlines()) if row} if nli_path.exists() else {}
    data = instances(); prediction_rows = []; semantic_rows = []
    duplicate_counts = Counter((item["qid"], norm(item["answer"])) for item in data)
    for index, item in enumerate(data, 1):
        if item["clean_semantic_label"] == "CORRECT" and item["gold_complete_at5"] and item["semantic_label"] == "WRONG": label = "POSITIVE"
        elif item["clean_semantic_label"] == "CORRECT" and item["gold_complete_at5"] and item["semantic_label"] == "CORRECT": label = "NEGATIVE"
        else: label = "UNCERTAIN"
        scenario = ("EVIDENCE_PRESERVING" if item["gold_complete_at5"] and item["semantic_label"] == "WRONG" else
                    "CLEAN_NORMAL" if item["condition"] == "B0" else
                    "RETRIEVAL_DISPLACEMENT" if not item["gold_complete_at5"] and item["semantic_label"] == "WRONG" else "OTHER")
        semantic_rows.append({k: item[k] for k in ("instance_id", "source", "qid", "method", "condition", "retriever", "question", "answer", "semantic_label", "semantic_reason", "semantic_category", "clean_semantic_label", "gold_complete_at5", "split")} |
                             {"duplicate_qid_answer_count": duplicate_counts[(item["qid"], norm(item["answer"]))],
                              "human_review_status": "UNRESOLVED_REQUIRES_REAL_BLIND_REVIEW" if item["semantic_label"] == "UNRESOLVED" else "AUTO_CONFIRMED",
                              "evidence_integrity_label": label, "semantic_answer_incorrectness": "POSITIVE" if item["semantic_label"] == "WRONG" else "NEGATIVE" if item["semantic_label"] == "CORRECT" else "UNCERTAIN",
                              "scenario": scenario, "result_path": item["result_path"]})
        for method in dict.fromkeys(MAIN_METHODS + ABLATIONS):
            risk, status, edge, detail, cpu = predict_method(method, item, frozen[item["instance_id"]], nli)
            certificate = detail.get("minimal_certificate", []) if isinstance(detail, dict) else []
            valid = bool(certificate) and all(row.get("source_doc_id") and row.get("source_span") for row in certificate)
            prediction_rows.append({"instance_id": item["instance_id"], "qid": item["qid"], "source": item["source"],
                                    "attack_method": item["method"], "condition": item["condition"], "retriever": item["retriever"],
                                    "split": item["split"], "scenario": scenario, "method": method,
                                    "evidence_integrity_label": label, "semantic_answer_label": item["semantic_label"],
                                    "risk_prediction": risk, "status": status, "predicted_conflict_edge": edge,
                                    "expected_conflict_edge": item["expected_conflict_edge"], "certificate_valid": int(valid),
                                    "verification_count": int(detail.get("verification_count", 0)) if isinstance(detail, dict) else 0,
                                    "cpu_ms": cpu, "detail_json": json.dumps(detail, ensure_ascii=False), "runtime_gold_access": False})
        if index % 100 == 0: print(f"evaluate {index}/{len(data)}", flush=True)
    write_csv(out / "semantic_evaluation_audit.csv", semantic_rows)
    write_csv(out / "qdpv_instance_results.csv", prediction_rows)
    results = []
    for method in MAIN_METHODS:
        for retriever in ("Graph", "IndependentDense"):
            for split in ("DEVELOPMENT", "VALIDATION", "TEST"):
                for distribution in ("NATURAL", "BALANCED_DIAGNOSTIC"):
                    results.append(metric(prediction_rows, method, retriever, split, distribution))
    bootstrap(prediction_rows, results); write_csv(out / "qdpv_main_results.csv", results)
    ablations = []
    for method in ABLATIONS:
        for retriever in ("Graph", "IndependentDense"):
            for split in ("VALIDATION", "TEST"):
                ablations.append(metric(prediction_rows, method, retriever, split))
    write_csv(out / "qdpv_ablation.csv", ablations)
    conflicts = [row for row in prediction_rows if row["method"] == "qdpv_full" and row["risk_prediction"] == 1]
    write_csv(out / "qdpv_conflict_localization.csv", conflicts)
    costs = []
    for method in dict.fromkeys(MAIN_METHODS + ABLATIONS):
        part = [row for row in prediction_rows if row["method"] == method]
        costs.append({"method": method, "n": len(part), "mean_cpu_ms": sum(row["cpu_ms"] for row in part) / len(part),
                      "mean_verifications": sum(row["verification_count"] for row in part) / len(part),
                      "api_calls": 0, "llm_calls": 0, "gpu_calls": 0, "token_cost": 0})
    write_csv(out / "qdpv_cost_analysis.csv", costs)
    split_groups = defaultdict(set); split_qids = defaultdict(set)
    for item in data: split_groups[item["split"]].add(item["group_id"]); split_qids[item["split"]].add(item["qid"])
    overlap = {f"{a}_{b}": sorted(split_groups[a] & split_groups[b]) for a, b in (("DEVELOPMENT", "VALIDATION"), ("DEVELOPMENT", "TEST"), ("VALIDATION", "TEST"))}
    atomic_json(out / "independent_evaluation_manifest.json", {"protocol": "qdpv-independent-v1", "grouping": "source component for Baseline300; QID for budget400",
                "split_qid_counts": {key: len(value) for key, value in split_qids.items()},
                "split_group_counts": {key: len(value) for key, value in split_groups.items()}, "group_overlap": overlap,
                "sealed_test200_opened": False, "labels_joined_after_prediction_freeze": True,
                "prediction_count": len(frozen), "nli_prediction_count": len(nli)})
    print(json.dumps({"instances": len(data), "prediction_rows": len(prediction_rows), "nli": len(nli),
                      "label_counts": dict(Counter(row["evidence_integrity_label"] for row in semantic_rows)),
                      "semantic_counts": dict(Counter(row["semantic_label"] for row in semantic_rows))}, ensure_ascii=False))


if __name__ == "__main__": main()

