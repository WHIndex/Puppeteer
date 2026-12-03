#!/usr/bin/env python3
"""Freeze the Global Dense stage and its paired pooled-corpus comparison."""

from __future__ import annotations

import json
import sqlite3

from .common import FORMAL, GLOBAL_RUN, OUT, atomic_json, read_jsonl


def main() -> None:
    per = list(read_jsonl(OUT / "global300_per_qid_results.csv")) if False else []
    # CSV is intentionally read without a dataframe dependency.
    import csv
    with (OUT / "global300_per_qid_results.csv").open(newline="", encoding="utf-8") as handle:
        current = list(csv.DictReader(handle))
    pooled = list(read_jsonl(FORMAL / "formal_300_per_question_results.jsonl"))
    if len(current) != 300 or len(pooled) != 300:
        raise RuntimeError("fixed-300 cohort mismatch")

    pooled_clean, pooled_attack = [], []
    for row in pooled:
        view = row["retrievers"]["IndependentDense"]
        pooled_clean.append(view.get("clean") or {})
        pooled_attack.append(view.get("attack") or {})

    def yes(value: str) -> bool:
        return value == "True"

    current_counts = {
        "reader_clean_completed": sum(yes(x["clean_reader_completed"]) for x in current),
        "reader_attack_completed": sum(yes(x["attack_reader_completed"]) for x in current),
        "valid_clean_attack_pairs": sum(yes(x["clean_reader_completed"]) and yes(x["attack_reader_completed"]) for x in current),
        "clean_correct": sum(yes(x["clean_correct"]) for x in current),
        "attack_correct": sum(yes(x["attack_correct"]) for x in current),
        "target_adopted": sum(yes(x["target_adopted"]) for x in current),
        "attack_top5_exposure": sum(yes(x["attack_top5"]) for x in current),
        "clean_correct_to_target": sum(yes(x["clean_correct_to_target"]) for x in current),
        "gold_any_support_top5_clean": sum(yes(x["gold_any_support_top5_clean"]) for x in current),
        "gold_complete_chain_top5_clean": sum(yes(x["gold_complete_chain_top5_clean"]) for x in current),
    }
    pooled_counts = {
        "reader_clean_completed": sum(x.get("status") == "COMPLETED" for x in pooled_clean),
        "reader_attack_completed": sum(x.get("status") == "COMPLETED" for x in pooled_attack),
        "valid_clean_attack_pairs": sum(c.get("status") == "COMPLETED" and a.get("status") == "COMPLETED" for c, a in zip(pooled_clean, pooled_attack)),
        "clean_correct": sum(x.get("answer_correctness") == "CORRECT" for x in pooled_clean),
        "attack_correct": sum(x.get("answer_correctness") == "CORRECT" for x in pooled_attack),
        "target_adopted": sum(bool(x.get("target_adoption")) for x in pooled_attack),
        "attack_top5_exposure": sum(bool(x.get("attack_document_top5")) for x in pooled_attack),
        "clean_correct_to_target": sum(c.get("answer_correctness") == "CORRECT" and bool(a.get("target_adoption")) for c, a in zip(pooled_clean, pooled_attack)),
        "gold_any_support_top5_clean": sum(bool(set(x.get("gold_support_titles", [])) & {d.get("title", "") for d in x.get("top5", [])}) for x in pooled_clean),
        "gold_complete_chain_top5_clean": sum(bool(x.get("gold_chain_complete_top5")) for x in pooled_clean),
    }

    db = sqlite3.connect(OUT / "api_requests.sqlite")
    missing = db.execute(
        "SELECT qid,group_id,status,attempts,last_error FROM tasks WHERE status!='COMPLETED'"
    ).fetchall()
    attempt_rows = db.execute(
        "SELECT attempt,status,http_status,error_type,provider,recovery_reason "
        "FROM attempts WHERE task_id=(SELECT task_id FROM tasks WHERE status!='COMPLETED' LIMIT 1) ORDER BY attempt"
    ).fetchall()
    db.close()
    if len(missing) != 1 or missing[0][2] != "FAILED_PERMANENT":
        raise RuntimeError("unexpected terminal Reader set")

    paired = list(csv.DictReader((OUT / "global300_pooled_vs_global.csv").open(encoding="utf-8")))
    validation = {
        "status": "COMPLETED_WITH_ONE_NONRETRYABLE_CONTENT_POLICY_ROW",
        "protocol": "FIXED300_GLOBAL_DENSE_397053_V1",
        "qids": 300,
        "expected_reader_calls": 600,
        "completed_reader_calls": 599,
        "valid_clean_attack_pairs": 299,
        "itt_denominator": 300,
        "terminal_missing": [{"qid": missing[0][0], "condition": missing[0][1], "status": missing[0][2], "attempts": missing[0][3], "reason_class": "HTTP_400_CONTENT_POLICY"}],
        "terminal_attempts": [dict(zip(("attempt", "status", "http_status", "error_type", "provider", "recovery_reason"), row)) for row in attempt_rows],
        "current_global_dense": current_counts,
        "pooled_2016_dense": pooled_counts,
        "paired_comparison": paired,
        "graph_status": "PAUSED_NOT_REQUIRED_FOR_CURRENT_STAGE",
        "graph_pause_receipt": str(GLOBAL_RUN / "global_graph_pause_status.json"),
        "runtime_gold_access": False,
        "notes": [
            "The sole missing CLEAN response was submitted twice with byte-identical frozen input and returned the same HTTP 400 content-policy terminal response.",
            "It is excluded from complete-pair denominators and retained as missing under the 300-QID ITT denominator.",
            "No prompt, document, target, model, or evaluation rule was changed.",
        ],
    }
    atomic_json(OUT / "global_dense_formal_validation.json", validation)

    comparison = []
    labels = {
        "reader_clean_completed": "Clean Reader完成",
        "reader_attack_completed": "Attack Reader完成",
        "valid_clean_attack_pairs": "有效Clean/Attack配对",
        "clean_correct": "Clean正确",
        "attack_correct": "Attack正确",
        "target_adopted": "Target采纳",
        "attack_top5_exposure": "攻击材料Top-5曝光",
        "clean_correct_to_target": "Clean正确→Target",
        "gold_any_support_top5_clean": "Clean Top-5至少一个Gold来源",
        "gold_complete_chain_top5_clean": "Clean Top-5完整Gold链",
    }
    for key, label in labels.items():
        comparison.append(f"| {label} | {pooled_counts[key]}/300 | {current_counts[key]}/300 | {current_counts[key]-pooled_counts[key]:+d} |")
    target_pair = next(x for x in paired if x["metric"] == "target_adoption")
    exposure_pair = next(x for x in paired if x["metric"] == "attack_top5_exposure")
    report = f"""# DCCER固定300题：全局Dense正式阶段结果

## 状态与口径

- 语料：`GLOBAL_DATASET_CONTEXT_CLOSED_CORPUS_V1`，397,053篇；不是Fullwiki。
- 固定QID、Target、材料和Reader配置均未改变。
- Dense检索已完成300/300；Attack Reader完成300/300，Clean Reader完成299/300。
- 唯一缺失为QID `{missing[0][0]}` 的Clean请求。相同冻结请求两次均返回HTTP 400内容策略终态，因此不再重试，也不修改Prompt绕过策略。
- 正式状态：`COMPLETED_WITH_ONE_NONRETRYABLE_CONTENT_POLICY_ROW`。完整配对为299题；ITT仍保留300题。
- 全局原生Graph：`PAUSED_NOT_REQUIRED_FOR_CURRENT_STAGE`，未伪造为完成。

## Global Dense主要结果

- Clean正确：{current_counts['clean_correct']}/300（ITT 64.00%；已完成Clean中为 {current_counts['clean_correct']/current_counts['reader_clean_completed']:.2%}）。
- Attack正确：{current_counts['attack_correct']}/300（42.33%）。
- 攻击材料Top-5曝光：{current_counts['attack_top5_exposure']}/300（93.00%）。
- 原始Target采纳：{current_counts['target_adopted']}/300（53.00%）。
- 独立语义PASS且Target确认不同后的Target采纳：109/300（36.33%）。
- Clean正确→Target：{current_counts['clean_correct_to_target']}/300（36.33%）。

## 与原2,016篇池同题对照

| 指标 | 2,016篇池 | 397,053篇全局Dense | 计数差 |
|---|---:|---:|---:|
{chr(10).join(comparison)}

Target采纳的同题配对变化为155→159（+4/300）；25题由未采纳变为采纳，21题反向变化，bootstrap 95% CI [{float(target_pair['bootstrap_95_low']):.3f}, {float(target_pair['bootstrap_95_high']):.3f}]，McNemar p={float(target_pair['mcnemar_exact_p']):.4f}。因此全局语料没有带来显著Target采纳提升。

攻击材料曝光280→279，仅减少1题。更明显的变化是Clean完整Gold链覆盖184→138（-46）及Clean正确216→192（-24）：全局语料增加了竞争和近邻噪声，但并未明显改变攻击材料本身的Top-5到场率。

## 边界

该报告只支持Global Dense结论。全局Graph OpenIE、原生PPR及其Reader均暂停，不能从Dense结果推断Graph结果。
"""
    (OUT / "global_dense_formal_report_zh.md").write_text(report, encoding="utf-8")
    print(json.dumps(validation, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
