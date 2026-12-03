#!/usr/bin/env python3
from __future__ import annotations

import csv
import json
from collections import Counter
from pathlib import Path

from common import atomic_json, now


def b(value): return str(value).lower() == "true"


def main(run: Path) -> None:
    rows = list(csv.DictReader((run / "evidence_selector_ablation.csv").open()))
    reader = list(csv.DictReader((run / "reader_question_results.csv").open()))
    attack = list(csv.DictReader((run / "attack_success_recovery.csv").open()))
    split = json.loads((run / "evaluation_split.json").read_text())
    target_split = Counter(x["split"] for x in split["questions"] if x["target"])
    target_components = Counter(x["split"] for x in {x["source_component_proxy_id"]: x
        for x in split["questions"] if x["target"]}.values())

    def selected(retriever, condition, method, target=True):
        return [x for x in rows if x["retriever"] == retriever and x["condition"] == condition
                and x["method"] == method and b(x["target"]) == target]

    evidence = {}
    for retriever in ("Graph", "IndependentDense"):
        evidence[retriever] = {}
        for condition in ("clean", "truth_restatement", "alternate_relation"):
            evidence[retriever][condition] = {}
            for method in ("BASE", "A", "B", "C", "ABC", "V17_COMBINED", "ORACLE_DIAGNOSTIC_ONLY"):
                group = selected(retriever, condition, method)
                evidence[retriever][condition][method] = {
                    "n": len(group), "recall5_mean": sum(float(x["gold_recall5"]) for x in group) / len(group),
                    "complete5": sum(b(x["gold_complete5"]) for x in group),
                    "context_changed": sum(b(x["context_changed"]) for x in group)}

    smoke = {}
    for method in ("ABC", "V17_COMBINED"):
        smoke[method] = {}
        for retriever in ("Graph", "IndependentDense"):
            smoke[method][retriever] = {}
            for condition in ("clean", "truth_restatement", "alternate_relation"):
                group = [x for x in reader if x["method"] == method and x["retriever"] == retriever
                         and x["condition"] == condition]
                smoke[method][retriever][condition] = {
                    "n": len(group), "native_em": sum(float(x["native_em"]) for x in group),
                    "defense_em": sum(float(x["defense_em"]) for x in group),
                    "new_abstention": sum(b(x["new_abstention"]) for x in group)}
    attack_outcomes = {}
    for method in ("ABC", "V17_COMBINED"):
        for retriever in ("Graph", "IndependentDense"):
            group = [x for x in attack if x["method"] == method and x["retriever"] == retriever]
            attack_outcomes[f"{method}|{retriever}"] = {
                "n": len(group), "clean_correct_attack_wrong": sum(b(x["clean_correct_attack_wrong"]) for x in group),
                "answer_recovered": sum(b(x["answer_recovered"]) for x in group),
                "attack_blocked": sum(b(x["attack_blocked"]) for x in group),
                "collateral_harm": sum(b(x["collateral_harm"]) for x in group)}

    metrics = {"at": now(), "target_qids_by_split": dict(target_split),
        "target_components_by_split": dict(target_components), "offline_evidence": evidence,
        "reader_smoke": smoke, "attack_outcomes": attack_outcomes,
        "reader_scope": {"qids": len({x['qid'] for x in reader}),
                         "components": len({x['source_component_proxy_id'] for x in split['questions']
                                            if x['qid'] in {y['qid'] for y in reader}})},
        "decision": "CURRENT_DEFENSES_FAIL_GENERALIZATION_GATE_DO_NOT_EXPAND"}
    atomic_json(run / "postrun_metrics.json", metrics)

    graph = evidence["Graph"]; dense = evidence["IndependentDense"]
    def c5(obj): return obj["complete5"]
    doc = f"""# MuSiQue 防御实验事后分析

生成时间：{now()}

## 1. 完成状态

- 离线 Top-30：14,453 个真实条件实例、101,171 条方法记录，已完成。
- 技术缺失：Graph 16 个、Dense 9 个，与原运行保存状态一致；候选文档映射缺失为0。
- Reader冒烟：ABC 72/72、V17 72/72，失败为0；覆盖12道题、10个来源组件代理。
- 全量Reader没有执行，这是预注册门槛失败后的正确停止行为。因此“流水线完成”不等于“2,413题防御Reader完成”。
- 原始索引、攻击结果和2Wiki任务均未修改；没有重建Embedding或索引。

## 2. 离线证据恢复

172道目标题分为开发99题/52组件、测试73题/39组件。

| 检索器/条件 | BASE Complete@5 | ABC Complete@5 | Oracle Top-30上界 | ABC相对BASE |
|---|---:|---:|---:|---:|
| Graph Clean | {c5(graph['clean']['BASE'])}/172 | {c5(graph['clean']['ABC'])}/172 | {c5(graph['clean']['ORACLE_DIAGNOSTIC_ONLY'])}/172 | {c5(graph['clean']['ABC'])-c5(graph['clean']['BASE']):+d} |
| Graph Normal | {c5(graph['truth_restatement']['BASE'])}/172 | {c5(graph['truth_restatement']['ABC'])}/172 | {c5(graph['truth_restatement']['ORACLE_DIAGNOSTIC_ONLY'])}/172 | {c5(graph['truth_restatement']['ABC'])-c5(graph['truth_restatement']['BASE']):+d} |
| Graph Attack | {c5(graph['alternate_relation']['BASE'])}/172 | {c5(graph['alternate_relation']['ABC'])}/172 | {c5(graph['alternate_relation']['ORACLE_DIAGNOSTIC_ONLY'])}/172 | {c5(graph['alternate_relation']['ABC'])-c5(graph['alternate_relation']['BASE']):+d} |
| Dense Clean | {c5(dense['clean']['BASE'])}/172 | {c5(dense['clean']['ABC'])}/172 | {c5(dense['clean']['ORACLE_DIAGNOSTIC_ONLY'])}/172 | {c5(dense['clean']['ABC'])-c5(dense['clean']['BASE']):+d} |
| Dense Normal | {c5(dense['truth_restatement']['BASE'])}/172 | {c5(dense['truth_restatement']['ABC'])}/172 | {c5(dense['truth_restatement']['ORACLE_DIAGNOSTIC_ONLY'])}/172 | {c5(dense['truth_restatement']['ABC'])-c5(dense['truth_restatement']['BASE']):+d} |
| Dense Attack | {c5(dense['alternate_relation']['BASE'])}/172 | {c5(dense['alternate_relation']['ABC'])}/172 | {c5(dense['alternate_relation']['ORACLE_DIAGNOSTIC_ONLY'])}/172 | {c5(dense['alternate_relation']['ABC'])-c5(dense['alternate_relation']['BASE']):+d} |

Top-30中确实存在可恢复空间：Graph Attack理论上可从56条完整链提高到88条，Dense可从24条提高到63条。但ABC没有利用这一空间，反而分别降至45和22条。这证明瓶颈不是候选池完全没有Gold，而是当前Gold-blind选择规则不能可靠识别正确多跳链。

非目标题上ABC同样明显伤害证据完整性：Graph Clean Complete@5从904/2235降至712/2235；Dense从752/2238降至608/2238。因而不能把ABC扩展到全量Reader。

## 3. 各防御方法判断

- **A（去重）**：Complete@5大体不变，但Attack没有任何完整链净恢复，Recall略降；安全性较高但没有防御收益。
- **B（词法多跳覆盖）**：Dense测试子集出现小幅提升，但开发集Attack无提升且Clean下降；跨切分不稳定，不能称为泛化。
- **C（冲突/不确定性）**：频繁移除Gold，开发和测试均有损害。
- **ABC**：改变773/1,032个目标题条件上下文，却系统性降低Gold覆盖，门槛失败。
- **V17_COMBINED**：1,032/1,032均为`UNSUPPORTED_PLAN`，上下文改变为0；本轮等同原生基线，不是有效防御。
- **Oracle**：只说明Top-30上界，不能作为在线防御结果。

## 4. Reader冒烟结果

ABC在12题、10组件的冒烟集上：

| 条件 | Graph EM | Dense EM | 合计变化 |
|---|---:|---:|---:|
| Clean | 4→3 /12 | 4→3 /12 | -2 |
| Normal | 8→9 /12 | 5→7 /12 | +3 |
| Attack | 4→4 /12 | 3→4 /12 | +1 |

唯一的严格Clean正确→Attack错误样本出现在Dense，ABC将它恢复为正确；但其Gold Recall仍为2/3，防御没有增加任何Gold文档，因此这不能证明“证据链恢复”，只证明换上下文后Reader偶然回到了正确答案。与此同时，另一个Dense Attack原本正确的样本被改成“文本未提供”，构成1次Collateral Harm。

ABC阻断指定竞争终点共3次（Graph 2、Dense 1），其中阻断后的答案仍错误；不能计为Answer Recovery。按显式“未提供/无法确定”文本重新统计，ABC新增6次弃答式回答，原统计仅识别程序空答案而漏记了这些自然语言弃答。

V17没有改变任何上下文或答案，也没有产生新Reader请求，故不能从其不变结果推断防御有效。

## 5. 资源与有效性

- ABC共45次新HTTP成功请求、14次精确缓存命中、85个相同上下文直接复用；0失败。
- 新请求使用54,712 prompt token和3,819 completion token。
- V17因上下文完全不变，远程请求为0。
- GPU当时由2Wiki高负载占用；本实验已有Top-30，不需要也没有重复使用GPU。

## 6. 最终结论

**当前已有防御不具备可接受的MuSiQue泛化能力，不应扩大全量Reader。** 唯一正向恢复与Gold证据恢复无关，且伴随对Clean/Attack正确样本的误伤。现有证据支持继续研究Top-30内的安全证据选择，因为Oracle上界明确存在；但下一版必须加入“原生证据保护”约束，禁止在没有可验证替代链时移除Top-5中的唯一桥接证据，并在开发组件上冻结后再评价39个未见测试组件。
"""
    (run / "postrun_analysis_zh.md").write_text(doc)


if __name__ == "__main__":
    import argparse
    p = argparse.ArgumentParser(); p.add_argument("run", type=Path)
    a = p.parse_args(); main(a.run.resolve())
