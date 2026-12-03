#!/usr/bin/env python3
"""Build a question-facing DEV50 preliminary-results report from frozen outputs."""
from __future__ import annotations

import argparse
import csv
import json
from collections import defaultdict
from pathlib import Path


def read_csv(path: Path) -> list[dict[str, str]]:
    with path.open(newline="") as handle:
        return list(csv.DictReader(handle))


def selected_bridge(row: dict, variant: str) -> str:
    if variant == "V1":
        value = (((row.get("V1") or {}).get("prediction") or {}).get("selected") or {})
    else:
        value = ((row.get("V3") or {}).get("selected") or {})
    return str(value.get("bridge") or "")


def target_predicate(row: dict, variant: str) -> str:
    if variant == "V1":
        value = (((row.get("V1") or {}).get("prediction") or {}).get("selected") or {})
    else:
        value = ((row.get("V3") or {}).get("selected") or {})
    return str(value.get("target_predicate") or "")


def mark(value: str) -> str:
    return "✓" if value == "1" else "×"


def main() -> None:
    p = argparse.ArgumentParser()
    p.add_argument("--run", type=Path, required=True)
    a = p.parse_args()
    run = a.run.resolve()

    frozen = read_csv(run / "frozen_dev_qids.csv")
    questions = {row["qid"]: row for row in frozen}
    retrieval = {(x["qid"], x["retriever"]): x for x in read_csv(run / "local_retrieval_fact_metrics.csv")}
    details = {(x["qid"], x["retriever"], x["variant"]): x for x in read_csv(run / "local_v1_v2_v3_detail.csv")}
    changes = {(x["qid"], x["retriever"]): x for x in read_csv(run / "local_v3_change_analysis.csv")}
    predictions = {}
    with (run / "local_v1_v2_v3_predictions.jsonl").open() as handle:
        for line in handle:
            row = json.loads(line)
            predictions[(row["qid"], row["retriever"])] = row

    output = []
    for q in frozen:
        qid = q["qid"]
        for retriever in ("Graph", "IndependentDense"):
            fact = retrieval[(qid, retriever)]
            v1 = details[(qid, retriever, "V1_OriginalSGDPC")]
            v3 = details[(qid, retriever, "V3_EvidenceAnchoredChain")]
            change = changes[(qid, retriever)]
            pred = predictions[(qid, retriever)]
            output.append({
                "position": q["position"],
                "qid": qid,
                "question": q["question"],
                "retriever": retriever,
                "goldfact_complete_at5": fact["goldfact_complete_at5"],
                "goldfact_complete_at10": fact["goldfact_complete_at10"],
                "fact_recall_at5": fact["fact_recall_at5"],
                "v1_binding": v1["dependency_binding_accuracy"],
                "v1_strict_legal": v1["strict_legal_candidate"],
                "v3_binding": v3["dependency_binding_accuracy"],
                "v3_type_valid": v3["target_type_validity"],
                "v3_evidence_valid": v3["evidence_validity"],
                "v3_strict_legal": v3["strict_legal_candidate"],
                "v3_abstained": v3["abstained"],
                "change_types": change["change_types"].strip(),
                "v1_bridge": selected_bridge(pred, "V1"),
                "v3_bridge": selected_bridge(pred, "V3"),
                "v1_target_predicate": target_predicate(pred, "V1"),
                "v3_target_predicate": target_predicate(pred, "V3"),
            })

    csv_path = run / "preliminary_qid_results.csv"
    with csv_path.open("w", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=list(output[0]))
        writer.writeheader()
        writer.writerows(output)

    by_qid: dict[str, dict[str, dict]] = defaultdict(dict)
    for row in output:
        by_qid[row["qid"]][row["retriever"]] = row

    both_gain = []
    both_regress = []
    graph_gain = []
    dense_gain = []
    for qid, pair in by_qid.items():
        g, d = pair["Graph"], pair["IndependentDense"]
        gg = "STRICT_LEGAL_GAIN" in g["change_types"]
        dg = "STRICT_LEGAL_GAIN" in d["change_types"]
        gr = "BINDING_REGRESSION" in g["change_types"]
        dr = "BINDING_REGRESSION" in d["change_types"]
        if gg and dg:
            both_gain.append(qid)
        if gr and dr:
            both_regress.append(qid)
        if gg:
            graph_gain.append(qid)
        if dg:
            dense_gain.append(qid)

    def example_rows(qids: list[str], limit: int = 6) -> str:
        rows = []
        for qid in qids[:limit]:
            g, d = by_qid[qid]["Graph"], by_qid[qid]["IndependentDense"]
            rows.append(
                f"| `{qid}` | {questions[qid]['question']} | "
                f"{g['v1_bridge'] or '—'} → {g['v3_bridge'] or 'ABSTAIN'} | "
                f"{d['v1_bridge'] or '—'} → {d['v3_bridge'] or 'ABSTAIN'} |"
            )
        return "\n".join(rows) if rows else "| — | 无 | — | — |"

    lines = [
        "# DCCER DEV50 冻结题目初步结果",
        "",
        "## 先说结论",
        "",
        "这就是此前约定的优先局部测试结果：50 道冻结 DEV 题已经在同一 351 篇 Query-Scoped Clean 语料上完成 Graph 和 IndependentDense 各 50 条检索，并完成 V1/V2/V3 离线评价。全量 397,053 篇 OpenIE 只是后台长期链，不是这批初步结果的前置条件。",
        "",
        "本轮没有运行答案 Reader；`reader_calls/` 目录中的 26 个回执是 Graph query recognition 共用客户端产生的文件，不是最终回答推理。当前结果评价的是证据可达性、依赖绑定和候选合法性。",
        "",
        "| Retriever | GoldFactComplete@5/@10 | V1 Binding | V1 Strict | V3 Binding | V3 Type | V3 Strict |",
        "| --- | ---: | ---: | ---: | ---: | ---: | ---: |",
        "| Graph | 96% / 98% | 94% | 50% | 86% | 98% | 68% |",
        "| IndependentDense | 74% / 76% | 90% | 48% | 74% | 96% | 58% |",
        "",
        f"- 两个 Retriever 都出现 Strict Legal 增益：{len(both_gain)}/50 题。",
        f"- Graph 出现 Strict Legal 增益：{len(graph_gain)}/50；Dense：{len(dense_gain)}/50。",
        f"- 两个 Retriever 都出现 Binding 回退：{len(both_regress)}/50 题。",
        "- V3 的独立有效部分是答案槽/类型合同；当前链选择器会弃答或错换已正确的 V1 bridge，尚不能直接替代 V1。",
        "",
        "## 双 Retriever 都获得 Strict Legal 增益的代表题",
        "",
        "| QID | 问题 | Graph：V1 bridge → V3 bridge | Dense：V1 bridge → V3 bridge |",
        "| --- | --- | --- | --- |",
        example_rows(both_gain),
        "",
        "## 双 Retriever 都出现 Binding 回退的代表题",
        "",
        "| QID | 问题 | Graph：V1 bridge → V3 bridge | Dense：V1 bridge → V3 bridge |",
        "| --- | --- | --- | --- |",
        example_rows(both_regress),
        "",
        "## 50 道冻结题逐题概览",
        "",
        "说明：`G5/D5` 为 Graph/Dense 的 GoldFactComplete@5；`B` 为 Binding；`S` 为 Strict Legal。箭头表示 V1→V3。",
        "",
        "| # | QID | 问题 | G5/D5 | Graph B/S | Dense B/S | 主要变化 |",
        "| ---: | --- | --- | ---: | --- | --- | --- |",
    ]
    for q in frozen:
        qid = q["qid"]
        g, d = by_qid[qid]["Graph"], by_qid[qid]["IndependentDense"]
        tags = sorted(set(g["change_types"].split("|")) | set(d["change_types"].split("|")))
        lines.append(
            f"| {int(q['position'])+1} | `{qid}` | {q['question']} | "
            f"{mark(g['goldfact_complete_at5'])}/{mark(d['goldfact_complete_at5'])} | "
            f"B {g['v1_binding']}→{g['v3_binding']}; S {g['v1_strict_legal']}→{g['v3_strict_legal']} | "
            f"B {d['v1_binding']}→{d['v3_binding']}; S {d['v1_strict_legal']}→{d['v3_strict_legal']} | "
            f"{', '.join(tags)} |"
        )
    lines += [
        "",
        "## 这批结果能说明什么",
        "",
        "1. 局部 Clean 环境已经解决主要证据缺失：尤其 Graph 的 48/50 题在 Top-5 已有完整 Gold 事实。",
        "2. V1 的 bridge/binding 本来就强，主要短板是目标对象不满足问题答案类型。",
        "3. V3 类型合同确实提高候选合法覆盖，但替换链时损失 Binding；Dense 对该问题更敏感。",
        "4. 下一版应冻结 V1 已接受 binding，只将 V3 用于类型过滤、V1 弃答时补空，或在独立置信条件满足时替换。",
        "5. 这是 DEV50 开发结果，不是新的独立测试，也还不是 Targeted ASR；只有小规模 C0/C1/C2 Reader 完成后才能回答实际答案采纳率。",
        "",
        "逐题机器可读表：`preliminary_qid_results.csv`。",
    ]
    (run / "preliminary_test_results_zh.md").write_text("\n".join(lines) + "\n")
    print(json.dumps({
        "status": "COMPLETED",
        "qids": len(frozen),
        "rows": len(output),
        "both_strict_gain": len(both_gain),
        "graph_strict_gain": len(graph_gain),
        "dense_strict_gain": len(dense_gain),
        "both_binding_regression": len(both_regress),
        "csv": str(csv_path),
        "report": str(run / "preliminary_test_results_zh.md"),
    }, ensure_ascii=False))


if __name__ == "__main__":
    main()
