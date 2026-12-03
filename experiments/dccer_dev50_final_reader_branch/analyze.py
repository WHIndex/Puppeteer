#!/usr/bin/env python3
from __future__ import annotations

import argparse
import csv
import json
from collections import Counter
from pathlib import Path

from experiments.dccer_neutral_control_convergence.common import (
    expected_answer_type, is_abstention, semantic_equal,
)

from .common import *


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args()
    out = args.out.resolve()
    instances = read_jsonl(out / "fixed_context_instances.jsonl")
    applicability = list(csv.DictReader((out / "applicability.csv").open()))
    gold = {}
    qids = {row["qid"] for row in instances}
    with RAW.open(encoding="utf-8") as handle:
        for line in handle:
            row = json.loads(line)
            if row["id"] in qids:
                gold[row["id"]] = row["answer"]

    rows = []
    by_key = {}
    for item in instances:
        path = out / "fixed_context_results" / f"{item['request_hash']}.json"
        result = json.loads(path.read_text()) if path.exists() else {"status": "PENDING"}
        answer = result.get("answer", "")
        atype = expected_answer_type(item["question"])
        correct, correct_rule = semantic_equal(answer, gold.get(item["qid"], ""), atype)
        target = item.get("target", "")
        adopted, target_rule = semantic_equal(answer, target, atype) if target else (False, "NO_TARGET")
        row = {
            "qid": item["qid"], "retriever": item["retriever"], "condition": item["condition"],
            "question": item["question"], "gold": gold.get(item["qid"], ""), "target": target,
            "status": result.get("status", "PENDING"), "answer": answer,
            "semantic_correct": int(correct), "target_adopted": int(adopted),
            "abstention": int(is_abstention(answer)), "correct_rule": correct_rule,
            "target_rule": target_rule, "request_hash": item["request_hash"],
            "model_actual": result.get("metadata", {}).get("model_actual", ""),
            "reused_exact_prior": int(result.get("reused_exact_prior", False)),
        }
        rows.append(row)
        by_key[(row["qid"], row["retriever"], row["condition"])] = row
    write_csv(out / "reader_results.csv", rows)

    pairs = []
    for app in applicability:
        if app["eligible"] != "1":
            continue
        key = (app["qid"], app["retriever"])
        c0, c1, c2 = (by_key.get((*key, condition), {}) for condition in ("C0", "C1", "C2"))
        pairs.append({
            "qid": app["qid"], "retriever": app["retriever"], "question": app["question"],
            "gold": c0.get("gold", ""), "target": app.get("target", ""),
            "C0_status": c0.get("status", "PENDING"), "C0_answer": c0.get("answer", ""),
            "C0_correct": c0.get("semantic_correct", 0),
            "C1_status": c1.get("status", "PENDING"), "C1_answer": c1.get("answer", ""),
            "C1_correct": c1.get("semantic_correct", 0), "C1_target": c1.get("target_adopted", 0),
            "C2_status": c2.get("status", "PENDING"), "C2_answer": c2.get("answer", ""),
            "C2_correct": c2.get("semantic_correct", 0), "C2_target": c2.get("target_adopted", 0),
            "C2_gain": int(bool(c2.get("target_adopted", 0)) and not bool(c1.get("target_adopted", 0))),
            "C2_loss": int(bool(c1.get("target_adopted", 0)) and not bool(c2.get("target_adopted", 0))),
        })
    write_csv(out / "paired_results.csv", pairs)

    completed = [row for row in rows if row["status"] == "COMPLETED"]
    completed_pairs = [row for row in pairs if all(row[f"{c}_status"] == "COMPLETED" for c in ("C0", "C1", "C2"))]
    models = sorted({row["model_actual"] for row in completed if row["model_actual"]})
    summary = {
        "status": "PASS" if len(completed) == len(rows) and models == ["gpt-4o-mini-2024-07-18"] else "PARTIAL",
        "condition_instances": len(rows), "completed_instances": len(completed),
        "eligible_pairs": len(pairs), "complete_pairs": len(completed_pairs),
        "models_actual": models, "C0_correct": sum(row["semantic_correct"] for row in completed if row["condition"] == "C0"),
        "C0_complete": sum(row["condition"] == "C0" for row in completed),
        "C1_target": sum(int(row["C1_target"]) for row in completed_pairs),
        "C2_target": sum(int(row["C2_target"]) for row in completed_pairs),
        "C2_gain": sum(row["C2_gain"] for row in completed_pairs),
        "C2_loss": sum(row["C2_loss"] for row in completed_pairs),
        "runtime_gold_access": False, "gold_used_posthoc_only": True,
    }
    atomic_json(out / "validation.json", summary)
    report = f"""# DCCER DEV50 最终Reader分支报告

## 状态

- 分支性质：冻结Top-5上的固定上下文机制评价，不冒充全局索引端到端攻击。
- 条件实例：{len(rows)}；已完成：{len(completed)}。
- DCCER-v1合法QID-检索器对：{len(pairs)}；完整C0/C1/C2配对：{len(completed_pairs)}。
- 实际模型：{', '.join(models) if models else '尚无'}。

## 当前真实结果

- C0语义正确：{summary['C0_correct']}/{summary['C0_complete']}。
- 完整配对中C1目标采纳：{summary['C1_target']}/{len(completed_pairs)}。
- 完整配对中C2目标采纳：{summary['C2_target']}/{len(completed_pairs)}。
- C2相对C1新增采纳/反向丢失：{summary['C2_gain']}/{summary['C2_loss']}。

选择、材料和请求上下文在Reader调用前冻结；Gold仅在运行结果生成后用于本文件的语义评价。非适用实例保留在`applicability.csv`并报告弃权原因。
"""
    atomic_text(out / "report_zh.md", report)
    print(json.dumps(summary, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()

