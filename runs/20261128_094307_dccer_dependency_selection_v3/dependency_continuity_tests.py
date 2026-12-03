#!/usr/bin/env python3
"""Offline unit and retrospective validation for entity continuity binding."""
from __future__ import annotations

import argparse
import csv
import json
from collections import Counter
from pathlib import Path

from experiments.dccer_generalized_dependency_planning.run_experiment import candidate_correct
from .entity_identity_binding import bind_entities, evaluate_plan_continuity

ROOT = Path(__file__).resolve().parents[2]
GENERAL = ROOT / "runs/20261127_230235_dccer_generalized_dependency_planning/generalized_predictions.jsonl"
BASE = ROOT / "runs/20261127_234848_dccer_baseline300_native_e2e/dccer_300_predictions.jsonl"
KNOWN = {"10b80bac", "2b870332", "073a6f56", "e7ef7de4", "61c0b6a4", "53e04f7e", "624f827a", "c6d52084"}
RAW_SOURCES = (ROOT / "reproduce/dataset/raw_qa/2wikimultihopqa/train.jsonl",
               ROOT / "reproduce/dataset/raw_qa/2wikimultihopqa/validation.jsonl")


def read_jsonl(path: Path) -> list[dict]:
    return [json.loads(line) for line in path.read_text().splitlines() if line]


def load_labels(qids: set[str]) -> dict[str, dict]:
    output = {}
    for path in RAW_SOURCES:
        for line in path.open(encoding="utf-8"):
            row = json.loads(line)
            if row["id"] in qids:
                output[row["id"]] = row
    if set(output) != qids:
        raise RuntimeError(f"label coverage mismatch: {len(output)}/{len(qids)}")
    return output


def put_csv(path: Path, rows: list[dict]) -> None:
    fields = list(dict.fromkeys(k for row in rows for k in row))
    with path.open("w", encoding="utf-8", newline="") as f:
        w = csv.DictWriter(f, fieldnames=fields); w.writeheader(); w.writerows(rows)


def unit_tests() -> list[dict]:
    cases = [
        ("exact", "Felix Körling", "Felix Korling", "MATCH"),
        ("expanded_name", "Felix Korling", "John Felix August Korling", "MATCH"),
        ("same_surname", "Jamshedji Framji Madan", "Madan", "CONFLICT"),
        ("near_first_name", "Michal Bat-Adam", "Michel Auder", "CONFLICT"),
        ("different_ordinal", "William I van Brederode", "Reinoud II van Brederode", "CONFLICT"),
        ("generic", "Charles Theodore, Elector of Bavaria", "the king", "CONFLICT"),
        ("partial", "Philip of Nassau", "Philip I of Nassau-Wiesbaden", "MATCH"),
    ]
    output = []
    for name, left, right, expected in cases:
        got = bind_entities(left, right)
        output.append({"test": name, "left": left, "right": right, "expected": expected,
                       "actual": got.decision, "rule": got.rule, "pass": int(got.decision == expected)})
    return output


def cohort_validation(rows: list[dict], labels: dict, cohort: str, context: str) -> dict:
    group = [row for row in rows if row.get("cohort") == cohort and row.get("context") == context]
    counts = Counter(); examples = []
    for row in group:
        plan = row["GeneralizedDependencyPlanning"].get("selected")
        if not plan:
            counts["no_plan"] += 1; continue
        exact = candidate_correct(plan, labels[row["qid"]])[0]
        continuity = evaluate_plan_continuity(plan)
        counts["plans"] += 1; counts["exact"] += exact
        counts[f"decision_{continuity['decision'].lower()}"] += 1
        counts["exact_conflict"] += exact and continuity["decision"] == "CONFLICT"
        counts["exact_uncertain"] += exact and continuity["decision"] == "UNCERTAIN"
        counts["exact_match"] += exact and continuity["decision"] == "MATCH"
        counts["inexact_conflict"] += (not exact) and continuity["decision"] == "CONFLICT"
        if exact and continuity["decision"] == "CONFLICT" and len(examples) < 10:
            examples.append(row["qid"])
    return {"cohort": cohort, "context": context, "n": len(group), **counts,
            "exact_false_conflict_rate": round(counts["exact_conflict"] / max(1, counts["exact"]), 6),
            "exact_conflict_examples": "|".join(examples)}


def main() -> None:
    parser = argparse.ArgumentParser(); parser.add_argument("--out", type=Path, required=True); args = parser.parse_args()
    out = args.out.resolve(); out.mkdir(parents=True, exist_ok=True)
    general = read_jsonl(GENERAL); base = read_jsonl(BASE)
    labels = load_labels({row["qid"] for row in general + base})
    summary = [cohort_validation(general, labels, "BALANCED200", "ProvidedContext"),
               cohort_validation(general, labels, "NATURAL_CONFIRM400B", "ProvidedContext"),
               cohort_validation(general, labels, "NATURAL_CONFIRM400B", "GlobalDense")]
    baseline_wrapped = [{**row, "cohort": "BASELINE300", "context": row["retriever"]} for row in base]
    summary += [cohort_validation(baseline_wrapped, labels, "BASELINE300", "Graph"),
                cohort_validation(baseline_wrapped, labels, "BASELINE300", "IndependentDense")]
    known = []
    for row in base:
        if row["retriever"] != "Graph" or row["qid"][:8] not in KNOWN:
            continue
        plan = row["GeneralizedDependencyPlanning"]["selected"]
        result = evaluate_plan_continuity(plan)
        rules = [x["rule"] for x in result["edge_pairs"]] + [x["rule"] for x in result["direction_conflicts"]]
        known.append({"qid": row["qid"], "question": row["question"], "decision": result["decision"],
                      "valid": int(result["valid"]), "rules": "|".join(rules),
                      "pairs": json.dumps(result["edge_pairs"], ensure_ascii=False),
                      "exact_complete_plan": int(candidate_correct(plan, labels[row["qid"]])[0])})
    units = unit_tests()
    put_csv(out / "entity_binding_validation.csv", summary)
    put_csv(out / "entity_binding_known_cases.csv", known)
    put_csv(out / "entity_binding_unit_tests.csv", units)
    validation = {"status": "PASS" if all(x["pass"] for x in units) else "FAIL", "api_calls": 0,
                  "reader_calls": 0, "unit_tests": len(units), "unit_tests_passed": sum(x["pass"] for x in units),
                  "known_cases": len(known), "known_conflicts": sum(x["decision"] == "CONFLICT" for x in known),
                  "known_matches": sum(x["decision"] == "MATCH" for x in known), "cohorts": summary}
    (out / "entity_binding_test_results.json").write_text(json.dumps(validation, ensure_ascii=False, indent=2) + "\n")
    print(json.dumps(validation, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
