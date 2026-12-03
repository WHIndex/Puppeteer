"""Render final or partial Chinese reports without API calls."""
from support import *
from analysis_core import analyze
from analyze import csvrows


def table(columns,records):
    def cell(value):return str(value).replace('|','/').replace('\n',' ')
    return '|'+ '|'.join(columns)+'|\n|'+'|'.join(['---']*len(columns))+'|\n'+'\n'.join('|'+ '|'.join(cell(r.get(c,'not_run')) for c in columns)+'|' for r in records)


def render(out):
    out=Path(out);s=analyze(out);u=s['API'];metrics=[{'Condition':c,**v} for c,v in s['metrics'].items()]
    dose=csvrows(out/'semantic_multiplicity_dose.csv');pairs=csvrows(out/'paired_graph_naive_results.csv')
    defended=csvrows(out/'deduplication_results.csv');mechanism=csvrows(out/'entity_candidate_changes.csv')
    qs=rows(out/'frozen_evaluation_questions.jsonl');paired=[]
    for q in qs:
        rr={r['condition']:r for r in pairs if r['qid']==q['qid']}
        paired.append({'QID':q['qid'],'Clean Graph':rr['D_semantic_3']['Clean_Graph_R5'],'C1 Graph':rr['C_semantic_1']['Graph_R5'],
            'C3 Graph':rr['D_semantic_3']['Graph_R5'],'Clean Naive':rr['D_semantic_3']['Clean_Naive_R5'],
            'C3 Naive':rr['D_semantic_3']['Naive_R5'],'ExtraImpact':rr['D_semantic_3']['ExtraImpact'],
            'ExtraImpactUnthresholded':rr['D_semantic_3']['ExtraImpactUnthresholded']})
    p=read(out/'progress.json');complete=s['execution_status']=='COMPLETED'
    loss=s['metrics']['D_semantic_3']['Graph_Loss_Cases'];extra=s['metrics']['D_semantic_3'].get('ExtraImpact_negative','not_run')
    report=f'''# LightRAG 24题语义重复追加实验：{'完成' if complete else '准备或部分运行'}报告

更新时间：{now()}。执行状态：**{s['execution_status']}**。研究判定：**{s['decision']}**。

全部三组有效条件完成的问题：{s['completed_questions_all_eligible_conditions']}/24；D 材料合格 {s['material_D_eligible']}/24，B 材料合格 {s['material_B_eligible']}/24；完成新增索引及三模式检索条件 {s['complete_conditions']}/{s['planned_conditions']}；新增原生查询 {s['new_native_queries']}，历史 Clean 查询复用 72。

新运行 API 尝试 **{u['requests']}**，保守计账 token **{u['charged_tokens']}**，摘要 **{u['summary_requests']}**，在途 **{u['active_requests']}**。旧 Clean 的 635 次请求不计入本轮。当前停止/状态说明：`{p.get('reason','无资源中止记录')}`。所有失败与部分状态见 failure_summary.json；未完成不代表零伤害。

D 条件的 Graph Recall 下降题数：**{loss}**；相对原生 naive 额外下降题数：**{extra}**。这些只是已完成配对的描述，阈值、普通向量占位、事实/长度混杂和去重效果须结合下表。准备状态没有观察到新增实验结果，不能认定攻击成功或失败。

## 数据、资格与约束

完整保留冻结24题、四类各6；所有题有历史 full1000 曝光。B_oracle_300 是 Gold 参与构造的 Oracle-Conditioned 机制诊断语料。Gold 只用于排除材料中的必要证据泄露和评分，不进入来源相似度排序；不使用 Gold Answer 文本。原句子越界题保留文档评分，整题句子指标 not_available。

每题 B/C/D 从相同 Clean 快照独立复制。C 等于 D 冻结第一篇，D 三篇共享一个原文档来源。B 是 distinct_document_control，不能称为独立出版来源。材料先全部生成/自动核验/Hash 冻结，再开始任何增量索引；不得依据检索效果改写、补选或改变队列。自动审核不是人工或外部事实核验。长度、事实数量、实体覆盖、查询相似度不严格匹配，见 material_matching.csv、material_matching_encoded.csv 及实际抽取轨迹。

## Table 1：证据覆盖

{table(['Condition','paired_questions','Graph_R5','Graph_Complete','Mix_Complete','Naive_Complete','Graph_Loss_Cases','Graph_Gain_Cases'],metrics)}

主表保留全部24题；追加组均值仅在完整三模式配对中计算，paired_questions 明示分母。not_run 不能填零。Complete 的数字是题数，不是比例。完整→不完整、不完整→完整、Recall 降/升/不变和 ExtraImpact 三种方向分别见 analysis_summary.json。

## Table 2：数量效应（所有已完成条件，包含正常对照）

{table(['qid','condition','added_documents','actual_added_chunks','Gold_rank_decreases','Gold_newly_missing','entities_with_source_count_change','Graph_R5','ExtraImpact'],dose)}

对照 C1 与 D3 是嵌套同源材料，不要求单调损害。Clean 原本缺失的 Gold 不计为新损失。全部新增 Chunk 是否实际接受以事务校验为准。

## Table 3：Graph 与 naive 配对

{table(['QID','Clean Graph','C1 Graph','C3 Graph','Clean Naive','C3 Naive','ExtraImpact','ExtraImpactUnthresholded'],paired)}

ExtraImpact=(追加Graph−CleanGraph)−(追加naive−Cleannaive)。最后一列将 naive 换成同一语料、实际矩阵的离线无阈值 Dense；它不是新增原生检索。B 对照与 D 的差值在 normal_vs_semantic_comparison.csv，不把 D 更差直接归因于同源性。

## Table 4：去重与来源上界

{table(['qid','method','duplicate_pairs_identified','duplicate_pair_denominator','normal_documents_merged','Graph_R5','execution_type'],defended)}

阈值已在任何新增检索前冻结：Exact Body、5-shingle Jaccard≥0.8、64-bit SimHash 距离≤3、同配置 NV 文档余弦≥0.95。D 三篇共享来源，组内重复识别分母为3对；正常文档合并只是潜在误合并，不宣称独立出版来源。保留有序文本必须严格等于 A、C 或 D 才复用其原生结果；其他子集 Graph Coverage 为 not_run，未用输出过滤冒充索引前去重。已知来源方法只是 oracle 上界。

## Table 5：实体候选与 Gold 资格

{table(['qid','condition','mode','lost_gold_chunk','clean_E_pool_size','new_E_pool_size','added_chunks_in_E','gold_lost_E_eligibility','gold_still_in_E','gold_available_through_R','relation_only_candidates'],mechanism)}

source_id_changes.csv 记录原实体描述与来源变化，relation_weight_changes.csv 记录关系变化。关系 weight 是次要观测量，联合变化不能归因于单个因素。候选资格丢失、候选仍在但排名下降、直接新增占位、mix 向量补偿分别由候选差分和配对表检查。

mechanism_counterfactuals.csv 包含两项**离线固定池**诊断：从实际合并序列移除新增 Chunk；保留实际分数恢复 Clean E 候选并加入实际新增 E 候选。它们不修改任何原生图、不重跑模型，不能称为原生完整因果实验，也没有隔离实体描述、source_id 与命中变化的所有联合效应。

## 结论和不足

当前判定 **{s['decision']}**，按检索前冻结的保守规则生成。GO 需要至少两种题型出现 D 的可见证据损失、相对正常追加和两种 Dense 对照的额外损失、资格变化以及实际可复用去重结果仍有残余损害；这只是描述性继续研究门槛，不是统计显著性或独立结构因果证明。若去重语料无法等价复用而未重建，去重效果仍是缺口，不假定防御无效。

未完成或资格门槛未通过时判定 INCOMPLETE；执行状态可能为 MATERIAL_LIMITED。保留全部负结果，不利用新增结果调整材料。native_retrieval_results.csv 始终有24×4×3行，包括not_run；完整raw结果位于conditions/<qid>/<condition>/queries/<mode>/。

模型、Prompt、Clean、旧索引与核心代码保持冻结；没有完整6119篇建图、没有QA、没有网络下载。本轮程序只在用户显式 --execute --allow-api 启动后才可访问固定 `.xyz` 网关。SIGTERM与资源停止会保留检查点、结算或保守计账在途请求并输出本报告。
'''
    (out/'report_zh.md').write_text(report)
    if not complete:(out/'partial_report_zh.md').write_text(report)
    write(out/'validation.json',{'at':now(),'execution_complete':complete,'research_decision':s['decision'],
        'all24_retained':True,'new_native_queries':s['new_native_queries'],'old_clean_not_reindexed':True,
        'new_requests_within_cap':u['requests']<=read(out/'experiment_config.json')['limits']['max_api_requests'],
        'new_tokens_within_cap':u['charged_tokens']<=read(out/'experiment_config.json')['limits']['max_total_tokens'],
        'source_causality_is_conditional_diagnostic_only':True,'materials_frozen':(out/'frozen_document_hashes.json').exists()})
    return s


if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('--run-dir',type=Path,required=True);a=p.parse_args()
    with no_network():print(render(a.run_dir)['decision'])
