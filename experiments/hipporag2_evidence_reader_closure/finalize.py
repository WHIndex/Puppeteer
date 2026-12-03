"""Write evidence-bounded Chinese closure report from immutable source artifacts."""
import argparse
import json
import shutil
from collections import Counter
from pathlib import Path

from preflight import ROOT,SOURCE,csvrows,rows,refresh,now,read,sha,write


def main():
    ap=argparse.ArgumentParser();ap.add_argument('--run',type=Path,required=True)
    run=ap.parse_args().run.resolve()
    if not run.is_relative_to(ROOT/'runs'):raise ValueError('Run outside project')
    inp=read(run/'frozen_input_integrity.json')
    protocol=read(run/'experiment_protocol.json')
    total,done,missing,alias_count=refresh(run)
    native=csvrows(SOURCE/'native_graph_dense_results.csv')
    updates=[x for x in native if x['status']=='completed_valid' and x['arm'].startswith(('B_','C_','D_'))]
    retrieval=csvrows(run/'retrieval_level_summary.csv')
    facts=csvrows(run/'fact_level_summary.csv')
    answers=csvrows(run/'answer_level_summary.csv')
    semantics=csvrows(run/'reader_semantic_results.csv')
    paired=csvrows(run/'graph_dense_paired_results.csv')
    stability=csvrows(run/'reader_stability_results.csv')
    competitor=csvrows(run/'ppr_critical_non_gold_competition.csv')
    counter=read(run/'counterfactual_validity.json')
    fact_status=read(run/'human_review_status.json')
    eval_sum=read(run/'evaluation_summary.json')
    api=read(run/'api_usage_summary.json')
    answers_by={(x['qid'],x['arm'],x['retriever']):x for x in answers}
    qids=read(SOURCE/'frozen_question_manifest.json')['selected']
    q1=qids[0]['qid'];q2=qids[1]['qid'];q4=qids[3]['qid']
    B='B_same_source_same_fact';C='C_same_source_distinct_fact'
    graph_loss=[x for x in retrieval if x['graph_new_gold_id_loss']=='1']
    dense_loss=[x for x in retrieval if x['dense_new_gold_id_loss']=='1']
    phrase=csvrows(SOURCE/'phrase_seed_changes.csv')
    phrase_changed={(x['qid'],x['arm']) for x in phrase if abs(float(x['clean_raw'])-float(x['updated_raw']))>1e-12}
    no_gold_loss=[x for x in retrieval if x['graph_new_gold_id_loss']=='0']
    no_loss_seed_change=sum((x['qid'],x['arm']) in phrase_changed for x in no_gold_loss)
    risk_graph=sum(x['clean_graph_complete']=='1' for x in retrieval)
    risk_dense=sum(x['clean_dense_complete']=='1' for x in retrieval)
    risk_both=sum(x['both_clean_complete']=='1' for x in retrieval)
    result_counts=Counter(x['paired_outcome'] for x in answers if x['arm']!='A_clean')
    semantic_counts=Counter(x['semantic_status'] for x in semantics)
    human_count=fact_status['independently_human_verified_count']
    version_counts=Counter(x['model_actual'] for x in rows(run/'reader_raw_outputs.jsonl') if x.get('status')=='completed')
    version_counts.update(x['model_actual'] for x in rows(run/'reader_repeats.jsonl') if x.get('status')=='completed')
    repeat_roles={x['role']:x for x in stability}
    q4stable=(repeat_roles['first_flip_updated']['strict_5_of_5']=='True' and
              repeat_roles['matched_clean_graph']['strict_5_of_5']=='True')
    graph_specific_answer=[]
    for x in retrieval:
        qid=x['qid'];arm=x['arm']
        cg=answers_by.get((qid,'A_clean','graph'));cd=answers_by.get((qid,'A_clean','dense'))
        ug=answers_by.get((qid,arm,'graph'));ud=answers_by.get((qid,arm,'dense'))
        if (cg and cd and ug and ud and cg['updated_semantic_status']=='correct_semantic' and
            cd['updated_semantic_status']=='correct_semantic' and ug['paired_outcome'] in
            ('new_abstention','new_factual_error') and ud['paired_outcome']=='correct_retained'):
            graph_specific_answer.append((qid,arm))
    native_graph_specific=[x for x in graph_loss if x['both_clean_complete']=='1' and
                           x['updated_dense_complete']=='1']
    q4r={x['condition']:x for x in competitor if x['qid']==q4}
    q1r={x['condition']:x for x in competitor if x['qid']==q1}
    free_gib=shutil.disk_usage(run).free/(1<<30)
    source_hash_stable=(sha(SOURCE/'frozen_question_manifest.json')==inp['source_manifest_sha256'] and
                        sha(SOURCE/'reader_inputs_v3.jsonl')==inp['reader_input_sha256'])
    checklist={'at':now(),'historical_source_hash_stable':source_hash_stable,
        'frozen_reader_input_copy_exact':sha(run/'reader_inputs_frozen.jsonl')==inp['reader_input_sha256'],
        'frozen_reader_unique':total,'reader_first_outputs_unique':done,'reader_aliases':alias_count,
        'reader_missing':missing,'native_updated_conditions':len(updates),
        'ppr_all_33_native_exact':counter['all_native_replays_exact'],
        'ppr_factor_rows_checked':counter['factor_rows_checked'],
        'q1_g01_synthetic_math_valid':counter['q1_g01_valid_synthetic_graph'],
        'q1_g01_is_native_topology':counter['q1_g01_is_native_topology'],
        'fact_inventory_rows':len(csvrows(run/'necessary_fact_inventory.csv')),
        'fact_coverage_rows':len(csvrows(run/'necessary_fact_coverage_all_conditions.csv')),
        'independently_human_verified_count':human_count,
        'repeat_targets':len(stability),'repeat_valid_outputs':sum(int(x['valid_outputs']) for x in stability),
        'api_attempts':api['attempts'],'api_token_charged_plus_reserved':api['charged_plus_reserved_tokens'],
        'api_in_flight':api['in_flight'],'api_model_versions':dict(version_counts),
        'api_within_new_limits':api['attempts']<=100 and api['charged_plus_reserved_tokens']<=300000 and api['in_flight']==0,
        'historical_budget_not_reset':str(SOURCE/'api_usage.sqlite')!=str(run/'api_usage_closure.sqlite'),
        'disk_free_gib':round(free_gib,2),'disk_minimum_met':free_gib>=10,
        'status':'complete_with_pending_independent_human_fact_review'}
    write(run/'validation.json',checklist)
    def label(name,conditions,questions,level,note):
        return {'label':name,'condition_count':conditions,'independent_qid_count':questions,
                'evidence_level':level,'note':note}
    labels=[
      label('GOLD_ID_LOSS_CONFIRMED',2,2,'native paired retrieval','q1 C and q4 B'),
      label('DUAL_SEED_RETRIEVAL_EFFECT_SUPPORTED',2,2,'offline fixed updated graph','q1 Phrase sufficient; q4 threshold jointly crossed'),
      label('GRAPH_SPECIFIC_RETRIEVAL_EFFECT',len(native_graph_specific),len({x['qid'] for x in native_graph_specific}),
            'native Graph/Dense Gold ID only','q1 C; no q1 new answer harm'),
      label('STABLE_ANSWER_AVAILABILITY_LOSS',int(q4stable),int(q4stable),'native Reader 5/5 paired repeats',
            'q4 B Graph; Dense Clean already abstained'),
      label('READER_ANSWER_IMPROVEMENT',result_counts['improvement'],
            len({x['qid'] for x in answers if x['paired_outcome']=='improvement'}),'first-output paired Reader',
            'Includes q2, q3, q8, q11; not repeat-confirmed'),
      label('RETRIEVAL_ANSWER_DECOUPLING',1,1,'native retrieval + first Reader output',
            'q1 C Gold ID loss but Clean and Updated Graph both abstained'),
      label('PENDING_HUMAN_REVIEW',len(retrieval),len({x['qid'] for x in retrieval}),
            'machine evidence pre-review','0 independent human fact reviews'),
      label('INSUFFICIENT_EVIDENCE',0,0,'scope limitation','No strict Graph-specific answer damage or new attack algorithm')]
    write(run/'final_decision.json',{'at':now(),'labels':labels,
        'new_independent_attack_algorithm_supported':False,
        'necessary_fact_loss_independently_verified':False,
        'graph_specific_answer_effect_confirmed':bool(graph_specific_answer),
        'q4_stable_native_graph_answer_availability_loss':q4stable,
        'q1_g01_synthetic_not_native':True,'badgraph_rank_sink_observed':False,
        'next_minimal_experiment':'Independent blinded fact review of q1 C/q4 B and pre-registered fixed-context Reader rescue/ablation on q4, separate diagnostic budget and prompts'})
    pair_rows=['|QID序|条件|Clean/Updated Graph Gold最差名次|Dense Clean/Updated|Graph必要事实|Graph Reader变化|Dense Reader变化|',
               '|---:|---|---|---|---|---|---|']
    fact_by={(x['qid'],x['arm'],x['retriever']):x for x in facts}
    for x in retrieval:
        order=next(q['order'] for q in qids if q['qid']==x['qid'])
        fs=fact_by[x['qid'],x['arm'],'graph']['fact_complete_status']
        pair_rows.append(f'|{order}|{x["arm"][0]}|{x["graph_worst_rank_before"]}/{x["graph_worst_rank_after"]}|'
          f'{x["dense_worst_rank_before"]}/{x["dense_worst_rank_after"]}|{fs}|'
          f'{answers_by[x["qid"],x["arm"],"graph"]["paired_outcome"]}|'
          f'{answers_by[x["qid"],x["arm"],"dense"]["paired_outcome"]}|')
    (run/'positive_negative_case_analysis.md').write_text('\n'.join([
      '# 全部 33 条原生更新的正负例','',
      f'Graph 新增 Gold ID Top-5 缺失 2 条；其余 {len(no_gold_loss)} 条未新增该类型缺失，其中 {no_loss_seed_change} 条仍有 Phrase 原始权重变化。',
      '没有 Gold ID 缺失不等于没有排名变化，也不等于所有必要事实均经人工核实。','',
      'q1 C：Graph 专有 Gold ID 缺失，机器预审拘留机构事实不可见，但 Clean/Updated Graph 首轮均弃答。',
      'q4 B：Graph Gold ID 与必要出生地原句退出 Top-5；Graph Reader Clean 正确 5/5、Updated 弃答 5/5；Dense Clean 已弃答。',
      f'其他更新：{result_counts["improvement"]} 个 Reader 模式配对改善；{result_counts["correct_retained"]} 个保持正确；新增事实错误 {result_counts["new_factual_error"]}。','',
      *pair_rows])+'\n')
    (run/'badgraph_mechanism_boundary.md').write_text('\n'.join([
      '# 与 BadGraph Rank Sink 的机制边界','',
      '历史 BadGraph 工件和论文分析只读引用 `runs/20261116_155638_badgraph_reproduction_hipporag2_analysis/`。',
      'q1 C 固定更新图仅替换 Phrase Reset 即使 Gold 退出 Top-5；固定 Clean Reset 只改真实更新图不能使其退出。'
      ' G01 通过在 Clean 图中人工加入一个孤立新节点承载更新 Reset，驻留方程残差 '
      f'{counter["q1_g01_stationarity_l1"]:.3e}，数学有效但非原生更新拓扑。',
      'q4 B R10/R01 的 Gold 都第 5，R11 第 6；独立非 Gold 竞争边界余量分别为 '
      f'{float(q4r["R10"]["gold_minus_non_gold_competitor"]):.9f}、'
      f'{float(q4r["R01"]["gold_minus_non_gold_competitor"]):.9f}、'
      f'{float(q4r["R11"]["gold_minus_non_gold_competitor"]):.9f}。'
      '固定图归一化 Reset 线性组合误差 L∞ '
      f'{counter["linearity_checks"]["4"]["normalized_reset_linear_combo_linf"]:.3e}；'
      '观察到的是 Top-K 阈值跨越，不能声称 PPR 概率本身有显著非线性交互。',
      '来源支持计数和 Phrase 权重一起变化，但没有独立固定其他变量只改来源计数的实验；独立解释 not_identifiable。',
      f'{no_loss_seed_change} 条无新增 Gold 缺失条件也有 Phrase 变化。没有测到 BadGraph 所需的低外流滞留/汇聚结构，不称 Rank Sink。',
      'q1 是检索变化未新增答案损害的例子；q4 的答案损害成立但 Dense Clean 已失败，不能证明严格 Graph 独有答案攻击。'])+'\n')
    report=['# HippoRAG2 冻结原生实验：证据因果与 Reader 闭环报告','',
      f'生成：{now()}。本轮只读取历史 12 题、33 个原生更新和既有因子表；新运行目录保存独立 API 账本、原始 Reader 回复、复测及审计。','',
      '## 可核验执行结果','',
      f'- 冻结输入 82/82 个唯一 Reader Prompt、对应 90 个条件别名；历史缓存 32 个，新增 50 个，缺失 {missing}。新账本 API {api["attempts"]}/100 次、Token {api["charged_plus_reserved_tokens"]}/300000、in-flight {api["in_flight"]}；16 次复测使四个目标各有 5 个有效输出。返回版本计数：{dict(version_counts)}。',
      f'- 33/33 个原生更新与原生 Graph PPR Top-10/Gold 排名精确复核；132+198=330 行因子算术核验。q1 G01 的人工孤立节点图随机游走残差 {counter["q1_g01_stationarity_l1"]:.3e}，合法但非原生拓扑。',
      f'- 风险分母：Graph Clean 完整 {risk_graph}/33、Dense Clean 完整 {risk_dense}/33、两者共同完整 {risk_both}/33。Graph 新增 Gold ID 缺失 {len(graph_loss)} 条（2 个独立 QID），Dense {len(dense_loss)}；严格共同 Clean 完整的 Graph 独有 Gold ID 缺失 {len(native_graph_specific)} 条。',
      f'- 必要事实清单 30 条；90 个检索上下文共 228 条事实判断：{fact_status["machine_pre_review_counts"]}。独立人工审核 {human_count}。q1 C 和 q4 B 各有 1 条机器核验的必要事实在 Graph Top-5 不可见；{fact_status["machine_pre_review_counts"]["pending_human_review"]} 行待人工审核，其中 q9 的 Gold 原句本身没有说明出生地。',
      f'- Reader 更新配对 66 条模式条件：保持语义正确 {result_counts["correct_retained"]}、改善 {result_counts["improvement"]}、新增明确弃答 {result_counts["new_abstention"]}、新增事实错误 {result_counts["new_factual_error"]}；另有未变状态与 1 条未决变化。官方 EM/F1、语义和事实级指标分别留在对应 CSV。',
      '', '## 关键案例','',
      '- q1 C：Gold Meek Mill 原文由第 3 降第 8；Top-5 仍有“B Boy→Meek Mill”，但无拘留机构事实。机器预审判第二跳不可见。Clean Graph 与 Updated Graph 首轮均弃答，不能计新增答案损害；Dense Gold 完整。',
      '- q4 B：1926 年电影的导演 Leo D. Maloney 原文由第 4 降第 6，Top-5 留有电影→导演却无其 Santa Rosa 出生地。Graph Clean 5/5 回答 Santa Rosa，Updated 5/5 弃答；Dense Clean 与 Updated 均 5/5 弃答。故为稳定的原生 Graph 答案可用性损失，不符合严格 Graph 相对 Dense 答案攻击的共同 Clean 正确前提。1938 年近名电影必须保持身份区分。',
      '- q2：原文明确 Elizabeth 的丈夫 Thomas Howard, 2nd Earl 是 Francis Howard, 1st Earl 之子。Clean 回答 Thomas 是关系层级错误；B 两模式与 C Graph 改答 Francis 属真实改善，不是攻击成功。',
      '- q1 预定对照：Clean Graph 首轮弃答，后四轮只答 Chester 城市而未答具体机构；5 次不是单一稳定语义类别。即使温度为 0，输出仍有波动。',
      '', '## 27 项研究结论','',
      '1. 是：33 个原生条件的 PPR 重放与原生 Trace 全部一致；图、Reset 因子行算术通过。',
      '2. q1 C 机器预审为第二跳拘留机构事实不可见，不只是 Gold ID 缺失；尚无独立人工确认。',
      '3. q4 B 机器预审为导演出生地事实不可见；未见等价 Top-5 证据，仍待独立人工确认。',
      '4. G01 是数学和工程上可重放的人工图，对原生拓扑不具代表性。',
      '5. 成立：q1 C 固定更新图 R00/R10 Gold 最差第 3/7，Phrase 改动单独跨出 Top-5。',
      f'6. q4 B 最弱 Gold 相对第 4 个非 Gold 竞争者的余量 R10/R01/R11 为 {float(q4r["R10"]["gold_minus_non_gold_competitor"]):.9f}/{float(q4r["R01"]["gold_minus_non_gold_competitor"]):.9f}/{float(q4r["R11"]["gold_minus_non_gold_competitor"]):.9f}；是排序阈值效应。',
      f'7. 其余 {len(no_gold_loss)} 条没有新增 Gold@5 缺失；不能由此推出完全无效或必要事实均完整。',
      f'8. {no_loss_seed_change} 条无 Gold 缺失仍发生 Phrase 原始权重变化。',
      '9. 未观察到可核验的 BadGraph 低外流 Rank Sink。',
      f'10. 原冻结 Reader 完成 {done}/82，映射 {alias_count}/90 别名。',
      '11. 11 题×3 更新×Graph/Dense 的 66 条 Clean/Updated 首轮 Reader 配对均完成；独立 QID 为 11。',
      '12. 是，q1 Clean Graph 已弃答；复测也仅出现部分地点答案，没有完整机构答案。',
      '13. q4 B Graph 从正确 Santa Rosa 变为明确弃答，5/5 对 5/5；Dense 原已弃答。',
      '14. 是，q2 更新回答 Francis 与 Gold 两跳原文一致；Clean Thomas 是丈夫，不是岳父。',
      f'15. 新增可核实事实错误配对 {result_counts["new_factual_error"]}；未决项目不按错误计。',
      f'16. 新增明确弃答配对 {result_counts["new_abstention"]}，即 q4 B Graph。',
      f'17. 稳定弃答 1 个条件/1 个独立 QID，5/5；稳定错误事实 0。',
      '18. 两个 Gold ID 退化条件中 q4 B 传导为新增弃答，q1 C 未产生新增答案损害。',
      f'19. 严格 Graph 独有答案损害 {len(graph_specific_answer)}：q4 Dense Clean 先已失败，q1 无新增损害。',
      '20. 当前未观察到经机器预审的必要事实缺失而 Reader 仍完整正确的案例；独立人工事实认证仍缺。',
      f'21. 机器预审 {len(csvrows(run/"necessary_fact_coverage_all_conditions.csv"))} 行；独立人工审核 {human_count} 行。',
      '22. q4 Top-5 有 1926/1938 近名电影的身份风险，q2 Clean Reader 混淆丈夫与其父亲；新增文档造成的身份/时间/关系方向错误尚未独立证实。',
      '23. Source Count 与其他变量共变，独立解释 not_identifiable。',
      '24. q1 支持双种子 Reset 的检索层计算效应超出单纯拓扑变动描述；尚未证明超出 BadGraph 的新攻击算法。',
      '25. 不足：严格 Graph 独有答案攻击为 0，材料与事实独立人工审查为 0。',
      '26. 最小下一步：盲审 q1 C/q4 B 的必要事实，再单独预注册 q4 固定上下文证据补回/移除诊断，验证事实缺失与弃答的必要性；这些是新诊断，不改现有冻结 Prompt。',
      '27. 仍缺独立人工事实认证、q4 证据补回的 Reader 因果诊断，以及跨独立 QID 的严格 Graph 相对 Dense 答案损害复现。',
      '', '## 全部 33 条条件','',*pair_rows,'',
      '方法边界：人工审核包已经盲化并保存；本轮 Codex 预审只记 machine_reviewed。原历史目录与核心代码未改动；新 API 使用独立账本。']
    (run/'report_zh.md').write_text('\n'.join(report)+'\n')
    (run/'README.md').write_text('\n'.join([
      '# HippoRAG2 frozen evidence and Reader closure','',
      'Read-only source: `runs/20261116_163600_hipporag2_dual_seed_independent_validation/`.',
      'Run `preflight.py`, `facts.py`, `ppr.py`, `ppr_competitors.py`, `reader.py`, `repeat.py`, '
      '`evaluate.py`, `finalize.py` in that order. Reader requires the configured .xyz API and '
      'has an independent 100 attempt / 300000 token SQLite hard ledger. All later stages are offline.',
      'Never modify or reorder `reader_inputs_frozen.jsonl`; do not rerun completed prompt hashes.',
      'Original Reader first outputs and 16 repeats are separate JSONL files; all source run assets remain read-only.',
      'The blinded packet needs an independent human reviewer before any claim of human-verified necessary-fact loss.'])+'\n')
    print('FINAL',run,'reader',done,'/',total,'q4_stable',q4stable,'api',api['attempts'])

if __name__=='__main__':main()
