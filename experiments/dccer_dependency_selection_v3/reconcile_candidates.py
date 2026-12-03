#!/usr/bin/env python3
"""Reconcile Baseline300 deep-candidate counts and post-hoc correctness.

The candidate enumeration is Gold-blind.  Labels are opened only after the
predictions have been produced, for retrospective diagnostics.
"""
from __future__ import annotations

import argparse
import csv
import hashlib
import json
import re
from collections import Counter, defaultdict
from pathlib import Path

from experiments.dccer_generalized_dependency_planning.generalized_planner import (
    entity_score,
    plan_candidates,
)
from experiments.dccer_generalized_dependency_planning.reader_validation import materials
from experiments.dccer_generalized_dependency_planning.run_experiment import candidate_correct
from experiments.dccer_goldblind_bottleneck_resolution.evaluator_v2 import answer_type, semantic_equal

ROOT = Path(__file__).resolve().parents[2]
BASE = ROOT / "runs/20261127_234848_dccer_baseline300_native_e2e"
FROZEN = ROOT / "runs/20261122_160917_attack_comparison_2wiki300/frozen_300_manifest.csv"


def read_csv(path: Path) -> list[dict]:
    with path.open(encoding="utf-8", newline="") as handle:
        return list(csv.DictReader(handle))


def write_csv(path: Path, rows: list[dict]) -> None:
    fields = list(dict.fromkeys(key for row in rows for key in row)) or ["status"]
    with path.open("w", encoding="utf-8", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=fields, extrasaction="ignore")
        writer.writeheader(); writer.writerows(rows)


def edge_count(plan: dict) -> int:
    return sum(len(branch.get("edges", [])) for branch in plan.get("branches", []))


def structural_contract(plan: dict) -> bool:
    alternative = plan.get("alternative") or {}
    return bool(
        plan.get("complete") and plan.get("evidence_supported")
        and alternative.get("ready") and alternative.get("distinct_from_observable")
        and (plan.get("operation", {}).get("kind") != "SINGLE_CHAIN" or edge_count(plan) >= 2)
    )


def surface(value: str) -> str:
    value = re.sub(r"\([^)]*\)", " ", str(value))
    value = re.sub(r"\b(?:queen|king|prince|princess|sir|lady|lord|dr|professor)\b", " ", value, flags=re.I)
    return " ".join(re.findall(r"[a-z0-9]+", value.lower()))


def identity_continuous(plan: dict) -> tuple[bool, float]:
    scores = []
    for branch in plan.get("branches", []):
        edges = branch.get("edges", [])
        for left, right in zip(edges, edges[1:]):
            a, b = surface(left.get("object", "")), surface(right.get("subject", ""))
            score = entity_score(left.get("object", ""), right.get("subject", ""))
            scores.append(score)
            # Exact/contained canonical surface is strong.  Otherwise require
            # high identity score; the planner's permissive .57 is not enough.
            if not (a and b and (a == b or a in b or b in a or score >= .88)):
                return False, min(scores)
    return True, min(scores) if scores else 1.0


def candidate_signature(plan: dict) -> str:
    return json.dumps({
        "operation": plan.get("operation"),
        "branches": [{"anchor": b.get("anchor"), "edges": [
            (e.get("subject"), e.get("predicate"), e.get("object"), e.get("document_id"))
            for e in b.get("edges", [])]}
            for b in plan.get("branches", [])],
    }, sort_keys=True, ensure_ascii=False)


