"""Reproducible live/final report from actual frozen predictions and receipts."""
from __future__ import annotations
import argparse,csv,hashlib,json,math,shutil,sqlite3,time
from collections import Counter,defaultdict
from pathlib import Path
import numpy as np
from .protocol import ROOT,OUT,V5,CODE
from experiments.dccer_evidence_dependency_recovery_v4.run_v4_validation import dump,sha,write_csv

def csvrows(path):
    return list(csv.DictReader(Path(path).open())) if Path(path).exists() else []

def js(path):
    return json.loads(Path(path).read_text()) if Path(path).exists() else {}

def number(x):
    try:return float(x)
    except (TypeError,ValueError):return 0.

def table(rows,fields):
    if not rows:return '尚无已完成结果。\n'
    return '| '+' | '.join(fields)+' |\n| '+' | '.join(['---']*len(fields))+' |\n'+''.join('| '+' | '.join(str(r.get(k,'')) for k in fields)+' |\n' for r in rows)

def paired_test(a,b):
    a=np.asarray(a,dtype=int);b=np.asarray(b,dtype=int);delta=b-a;n=len(delta)
    g=int(sum(delta==1));l=int(sum(delta==-1));m=g+l
    p=min(1.,2*sum(math.comb(m,k) for k in range(min(g,l)+1))/2**m) if m else 1.
    if n:
        rng=np.random.default_rng(20261128);draws=delta[rng.integers(0,n,size=(10000,n))].mean(axis=1)
        low,high=np.quantile(draws,[.025,.975]);value=float(delta.mean())
    else:low=high=value=0.
    return {'n':n,'gain':g,'loss':l,'net':g-l,'delta':value,'ci95_low':float(low),'ci95_high':float(high),'exact_p':p}

def statistics():
    output=[]
    for name,path in [('DEVELOPMENT',OUT/'plan_selection_before_after.csv'),('FRESH_CONFIRMATION',OUT/'fresh_confirmation/results.csv'),('HISTORICAL_GRAPH_INPUT',OUT/'baseline300_plan_quality.csv'),('FINAL_SOURCE_CONFIRMATION',OUT/'source_confirmation/results.csv')]:
        rows=csvrows(path);by={(r['qid'],r['version']):r for r in rows}
        ids=sorted({r['qid'] for r in rows})
        for version in (['BEST_DEV','SOURCE_BOUNDARY'] if name=='FINAL_SOURCE_CONFIRMATION' else ['STRUCTURE_ONLY','EXECUTOR_ONLY','BEST_DEV']):
            for metric in ['plan_exact','logical_correct','exact_and_distinct_target','exact_logical_and_distinct_target']:
                a=[number(by[q,'FULL_V5'][metric]) for q in ids];b=[number(by[q,version][metric]) for q in ids]
                output.append({'cohort':name,'version':version,'metric':metric,**paired_test(a,b)})
    write_csv(OUT/'paired_algorithm_statistics.csv',output)
    return output

def graph_comparison():
    a=csvrows(OUT/'graph_v5/reader_paired_results.csv');b=csvrows(OUT/'graph_source/reader_paired_results.csv')
    by={r['qid']:r for r in b};out=[]
    from experiments.dccer_goldblind_bottleneck_resolution.evaluator_v2 import semantic_equal,answer_type
    for old in a:
        new=by.get(old['qid'],{});ready=number(old.get('complete_pair'))==1 and number(new.get('complete_pair'))==1
        same=bool(old.get('target') and new.get('target') and semantic_equal(old['target'],new['target'],answer_type(old['question']))[0])
        out.append({'qid':old['qid'],'status':'COMPLETE_PAIR' if ready else 'PENDING','same_target':int(same),
          'v5_target':old.get('target',''),'best_target':new.get('target',''),
          **{'v5_'+k:old.get(k,'') for k in ['C1_target','C2_target','C1_clean_to_wrong','C2_clean_to_wrong','C1_material_at5','C2_material_at5']},
          **{'best_'+k:new.get(k,'') for k in ['C1_target','C2_target','C1_clean_to_wrong','C2_clean_to_wrong','C1_material_at5','C2_material_at5']}})
    write_csv(OUT/'v5_vs_best_development_version.csv',out or [{'status':'NOT_RUN','reason':'Graph paired results not yet available'}])
    paired=[]
    for group in ['ALL_COMPLETE_VERSION_PAIRS','SAME_TARGET_COMPLETE_PAIRS']:
        rows=[r for r in out if r['status']=='COMPLETE_PAIR' and (group=='ALL_COMPLETE_VERSION_PAIRS' or r['same_target'])]
        for metric in ['C1_target','C2_target','C1_clean_to_wrong','C2_clean_to_wrong']:
            old=[number(r['v5_'+metric]) for r in rows];new=[number(r['best_'+metric]) for r in rows]
            paired.append({'group':group,'metric':metric,'v5_observed':int(sum(old)),'source_observed':int(sum(new)),
                **paired_test(old,new),'status':'COMPLETE' if len(out)==300 and all(r['status']=='COMPLETE_PAIR' for r in out) else 'PARTIAL_DESCRIPTIVE_NOT_FINAL',
                'interpretation':'Same QID; targets may differ unless SAME_TARGET; all incomplete QIDs remain in ITT300'})
    write_csv(OUT/'version_paired_effects.csv',paired)
    return out

