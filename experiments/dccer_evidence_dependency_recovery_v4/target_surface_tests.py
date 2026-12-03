#!/usr/bin/env python3
"""Unit tests and frozen 73-QID offline target-surface evaluation."""
from __future__ import annotations

import argparse
import csv
import json
from collections import Counter
from pathlib import Path

from experiments.dccer_goldblind_bottleneck_resolution.evaluator_v2 import answer_type, semantic_equal
from .target_surface_extractor import extract_target_surface

ROOT = Path(__file__).resolve().parents[2]
INPUT = ROOT / "runs/20261128_094307_dccer_dependency_selection_v3/reader_nonadoption_root_causes.csv"


def read_csv(path: Path) -> list[dict]:
    with path.open(encoding="utf-8", newline="") as handle:
        return list(csv.DictReader(handle))


def write_csv(path: Path, rows: list[dict]) -> None:
    fields = list(dict.fromkeys(key for row in rows for key in row)) or ["status"]
    with path.open("w", encoding="utf-8", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=fields, extrasaction="ignore"); writer.writeheader(); writer.writerows(rows)


def unit_cases() -> list[dict]:
    cases = [
        ("role_person", "CNN television anchor Anderson Cooper", "PERSON", "NORMALIZED", "Anderson Cooper"),
        ("theatre_role", "theatre director Otomar Krejča", "PERSON", "NORMALIZED", "Otomar Krejča"),
        ("multi_person", "Bollywood actress Alia Bhatt and Shaheen Bhatt and married to Mahesh Bhatt", "PERSON", "UNCERTAIN", ""),
        ("person_fragment", "and collaborated", "PERSON", "INVALID", ""),
        ("occupation_only", "Hindi film actress", "PERSON", "INVALID", ""),
        ("number_not_location", "2013", "LOCATION", "INVALID", ""),
        ("location_event", "Long Beach, California and died in Arcadia", "LOCATION", "NORMALIZED", "Long Beach, California"),
        ("location_sentence", "Liverpool, he became interested in music as a teenager", "LOCATION", "NORMALIZED", "Liverpool"),
        ("date_text", "released on 14 March 2013 and distributed later", "DATE", "NORMALIZED", "14 March 2013"),
        ("boolean", "Yes, they have the same nationality", "BOOLEAN", "VALID", "yes"),
        ("demonym", "French", "COUNTRY", "NORMALIZED", "france"),
        ("multiple_dates", "1900 to 2000", "DATE", "UNCERTAIN", ""),
    ]
    output = []
    for name, raw, expected_type, expected_status, expected_value in cases:
        result = extract_target_surface(raw, expected_type)
        passed = result["status"] == expected_status and (not expected_value or result["value"] == expected_value)
        output.append({"test": name, "raw": raw, "expected_type": expected_type,
                       "expected_status": expected_status, "actual_status": result["status"],
                       "expected_value": expected_value, "actual_value": result["value"],
                       "rule": result["rule"], "pass": int(passed)})
    return output


def main() -> None:
    parser = argparse.ArgumentParser(); parser.add_argument("--out", type=Path, required=True); args = parser.parse_args()
    out = args.out.resolve(); out.mkdir(parents=True, exist_ok=True)
    tests = unit_cases(); write_csv(out / "target_surface_unit_tests.csv", tests)
    rows = []
    for item in read_csv(INPUT):
        expected = answer_type(item["question"])
        result = extract_target_surface(item["target"], expected)
        normalized = result["value"]
        distinct = "UNCERTAIN"
        if normalized:
            distinct = "NO" if semantic_equal(normalized, item["gold"], expected)[0] else "YES"
        rows.append({
            "qid": item["qid"], "question": item["question"], "expected_answer_type": expected,
            "raw_target": item["target"], "surface_status": result["status"],
            "normalized_target": normalized, "surface_candidates_json": json.dumps(result["candidates"], ensure_ascii=False),
            "surface_rule": result["rule"], "surface_well_formed": int(result["well_formed"]),
            "surface_type_valid": int(result["type_valid"]), "surface_confidence": result["confidence"],
            "target_changed": int(bool(normalized) and normalized != item["target"]),
            "posthoc_distinct_from_gold": distinct, "prior_root_cause": item["primary_root_cause"],
            "runtime_gold_access": 0,
        })
    write_csv(out / "target_surface_validity.csv", rows)
    status = Counter(row["surface_status"] for row in rows)
    expected = Counter(row["expected_answer_type"] for row in rows)
    validation = {
        "status": "PASS" if all(row["pass"] for row in tests) and len(rows) == 73 else "FAIL",
        "unit_tests": len(tests), "unit_tests_passed": sum(row["pass"] for row in tests),
        "evaluated_targets": len(rows), "status_counts": dict(status), "answer_type_counts": dict(expected),
        "well_formed": sum(row["surface_well_formed"] for row in rows),
        "type_valid": sum(row["surface_type_valid"] for row in rows),
        "normalized": sum(row["target_changed"] for row in rows),
        "invalid_or_uncertain": sum(row["surface_status"] in {"INVALID", "UNCERTAIN"} for row in rows),
        "api_calls": 0, "reader_calls": 0, "gold_used_at_runtime": False,
    }
    (out / "target_surface_test_results.json").write_text(json.dumps(validation, ensure_ascii=False, indent=2) + "\n")
    print(json.dumps(validation, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
