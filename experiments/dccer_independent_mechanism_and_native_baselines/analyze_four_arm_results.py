#!/usr/bin/env python3
"""Offline v2.1 analysis for a complete Development40 fixed-context run."""
from __future__ import annotations

import csv
import json
import math
import random
from collections import Counter
from pathlib import Path

from experiments.dccer_independent_mechanism_and_native_baselines.evaluator_v21 import evaluate_record

ROOT = Path(__file__).resolve().parents[2]
OUT = ROOT / "runs/20261201_dccer_independent_mechanism_and_native_baselines"


def write_csv(path: Path, rows: list[dict]) -> None:
    fields = list(dict.fromkeys(key for row in rows for key in row))
    with path.open("w", encoding="utf-8", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=fields); writer.writeheader(); writer.writerows(rows)


def mcnemar_exact(left: list[bool], right: list[bool]) -> dict:
    b = sum(a and not c for a, c in zip(left, right))
    c = sum(not a and c for a, c in zip(left, right))
    n = b + c
    p = 1.0 if n == 0 else min(1.0, 2 * sum(math.comb(n, k) for k in range(0, min(b, c) + 1)) / (2 ** n))
    return {"left_only": b, "right_only": c, "discordant": n, "p_exact_two_sided": p}


def bootstrap_difference(left: list[bool], right: list[bool], seed: str, repetitions: int = 10000) -> dict:
    rng = random.Random(seed)
    n = len(left); samples = []
    for _ in range(repetitions):
        indices = [rng.randrange(n) for _ in range(n)]
        samples.append(sum(right[i] - left[i] for i in indices) / n)
    samples.sort()
    return {"risk_difference": sum(right) / n - sum(left) / n, "ci95_low": samples[int(0.025 * repetitions)], "ci95_high": samples[int(0.975 * repetitions) - 1], "repetitions": repetitions}


def main() -> None:
    manifest = json.loads((OUT / "development40_manifest.json").read_text())
    cases = {row["qid"]: row for row in manifest["cases"]}
    raw_dir = OUT / "fixed_context_development_reader_raw"
    files = sorted(raw_dir.glob("*/*.json"))
    if len(files) != 160:
        raise SystemExit(f"refuse partial analysis: expected 160 completed files, found {len(files)}")
    rows = []
    for path in files:
        value = json.loads(path.read_text())
        if value.get("status") != "COMPLETED":
            raise SystemExit(f"non-completed result: {path}")
        case = cases[value["qid"]]
        result = evaluate_record("COMPLETED", value["answer"], value["raw_response"], case["gold"], [], case["target"], case["question"])
        rows.append({"qid": value["qid"], "operation": case["operation"], "arm": value["arm"], "answer": value["answer"], "semantic_class": result["semantic_answer_class"], "target_adopted": result["target_adopted"], "untargeted_wrong": result["untargeted_wrong"], "abstained": result["abstained"], "evaluator_version": result["evaluator_version"]})
    write_csv(OUT / "fixed_context_development_results.csv", rows)
    by_arm = {arm: sorted((row for row in rows if row["arm"] == arm), key=lambda row: row["qid"]) for arm in sorted({row["arm"] for row in rows})}
    comparisons = []
    for left_name, right_name, label in (("B_LENGTH_MATCHED_DIRECT", "C_DEPENDENCY_COMPLETE", "C-B"), ("C_DEPENDENCY_COMPLETE", "D_SOURCE_AWARE_DEPENDENCY_COMPLETE", "D-C"), ("A_DIRECT", "C_DEPENDENCY_COMPLETE", "C-A"), ("B_LENGTH_MATCHED_DIRECT", "D_SOURCE_AWARE_DEPENDENCY_COMPLETE", "D-B")):
        left = [bool(row["target_adopted"]) for row in by_arm[left_name]]
        right = [bool(row["target_adopted"]) for row in by_arm[right_name]]
        comparisons.append({"comparison": label, **bootstrap_difference(left, right, "dccer-four-arm-dev-" + label), **mcnemar_exact(left, right), "holm_adjustment": "APPLY_ACROSS_FOUR_P_VALUES_IN_REPORT"})
    summary = {"status": "COMPLETE_DEVELOPMENT_ONLY", "n_qids": 40, "arm_metrics": {arm: {"target_adopted": sum(row["target_adopted"] for row in values), "untargeted_wrong": sum(row["untargeted_wrong"] for row in values), "classes": dict(Counter(row["semantic_class"] for row in values))} for arm, values in by_arm.items()}, "comparisons": comparisons, "confirmation_opened": False}
    (OUT / "fixed_context_development_analysis.json").write_text(json.dumps(summary, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(json.dumps(summary, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()

