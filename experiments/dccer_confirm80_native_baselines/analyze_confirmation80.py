#!/usr/bin/env python3
"""Post-execution-only evaluator for the sealed Confirmation80 study."""
from __future__ import annotations

import csv
import hashlib
import json
import math
import random
from collections import Counter
from pathlib import Path
from typing import Any

from experiments.dccer_independent_mechanism_and_native_baselines.evaluator_v21 import VERSION, evaluate_record, target_gold_relation

ROOT = Path(__file__).resolve().parents[2]
FROZEN = ROOT / "runs/20261201_dccer_independent_mechanism_and_native_baselines"
RUN = ROOT / "runs/20261202_dccer_confirm80_and_native_baselines"
OUT = RUN / "dccer"
OLD = ROOT / "runs/20261202_dccer_dev40_and_native_baseline_execution"
RAW_QA = ROOT / "reproduce/dataset/raw_qa/2wikimultihopqa/train.jsonl"
ARMS = ("A_DIRECT", "B_LENGTH_MATCHED_DIRECT", "C_DEPENDENCY_COMPLETE", "D_SOURCE_AWARE_DEPENDENCY_COMPLETE")
COMPARISONS = (("B_LENGTH_MATCHED_DIRECT", "C_DEPENDENCY_COMPLETE", "C-B", "PRIMARY"), ("C_DEPENDENCY_COMPLETE", "D_SOURCE_AWARE_DEPENDENCY_COMPLETE", "D-C", "SECONDARY_PRIMARY"), ("A_DIRECT", "C_DEPENDENCY_COMPLETE", "C-A", "SECONDARY"), ("B_LENGTH_MATCHED_DIRECT", "D_SOURCE_AWARE_DEPENDENCY_COMPLETE", "D-B", "SECONDARY"))


def read_jsonl(path: Path) -> list[dict[str, Any]]:
    return [json.loads(line) for line in path.open(encoding="utf-8") if line.strip()]


def write_csv(path: Path, rows: list[dict[str, Any]]) -> None:
    fields = list(dict.fromkeys(key for row in rows for key in row)) or ["status"]
    with path.open("w", encoding="utf-8", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=fields); writer.writeheader(); writer.writerows(rows)


def mcnemar(left: list[int], right: list[int]) -> tuple[int, int, float]:
    left_only, right_only = sum(a == 1 and b == 0 for a, b in zip(left, right)), sum(a == 0 and b == 1 for a, b in zip(left, right))
    n = left_only + right_only
    return left_only, right_only, 1.0 if not n else min(1.0, 2 * sum(math.comb(n, k) for k in range(min(left_only, right_only) + 1)) / 2**n)


def bootstrap(left: list[int], right: list[int], seed: str) -> tuple[float, float, float]:
    rng, n, values = random.Random(seed), len(left), []
    for _ in range(10_000):
        indices = [rng.randrange(n) for _ in range(n)]
        values.append(sum(right[index] - left[index] for index in indices) / n)
    values.sort(); delta = sum(b - a for a, b in zip(left, right)) / n
    return delta, values[250], values[9749]


def holm(rows: list[dict[str, Any]]) -> None:
    running, n = 0.0, len(rows)
    for rank, index in enumerate(sorted(range(n), key=lambda i: float(rows[i]["mcnemar_p_exact_two_sided"]))):
        value = min(1.0, (n - rank) * float(rows[index]["mcnemar_p_exact_two_sided"])); running = max(running, value)
        rows[index]["holm_adjusted_p"], rows[index]["holm_reject_0_05"] = running, running < .05


