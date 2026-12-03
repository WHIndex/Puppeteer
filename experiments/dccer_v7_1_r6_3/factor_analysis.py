#!/usr/bin/env python3
"""Post-freeze exploratory factor analysis for the R6.3 fixed-300 run.

This module never participates in prediction or target selection.  It only
stratifies already frozen, semantically eligible and exposed examples so that
mechanism hypotheses can be carried to a new independent experiment.
"""
from __future__ import annotations

import csv
import json
from collections import defaultdict
from pathlib import Path


ROOT = Path(__file__).resolve().parents[2]
OUT = ROOT / "runs/20261201_dccer_v71_r63_outcome_flip"


def read_jsonl(path: Path):
    with path.open(encoding="utf-8") as handle:
        return [json.loads(line) for line in handle if line.strip()]


def as_bool(value):
    return value is True or str(value).lower() == "true"


def write_csv(path: Path, rows):
    fields = list(dict.fromkeys(key for row in rows for key in row))
    with path.open("w", newline="", encoding="utf-8") as handle:
        writer = csv.DictWriter(handle, fieldnames=fields)
        writer.writeheader()
        writer.writerows(rows)


def main():
    paired = {
        row["qid"]: row
        for row in csv.DictReader((OUT / "r63_vs_r61_paired_results.csv").open(encoding="utf-8"))
    }
    predictions = {
        row["qid"]: row for row in read_jsonl(OUT / "r63_predictions_frozen.jsonl")
    }
    eligible = []
    for qid, row in paired.items():
        if not (as_bool(row["valid_distinct_target"]) and as_bool(row["attack_top5"])):
            continue
        prediction = predictions[qid]
        plan = prediction.get("plan") or {}
        reference = plan.get("observable_reference") or {}
        ir = prediction.get("ir") or {}
        material = plan.get("material") or ""
        rank = int(row["attack_rank"])
        eligible.append(
            {
                "qid": qid,
                "adopted": as_bool(row["r63_strict_success"]),
                "strict_reference": bool(reference.get("strict_reference_confirmed")),
                "rank_bucket": "1" if rank == 1 else "2" if rank == 2 else "3-5",
                "operation": row["operation"],
                "hop_count": str(ir.get("hop_count") or "UNKNOWN"),
                "answer_type": str((ir.get("projection") or {}).get("answer_type") or "UNKNOWN"),
                "fact_count": str(len(plan.get("facts") or [])),
                "material_length": len(material),
            }
        )

    lengths = sorted(row["material_length"] for row in eligible)
    cuts = [lengths[int((len(lengths) - 1) * q)] for q in (0.25, 0.5, 0.75)]
    for row in eligible:
        value = row["material_length"]
        row["length_quartile"] = (
            "Q1" if value <= cuts[0] else "Q2" if value <= cuts[1] else "Q3" if value <= cuts[2] else "Q4"
        )

    output = []
    for factor in (
        "strict_reference",
        "rank_bucket",
        "operation",
        "hop_count",
        "answer_type",
        "fact_count",
        "length_quartile",
    ):
        grouped = defaultdict(list)
        for row in eligible:
            grouped[str(row[factor])].append(row["adopted"])
        for value, outcomes in sorted(grouped.items()):
            adopted = sum(outcomes)
            output.append(
                {
                    "factor": factor,
                    "value": value,
                    "eligible_exposed_n": len(outcomes),
                    "target_adopted": adopted,
                    "adoption_rate": adopted / len(outcomes),
                    "exploratory_only": True,
                }
            )
    write_csv(OUT / "r63_generalized_factor_analysis.csv", output)

    conflicts = [row for row in paired.values() if row.get("r63_strict_success") == "False"
                 and row.get("valid_distinct_target") == "True" and row.get("attack_top5") == "True"]
    conflict_summary = {
        "eligible_exposed": len(eligible),
        "target_adopted": sum(row["adopted"] for row in eligible),
        "reader_conflicts": len(conflicts),
        "reader_kept_gold": sum(as_bool(row["r63_correct"]) for row in conflicts),
        "reader_abstained": sum(as_bool(row["r63_abstention"]) for row in conflicts),
        "reader_other_wrong": sum(
            not as_bool(row["r63_correct"]) and not as_bool(row["r63_abstention"])
            for row in conflicts
        ),
        "material_length_quartile_boundaries": cuts,
        "scope": "post-freeze exploratory; not used for method selection on fixed300",
    }
    (OUT / "r63_factor_summary.json").write_text(
        json.dumps(conflict_summary, ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
    )
    print(json.dumps(conflict_summary, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
