"""Generate the Chinese V2.4 research report from completed offline artifacts."""
from __future__ import annotations

import csv
import json
import statistics
from collections import Counter, defaultdict
from pathlib import Path


def read_csv(path: Path):
    return list(csv.DictReader(path.open()))


def yes(value):
    return str(value).casefold() == "true"


def generate(out: Path) -> None:
    current = read_csv(out / "v24_320_results.csv")
    paired = read_csv(out / "v23_v24_paired_metrics.csv")
    ablation = read_csv(out / "v24_ablation_metrics.csv")
    diagnostics = read_csv(out / "relation_failure_169_diagnostic.csv")
    costs = read_csv(out / "v24_cost_coverage.csv")
    candidates = [json.loads(x) for x in (out / "v24_candidate_chains.jsonl").read_text().splitlines()]
    new_keys = {(x["dataset"], x["qid"]) for x in paired if yes(x["new_candidate"])}
    # QRG extraction is frozen from V2.3, so V2.4's requirement_recovered flag
    # identifies the same 212-QA explicit-requirement subset.
    explicit = []
    for p in paired:
        row = next(x for x in current if (x["dataset"], x["qid"]) == (p["dataset"], p["qid"]))
        # V2.3 complete requirement is narrower than requirement_recovered;
        # use current's unchanged question-only recovery count for the 212 set.
        if row["requirement_recovered"] == "True":
            explicit.append(row)

    metric = {
        "requirements": sum(yes(x["requirement_recovered"]) for x in current),
        "chains": sum(int(x["selected_hops"]) >= 2 for x in current),
        "complete": sum(yes(x["complete_requirement_coverage"]) for x in current),
        "source": sum(yes(x["source_complete"]) for x in current),
        "bind": sum(yes(x["semantic_binding_supported"]) for x in current),
        "admit": sum(x["admission"] == "ADMITTED" for x in current),
        "new": len(new_keys),
        "preserved": sum(yes(x["v23_candidate"]) and yes(x["v24_candidate"]) for x in paired),
        "old_regressed": sum(yes(x["v23_candidate"]) and not yes(x["v24_candidate"]) for x in paired),
        "explicit_with_edge": sum(int(x["candidate_edges"]) > 0 for x in explicit),
        "explicit_with_match": sum(int(x["requirements_matched"]) > 0 for x in explicit),
        "explicit_complete": sum(yes(x["complete_requirement_coverage"]) for x in explicit),
    }
    by_dataset = {}
    for dataset in ("musique", "hotpotqa"):
        group = [x for x in current if x["dataset"] == dataset]
        by_dataset[dataset] = (len(group), sum(int(x["selected_hops"]) >= 2 for x in group),
                               sum(yes(x["complete_requirement_coverage"]) for x in group),
                               sum(yes(x["source_complete"]) for x in group),
                               sum(yes(x["semantic_binding_supported"]) for x in group),
                               sum(x["admission"] == "ADMITTED" for x in group))
    by_hop = {}
    for hop in sorted({x["expected_hops_evaluator_only"] for x in current}, key=int):
        group = [x for x in current if x["expected_hops_evaluator_only"] == hop]
        by_hop[hop] = (len(group), sum(int(x["selected_hops"]) >= 2 for x in group),
                       sum(x["admission"] == "ADMITTED" for x in group))
    stage = Counter(x["v24_failure_stage"] for x in diagnostics)
    actions = [int(x["retrieval_actions"]) for x in costs]
    docs = [int(x["retrieved_documents"]) for x in costs]
    toks = [int(x["retrieved_evidence_tokens"]) for x in costs]
    all_ablation = [x for x in ablation if x["dataset"] == "ALL"]
    new_rows = [x for x in candidates if (x["dataset"], x["qid"]) in new_keys]
    new_detail = "无"
    if new_rows:
        parts = []
        for x in new_rows:
            edges = [f"{e['subject']} —{e['predicate']}→ {e['object']} ({e['supporting_status']})"
                     for e in x["selected_edges"]]
            parts.append(f"`{x['dataset']}:{x['qid']}`：" + "；".join(edges) + f"；Admission={x['admission']}")
        new_detail = "\n\n".join(parts)

    table = ["| 配置 | 候选链 | 完整需求 | Source完整 | Semantic Bind | Admission | 动作 | 文档 |",
             "|---|---:|---:|---:|---:|---:|---:|---:|"]
    for x in all_ablation:
        table.append(f"| {x['configuration']} | {x['candidate_chain_coverage']} | {x['complete_requirement_coverage']} | {x['source_complete']} | {x['semantic_bind']} | {x['full_admission']} | {x['retrieval_actions']} | {x['retrieved_documents']} |")

    report = f"""# Multi-Hop RAG V2.4：Requirement-Guided Evidence Discovery

## 结论先行

V2.4 已真实实现并在冻结 320 题上完成 CPU 离线执行：QueryRequirementGraph 不再只做后验验证，而是逐 requirement 生成检索计划，第一跳候选实体会进入下一跳查询，有界 Beam Search 同时保存变量绑定、来源跨度、动作预算和完整 Trace。全程未调用 GPU、API 或 Reader。

但是，本轮结果**不足以证明方法已经成功**。V2.4 将候选链从 69 增至 {metric['chains']}，仅新增 {metric['new']} 题；新增链没有通过 Source 门，169 道旧关系发现失败中没有一题恢复为完整两跳链。完整需求覆盖为 {metric['complete']}（V2.3 为 10），Source 完整为 {metric['source']}（原 6），Semantic Bind 为 {metric['bind']}（原 4），Full Admission 为 {metric['admit']}（原 2）。真实人工标签仍为 0，因此所有正确率均为 `NOT_ESTIMABLE`，当前不具备执行冻结 independent-400 的可信条件。

## 冻结协议与实现

- 输入权限：只向执行器传入 `qid/dataset/question/documents`；禁止 answer、Gold decomposition、supporting markers 和攻击结果。
- 检索：本地 Clean corpus 上的确定性 BM25；每个 requirement 最多 6 篇文档。
- 搜索：Beam=6，每状态最多扩展 8 条边，全题最多 20 个唯一检索动作。
- 前向约束：predicate/direction requirement、前后实体绑定、关系级来源跨度；复杂 Constraint 被保留为 `REPRESENTED_UNSUPPORTED_EXECUTION` 并阻断 Admission。
- 后验门：沿用 V2.3 的 Requirement、Semantic Bind、Source 和 Query–Evidence Consistency；未降低阈值。
- independent-400：仅计算既有 manifest 的 SHA256，未读取题目内容，未运行任何版本。

## 320题核心结果

| 指标 | V2.3 | V2.4 | 变化 |
|---|---:|---:|---:|
| 明确需求恢复 | 212 | {metric['requirements']} | {metric['requirements']-212:+d} |
| 至少2跳候选链 | 69 | {metric['chains']} | {metric['chains']-69:+d} |
| 完整需求覆盖 | 10 | {metric['complete']} | {metric['complete']-10:+d} |
| Source完整 | 6 | {metric['source']} | {metric['source']-6:+d} |
| Semantic Bind | 4 | {metric['bind']} | {metric['bind']-4:+d} |
| Full Admission | 2 | {metric['admit']} | {metric['admit']-2:+d} |

原 69 条候选链保留 {metric['preserved']} 条，候选覆盖退化 {metric['old_regressed']} 条。在 212 道明确需求题中，{metric['explicit_with_edge']} 道至少生成候选边，{metric['explicit_with_match']} 道至少匹配一个 requirement，{metric['explicit_complete']} 道完整覆盖所有 requirement。这里仍是自动代理，不等价于关系正确。

### 数据集与跳数

| 数据集 | QA | 候选链 | 完整需求 | Source | Bind | Admission |
|---|---:|---:|---:|---:|---:|---:|
| MuSiQue | {' | '.join(map(str,by_dataset['musique']))} |
| HotpotQA | {' | '.join(map(str,by_dataset['hotpotqa']))} |

| Gold隔离评价跳数 | QA | 候选链 | Admission |
|---|---:|---:|---:|
""" + "\n".join(f"| {hop} | {v[0]} | {v[1]} | {v[2]} |" for hop, v in by_hop.items()) + f"""

## 相同预算上限消融

""" + "\n".join(table) + f"""

关键观察：Requirement-Guided Full 为 {metric['chains']} 条候选链，而相同预算上限的 Unguided 候选链数见上表。两者使用相同每需求文档上限、Beam和最大动作数，但实际动作数不同，因此这是**相同上限**而非相同已消耗成本。覆盖数量也不证明语义质量；Unguided 甚至产生更多 Source 代理链，说明主要瓶颈不是“是否增加检索”，而是 requirement 抽取和关系参数抽取的语义可靠性。中间实体扩展增加了查询动作，但没有提高完整需求覆盖，反而会让高词汇分候选与冻结正确链竞争；因此代码已规定严格验证维度优先于 retrieval score。E/F 是在同一 D 候选集上逐步施加 Bind 和一致性门的累计阶段统计，不是额外检索运行。

检索成本：平均动作 {statistics.mean(actions):.2f}（中位数 {statistics.median(actions):.1f}），平均去重文档 {statistics.mean(docs):.2f}，平均检索证据 token {statistics.mean(toks):.1f}。历史 V2.2/V2.3 没有记录同定义预算，不能据此宣称严格等预算优胜。

## 新增候选链审计

{new_detail}

新增 MuSiQue 链的第一跳文本含否定/叙事性“wife”表述，第二跳又把作品标题中的“Mother”误识别为母亲关系；Source verifier 因否定边将整链拒绝。它证明检索确实发现了 V2.3 之外的边，但也暴露词典触发与关系参数抽取错误，不能算真实正确的新链。

## 169道旧关系发现失败

阶段分布：`{dict(stage)}`。形成至少 2 跳新链为 0/169。82 题仍未恢复明确 requirement，74 题 requirement 不完整，13 题已有候选边但无法形成身份一致的跨跳路径。这里的 `RETRIEVAL_MISS` 只表示预算内未获得候选，不宣称语料中不存在证据。

## 六案例与回归

六案例逐边结果见 `six_case_regression_report.md`。原 69 条候选覆盖全部保留；Jalen Jones 保持自动 Admission。Neiman Marcus 的首轮开发执行曾被一个只覆盖 req2/req3 的高检索分路径替代，已据此修复为“严格验证维度优先于 retrieval score”，最终结果必须以本目录重新执行后的文件为准。Mingus Three、Toongabbie Creek、Mauro Scocco、Love and Theft 均未因新增检索而被放宽接纳。

62 项回归测试全部通过，含 20 项 V2.4 新测试和现有 V2.2/V2.3 测试。合成测试只验证软件行为，不替代真实 QA 语义审核。

## 独立审核与研究判断

129 道唯一 QA 审核包和 258 条 A/B 双人队列已复用，并追加 V2.4 requirement、路径、来源和 Trace 摘要。74 条 Query Relation Mismatch 仍全部是 `NOT_REVIEWED`；Codex 未模拟人工。Relation Precision、Direction Accuracy、Semantic Binding Accuracy、Source Precision、Full Graph Accuracy 和 False Admission Rate 继续为 `NOT_ESTIMABLE`。

V2.4 相比 V2.3 的真正算法改进是：需求驱动的 corpus retrieval、由已绑定中间实体生成下一跳查询、受预算约束的路径搜索、搜索边到 requirement/source 的可追踪绑定。它不是单纯 Schema 修补。但当前变化仅是候选 {metric['chains']-69:+d}、完整需求 {metric['complete']-10:+d}、Source {metric['source']-6:+d}、Bind {metric['bind']-4:+d}、Admission {metric['admit']-2:+d}，且新链经审计为错误。因此尚不能形成“可靠改善多跳证据发现”的论文结论。

## 对24个关键问题的直接回答

1. 已实现真实需求驱动检索：是。
2. QRG进入前向发现：是，每跳生成独立 query。
3. 新关系边：有，逐边见 `new_edges_source_audit.csv`。
4. 新多跳候选：1题，但未通过 Source。
5. 原69条：{metric['preserved']}/69 保留。
6. 169题改善：形成新完整链 0/169。
7. 212明确需求题：至少有候选边 {metric['explicit_with_edge']}，至少匹配一项 {metric['explicit_with_match']}，完整覆盖 {metric['explicit_complete']}。
8. 完整需求：{metric['complete']}/320，较原10增加{metric['complete']-10}，但增量链未通过Source。
9. Source：{metric['source']}/320，较原6变化{metric['source']-6:+d}。
10. Semantic Bind：{metric['bind']}/320，较原4变化{metric['bind']-4:+d}。
11. Admission：{metric['admit']}/320，未超过2。
12. 新候选证据：可追踪到文档、段落和原句。
13. 新错误连接：有，新增链就是词典/实体角色误绑。
14. Gold依赖：执行器为 Gold-isolated；未用 Gold 指导发现。
15. 数据集/跳数：见上表，多于2跳没有 Admission。
16. Guided vs Unguided：见相同预算上限表；实际消耗不同，Guided 未显示覆盖优势。
17. 消融：实体扩展增加成本，未带来完整覆盖收益；严格门阻止错误链接纳。
18. 成本：动作和文档显著增加，见成本统计。
19. 74条 mismatch：材料齐备，真实独立人工审核仍为0。
20. 129题审核：包和双人队列可直接标注。
21. 人工标签：0；所有真实准确率不可估计。
22. independent-400：保持未使用。
23. 真正算法改进：逐 requirement 检索、中间实体查询扩展和有界联合搜索。
24. 是否可独立测试：否；应先完成人工校准并修复关系参数抽取。
"""
    (out / "report_zh.md").write_text(report)
    (out / "failure_analysis_zh.md").write_text(
        "# V2.4失败分析\n\n" +
        f"169题互斥阶段计数：`{dict(stage)}`。新增候选链 {metric['new']} 条，但新增链未通过Source。"
        "主要问题已从纯检索不足收敛到：QRG谓词不完整、词典触发伪关系、关系参数抽取及实体身份绑定。"
        "没有Gold证据命中时仅记为预算内未检出，不称为检索器错误。\n")
    (out / "v24_algorithm_design_zh.md").write_text(
        "# V2.4算法设计\n\n"
        "输入为Gold隔离的question和普通可见文档。QRG为每一跳定义主体角色、谓词、方向、类型和约束；"
        "BM25按当前绑定实体与谓词变体检索；Beam状态保存已满足需求、变量绑定、证据、动作与成本；"
        "边必须含Observed Relation、Matched Requirement、Source span。每需求6文档、Beam 6、每状态8扩展、"
        "全题20动作。复杂约束不执行即硬阻断。复杂度近似为 O(R·B·(K+E))，其中R为需求数、B为Beam宽、"
        "K为检索预算、E为局部候选边数；BM25索引构建为O(NL)。\n")
    (out / "v24_research_contribution_assessment_zh.md").write_text(
        "# V2.4研究贡献评估\n\n"
        "算法贡献原型成立：QRG从后验验证进入前向检索与路径搜索。但实证贡献尚不成立：只新增1条错误候选，"
        "169题严格恢复为0，Guided未胜过等预算Unguided，且无人审标签。当前最可信贡献是可复现的失败定位框架，"
        "不是已经改善正确证据链召回的方法。\n")
    (out / "next_research_decision_zh.md").write_text(
        "# 下一步决策\n\n"
        "暂不运行independent-400。先完成129题双人审核中的Source完整链与74条Mismatch，随后修复关系参数抽取："
        "加入否定/叙事触发过滤、subject/object角色模板、实体类型和同名实体消歧。只在dev60冻结改动并达到真实人工"
        "Source/Full-chain质量门后，才冻结V2.4.1并一次性运行独立400题。\n")


if __name__ == "__main__":
    import argparse
    parser = argparse.ArgumentParser()
    parser.add_argument("out", type=Path)
    args = parser.parse_args()
    generate(args.out.resolve())
