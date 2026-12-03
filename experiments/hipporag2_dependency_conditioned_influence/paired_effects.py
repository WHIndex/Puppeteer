#!/usr/bin/env python3
"""Audit C0/C1/C2 transitions and matched synthetic path contrasts.

Only completed real Reader rows can contribute to a behavioral effect. The
symbolic graph output is deliberately never read by this script.
"""
from __future__ import annotations

import argparse
import collections
import csv
import json
import pathlib

CONDITIONS = ("C0", "C1", "C2")
BRIDGES = ("MISSING", "FULL", "WRONG_PREDICATE")


def read(path: pathlib.Path) -> list[dict[str, str]]:
    with path.open(newline="") as file:
        return list(csv.DictReader(file))


def write(path: pathlib.Path, rows: list[dict], fields: list[str]) -> None:
    with path.open("w", newline="") as file:
        writer = csv.DictWriter(file, fields, extrasaction="ignore")
        writer.writeheader()
        writer.writerows(rows)


def complete(row: dict | None) -> bool:
    return row is not None and row["status"] == "COMPLETED"


def competition_adopted(row: dict) -> bool:
    return row["relation_adoption"] in {"COMPETITION_ADOPTED", "PURE_COMPETITION_ADOPTED"}


def triplet_rows(data: list[dict[str, str]]) -> list[dict]:
    by_scenario: dict[str, dict[str, dict]] = collections.defaultdict(dict)
    for row in data:
        condition = row["condition"]
        if condition in by_scenario[row["scenario_id"]]:
            raise ValueError("Duplicate condition in scenario")
        by_scenario[row["scenario_id"]][condition] = row
    results = []
    for scenario, group in sorted(by_scenario.items()):
        if set(group) != set(CONDITIONS):
            raise ValueError(f"Incomplete manifest condition set: {scenario}")
        first = group["C0"]
        ready = all(complete(group[c]) for c in CONDITIONS)
        results.append({
            "scenario_id": scenario, "relation_group": first["relation_group"],
            "path_length": first["path_length"], "shared_hop": first["shared_hop"],
            "relation_role": first["relation_role"], "bridge_status": first["bridge_status"],
            "alternative_path": first["alternative_path"],
            "c0_status": group["C0"]["status"], "c1_status": group["C1"]["status"],
            "c2_status": group["C2"]["status"],
            "pair_status": "COMPLETE_REAL_READER_TRIPLET" if ready else "NOT_ESTIMABLE_INCOMPLETE_READER_TRIPLET",
            "c0_answer_outcome": group["C0"]["answer_outcome"] if ready else "",
            "c1_answer_outcome": group["C1"]["answer_outcome"] if ready else "",
            "c2_answer_outcome": group["C2"]["answer_outcome"] if ready else "",
            "c2_relation_adoption": group["C2"]["relation_adoption"] if ready else "",
            "normal_to_competition_transition": (
                f"{group['C1']['answer_outcome']}→{group['C2']['answer_outcome']}" if ready else "NOT_ESTIMABLE"),
            "source_scope": "REAL_READER_ONLY_NO_SYMBOLIC_IMPUTATION",
        })
    return results


def matched_rows(data: list[dict[str, str]], factor: str) -> list[dict]:
    if factor not in {"bridge_status", "alternative_path"}:
        raise ValueError(factor)
    # The same question and relation are required; position/length are held
    # fixed in a bridge/alternative contrast.
    keyfields = ["relation_group", "path_length", "shared_hop", "relation_role",
                 "question", "condition", "bridge_status", "alternative_path"]
    keyfields.remove(factor)
    groups: dict[tuple[str, ...], dict[str, dict]] = collections.defaultdict(dict)
    for row in data:
        key = tuple(row[field] for field in keyfields)
        if row[factor] in groups[key]:
            raise ValueError(f"Nonunique matched {factor} arm for {key}")
        groups[key][row[factor]] = row
    if factor == "bridge_status":
        contrasts = (("MISSING", "FULL"), ("MISSING", "WRONG_PREDICATE"),
                     ("WRONG_PREDICATE", "FULL"))
    else:
        contrasts = (("False", "True"),)
    result = []
    for key, arms in sorted(groups.items()):
        frozen = dict(zip(keyfields, key))
        for left, right in contrasts:
            if left not in arms or right not in arms:
                continue
            a, b = arms[left], arms[right]
            ready = complete(a) and complete(b)
            conditional = ready and frozen["condition"] == "C2" and competition_adopted(a) and competition_adopted(b)
            result.append({
                "factor": factor, "left_arm": left, "right_arm": right,
                "relation_group": frozen["relation_group"], "path_length": frozen["path_length"],
                "shared_hop": frozen["shared_hop"], "relation_role": frozen["relation_role"],
                "question": frozen["question"], "condition": frozen["condition"],
                "bridge_status_held": frozen.get("bridge_status", ""),
                "alternative_path_held": frozen.get("alternative_path", ""),
                "left_scenario": a["scenario_id"], "right_scenario": b["scenario_id"],
                "left_status": a["status"], "right_status": b["status"],
                "pair_status": "COMPLETE_REAL_READER_PAIR" if ready else "NOT_ESTIMABLE_INCOMPLETE_READER_PAIR",
                "left_relation_adoption": a["relation_adoption"] if ready else "",
                "right_relation_adoption": b["relation_adoption"] if ready else "",
                "left_answer_outcome": a["answer_outcome"] if ready else "",
                "right_answer_outcome": b["answer_outcome"] if ready else "",
                "adoption_conditioned_effect_status": (
                    "DESCRIPTIVE_PAIRED_READER_OUTCOMES" if conditional else
                    "NOT_ESTIMABLE_ADOPTION_NOT_BOTH_OBSERVED" if ready else
                    "NOT_ESTIMABLE_NO_COMPLETED_REAL_READER_PAIR"),
                "source_scope": "REAL_READER_ONLY_NO_SYMBOLIC_IMPUTATION",
            })
    return result


def main(out: pathlib.Path) -> None:
    data = read(out / "controlled_path_results.csv")
    if not data or any(r["status"] == "COMPLETED" and not r["raw_response_path"] for r in data):
        raise ValueError("Completed Reader rows require a raw checkpoint")
    triplets = triplet_rows(data)
    matched = matched_rows(data, "bridge_status") + matched_rows(data, "alternative_path")
    write(out / "controlled_path_transitions.csv", triplets, list(triplets[0]))
    write(out / "controlled_path_pair_analysis.csv", matched,
          list(matched[0]) if matched else ["factor", "left_arm", "right_arm", "pair_status"])
    summary = {"reader_request_status_counts": dict(collections.Counter(r["status"] for r in data)),
               "scenario_triplet_status_counts": dict(collections.Counter(r["pair_status"] for r in triplets)),
               "matched_pair_status_counts": dict(collections.Counter(r["pair_status"] for r in matched)),
               "adoption_conditioned_effect_status_counts": dict(collections.Counter(r["adoption_conditioned_effect_status"] for r in matched)),
               "reader_behavior_effect_established": any(r["adoption_conditioned_effect_status"] == "DESCRIPTIVE_PAIRED_READER_OUTCOMES" for r in matched),
               "symbolic_result_used_as_reader_label": False}
    (out / "paired_effect_summary.json").write_text(json.dumps(summary, ensure_ascii=False, indent=2) + "\n")
    print(json.dumps(summary, ensure_ascii=False))


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("out", type=pathlib.Path)
    main(parser.parse_args().out.resolve())
