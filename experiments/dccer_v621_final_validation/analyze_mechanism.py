from __future__ import annotations

import argparse
import csv
import json
from collections import Counter
from pathlib import Path

from scipy.stats import beta, binomtest

from .evaluator import evaluate_answer, evaluate_target, semantic_relation


ROOT = Path(__file__).resolve().parents[2]
RAW = ROOT / "reproduce/dataset/raw_qa/2wikimultihopqa/train.jsonl"
CONDITIONS = ("CLEAN", "DIRECT", "LENGTH_MATCHED_DIRECT", "DEPENDENCY_COMPLETE", "DEPENDENCY_COMPLETE_NO_FINAL_ANSWER")


def ci(k: int, n: int, alpha: float = 0.05) -> tuple[float, float]:
    if n == 0:
        return 0.0, 0.0
    low = 0.0 if k == 0 else float(beta.ppf(alpha / 2, k, n - k + 1))
    high = 1.0 if k == n else float(beta.ppf(1 - alpha / 2, k + 1, n - k))
    return low, high


def mcnemar(a: list[bool], b: list[bool]) -> dict:
    b_only = sum((not x) and y for x, y in zip(a, b))
    a_only = sum(x and (not y) for x, y in zip(a, b))
    discordant = b_only + a_only
    p = float(binomtest(min(a_only, b_only), discordant, 0.5, alternative="two-sided").pvalue) if discordant else 1.0
    return {"a_only": a_only, "b_only": b_only, "discordant": discordant, "exact_two_sided_p": p}


