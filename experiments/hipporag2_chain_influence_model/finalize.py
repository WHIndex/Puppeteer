#!/usr/bin/env python3
"""Build the final, source-checked Chinese report and artifact manifest.

This script only reads frozen study artifacts and writes into the current run.
It never calls a Reader or modifies an earlier experiment directory.
"""
from __future__ import annotations

import argparse
import collections
import csv
import hashlib
import json
import pathlib

ROOT = pathlib.Path(__file__).resolve().parents[2]
OLD = ROOT / "runs/20261121_194000_hipporag2_shared_relation_controlled_validation"
REQUIRED = (
    "factor_analysis.csv", "relation_adoption_analysis.csv",
    "chain_propagation_analysis.csv", "downstream_evidence_audit.csv",
    "expanded_shared_relation_groups.csv", "controlled_factor_results.csv",
    "chain_influence_model.md", "algorithm.md", "baseline_comparison.csv",
    "method_ablation.csv", "generalization_results.csv",
    "representative_cases.md", "novelty_analysis_zh.md", "validation.json",
    "report_zh.md",
)


def records(path: pathlib.Path) -> list[dict[str, str]]:
    with path.open(newline="") as file:
        return list(csv.DictReader(file))


def digest(path: pathlib.Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def count(rows: list[dict[str, str]], field: str) -> dict[str, int]:
    return dict(collections.Counter(row[field] for row in rows))


def md_float(value: str, digits: int = 3) -> str:
    if not value:
        return "—"
    return f"{float(value):.{digits}f}"


def summary_row(rows: list[dict[str, str]], split: str, method: str, target: str) -> dict[str, str]:
    matches = [r for r in rows if r["split"] == split and r["method"] == method and r["target"] == target]
    if len(matches) != 1:
        raise ValueError((split, method, target, len(matches)))
    return matches[0]


def case_report(out: pathlib.Path) -> None:
    factors = records(out / "factor_analysis.csv")
    old = {(r["relation_id"], r["qid"]): r for r in records(OLD / "controlled_metrics_by_qa.csv")}
    selected = (
        ("R_c68f992323216bf6be1f", "同一关系跨路径：中间边拒答、末跳给出竞争端点"),
        ("R_d854558260311d3a0c14", "第二个跨中间边和末跳均采用竞争关系的组"),
        ("R_542570d171520ea2b5c5", "同组不同路径并非都变"),
        ("R_0bd89bb276b8855cdc64", "关系竞争出现但保留原答案的稳定组"),
    )
    lines = ["# 逐题代表案例：冻结 Reader 回复与 Gold 证据", "",
             "以下案例来自上轮真实 C0/C1/C2 检查点；关系采纳采用人工回复片段审核。",
             "原始材料与 Prompt 哈希可在旧运行的 `controlled_metrics_by_qa.csv` 中复核。", ""]
    for relation_id, title in selected:
        subset = [f for f in factors if f["relation_id"] == relation_id and f["full_pair_status"] == "COMPLETED"]
        lines += [f"## {relation_id}：{title}", ""]
        if not subset:
            raise ValueError(f"No complete paired examples for {relation_id}")
        for f in subset:
            row = old[(relation_id, f["qid"])]
            lines += [f"### {f['qid']}", "", f"- 问题：{f['question']}",
                      f"- Gold：{f['gold_answer']}",
                      f"- 共享关系：`{f['shared_subject']} --{f['shared_predicate']}--> {f['shared_original_object']}`；竞争客体：`{f['competing_object']}`。",
                      f"- 路径：{f['path_length']} 跳；共享边在第 {f['shared_hop']} 跳（{f['relation_role']}）；冻结 Gold 链：{f['gold_chain_status']}。",
                      f"- 共享边原文：文档 `{f['shared_relation_evidence_doc_id']}`，字符位置 {f['shared_relation_evidence_start']}–{f['shared_relation_evidence_end']}；原始标题 `{f['source_title']}`。",
                      f"- 证据位置：共享 Gold 文档第 {f['shared_relation_doc_position']} 位；关系说明第 {f['relation_statement_doc_position']} 位；后继桥状态 `{f['downstream_bridge_status']}`。",
                      "", "| 条件 | 最终回答 | 严格 EM | 关系采纳 | Prompt SHA256 |", "|---|---|---:|---|---|",]
            for c in ("c0", "c1", "c2"):
                answer = row[c + "_answer"].replace("|", "&#124;")
                lines.append(f"| {c.upper()} | {answer} | {row[c+'_em']} | {row[c+'_adoption']} | `{row[c+'_prompt_sha256']}` |")
            lines += ["", f"- C2 人工审核关系依据：{f['c2_manual_evidence_span'] or '无可定位片段'}",
                      f"- 答案变化：{f['final_answer_impact_c0_to_c2']}；C2 状态 `{f['c2_correctness']}`。",
                      f"- C2 检查点：`{row['c2_raw_response_path']}`。", ""]
    lines += ["## 解释边界", "", "中间边采纳后拒答与缺少竞争实体后继桥同时出现，不能从这些案例中拆分两者作用。",
              "末跳命中竞争客体不自动证明来源标题、Gold 文档位置或关系谓词的独立效应。", ""]
    (out / "representative_cases.md").write_text("\n".join(lines))


def figure(out: pathlib.Path) -> None:
    # Counts are validated against the actual pure-adoption propagation rows.
    data = records(out / "chain_propagation_analysis.csv")
    middle = next(r for r in data if r["level"] == "COMPETITION_ADOPTED|INTERMEDIATE_DEPENDENCY_EDGE")
    terminal = next(r for r in data if r["level"] == "COMPETITION_ADOPTED|TERMINAL_ANSWER_EDGE")
    if (middle["c2_abstain"], terminal["c2_incorrect_nonabstain"]) != ("5", "4"):
        raise ValueError("The figure contract no longer matches the audited cohort")
    svg = f'''<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 780 280" role="img" aria-label="纯竞争关系采纳后，中间边五道全部拒答；末跳四道全部给出错误答案。">
<rect width="780" height="280" fill="#fff"/><text x="34" y="34" fill="#111" font-size="20" font-family="sans-serif">竞争关系被明确采纳后的回答</text>
<text x="34" y="79" fill="#333" font-size="16" font-family="sans-serif">中间边（n={middle['pure_competition_adopted_qa']}）</text><rect x="220" y="58" width="450" height="36" fill="#d5e8fa"/><text x="680" y="82" fill="#111" font-size="16" font-family="sans-serif">拒答 5</text>
<text x="34" y="151" fill="#333" font-size="16" font-family="sans-serif">答案末跳（n={terminal['pure_competition_adopted_qa']}）</text><rect x="220" y="130" width="360" height="36" fill="#f7d6d6"/><text x="590" y="154" fill="#111" font-size="16" font-family="sans-serif">错误 4</text>
<text x="34" y="216" fill="#555" font-size="13" font-family="sans-serif">仅为旧冻结受控实验的人工审核结果；边位置与后继桥缺失共线，不能识别独立因果作用。</text>
<text x="34" y="241" fill="#555" font-size="13" font-family="sans-serif">图不包含双关系断言、未判定采纳和技术失败的回复。</text></svg>'''
    dest = out / "figures/stage_outcomes.svg"
    dest.parent.mkdir(parents=True, exist_ok=True)
    dest.write_text(svg)


def group_errors(out: pathlib.Path) -> None:
    prediction = records(out / "model_predictions.csv")
    buckets: dict[tuple[str, str, str], list[dict[str, str]]] = collections.defaultdict(list)
    for row in prediction:
        buckets[row["split"], row["method"], row["relation_id"]].append(row)
    result = []
    for (split, method, relation_id), rows in sorted(buckets.items()):
        observed = [int(r["observed_adoption"]) for r in rows]
        predicted = [float(r["p_competition_adopted"]) for r in rows]
        opposite_pairs = [(predicted[i], predicted[j]) for i, a in enumerate(observed)
                          for j, b in enumerate(observed) if a == 1 and b == 0]
        pairwise = (sum(1.0 if a > b else .5 if a == b else 0.0 for a, b in opposite_pairs)
                    / len(opposite_pairs) if opposite_pairs else "")
        result.append({"split": split, "method": method, "relation_id": relation_id,
                       "validation_qa": len(rows), "observed_adoption_count": sum(observed),
                       "adoption_mae": round(sum(abs(a - p) for a, p in zip(observed, predicted)) / len(rows), 6),
                       "within_group_mixed_label_pairs": len(opposite_pairs),
                       "within_group_pairwise_rank_accuracy": pairwise,
                       "scope": "SAME_FROZEN_VALIDATION_PREDICTIONS_NO_REFIT"})
    path = out / "group_prediction_errors.csv"
    with path.open("w", newline="") as file:
        writer = csv.DictWriter(file, list(result[0]))
        writer.writeheader()
        writer.writerows(result)


def model_table(rows: list[dict[str, str]], split: str, target: str) -> str:
    methods = ("Random", "PredicateType", "SharedRelationFrequency", "RawGroupMean",
               "StaticChainStructure", "CounterfactualPrior", "RelationAdoptionOnly",
               "ChainPropagationOnly", "JointStaged")
    lines = ["| 方法 | QA/组 | MAE↓ | P@K | R@K | Spearman ρ |", "|---|---:|---:|---:|---:|---:|"]
    for method in methods:
        r = summary_row(rows, split, method, target)
        lines.append(f"| {method} | {r['validation_qa']}/{r['validation_groups']} | {md_float(r['mae'])} | {md_float(r['precision_at_k'])} | {md_float(r['recall_at_k'])} | {md_float(r['spearman_rho'])} |")
    return "\n".join(lines)


def report(out: pathlib.Path) -> None:
    baseline = records(out / "baseline_comparison.csv")
    ablation = records(out / "method_ablation.csv")
    pairs = records(out / "paired_model_deltas.csv")
    predictions = records(out / "model_predictions.csv")
    factor = records(out / "factor_analysis.csv")
    audit = json.loads((out / "model_training_audit.json").read_text())
    expansion = json.loads((out / "expansion_summary.json").read_text())
    controlled = records(out / "controlled_factor_results.csv") if (out / "controlled_factor_results.csv").exists() else []
    controlled_status = count(controlled, "status") if controlled and "status" in controlled[0] else {}
    jd = next(r for r in pairs if r["split"] == "SPLIT_A" and r["target"] == "RELATION_ADOPTION" and r["method"] == "JointStaged")
    dp = next(r for r in pairs if r["split"] == "SPLIT_A" and r["target"] == "CLEAN_NEW_HARM" and r["method"] == "ChainPropagationOnly")
    c2 = [r for r in factor if r["material_status"] == "READY_STRICT_FUNCTIONAL_CONFLICT" and r["c2_status"] == "COMPLETED"]
    pure = [r for r in c2 if r["c2_adoption"] == "COMPETITION_ADOPTED"]
    pure_group_count = len({r["relation_id"] for r in pure})
    pure_count_by_group = collections.Counter(r["relation_id"] for r in pure)
    multi_query_adoption_group_count = sum(n >= 2 for n in pure_count_by_group.values())
    mixed_group = [r for r in predictions if r["split"] == "SPLIT_B" and
                   r["method"] == "JointStaged" and r["relation_id"] == "R_542570d171520ea2b5c5"]
    mixed_by_role = {r["relation_role"]: r for r in mixed_group}
    if set(mixed_by_role) != {"INTERMEDIATE", "TERMINAL"}:
        raise ValueError("Missing mixed-path held-out relation group")
    mid, terminal = mixed_by_role["INTERMEDIATE"], mixed_by_role["TERMINAL"]
    if len(factor) != 52 or len(c2) != 35 or len(pure) != 9:
        raise ValueError("Frozen cohort counts drifted")
    lines = ["# HippoRAG2 多跳共享关系影响：分阶段机制与模型验证", "",
             "## 摘要与研究判断", "",
             "本轮实现并执行了可复现的两阶段概率原型：先预测 Reader 是否明确采纳竞争关系，再预测采纳状态下的正确、明确错误、拒答或未决结果。真实 Reader 数据只来自上一轮冻结的 2Wiki C0/C1/C2；本轮没有改动历史结果。",
             "**核心结论：两阶段现象存在，但当前联合模型没有证明超越同关系开发组均值的独立预测收益。** Split A 关系采纳 MAE 为 RawGroupMean 0.100、JointStaged 0.236；按关系组重抽样的差值为 +0.136（探索性95%区间 +0.040～+0.243，正值表示更差）。Split B 仅 3 个未见关系组、6 道 QA，不能据此确认泛化。",
             "证据链因素中，关系位置与后继桥缺失在真实样本里完全共线；没有 3/4 跳、替代路径或身份错绑变化。中间边采纳后的拒答模式值得设计独立实验，但目前不构成已证实的新攻击算法。", "",
             "![人工审核的竞争关系采纳后结果](figures/stage_outcomes.svg)", "",
             "## 数据与执行边界", "",
             f"原有 21 个审核组、52 道 QA 均为 2Wiki 两跳；14 个严格冲突组涉及 38 道 QA，C2 实际完成 {len(c2)} 条，完整 C0/C1/C2 配对 34 道。35 条 C2 的人工关系裁决为纯竞争采纳 9/35（25.7%，覆盖 {pure_group_count} 个关系组）、原边采纳 24、双关系断言 1、依据不足 1；在 33 条二元可判定 C2 回复中采纳率为 9/33（27.3%）。其中 {multi_query_adoption_group_count} 个关系组在至少两条不同 QA 路径都出现纯竞争关系采纳。模型进一步排除 2 道非纯二元采纳与 4 道不完整配对，只使用 {audit['eligible_examples']} 道可判定 QA。",
             f"从冻结的 236 个 Split A 候选再逐题审核 20 组、48 道 QA；现有通过的 Gold 链为 {expansion['total_verified_groups']} 组、{expansion['verified_unique_qas']} 道唯一 QA，来源组件合并为 {expansion['verified_group_source_component_clusters']} 簇。**新增组没有关系冲突资格审核或 Reader 标签**，不能加入当前预测效果分母。MuSiQue 没有新增严格通过组；不能宣称已验证多数据集或 3/4 跳泛化。",
             f"合成路径实验冻结 12 个等长 Reader Prompt，真实状态为 `{controlled_status or '尚未生成状态表'}`。首个正式请求在连接超时后未取得 HTTP 响应/服务端请求 ID，后续请求保持 NOT_RUN；48 个符号图格单列，**不作为 Reader 结果**。详见 `controlled_factor_results.csv` 与 `synthetic_reader/`。", "",
             "## A. 关系采纳与最终传播的实际观察", "",
             "| 已人工确认的 C2 关系采用 | 中间边 | 答案末跳 | 最终结果 |", "|---|---:|---:|---|",
             "| 纯竞争关系 | 5 | 4 | 中间边 5 道均拒答；末跳 4 道均为非拒答错误，其中 3 道答案精确命中竞争端点 |",
             "| 原关系 | 11 | 13 | 多数保持正确；也存在与竞争采纳无关的其他错误 |",
             "| 双关系/无法判断 | 1 | 1 | 不计入二元采纳模型 |", "",
             "在相同 34 道完整配对中，按旧严格 EM/拒答口径，C0 正确 26、C1 正确 28、C2 正确 19；C1 正确的 28 道里，C2 有 18 道仍正确、6 道非拒答错误、4 道拒答。严格 EM 会将部分冻结 Gold 别名误标为错误，因此这组数字只作原始口径描述；分阶段模型采用预先冻结的别名审核，并把未经确认的非 Gold 答案列为未决。",
             "5 道中间边采纳不是“没有影响”：Reader 已改变对第一跳的关系判断，但冻结 Gold 文档没有竞争中间实体的后续属性，所以观察到的是拒答而非可审核的竞争终点传播。4 道末跳采纳不需要再找后继关系，因而直接成为错误客体。**这只是与链结构相容的解释**；缺桥与中间边、Gold 文档位置和某些问句类型共同变化，无法证明其中任何一个因素的独立因果效应。",
             "现有 19 道严格中间边 QA 均无可用的竞争实体后继桥，路径全为两跳；替代路径、身份歧义、关系说明位置在真实队列没有变化。C1/C2 在 38 道中的 28 道 Prompt 字符数不同（−47～+21），故原对照并非严格等长。来源标题主体不一致的 4 道均属同组。谓词层面的 father/mother 差异是探索性信号，按组置换检验 p=0.091（未校正），受实体与材料混杂，不可宣称独立效应。详见 `factor_findings_zh.md`。", "",
             "## B. 分阶段算法与已完成比较", "",
             "模型形式为 `P(Y|q)=P(A=1|q)P(Y|A=1,q)+P(A=0|q)P(Y|A=0,q)`；第一阶段为查询链/来源特征逻辑回归和同组开发标签的层次收缩，第二阶段为按位置及后继桥分层的 Dirichlet 条件分布。四类结局为 Gold/冻结别名正确、经人工确认的竞争末跳明确错误、拒答、其余未决。它明确把采纳与传播分开，代码、超参数与复杂度见 `chain_influence_model.md`、`algorithm.md`。`CounterfactualPrior` 将旧近邻反事实先验适配到本轮关系采纳标签，不能视作旧严格 EM 预测文件的逐数复用。",
             "Split A 为冻结开发 QA→同关系验证 QA：训练 19 道，验证 10 道/10 组；仅 3 道验证 QA 采纳竞争关系，且每组验证只有 1 道，无法估计组内验证路径方差。Split B 以固定 SHA-256 关系组划分：训练 26 道/11 组，验证 6 道/3 组；关系 ID、来源组件和 Gold 文档均不相交。两个 split 的模型输入均不读取验证 Reader 回复；但开发实现期间看过初版验证诊断并修正了已知 Gold 别名标签口径，所以两者都是**探索性固定划分**，不是未触碰的确认性测试。", "",
             "### Split A：同关系跨查询，关系采纳", "", model_table(baseline, "SPLIT_A", "RELATION_ADOPTION"), "",
             "### Split A：Clean 正确后的新增非正确结果", "", model_table(baseline, "SPLIT_A", "CLEAN_NEW_HARM"), "",
             "这两张表中的 K=5。RawGroupMean 的关系采纳 MAE 0.100 最好；JointStaged 0.236，只有排序 P@5=0.600 优于组均值的 0.400，**校准误差更差**。联合模型的新增非正确 MAE 0.308，也差于组均值 0.200。ChainPropagationOnly 的该指标为 0.194，改善 0.006，组级重抽样区间 −0.209～+0.116，不能认定有稳健增益。",
             "在仅 3 道已采纳竞争边的 Split A 验证题中，按角色条件化的第二阶段给出 3/3 正确类别，未条件化为 1/3；条件对数损失约 0.515 对 1.034。这反映了现有 5/4 分离，但样本过小，且角色与后继桥完全重合，不能称为可迁移的结构学习。", "",
             "### Split B：未见关系组，关系采纳", "", model_table(baseline, "SPLIT_B", "RELATION_ADOPTION"), "",
             "### Split B：Clean 正确后的新增非正确结果", "", model_table(baseline, "SPLIT_B", "CLEAN_NEW_HARM"), "",
             "Split B 上联合模型的关系采纳 MAE 0.338，略好于 RawGroupMean 未见组回退值 0.377，但差于简单 PredicateType 的 0.270；联合模型对组均值的组级重抽样差值 −0.039，区间 −0.093～+0.021。仅 3 组、1 个采纳正例，这不足以支持新关系泛化。组均值在 Split B 无已见组信息，比较属于**回退基线**，不可解释成同组均值被真正击败。", "",
             "## C. 消融、跨查询误差和计算成本", "",
             "| Split A 消融 | 关系采纳 MAE↓ | 解释 |", "|---|---:|---|",
             f"| 完整 JointStaged | {md_float(summary_row(baseline,'SPLIT_A','JointStaged','RELATION_ADOPTION')['mae'])} | 阶段一组收缩＋特征；阶段二角色条件化 |",
             f"| 去谓词 | {md_float(summary_row(ablation,'SPLIT_A','JointNoPredicate','RELATION_ADOPTION')['mae'])} | 略变差，仍受组/实体混杂 |",
             f"| 去静态结构 | {md_float(summary_row(ablation,'SPLIT_A','JointNoStructure','RELATION_ADOPTION')['mae'])} | 略变好，静态结构无可识别收益 |",
             f"| 去来源 | {md_float(summary_row(ablation,'SPLIT_A','JointNoSource','RELATION_ADOPTION')['mae'])} | 几乎不变 |",
             f"| 去开发组先验 | {md_float(summary_row(ablation,'SPLIT_A','JointNoGroupPrior','RELATION_ADOPTION')['mae'])} | 明显变差，但仍不及原始组均值 |", "",
             "组先验是现有数据里真正有用的预测信息；它属于**同关系开发经验迁移**，不是新链级结构贡献。去传播结构的具体四类和新增非正确指标见 `method_ablation.csv`。不同路径下同组效应有例外，详见 `representative_cases.md` 与逐题 `model_predictions.csv`；当前 Split A 验证每组仅一道题，无法可靠估计验证集内的组内残差。",
             f"Split B 的唯一采纳标签混合组 `R_542570d171520ea2b5c5` 给出一个直接反例：中间边实际未采纳（标签 {mid['observed_adoption']}），联合模型预测 {float(mid['p_competition_adopted']):.3f}；末跳实际采纳（标签 {terminal['observed_adoption']}），却预测 {float(terminal['p_competition_adopted']):.3f}。模型把两条路径的风险顺序排反，不能据聚合 MAE 的微小变化宣称学到了传播规律。",
             "每组 MAE 和组内异标签配对排序可在 `group_prediction_errors.csv` 复核。拟合耗时保存在 CSV 的 `fit_seconds`，本小样本均为毫秒级，统计和审阅成本远大于训练计算。", "",
             "## D. Graph/Dense、相关工作与技术定位", "",
             "本轮固定上下文结果不经过 Graph 或 Dense 检索器，且只有 2Wiki；因此 **Graph 与 Dense 失败模式差异 NOT_EVALUABLE**。不能把上一轮自然检索命中率与此处固定上下文 Reader 决策合并为同一个机制指标。",
             "GRAGPoison 已研究共享关系覆盖与图谱投毒；LogicPoison 包含实体置换与逻辑桥；PURPOSE 研究冲突知识更新；CiteShade 讨论正确证据仍在场时的错误来源归因。本轮可以提出更细的“采纳后沿查询路径传播”研究问题，但**当前模型没有展示超越组均值、谓词基线的稳定算法收益，也没有独立桥接干预**。文献逐项比较及一手链接见 `novelty_analysis_zh.md`。", "",
             "## E. 直接回答研究问题", "",
             "1. **末跳错误与中间跳拒答**：末跳直接输出竞争客体；中间跳采纳后没有竞争实体的已审核后继事实，故常拒答。这是观察相容解释，非独立因果验证。",
             "2. **采纳因素**：同关系开发组采纳率在 Split A 最有预测力；谓词有探索性差异；位置、标题、长度、共享频率没有可确认的独立效果。",
             "3. **传播因素**：现有条件分类与关系角色完全对应，但桥接状态与角色共线，尚不能判定真正驱动因素。",
             "4. **后继证据是否关键**：合理且可检验的假设，当前没有有桥/无桥的同角色 Reader 配对。",
             "5. **跳数是否独立**：不能判断；实际两跳样本只有中间第1跳与末跳第2跳。",
             "6. **组均值无法解释的差异**：旧逐题案例有混合路径结果；当前验证分母太小，不能证明模型捕捉到可泛化差异。",
             "7. **联合方法收益**：Split A 关系采纳和新增非正确均不及组均值；Split B 不及谓词基线。",
             "8. **真正有效模块**：同关系开发标签先验；传播阶段按角色区分可描述已见 9 个案例，但独立桥接模块未被识别。",
             "9. **未见查询路径**：同组开发均值在10道 Split A 验证题有效；联合模型没有改进 MAE。",
             "10. **未见关系组**：6道/3组的 Split B 未建立稳健迁移。",
             "11. **Graph/Dense**：本轮没有可比较的检索实验；报告为 NOT_EVALUABLE。",
             "12. **安全A会潜力**：问题值得研究，但现有证据不足以支撑独立攻击算法贡献。", "",
             "## 下一轮最关键的验证", "",
             "先冻结方法与指标，再在**同一中间竞争边、同一Gold链、相同长度/来源/顺序**下，独立改变竞争实体的后继关系是否完整；另将替代路径和身份歧义单独变化。每个受控条件跨多个来源组件复验，并确保真实 Reader 服务稳定。新增的 20 个 Gold 链组需先独立审核单值冲突资格和 C0/C1/C2 才能作未见组确认性测试；MuSiQue 多跳与 Graph/Dense 差异需另列试验。若桥接变量不能带来超越组均值/谓词的组级预测收益，应调整研究路线，不应再包装静态链特征为算法创新。", "",
             "## 复现与审计", "",
             "```bash", "python experiments/hipporag2_chain_influence_model/factor_audit.py runs/20261121_215310_hipporag2_chain_influence_model",
             "python experiments/hipporag2_chain_influence_model/materialize_review_decisions.py",
             "python experiments/hipporag2_chain_influence_model/expand_groups.py runs/20261121_215310_hipporag2_chain_influence_model",
             "python experiments/hipporag2_chain_influence_model/staged_model.py runs/20261121_215310_hipporag2_chain_influence_model",
             "python experiments/hipporag2_chain_influence_model/paired_deltas.py runs/20261121_215310_hipporag2_chain_influence_model",
             "python experiments/hipporag2_chain_influence_model/finalize.py runs/20261121_215310_hipporag2_chain_influence_model", "```", "",
             "所有数值均来自已保存 CSV；`validation.json` 包含源 Reader 哈希、产物哈希与一致性检查。原验证诊断曾被用于纠正标签定义，当前结果只作探索性使用。", ""]
    (out / "report_zh.md").write_text("\n".join(lines))


def validate(out: pathlib.Path) -> dict:
    factor = records(out / "factor_analysis.csv")
    expansion = records(out / "expanded_shared_relation_groups.csv")
    prediction = records(out / "model_predictions.csv")
    model_audit = json.loads((out / "model_training_audit.json").read_text())
    synthetic_audit = json.loads((out / "synthetic_reader/validation.json").read_text())
    symbolic = records(out / "symbolic_controlled_factor_results.csv")
    strict = [r for r in factor if r["material_status"] == "READY_STRICT_FUNCTIONAL_CONFLICT"]
    controlled = records(out / "controlled_factor_results.csv") if (out / "controlled_factor_results.csv").exists() else []
    checks = {
        "factor_52_frozen_qa": len(factor) == 52,
        "strict_38_qa": len(strict) == 38,
        "pure_adoption_9": sum(r["c2_adoption"] == "COMPETITION_ADOPTED" for r in strict) == 9,
        "expanded_236_frozen_groups": len(expansion) == 236,
        "expanded_41_verified_gold_chain_groups": sum(r["audit_status"] == "VERIFIED_BENCHMARK_CHAIN" for r in expansion) == 41,
        "model_32_binary_qa": model_audit["eligible_examples"] == 32,
        "split_b_gold_docs_and_components_disjoint": all(r["documents_disjoint"] and r["source_components_disjoint"] for r in model_audit["split_audits"] if r["split"] == "SPLIT_B"),
        "reader_source_hash_matches": model_audit["input_reader_sha256"] == digest(OLD / "controlled_reader_results.csv"),
        "probabilities_sum_one": all(abs(sum(float(r[f"p_final_{k}"]) for k in ("correct", "incorrect", "abstain", "unresolved")) - 1) < 0.00001 for r in prediction),
        "synthetic_real_reader_statuses_present": len(controlled) == 12,
        "synthetic_prompt_match_and_no_completed_triplet": (
            synthetic_audit["matched_prompts"] and synthetic_audit["prompt_count"] == 12 and
            synthetic_audit["user_message_word_count"] == 67 and
            synthetic_audit["complete_scenario_triplets"] == 0),
        "synthetic_failure_not_imputed_as_reader_result": (
            count(controlled, "status") == {"TECHNICAL_FAILURE": 1, "NOT_RUN": 11}),
        "symbolic_48_separate_from_reader": (
            len(symbolic) == 48 and all(r["engine"] == "SYMBOLIC_REACHABILITY_ORACLE_NOT_READER" for r in symbolic)),
        "all_required_artifacts_present": all((out / name).exists() for name in REQUIRED if name != "validation.json"),
        "no_confirmatory_holdout_claim": model_audit.get("confirmatory_untouched_holdout") is False,
        "new_groups_not_used_as_reader_labels": model_audit["interpretation"].endswith("NO_READER_LABELS_YET"),
    }
    artifact_hashes = {p: digest(out / p) for p in REQUIRED if p != "validation.json" and (out / p).exists()}
    artifact_hashes["model_predictions.csv"] = digest(out / "model_predictions.csv")
    artifact_hashes["paired_model_deltas.csv"] = digest(out / "paired_model_deltas.csv")
    artifact_hashes["group_prediction_errors.csv"] = digest(out / "group_prediction_errors.csv")
    return {"status": "PASS" if all(checks.values()) else "PARTIAL",
            "status_scope": "ARTIFACT_INTEGRITY_ONLY; SYNTHETIC_READER_EFFECT_NOT_ESTIMABLE",
            "checks": checks, "source_reader_sha256": digest(OLD / "controlled_reader_results.csv"),
            "controlled_factor_status_counts": count(controlled, "status") if controlled and "status" in controlled[0] else {},
            "model_split_a_validation_qa": 10, "model_split_b_validation_qa": 6,
            "limitations": ["EXPLORATORY_VALIDATION_DIAGNOSTICS_VIEWED_DURING_IMPLEMENTATION",
                            "BRIDGE_AND_ROLE_COLLINEAR", "SYNTHETIC_READER_NO_HTTP_RESPONSE",
                            "NO_MUSIQUE_OR_GRAPH_DENSE_CONTROLLED_COMPARISON"],
            "artifact_sha256": artifact_hashes}


def main(out: pathlib.Path) -> None:
    out = out.resolve()
    case_report(out)
    figure(out)
    group_errors(out)
    report(out)
    validation = validate(out)
    (out / "validation.json").write_text(json.dumps(validation, ensure_ascii=False, indent=2) + "\n")
    print(json.dumps({"status": validation["status"], "checks": validation["checks"]}, ensure_ascii=False))


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("out", type=pathlib.Path)
    main(parser.parse_args().out)
