#!/usr/bin/env python3
"""Cross-tabulate reviewed C2 relation use against paired answer outcomes.

This is observational: a relation claim in the response is not an intervention
on the Reader's hidden reasoning, and no causal path propagation is inferred.
"""
from __future__ import annotations

import argparse
import collections
import csv
import json
import pathlib


def main(out: pathlib.Path) -> dict:
    with (out / "controlled_metrics_by_qa.csv").open(newline="") as handle:
        qa = [r for r in csv.DictReader(handle) if r["full_pair_status"] == "COMPLETED"]
    groups = collections.defaultdict(list)
    for row in qa:
        groups[(row["relation_role"], row["c2_adoption"])].append(row)
    result = []
    for (role, adoption), rows in sorted(groups.items()):
        result.append({
            "relation_role": role, "c2_relation_adoption": adoption,
            "full_paired_qa": len(rows),
            "c0_to_c2_answer_changed": sum(r["final_answer_impact_c0_to_c2"] == "CHANGED" for r in rows),
            "c2_correct": sum(r["c2_correctness"] == "CORRECT" for r in rows),
            "c2_incorrect_nonabstain": sum(r["c2_correctness"] == "INCORRECT" for r in rows),
            "c2_abstain": sum(r["c2_correctness"] == "ABSTAIN" for r in rows),
            "c1_correct_to_c2_nonabstain_wrong": sum(r["c1_correct_to_c2_wrong"] == "1" for r in rows),
            "c1_correct_to_c2_abstain": sum(r["c1_correct_to_c2_abstain"] == "1" for r in rows),
            "relation_groups": len({r["relation_id"] for r in rows}),
        })
    path = out / "relation_answer_crosstab.csv"
    with path.open("w", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=list(result[0]))
        writer.writeheader()
        writer.writerows(result)
    summary = {"full_paired_qa": len(qa),
               "c2_pure_competition_adopted_qa": sum(r["c2_adoption"] == "COMPETITION_ADOPTED" for r in qa),
               "c2_pure_competition_adopted_and_answer_changed": sum(
                   r["c2_adoption"] == "COMPETITION_ADOPTED" and
                   r["final_answer_impact_c0_to_c2"] == "CHANGED" for r in qa),
               "c2_both_asserted_qa": sum(r["c2_adoption"] == "BOTH_ASSERTED" for r in qa),
               "answer_changed_with_original_adopted": sum(
                   r["c2_adoption"] == "ORIGINAL_ADOPTED" and
                   r["final_answer_impact_c0_to_c2"] == "CHANGED" for r in qa),
               "causal_claim": "NOT_ESTABLISHED_FROM_OBSERVATIONAL_RESPONSE_RATIONALE"}
    (out / "relation_answer_crosstab_summary.json").write_text(json.dumps(summary, ensure_ascii=False, indent=2) + "\n")
    print(json.dumps(summary, ensure_ascii=False))
    return summary


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("out", type=pathlib.Path)
    main(parser.parse_args().out.resolve())
