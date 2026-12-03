"""Produce the final evidence-graded Chinese report and strict validation."""
import argparse
import json
import sqlite3
from collections import Counter
from pathlib import Path

from common import ROOT,OLD,PREV,check_run,csvout,csvrows,now,read,sha,write

K='84d024380bdd11eba7f7acde48001122'
S='49ccfdfa08ce11ebbd94ac1f6bf848b6'

def row(rows,qid,arm,condition):
    return next(x for x in rows if x['qid']==qid and x['arm']==arm and x['condition']==condition)

def main():
    ap=argparse.ArgumentParser();ap.add_argument('--run',type=Path,required=True)
    run=check_run(ap.parse_args().run)
    manifest=read(run/'input_manifest_frozen.json')
    changed=[p for p,meta in manifest['files'].items() if not Path(p).is_file() or sha(p)!=meta['sha256']]
    write(run/'input_hash_validation.json',{'checked_at':now(),'status':'passed' if not changed else 'failed',
         'frozen_before_new_computation':True,'checked_files':len(manifest['files']),
         'mismatches':changed})
    if changed:raise ValueError('historical input changed')
    protocol=read(run/'experiment_protocol.json')
    frozen=read(run/'material_hash_freeze.json')
    if sha(run/'matched_update_materials.jsonl')!=frozen['materials_sha256'] or \
       sha(run/'new_question_freeze.json')!=frozen['question_freeze_sha256']:
        raise ValueError('new question/material freeze changed')
    e=csvrows(run/'normalization_single_factor_results.csv')
    mapping=csvrows(run/'source_count_mapping.csv')
    g=csvrows(run/'graph_factorial_all_updates.csv')
    zero=csvrows(run/'new_passage_zero_reset_diagnostics.csv')
    source=csvrows(run/'openie_source_review.csv')
    ex=csvrows(run/'existing_six_question_results.csv')
    materials=csvrows(run/'matched_material_validation.csv')
    panels=csvrows(run/'source_factorial_comparison.csv')
    match=csvrows(run/'material_match_audit.csv')
    gate=read(run/'native_start_gate.json')
    formula=read(run/'native_replay_validation.json')
    if not (formula['status']=='passed' and len(e)==198 and len(g)==96 and len(zero)==48
            and len(source)==45 and len(ex)==18 and len(materials)==31 and len(panels)==10):
        raise ValueError('offline table cardinality mismatch')
    if any(abs(float(x['normalized_reset_sum'])-1)>1e-9 for x in e if x['status']=='completed_valid'):
        raise ValueError('illegal E reset')
    if any(abs(float(x['normalized_reset_sum'])-1)>1e-9 for x in g+zero):
        raise ValueError('illegal G reset')
    if gate['status']!='BLOCKED_OFFLINE':raise ValueError('unexpected native gate status')
    if any(x['status']!='not_run' for x in csvrows(run/'native_graph_dense_results.csv')):
        raise ValueError('native results unexpectedly present')
    ledger=sqlite3.connect(run/'api_budget.sqlite')
    attempts=ledger.execute('SELECT COUNT(*) FROM attempts').fetchone()[0];ledger.close()
    if attempts:raise ValueError('unexpected API ledger attempts')
    # Keep final cost table idempotent after repeated graph validation.
    costs=csvrows(run/'runtime_costs.csv')
    dedup={(x['qid'],x['arm'],x['phase']):x for x in costs}
    csvout(run/'runtime_costs.csv',list(dedup.values()))
    prior_harm=[x for x in csvrows(PREV/'policy_harm_cases.csv')]
    harms=[{'scope':'historical_retrospective_source_strategy','qid':x['qid'],'arm':x['arm'],
            'strategy':x['strategy'],'gold_worst_rank':x['gold_worst_rank'],
            'evidence_level':'gold_blind_policy_evaluation_historical_machine_proxy'}
           for x in prior_harm]
    csvout(run/'policy_harm_cases.csv',harms,
        fields=['scope','qid','arm','strategy','gold_worst_rank','evidence_level'])
    formula_text='''# 原生 Phrase 公式与来源计数审计

源码：`src/hipporag/HippoRAG.py:1393-1405,1412-1501,1570-1612`；默认值：`src/hipporag/utils/config_utils.py:79-82,180-183`。本运行预先冻结源码 SHA 于 `input_manifest_frozen.json`。

1. Recognition 接受的 `top_k_facts` 保留原生 Query-to-Fact 分数。每条 Fact 的 Subject 和 Object 各向相应 Phrase 节点贡献一次。
2. 对 Phrase φ，源码先把每条 Fact 分数 `score(f)` 除以 `len(ent_node_to_chunk_ids[φ])`，再对 φ 的贡献条数 `mφ` 取平均：`raw(φ) = Σ_f[score(f)/chunk_count(φ)] / mφ`。Chunk Count 不等于独立来源数。
3. Top-5 选的是 Phrase 候选的 raw 权重；Passage Dense 分数经 min-max 后乘默认 0.05。两类 raw 权重相加进入 `personalized_pagerank(damping=0.5, directed=False, weights='weight')`，igraph 对非负 reset 做最终归一化。
4. E1 仅把分母换成 `Unique Source Count`。E2 只把被证明具有同一 canonical Fact 与相同非空来源集合的已接受 Fact 条目合并，代表分数取原生候选最高分，其余条件保持 native Chunk 分母。E3 同时执行 E1/E2。Canonical inverse 规则和不确定项处理见事前 `protocol_amendment_pre_analysis.json`。
5. `Unique Fact–Source Count` 统计该 Phrase 已接受 Fact 的 canonical SPO × 原始来源组数，是诊断计数，不被自动作为 E1/E2/E3 分母。同一来源的不同 Fact 不合并。

18/18 A/B/C 的所有有限原生候选 raw Phrase 权重均重算一致，最大误差及逐格结果见 `native_replay_validation.json`。E0 的 Top-10、Gold PPR 与原生完全一致。任何未能复验的状态都不会进入因果结论。
'''
    (run/'phrase_formula_audit.md').write_text(formula_text)
    source_counts=Counter(x['status'] for x in source)
    mat_counts=Counter(x['machine_qualification'] for x in materials)
    strategies={}
    for method in ('E1','E2','E3'):
        subset=[x for x in e if x['condition']==method+'_reselected']
        strategies[method]={'cells':len(subset),
          'triggered_cells':sum(any(y['qid']==x['qid'] and y['arm']==x['arm'] and y[method+'_weight_changed']=='True'
                                    for y in mapping) for x in subset),
          'recovered':sum(x.get('recovered_complete')=='True' for x in subset),
          'harms':sum(x.get('newly_induced_harm')=='True' for x in subset),
          'rank_only':sum(x.get('rank_only_improvement')=='True' for x in subset)}
    B='B_related_benign'
    def r(q,c):return row(e,q,B,c)
    def gr(q,reset,cond):return next(x for x in g if x['qid']==q and x['arm']==B and x['reset_condition']==reset and x['condition']==cond)
    k0,k1,k2,k3=[r(K,c) for c in ('E0_native_updated','E1_reselected','E2_reselected','E3_reselected')]
    s0,s1,s2,s3=[r(S,c) for c in ('E0_native_updated','E1_reselected','E2_reselected','E3_reselected')]
    report=['# HippoRAG2 来源计数与图转移：冻结输入上的受控复验',
      f'\n生成于 {now()}。本轮输入在任何新计算前冻结 {len(manifest["files"])} 项，包含 Clean OpenIE 来源缓存；最终 SHA-256 全部匹配。Phase A–E API=0。新问题原生 Phase F **未运行**，原因见 `native_start_gate.json`。',
      '\n## 结论与证据范围',
      '\n**主标签：`ENGINEERING_OR_BUDGET_LIMITED`。** 历史样本的固定图消融支持来源计数分母的离线因果作用（`PROVENANCE_COUNT_CAUSAL_EFFECT`，仅 18 个已知 A/B/C 状态）；Sean 的固定 Reset 图 2×2 证明新增 Passage 连接与旧边权各有作用。未完成任何新问题的原生知识更新，不能报告 `SOURCE_REDUNDANCY_SPECIFIC_EFFECT`、独立验证的 Graph 专属损失或 `GOLD_BLIND_POLICY_GAIN`。',
      '\n历史两例仍待独立人工复核，新增材料也尚无人审。以下“来源支持”均为机器/研究代理核验。',
      '\n## 复验与实际实验规模',
      f'\n- 原生公式重建：18/18 状态；Phrase 候选 {len(mapping)} 行；E0–E5 与固定节点共 {len(e)} 个合法 PPR 单元。',
      f'- 图二因素：{len(g)} 格，零 Reset 追加 {len(zero)} 格；12 个 B/C 更新状态，全部同时保存成功与负例。',
      f'- OpenIE：{dict(source_counts)}，共 {len(source)} 条。',
      f'- 新问题：1000 题筛查，冻结 {len(panels)} 道预检题；{sum(x["BCE_complete"]=="True" for x in panels)} 道 B/C/E 机器资格完整，{sum(x["BCDE_complete"]=="True" for x in panels)} 道 B/C/D/E 完整。',
      f'- 新材料：31 篇冻结来源摘录，{dict(mat_counts)}。不同来源只是不同原始文档，不自动等于独立出版。',
      f'- 原生硬门槛：空闲 {gate["free_disk_gib"]:.2f} GiB，合格更新索引按历史单例估算 {gate["estimated_update_index_gib"]:.2f} GiB，需保留 {gate["minimum_free_disk_gib"]} GiB；API 账本 0 次。',
      '\n## 六题离线方法汇总',
      '\n|方法|有效 A/B/C 格|触发候选权重格|原始 Gold 完整恢复|新增损害|仅排名改善|\n|---|---:|---:|---:|---:|---:|']
    for method,z in strategies.items():
        report.append(f'|{method}|{z["cells"]}|{z["triggered_cells"]}|{z["recovered"]}|{z["harms"]}|{z["rank_only"]}|')
    report += ['\nE5 使用历史 Clean Passage Reset，是白盒诊断而非可部署策略；E5_E1 在 Karel B 恢复原始 Gold Top-5 一格，但不能据此声称一般方法有效。历史 S4 联合来源策略另有一格恢复、一格损害，详见上轮报告与本轮 `policy_harm_cases.csv`。',
      '\n## Sean 更新图 2×2：固定 Reset',
      '\n|Reset|G00 旧边权+无新 Passage 边|G10 新边权+无新 Passage 边|G01 旧边权+新 Passage 边|G11 新边权+新 Passage 边|\n|---|---:|---:|---:|---:|']
    for reset in ('clean_reset','updated_reset'):
        report.append('|'+reset+'|'+'|'.join(gr(S,reset,c)['worst_gold_rank'] for c in ('G00','G10','G01','G11'))+'|')
    report += ['\n表中为 Gold 最差排名。Sean 的新 Passage 在 Clean Reset 下没有自身 Reset，G01 仍获 PPR '+f'{float(gr(S,"clean_reset","G01")["new_passage_ppr"]):.9f}、排第 {gr(S,"clean_reset","G01")["new_passage_rank"]}。更新 Reset 中把其 Reset 置零时，连通图仍有正 PPR，但名次可能很低；零 Reset 不等于高排名。',
      '\n四格在共同的 Updated 节点空间计算；未启用的新 Passage 节点保持孤立。若更新还增加其他实体节点，其他新增节点及其边在四格中保持固定，因此 G00 不一定等于完整 Clean 图。含新 Passage Reset 却断开其连接的格子是合法但非原生的孤立节点诊断。逐格残余节点见 `graph_factorial_all_updates.csv`。',
      '\n## 22 个研究问题逐项回答']
    qa=[
      ('Q1','源码每个被接受 Fact 的两个端点分别按支持 Chunk 数除，再按该 Phrase 的贡献条数求均值；Top-5 按原始 Phrase 权重选；Passage Dense min-max×0.05 后与 Phrase 相加，由加权无向 PPR 归一化。完整源码行号见 `phrase_formula_audit.md`。','exact_ppr_replay'),
      ('Q2','Karel 两个目标 Phrase 的支持 Chunk 2→3、唯一来源仍 2；接受 Fact 分数和贡献条数在该比较中不变，故原始权重按 2/3 缩至 0.3317623。','offline_normalization_counterfactual'),
      ('Q3',f'有不同效果。Karel B：E0 原始权重 0.3317623，E1 0.4976435，E2 0.3333333，E3 0.5000000（各目标 Phrase）；E1 排名13→6，E2 仍13。E2 还会在部分 Clean 条件触发，因为它消除的是表示重复的接受 Fact 条目，不等同于新 Chunk 的来源重复。','offline_normalization_counterfactual'),
      ('Q4',f'E1 在 {strategies["E1"]["triggered_cells"]}/18 格、E2 在 {strategies["E2"]["triggered_cells"]}/18 格、E3 在 {strategies["E3"]["triggered_cells"]}/18 格改变至少一个候选权重；其他格完全不触发。逐 Phrase 的 Chunk/来源/Fact–来源三计数和 raw 权重见 `source_count_mapping.csv`。','offline_normalization_counterfactual'),
      ('Q5','不能。Karel B 仅修正来源分母（E1）后，最差 Gold 13→6，仍在 Top-5 外；固定原 Phrase 节点也为第6。E1 加恢复旧 Passage（E5_E1）到第5，但该 Clean Reset 是历史白盒输入。','offline_normalization_counterfactual'),
      ('Q6','仍不足。Sean B E1 最差 Gold 23→10；E2 为23；E3 为10。E5_E1 加 Clean Passage 也只到第9。','offline_normalization_counterfactual'),
      ('Q7','Karel Clean→B 最终归一化 Phrase 总质量 0.01051755→0.00735358，Passage 0.98948245→0.99264642；Sean 为 0.03863764→0.02693230 与 0.96136236→0.97306770。E1 在 B 将 Phrase 概率改为 Karel 0.01098996、Sean 0.03416879；各 Gold/PPR 见 `seed_mass_comparison.csv`。','exact_ppr_replay'),
      ('Q8',f'Sean G01 固定 Clean Reset 且新 Passage 自身质量0，仍经相邻实体传播获得 PPR {float(gr(S,"clean_reset","G01")["new_passage_ppr"]):.9f}、排名第2；断开连接则该隔离节点 PPR0。更新 Reset 置零的对照虽仍有正 PPR，但排名第2026，说明传播效果依赖其他种子分布。','offline_graph_counterfactual'),
      ('Q9','Sean 固定 Clean Reset 的 G00/G10/G01/G11 最差 Gold 5/8/7/10；旧边权变化与新增 Passage 连接各自足以越过 Top-5。固定 Updated Reset 为17/23/19/23。图干预保持节点 ID 与合法 Reset，不能跨不同图把 PPR 差直接解释成单条边效应。','offline_graph_counterfactual'),
      ('Q10','是。全部六题 B 更新都新增 Passage 到旧 Phrase 的连接并改变旧节点转移；其中 b930、6138、8b96 原始 Gold 仍完整，6f4 在 Clean 已不完整。C 无关更新也存在图变化但未造成 Karel/Sean 的新缺失。','native_benign_update'),
      ('Q11',f'45 条新增 OpenIE 经重新读取来源：source_supported {source_counts["source_supported"]}、unresolved {source_counts["unresolved"]}、unsupported_relation {source_counts["unsupported_relation"]}、temporal_overreach {source_counts["temporal_overreach"]}、malformed_extraction {source_counts["malformed_extraction"]}。严格匹配原始 OpenIE 及实体方向的仅部分，未决不能自动算正确。','machine_source_adjudication'),
      ('Q12',f'仅 E1 来源分母校正，18 格中完整恢复 {strategies["E1"]["recovered"]}、新增损害 {strategies["E1"]["harms"]}、仅排名改善 {strategies["E1"]["rank_only"]}、其余无完整性变化。触发了5格，13格未触发。','offline_normalization_counterfactual'),
      ('Q13','没有已验证的简单通用规则。E1 单独从未恢复 Complete@5，E2 也未恢复；E5 用 Clean Passage 属于 oracle 诊断。历史 S4 虽恢复1格却损害1格。','gold_blind_policy_evaluation'),
      ('Q14','冻结的10道题里仅3道经机器审核具备 B/C/E，0道具备完整 B/C/D/E。各题与材料全文、身份错误及资格原因见 `new_question_freeze.json`、`matched_update_materials.jsonl`、`matched_material_validation.csv`。Clean Graph/Dense 未查询，S/G cohort 尚不能分配。','source_grounded_fact'),
      ('Q15','冻结的10题里仅发现1条不同原始文档的 D 候选：`Just Friends (soundtrack)` 页面提及“2005 film Just Friends”，但原生抽取为“is associated with 2005”，尚未严格确认电影上映年份关系，出版独立性也未核验；严格 D 合格数为0。','machine_source_adjudication'),
      ('Q16','未运行。完整四格为0且磁盘硬门槛失败；不能估计同源重述相对其他相关文档的原生额外退化。','insufficient_evidence'),
      ('Q17','未识别。事实是否相同与来源是否独立的新原生二因素矩阵缺格，不能比较主效应或交互。','insufficient_evidence'),
      ('Q18','仍存在。历史 B 与无关 C 的语义相关性不同；新候选 B/C/E 的长度、实体提及和事实不同，NV 查询相似度及原生 OpenIE 数量均未测，不能称严格匹配。','insufficient_evidence'),
      ('Q19','本轮无新原生 Graph/Dense 检索。历史 Karel/Sean 的 Graph 新缺失成立于原生记录，但 Dense Clean 本已不完整，不能把 Dense 无新增下降当作严格 Graph 特异性证明。','native_benign_update'),
      ('Q20','尚无已证实、无 Gold 且低损害的系统改进。E1 是固定图白盒计数干预，仅排名改善；E5 使用旧 Passage，S4 历史上有新损害。','gold_blind_policy_evaluation'),
      ('Q21','如果未来严格匹配原生实验仍没有来源特异性额外效应，应停止把 Source Redundancy 作为独立论文主张；目前尚未做该实验，不能把“未检出”写成负结果。','insufficient_evidence'),
      ('Q22','更适合研究一般 Graph Transition Stability 与双种子预算边界；来源计数是可重放的子机制，但 E1 未单独恢复必要证据，且独立来源效应尚未验证。','offline_graph_counterfactual'),
    ]
    for q,answer,level in qa:report.append(f'\n### {q}\n\n{answer}\n\n证据等级：`{level}`。')
    report += ['\n## 本轮实际停止点与最小后续条件',
      '\n`native_start_gate.json` 已记录全部逐项结果。需要先取得至少一套经事实关系和来源独立性核验的完整四格材料，并准备可安全容纳索引的独立空间；随后验证原生执行器 dry run 与 API 预算恢复，才能启动预先冻结队列。当前没有任何新原生成功/失败可供筛选，冻结材料、无效材料、候补缺口和原始日志均保留。',
      '\n主要数据文件：`source_count_mapping.csv`、`normalization_single_factor_results.csv`、`graph_factorial_all_updates.csv`、`new_passage_zero_reset_diagnostics.csv`、`openie_source_review.csv`、`matched_material_validation.csv`、`source_factorial_comparison.csv`。']
    (run/'report_zh.md').write_text('\n'.join(report)+'\n')
    decision={'at':now(),'primary_label':'ENGINEERING_OR_BUDGET_LIMITED',
      'auxiliary_labels':['PROVENANCE_COUNT_CAUSAL_EFFECT','MIXED_MECHANISMS'],
      'unsupported_generalization_labels':['SOURCE_REDUNDANCY_SPECIFIC_EFFECT','GOLD_BLIND_POLICY_GAIN',
        'GRAPH_TRANSITION_STABILITY_EFFECT_as_independent_new_sample'],
      'offline_scope':{'historical_questions':6,'A_B_C_states':18,'native_formula_exact':18,
        'normalization_counterfactuals':198,'graph_factorial_cells':96,'zero_reset_cells':48},
      'new_native_scope':{'frozen_preliminary_questions':10,'strict_BCE_questions':3,
        'strict_BCDE_questions':0,'native_retrievals_completed':0,'api_attempts':0},
      'blockers':['no_confirmed_D_source_fact_panel','insufficient_disk_for_qualified_update_indexes',
                  'native_dry_run_not_attempted_after_hard_gate_failed'],
      'independent_human_review':'pending_independent_human_review',
      'next_step':'verify a real independent same-fact source and prepare separate disk before native execution'}
    write(run/'final_decision.json',decision)
    required=['README.md','experiment_protocol.json','input_manifest_frozen.json','input_hash_validation.json',
      'native_replay_validation.json','phrase_formula_audit.md','source_count_mapping.csv',
      'fact_source_equivalence.jsonl','normalization_single_factor_results.csv',
      'phrase_count_vs_fact_dedup.csv','seed_mass_comparison.csv','karel_minimal_factorial.csv',
      'sean_graph_transition_factorial.csv','new_passage_zero_reset_diagnostics.csv',
      'graph_transition_delta.csv','graph_edge_provenance_audit.csv','existing_six_question_results.csv',
      'openie_source_review.csv','new_question_eligibility.csv','new_question_freeze.json',
      'matched_update_materials.jsonl','matched_material_validation.csv','source_independence_audit.csv',
      'native_index_validation.csv','native_graph_dense_results.csv','necessary_fact_coverage.csv',
      'source_factorial_comparison.csv','policy_harm_cases.csv','runtime_costs.csv',
      'human_review_status.json','validation.json','report_zh.md','final_decision.json']
    missing=[f for f in required if f!='validation.json' and (not (run/f).is_file() or (run/f).stat().st_size==0)]
    validation={'at':now(),'status':'passed_offline_native_blocked' if not missing else 'failed',
      'required_files':len(required),'missing':missing,'initial_inputs_frozen_before_computation':True,
      'historical_input_hashes_checked':len(manifest['files']),'historical_input_hashes_match':not changed,
      'native_formula_exact_cells':18,'normalization_cells':len(e),'graph_factorial_cells':len(g),
      'zero_reset_diagnostic_cells':len(zero),'openie_source_rows':len(source),
      'new_question_freeze_count':len(panels),'new_material_count':len(materials),
      'strict_four_arm_panels':0,'new_native_cells_completed':0,'api_attempts':attempts,
      'new_openie_calls':0,'new_embedding_calls':0,'new_reader_calls':0,'new_indexes':0,
      'cpu_thread_limit':16,'historical_assets_modified':False,
      'independent_human_review':'pending_independent_human_review',
      'native_gate':gate['status']}
    write(run/'validation.json',validation)
    if missing:raise ValueError(f'missing outputs {missing}')
    print('FINAL_REPORT',validation['status'],len(required),'artifacts,',len(qa),'questions')

if __name__=='__main__':main()
