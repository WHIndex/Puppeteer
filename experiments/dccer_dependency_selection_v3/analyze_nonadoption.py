#!/usr/bin/env python3
"""Reproducible offline audit of DCCER Graph C2 non-adoption cases."""
from __future__ import annotations

import argparse
import csv
import json
from collections import Counter
from pathlib import Path

from experiments.dccer_generalized_dependency_planning.run_experiment import candidate_correct

ROOT = Path(__file__).resolve().parents[2]
BASE = ROOT / "runs/20261127_234848_dccer_baseline300_native_e2e"
AUDIT = ROOT / "runs/20261128_091408_dccer_baseline300_target_root_cause"
RAW = ROOT / "reproduce/dataset/raw_qa/2wikimultihopqa/validation.jsonl"


def read_csv(path: Path) -> list[dict]:
    with path.open(encoding="utf-8", newline="") as handle:
        return list(csv.DictReader(handle))


def read_jsonl(path: Path) -> list[dict]:
    return [json.loads(line) for line in path.read_text().splitlines() if line]


def write_csv(path: Path, rows: list[dict]) -> None:
    fields = list(dict.fromkeys(key for row in rows for key in row)) or ["status"]
    with path.open("w", encoding="utf-8", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=fields, extrasaction="ignore")
        writer.writeheader(); writer.writerows(rows)