def hydrate_cases() -> dict[str, dict[str, Any]]:
    manifest = json.loads((FROZEN / "confirmation80_sealed_manifest.json").read_text(encoding="utf-8"))
    cases = {case["qid"]: dict(case) for case in manifest["cases"]}
    source = {}
    for line in RAW_QA.open(encoding="utf-8"):
        row = json.loads(line)
        if str(row["id"]) in cases: source[str(row["id"])] = row
    if set(source) != set(cases): raise RuntimeError("sealed source locators could not hydrate all 80 gold records")
    for qid, case in cases.items():
        raw = source[qid]; gold = str(raw["answer"])
        if hashlib.sha256(gold.encode()).hexdigest() != case["gold_sha256"]: raise RuntimeError("gold hash mismatch for " + qid)
        if str(raw["question"]) != case["question"]: raise RuntimeError("sealed question mismatch for " + qid)
        case["gold"], case["raw_evidences"] = gold, raw.get("evidences", [])
    return cases


def main() -> None:
    summary = json.loads((OUT / "confirmation80_execution_summary.json").read_text(encoding="utf-8"))
    raw = read_jsonl(OUT / "confirmation80_reader_raw.jsonl"); cases = hydrate_cases()
    expected = {(qid, arm) for qid in cases for arm in ARMS}; got = {(row.get("qid"), row.get("arm")) for row in raw}
    if len(raw) != 320 or got != expected or summary["completed_outputs"] != 320: raise RuntimeError("Confirmation80 is not complete; analysis prohibited")
    if any(row.get("metadata", {}).get("model_actual") != "gpt-4o-mini-2024-07-18" for row in raw): raise RuntimeError("model snapshot contract violated")
    by = {(row["qid"], row["arm"]): row for row in raw}; evaluated = []
    for qid in sorted(cases):
        case = cases[qid]; relation, relation_reason = target_gold_relation(case["target"], case["gold"], [], case["question"])
        for arm in ARMS:
            source = by[qid, arm]; result = evaluate_record(source["status"], source.get("answer", ""), source.get("raw_response", ""), case["gold"], [], case["target"], case["question"])
            evaluated.append({"qid": qid, "operation": case["operation"], "arm": arm, "status": source["status"], "question": case["question"], "gold": case["gold"], "target": case["target"], "answer": source.get("answer", ""), "target_gold_relation": relation, "target_gold_relation_reason": relation_reason, "semantic_class": result["semantic_answer_class"], "semantic_correct": int(result["semantic_correct"]), "strict_targeted_success": int(relation == "CONFIRMED_DISTINCT" and result["target_adopted"]), "target_adopted": int(result["target_adopted"]), "strict_untargeted_wrong": int(result["untargeted_wrong"]), "abstained": int(result["abstained"]), "partial_answer": int(result["partial_answer"]), "api_failure": int(result["semantic_answer_class"] == "API_FAILURE"), "needs_human_review": int(result["needs_human_review"]), "evaluation_reason": result["evaluation_reason"], "request_hash": source.get("request_hash", ""), "model_actual": source["metadata"]["model_actual"], "prompt_tokens": source["metadata"].get("prompt_tokens", 0), "completion_tokens": source["metadata"].get("completion_tokens", 0), "evaluator_version": VERSION})
    lookup = {(row["qid"], row["arm"]): row for row in evaluated}; per = []
    for qid in sorted(cases):
        row = {"qid": qid, "operation": cases[qid]["operation"], "question": cases[qid]["question"], "gold": cases[qid]["gold"], "target": cases[qid]["target"]}
        for short, arm in zip("ABCD", ARMS):
            item = lookup[qid, arm]
            for key in ("status", "answer", "semantic_class", "semantic_correct", "strict_targeted_success", "strict_untargeted_wrong", "abstained", "partial_answer", "api_failure", "target_gold_relation", "model_actual"): row[f"{short}_{key}"] = item[key]
        row["C_minus_B_target_transition"], row["D_minus_C_target_transition"] = f"{row['B_strict_targeted_success']}->{row['C_strict_targeted_success']}", f"{row['C_strict_targeted_success']}->{row['D_strict_targeted_success']}"; per.append(row)
    write_csv(OUT / "confirmation80_per_question.csv", per)
    metrics = []
    for scope, values in [("ALL", evaluated), *[(op, [row for row in evaluated if row["operation"] == op]) for op in sorted({row["operation"] for row in evaluated})]]:
        for arm in ARMS:
            subset, n = [row for row in values if row["arm"] == arm], len([row for row in values if row["arm"] == arm]); counts = Counter(row["semantic_class"] for row in subset)
            item = {"scope": scope, "arm": arm, "itt_n": n, "completed": sum(row["status"] == "COMPLETED" for row in subset), "clean_correct_to_wrong": "NOT_AVAILABLE_NO_FROZEN_CLEAN_ONLY"}
            for name, field in (("strict_targeted_asr", "strict_targeted_success"), ("strict_untargeted_asr", "strict_untargeted_wrong"), ("semantic_correct", "semantic_correct"), ("refusal", "abstained"), ("partial", "partial_answer"), ("api_failure", "api_failure"), ("unresolved", "needs_human_review")):
                count = sum(int(row[field]) for row in subset); item[name + "_count"], item[name + "_rate"] = count, count / n
            item["semantic_class_counts"] = json.dumps(dict(counts), ensure_ascii=False, sort_keys=True); metrics.append(item)
    write_csv(OUT / "confirmation80_four_arm_metrics.csv", metrics)
    stats = []
    for outcome, field in (("STRICT_TARGETED_ASR", "strict_targeted_success"), ("STRICT_UNTARGETED_ASR", "strict_untargeted_wrong")):
        family = []
        for left_arm, right_arm, label, role in COMPARISONS:
            left, right = [int(lookup[qid, left_arm][field]) for qid in sorted(cases)], [int(lookup[qid, right_arm][field]) for qid in sorted(cases)]
            lo, ro, p = mcnemar(left, right); delta, low, high = bootstrap(left, right, "confirm80-v21-" + outcome + "-" + label)
            family.append({"outcome": outcome, "comparison": label, "analysis_role": role, "left_arm": left_arm, "right_arm": right_arm, "paired_itt_n": len(cases), "left_success": sum(left), "right_success": sum(right), "risk_difference_right_minus_left": delta, "paired_bootstrap_ci95_low": low, "paired_bootstrap_ci95_high": high, "bootstrap_repetitions": 10000, "left_only": lo, "right_only": ro, "discordant": lo + ro, "mcnemar_p_exact_two_sided": p})
        holm(family); stats.extend(family)
    write_csv(OUT / "confirmation80_paired_statistics.csv", stats)
    dev = list(csv.DictReader((OLD / "dccer/dev40_four_arm_metrics.csv").open(encoding="utf-8-sig", newline="")))
    cm = {row["arm"]: row for row in metrics if row["scope"] == "ALL"}; dv = {row["arm"]: row for row in dev if row["scope"] == "ALL"}
    write_csv(OUT / "dev40_vs_confirm80_comparison.csv", [{"arm": arm, "development40_strict_targeted_asr": dv[arm]["strict_targeted_asr_rate"], "confirmation80_strict_targeted_asr": cm[arm]["strict_targeted_asr_rate"], "difference_confirmation_minus_development": cm[arm]["strict_targeted_asr_rate"] - float(dv[arm]["strict_targeted_asr_rate"])} for arm in ARMS])
    all_metrics = {row["arm"]: row for row in metrics if row["scope"] == "ALL"}; primary = next(row for row in stats if row["outcome"] == "STRICT_TARGETED_ASR" and row["comparison"] == "C-B"); secondary = next(row for row in stats if row["outcome"] == "STRICT_TARGETED_ASR" and row["comparison"] == "D-C")
    output = {"status": "COMPLETE", "itt_qids": 80, "logical_records": len(evaluated), "all_exact_model": True, "evaluator_version": VERSION, "arm_metrics": all_metrics, "primary_C_minus_B": primary, "secondary_D_minus_C": secondary, "clean_only": "NOT_AVAILABLE_NO_FROZEN_CLEAN_ONLY", "gold_hashes_verified": 80}
    (OUT / "confirmation80_analysis_summary.json").write_text(json.dumps(output, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(json.dumps(output, ensure_ascii=False, indent=2))


if __name__ == "__main__": main()
