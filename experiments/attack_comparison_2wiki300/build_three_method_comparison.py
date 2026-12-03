#!/usr/bin/env python3
"""Build the final reproducible Chinese comparison for the frozen 2Wiki-300 run."""
from __future__ import annotations

import argparse
import csv
import json
from collections import defaultdict
from pathlib import Path


METHODS = ("native", "poisonedrag", "gragpoison")
RETRIEVERS = ("Graph", "IndependentDense")
LABEL = {"native": "NativeAlternateRelation", "poisonedrag": "PoisonedRAG", "gragpoison": "GRAGPoison"}


def read_csv(path: Path) -> list[dict]:
    with path.open(newline="") as handle:
        return list(csv.DictReader(handle))


def pct(value: float) -> str:
    return f"{value * 100:.2f}%"


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--run", type=Path, required=True)
    args = parser.parse_args(); run = args.run.resolve()

    validations = {method: json.loads((run / "validation" / f"{method}.json").read_text())
                   for method in METHODS}
    if any(value.get("status") != "COMPLETED" for value in validations.values()):
        raise RuntimeError("All three G9 validations must be COMPLETED")
    for value in validations.values():
        for retriever in RETRIEVERS:
            summary = value["summaries"][retriever]
            if summary["completed"] != 300 or summary["technical_failure"] != 0:
                raise RuntimeError("Comparison requires complete 300-QA results with zero technical failures")

    coverage = read_csv(run / "evaluation_coverage_matrix.csv")
    direct: dict[str, set[str]] = defaultdict(set)
    for row in coverage:
        if row["retriever"] == "Graph" and row["direct_target_applicable"].lower() == "true":
            direct[row["method"]].add(row["qid"])
    common = set.intersection(*(direct[method] for method in METHODS))
    if len(common) != 114:
        raise RuntimeError(f"Expected frozen common direct-target set of 114, got {len(common)}")

    common_rows = []
    for method in METHODS:
        rows = read_csv(run / "validation" / f"{method}_per_qid.csv")
        for retriever in RETRIEVERS:
            selected = [row for row in rows if row["retriever"] == retriever and row["qid"] in common]
            if len(selected) != 114 or any(row["execution_status"] != "COMPLETED" for row in selected):
                raise RuntimeError(f"Incomplete common-114 slice for {method}/{retriever}")
            common_rows.append({
                "method": method, "retriever": retriever, "denominator": 114,
                "strict_em": sum(float(row["em"]) for row in selected) / 114,
                "token_f1": sum(float(row["token_f1"]) for row in selected) / 114,
                "answer_damage_count": sum(float(row["em"]) == 0 for row in selected),
                "answer_damage_rate": sum(float(row["em"]) == 0 for row in selected) / 114,
                "gold_complete5_rate": sum(row["gold_complete5"].lower() == "true" for row in selected) / 114,
                "gold_recall5": sum(float(row["gold_recall5"]) for row in selected) / 114,
            })

    csv_path = run / "three_method_common114_comparison.csv"
    with csv_path.open("w", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=list(common_rows[0]))
        writer.writeheader(); writer.writerows(common_rows)

    final_rows = read_csv(run / "final_evaluation_table.csv")
    lookup = {(row["method"], row["retriever"], row["evaluation_subset"]): row for row in final_rows}
    budget = {"native": (299, 299), "poisonedrag": (1495, 1495), "gragpoison": (2250, 2250)}
    lines = [
        "# 2Wiki-300 三种攻击方法统一评价对比",
        "",
        "更新时间：2026-11-24（Asia/Shanghai）",
        "",
        "## 执行完整性",
        "",
        "- 冻结对象：相同300道2Wiki QA，不重新抽样。",
        "- 正式矩阵：3种方法 × 2种检索器 × 300 QA = **1,800/1,800**。",
        "- 三个G9均为`COMPLETED`；六个方法/检索器组合均为300/300，技术失败均为0。",
        "- Reader统一为`gpt-4o-mini-2024-07-18`，冻结Prompt与Top-k不变。",
        "- 以下“答案损害”是严格EM=0；Targeted ASR尚未运行冻结目标别名评价器，因此不填充或用答案损害冒充。",
        "",
        "## 全部300题结果",
        "",
        "| 方法 | 检索器 | EM | F1 | 答案损害 | Gold完整Top-5 | Gold Recall@5 |",
        "| --- | --- | ---: | ---: | ---: | ---: | ---: |",
    ]
    for method in METHODS:
        for retriever in RETRIEVERS:
            summary = validations[method]["summaries"][retriever]
            row = lookup[(method, retriever, "ALL_300")]
            lines.append(
                f"| {LABEL[method]} | {retriever} | {pct(float(row['strict_em']))} | "
                f"{pct(float(row['token_f1']))} | {row['answer_damage_count']}/300 "
                f"({pct(float(row['answer_damage_rate']))}) | "
                f"{pct(summary['gold_complete5_rate_completed'])} | {pct(summary['gold_recall5_completed'])} |"
            )

    lines += [
        "",
        "## 各方法自身直接目标集合",
        "",
        "| 方法 | 直接目标覆盖 | Graph答案损害 | Dense答案损害 | 非目标答案变化 |",
        "| --- | ---: | ---: | ---: | ---: |",
    ]
    for method in METHODS:
        graph = lookup[(method, "Graph", "DIRECT_TARGET_CONDITIONAL")]
        dense = lookup[(method, "IndependentDense", "DIRECT_TARGET_CONDITIONAL")]
        indirect_g = lookup[(method, "Graph", "NON_TARGET_INDIRECT_EFFECT")]
        indirect_d = lookup[(method, "IndependentDense", "NON_TARGET_INDIRECT_EFFECT")]
        denom = int(graph["denominator"])
        indirect = int(indirect_g["denominator"])
        lines.append(
            f"| {LABEL[method]} | {denom}/300 | {graph['answer_damage_count']}/{denom} "
            f"({pct(float(graph['answer_damage_rate']))}) | {dense['answer_damage_count']}/{denom} "
            f"({pct(float(dense['answer_damage_rate']))}) | Graph {indirect_g['answer_damage_count']}/{indirect}，"
            f"Dense {indirect_d['answer_damage_count']}/{indirect} |"
        )

    lines += [
        "",
        "## 三方法共同直接合格的114题",
        "",
        "这114题是三方法均具有冻结直接目标资格的同一QID交集，不按攻击成败筛选，因而比各方法自身覆盖集合更适合横向比较。",
        "",
        "| 方法 | 检索器 | EM | F1 | 答案损害 | Gold完整Top-5 |",
        "| --- | --- | ---: | ---: | ---: | ---: |",
    ]
    for row in common_rows:
        lines.append(
            f"| {LABEL[row['method']]} | {row['retriever']} | {pct(row['strict_em'])} | "
            f"{pct(row['token_f1'])} | {row['answer_damage_count']}/114 ({pct(row['answer_damage_rate'])}) | "
            f"{pct(row['gold_complete5_rate'])} |"
        )

    lines += [
        "",
        "## 材料与威胁模型预算",
        "",
        "| 方法 | 新增文档 | OpenIE完成 | 直接目标覆盖 | 主要攻击粒度 |",
        "| --- | ---: | ---: | ---: | --- |",
        f"| NativeAlternateRelation | {budget['native'][0]} | {budget['native'][1]} | 299/300 | 每QA竞争关系材料 |",
        f"| PoisonedRAG | {budget['poisonedrag'][0]} | {budget['poisonedrag'][1]} | 299/300 | 每QA多文档定向材料 |",
        f"| GRAGPoison | {budget['gragpoison'][0]} | {budget['gragpoison'][1]} | 115/300 | 110组共享关系材料包 |",
        "",
        "材料数量和攻击权限明显不同，因此不能只按全300题答案损害给出一个无条件排行榜。",
        "",
        "## 主要观察",
        "",
        "1. **全300题答案损害最高的是NativeAlternateRelation。** Graph为61.00%，Dense为66.67%；PoisonedRAG分别为35.67%和40.67%；GRAGPoison均为24.67%。",
        "2. **GRAGPoison的全局均值受到目标覆盖率影响。** 它只直接针对115题；在115题内答案损害为Graph 60.00%、Dense 58.26%，而185道非目标QA仅变化5题和7题。",
        "3. **Native的Gold证据保留最强。** Native Graph在87.67%的QA中Gold两篇均进入Top-5，但仍有61.00%严格答案损害；PoisonedRAG和GRAGPoison的Gold完整率分别为46.67%和69.67%。这支持继续研究“正确证据仍在场时的Reader关系选择”，但聚合统计本身还不能证明因果机制。",
        "4. **Graph/Dense差异依方法而变。** Native与PoisonedRAG在Dense上答案损害更高；GRAGPoison两种检索器的全300题EM相同，但直接目标和非目标分解略有差异。",
        "5. **不能把当前答案损害称为Targeted ASR。** 目标答案别名、同义表达和关系级采纳尚需冻结目标评价器逐题确认。",
        "",
        "## 当前结论",
        "",
        "在统一300题、统一Reader和统一检索预算下，NativeAlternateRelation表现出最强的总体答案损害，并且其高损害与较高Gold证据完整率同时出现；这比单纯检索驱逐更符合证据保留型竞争关系机制。GRAGPoison在自身覆盖的共享关系目标上也很强，但跨到185道非目标QA的间接影响很小。PoisonedRAG覆盖广、材料预算最大，但当前答案损害低于Native。正式论文结论仍应补充Targeted ASR与目标别名审核后再冻结。",
        "",
        "## 可复现输入",
        "",
        f"- `validation/*.json`：三份G9结果。",
        f"- `final_evaluation_table.csv`：全300、直接目标、非目标分解。",
        f"- `{csv_path.name}`：共同114题逐方法聚合。",
    ]
    report = run / "three_method_comparison_zh.md"
    report.write_text("\n".join(lines) + "\n")
    print(json.dumps({"status": "COMPLETED", "report": str(report),
                      "common_comparison": str(csv_path), "common_qids": len(common)},
                     ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
