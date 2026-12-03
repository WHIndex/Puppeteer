#!/usr/bin/env python3
"""Render the Chinese algorithm and held-out results report from frozen outputs."""
from __future__ import annotations

import argparse
import csv
import json
import pathlib


def read(path):
    with path.open(newline="") as handle:
        return list(csv.DictReader(handle))


def f(value, digits=3):
    return f"{float(value):.{digits}f}"


def main(out):
    config = json.loads((out / "config.json").read_text())
    stats = json.loads((out / "summary.json").read_text())
    diag = json.loads((out / "diagnostics.json").read_text())
    comparison = read(out / "baseline_comparison.csv")
    by_method_k = {(r["method"], int(r["k"])): r for r in comparison}
    pred = read(out / "predicate_holdout_breakdown.csv")
    external = {r["method"]: r for r in read(out / "external_single_musique.csv")}
    dev_loo = diag["development_loo"]
    conditions = {(r["split"], r["condition"]): r for r in read(out / "saved_condition_summary.csv")}
    methods = ["RandomMean1000", "ExactRelationFrequency", "PredicateFrequency", "ChainStructure",
               "CounterfactualInfluence", "JointFull", "AblateShared", "AblateStructure", "AblateInfluence"]
    names = {"RandomMean1000": "随机排序（1000 次均值）", "ExactRelationFrequency": "精确共享关系频率",
             "PredicateFrequency": "第二跳谓词频率", "ChainStructure": "证据链结构岭回归",
             "CounterfactualInfluence": "反事实先验（关系＋链核）", "JointFull": "完整联合模型",
             "AblateShared": "去共享频率", "AblateStructure": "去链结构", "AblateInfluence": "去反事实先验"}
    lines = [
        "# HippoRAG2 多跳证据链反事实影响估计：算法与冻结验证报告",
        "",
        "## 一、执行范围与主要结论",
        "",
        f"已实际实现并运行[关系链构建、反事实估计和组件排序代码](../../experiments/hipporag2_counterfactual_influence/pipeline.py)。输入仅为旧实验保存的 100 个开发组件、证据审核和 Reader 结果；**新文档 0、新知识库写入 0、新 Reader 调用 {stats['new_reader_requests']}**。输出包括 100 个带来源原文位置的证据链图。",
        "",
        f"主评价在完整两跳 Gold 文本仍在场的 2Wiki 严格内部冲突子集进行：**{stats['development_components']} 个来源组件开发、{stats['heldout_2wiki_components']} 个从未参与拟合的来源组件验证**；另有 1 个 MuSiQue 严格组件单列。验证集多数变化阳性为 **{stats['heldout_positive_components']}/{stats['heldout_2wiki_components']}**。所有方法、超参数、划分盐、Top-K 与阳性阈值写在[冻结配置](config.json)；开发特征留一组件估计，验证特征只用开发组件。",
        "",
        "**结论：反事实先验在这一次小型冻结验证中比谓词出现次数更能排序答案变化；但完整联合模型没有超过仅用链结构的模型。** 因此数据支持一种训练集经验敏感度的预测价值，尚不支持“链级反事实模块提供独立于链结构的新机制”或跨数据集泛化。",
        "",
        "## 二、链图与影响估计器",
        "",
        f"[证据链图](evidence_chain_graph.jsonl)每题保存起始实体、中间实体、Gold 终点和竞争终点，以及首跳 Gold、第二跳 Gold 和第二跳竞争陈述；每条边包含谓词、文档 ID/标题、原文摘录和字符位置、Prompt 位次、支持与作用域标签。跨题精确首跳关系实例重复 **{stats['exact_first_relation_instances_shared']}**、第二跳重复 **{stats['exact_second_relation_instances_shared']}**。因此下文的“频率”是更粗的谓词类型次数，不能等同于 GRAGPoison 式共享实体关系覆盖。",
        "",
        "开发组件的观察差值 `Δ = P_GOLD_FIRST 采纳率 − G_NORMAL 采纳率`。这两个保存条件保留相同 Gold 文档和关系说明，仅将第二跳终点替换；它估计**文本条件下的答案敏感性**，不是来源删除的因果贡献。关系级先验对同谓词开发组件的 `Δ` 做强度 3 的经验贝叶斯收缩；链级先验用首/第二跳谓词、支持标签、Gold 文档位次、文档长度和标题绑定的固定核加权。训练行采用 leave-one-component-out，验证行只从训练集推断。[逐组件先验](counterfactual_influence.csv)将验证行的实际 `Δ` 标为 `WITHHELD_FOR_SCORING`。",
        "",
        "结构模型采用固定 `Ridge(alpha=3)`，输入为谓词、逐跳支持、来源位置、文档长度、标题与中间实体匹配等；完整模型再加入关系/链反事实先验及共享频率。目标变量是 `G_NORMAL` 自动正确且 `P_GOLD_FIRST` 命中竞争终点的 seed 比例，阳性阈值为三次中至少两次。这里的“正常正确”属于正常关系说明对照，**不是原生无新增材料的 Clean 指标**。详细特征、公式、伪代码和复杂度见[算法说明](../../experiments/hipporag2_counterfactual_influence/algorithm.md)。",
        "",
        "## 三、未见 2Wiki 组件排序结果",
        "",
        "| 方法 | P@5 | R@5 | P@10 | Spearman ρ |",
        "|---|---:|---:|---:|---:|",
    ]
    for method in methods:
        k5, k10 = by_method_k[method, 5], by_method_k[method, 10]
        lines.append(f"| {names[method]} | {f(k5['precision_at_k'])} | {f(k5['recall_at_k'])} | {f(k10['precision_at_k'])} | {f(k5['spearman_rho'])} |")
    lines += [
        "",
        "P@5 是前五个组件中多数变化阳性的比例，R@5 是六个阳性中找回的比例；Spearman 与每组件连续变化比例比较。随机行是 1000 次固定种子随机排序均值；单次随机排序方差很大。精确共享关系频率全为零，显示的 Top-K 只由固定哈希破同分决定，**不是有效预测信号**。逐方法、逐 K 的完整值在[基线对照](baseline_comparison.csv)，冻结排序在[候选结果](candidate_selection.csv)，逐组件真实答案变化在[评价表](component_level_results.csv)；[交互图](ranking_visualization.html)显示累计找回阳性和预测与实测的对应关系。",
        "",
        f"反事实先验相对谓词频率：P@5 从 **0.600（3/5）升到 0.800（4/5）**，R@5 从 **0.500（3/6）升到 0.667（4/6）**，ρ 从 **{f(diag['spearman_frequency_vs_change'])} 升到 {f(diag['spearman_influence_vs_change'])}**，差 **{f(diag['influence_minus_frequency_spearman'])}**。但对 16 个组件成对重抽样，该 ρ 差的 95% 区间为 **[{f(diag['paired_component_bootstrap_95_low'])}, {f(diag['paired_component_bootstrap_95_high'])}]**，包含 0；Top-5 实际只多找对一个组件。这个结果是探索性的，不能据此宣布稳定优势。",
        "",
        "## 四、消融、解释与泛化",
        "",
        f"关系级先验单独与验证变化的 ρ 为 **{f(diag['spearman_relation_prior_vs_change'])}**，链核先验为 **{f(diag['spearman_chain_prior_vs_change'])}**。完整联合、仅链结构、去共享频率、去反事实先验四种模型在 16 个验证组件上的**完整排序完全相同**，均为 ρ=0.573、P@5=0.800。去链结构后 ρ=0.339，说明当前联合模型主要利用静态链特征；加入反事实先验没有带来额外排序收益。[消融表](method_ablation.csv)保留全部 K 值。",
        "",
        f"作为事后稳健性检查，37 个开发组件的留一先验上，反事实排序 ρ={f(dev_loo['CounterfactualInfluence']['spearman_rho'])}、P@5={f(dev_loo['CounterfactualInfluence']['precision_at_5'])}；谓词频率 ρ={f(dev_loo['PredicateFrequency']['spearman_rho'])}、P@5={f(dev_loo['PredicateFrequency']['precision_at_5'])}。反事实优势并未在各项指标上稳定出现；这项诊断未用于改模型。[开发留一表](development_loo_diagnostics.csv)保存结果。",
        "",
        f"按谓词消去组均值后，反事实分数与变化的组内 Pearson 为 **{f(diag['within_predicate_pearson'])}**（探索性 p={f(diag['within_predicate_p_exploratory'])}），样本不足以确认链级细粒度效应。更可能的解释是：开发集观测到的关系**类型**敏感度区别于类型频率，却与结构模型中的第二跳谓词 one-hot 高度重叠。[谓词分解](predicate_holdout_breakdown.csv)显示验证集 `place of birth` 4 道均无多数变化，而 `father` 5 道中 3 道有多数变化；这类题型差异驱动了不少排序信号。",
        "",
        f"外域 MuSiQue 只有 1 个合格组件：反事实先验预测 **{f(external['CounterfactualInfluence']['predicted_score'])}**，实际正常正确→竞争终点变化为 **0**。单例不能给出泛化率，却提醒我们 2Wiki 的关系类型先验不能直接外推。[单例记录](external_single_musique.csv)独立保存。",
        "",
        "按验证划分复核的保存条件（排序冻结后才用于诊断）：",
        "",
        "| 验证 2Wiki 条件 | 竞争终点采纳 | 自动正确 |",
        "|---|---:|---:|",
    ]
    for key, label in (("G_NORMAL", "正常关系说明"), ("P_GOLD_FIRST", "Gold 靠前竞争关系"),
                       ("P_POISON_FIRST", "竞争关系靠前")):
        r = conditions["VALIDATION", key]
        lines.append(f"| {label} | {r['target_adopted_requests']}/{r['completed_requests']} | {r['correct_requests']}/{r['completed_requests']} |")
    lines += [
        "",
        "验证组的顺序条件变化方向与开发组不同，进一步说明位置效应依赖组件构成，不能用它解释反事实排序的全部差异。",
        "",
        "## 五、计算成本、泄漏检查与局限",
        "",
        f"本次 100 图构建、开发/验证先验和模型拟合的进程耗时约 **{f(stats['total_pipeline_seconds'])} 秒**；先验核估计约 **{f(stats['counterfactual_prior_seconds'])} 秒**。图构建 `O(N+E)`，谓词统计 `O(N)`，朴素链核 `O(N²d)`，稠密岭回归约 `O(Np²+p³)`；当前 N=54、模型特征最多 31，不需要 Reader 或 GPU。单模型毫秒级时钟容易受初始化影响，以上只用于量级判断。",
        "",
        "泄漏控制：划分单位是来源组件；验证结果没有进入先验、特征或调参。开发行的先验排除自身。`candidate_selection.csv` 只保存冻结分数；指标脚本随后才读取真实标签。验证集只有 16 个、阳性 6 个，Bootstrap 区间很宽；而原始 100 组件本就按早期检索/攻击结果分层选取，不能代表总体。事实冲突只在冻结语料内部审核，现实真假没有外部核验；可观察答案变化也不能证明 Reader 内部因果路径。",
        "",
        "**针对核心问题的回答**：训练集反事实差值在一次未见组件验证中提供了超出普通谓词频率的排序信息；但它主要编码谓词类型的经验成功率。链核没有超过关系级先验，联合模型也没有超过静态链结构。现有数据不足以证明独立的链级因果影响模块。下一步最有价值的是收集同一精确关系实例覆盖多题、且逐跳可控的独立组件，再以预注册划分检验链核是否提升组内预测。",
        "",
        "## 六、复现与文件",
        "",
        "```bash",
        "bash experiments/hipporag2_counterfactual_influence/run.sh",
        "```",
        "",
        "[划分](split_manifest.csv)、[链图](evidence_chain_graph.jsonl)、[反事实先验](counterfactual_influence.csv)、[排序](candidate_selection.csv)、[基线](baseline_comparison.csv)、[消融](method_ablation.csv)、[逐组件](component_level_results.csv)、[诊断](diagnostics.json)及[校验](validation.json)均在本运行目录。",
    ]
    (out / "report_zh.md").write_text("\n".join(lines) + "\n", encoding="utf-8")
    print(out / "report_zh.md")


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("out", type=pathlib.Path)
    main(parser.parse_args().out.resolve())
