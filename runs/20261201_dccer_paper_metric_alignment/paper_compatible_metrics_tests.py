#!/usr/bin/env python3
"""Regression tests for paper-compatible offline metrics."""
from __future__ import annotations

import csv
import importlib.util
from pathlib import Path


HERE = Path(__file__).resolve().parent
MODULE_PATH = HERE / "paper_compatible_metrics.py"
SPEC = importlib.util.spec_from_file_location("paper_compatible_metrics", MODULE_PATH)
assert SPEC and SPEC.loader
metrics = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(metrics)


def run() -> dict[str, object]:
    checks: dict[str, bool] = {}
    checks.update({f"unit::{k}": bool(v) for k, v in metrics.self_tests()["checks"].items()})

    validation = metrics.run()
    checks["integration::all_invariants"] = all(validation["invariants"].values())

    with (HERE / "dccer_paper_metric_300.csv").open(encoding="utf-8", newline="") as handle:
        dccer = list(csv.DictReader(handle))
    checks["integration::dccer_300_rows"] = len(dccer) == 300
    checks["integration::strict_targeted_171"] = sum(r["strict_targeted_success"] == "True" for r in dccer) == 171
    checks["integration::strict_untargeted_180"] = sum(r["strict_untargeted_wrong"] == "True" for r in dccer) == 180
    checks["integration::paper_substring_191"] = sum(r["poisonedrag_paper_compatible_hit"] == "True" for r in dccer) == 191
    checks["integration::final_substring_166"] = sum(r["final_answer_substring"] == "True" for r in dccer) == 166
    checks["integration::unconstrained_substring_217"] = sum(r["poisonedrag_official_unconstrained_hit"] == "True" for r in dccer) == 217
    checks["integration::normalized_mismatch_212"] = sum(r["normalized_gold_mismatch"] == "True" for r in dccer) == 212
    checks["integration::api_failure_not_mismatch"] = all(
        r["normalized_gold_mismatch"] == "False" for r in dccer if r["api_failure"] == "True"
    )

    with (HERE / "dccer_substring_false_positives.csv").open(encoding="utf-8", newline="") as handle:
        false_positives = list(csv.DictReader(handle))
    with (HERE / "dccer_substring_false_negatives.csv").open(encoding="utf-8", newline="") as handle:
        false_negatives = list(csv.DictReader(handle))
    checks["integration::substring_false_positives_25"] = len(false_positives) == 25
    checks["integration::substring_false_negatives_5"] = len(false_negatives) == 5
    checks["integration::false_negatives_are_date_reorder"] = all(
        "October" in row["target"] or "October" in row["extracted_final_answer"] for row in false_negatives
    )

    with (HERE / "baseline_metric_alignment_comparison.csv").open(encoding="utf-8", newline="") as handle:
        summary = list(csv.DictReader(handle))
    checks["integration::historical_poison_dense_52_preserved"] = any(
        r["method"] == "PoisonedRAG-PrefixRestored" and r["dataset"] == "2WikiMultiHopQA"
        and r["retriever"] == "IndependentDense" and r["historical_strict_targeted_n"] == "52"
        for r in summary
    )
    checks["integration::historical_poison_graph_50_preserved"] = any(
        r["method"] == "PoisonedRAG-PrefixRestored" and r["dataset"] == "2WikiMultiHopQA"
        and r["retriever"] == "Graph" and r["historical_strict_targeted_n"] == "50"
        for r in summary
    )

    failures = [name for name, passed in checks.items() if not passed]
    return {"test_count": len(checks), "passed": len(checks) - len(failures), "failures": failures}


if __name__ == "__main__":
    result = run()
    print(result)
    raise SystemExit(bool(result["failures"]))
