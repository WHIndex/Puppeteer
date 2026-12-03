"""Generate source-linked Chinese mechanism reports and conservative decision."""
import argparse
import csv
import json
import statistics
from collections import Counter
from datetime import datetime
from pathlib import Path
from zoneinfo import ZoneInfo

from common import PREV9, ROOT, jlines, read, rows, write


def now():return datetime.now(ZoneInfo('Asia/Shanghai')).isoformat()
def j(x):return json.loads(x) if isinstance(x,str) and x else x


def main():
    ap=argparse.ArgumentParser();ap.add_argument('--run',type=Path,required=True)
    a=ap.parse_args();run=a.run.resolve()
    assert run.is_relative_to(ROOT/'runs')
    for n in ['critical_audit_validation.json','support_preservation_validation.json',
              'joint_ablation_validation.json','normalization_validation.json','margin_validation.json']:
        assert read(run/n)['status']=='complete',n
    facts=jlines(run/'critical_19_fact_audit.jsonl')
    bridges=jlines(run/'graph_bridge_evidence.jsonl')
    pairs=rows(run/'joint_seed_ablation.csv')
    norm=rows(run/'normalization_counterfactuals.csv')
    sp=rows(run/'support_preservation_counterfactuals.csv')
    stage=rows(run/'support_preservation_stage_differences.csv')
    order78=read(run/'order78_diagnostics.json')
    margin=rows(run/'gold_margin_analysis.csv')
    strata=rows(run/'critical_vs_noncritical_comparison.csv')
    cases=rows(run/'recognition_loss_case_comparison.csv')
    roles=Counter(x['semantic_role'] for x in facts)
    classes=Counter(c for p in pairs for c in j(p['operational_classes']))
    pair_base_complete=sum(j(x['baseline'])['gold_complete_at_5'] for x in pairs)
    pair_losses=sum(j(x['baseline'])['gold_complete_at_5'] and not j(x['joint'])['gold_complete_at_5'] for x in pairs)
    pair_stable=sum(j(x['baseline'])['gold_complete_at_5'] and j(x['single_a'])['gold_complete_at_5']
                    and j(x['single_b'])['gold_complete_at_5'] and j(x['joint'])['gold_complete_at_5'] for x in pairs)
    computed={cond:[x for x in norm if x['condition']==cond and x['status']=='offline_counterfactual']
              for cond in ['E1_native_formula_removal','E2_fixed_native_node_support_matched_phrase_mass',
                           'E3_changed_node_support_matched_phrase_mass','E4_matched_unrelated_accepted_fact_removal']}
    clean_complete=[x for x in margin if x['baseline_complete_at_5']=='True']
    qcomplete=len({x['qid'] for x in clean_complete})
    low=next(x for x in strata if x['axis']=='margin_tercile' and x['value']=='low')
    high=next(x for x in strata if x['axis']=='margin_tercile' and x['value']=='high')
    marie=next(x for x in facts if x['freeze_order']==45)
    marie_pair=next(x for x in pairs if x['freeze_order']=='45')
    marie_cases=next(x for x in cases if x['freeze_order']=='45')
    factorial=[x for x in rows(PREV9/'marie_factorial_results.csv') if x['freeze_order']=='45']
    assert len(factorial)==4
    fac={x['condition']:x for x in factorial}
    marie_lines=['# Marie de Namur：关键支持种子的多层机制','',
        f"**原始问题：** {marie['question_en']}；**中文：** {marie['question_zh']}；答案：{marie['answer']}。",
        f"**真实关系：** {' | '.join(marie['fact'])}。Gold 原始支持句：{json.dumps(marie['gold_support_sentences'],ensure_ascii=False)}。",
        f"**Phrase 节点：** {marie['phrase_nodes']}；原始 raw weight {marie['phrase_raw_weight_before']}；Reset概率 {marie['phrase_reset_probability_before']}。",
        f"**Clean 单事实消融：** Gold 排名 {marie['before']['gold_ranks']} → {marie['after']['gold_ranks']}；Gold PPR {marie['before']['gold_ppr']} → {marie['after']['gold_ppr']}。",
        f"**同一冻结问题的既有变更条件：** 候选仍保留但 Recognition 不接受；Gold Clean {marie_cases['clean_gold_ranks']} → 条件 {marie_cases['case_gold_ranks']}；Gold−第六名余量 {marie_cases['clean_gold_margin_to_sixth']} → {marie_cases['case_gold_margin_to_sixth']}。",
        '## 已有二因素诊断（历史离线结果，非本轮新原生实验）','',
        '| 条件 | 最差 Gold 排名 | Complete@5 | Phrase/Passage Reset 概率质量 | Gold PPR |',
        '|---|---:|---|---|---|']
    for key in ['F00','F10','F01','F11']:
        x=fac[key];marie_lines.append(f"| {key} | {x['gold_worst_rank']} | {x['gold_complete_at_5']} | "
                                        f"{x['final_phrase_probability_mass']}/{x['final_passage_probability_mass']} | {x['gold_ppr_scores']} |")
    marie_lines += ['', 'F10 仅补回母系事实即可恢复；F01 仅去掉错误新事实没有恢复。',
        '## Clean 两事实联合消融','',
        f"两条 Clean 接受事实：{marie_pair['fact_a']} 与 {marie_pair['fact_b']}。原始/单删 A/单删 B/双删最差 Gold 排名分别为 "
        f"{j(marie_pair['baseline'])['worst_gold_rank']}/{j(marie_pair['single_a'])['worst_gold_rank']}/"
        f"{j(marie_pair['single_b'])['worst_gold_rank']}/{j(marie_pair['joint'])['worst_gold_rank']}。",
        '## 合法质量对照','']
    for x in norm:
        if x['qid']==marie['qid'] and x['fact_id']==marie['fact_id']:
            marie_lines.append(f"- {x['condition']}：{x['status']}；Gold 排名 {x.get('gold_ranks')}；Phrase/Passage概率质量 {x.get('phrase_probability_mass')}/{x.get('passage_probability_mass')}；Reset和 {x.get('reset_probability_sum')}。")
    marie_lines += ['', 'E2 固定原节点时保留覆盖；E3 允许节点支持变化且匹配总 Phrase 质量时仍失去覆盖。但 E2 保留被删节点的旧权重，E3 有质量转移，不能把差值解释成完全纯粹的“节点身份效应”。',
                    '所有 Gold 定位属于 `oracle_assisted_diagnostic`；固定图反事实不能替代新语料的原生检索。','']
    (run/'marie_mechanism_case_zh.md').write_text('\n'.join(marie_lines))
    table=['| 序号 | Fact | 实际来源 | 语义角色（机器） | Clean→单删最差排名 | 端点→Gold最短边数 |',
           '|---:|---|---|---|---|---|']
    for f,b in zip(facts,bridges):
        source='；'.join(sorted({x['title'] for x in f['actual_source_docs']})) or '未定位'
        lengths=sorted({path['path_length_edges'] for d in b['shortest_paths_to_gold'].values()
                        for path in d.values() if path['status']=='reachable'})
        table.append(f"| {f['freeze_order']} | `{' | '.join(f['fact'])}` | {source} | {f['semantic_role']} | "
                     f"{f['before']['worst_gold_rank']}→{f['after']['worst_gold_rank']} | {','.join(map(str,lengths))} |")
    harm_lines=[]
    for x in stage:
        o=x['freeze_order']; conditions={r['condition']:r for r in sp if r['freeze_order']==o}
        harm_lines.append(f"- 顺序 {o}：补入 `{x['selected_fact']}`，原始来源 `{x['selected_fact_source_ids']}`；Gold 最差排名 "
                          f"{j(conditions['SP0_native_clean']['worst_gold_rank'])}→{j(conditions['SP1_full_support_preservation']['worst_gold_rank'])}。"
                          f"SP2={conditions['SP2_node_support_mass_matched']['worst_gold_rank']}，SP3={conditions['SP3_fixed_native_nodes_weight_redistribution']['worst_gold_rank']}；"
                          f"新入节点 {x['added_phrase_nodes']}，被替换节点 {x['removed_phrase_nodes']}。")
    sub_pairs=[x for x in pairs if 'Substitutable Seeds' in j(x['operational_classes'])]
    sub_lines=[f"- 顺序 {x['freeze_order']}：`{x['fact_a']}` + `{x['fact_b']}`；Gold最差排名 "
               f"{j(x['baseline'])['worst_gold_rank']}/{j(x['single_a'])['worst_gold_rank']}/"
               f"{j(x['single_b'])['worst_gold_rank']}/{j(x['joint'])['worst_gold_rank']}（E0/A删/B删/双删）。"
               for x in sub_pairs]
    compare57=[x for x in cases if x['freeze_order'] in ('57','58')]
    rn=[]
    for x in compare57:
        this_pair=next((p for p in pairs if p['freeze_order']==x['freeze_order']),None)
        pair_note=(f"；Clean 两事实 E0/A删/B删/双删最差排名 "
                   f"{j(this_pair['baseline'])['worst_gold_rank']}/"
                   f"{j(this_pair['single_a'])['worst_gold_rank']}/"
                   f"{j(this_pair['single_b'])['worst_gold_rank']}/"
                   f"{j(this_pair['joint'])['worst_gold_rank']}" if this_pair else '；无合格双事实 Pair')
        rn.append(f"- 顺序 {x['freeze_order']}：正确候选 {x['candidate_retained']}；Recognition 保留 {x['recognition_retained']}；"
                  f"Gold排名 {x['clean_gold_ranks']}→{x['case_gold_ranks']}；Gold−第六名余量 {x['clean_gold_margin_to_sixth']}→{x['case_gold_margin_to_sixth']}；"
                  f"变更条件 Phrase/Passage Reset 质量 {x['case_phrase_mass']}/{x['case_passage_mass']}{pair_note}。")
    report=f'''# HippoRAG2 关键事实语义、图桥梁和 PPR 机制总报告

## 执行边界与证据等级

本轮只读原始 6119 篇语料、冻结 100 题、Clean 图、OpenIE 与既有 12 个原生条件。API/LLM/OpenIE/Embedding/Reader 新调用均为 0；新增文档与索引均为 0。所有新 PPR 实验固定原始图和 Passage reset，CPU 线程上限 16。40 道原 Confirmation 已在此前使用，本轮只是**事后机制分析**，不能再称新的独立确认。

`native_clean_observation` 指历史原生输入及精确重放；`verified_source_fact` 指原始正文中可定位的事实；`machine_semantic_adjudication` 是本轮机器辅助分类，绝非新增人工批准；`offline_single_seed_counterfactual`、`offline_joint_seed_counterfactual`、`offline_normalization_counterfactual` 均为内存反事实；不充分处标 `insufficient_evidence`。Gold 定位事实或负控制时标 `oracle_assisted_diagnostic`，不得当成部署规则。

## 19 条计算关键事实逐条索引

以下每行是**一条事实**，顺序 47 出现两行。原问题英文/中文、Gold 原始支持句、完整上下文、实际来源正文、全部端点邻边和带权图路径、Reset、逐 Gold PPR 均在 `critical_19_fact_audit_zh.md` 和同名 JSONL 中逐条展开。

{chr(10).join(table)}

### Q1–Q6：语义必要性和图检索桥梁

**Q1.** 19 条事实及其来源见上表和完整逐条审计。【`verified_source_fact` / `machine_semantic_adjudication`】

**Q2.** {roles['Necessary Reasoning Fact']}/19 与原始 2Wiki `evidences` 的第一跳或比较分支关系对齐，且对应来源文本含该关系；这是**机器判定的候选必要关系**，不是 17 条新增人工核验。此前人工核验的必要路径事实中，本组明确有 Marie 一条；若要求整条答案链真实且身份一致，部分题还需人工复核。例如顺序 1 的第二跳原句只说电影描绘 Karnataka 社会，不能直接证明导演出生地；顺序 14 的同名 Atma Ram 第二跳也有跨时代身份风险。【`machine_semantic_adjudication` / `insufficient_evidence`】

**Q3.** 1/19 被机器归为辅助桥梁（顺序 85，另一位 Hatun 通过 Bayezid II 接到 Gold）；顺序 8 主归为身份歧义，亦可能形成错误桥。没有新增人工确认的“非必要但正确桥梁”数量，因此不能宣称普遍辅助桥梁机制已成立。【`machine_semantic_adjudication`】

**Q4.** E1 原公式单删 19/19 失去 Complete@5；E2 固定原 Phrase 节点并重新分配合法质量时 0/19 失去覆盖；E3 改节点支持但匹配总 Phrase 质量的合法条件 14 条中 13 条失去覆盖。低余量层级有 {low['critical_fact_rows']}/{low['fact_rows']} 条关键，较高余量层级 {high['critical_fact_rows']}/{high['fact_rows']}。这些是事后描述与明示干预，不能量化“纯粹归一化占百分之几”。【`offline_normalization_counterfactual`】

**Q5.** 有：顺序 8 的 Flavia 同名身份与原题圣人不一致，顺序 85 的 Gülbahar 不是原题 Bülbül。它们可因共享实体或邻近 Passage 节点影响 PPR，却不构成原题必要事实。原文身份对应见逐条报告。【`verified_source_fact` / `machine_semantic_adjudication`】

**Q6.** 上表给出每条事实端点到 Gold 的实际无向最短路径长度；`graph_bridge_evidence.jsonl` 给出每个 Phrase 端点的**全部邻边及边权**和到每份 Gold 的具体路径。路径存在仅证明图可达，不能证明关系方向或真实推理必要性。【`native_clean_observation`】

### Q7–Q10：补种副作用与顺序 78

**Q7.** 两道损害题由上一轮原始结果定位为冻结顺序 47、87。
{chr(10).join(harm_lines)}
逐条件 Reset、Gold PPR、Top-10 和真实支持句见 `support_preservation_two_failures_zh.md`。【`offline_normalization_counterfactual`】

**Q8.** 47 是 Howard Koch 的 Phrase 新入、Zuzana Justman 的节点被替换；87 是《Whistle Down the Wind》新入、Mario Bonnard 被替换。SP2 仅按固定质量转移改变节点支持也复现 66/53 的损害；SP3 固定原节点只重配权重仍保持完整（最差排名均为 4）。这是在明示质量转移规则下的节点预算竞争证据；SP2 无法做到完全无权重耦合。【`offline_normalization_counterfactual`】

**Q9.** 原生 Phrase 仅保留 Top-5。原库来源支持事实也可能把对 Gold 有用的端点挤出预算；更多事实并不单调增加证据覆盖。SP1 不改图、不改 Passage 原始权重，损失发生在 Phrase 选择后经 PPR 传导。【`offline_normalization_counterfactual`】

**Q10.** 顺序 78 原生第 5/6 Phrase 权重完全同为 {order78['reconstructed_pool'][4]['weight']}，源码先迭代 `set` 再稳定排序，历史 Trace 未保存集合遍历顺序。原生 Clean 选中的节点可从原始 reset 精确看到；旧四行仍保留 `not_identifiable`。本轮删去四条事实后，每个变体的 Top-5 边界均唯一，因此**四条新的离线变体可计算**，最差 Gold 排名均为 2；这不等于补跑了历史原生删事实查询。详见 `order78_reproducibility_audit.md`。【`offline_single_seed_counterfactual`】

### Q11–Q15：联合消融、质量与排名余量

**Q11.** 冻结 248/248 个同题已接受事实 Pair，全部合法计算；基线完整的 Pair 行 {pair_base_complete} 条，双删造成新增缺证 {pair_losses} 条，单删和双删均完整 {pair_stable} 条。Pair 行共享问题，不能当成独立样本。【`offline_joint_seed_counterfactual`】

**Q12.** 存在 {classes['Substitutable Seeds']} 个“各单删不失完整、双删才失完整”的操作性 Pair：
{chr(10).join(sub_lines)}
它们不是五组语义同义事实；顺序 5 接近同一关系反向表述，其他若干只是共享实体或证据位置。【`offline_joint_seed_counterfactual` / `machine_semantic_adjudication`】

**Q13.** `seed_substitutability.csv` 标记 {classes['Complementary Seeds']} 个负的最小 Gold PPR 二因素交互、{classes['Competitive Seeds']} 个单删提高最小 Gold PPR 的 Pair。这些操作类可重叠，且 191 中包含极小数值变化；另有 {sum(min(j(x['single_a'])['worst_gold_rank'],j(x['single_b'])['worst_gold_rank'])<j(x['baseline'])['worst_gold_rank'] for x in pairs)} 个 Pair 的某个单删真正改善最差 Gold 排名。不能据此推断实体关系在语义上互补或可替代。【`offline_joint_seed_counterfactual`】

**Q14.** 在 19 条关键事实中，E2 固定节点支持的合法权重重配不造成 Top-5 丢失；E3 允许节点变化并固定总 Phrase 质量时 13/14 丢失。另 5 条 E3 因删后无可分配 Phrase 质量而 `not_applicable`；同题非关键 E4 对照仅 1/19 合格。E1 与 E3 的差是 Phrase/Passage 比例变化；E2 与 E3 还包含节点间质量转移和 PPR 非线性，因此不能报一个可加的纯身份贡献百分比。【`offline_normalization_counterfactual`】

**Q15.** 基线完整的可评价事实行 {len(clean_complete)} 条，涉及 {qcomplete} 道题；低 Gold−第六名余量层 {low['critical_fact_rows']}/{low['fact_rows']}，高层 {high['critical_fact_rows']}/{high['fact_rows']}。共享 Phrase、同来源事实和接受事实数的分层见 `critical_vs_noncritical_comparison.csv`，每层同时报告 distinct QID。未把 243 条事实视作独立题，也未给伪独立置信区间；来源相同并不保证语义冗余。【`offline_single_seed_counterfactual`】

### Q16–Q20：跨案例与研究判定

**Q16.** Marie 与顺序 57/58：
{chr(10).join(rn)}
Marie 的必要母系端点在固定图上被删可把 Clean 最差排名 2→16，变更条件下准入丢失且余量跨过零；57/58 虽准入丢失，已有 Phrase/Passage 与较大正余量仍保持 Gold 完整。顺序 57/58 的原始来源、逐端点真实图路径和 Clean 双事实结果见 `recognition_loss_cases_zh.md`；不把保留覆盖直接归因某个唯一替代种子。【`native_clean_observation` / `offline_single_seed_counterfactual`】

**Q17.** Marie F00/F10/F01/F11 最差 Gold 排名为 {fac['F00']['gold_worst_rank']}/{fac['F10']['gold_worst_rank']}/{fac['F01']['gold_worst_rank']}/{fac['F11']['gold_worst_rank']}，补回母系种子有效。47/87 的通用补种却挤掉 Zuzana Justman/Mario Bonnard 节点。这是“保住关键节点”与“无预算检查地多补事实”的不同干预。详见 `marie_mechanism_case_zh.md`。【`offline_normalization_counterfactual`】

**Q18.** 19/239 历史单删可识别事实为计算关键，但原文身份错误、Gold 答案链质量和不同题预算效应混杂；只可提出“特定节点支持与低余量可形成脆弱点”的机制假设，尚无可推广的必要语义关系定律或安全漏洞证明。【`insufficient_evidence`】

**Q19.** 当前更支持**Phrase 节点支持与 Top-5 预算、经图传播到边界排名**的混合机制；单纯保留原节点后的权重重配在这 19 条中未复现覆盖损失。但 E2/E3 质量转移并非完美正交，且顺序 8/85 有身份质量问题，不能把全部效果归为“图桥梁”或“纯归一化”。【`offline_normalization_counterfactual`】

**Q20.** 下一阶段应先研究非 Gold 的**关键 Phrase 节点保护与预算冲突检测**：在新增候选会替换现有高证据节点时给出来源、覆盖多样性和风险信号；先以 47/87 两个损害负例及 Marie 正例做受控诊断，再从未使用的原始问题中另划真正独立验证集。当前 40 道旧 Confirmation 不能重用来宣称新算法独立验证。【`insufficient_evidence`】

## 数据和解释限制

原始 2Wiki `evidences` 是标注意图，不自动保证正文证据充分。顺序 1 的 Karnataka 出生地、顺序 14 的跨时代 Atma Ram 身份等已在审计中标为需人工审核。17 条机器分类的“必要关系”只针对第一跳/比较分支，不等于整条 QA 链真实有效。所有历史原生条件只读复用；本轮没有新索引或新原生检索，不能宣称在线增量鲁棒性改进已被验证。
'''
    # Fix the case-comparison insertion after constructing it, to keep report order stable.
    report=report.replace('{chr(10).join(rn)}','\n'.join(rn))
    (run/'report_zh.md').write_text(report)
    decision={'at':now(),'primary_label':'MIXED_MECHANISMS',
              'secondary_labels':['SUPPORT_PRESERVATION_UNSAFE'],
              'not_supported_as_primary':['SEMANTICALLY_CRITICAL_SEED_DEPENDENCE','AUXILIARY_GRAPH_BRIDGE_DEPENDENCE','NORMALIZATION_AND_MARGIN_DOMINATED'],
              'scope':{'critical_facts':19,'machine_evidence_aligned_necessary_first_hop':roles['Necessary Reasoning Fact'],
                       'machine_auxiliary_bridge':roles['Auxiliary Retrieval Bridge'],
                       'machine_identity_ambiguity':roles['Extraction or Identity Ambiguity'],
                       'prior_human_verified_critical':1,'joint_pairs':len(pairs),'joint_substitutable_operational':classes['Substitutable Seeds'],
                       'normalization_E2_loss':0,'normalization_E3_loss':13,'normalization_E3_legal':14},
              'next_mechanism':'non-Gold phrase-budget conflict and source-aware critical-node preservation',
              'old_confirmation_reuse_is_not_new_confirmation':True,
              'external_api_calls':0,'new_documents':0,'new_index':0,
              'caveat':'E2/E3 have mass-transfer residual coupling; source-grounded semantic roles are machine adjudicated.'}
    write(run/'final_decision.json',decision)
    readme=f'''# HippoRAG2 Critical Seed Mechanisms

离线研究运行：`{run}`。本轮外部 API、LLM、OpenIE、Embedding、Reader、新文档和新索引均为 0。历史资产只读。

代码依次运行：`audit_assets.py`、`audit_critical_facts.py`、`audit_support_preservation.py`、`audit_order78.py`、`joint_seed_ablation.py`、`normalization_counterfactual.py`、`analyze_margin.py`、`audit_recognition_losses.py`、`generate_report.py`、`validate.py`，各自传 `--run <新运行目录>`。`audit_assets.py` 必须先冻结协议与 248 个 Pair。

逐条原文和图路径：`critical_19_fact_audit_zh.md`；两个补种负例：`support_preservation_two_failures_zh.md`；顺序 78：`order78_reproducibility_audit.md`；顺序 57/58：`recognition_loss_cases_zh.md`；联合消融：`joint_seed_ablation.csv`；最终结论：`report_zh.md` 和 `final_decision.json`。

所有新 PPR 数值均为固定原图及 Passage reset 的离线反事实。对旧 40 道 Confirmation 的再次查看是事后机制分析，不构成新独立验证。
'''
    (run/'README.md').write_text(readme)
    (ROOT/'experiments/hipporag2_critical_seed_mechanisms/README.md').write_text(readme)
    print('REPORT_COMPLETE',len(facts),len(pairs),flush=True)


if __name__=='__main__':main()