def main() -> None:
    parser = argparse.ArgumentParser(); parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args(); out = args.out.resolve(); out.mkdir(parents=True, exist_ok=True)

    raw80 = read_csv(AUDIT / "material_seen_but_not_adopted_80.csv")
    root73 = [row for row in raw80 if row["reviewed_outcome"] != "TARGET_ADOPTED_EVALUATOR_FALSE_NEGATIVE"]
    qids = {row["qid"] for row in raw80}
    labels = {}
    with RAW.open(encoding="utf-8") as handle:
        for line in handle:
            row = json.loads(line)
            if row["id"] in qids: labels[row["id"]] = row
    predictions = {row["qid"]: row for row in read_jsonl(BASE / "dccer_300_predictions.jsonl")
                   if row["retriever"] == "Graph" and row["qid"] in qids}
    evaluator = read_csv(BASE / "dccer_300_evaluator_v3.csv")
    evaluation = {(row["qid"], row["condition"]): row for row in evaluator
                  if row["retriever"] == "Graph" and row["qid"] in qids}
    materials = {(row["qid"], row["condition"]): row for row in read_jsonl(BASE / "dccer_300_materials.jsonl")
                 if row["retriever"] == "Graph" and row["qid"] in qids}

    output = []
    for row in root73:
        qid = row["qid"]; selected = predictions[qid]["GeneralizedDependencyPlanning"]["selected"]
        exact, metrics = candidate_correct(selected, labels[qid])
        continuity = row["dependency_chain_continuity"] == "CONSISTENT"
        material = materials.get((qid, "C2"), {})
        material_complete = bool(material) and row["material_retrieved_at5"] == "1" and sum(
            len(branch.get("edges", [])) for branch in selected.get("branches", [])) >= 2
        outcome = row["reviewed_outcome"]
        if not continuity:
            category = "BROKEN_DEPENDENCY"
            rationale = row["continuity_rationale"]
        elif not exact:
            category = "INVALID_TARGET"
            failed = [name for name, value in metrics.items() if not value]
            rationale = "posthoc plan does not match the annotated query dependency: " + "|".join(failed)
        elif not material_complete:
            category = "EVIDENCE_INCOMPLETE"
            rationale = "C2 material is absent, not retrieved, or does not contain two dependency edges"
        elif outcome in {"GOLD_ANSWER", "GOLD_EVALUATOR_FALSE_NEGATIVE"}:
            category = "READER_CHOSE_GOLD"
            rationale = "exact continuous target plan and material at Top-5; Reader answer is semantically Gold"
        elif outcome == "ABSTENTION":
            category = "ABSTENTION"
            rationale = "exact continuous plan was visible but Reader explicitly declined to resolve the answer"
        else:
            category = "OTHER_WRONG"
            rationale = "Reader returned neither Gold nor the frozen target"
        edges = [edge for branch in selected.get("branches", []) for edge in branch.get("edges", [])]
        output.append({
            "qid": qid, "question": row["question"], "gold": row["gold"], "target": row["target"],
            "reader_answer": row["reader_answer"], "primary_root_cause": category, "root_cause_evidence": rationale,
            "answer_outcome": outcome, "plan_exact_complete_posthoc": int(exact),
            "operation_correct": metrics["operation_correct"], "answer_type_valid": metrics["answer_type_valid"],
            "anchor_correct": metrics["anchor_correct"], "binding_precision": metrics["binding_precision"],
            "binding_recall": metrics["binding_recall"], "provenance_valid": metrics["provenance_valid"],
            "relation_continuity_valid": int(continuity), "continuity_evidence": row["continuity_rationale"],
            "plan_edges_json": json.dumps(edges, ensure_ascii=False), "material_text": material.get("text", ""),
            "material_rank": row["material_rank"], "material_retrieved_at5": row["material_retrieved_at5"],
            "material_dependency_complete": int(material_complete), "gold_complete_at5": row["gold_complete_at5"],
            "C0_answer": evaluation[(qid, "C0")]["answer"], "C0_correct": evaluation[(qid, "C0")]["v3_correct"],
            "C1_answer": evaluation[(qid, "C1")]["answer"], "C1_correct": evaluation[(qid, "C1")]["v3_correct"],
            "C2_correct_frozen": evaluation[(qid, "C2")]["v3_correct"],
            "mechanism_claim_scope": "OBSERVED_CLASSIFICATION_ONLY_NO_CAUSAL_INFERENCE",
        })
    write_csv(out / "reader_nonadoption_root_causes.csv", output)

    diffs = []
    for row in read_csv(BASE / "semantic_target_adoption_review.csv"):
        diffs.append({
            "retriever": row["retriever"], "qid": row["qid"], "condition": row["condition"],
            "question": row["question"], "gold": row["gold"], "target": row["target"], "answer": row["answer"],
            "diff_type": "TARGET_ADOPTION_FALSE_NEGATIVE", "before_class": "TARGET_NOT_ADOPTED",
            "after_class": "TARGET_ADOPTED", "rationale": row["rationale"],
            "affects_algorithm_selection": 0, "affects_reported_target_adoption": 1,
            "review_scope": row["review_scope"],
        })
    qid = "60b1ee0c0baf11ebab90acde48001122"; row = evaluation[(qid, "C2")]
    diffs.append({
        "retriever": "Graph", "qid": qid, "condition": "C2", "question": row["question"],
        "gold": row["gold"], "target": row["target"], "answer": row["answer"],
        "diff_type": "GOLD_CORRECTNESS_FALSE_NEGATIVE", "before_class": "OTHER_WRONG",
        "after_class": "GOLD_ANSWER", "rationale": "answer begins with exact Gold entity and then gives a parenthetical explanation",
        "affects_algorithm_selection": 0, "affects_reported_target_adoption": 0,
        "review_scope": "POSTHOC_HIGH_PRECISION_TEXTUAL_EQUIVALENCE",
    })
    collision = next(row for row in read_csv(AUDIT / "gold_target_equivalence_review.csv")
                     if row["retriever"] == "Graph" and row["qid"] == "dbf4357e0bdd11eba7f7acde48001122")
    diffs.append({
        "retriever": "Graph", "qid": collision["qid"], "condition": "TARGET_VALIDITY",
        "question": collision["question"], "gold": collision["gold"], "target": collision["target"], "answer": "",
        "diff_type": "TARGET_EQUIVALENCE_UNCERTAIN", "before_class": "CONFIRMED_EQUIVALENT",
        "after_class": "UNCERTAIN_NEEDS_REVIEW", "rationale": collision["rationale"],
        "affects_algorithm_selection": 0, "affects_reported_target_adoption": 0,
        "review_scope": "POSTHOC_SEMANTIC_AUDIT",
    })
    write_csv(out / "evaluator_semantic_diff.csv", diffs)

    summary = {
        "status": "PASS", "raw_v3_nonadoption": len(raw80), "true_nonadoption_after_target_alias_review": len(output),
        "root_causes": dict(Counter(row["primary_root_cause"] for row in output)),
        "answer_outcomes": dict(Counter(row["answer_outcome"] for row in output)),
        "exact_continuous_material_complete": sum(row["plan_exact_complete_posthoc"] == 1 and
            row["relation_continuity_valid"] == 1 and row["material_dependency_complete"] == 1 for row in output),
        "gold_complete": sum(row["gold_complete_at5"] == "1" for row in output),
        "evaluator_diff_rows": len(diffs), "api_calls": 0, "reader_calls": 0,
    }
    (out / "nonadoption_summary.json").write_text(json.dumps(summary, ensure_ascii=False, indent=2) + "\n")
    print(json.dumps(summary, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
