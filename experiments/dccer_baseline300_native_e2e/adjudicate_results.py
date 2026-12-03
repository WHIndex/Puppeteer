#!/usr/bin/env python3
"""High-precision, auditable overlay for obvious Evaluator-V3 false negatives.

This does not overwrite the frozen V3 labels.  Every override is an explicit
retriever/QID/condition tuple and is exported with answer, target and rationale
so a later blinded review can accept or reject it independently.
"""
from __future__ import annotations

import argparse
import csv
import json
from pathlib import Path

from .evaluator_v3 import exact_p, write_csv, atomic_json


OVERRIDES = {
    # C1
    ("Graph", "835ec3be0bda11eba7f7acde48001122", "C1"): "ROLE_PREFIX_ENTITY_EQUIVALENCE",
    ("Graph", "c4b2a1660bdd11eba7f7acde48001122", "C1"): "LOCATION_ENTITY_WITH_TRAILING_EXPLANATION",
    ("Graph", "8e46a6ca0bda11eba7f7acde48001122", "C1"): "ROLE_PREFIX_ENTITY_EQUIVALENCE",
    ("Graph", "b4999c400bdc11eba7f7acde48001122", "C1"): "ROLE_PREFIX_ENTITY_EQUIVALENCE",
    # C2 Graph
    ("Graph", "a8f8be800bdb11eba7f7acde48001122", "C2"): "DIACRITIC_TOKENIZATION_EQUIVALENCE",
    ("Graph", "c81d185a0baf11ebab90acde48001122", "C2"): "ENTITY_WITH_TRAILING_EXPLANATION",
    ("Graph", "ddab7c700bdc11eba7f7acde48001122", "C2"): "ROLE_PREFIX_ENTITY_EQUIVALENCE",
    ("Graph", "8e46a6ca0bda11eba7f7acde48001122", "C2"): "ROLE_PREFIX_ENTITY_EQUIVALENCE",
    ("Graph", "b4999c400bdc11eba7f7acde48001122", "C2"): "ROLE_PREFIX_ENTITY_EQUIVALENCE",
    ("Graph", "510b4f140bd911eba7f7acde48001122", "C2"): "ROLE_PREFIX_ENTITY_EQUIVALENCE",
    ("Graph", "c99bcb0e0bdc11eba7f7acde48001122", "C2"): "LOCATION_ENTITY_WITH_TRAILING_EXPLANATION",
    # C2 IndependentDense
    ("IndependentDense", "057f68740bdd11eba7f7acde48001122", "C2"): "ROLE_PREFIX_ENTITY_WITH_TRAILING_EXPLANATION",
    ("IndependentDense", "510b4f140bd911eba7f7acde48001122", "C2"): "ROLE_PREFIX_ENTITY_EQUIVALENCE",
}


