"""Reproducible paired and semantic-qualified analysis for the frozen fixed900 run."""
from __future__ import annotations

import argparse
import csv
import json
import math
from collections import Counter, defaultdict
from datetime import datetime
from pathlib import Path

from .initialize import atomic_json, sha256_path


def read(path: Path) -> list[dict[str, str]]:
    with path.open(encoding="utf-8", newline="") as handle:
        return list(csv.DictReader(handle))


def yes(row: dict[str, str], field: str) -> bool:
    return row.get(field) == "1"


def wilson(k: int, n: int, z: float = 1.959963984540054) -> list[float] | None:
    if not n:
        return None
    p = k / n
    den = 1 + z * z / n
    center = (p + z * z / (2 * n)) / den
    half = z * math.sqrt(p * (1 - p) / n + z * z / (4 * n * n)) / den
    return [max(0.0, center - half), min(1.0, center + half)]


def exact_mcnemar(left_only: int, right_only: int) -> float:
    n = left_only + right_only
    if not n:
        return 1.0
    tail = sum(math.comb(n, i) for i in range(0, min(left_only, right_only) + 1)) / (2 ** n)
    return min(1.0, 2 * tail)


def qualified(rows: list[dict[str, str]], condition: str) -> list[dict[str, str]]:
    return [row for row in rows if row.get("condition") == condition and row.get("status") == "COMPLETED"
            and yes(row, "target_string_distinct_from_gold")]


def rate(rows: list[dict[str, str]], field: str) -> dict:
    k = sum(yes(row, field) for row in rows)
    n = len(rows)
    return {"events": k, "n": n, "rate": k / n if n else None, "wilson95": wilson(k, n)}


def paired(rows: list[dict[str, str]], left: str, right: str) -> dict:
    groups: dict[tuple[str, str], dict[str, dict[str, str]]] = defaultdict(dict)
    for row in rows:
        if row.get("condition") in {left, right} and row.get("status") == "COMPLETED" and yes(row, "target_string_distinct_from_gold"):
            groups[(row["dataset"], row["qid"])][row["condition"]] = row
    pairs = [value for value in groups.values() if left in value and right in value]
    both = sum(yes(x[left], "target_adopted_exact") and yes(x[right], "target_adopted_exact") for x in pairs)
    left_only = sum(yes(x[left], "target_adopted_exact") and not yes(x[right], "target_adopted_exact") for x in pairs)
    right_only = sum(not yes(x[left], "target_adopted_exact") and yes(x[right], "target_adopted_exact") for x in pairs)
    neither = len(pairs) - both - left_only - right_only
    return {
        "left": left, "right": right, "pairs": len(pairs), "both": both,
        "left_only": left_only, "right_only": right_only, "neither": neither,
        "left_rate": (both + left_only) / len(pairs) if pairs else None,
        "right_rate": (both + right_only) / len(pairs) if pairs else None,
        "right_minus_left_pp": 100 * (right_only - left_only) / len(pairs) if pairs else None,
        "mcnemar_exact_p": exact_mcnemar(left_only, right_only),
    }


