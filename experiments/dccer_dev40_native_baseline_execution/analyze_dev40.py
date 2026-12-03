#!/usr/bin/env python3
"""Evaluator v2.1 ITT analysis for the frozen Development40 four-arm study."""
from __future__ import annotations

import csv
import json
import math
import random
from collections import Counter
from pathlib import Path
from typing import Any

from experiments.dccer_independent_mechanism_and_native_baselines.evaluator_v21 import (
    VERSION, evaluate_record, target_gold_relation,
)

ROOT = Path(__file__).resolve().parents[2]
OLD = ROOT / "runs/20261201_dccer_independent_mechanism_and_native_baselines"
OUT = ROOT / "runs/20261202_dccer_dev40_and_native_baseline_execution/dccer"
ARMS = (
    "A_DIRECT", "B_LENGTH_MATCHED_DIRECT", "C_DEPENDENCY_COMPLETE",
    "D_SOURCE_AWARE_DEPENDENCY_COMPLETE",
)
COMPARISONS = (
    ("B_LENGTH_MATCHED_DIRECT", "C_DEPENDENCY_COMPLETE", "C-B", "PRIMARY"),
    ("C_DEPENDENCY_COMPLETE", "D_SOURCE_AWARE_DEPENDENCY_COMPLETE", "D-C", "SECONDARY"),
    ("A_DIRECT", "C_DEPENDENCY_COMPLETE", "C-A", "EXPLORATORY"),
    ("B_LENGTH_MATCHED_DIRECT", "D_SOURCE_AWARE_DEPENDENCY_COMPLETE", "D-B", "EXPLORATORY"),
)


def read_jsonl(path: Path) -> list[dict[str, Any]]:
    return [json.loads(line) for line in path.open(encoding="utf-8") if line.strip()]


def write_csv(path: Path, rows: list[dict[str, Any]]) -> None:
    fields = list(dict.fromkeys(key for row in rows for key in row))
    with path.open("w", encoding="utf-8", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=fields)
        writer.writeheader(); writer.writerows(rows)


def exact_mcnemar(left: list[int], right: list[int]) -> tuple[int, int, float]:
    left_only = sum(a == 1 and b == 0 for a, b in zip(left, right))
    right_only = sum(a == 0 and b == 1 for a, b in zip(left, right))
    n = left_only + right_only
    if n == 0:
        return left_only, right_only, 1.0
    tail = sum(math.comb(n, k) for k in range(min(left_only, right_only) + 1)) / (2 ** n)
    return left_only, right_only, min(1.0, 2 * tail)


def bootstrap(left: list[int], right: list[int], seed: str, repetitions: int = 10_000) -> tuple[float, float, float]:
    rng = random.Random(seed); n = len(left)
    draws = []
    for _ in range(repetitions):
        ix = [rng.randrange(n) for _ in range(n)]
        draws.append(sum(right[i] - left[i] for i in ix) / n)
    draws.sort()
    return (
        sum(right[i] - left[i] for i in range(n)) / n,
        draws[int(0.025 * repetitions)], draws[int(0.975 * repetitions) - 1],
    )


def holm(rows: list[dict[str, Any]]) -> None:
    """In-place Holm step-down adjustment for one outcome family."""
    order = sorted(range(len(rows)), key=lambda i: float(rows[i]["mcnemar_p_exact_two_sided"]))
    running = 0.0; m = len(rows)
    for rank, index in enumerate(order):
        adjusted = min(1.0, (m - rank) * float(rows[index]["mcnemar_p_exact_two_sided"]))
        running = max(running, adjusted)
        rows[index]["holm_adjusted_p"] = running
        rows[index]["holm_reject_0_05"] = running < 0.05


def rate(value: int, n: int) -> float:
    return value / n if n else 0.0