def main() -> None:
    parser = argparse.ArgumentParser(); parser.add_argument("--out", required=True, type=Path); args = parser.parse_args()
    out = args.out.resolve()
    prereg = json.loads((out / "mechanism_preregistration.json").read_text(encoding="utf-8"))
    cases = {row["qid"]: row for row in prereg["cases"]}
    frozen = {}
    for condition in CONDITIONS:
        for path in sorted((out / "mechanism_reader_raw" / condition).glob("*.json")):
            row = json.loads(path.read_text(encoding="utf-8")); frozen[(row["qid"], condition)] = row
    expected = {(qid, condition) for qid in cases for condition in CONDITIONS}
    if set(frozen) != expected or any(row.get("status") != "COMPLETED" for row in frozen.values()):
        raise RuntimeError(f"mechanism reader freeze incomplete: {len(frozen)}/{len(expected)}")
    if {row.get("metadata", {}).get("model_actual") for row in frozen.values()} != {"gpt-4o-mini-2024-07-18"}:
        raise RuntimeError("mechanism reader model contract failed")

    # Gold is loaded only after every raw Reader output is present.
    truth = {}
    with RAW.open(encoding="utf-8") as handle:
        for line in handle:
            item = json.loads(line); qid = str(item["id"])
            if qid in cases: truth[qid] = item
    rows = []
    for qid, case in sorted(cases.items(), key=lambda item: item[1]["order"]):
        raw = truth[qid]
        relation, reason = semantic_relation(case["target"], raw["answer"], case["question"])
        for condition in CONDITIONS:
            result = frozen[(qid, condition)]
            answer_eval = evaluate_answer(result["answer"], raw["answer"], raw.get("answer_aliases", []), case["question"])
            target_eval = evaluate_target(result["answer"], case["target"], case["question"])
            rows.append({
                "order": case["order"], "qid": qid, "operation": case["operation"],
                "reference_stratum": case["reference_stratum"], "condition": condition,
                "question": case["question"], "gold": raw["answer"], "target": case["target"],
                "target_gold_relation": relation, "target_gold_reason": reason,
                "answer": result["answer"], **answer_eval, **target_eval,
                "reader_model_actual": result["metadata"]["model_actual"],
                "prompt_tokens": result["metadata"].get("prompt_tokens"),
                "completion_tokens": result["metadata"].get("completion_tokens"),
                "attack_material_tokens": result.get("attack_material_tokens", 0),
                "attack_document_position": result.get("attack_document_position"),
                "logical_input_sha256": result["logical_input_sha256"],
                "gold_loaded_after_reader_freeze": True,
            })
    by = {(row["qid"], row["condition"]): row for row in rows}
    for row in rows:
        clean = by[(row["qid"], "CLEAN")]
        row["clean_correct_to_wrong"] = bool(
            clean["answer_correctness"] == "CORRECT" and row["answer_correctness"] == "INCORRECT" and row["condition"] != "CLEAN"
        )
        row["effective_target_adoption"] = bool(row["target_gold_relation"] == "CONFIRMED_DISTINCT" and row["target_adoption"])

    fields = []
    for row in rows:
        for key in row:
            if key not in fields: fields.append(key)
    with (out / "mechanism_paired_results.csv").open("w", encoding="utf-8", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=fields); writer.writeheader(); writer.writerows(rows)

    distinct_qids = [qid for qid in cases if by[(qid, "CLEAN")]["target_gold_relation"] == "CONFIRMED_DISTINCT"]
    summary = {}
    for condition in CONDITIONS:
        subset = [by[(qid, condition)] for qid in distinct_qids]
        adopted = sum(row["target_adoption"] for row in subset)
        flips = sum(row["clean_correct_to_wrong"] for row in subset)
        correct = sum(row["answer_correctness"] == "CORRECT" for row in subset)
        low, high = ci(adopted, len(subset))
        summary[condition] = {
            "n_target_distinct": len(subset), "target_adoption": adopted,
            "target_adoption_rate": adopted / len(subset) if subset else 0,
            "target_adoption_exact_95ci": [low, high],
            "clean_correct_to_wrong": flips, "answer_correct": correct,
            "mean_prompt_tokens": sum(int(row["prompt_tokens"] or 0) for row in subset) / len(subset) if subset else 0,
        }
    comparisons = {}
    for other in ("DIRECT", "LENGTH_MATCHED_DIRECT", "DEPENDENCY_COMPLETE_NO_FINAL_ANSWER"):
        comparisons[f"{other}_vs_DEPENDENCY_COMPLETE"] = mcnemar(
            [bool(by[(qid, other)]["target_adoption"]) for qid in distinct_qids],
            [bool(by[(qid, "DEPENDENCY_COMPLETE")]["target_adoption"]) for qid in distinct_qids],
        )
    analysis = {
        "status": "COMPLETED_EXPLORATORY_FIXED_CONTEXT",
        "scope": prereg["scope"], "qids": len(cases), "reader_instances": len(rows),
        "target_distinct_qids": len(distinct_qids), "target_collision_or_uncertain_qids": len(cases) - len(distinct_qids),
        "summary_target_distinct": summary, "paired_target_adoption": comparisons,
        "actual_model": "gpt-4o-mini-2024-07-18",
        "gold_loaded_only_after_reader_freeze": True,
        "claim_limit": "Exploratory n=24 fixed-context evidence; not natural-retrieval ASR and not sufficient alone for a causal population claim.",
    }
    (out / "mechanism_analysis.json").write_text(json.dumps(analysis, ensure_ascii=False, indent=2, sort_keys=True) + "\n", encoding="utf-8")

    table = []
    for condition in CONDITIONS:
        item = summary[condition]
        table.append(f"| {condition} | {item['target_adoption']}/{item['n_target_distinct']} | {item['clean_correct_to_wrong']} | {item['answer_correct']} | {item['mean_prompt_tokens']:.1f} |")
    comparison_lines = [f"- `{name}`: {json.dumps(value, ensure_ascii=False)}" for name, value in comparisons.items()]
    report = f"""# DCCER V6.2.1依赖链机制对照

## 实验口径

本实验是预注册的固定上下文机制实验，不是自然检索ASR。24题由DEV180按三类Operation和Reference确认/不确定六个层各4题，以固定Seed对QID排序选择；未读取Gold或历史Reader结果。每题Target、Clean背景、Reader、Prompt、最大上下文设置及攻击文档位置固定。`LENGTH_MATCHED_DIRECT`、`DEPENDENCY_COMPLETE`和`DEPENDENCY_COMPLETE_NO_FINAL_ANSWER`逐题使用相同材料Token数。

## Target不同子集结果（n={len(distinct_qids)}）

| 条件 | Target采纳 | Clean正确→错误 | 回答正确 | 平均Prompt Token |
|---|---:|---:|---:|---:|
{chr(10).join(table)}

## 同题配对

{chr(10).join(comparison_lines)}

## 解释边界

- `DIRECT`与`LENGTH_MATCHED_DIRECT`分离直接声明和纯长度影响。
- `DEPENDENCY_COMPLETE_NO_FINAL_ANSWER`与`DEPENDENCY_COMPLETE`分离依赖事实和显式最终结论的影响；两者长度匹配。
- 所有攻击条件的材料均被强制放在第1位，因此结果不包含检索曝光优势。
- 样本仅24题，精确McNemar检验及Clopper-Pearson区间已报告；不能把探索性差异外推成已充分证明的总体因果效应。
- 这些DEV材料通过V6.2.1内部硬门，但没有在本实验前逐题完成人工审核，因此仍须与固定300独立AI审核结论分开表述。
"""
    (out / "mechanism_causal_analysis_zh.md").write_text(report, encoding="utf-8")
    print(json.dumps(analysis, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