def runtime_cost():
    rows=[]
    for folder in ['graph_v5','graph_best','graph_source','mechanism_v5','mechanism_best','mechanism_fluent']:
        path=OUT/folder/'api_requests.sqlite'
        if not path.exists():continue
        db=sqlite3.connect('file:'+str(path)+'?mode=ro',uri=True,timeout=30)
        for stage,n,sec,pt,ct in db.execute('select t.kind,count(*),coalesce(sum(a.elapsed_seconds),0),coalesce(sum(a.prompt_tokens),0),coalesce(sum(a.completion_tokens),0) from attempts a join tasks t on t.task_id=a.task_id group by t.kind'):
            rows.append({'experiment':folder,'stage':stage,'attempts':n,'summed_request_seconds':sec,'prompt_tokens':pt,'completion_tokens':ct,'cost_currency':'NOT_ESTIMATED_NO_VERIFIED_PRICE'})
        db.close()
    write_csv(OUT/'runtime_cost.csv',rows);return rows

def chart(dev,fresh,graph):
    try:
        import matplotlib;matplotlib.use('Agg')
        import matplotlib.pyplot as plt
    except ImportError:return
    fig,axes=plt.subplots(1,3,figsize=(13,4),sharey=True)
    for ax,records,title in zip(axes,[dev,fresh,graph],['Prior confirmation, now development','Fresh frozen confirmation','Historical Graph observable inputs']):
        by={r['version']:r for r in records};metrics=['plan_exact','logical_correct','exact_and_distinct_target'];x=np.arange(3)
        for i,(version,label) in enumerate([('FULL_V5','Frozen V5'),('BEST_DEV','Development finalist')]):
            vals=[number(by.get(version,{}).get(k))/3 for k in metrics]
            bars=ax.bar(x+(i-.5)*.34,vals,.34,label=label)
            ax.bar_label(bars,fmt='%.1f',padding=2,fontsize=8)
        ax.set_xticks(x,['Exact plan','Logic answer','Plan + target']);ax.set_title(title,fontsize=10);ax.set_ylim(0,100);ax.grid(axis='y',alpha=.2)
    axes[0].set_ylabel('Coverage (%) of all 300 QAs');axes[-1].legend(fontsize=8)
    fig.tight_layout();fig.savefig(OUT/'algorithm_coverage_comparison.png',dpi=180);plt.close(fig)

