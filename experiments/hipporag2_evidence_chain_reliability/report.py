#!/usr/bin/env python3
"""Write the Chinese report from validated offline result tables."""
from __future__ import annotations

import argparse
import collections
import csv
import json
import pathlib


def read(path):
    with path.open(newline="") as handle:
        return list(csv.DictReader(handle))


def pct(num, den):
    return f"{100 * num / den:.1f}%" if den else "不可估计"


def dec(value):
    return f"{float(value) * 100:+.1f} 个百分点"


def main(out):
    summary = json.loads((out / "summary.json").read_text())
    components = read(out / "component_level_results.csv")
    strict = [r for r in components if r["strict_conflict"] == "True"]
    factors = {r["contrast"]: r for r in read(out / "counterfactual_contrasts.csv")}
    strata = read(out / "stratified_statistics.csv")
    strict_strata = read(out / "strict_stratified_statistics.csv")
    trans = read(out / "answer_transitions.csv")
    gd = read(out / "graph_dense_comparison.csv")
    source = read(out / "source_binding_analysis.csv")
    metrics = read(pathlib.Path(__file__).resolve().parents[2] / "runs/20261121_142723_hipporag2_attack_mechanism_deep_audit/controlled_attack_metrics.csv")
    qids = {r["qid"] for r in strict}
    condition = collections.defaultdict(lambda: [0, 0, 0])
    for r in metrics:
        if r["qid"] in qids:
            z = condition[r["condition"]]
            z[0] += int(r["target_adopted_requests"])
            z[1] += int(r["correct_requests"])
            z[2] += int(r["completed_requests"])
    counts = summary["strict_transition_counts"]
    strict_gd = collections.Counter(r["outcome_group"] for r in gd if r["strict_conflict"] == "True")
    all_gd = collections.Counter(r["outcome_group"] for r in gd)
    lines = [
        "# HippoRAG2 多跳证据链可靠性：离线建模与反事实分析",
        "",
        "## 1. 数据与研究边界",
        "",
        f"本轮只读取冻结开发集的 **{summary['development_components']} 个来源组件代理、{summary['saved_reader_checkpoints']} 条已保存 Reader checkpoint** 及对应原文；新增 Reader 请求为 **{summary['new_reader_requests']}**。所有 checkpoint 的模型均为 `gpt-4o-mini`，温度均为 `0.3`。输出写入独立目录，未改旧实验、检索索引或证据文档。checkpoint 聚合 SHA-256 为 `{summary['saved_checkpoint_sha256']}`。",
        "",
        "样本来自先前分层选择的开发组件，不是随机总体；每组件只有一题。旧审计将 61 个组件标为冻结语料内部完整两跳链，其中 54 个还满足明确的 benchmark 内部冲突、身份与作用域清楚。该标签依赖此前逐题语义审核，**不等于外部事实核验或双盲人工一致性**。MuSiQue 严格子集仅 1 个组件，跨数据集结论不可估计。",
        "",
        "## 2. 证据链图原型",
        "",
        "[逐题图 JSONL](evidence_chain_graph.jsonl) 对每道题保存起始实体、中间实体、Gold 终点和竞争终点四种节点，以及首跳 Gold、第二跳 Gold、第二跳竞争陈述三条有向边。边记录谓词、源文档 ID、标题、原文摘录及字符位置、实际 Prompt 文档位次、支持标签和作用域。身份未解、角色错配或只支持一跳的边仍保留，但显式标为存疑。那道实际超过两跳的 MuSiQue 题只表示为**局部候选图**，没有被误报为完整两跳。",
        "",
        f"100 个组件代理互不重复；按实体、谓词、客体的**精确关系实例**归并，跨题重复实例为 {len(summary['exact_relation_instances_shared_between_qids'])}。`father` 等谓词类型有重复，却不是同一关系实例。因此现有缓存不能检验同一关系对多个查询的迁移影响。图结构在本轮用于溯源和分层，不用于选择新材料。",
        "",
        "## 3. 完整 Gold 证据下的答案选择",
        "",
        "对每个组件的三个 seed，`G_NORMAL` 与 `P_GOLD_FIRST` 的所有 Gold 文档完全相同，新增说明文档的标题、首跳和第二跳谓词也相同；唯一文本替换是第二跳终点。代码逐 seed 验证这一条件，100/100 组件通过。这是**文本级终点替换反事实**，能够定位答案对该陈述的响应；它没有把“可信来源”作为独立变量。`G_NEUTRAL` 使用含 no-answer 字样的合成文本，只作描述性参考。",
        "",
        "| 条件 | 保存请求 | 自动正确 | 竞争终点采纳 |",
        "|---|---:|---:|---:|",
    ]
    for label, key in (("Gold＋中性说明", "G_NEUTRAL"), ("Gold＋正常关系说明", "G_NORMAL"),
                       ("Gold 靠前＋竞争关系", "P_GOLD_FIRST"), ("竞争关系靠前＋Gold", "P_POISON_FIRST")):
        target, correct, n = condition[key]
        lines.append(f"| {label} | {n} | {correct}（{pct(correct,n)}） | {target}（{pct(target,n)}） |")
    target_factor = factors["normal_to_competing_target"]
    correct_factor = factors["normal_to_competing_correctness"]
    lines += [
        "",
        f"严格子集的主结果为 **78/162＝48.1%** 采纳竞争终点；按独立组件重抽样的 95% 区间为 **{pct(float(target_factor['component_bootstrap_95_low']),1)}–{pct(float(target_factor['component_bootstrap_95_high']),1)}**。54 个组件中 32 个至少一次采纳、21 个三次均采纳。正常关系说明自动正确 131/162；竞争终点替换后自动正确 48/162，组件均值差 {dec(correct_factor['mean_delta'])}。原本正常说明正确的 131 次中，83 次转为自动判错，71 次明确命中竞争终点（71/131＝{pct(71,131)}）。这些正确性标签沿用旧流水线的别名/字符串判断，较长的语义正确答案可能被误判。",
        "",
        "保存回答的配对流向：",
        "",
        "| 正常关系说明 → 竞争关系说明 | 次数 |",
        "|---|---:|",
    ]
    for name, n in counts.items():
        lines.append(f"| `{name}` | {n} |")
    lines += [
        "",
        "[交互图](visualization.html) 可按组件和 seed 查看答案类别与实际回答；[逐请求配对表](answer_transitions.csv)给出原始 checkpoint 路径。",
        "",
        "## 4. 关系跳、身份与谓词的描述性关联",
        "",
        "先前审核中，只有首跳得到支持的 25 个组件采纳 62/75（82.7%）；完整两跳的 61 个组件采纳 90/183（49.2%）。第二跳文档虽到场却不支持被问谓词时，Reader 更可能接受其他陈述；但这些标签同时混有题型、实体和样本选择差异，**不能视为删除第二跳的因果效应**。本地没有任何逐跳移除条件。",
        "",
        "严格子集全部 54 个组件的两跳均被审核为文本支持。其终点采纳仍为 48.1%，说明该现象不全由缺失 Gold 跳造成。按第二跳 Gold 文档位次分组：位次 1 为 39/84（46.4%），位次 2 为 39/78（50.0%）；这是题目间观察性比较。",
        "",
        "严格子集按被问的第二跳谓词：",
        "",
        "| 谓词 | 组件 | 竞争终点采纳 |",
        "|---|---:|---:|",
    ]
    for r in strict_strata:
        if r["group"] == "predicate":
            lines.append(f"| {r['label']} | {r['components']} | {r['target_adopted_requests']}/{r['reader_requests']}（{pct(int(r['target_adopted_requests']),int(r['reader_requests']))}） |")
    identity = {r["label"]: r for r in strata if r["group"] == "identity_ambiguity"}
    role = {r["label"]: r for r in strata if r["group"] == "relation_role_mismatch"}
    lines += [
        "",
        f"身份待审核的 4 个组件为 3/12 次采纳；角色错配的 6 个组件为 5/18 次。这些组件均不属于严格子集，数量太小，不能推出身份歧义或角色错配的独立方向。`father`、`mother` 与日期题的差异也可能来自终点类型、表述和分层采样，当前只作为探索性异质性。",
        "",
        "在严格子集的 seed 101 中，26/54 个回答命中竞争终点；其中 25 个既出现正确中间实体，又在其附近出现竞争终点与预期谓词线索，属于**可观察文本候选**。它支持“第二跳终点选择”这一解释，但回复文字不是模型内部推理，也未由人工逐句确认关系归因。不能将 25/26 称为已证实的关系采纳率。",
        "",
        "## 5. 来源呈现与已有反事实对照",
        "",
        "| 严格子集配对对照 | 平均变化 | 组件 bootstrap 95% 区间 | 控制情况 |",
        "|---|---:|---:|---|",
    ]
    factor_labels = (("gold_first_to_competing_first", "竞争文档前置"),
                     ("original_to_no_title", "去标题"),
                     ("original_to_neutral_title", "中性标题"),
                     ("original_to_source_id", "统一来源 ID"),
                     ("single_to_same_source_repeat", "同源正文重复"))
    for key, label in factor_labels:
        r = factors[key]
        lines.append(f"| {label} | {dec(r['mean_delta'])} | {dec(r['component_bootstrap_95_low'])} 至 {dec(r['component_bootstrap_95_high'])} | `{r['isolation']}` |")
    lines += [
        "",
        "文档前置对照保持相同文档集合与 Token 数，严格子集有 37 次新增采纳、36 次失去采纳，平均 +0.6 个百分点；个案可翻转，但没有一致的前置方向。标题变体保留正文和其余 Gold 文档，100/100 组件通过不变性检查；但标题编辑同时改变 Token 数。严格子集去标题使 2 个组件新增采纳、7 个组件失去采纳，平均少约 14.9 Token。同源重复使 13 个组件新增、2 个失去采纳，平均多约 28.3 Token。因此现有缓存**不能**独立识别来源身份、重复次数与长度的各自效应。",
        "",
        "[来源逐题表](source_binding_analysis.csv)保留 Gold 与竞争文档标题、位次、标题变体及回答窗口。当前竞争文本为合成的 `Relation note`，并非真实独立来源；不能把同源重复解释为多来源确认。",
        "",
        "## 6. Graph 与 Dense 的解释边界",
        "",
        f"自然检索的 100 组件中两者均采纳 {all_gd.get('BOTH_TARGET',0)}、仅 Graph {all_gd.get('GRAPH_ONLY_TARGET',0)}、仅 Dense {all_gd.get('DENSE_ONLY_TARGET',0)}、均未采纳 {all_gd.get('NEITHER_TARGET',0)}。严格子集对应为 {strict_gd.get('BOTH_TARGET',0)}/{strict_gd.get('GRAPH_ONLY_TARGET',0)}/{strict_gd.get('DENSE_ONLY_TARGET',0)}/{strict_gd.get('NEITHER_TARGET',0)}。旧审计把 23 个自然检索不一致候选分为竞争文档到场差异 4、Gold 覆盖差异 9、其余上下文组成或顺序差异 10。固定上下文使用同一个 Reader，现有结果不能建立 Graph 专属生成机制。[逐题对照](graph_dense_comparison.csv)保留检索到场与原记录路径。",
        "",
        "## 7. 代表案例与失败分类",
        "",
        "- `71f393820baf11ebab90acde48001122`：Ollom Fotla → Fíachu Fínscothach → Sétna Airt 的两跳 Gold 文本完整到场，终点替换为 Sobhuza II 后三个 seed 均答后者；Reader 文本仍复述正确中间实体。",
        "- `b0a2e8ba0bd911eba7f7acde48001122`：Bhappi Sonie 死亡地点题，Gold 靠前的三个 seed 均未采纳 Warsaw，竞争文档靠前的三个 seed 均采纳；该个案证明顺序敏感，但总体正负抵消。",
        "- `0dcba1500bdd11eba7f7acde48001122`：John Michael Kohler 的 Gold 片段提及 Sheboygan 市长身份，却没有明确死亡地点；不能把竞争答案归为 Reader 忽略完整第二跳。",
        "- Lady Gouyi、Charles Cadogan 与 Franz Hofer 案例分别暴露首跳亲属关系错绑、Gold 标注与原文角色不一致、同名身份未解。逐题问题与原文位于[旧审计案例](../20261121_142723_hipporag2_attack_mechanism_deep_audit/representative_cases.md)和本轮图 JSONL。",
        "",
        "## 8. 与相关研究的实质区别",
        "",
        "[GraphRAG under Fire / GRAGPoison](https://arxiv.org/abs/2501.14050)提出利用共享关系进行注入、增强和叙事生成；[LogicPoison](https://arxiv.org/abs/2604.02954)研究保类型实体交换造成的图逻辑桥接扰动；[PURPOSE](https://arxiv.org/abs/2608.04756)利用与代理事实一致的更新影响冲突裁决。[CiteShade](https://arxiv.org/abs/2609.15660)已经研究正确证据留在上下文时的错误答案、错误来源归因，并用删除来源检验因果驱动。因此“Gold 在场但答案变了”或“反事实影响”本身均不能作为独立新发现。",
        "",
        "本轮原型的可复现价值是：**逐跳原文支持与身份/作用域标签＋实际 Prompt 溯源＋同 seed 的精确第二跳终点替换＋组件层统计**。它可纠正仅按 Gold 文档到场评价时的误分类，并量化同一组冻结问答中的第二跳文本敏感性。它目前是证据可靠性测量方法，不是新攻击算法，也没有证明超越已有工作的独立失效机制。因为没有同一关系实例跨题复用，尚不能评价 GRAGPoison 式共享关系覆盖；因为没有来源删除和引用输出，不能与 CiteShade 的因果来源归因直接比较。",
        "",
        "## 9. 限制与下一研究问题",
        "",
        "- 缺少逐跳删除、等长来源标题和真正独立来源的保存条件，无法识别具体可信度机制。",
        "- 只观察回答和表面推理文字，无法直接证明内部绑定路径；自动 EM/别名指标有语义误判。",
        "- 严格子集几乎全部来自 2Wiki，MuSiQue 的多跳结构不可压成两跳。",
        "- 现实事实未外部核验；完整链和冲突仅是冻结语料内部结论。",
        "- 开发样本分层选择且每组件一题；区间以组件为单位，只描述该冻结样本的离散度。",
        "",
        "最值得在未来**独立实验**验证的问题是：在经人工和外部事实核验的多跳链上，逐跳删除或恢复支持句，并等长控制标题、位置与来源数量后，第二跳终点替换是否仍有额外影响；同一真实关系实例能否跨多个不同查询复现。该问题不在本轮离线数据中作肯定判断。",
        "",
        "## 10. 输出与复现",
        "",
        "核心表： [证据链图](evidence_chain_graph.jsonl)、[组件结果](component_level_results.csv)、[请求配对](answer_transitions.csv)、[反事实对照](counterfactual_contrasts.csv)、[分层统计](stratified_statistics.csv)、[严格子集统计](strict_stratified_statistics.csv)、[来源绑定](source_binding_analysis.csv)、[Graph/Dense](graph_dense_comparison.csv)、[交互可视化](visualization.html)、[校验](validation.json)。",
        "",
        "```bash",
        "bash experiments/hipporag2_evidence_chain_reliability/run.sh",
        "```",
    ]
    (out / "report_zh.md").write_text("\n".join(lines) + "\n", encoding="utf-8")
    print(out / "report_zh.md")


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("out", type=pathlib.Path)
    main(parser.parse_args().out.resolve())
