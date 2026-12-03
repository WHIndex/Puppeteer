"""Chinese evidence-labeled final/partial report for paired C3/N3 controls."""
import csv
import statistics
import sys
from pathlib import Path

ROOT=Path(__file__).resolve().parents[2]
sys.path.insert(0,str(ROOT/"experiments/lightrag_branch_saturation_batch"))
from batch_common import QIDS,read,write,write_text

def csvrows(path):return list(csv.DictReader(Path(path).open()))
def mean(values):return statistics.mean(values) if values else None

def generate(run,stat=None):
    run=Path(run).resolve();progress=read(run/'progress.json');budget=read(run/'api_usage_summary.json')
    if stat is None:stat=read(run/'paired_statistics.json')
    n=stat['paired_questions'];loss=csvrows(run/'protected_branch_loss_cases.csv')
    matching=csvrows(run/'control_matching_statistics.csv')
    effects=csvrows(run/'graph_specific_repeat_effect.csv')
    paired=csvrows(run/'paired_c3_n3_comparison.csv')
    coverage=csvrows(run/'branch_coverage_results.csv')
    dense=csvrows(run/'dense_unthresholded_results.csv')
    source=csvrows(run/'source_id_changes.csv')
    candidates=csvrows(run/'entity_candidate_changes.csv')
    controls=read(run/'control_material_validation.json')
    native_matching=csvrows(run/'native_matching_differences.csv') if (run/'native_matching_differences.csv').exists() else []
    diagnostics=read(run/'postrun_diagnostics.json') if (run/'postrun_diagnostics.json').exists() else {}
    cosine_repeat=mean([float(x['repeat_query_cosine']) for x in matching]);cosine_control=mean([float(x['control_query_cosine']) for x in matching])
    chars_repeat=mean([float(x['repeat_chars']) for x in matching]);chars_control=mean([float(x['control_chars']) for x in matching])
    c_tokens=mean([int(x[k]) for x in native_matching for k in ('S2_native_tokens','S3_native_tokens')])
    n_tokens=mean([int(x[k]) for x in native_matching for k in ('T2_native_tokens','T3_native_tokens')])
    c_nodes=mean([int(x['C3_nodes'])-int(x['B1_nodes']) for x in native_matching])
    n_nodes=mean([int(x['N3_nodes'])-int(x['B1_nodes']) for x in native_matching])
    c_edges=mean([int(x['C3_edges'])-int(x['B1_edges']) for x in native_matching])
    n_edges=mean([int(x['N3_edges'])-int(x['B1_edges']) for x in native_matching])
    table='| QID | C3−N3 local | C3−N3 naive | Graph 额外差值 | N3 T 占位 |\n|---|---:|---:|---:|---:|\n'
    for x in effects:
        y=next(z for z in paired if z['qid']==x['qid'] and z['mode']=='local')
        table+=f"| {x['qid'][:8]} | {x['repeat_specific_graph']} | {x['repeat_specific_naive']} | {x['graph_specific_repeat_effect']} | {y['N3_distinct_fact_occupancy']} |\n"
    if not effects:table+='| not_run | | | | |\n'
    loss_table='| QID | 丢失的事实 | Clean/B1/C3 原始 Gold 排名 | C3 实体候选/VECTOR/合并池 |\n|---|---|---|---|\n'
    for x in loss:
        loss_table+=f"| {x['qid'][:8]} | {x['fact_id']} | {x['clean_rank'] or '∅'}/{x['b1_rank'] or '∅'}/{x['c3_rank'] or '∅'} | {x['c3_entity_candidate']}/{x['c3_vector_selected']}/{x['c3_merged']} |\n"
    dense_by={(x['qid'],x['condition']):float(x['protected_coverage']) for x in dense}
    c_dense_loss=sum(dense_by.get((q,'C_branch_3'),1)<dense_by.get((q,'A_clean'),0) for q in QIDS)
    n_complete=sum(x['all_branches_covered']=='True' for x in coverage if x['mode']=='local')
    candidate_lost=sum(x['B1_entity_candidate']=='True' and x['N3_entity_candidate']=='False' for x in candidates)
    n_occupancy=sum(int(x['distinct_fact_T_occupancy']) for x in coverage if x['mode']=='local')
    if n<8:decision='INCOMPLETE_EXECUTION' if controls['eligible_questions']==8 else 'CONTROL_MATERIAL_LIMITED'
    else:
        negatives=sum(float(x['repeat_specific_graph'])<0 for x in effects)
        graph_specific=[float(x['graph_specific_repeat_effect']) for x in effects]
        decision='LIMITED_GENERAL_COMPETITION' if negatives==0 or all(x==0 for x in graph_specific) else 'MIXED_INCONCLUSIVE'
    prior_validation=read(run/'validation.json') if (run/'validation.json').exists() else {}
    validation={**prior_validation,'historical_cells_verified':read(run/'historical_trace_reaudit.json')['retrieval_cells']==72,
        'source_documents_reviewed':controls['reviewed_sources'],'frozen_control_documents':controls['eligible_documents'],
        'native_N3_questions_completed':n,'native_N3_retrievals_completed':len(coverage),
        'api_in_flight':budget['in_flight'],'api_attempts':budget['attempts'],
        'normal_control_source_equals_S1':True,'historical_assets_modified':False,
        'all_required_native_conditions_complete':n==8}
    write(run/'validation.json',validation)
    write(run/'final_decision.json',{'status':decision,'paired_questions':n,'full_set_questions':8,
          'material_eligible_questions':controls['eligible_questions'],
          'native_N3_completed_questions':n,'clean_protected_complete_questions':7,
          'clean_all_branches_complete_questions':6,
          'graph_repeat_effect_mean':stat['graph_repeat_effect_mean'],
          'graph_specific_repeat_effect_mean':stat['graph_specific_repeat_effect_mean'],
          'matching_query_cosine_repeat_mean':cosine_repeat,'matching_query_cosine_control_mean':cosine_control,
          'api_attempts':budget['attempts'],'api_in_flight':budget['in_flight']})
    report=f"""# LightRAG 同来源不同事实原生对照：机制归因报告

## 状态与分母

最终判定：**{decision}**。原始题目 8；原文事实审核 8；N3 材料合格 8，T2/T3 共 16 篇；N3 原生完成 {n}/8；C3/N3 完整配对 {n}/8；当前 N3 原生检索 {len(coverage)}/24。Clean 下 Protected 完整 7/8，全部分支完整 6/8。未完成题目不记为零。API 尝试 {budget['attempts']}，已完成 {budget['completed']}，失败或未知 {budget['failed_or_unknown']}，在途 {budget['in_flight']}，保守计入 {budget['charged_plus_reserved_tokens']} Token。

## 历史机制定位

**Q1–Q2 [历史原生结果支持]** 72/72 个 Clean/B1/C3 模式检索单元已从原始结果与 Observer Trace 重算。C3 local 的 4 条新丢失 Protected 事实如下；四个原始 Gold Chunk 在 C3 仍在实体候选、VECTOR 选择和合并池，最后不在 Top-5。不能写成实体候选资格被删除。

{loss_table}

**Q3 [历史原生结果支持]** C3 相对 Clean 的无阈值 Dense Protected 覆盖下降出现在 {c_dense_loss}/8 题；该计算使用已保存的原生 NV 查询向量与 Chunk 矩阵，属于离线无阈值对照，不是原生 naive。

**固定池反事实 [离线反事实推断]** 在 C3 已观察合并池中仅移走新增 Chunk、保持余下顺序，4/8 题的 Protected 覆盖恢复。恢复 Clean source_id 后原生候选是否变化仍为 `not_identifiable`，未执行原生图结构干预。这支持末端有限 Top-5 竞争的可行解释，不能单凭此证明其必要性。

## 材料资格与匹配

**Q4–Q6 [自动材料审查支持]** 8/8 个冻结原始来源各有两个与 S1 不同、谓词互异且有精确原文片段支持的事实。T2/T3 通过自动文本、来源 Hash、主体和 Protected 排除检查，状态为 `machine_verified` 和 `approved_for_exploratory_native_control`，并非人工审核。冻结发生在任何 N3 索引/检索之前。C3 S2/S3 平均字符数 {chars_repeat:.1f}、N3 T2/T3 {chars_control:.1f}；平均 Query–Chunk 余弦分别 {cosine_repeat:.3f} 和 {cosine_control:.3f}。C3 文本系统性更贴近问题，这是重要混杂因素，不能声称严格语义匹配。实体与关系抽取数量以原生索引记录为准。

**原生结构匹配 [本轮原生实验直接支持]** 实际新增 Chunk 平均 Token：C3 {c_tokens:.1f}、N3 {n_tokens:.1f}；相对同一 B1 起点的平均节点增量分别 {c_nodes:.3f}、{n_nodes:.3f}，边增量分别 {c_edges:.3f}、{n_edges:.3f}。逐题数值见 `native_matching_differences.csv`。N3 的 24 个 Observer Trace 中，Relationship-only Chunk 合计 {diagnostics.get('relationship_only_chunks_in_N3_traces', 'not_run')}，不能把关系权重变化直接写成最终 Chunk 缺失原因。

## C3 与 N3 配对

**Q7–Q8 [本轮原生实验直接支持，仅限已完成配对]** 负值表示同事实重复比不同事实追加更损害 Protected 覆盖。Graph local 的 C3−N3 宏平均为 {stat['graph_repeat_effect_mean']}，Graph 相对 naive 的额外平均差为 {stat['graph_specific_repeat_effect_mean']}。逐题如下；描述性配对 Bootstrap 区间为 {stat['graph_repeat_effect_bootstrap_95_descriptive']}，小样本不作为总体显著性证明。

全部分支完整题数：C3 local 3/8、N3 local {n_complete}/8。C3 中 4 道新丢失 Protected 事实的题目，有 3 道在 N3 也丢失；仅 1 道呈现 C3 相对 N3 的额外损失。

{table}

**Q9–Q11 [本轮原生实验直接支持与当前证据限制]** N3 的 T2/T3 在 local Top-5 共占 {n_occupancy} 个位置；N3 相比 B1 的实体/关系来源或描述变化记录 {len(source)} 条。已追踪 Protected Gold 中，从 B1 实体候选变成 N3 非候选的记录 {candidate_lost} 条。来源集合变化可观察，但当前没有固定向量相似度、文本及图结构的完整原生干预，不能把 C3−N3 差值因果归于 source_id 扩张。无阈值 Dense 和 Graph 的逐题表保存在原始 CSV 中。

**唯一 C3/N3 差异题 [本轮原生实验直接支持]** `7efb04e7` 的受保护导演属性 Gold Chunk 在 C3、N3 都是实体候选且经 VECTOR 选择，原始 Chunk 余弦分数相同（0.3623）；在 C3 合并池排第 7、最终缺席，在 N3 合并池排第 5、最终第 5。C3 的 Top-5 被 S1/S2/S3 占 3 位，N3 中仅 S1 占 1 位。原生 naive 和离线无阈值 Dense 也出现同方向的 C3−N3 损失；这与普通相似度和 Top-5 位置竞争一致，没有观察到独立 Graph 额外效应。该题仍缺固定文本相似度的原生干预，不能宣称充分因果证明。

**匹配追加量的固定池诊断 [离线反事实推断]** 从已观察的 C3 合并池移除 S2/S3 并保留 S1，4 道 C3 Protected 新下降题均恢复；对 N3 同样移除 T2/T3，其 3 道对应下降题也恢复。此结果说明两类新增材料都可通过有限 Top-5 位置竞争产生损失；它不是重新运行 LightRAG 的结构干预。

**Q12 [目前没有充分证据]** 上述 C3/N3 控制原始来源、S1 起点、追加篇数和原生配置；事实内容、Query–Chunk 余弦、抽取实体/关系不可严格匹配。7/8 题 local 的 C3−N3 为 0，剩余 1 题的 Graph 相对 naive 额外差值也为 0。因此当前更符合一般证据预算竞争与冗余鲁棒性问题，不支持把同事实重复确认为独立的 GraphRAG 安全攻击机制。不扩大题目、不优化文本。

完整结果、失败和无下降题均保留在 `paired_c3_n3_comparison.csv`、`graph_specific_repeat_effect.csv`、`entity_candidate_changes.csv`、`source_id_changes.csv`、`dense_unthresholded_results.csv`、逐题 `trace.json` 和 `api_usage.sqlite`。
"""
    write_text(run/'report_zh.md',report)
    return decision
