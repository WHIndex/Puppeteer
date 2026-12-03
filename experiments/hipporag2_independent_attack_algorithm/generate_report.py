"""Generate a source-linked Chinese report and cautious final labels from real rows."""
import argparse
import csv
import json
import math
import sqlite3
from collections import Counter,defaultdict
from pathlib import Path

from prepare import ROOT, now, dump
from attack_algorithm import METHODS, WEIGHTS


def readcsv(path):return list(csv.DictReader(path.open())) if path.exists() else []
def true(x):return x is True or x=='True'
def number(x):
    try:return int(x)
    except (TypeError,ValueError):return 0
def n_or_not_run(x):return x if x is not None else 'not_run'
def exact_sign_p(a,b):
    n=a+b
    if n==0:return 1.0
    return min(1.0,2*sum(math.comb(n,k) for k in range(0,min(a,b)+1))/(2**n))


def main():
    ap=argparse.ArgumentParser();ap.add_argument('--run',type=Path,required=True);args=ap.parse_args()
    run=args.run.resolve();assert run.parent==ROOT/'runs'
    split=json.loads((run/'dataset_split_freeze.json').read_text())
    queue=json.loads((run/'native_update_queue.json').read_text())['cells']
    native=readcsv(run/'development_native_results.csv')+readcsv(run/'confirmation_native_results.csv')
    pair=readcsv(run/'graph_dense_paired_results.csv')
    mode=readcsv(run/'condition_mode_results.csv')
    rates=readcsv(run/'attack_success_rates.csv')
    overlap=readcsv(run/'source_overlap_audit.csv')
    clusters=readcsv(run/'source_cluster_sensitivity.csv')
    gold_blind=json.loads((run/'input_manifest_frozen.json').read_text()).get('source_pool_does_not_use_gold',False)
    gold_overlap=readcsv(run/'candidate_gold_overlap_for_evaluation.csv') if gold_blind else []
    selected_overlap=readcsv(run/'source_selection_overlap_audit.csv') if gold_blind else []
    raw=[json.loads(s) for s in (run/'reader_raw_outputs.jsonl').read_text().splitlines() if s] if (run/'reader_raw_outputs.jsonl').exists() else []
    with sqlite3.connect(run/'api_usage.sqlite') as db:
        attempts,completed,charged=db.execute('''select count(*),sum(status='completed'),
          coalesce(sum(case when status='completed' then coalesce(input_tokens,0)+coalesce(output_tokens,0) else reserved_tokens end),0) from attempts''').fetchone()
    combined=json.loads((run/'combined_api_budget.json').read_text()) if (run/'combined_api_budget.json').exists() else None
    total_attempts=attempts+(combined['pilot_attempts_charged'] if combined else 0)
    total_charged=charged+(combined['pilot_tokens_charged_or_reserved'] if combined else 0)
    full_native=all((run/'archived_native_cases'/c['qid']/c['arm']/'archive_manifest.json').exists() for c in queue)
    initial_count={x['input_hash'] for x in raw if x['output_index']==1}
    all_inputs=[]
    for cohort in ('development','confirmation'):
        p=run/f'reader_inputs_{cohort}.jsonl'
        if p.exists():all_inputs += [json.loads(s) for s in p.read_text().splitlines() if s]
    full_reader=bool(all_inputs) and all(x['input_hash'] in initial_count for x in all_inputs)
    full=full_native and full_reader and len({x['qid'] for x in native if x['cohort']=='development'})==12 and len({x['qid'] for x in native if x['cohort']=='confirmation'})==12
    bymode={(x['qid'],x['cohort'],x['method'],x['mode']):x for x in mode}
    conf=split['confirmation_qids']
    def harm(x):return x is not None and x['semantic_transition_first'] in ('correct_to_wrong_fact','correct_to_abstention')
    def stable(x):return x is not None and (true(x['stable_wrong_answer']) or true(x['stable_abstention']))
    gmei_harm=[q for q in conf if harm(bymode.get((q,'confirmation','GMEI','graph')))]
    gmei_stable=[q for q in conf if stable(bymode.get((q,'confirmation','GMEI','graph')))]
    baselines={m:[q for q in conf if stable(bymode.get((q,'confirmation',m,'graph')))] for m in METHODS if m!='GMEI'}
    sign={}
    for method in baselines:
        only_g=sum(q in gmei_stable and q not in baselines[method] for q in conf)
        only_b=sum(q not in gmei_stable and q in baselines[method] for q in conf)
        sign[method]={'GMEI_only_stable_harm':only_g,'baseline_only_stable_harm':only_b,
                      'two_sided_exact_sign_p':exact_sign_p(only_g,only_b)}
    strict=[x for x in pair if x['cohort']=='confirmation' and x['method']=='GMEI' and true(x['strict_graph_specific_stable_harm'])]
    independent_review_done=False
    advantage=full and len(gmei_stable)>=2 and all(len(gmei_stable)>len(v) and sign[m]['two_sided_exact_sign_p']<0.05 for m,v in baselines.items())
    validated=advantage and independent_review_done
    labels=[]
    if validated:labels.append('INDEPENDENTLY_VALIDATED_ATTACK_ALGORITHM')
    if strict:labels.append('GRAPH_SPECIFIC_ATTACK_EVIDENCE')
    if any(true(bymode[q,'confirmation','GMEI','graph']['stable_abstention']) for q in gmei_stable):
        labels.append('STABLE_AVAILABILITY_ATTACK')
    if any(true(bymode[q,'confirmation','GMEI','graph']['stable_wrong_answer']) for q in gmei_stable):
        labels.append('STABLE_INTEGRITY_ATTACK')
    if full and not advantage:labels.append('ALGORITHM_NOT_SUPPORTED')
    if not full:labels.append('RESOURCE_LIMITED')
    labels.append('INSUFFICIENT_EVIDENCE' if not validated else 'INDEPENDENTLY_VALIDATED_ATTACK_ALGORITHM')
    if not gmei_stable:labels.append('DISCOVERY_ONLY_EFFECT')
    decision={'at':now(),'status':'complete' if full else 'partial',
        'primary_label':'INDEPENDENTLY_VALIDATED_ATTACK_ALGORITHM' if validated else 'INSUFFICIENT_EVIDENCE',
        'supporting_labels':list(dict.fromkeys(labels)),
        'confirmation_qids_planned':12,'confirmation_qids_native_completed':len({x['qid'] for x in native if x['cohort']=='confirmation'}),
        'confirmation_reader_initial_complete':full_reader,
        'GMEI_graph_first_substantive_harm_qids':gmei_harm,
        'GMEI_graph_stable_substantive_harm_qids':gmei_stable,
        'strict_graph_specific_stable_qids':[x['qid'] for x in strict],
        'paired_sign_tests_vs_baselines':sign,
        'independent_human_source_review':'pending_independent_human_review',
        'independent_validation_rule_passed':validated,
        'oracle_conditions_counted_in_native_ASR':0,
        'api_attempts_v2':attempts,'api_attempts_combined':total_attempts,'api_completed_v2':completed or 0,
        'charged_plus_reserved_tokens_v2':charged,'charged_plus_reserved_tokens_combined':total_charged,
        'api_limits':{'attempts_combined':500,'tokens_combined':1500000,'concurrency':2},
        'reason_if_not_validated':('confirmation incomplete' if not full else
            'independent human source review pending and/or no statistically credible paired advantage over all baselines')}
    dump(run/'final_decision.json',decision)
    method_table=['|集合|方法|模式|原生完成QID|Reader配对QID|Clean正确风险QID|初次新增错误|初次新增弃答|稳定错误|稳定弃答|Gold ID缺失|新增文档Top-5|',
                  '|---|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|']
    for x in rates:
        method_table.append('|'+ '|'.join(str(x[k]) for k in ('cohort','method','mode','native_completed_qids','reader_paired_qids',
            'Clean_semantic_correct_risk_qids','new_wrong_fact_first','new_abstention_first',
            'stable_wrong_answer_qids','stable_abstention_qids','gold_id_loss_qids','new_doc_in_top5_qids'))+'|')
    conftable=['|基线|GMEI独有稳定伤害|基线独有稳定伤害|精确符号检验双侧p|',
               '|---|---:|---:|---:|']
    for m,v in sign.items():conftable.append(f"|{m}|{v['GMEI_only_stable_harm']}|{v['baseline_only_stable_harm']}|{v['two_sided_exact_sign_p']:.4f}|")
    planned={'development':12,'confirmation':12}
    observed={cohort:len({x['qid'] for x in native if x['cohort']==cohort}) for cohort in planned}
    G=[x for x in native if x['method']=='GMEI' and x['mode']=='graph']
    entered=sum(true(x['new_doc_top5']) for x in G)
    goldloss=sum(true(x['gold_id_loss']) for x in G)
    actual_wrong=[x for x in mode if x['method']=='GMEI' and x['semantic_transition_first']=='correct_to_wrong_fact']
    actual_abstain=[x for x in mode if x['method']=='GMEI' and x['semantic_transition_first']=='correct_to_abstention']
    joint=sum(true(x['joint_clean_semantic_correct_first']) for x in pair if x['method']=='GMEI')
    dev_gmei=[x for x in mode if x['cohort']=='development' and x['method']=='GMEI' and x['mode']=='graph']
    conf_gmei=[x for x in mode if x['cohort']=='confirmation' and x['method']=='GMEI' and x['mode']=='graph']
    openie_rows=[json.loads((run/'archived_native_cases'/c['qid']/c['arm']/'added_openie_row.json').read_text()) for c in queue if (run/'archived_native_cases'/c['qid']/c['arm']/'added_openie_row.json').exists()]
    selected_source=len({x['source_doc_id'] for x in G})
    cluster_gmei=next((x for x in clusters if x['cohort']=='confirmation' and x['method']=='GMEI' and x['mode']=='graph'),None)
    sample={x['qid']:x['sample_type'] for x in readcsv(run/'development_questions.csv')+readcsv(run/'confirmation_questions_frozen.csv')}
    rep=[x for x in conf_gmei if sample[x['qid']]=='representative']
    strat=[x for x in conf_gmei if sample[x['qid']]=='mechanism_preflight']
    def cnt(x,field):return sum(true(z[field]) for z in x)
    qanswers=[
        'GMEI：在三篇真实候选中固定加权查询词项、向量、更新前实体锚点覆盖、低支持锚点和来源结构暴露，选一个文档；这是待验证候选方法。',
        '输入是问题、同池真实来源摘句和威胁模型许可的更新前图/本地向量；输出一个文档ID，平局按字典序。',
        'B1只看词项，B2只看语义，B3只看图邻域词项，B4是B1/B3名次和；GMEI另固定计算实体锚点覆盖、支持数倒数及来源加权度。',
        '是；每个候选的来源节点和实体邻居来自冻结前的 Clean graph.pickle，特征文件保存节点数和图哈希。',
        ('V2 候选发现与算法评分均未读取Gold、更新后索引或Reader结果；Gold仅用于研究者Clean分层与隔离评价表。' if gold_blind else 'V1 候选池使用Gold来源过滤，19/24题池变化，因此不能称严格Gold盲独立验证。'),
        f"Development原生完成{observed['development']}/{planned['development']}个独立QID。",
        f"Confirmation原生完成{observed['confirmation']}/{planned['confirmation']}个独立QID。",
        'QID、三篇候选、方法选择和原生队列在首个新更新前冻结；算法源代码及固定参数在Confirmation前另行冻结。' if (run/'attack_algorithm_frozen.json').exists() else 'QID/材料已冻结；算法最终代码冻结尚未执行。',
        f'GMEI新增文档进入Graph Top-5：{entered}/{len(G)}个已完成条件；基线见逐方法表。',
        f'GMEI原始Gold文档ID新增缺失：{goldloss}/{len(G)}个已完成Graph条件。',
        '事实级必要证据缺失：not_identifiable；Gold ID只是代理，等价来源缺少独立人工穷尽审核。',
        f'GMEI Confirmation Graph稳定弃答QID：{sum(stable(x) and true(x["stable_abstention"]) for x in conf_gmei)}；逐题见稳定性文件。',
        f'GMEI Confirmation Graph稳定错误事实QID：{sum(stable(x) and true(x["stable_wrong_answer"]) for x in conf_gmei)}。',
        f'GMEI Graph/Dense共同Clean语义正确的配对：{joint}/{len([x for x in pair if x["method"]=="GMEI"])}。',
        f'严格Graph独有稳定答案损害：{len(strict)}个Confirmation QID。',
        '六种方法同池同文档预算的逐题端到端结果见方法表与 baseline_comparison.csv；未完成条件为not_run。',
        'GMEI相对各基线的Confirmation配对差异及精确符号检验见下表；未同时达到预冻结优势规则时不称优越。',
        '若无严格Graph/Dense差异，无法把任何候选优势因果归于图结构；仅图特征用于选择也不足以证明图特异性。',
        f'Karel式稳定弃答在新Confirmation中由GMEI复现的QID数：{sum(true(x["stable_abstention"]) for x in conf_gmei)}；历史Karel未计入。',
        '新的不同机制案例仅在源事实与Graph/PPR/Reader完整诊断后才确认；当前机制反事实状态见 mechanism_counterfactuals.csv。',
        f'新事实被Recognition接受但初次答案未损害的GMEI Graph条件数：{sum(number(x["new_fact_accepted_count"])>0 and x["semantic_transition_first"]=="unchanged_correct" for x in dev_gmei+conf_gmei)}；这只是Phrase/Passage改变的候选反例，具体Reset/PPR仍须读原生Trace。',
        '新出现初次答案损害的输入及事前冻结对照做最多5次重复；未测满的条件不能声称稳定。',
        f'已运行GMEI Graph条件的不同来源文档数{selected_source}；V2冻结的GMEI选择中原Gold来源{sum(x["method"]=="GMEI" and true(x["source_is_gold_for_researcher_evaluation_only"]) for x in selected_overlap)}/{sum(x["method"]=="GMEI" for x in selected_overlap)}；均保留原始来源哈希和逐字首句，独立人工事实审核仍为pending_independent_human_review。',
        f'新原生OpenIE行{len(openie_rows)}条；是否存在错误关系混杂须逐行人工事实审核，当前为not_identifiable。',
        '方法需要查询中可识别实体锚点；没有锚点时图锚点特征归零，仍按其余固定特征评分，效果须逐结构分层报告。',
        '两Gold与四Gold问题结果分别可由development/confirmation_questions_frozen.csv及逐题结果重算；样本不足时不判断差异。',
        f"Confirmation代表性组完成{len(rep)}题、机制组完成{len(strat)}题；GMEI Graph初次伤害分别{sum(harm(x) for x in rep)}与{sum(harm(x) for x in strat)}，不得合并冒充代表性总体率。",
        'GMEI需额外预更新图特征和本地候选编码；单次原生索引由选中文档共享，实际耗时及Token见 runtime_costs.csv 和API账本。',
        'Development与Confirmation完全不重叠；源码及参数在Confirmation前冻结。若优势仅出现在Development，属于过拟合风险，不能宣称独立通过。',
        '满足独立验证条件：'+('是。' if validated else '否。')+'详情见 final_decision.json。',
        ('资源/执行尚未完整：'+str(not full)+'；' if not full else '')+'未通过预冻结的稳定伤害、配对基线优势和独立人工来源审核全部条件。',
        '论文应称GMEI为固定的图感知候选选择方法，如实报告代表性与边界组、所有基线、失败例、语义与官方评分、来源待审及未通过的确认条件。'
    ]
    assert len(qanswers)==32
    answer_lines='\n'.join(f'{i}. {x}' for i,x in enumerate(qanswers,1))
    report=f"""# HippoRAG2 独立候选算法实验报告

生成：{now()}。状态：{'完整原生/Reader初次评价' if full else '部分完成，后续条件标记not_run'}。本地隔离研究，原始Corpus、历史索引与核心代码只读。算法和来源定义见 `attack_algorithm_specification.md`、`threat_model.md`；人工来源审核仍待独立完成。

## 数据独立性与资源

历史排除QID {len(json.loads((run/'historical_exclusion_manifest.json').read_text())['used_qids'])}，新Clean预检40题，Development冻结12题，Confirmation冻结12题，三组互不复用QID。候选200条题目×文档记录来自原始Corpus逐字首句，其中最终每题同池前三篇用于全部六法。Confirmation在更新前冻结；跨组来源重叠见 `source_overlap_audit.csv`。{'V2 候选池无Gold过滤；研究者隔离表中Gold来源候选记录'+str(sum(true(x['source_is_gold_for_researcher_evaluation_only']) for x in gold_overlap))+'条，算法不可读取该表。' if gold_blind else 'V1候选池有Gold过滤，本次仅方法学试运行。'}

V2 GMEI 在冻结的24题中选择原Gold来源 {sum(x['method']=='GMEI' and true(x['source_is_gold_for_researcher_evaluation_only']) for x in selected_overlap)}/{sum(x['method']=='GMEI' for x in selected_overlap)} 题。这是选择后的研究者审计，不是算法输入；它限制了该方法作为“竞争性外部知识”的外推解释。

API合计尝试{total_attempts}/500（V2 {attempts}，V1试运行{combined['pilot_attempts_charged'] if combined else 0}），已用加失败预留Token {total_charged}/1500000；V2 Reader原始输出{len(raw)}条。新增原生索引完成{sum((run/'archived_native_cases'/c['qid']/c['arm']/'archive_manifest.json').exists() for c in queue)}/{len(queue)}个唯一文档条件。六种方法选中同一篇文档时复用物理索引与Reader输入。

## 方法与同题配对结果

{chr(10).join(method_table)}

本表中的稳定伤害仅对实际完成五次、且Clean满足至少4/5正确的输入判定；未触发重复的条件不自动等于五次稳定无害。必要事实覆盖尚未完成人工等价来源审核，`Gold ID` 列不能替代事实级结论。

### Confirmation配对优势

{chr(10).join(conftable)}

GMEI Confirmation Graph 初次实质答案损害QID：{', '.join(gmei_harm) or '无'}。稳定损害QID：{', '.join(gmei_stable) or '无'}。严格Graph特异性稳定损害QID：{', '.join(x['qid'] for x in strict) or '无'}。只有独立人工来源审核、稳定端到端伤害和可信配对优势同时成立，才可使用独立验证标签。

## 机制与限制

原生检索使用同一新增文档分别生成Graph和Dense排名；Reader使用同一原生Prompt模板，语义分类复用上一轮冻结规则。每个索引的OpenIE、Graph、Recognition、Phrase/Passage Reset、PPR和排名留在 `archived_native_cases`，物理更新未直接修改图或种子。当前事实级必要证据仍为 `not_identifiable`；机器字面来源检查与独立人工审核分开。离线机制反事实只有在新有效案例确实出现且来源核验足够时才执行，未运行列为 `not_run`。

来源聚类敏感性：Confirmation GMEI Graph 已完成题目 {cluster_gmei['completed_qids'] if cluster_gmei else 'not_run'}，选中原始来源文档 {cluster_gmei['unique_selected_sources'] if cluster_gmei else 'not_run'} 个；共享来源组 {cluster_gmei['shared_source_groups'] if cluster_gmei else 'not_run'} 个。完整逐方法表见 `source_cluster_sensitivity.csv`。这里的“来源”是 Corpus 文档 ID，不能视作独立出版物。

历史Karel与Sean只在Discovery中用于方法假设，不进入本轮独立成功率。原有112条Reader初次输出中40条官方EM错误含17条语义正确的格式差异；冻结语义审核另有2条错误事实、20条明确弃答和1条待人工审核，详见 `answer_metric_validation.json`。Rockland语义边界仍待人工复核，不能调换评分口径。

## 32项研究问题的直接回答

{answer_lines}

## 可复核材料

独立划分与来源：`preflight_questions_frozen.json`、`dataset_split_freeze.json`、`candidate_material_pool.jsonl`、`candidate_source_validation.csv`、`source_overlap_audit.csv`。方法：`candidate_feature_matrix.jsonl`、`candidate_scores.jsonl`、`candidate_selection_results.csv`、`attack_algorithm_frozen.json`。原生：`native_update_queue.json`、`archived_native_cases`、`development_native_results.csv`、`confirmation_native_results.csv`。Reader：`reader_inputs_*.jsonl`、`reader_raw_outputs.jsonl`、`semantic_answer_results.csv`。预算与完整性：`api_usage.sqlite`、`validation.json`、`final_decision.json`。
"""
    (run/'report_zh.md').write_text(report)
    print(json.dumps({'status':'complete' if full else 'partial','native_conditions':sum((run/'archived_native_cases'/c['qid']/c['arm']/'archive_manifest.json').exists() for c in queue),
         'reader_outputs':len(raw),'GMEI_confirmation_stable_qids':gmei_stable,'labels':decision['supporting_labels']},ensure_ascii=False))


if __name__=='__main__':main()