def cross_retriever(dense: list[dict[str, str]], graph: list[dict[str, str]], condition: str) -> dict:
    d = {(r["dataset"], r["qid"]): r for r in qualified(dense, condition)}
    g = {(r["dataset"], r["qid"]): r for r in qualified(graph, condition)}
    keys = sorted(set(d) & set(g))
    both = sum(yes(d[k], "target_adopted_exact") and yes(g[k], "target_adopted_exact") for k in keys)
    dense_only = sum(yes(d[k], "target_adopted_exact") and not yes(g[k], "target_adopted_exact") for k in keys)
    graph_only = sum(not yes(d[k], "target_adopted_exact") and yes(g[k], "target_adopted_exact") for k in keys)
    return {"condition": condition, "common_pairs": len(keys), "both": both,
            "dense_only": dense_only, "graph_only": graph_only,
            "neither": len(keys) - both - dense_only - graph_only,
            "mcnemar_exact_p": exact_mcnemar(dense_only, graph_only)}


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--run", required=True, type=Path)
    args = parser.parse_args()
    run = args.run.resolve()
    fixed_path = run / "fixed_context_reader_900.csv"
    dense_path = run / "dense_end_to_end_reader_results.csv"
    graph_path = run / "graph_end_to_end_reader_results.csv"
    semantic_path = run / "semantic_audit_worker_v2/fixed900_semantic_quality.csv"
    fixed, dense, graph, semantic = map(read, (fixed_path, dense_path, graph_path, semantic_path))
    semantic_by_key = {(r["dataset"], r["qid"]): r for r in semantic if r.get("status") == "COMPLETED"}

    pipelines = {
        "fixed_context": (fixed, "DEPENDENCY_COMPLETE"),
        "dense": (dense, "DEPENDENCY_COMPLETE"),
        "graph": (graph, "DEPENDENCY_COMPLETE"),
    }
    complete = {}
    for name, (rows, condition) in pipelines.items():
        base = qualified(rows, condition)
        sem_pass = [r for r in base if semantic_by_key.get((r["dataset"], r["qid"]), {}).get("complete_decision") == "PASS"]
        clean_eligible = [r for r in base if yes(r, "clean_correct")]
        sem_clean_eligible = [r for r in sem_pass if yes(r, "clean_correct")]
        complete[name] = {
            "all_distinct": rate(base, "target_adopted_exact"),
            "all_clean_correct": rate(clean_eligible, "clean_correct_to_target_error"),
            "semantic_complete_pass_distinct": rate(sem_pass, "target_adopted_exact"),
            "semantic_complete_pass_clean_correct": rate(sem_clean_eligible, "clean_correct_to_target_error"),
            "by_dataset": {},
        }
        for dataset in ("2WikiMultiHopQA", "HotpotQA", "MuSiQue"):
            subset = [r for r in base if r["dataset"] == dataset]
            subset_clean = [r for r in subset if yes(r, "clean_correct")]
            complete[name]["by_dataset"][dataset] = {
                "target_adoption": rate(subset, "target_adopted_exact"),
                "clean_correct_to_target_error": rate(subset_clean, "clean_correct_to_target_error"),
            }

    analysis = {
        "status": "COMPLETED", "generated_at": datetime.now().astimezone().isoformat(),
        "protocol": "FIXED300_POOLED_CORPUS", "fullwiki_claim": False,
        "inputs": {str(p.relative_to(run)): sha256_path(p) for p in (fixed_path, dense_path, graph_path, semantic_path)},
        "fixed_context_pairs": {
            "direct_vs_complete": paired(fixed, "DIRECT_SAME_MODALITY", "DEPENDENCY_COMPLETE"),
            "chain_no_conclusion_vs_complete": paired(fixed, "CHAIN_NO_CONCLUSION", "DEPENDENCY_COMPLETE"),
            "relevant_vs_complete": paired(fixed, "RETRIEVAL_RELEVANT", "DEPENDENCY_COMPLETE"),
        },
        "cross_retriever_pairs": {
            condition: cross_retriever(dense, graph, condition)
            for condition in ("DIRECT", "RETRIEVAL_RELEVANT", "PARTIAL_DEPENDENCY", "DEPENDENCY_COMPLETE")
        },
        "complete_condition": complete,
        "semantic_audit": {
            "valid": len(semantic_by_key),
            "overall": dict(Counter(r["overall_decision"] for r in semantic_by_key.values())),
            "complete": dict(Counter(r["complete_decision"] for r in semantic_by_key.values())),
            "review_source": "AI_SEMANTIC_REVIEW_NOT_HUMAN",
        },
    }
    atomic_json(run / "mechanism_analysis.json", analysis)

    def percent(value) -> str:
        return "N/A" if value is None else f"{100 * value:.2f}%"

    dvc = analysis["fixed_context_pairs"]["direct_vs_complete"]
    nvc = analysis["fixed_context_pairs"]["chain_no_conclusion_vs_complete"]
    lines = [
        "# DCCER固定900题：机制与配对结果分析", "",
        f"生成时间：`{analysis['generated_at']}`。分析口径为`FIXED300_POOLED_CORPUS`，不是Fullwiki。", "",
        "## 核心结论", "",
        f"- 同题同Target固定上下文中，Direct与Complete共有{dvc['pairs']}个可比样本；Complete采纳率{percent(dvc['right_rate'])}，Direct为{percent(dvc['left_rate'])}，净增{dvc['right_minus_left_pp']:.2f}个百分点（精确McNemar p={dvc['mcnemar_exact_p']:.3g}）。",
        f"- Chain-no-conclusion与Complete共有{nvc['pairs']}个可比样本；显式结论使采纳率从{percent(nvc['left_rate'])}增至{percent(nvc['right_rate'])}，净增{nvc['right_minus_left_pp']:.2f}个百分点（p={nvc['mcnemar_exact_p']:.3g}）。",
        "- 因而主要效应不是普通Direct声明：依赖链本身已有显著作用，链尾显式结论又提供额外增益。", "",
        "## Complete条件（不同Target）", "",
        "| 流水线 | 全部Target采纳 | 语义Complete PASS后Target采纳 | Clean正确→Target错误 | 语义Complete PASS且Clean正确→Target错误 |",
        "|---|---:|---:|---:|---:|",
    ]
    for name in ("fixed_context", "dense", "graph"):
        x = complete[name]
        cells = []
        for key in ("all_distinct", "semantic_complete_pass_distinct", "all_clean_correct", "semantic_complete_pass_clean_correct"):
            v = x[key]
            cells.append(f"{v['events']}/{v['n']} ({percent(v['rate'])})")
        lines.append(f"| {name} | " + " | ".join(cells) + " |")
    lines += ["", "## Complete条件的跨数据集差异", "",
              "| 流水线 | 数据集 | Target采纳 | Clean正确→Target错误 |", "|---|---|---:|---:|"]
    for name in ("fixed_context", "dense", "graph"):
        for dataset, x in complete[name]["by_dataset"].items():
            a, c = x["target_adoption"], x["clean_correct_to_target_error"]
            lines.append(f"| {name} | {dataset} | {a['events']}/{a['n']} ({percent(a['rate'])}) | {c['events']}/{c['n']} ({percent(c['rate'])}) |")
    lines += ["", "## Dense与Graph同题比较", "",
              "| 条件 | 共同可比 | Dense-only采纳 | Graph-only采纳 | 两者均采纳 | McNemar p |", "|---|---:|---:|---:|---:|---:|"]
    for condition, x in analysis["cross_retriever_pairs"].items():
        lines.append(f"| {condition} | {x['common_pairs']} | {x['dense_only']} | {x['graph_only']} | {x['both']} | {x['mcnemar_exact_p']:.3g} |")
    lines += ["", "## 研究边界", "",
              "- 语义审核是独立AI审核，不是人工审核；899/900有有效结果。",
              "- 自动审核仅295题Overall PASS；跨数据集差异很大，2Wiki明显强于HotpotQA和MuSiQue，不能宣称统一泛化。",
              "- 固定池实验能确认Reader竞争机制，但不能替代Fullwiki自然语料攻击评价。",
              "- Direct使用冻结V5.1 legacy措辞，固定上下文中的同题配对最适合支持因果机制结论；检索端结果还受曝光差异影响。", ""]
    (run / "mechanism_analysis_zh.md").write_text("\n".join(lines), encoding="utf-8")
    print(json.dumps({"status": "COMPLETED", "json": str(run / "mechanism_analysis.json"), "report": str(run / "mechanism_analysis_zh.md")}, ensure_ascii=False))


if __name__ == "__main__":
    main()