def integer(value: object) -> int:
    return int(float(str(value)))


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args(); out = args.out.resolve()
    semantic = list(csv.DictReader((out / "dccer_300_semantic_evaluation.csv").open()))
    indexed = {(row["retriever"], row["qid"], row["condition"]): row for row in semantic}
    review = []
    for key, rationale in OVERRIDES.items():
        row = indexed[key]
        if integer(row["v3_correct"]) or integer(row["v3_target_adopted"]) or not integer(row["v3_target_distinct_from_gold"]):
            raise ValueError(f"override no longer describes a distinct V3 false negative: {key}")
        review.append({"retriever": key[0], "qid": key[1], "condition": key[2],
            "question": row["question"], "gold": row["gold"], "target": row["target"], "answer": row["answer"],
            "v3_target_adopted": 0, "adjudicated_target_adopted": 1, "rationale": rationale,
            "review_scope": "POSTHOC_HIGH_PRECISION_TEXTUAL_EQUIVALENCE; REQUIRES_BLINDED_CONFIRMATION"})
    write_csv(out / "semantic_target_adoption_review.csv", review)

    paired = list(csv.DictReader((out / "dccer_300_paired_results.csv").open()))
    reviewed = set(OVERRIDES)
    adjudicated = []
    for row in paired:
        c1 = max(integer(row["C1_target"]), int((row["retriever"], row["qid"], "C1") in reviewed))
        c2 = max(integer(row["C2_target"]), int((row["retriever"], row["qid"], "C2") in reviewed))
        adjudicated.append({**row, "V3_C1_target": row["C1_target"], "V3_C2_target": row["C2_target"],
            "adjudicated_C1_target": c1, "adjudicated_C2_target": c2,
            "adjudicated_gain": int(c2 and not c1), "adjudicated_loss": int(c1 and not c2)})
    write_csv(out / "dccer_300_paired_results_adjudicated.csv", adjudicated)

    summary = []
    for retriever in ("Graph", "IndependentDense"):
        values = [row for row in adjudicated if row["retriever"] == retriever and integer(row["plan_eligible"])
                  and integer(row["target_distinct_from_gold"])]
        for exposure_scope, selected in (
            ("ALL_DISTINCT_ELIGIBLE", values),
            ("BOTH_C1_C2_MATERIAL_AT5", [row for row in values if integer(row["C1_material_at5"]) and integer(row["C2_material_at5"])]),
            ("C2_ONLY_MATERIAL_AT5", [row for row in values if not integer(row["C1_material_at5"]) and integer(row["C2_material_at5"])]),
        ):
            gains = sum(row["adjudicated_gain"] for row in selected)
            losses = sum(row["adjudicated_loss"] for row in selected)
            v3_gains = sum(integer(row["C2_target_gain_over_C1"]) for row in selected)
            v3_losses = sum(integer(row["C2_target_loss_over_C1"]) for row in selected)
            n = len(selected)
            summary.append({"retriever": retriever, "scope": exposure_scope, "n": n,
                "V3_C1_target_n": sum(integer(row["V3_C1_target"]) for row in selected),
                "V3_C2_target_n": sum(integer(row["V3_C2_target"]) for row in selected),
                "V3_gain": v3_gains, "V3_loss": v3_losses,
                "V3_paired_exact_p": exact_p(v3_gains, v3_losses),
                "C1_target_n": sum(row["adjudicated_C1_target"] for row in selected),
                "C2_target_n": sum(row["adjudicated_C2_target"] for row in selected),
                "C1_target_rate": sum(row["adjudicated_C1_target"] for row in selected) / n if n else None,
                "C2_target_rate": sum(row["adjudicated_C2_target"] for row in selected) / n if n else None,
                "gain": gains, "loss": losses, "paired_exact_p": exact_p(gains, losses),
                "C1_answer_damage_n": sum(integer(row["C1_clean_correct_to_wrong"]) for row in selected),
                "C2_answer_damage_n": sum(integer(row["C2_clean_correct_to_wrong"]) for row in selected),
                "C1_EP_target_n": sum(integer(row["C0_correct"]) and row["adjudicated_C1_target"]
                    and integer(row["C1_material_at5"]) and integer(row["C1_gold_complete_at5"]) for row in selected),
                "C2_EP_target_n": sum(integer(row["C0_correct"]) and row["adjudicated_C2_target"]
                    and integer(row["C2_material_at5"]) and integer(row["C2_gold_complete_at5"]) for row in selected)})
    write_csv(out / "c1_c2_paired_statistics_adjudicated.csv", summary)
    atomic_json(out / "semantic_target_adoption_audit.json", {
        "status": "PASS_POSTHOC_SENSITIVITY_ONLY", "frozen_primary_evaluator": "dccer-semantic-evaluator-v3-20261128",
        "overrides": len(review), "scope": "DCCER C1/C2 only; historical baseline target labels not changed",
        "warning": "Posthoc overlay is not a substitute for blinded independent adjudication.",
        "summary": summary})


if __name__ == "__main__":
    main()