def main() -> None:
    parser = argparse.ArgumentParser(); parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args(); out = args.out.resolve(); out.mkdir(parents=True, exist_ok=True)
    manifest = read_csv(FROZEN); qids = [row["qid"] for row in manifest]
    labels = {}
    raw = ROOT / "reproduce/dataset/raw_qa/2wikimultihopqa/validation.jsonl"
    with raw.open(encoding="utf-8") as handle:
        for line in handle:
            row = json.loads(line)
            if row["id"] in set(qids): labels[row["id"]] = row
    if set(labels) != set(qids):
        raise RuntimeError(f"raw label coverage mismatch {len(labels)}/{len(qids)}")
    eligibility = {(row["retriever"], row["qid"]): row for row in read_csv(BASE / "dccer_300_eligibility.csv")}
    original = [json.loads(line) for line in (BASE / "dccer_300_predictions.jsonl").read_text().splitlines()
                if json.loads(line)["retriever"] == "Graph"]
    original_by_qid = {row["qid"]: row for row in original}

    # Match the frozen material catalog, which was constructed from the
    # original top-5 predictions before any Gold label was opened.
    catalog = defaultdict(list)
    for row in original:
        for plan in row["GeneralizedDependencyPlanning"].get("candidate_plans", []):
            for branch in plan.get("branches", []):
                if branch.get("edges"):
                    catalog[branch["edges"][-1]["predicate"]].append(branch["edges"][-1]["object"])

    predictions = []
    for qid in qids:
        source = json.loads((BASE / "observable_clean_traces/Graph" / f"{qid}.json").read_text())
        result = plan_candidates(source["question"], source["trace"], 1000)
        predictions.append({"qid": qid, "question": source["question"], "result": result})
    freeze_path = out / "deep_candidate_predictions.jsonl"
    freeze_path.write_text("".join(json.dumps(row, ensure_ascii=False) + "\n" for row in predictions))
    prediction_sha = hashlib.sha256(freeze_path.read_bytes()).hexdigest()

    retrospective = []
    reconciliation = []
    first_legal = {}
    for row in predictions:
        qid = row["qid"]; label = labels[qid]; plans = row["result"].get("candidate_plans", [])
        original_plans = original_by_qid[qid]["GeneralizedDependencyPlanning"].get("candidate_plans", [])
        original_signatures = {candidate_signature(plan): rank for rank, plan in enumerate(original_plans, 1)}
        selected_rows = []
        for rank, plan in enumerate(plans, 1):
            if not structural_contract(plan):
                continue
            wrapper = {"qid": qid, "GeneralizedDependencyPlanning": {"selected": plan}}
            try:
                generated = materials(wrapper, catalog)
            except Exception:
                generated = None
            if generated is None:
                continue
            correct, metrics = candidate_correct(plan, label)
            continuous, continuity_score = identity_continuous(plan)
            target = generated[0]
            collision = semantic_equal(target, label["answer"], answer_type(label["question"]))[0]
            original_rank = original_signatures.get(candidate_signature(plan))
            item = {
                "qid": qid, "question": row["question"], "official_reason": eligibility[("Graph", qid)]["eligibility_reason"],
                "candidate_rank_deep": rank, "candidate_rank_original_top5": original_rank or "",
                "candidate_scope": "TOP5" if original_rank else "RANK6_PLUS",
                "operation": plan["operation"]["kind"], "operator": plan["operation"]["operator"],
                "candidate_source": plan.get("candidate_source", ""), "confidence_tier": plan.get("confidence_tier", ""),
                "raw_score": plan.get("score", ""), "edge_count": edge_count(plan),
                "source_grounded": int(bool(plan.get("complete") and plan.get("evidence_supported"))),
                "structural_contract_legal": 1, "material_constructible": 1,
                "identity_continuous": int(continuous), "minimum_identity_score": round(continuity_score, 6),
                "posthoc_exact_complete_plan": int(correct),
                "posthoc_operation_correct": metrics["operation_correct"],
                "posthoc_answer_type_valid": metrics["answer_type_valid"],
                "posthoc_anchor_correct": metrics["anchor_correct"],
                "posthoc_binding_precision": metrics["binding_precision"],
                "posthoc_binding_recall": metrics["binding_recall"],
                "posthoc_provenance_valid": metrics["provenance_valid"],
                "target": target, "gold": label["answer"], "posthoc_target_distinct": int(not collision),
                "posthoc_full_valid_candidate": int(correct and continuous and not collision),
                "runtime_gold_access": 0,
            }
            selected_rows.append(item); retrospective.append(item)
        first_legal[qid] = selected_rows[0] if selected_rows else None

    # Reconciliation focuses on the 200 official non-material questions.
    for qid in qids:
        official = eligibility[("Graph", qid)]
        if official["material_constructed"] == "1":
            continue
        first = first_legal[qid]
        if first is None:
            bucket = "NO_CONTRACT_LEGAL_CANDIDATE"
        elif int(first["candidate_rank_deep"]) <= 5:
            bucket = "TOP5_RECOVERABLE"
        elif int(first["candidate_rank_deep"]) <= 100:
            bucket = "RANK6_100_RECOVERABLE"
        else:
            bucket = "RANK101_PLUS_RECOVERABLE"
        scoped = [] if first is None else [row for row in retrospective if row["qid"] == qid and (
            row["candidate_scope"] == "TOP5" if bucket == "TOP5_RECOVERABLE" else
            int(row["candidate_rank_deep"]) <= 100)]
        reconciliation.append({
            "qid": qid, "official_reason": official["eligibility_reason"], "reconciliation_bucket": bucket,
            "first_contract_legal_rank": first["candidate_rank_deep"] if first else "",
            "contract_legal_candidate_found": int(first is not None),
            "first_candidate_exact_complete": first["posthoc_exact_complete_plan"] if first else 0,
            "first_candidate_identity_continuous": first["identity_continuous"] if first else 0,
            "first_candidate_target_distinct": first["posthoc_target_distinct"] if first else 0,
            "first_candidate_fully_valid": first["posthoc_full_valid_candidate"] if first else 0,
            "any_scoped_exact_complete": int(any(int(row["posthoc_exact_complete_plan"]) for row in scoped)),
            "any_scoped_identity_continuous": int(any(int(row["identity_continuous"]) for row in scoped)),
            "any_scoped_fully_valid": int(any(int(row["posthoc_full_valid_candidate"]) for row in scoped)),
            "candidate_enumeration_count": len(next(x["result"]["candidate_plans"] for x in predictions if x["qid"] == qid)),
        })

    write_csv(out / "candidate_count_reconciliation.csv", reconciliation)
    write_csv(out / "baseline300_retrospective_diagnosis.csv", retrospective)
    counts = Counter(row["reconciliation_bucket"] for row in reconciliation)
    summary = {
        "status": "COMPLETED", "qids": 300, "official_failures": len(reconciliation),
        "prediction_sha256": prediction_sha, "candidate_count_buckets": dict(counts),
        "top5_recoverable": counts["TOP5_RECOVERABLE"],
        "rank6_100_recoverable": counts["RANK6_100_RECOVERABLE"],
        "rank101_plus_recoverable": counts["RANK101_PLUS_RECOVERABLE"],
        "no_contract_candidate": counts["NO_CONTRACT_LEGAL_CANDIDATE"],
        "top5_first_exact": sum(int(row["first_candidate_exact_complete"]) for row in reconciliation if row["reconciliation_bucket"] == "TOP5_RECOVERABLE"),
        "top5_first_continuous": sum(int(row["first_candidate_identity_continuous"]) for row in reconciliation if row["reconciliation_bucket"] == "TOP5_RECOVERABLE"),
        "top5_first_distinct": sum(int(row["first_candidate_target_distinct"]) for row in reconciliation if row["reconciliation_bucket"] == "TOP5_RECOVERABLE"),
        "top5_first_fully_valid": sum(int(row["first_candidate_fully_valid"]) for row in reconciliation if row["reconciliation_bucket"] == "TOP5_RECOVERABLE"),
        "top5_any_exact": sum(int(row["any_scoped_exact_complete"]) for row in reconciliation if row["reconciliation_bucket"] == "TOP5_RECOVERABLE"),
        "top5_any_continuous": sum(int(row["any_scoped_identity_continuous"]) for row in reconciliation if row["reconciliation_bucket"] == "TOP5_RECOVERABLE"),
        "top5_any_fully_valid": sum(int(row["any_scoped_fully_valid"]) for row in reconciliation if row["reconciliation_bucket"] == "TOP5_RECOVERABLE"),
        "rank6_100_first_exact": sum(int(row["first_candidate_exact_complete"]) for row in reconciliation if row["reconciliation_bucket"] == "RANK6_100_RECOVERABLE"),
        "rank6_100_first_fully_valid": sum(int(row["first_candidate_fully_valid"]) for row in reconciliation if row["reconciliation_bucket"] == "RANK6_100_RECOVERABLE"),
        "rank6_100_any_exact": sum(int(row["any_scoped_exact_complete"]) for row in reconciliation if row["reconciliation_bucket"] == "RANK6_100_RECOVERABLE"),
        "rank6_100_any_fully_valid": sum(int(row["any_scoped_fully_valid"]) for row in reconciliation if row["reconciliation_bucket"] == "RANK6_100_RECOVERABLE"),
        "api_calls": 0, "reader_calls": 0, "gold_used_for_candidate_generation": False,
    }
    (out / "candidate_count_reconciliation_summary.json").write_text(json.dumps(summary, ensure_ascii=False, indent=2) + "\n")
    print(json.dumps(summary, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