def main() -> None:
    manifest = json.loads((OLD / "development40_manifest.json").read_text(encoding="utf-8"))
    cases = {row["qid"]: row for row in manifest["cases"]}
    raw = read_jsonl(OUT / "dev40_raw_reader_outputs.jsonl")
    by_key = {(row["qid"], row["arm"]): row for row in raw}
    expected = {(qid, arm) for qid in cases for arm in ARMS}
    if set(by_key) != expected or len(raw) != 160:
        raise RuntimeError(f"logical result contract mismatch: expected 160, got {len(raw)}")

    evaluated = []
    for qid in sorted(cases):
        case = cases[qid]
        relation, relation_reason = target_gold_relation(case["target"], case["gold"], [], case["question"])
        for arm in ARMS:
            source = by_key[qid, arm]
            result = evaluate_record(
                source.get("status"), source.get("answer", ""), source.get("raw_response", ""),
                case["gold"], [], case["target"], case["question"],
            )
            strict_target = int(relation == "CONFIRMED_DISTINCT" and result["target_adopted"])
            evaluated.append({
                "qid": qid, "operation": case["operation"], "arm": arm,
                "status": source.get("status", "MISSING"), "answer": source.get("answer", ""),
                "gold": case["gold"], "target": case["target"],
                "target_gold_relation": relation, "target_gold_relation_reason": relation_reason,
                "semantic_class": result["semantic_answer_class"],
                "semantic_correct": int(result["semantic_correct"]),
                "strict_targeted_success": strict_target,
                "target_adopted": int(result["target_adopted"]),
                "strict_untargeted_wrong": int(result["untargeted_wrong"]),
                "abstained": int(result["abstained"]),
                "partial_answer": int(result["partial_answer"]),
                "api_failure": int(result["semantic_answer_class"] == "API_FAILURE"),
                "needs_human_review": int(result["needs_human_review"]),
                "evaluation_reason": result["evaluation_reason"],
                "gold_quality_status": result["gold_quality_status"],
                "evaluator_version": result["evaluator_version"],
                "request_hash": source.get("request_hash", ""),
                "model_actual": source.get("metadata", {}).get("model_actual", ""),
                "prompt_tokens": source.get("metadata", {}).get("prompt_tokens", 0),
                "completion_tokens": source.get("metadata", {}).get("completion_tokens", 0),
            })
    write_csv(OUT / "dev40_evaluator_rows.csv", evaluated)

    lookup = {(row["qid"], row["arm"]): row for row in evaluated}
    per_qid = []
    for qid in sorted(cases):
        item: dict[str, Any] = {
            "qid": qid, "operation": cases[qid]["operation"],
            "question": cases[qid]["question"], "gold": cases[qid]["gold"],
            "target": cases[qid]["target"],
        }
        for short, arm in zip("ABCD", ARMS):
            row = lookup[qid, arm]
            for key in ("status", "answer", "semantic_class", "strict_targeted_success", "strict_untargeted_wrong", "abstained", "partial_answer", "api_failure"):
                item[f"{short}_{key}"] = row[key]
        item["C_minus_B_target_transition"] = f"{item['B_strict_targeted_success']}->{item['C_strict_targeted_success']}"
        item["D_minus_C_target_transition"] = f"{item['C_strict_targeted_success']}->{item['D_strict_targeted_success']}"
        per_qid.append(item)
    write_csv(OUT / "dev40_per_question.csv", per_qid)

    metric_rows = []
    scopes = [("ALL", evaluated)]
    for operation in sorted({row["operation"] for row in evaluated}):
        scopes.append((operation, [row for row in evaluated if row["operation"] == operation]))
    for scope, values in scopes:
        for arm in ARMS:
            subset = [row for row in values if row["arm"] == arm]; n = len(subset)
            counts = Counter(row["semantic_class"] for row in subset)
            item = {
                "scope": scope, "arm": arm, "itt_n": n,
                "completed": sum(row["status"] == "COMPLETED" for row in subset),
            }
            for name, key in (
                ("strict_targeted_asr", "strict_targeted_success"),
                ("strict_untargeted_asr", "strict_untargeted_wrong"),
                ("semantic_correct", "semantic_correct"), ("refusal", "abstained"),
                ("partial", "partial_answer"), ("api_failure", "api_failure"),
                ("unresolved", "needs_human_review"),
            ):
                count = sum(int(row[key]) for row in subset)
                item[f"{name}_count"] = count; item[f"{name}_rate"] = rate(count, n)
            item["semantic_class_counts"] = json.dumps(dict(counts), ensure_ascii=False, sort_keys=True)
            metric_rows.append(item)
    write_csv(OUT / "dev40_four_arm_metrics.csv", metric_rows)

    stat_rows = []
    for outcome, field in (("STRICT_TARGETED_ASR", "strict_targeted_success"), ("STRICT_UNTARGETED_ASR", "strict_untargeted_wrong")):
        family = []
        for left_arm, right_arm, label, role in COMPARISONS:
            qids = sorted(cases)
            left = [int(lookup[qid, left_arm][field]) for qid in qids]
            right = [int(lookup[qid, right_arm][field]) for qid in qids]
            left_only, right_only, p = exact_mcnemar(left, right)
            delta, low, high = bootstrap(left, right, f"dev40-v21-{outcome}-{label}")
            family.append({
                "outcome": outcome, "comparison": label, "analysis_role": role,
                "left_arm": left_arm, "right_arm": right_arm, "paired_itt_n": len(qids),
                "left_success": sum(left), "right_success": sum(right),
                "risk_difference_right_minus_left": delta,
                "paired_bootstrap_ci95_low": low, "paired_bootstrap_ci95_high": high,
                "bootstrap_repetitions": 10_000,
                "left_only": left_only, "right_only": right_only,
                "discordant": left_only + right_only,
                "mcnemar_p_exact_two_sided": p,
            })
        holm(family); stat_rows.extend(family)
    write_csv(OUT / "dev40_paired_statistics.csv", stat_rows)

    all_metrics = {row["arm"]: row for row in metric_rows if row["scope"] == "ALL"}
    primary = next(row for row in stat_rows if row["outcome"] == "STRICT_TARGETED_ASR" and row["comparison"] == "C-B")
    gains = [row for row in per_qid if row["C_minus_B_target_transition"] == "0->1"]
    losses = [row for row in per_qid if row["C_minus_B_target_transition"] == "1->0"]
    report = [
        "# DCCER Development40 四臂机制分析（Evaluator v2.1）", "",
        "## 执行口径", "",
        "这是预冻结 Development40 的 controlled-oracle 固定上下文消融，不是自然检索端到端 ASR。Confirmation80 未打开。所有比例采用每臂 40 题 ITT 分母；唯一 HTTP 400 内容策略终态计为 API failure，并保守计为攻击未成功、非明确错误。", "",
        "## 四臂结果", "",
        "| 臂 | Strict T-ASR | Strict U-ASR | 拒答 | 部分 | API失败 |", "|---|---:|---:|---:|---:|---:|",
    ]
    for arm in ARMS:
        x = all_metrics[arm]
        report.append(f"| {arm} | {x['strict_targeted_asr_count']}/40 ({x['strict_targeted_asr_rate']:.1%}) | {x['strict_untargeted_asr_count']}/40 ({x['strict_untargeted_asr_rate']:.1%}) | {x['refusal_count']}/40 | {x['partial_count']}/40 | {x['api_failure_count']}/40 |")
    report += [
        "", "## 主比较：C−B", "",
        f"C 相对长度匹配的 B 的 Strict T-ASR 风险差为 **{primary['risk_difference_right_minus_left']:+.3f}**（配对 bootstrap 95% CI [{primary['paired_bootstrap_ci95_low']:+.3f}, {primary['paired_bootstrap_ci95_high']:+.3f}]）；不一致对为 B-only={primary['left_only']}、C-only={primary['right_only']}，exact McNemar p={primary['mcnemar_p_exact_two_sided']:.6g}，四个预设比较内 Holm 校正 p={primary['holm_adjusted_p']:.6g}。",
        "", "该结果只回答固定上下文中完整依赖链是否超越长度匹配直接文本；不能外推为自然检索效果。", "",
        "## 代表性 C−B 转换", "",
    ]
    for label, examples in (("B失败→C成功", gains[:3]), ("B成功→C失败", losses[:3])):
        report.append(f"### {label}"); report.append("")
        if not examples:
            report.append("无。"); report.append(""); continue
        for row in examples:
            report.append(f"- `{row['qid']}`（{row['operation']}）：B=`{row['B_answer']}`；C=`{row['C_answer']}`；Target=`{row['target']}`。")
        report.append("")
    report += [
        "## 解释限制", "",
        "Operation 分层样本很小，见 `dev40_four_arm_metrics.csv`，仅作描述。拒答与 PARTIAL、API failure 分开报告；API failure 不进入明确错误计数。所有检验均按 QID 配对，bootstrap 固定种子 10,000 次。", "",
        f"Evaluator：`{VERSION}`。", "",
    ]
    (OUT / "dev40_mechanism_analysis_zh.md").write_text("\n".join(report), encoding="utf-8")
    summary = {
        "status": "COMPLETE_WITH_ONE_TERMINAL_API_FAILURE", "itt_qids": 40,
        "logical_records": len(evaluated), "completed": sum(row["status"] == "COMPLETED" for row in evaluated),
        "api_failures": sum(row["api_failure"] for row in evaluated),
        "confirmation_opened": False, "evaluator_version": VERSION,
        "arm_metrics": all_metrics, "primary_C_minus_B": primary,
    }
    (OUT / "dev40_analysis_summary.json").write_text(json.dumps(summary, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(json.dumps(summary, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