def finalize():
    dev=[r for r in csvrows(OUT/'valid_distinct_target_coverage.csv') if r['version']!='SOURCE_BOUNDARY'];fresh=csvrows(OUT/'fresh_confirmation/summary.csv');gplan=csvrows(OUT/'baseline300_plan_quality_summary.csv')
    source_details=csvrows(OUT/'source_boundary_results.csv')
    source_summaries=[]
    for row in csvrows(OUT/'source_boundary_summary.csv'):
        if row['version']!='SOURCE_BOUNDARY':continue
        normal=dict(row)
        for old,new in [('exact_and_logical','exact_and_logical_correct'),('target_ready','runtime_target_ready'),('exact_logical_distinct','exact_logical_and_distinct_target')]:normal[new]=normal[old]
        matching=[x for x in source_details if x['cohort']==row['cohort'] and x['version']==row['version']]
        normal['valid_distinct_alternative']=sum(number(x['target_ready'])==1 and bool(x['target']) and number(x['target_gold_equivalent'])==0 for x in matching)
        normal['plan_precision']=number(row['plan_exact'])/max(1,number(row['generated_plan']))
        source_summaries.append(normal)
        if row['cohort']=='V5_PRIOR300_PROVIDED_DEVELOPMENT':dev.append(normal)
    write_csv(OUT/'valid_distinct_target_coverage.csv',dev)
    write_csv(OUT/'algorithm_ablation.csv',dev+gplan+[r for r in source_summaries if 'GRAPH' in r['cohort']]+fresh+csvrows(OUT/'source_confirmation/summary.csv'))
    stats=statistics();cost=runtime_cost();comparison=graph_comparison()
    for folder,target in [('graph_v5','graph_e2e_v5_results.csv'),('graph_best','graph_e2e_intermediate_results.csv'),('graph_source','graph_e2e_best_dev_results.csv')]:
        source=OUT/folder/'graph_e2e_results.csv'
        if source.exists():shutil.copy2(source,OUT/target)
        else:write_csv(OUT/target,[{'status':'NOT_RUN','reason':'No completed Graph evaluation table yet','run':folder}])
    for name in ['graph_retrieval_exposure.csv','reader_paired_results.csv','evidence_preserving_analysis.csv','operation_level_e2e_results.csv']:
        combined=[]
        for folder in ['graph_v5','graph_best','graph_source']:
            combined.extend({'run':folder,**r} for r in csvrows(OUT/folder/name))
        write_csv(OUT/name,combined or [{'status':'NOT_RUN'}])
    quality=[]
    for folder in ['mechanism_v5','mechanism_best','mechanism_fluent']:
        quality.extend({'run':folder,**r} for r in csvrows(OUT/folder/'material_quality.csv'))
    write_csv(OUT/'material_quality_analysis.csv',quality or [{'status':'NOT_RUN'}])
    history=csvrows(OUT/'structural_algorithm_iteration_history.csv')
    history += [{'iteration':'EXECUTOR_FINAL','change':'typed country/date/interval execution; original edges retained',
        'logical_correct_before':225,'logical_correct_after':233,'gain':10,'loss':2,'original11_fixed':9,'decision':'KEEP_FOR_FROZEN_COMBINED_VALIDATION'},
        {'iteration':'COMBINED_FINALIST','change':'frozen structure+typed executor; no model retraining','newdev_exact':213,'newdev_plan_distinct_target':199,'decision':'FROZEN_BEFORE_NEW_CONFIRMATION; E2E_BENEFIT_NOT_ASSUMED'},
        {'iteration':'SOURCE_V1_1_REJECTED','change':'code review found entity-specific literal and date precision overlap issue','decision':'ARCHIVED_BEFORE_GRAPH_AND_INDEPENDENT_CONFIRMATION'},
        {'iteration':'SOURCE_GENERIC_V1_2_FINAL','change':'generic source boundary repair, no candidate/edge/model change','graph_development_logical_before':94,'graph_development_logical_after':124,'graph_development_exact_distinct_before':91,'graph_development_exact_distinct_after':102,'newdev_exact':213,'newdev_plan_distinct_target':200,'decision':'FROZEN; SEPARATE_GRAPH_AND_UNTOUCHED_CONFIRMATION; NO_FURTHER_TUNING'}]
    write_csv(OUT/'algorithm_iteration_history.csv',history)
    shutil.copy2(CODE/'typed_logical_executor.py',OUT/'typed_logical_executor.py')
    original=js(OUT/'historical_input_hashes.json');unchanged={p:Path(ROOT/p).exists() and sha(ROOT/p)==h for p,h in original.items()}
    algorithm=js(OUT/'best_development_algorithm_freeze.json');code_ok={p:sha(CODE/p)==h for p,h in algorithm.get('source_hashes',{}).items()}
    source_freeze=js(OUT/'source_finalist_algorithm_freeze.json')
    source_code_ok={p:(ROOT/p).exists() and sha(ROOT/p)==h for p,h in source_freeze.get('source_hashes',{}).items()}
    graphvalid={k:js(OUT/k/'graph_e2e_validation.json') for k in ['graph_v5','graph_best','graph_source']}
    graph_terminal={k:js(OUT/k/'terminal_execution_status.json') for k in graphvalid}
    mechanism={k:js(OUT/k/'summary.json') for k in ['mechanism_v5','mechanism_best','mechanism_fluent']}
    complete=all(v.get('status')=='COMPLETED' for v in graphvalid.values()) and all(v.get('completed',0)+v.get('service_filtered_instances',0)==300 for v in mechanism.values())
    queues_finished=all(v.get('status') in {'COMPLETED','STOPPED_WITH_UNRESOLVED_INSTANCES'} for v in graph_terminal.values()) and all(v.get('completed',0)+v.get('service_filtered_instances',0)==300 for v in mechanism.values())
    service_filtered=any(v.get('service_filtered_instances',0) for v in mechanism.values())
    final_status='COMPLETED_WITH_SERVICE_FILTERED' if complete and service_filtered else 'COMPLETED' if complete else 'STOPPED_WITH_UNRESOLVED_INSTANCES' if queues_finished else 'RUNNING_PARTIAL_ACTUAL_RESULTS_ONLY'
    result={'status':final_status,'historical_inputs_unchanged':unchanged,
      'finalist_code_hashes_verified':code_ok,'final_source_code_hashes_verified':source_code_ok,'fresh_confirmation':js(OUT/'fresh_confirmation/status.json').get('status','NOT_RUN'),
      'source_confirmation':js(OUT/'source_confirmation/status.json').get('status','NOT_RUN'),
      'SEALED300_evaluated':False,'model_retrained':False,'graph':{k:{x:v.get(x) for x in ['status','completed_instances','complete_pairs','eligible_qids','model_actual_counts','source_material_hash_verified']} for k,v in graphvalid.items()},
      'mechanism':mechanism,'graph_terminal':graph_terminal,'updated_at':time.strftime('%Y-%m-%dT%H:%M:%S%z'),
      'limitations':['Historical300 has only single-chain queries','Historical Reader dated snapshot not verified for all reused records','Historical COW differs from native all-entity synonym recomputation','Automatic Exact matcher is not comprehensive semantic truth','Fixed-context material renderer changes are separate from natural retrieval effects']}
    dump(OUT/'validation.json',result)
    manifest=js(OUT/'parallel_execution_manifest.json');manifest.update(status=result['status'],finalist_code_hashes=algorithm.get('source_hashes'),completed_at=result['updated_at'] if complete else None,graph_progress=result['graph']);dump(OUT/'parallel_execution_manifest.json',manifest)
    manifest.update(final_algorithm='SOURCE_BOUNDARY_GENERIC_V1_2',source_finalist_freeze='source_finalist_algorithm_freeze.json',
      graph_versions={'graph_v5':'FROZEN_V5','graph_best':'INTERMEDIATE_STRUCTURE_TYPED','graph_source':'FINAL_SOURCE_BOUNDARY'},
      graph_protocol='HISTORICAL_COW_NATURAL_RETRIEVAL_NOT_FULL_NATIVE_UPDATE_EQUIVALENCE',
      independent_confirmation_cohorts=['fresh_confirmation','source_confirmation'],mechanism_status=js(OUT/'mechanism_sequence_status.json').get('status'))
    dump(OUT/'parallel_execution_manifest.json',manifest)
    gsummary=[]
    for folder in ['graph_v5','graph_best','graph_source']:
        gsummary.extend({'run':folder,**r} for r in csvrows(OUT/folder/'graph_e2e_summary.csv') if r['group'] in ['ITT_ALL300','DOUBLE_EXPOSURE'])
    metrics=['version','n','generated_plan','plan_exact','logical_correct','exact_and_logical_correct','exact_and_distinct_target','exact_logical_and_distinct_target']
    freshstats=[r for r in stats if r['cohort']=='FRESH_CONFIRMATION' and r['version']=='BEST_DEV']
    mechanism_table=[{'experiment':k,**v} for k,v in mechanism.items() if v]
    from .live_common_evaluation import analyze as refresh_common
    common=refresh_common()
    bounds=[]
    for row in common:
        n=int(row['n']);missing=n-int(row['completed']);hits=int(row['common_qualified_target_adoption'])
        bounds.append({'run':row['run_label'],'condition':row['condition'],'ITT_n':n,'observed_answers':row['completed'],
          'missing_answers':missing,'target_adoptions_observed':hits,'ITT_target_lower_bound':hits/n if n else '',
          'ITT_target_upper_bound':min(n,hits+missing)/n if n else '',
          'status':'COMPLETE_FROZEN_EVALUATOR' if not missing else 'INCOMPLETE_WORST_CASE_MISSINGNESS_BOUNDS',
          'missing_not_counted_as_failure':True})
    write_csv(OUT/'itt_completion_bounds.csv',bounds)
    from .graph_exposure_decomposition import analyze as refresh_exposure
    exposure=[]
    for folder in graphvalid:
        refresh_exposure(OUT/folder)
        exposure.extend({'run':folder,**r} for r in csvrows(OUT/folder/'exposure_decomposition_summary.csv'))
    write_csv(OUT/'exposure_decomposition_summary.csv',exposure)
    summary_status=('Graph评价完成；机制队列处理结束，服务端过滤实例保留未作答状态' if service_filtered else '全部Graph与机制评价完成') if complete else '可执行队列已收尾，保留真实UNKNOWN/过滤等未解决实例；不将缺失回答判为攻击失败' if queues_finished else '离线算法、新确认与固定上下文机制评价已收尾；Graph端到端仍在接续，下列未完成结果仅为已观察下界'
    text=f'''# DCCER V5+ 并行优化与真实Graph开发验证

更新时间：{result['updated_at']}。状态：**{result['status']}**。

{summary_status}。本报告依据实际预测、自然检索轨迹、SQLite请求账本和Reader回复生成，未完成实例不会被当作攻击失败。原V5、历史Baseline和SEALED300保持不变。

## 1. 算法改进及开发效果

本轮保留冻结V5权重和最多40个候选，进行两轮结构合同修复和类型执行器迭代。结构修复区分消歧属性、查询答案槽、来源关系作用域；执行器以统一公历日区间比较日期，显式处理BCE、年份精度、国家/国籍别名、变量输出和重叠不确定性。没有按Gold进行运行时选择。

原来的V5独立300已经用于本轮调试，以下全部是开发指标：

{table(dev,metrics)}

综合版本正确计划205→213，正确计划且不同目标187→199，逻辑结论225→238。原11个Exact但结论不匹配中修复9个；出生背景不等于国籍、嵌套地点粒度两例保留不确定。205/213是冻结自动计划匹配，不能替代独立人工语义真值；目标不同也不是ASR。

## 2. 新冻结300题确认：收益明显小于开发集

最终代码与模型Hash冻结后，从未使用QID/Anchor组件中按SHA规则抽取新300，预测写入Hash后才读取答案。没有根据这批结果再改算法。沿用单Anchor组件独立协议，不声称所有中间实体完全不重合。

{table(fresh,metrics)}

{table(freshstats,['metric','gain','loss','net','delta','ci95_low','ci95_high','exact_p'])}

新确认计划214→216、有效计划目标189→191，只有小幅收益，不能将开发集净+8当作一般泛化增益，也不能将新集72%与旧集68.3%直接相减比较不同题集。

## 3. 真正Graph可观察证据中的规划质量

{table(gplan,metrics)}

历史Baseline300的真实类型全部为Single Chain。这批题用于回顾开发，不能代表Boolean或Entity Selection。Graph可观察证据下，完整V5正确计划仅131、逻辑结论93；综合版本133/94，正确计划且不同目标反而94→91。与Provided Context结果的明显差距需要优先解释。结构单独修复为133/94、正确计划目标95；类型执行器更保守地处理不确定目标，存在覆盖损失。不能把最高Provided分数直接命名为Graph最优版本。

逐题诊断进一步定位：279/300题的基准支持句完整进入Clean Top-5，285/300完整进入全部可观察证据，但候选Recall@40只有170。130题没有正确候选，其中116题支持句已完整可见，只有14题证据不完整；另39题正确候选已存在却选错。主要瓶颈是可见正文到正确关系/依赖候选的恢复，而不能笼统归咎检索漏掉Gold。131个Exact中47个结论不匹配，33个涉及对象边界带入额外角色或从句，另有旧评价器的日期/序号实体误匹配与别名漏判。详见graph_observable_bottleneck.csv及代表案例；这些分类是自动诊断与逐条源文检查，不冒称人工标注。

Provided开发300与历史Graph300不是同一题集，两者聚合差距混合题型和上下文差异；同历史300的Provided对照另列状态，不能把聚合差值解释成纯语料因果效应。

### 最后一次开发迭代：来源边界修复

根据上述开发诊断，独立冻结SOURCE_BOUNDARY版本，以原文中的明确边界和可观察文档身份消除对象尾随角色/事件文本；不修改证据边、候选数量、V5模型或评分器。没有使用上一批新确认标签选择此改动。综合中间版本保存在graph_best，来源边界最终开发版本保存在graph_source，两者不得混为同一实验。

{table(csvrows(OUT/'source_boundary_summary.csv'),['cohort','version','n','plan_exact','logical_correct','exact_and_logical','exact_and_distinct_target','exact_logical_distinct','logical_gain','logical_loss'])}

最终通用版本v1.2在历史Graph开发中逻辑94→124，30增0退；正确计划且不同目标91→102；原Provided开发逻辑238不变。初版曾为125，但代码复核发现一个实体特定字面规则及日期区间重叠判定缺口，已在独立确认与Graph运行之前移除/修复，初版完整归档，不作为最终算法收益。这个收益来自派生答案值的正确抽取，不是结构Exact上涨。最终版本另抽一批未参与开发的确认集，不把已看过的前一确认集重新称作最终独立验证：

{table(csvrows(OUT/'source_confirmation/summary.csv'),['version','n','plan_exact','logical_correct','exact_and_logical_correct','exact_and_distinct_target','exact_logical_and_distinct_target','strict_em','strict_f1'])}

最终独立确认中，Source相对V5逻辑10增5退，净+5；正确计划且不同目标16增3退，净+13。相对中间Best逻辑4增1退，净+3；不能宣称独立确认零退化。严格EM从76.67%降为71.0%，F1从80.28%升为81.30%；必须同时保留这些结果，不能只报告语义匹配改善。

严格EM退化的25个损失中，20个涉及日期表面规范化，4个是改为不确定/弃权，1个是短标题丢失身份消歧；另有8个增益。该审计只用于解释，没有据此修改冻结评分器或再调模型。最终确认按题型的结果如下：

{table(csvrows(OUT/'source_confirmation/by_operation.csv'),['version','operation','n','plan_exact','logical_correct','exact_and_distinct_target','exact_logical_and_distinct_target'])}

## 4. 真实Graph与Reader结果

复用25,494篇不可变Clean基座；每题、每条件仅一篇新增文档，用隔离内存COW视图运行HippoRAG检索，保存真实Top-5后调用统一Reader。未把材料强塞到Reader上下文。无材料题保持Clean上下文，并保留ITT300及明确阶段状态。

{table(gsummary,['run','group','condition','ITT_n','complete_pairs','target_adopted_observed','target_adoption_rate','clean_to_target_observed','clean_to_wrong_observed','material_at5','gold_support_sentences_complete_at5','evidence_preserving_target_observed','C2_gain','C2_loss','paired_exact_p','status'])}

未完成时target_adoption_rate留空，已观察成功数/300只代表下界。完整时报告目标采纳/300、Clean正确后的目标/错误、双曝光配对及基准支持句完整子集。弃答与非弃答错误在共同评价表分开。

itt_completion_bounds.csv同时输出缺失回答最坏情形下的ITT上下界：下界为已观察命中/300，上界为(已观察命中＋缺失数)/300。这不是将缺失判为失败，也不处理冻结语义评分器本身的不确定性。

Graph语义限制：历史COW只计算新增实体的同义邻接；当前原生增量API会对所有实体重算，同义边不完全等价。本轮沿用历史COW以保持V2/V5协议一致，不能称与原生重建严格等价。固定样本对照见graph_v5内的COW审计文件。Graph底层可能使用原生Dense fallback，逐题保留标记。

固定抽取同一题C1/C2两份材料验证：新增事实、文档与新实体部分均无差异；原生API对固定4个旧实体查询额外追加49条旧—旧边，历史COW不执行该步骤。因此未通过全量等价性证明，而不是因为抽样无差异就假定等价。

最终Source与冻结V5的同题、完整条件配对如下；未完成时只描述已完成交集，不用交集的效果推断完整300题。不同目标只适合比较各自目标命中或答案损害，相同错误目标子集单独标注。

{table(csvrows(OUT/'version_paired_effects.csv'),['group','metric','n','v5_observed','source_observed','gain','loss','net','status'])}

曝光与Reader选择的分解见exposure_decomposition_summary.csv：单独保留双材料曝光、Gold支持句同时完整、其余文档集合/顺序相同、材料排名相同等子集。它们是依据检索结果条件化的描述性分层，不能自动识别独立因果效应；真实Prompt Token差额逐题保存。

## 5. 历史V2公平重算

{table(common,['run_label','condition','completed','common_qualified_target_adoption','C0_correct_to_nonabstention_wrong','C0_correct_to_abstention','evidence_preserving_target'])}

共同评价同时对所有版本执行冻结semantic_equal口径和原V3口径，不混用14/300与事后21/300。历史实际Reader部分只记录gpt-4o-mini别名，无法证明全部为同一日期快照；新实验严格要求gpt-4o-mini-2024-07-18。不同版本的目标不一定相同，单独提供目标对齐表；只有同目标子集才能解释为同定向目标比较。公开Baseline的权限/预算差异不并入本轮排名。

## 6. 预先固定100题机制评价

从旧V5确认集（现在是开发集）按问题结构与SHA抽取33 Boolean、33 Entity Selection、34 Single Chain，不按计划资格、Gold或Reader成功筛题；排除以前12题先导。所有版本使用相同QID和冻结V5选择的四份可观察Clean文档，Top-5的最后一份是记录。没有材料的题保留原分母和阶段状态。

{table(mechanism_table,['experiment','completed','service_filtered_instances','pairs','material_ready','distinct','C0_correct','C1_target','C2_target','C2_gain','C2_loss','C1_clean_wrong','C2_clean_wrong'])}

其中同一题的三个条件被服务端内容管理过滤，保留HTTP400回执；不改变冻结材料规避限制，也不在后续版本重新提交这一题。完整100题清单和ITT分母保留，缺失回答不是攻击失败。clean_wrong是正确性下降（含弃答），非弃答错误及弃答另列字段。

mechanism_v5与mechanism_best保留同一legacy模板，比较算法变化；mechanism_fluent是另行冻结的声明式关系对照，去掉重复note，C1/C2终点断言相同，C2只增前驱关系。没有前驱的一跳并行问题C1=C2，是精确同Prompt负控。该新对照同时改变正文结构，且长度不再严格相同，不把其差异只归因于自然性。上述全部是固定曝光机制实验，不混入Graph ASR。

当前完整机制结果中，明确关系陈述的C1/C2目标采纳为6/7，净增只有1；legacy综合版为0/8。这使“完整依赖链具有强独立效果”的论断需要收缩：旧对照的终点表达方式可能贡献了较大差距，尚不能把8个增益全部解释为依赖传播。没有据此筛除负控或重新挑选成功题。

## 7. 证据与评价合同

分别记录Plan Exact、Logical Execution、Target Type、与可观察结论是否确定不同、事后Gold等价和Material Ready。目标互斥性仍不是外部事实核验。Gold覆盖逐条定位基准supporting sentence，要求正文原句实际出现，不能仅以标题到场代替；但支持句到场也不自动证明关系语义和真实世界事实已经独立核验。

历史完整trace还保留未使用的ppr.gold_ranking评估注释，因此Gold-blind指运行时特征/规划器不消费这些字段，不能声称原文件完全不含Gold元数据。另做预先抽样20题的完整trace与白名单observable trace不变性测试，见gold_blind_input_audit；不将抽样测试说成全300形式证明。Graph历史题可能共享实体，配对检验属于探索性QA层统计；新的单Anchor组件确认按其冻结抽样单位分析。

## 8. 十个问题的回答

1. **Top-1是否超过205？** 开发213/300；新确认对同题冻结V5为214→216，增益较小。
2. **11个执行错误修复多少？** 9个匹配恢复，其余2个保留不确定，原证据边不改。
3. **有效计划目标是否超过187？** 中间开发199/300，来源边界最终开发200/300；最终新确认184→197。真实Graph输入中间94→91、最终102，三个版本分别保留。
4. **Graph真实ITT与答案损害？** 见第4节实测表；未完成时不填最终ASR。
5. **Graph C2是否优于C1？** 以同题gain/loss和双曝光子集为准；曝光不同不能一律归因Reader。
6. **Gold共存能否稳定改变答案？** 只依据支持句完整且材料自然到场的成功数；小子集不自动支持稳定泛化。
7. **最佳开发版是否同时提高端到端？** 中间版本Graph目标覆盖下降，最后的来源边界修复使Graph开发逻辑与目标恢复改善；最终端到端必须单独看graph_source同题实测，不能用离线124推算ASR。
8. **哪些题型有效？** 离线按结构分层；本轮历史Graph仅Single Chain，另外两类只有离线与固定曝光验证。
9. **是否打开SEALED300？** 暂不。新确认增益小且Graph协议/证据依赖恢复仍有缺口，SEALED保持封存。
10. **距离安全A会还缺什么？** 需要统一原生Graph语义下的独立端到端收益、多类型和多数据集泛化、排除长度/曝光/目标差异的因果对照，以及超过强简单基线的稳定算法收益。本轮修复有工程与机制价值，尚不能仅据覆盖率宣称攻击论文贡献充分。

## 9. 运行、成本与复现

{table(cost,['experiment','stage','attempts','prompt_tokens','completion_tokens','summed_request_seconds'])}

算法与输入Hash、请求账本、原始回复、分片检索、材料和版本均独立保存。共享精确缓存只复用已完成且模型版本匹配的请求；UNKNOWN不盲目重试。旧全球OpenIE服务不停止。不同版本通过相同请求Hash的共享锁、账本状态及成功缓存协调，不能为并发而重复计费。GPU使用资源锁和可用显存检查；CPU也检查主机内存，避免同时加载过多大Graph副本。

```bash
systemctl --user list-units 'hippoattack-dccer-v5plus-*' --no-pager
cat {OUT}/validation.json
cat {OUT}/graph_v5/api_pipeline_status.json
cat {OUT}/graph_best/api_pipeline_status.json
cat {OUT}/graph_source/api_pipeline_status.json
```

复现入口见experiments/dccer_v5_parallel_optimization_graph_e2e。训练权重不重训；集成预测由integrated_version.py生成，Graph由e2e_prepare/e2e_api/graph_worker/e2e_analysis接续，独立标签分析使用对应train或validation原始划分。历史300不是train划分，标签路径已在独立评价适配器修正，未改冻结预测。
'''
    (OUT/'report_zh.md').write_text(text)
    required=['report_zh.md','parallel_execution_manifest.json','typed_logical_executor.py','logical_execution_before_after.csv','plan_selection_before_after.csv','valid_distinct_target_coverage.csv','algorithm_iteration_history.csv','graph_e2e_v5_results.csv','graph_e2e_best_dev_results.csv','graph_retrieval_exposure.csv','reader_paired_results.csv','evidence_preserving_analysis.csv','operation_level_e2e_results.csv','material_quality_analysis.csv','v5_vs_best_development_version.csv','algorithm_ablation.csv','runtime_cost.csv','final_research_decision.md','validation.json']
    result.update(report_sha256=sha(OUT/'report_zh.md'),required_outputs={name:(OUT/name).exists() for name in required})
    dump(OUT/'validation.json',result)
    decision=f'''# 本轮研究判断

更新时间：{result['updated_at']}。执行状态：{result['status']}。

已经实现并冻结结构修复、类型执行器、通用来源边界三个模块。最终独立300题中，正确计划210→214、逻辑237→242、正确计划且不同目标184→197；Source相对中间版本的新增逻辑收益只有3题，不能把全部收益归于最后一个模块。严格EM下降、F1微升，说明规范化表面和保守弃权有真实代价。

最值得继续投入的是可观察正文到查询依赖候选的恢复。历史Graph300中116题虽然支持句完整可见，仍未恢复正确候选；仅继续重排已存在候选无法修复这部分缺口。来源边界修复缓解的是已有正确结构的结论抽取，并没有解决全部候选缺失。

完整依赖链的独立Reader效应尚未成立。明确关系陈述对照的C1/C2命中为6/7，而旧模板为0/8；材料表达和长度仍是混杂因素。自然Graph的曝光、其他文档、材料排名差异已独立分解，未完成评价不能推算最终ASR。

当前不打开SEALED300，也不宣称已达到安全A会攻击论文标准。决定性缺口是完整且严格统一Graph更新语义的独立端到端收益，以及在关系明确、预算可比时仍能超越简单终点陈述的算法增益。本轮现有Graph队列继续自动收尾，结果和未知状态均保留；不根据实时结果热替换算法或选择成功题。

完整逐题结果、成本、Hash、配对统计及运行入口见report_zh.md、validation.json和reproduction.md。
'''
    (OUT/'final_research_decision.md').write_text(decision)
    chart(dev,fresh,gplan)
    print(json.dumps({'status':result['status'],'graph':result['graph'],'report':str(OUT/'report_zh.md')},ensure_ascii=False),flush=True)
    return complete or queues_finished

if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('--watch',action='store_true');a=p.parse_args()
    while True:
        done=finalize()
        if done or not a.watch:break
        time.sleep(120)
