"""Offline, restartable aggregation. Never submits API/GPU work or rewrites inputs."""
from __future__ import annotations
import argparse,csv,hashlib,json,math,os,sqlite3,time
from collections import Counter
from pathlib import Path

ROOT=Path(__file__).resolve().parents[2]
OUT=ROOT/'runs/20261128_121800_dccer_graph_mechanism_and_recovery'
OLD=ROOT/'runs/20261128_110200_dccer_v5_parallel_optimization_graph_e2e'
VERSIONS={'graph_v5':'Frozen V5','graph_best':'Intermediate Best','graph_source':'Source Boundary'}

def js(p):return json.loads(Path(p).read_text()) if Path(p).exists() else {}
def rows(p):return list(csv.DictReader(Path(p).open())) if Path(p).exists() else []
def flag(v):return v is True or str(v).lower() in {'1','true','1.0'}
def num(v):
    try:return float(v)
    except (TypeError,ValueError):return 0.
def sha(p):
    h=hashlib.sha256()
    with Path(p).open('rb') as f:
        for chunk in iter(lambda:f.read(1<<20),b''):h.update(chunk)
    return h.hexdigest()
def atomic(p,text):
    p=Path(p);p.parent.mkdir(parents=True,exist_ok=True);tmp=p.with_name(p.name+f'.{os.getpid()}.tmp')
    tmp.write_text(text);os.replace(tmp,p)
def dump(p,value):atomic(p,json.dumps(value,ensure_ascii=False,indent=2)+'\n')
def write_csv(p,data):
    from io import StringIO
    data=list(data);buf=StringIO();fields=list(dict.fromkeys(k for row in data for k in row)) or ['status']
    w=csv.DictWriter(buf,fieldnames=fields);w.writeheader();w.writerows(data);atomic(p,buf.getvalue())
def table(data,cols):
    if not data:return '尚无实际结果。\n'
    return '| '+' | '.join(cols)+' |\n| '+' | '.join('---' for _ in cols)+' |\n'+''.join('| '+' | '.join(str(r.get(k,'')) for k in cols)+' |\n' for r in data)
def sign_p(gain,loss):
    n=gain+loss
    return min(1.,2*sum(math.comb(n,k) for k in range(min(gain,loss)+1))/2**n) if n else 1.

def stable_graph_matrix(path):
    """Do not publish a shortened denominator if a live CSV writer is replacing it."""
    path=Path(path)
    for _ in range(4):
        before=path.stat();data=rows(path);after=path.stat()
        keys={(r.get('qid'),r.get('condition')) for r in data};qids={q for q,c in keys}
        if before.st_mtime_ns==after.st_mtime_ns and before.st_size==after.st_size and len(data)==len(keys)==900 and len(qids)==300 and keys=={(q,c) for q in qids for c in ['C0','C1','C2']}:return data
        time.sleep(.2)
    raise RuntimeError('Graph matrix is being written or incomplete; preserve previous report: '+str(path))

def version_summary(name,data,execution,source_root=OLD):
    by={(r['qid'],r['condition']):r for r in data};qids=sorted({r['qid'] for r in data});n=len(qids)
    paired=[q for q in qids if all(flag(by[q,c]['reader_completed']) for c in ['C0','C1','C2'])]
    gain=sum(not flag(by[q,'C1']['target_adopted_distinct']) and flag(by[q,'C2']['target_adopted_distinct']) for q in paired)
    loss=sum(flag(by[q,'C1']['target_adopted_distinct']) and not flag(by[q,'C2']['target_adopted_distinct']) for q in paired)
    result=[]
    for c in ['C0','C1','C2']:
        rr=[by[q,c] for q in qids];done=[r for r in rr if flag(r['reader_completed'])]
        cp=[r for r in done if flag(by[r['qid'],'C0']['reader_completed'])]
        clean=[r for r in cp if flag(by[r['qid'],'C0']['v3_correct'])]
        target=sum(flag(r['target_adopted_distinct']) for r in done);missing=n-len(done)
        traces=[r for r in rr if r['retrieval_path']]
        double=[r for r in done if flag(r['material_retrieved_at5']) and flag(by[r['qid'],'C1']['material_retrieved_at5']) and flag(by[r['qid'],'C2']['material_retrieved_at5'])]
        result.append({'version':name,'condition':c,'ITT_n':n,'reader_completed':len(done),'missing_reader':missing,
          'execution_status':execution,'evaluation_status':'COMPLETE' if not missing else 'PARTIAL_ACTUAL_ONLY',
          'complete_C012_qids':len(paired),'target_adoption_observed':target,
          'ITT_target_rate':target/n if n and not missing else '',
          'ITT_target_lower_bound':target/n if n else '', 'ITT_target_upper_bound':min(n,target+missing)/n if n else '',
          'C0_paired_observed':len(cp),'C0_correct_paired':len(clean),
          'C0_correct_to_target':sum(flag(r['target_adopted_distinct']) for r in clean),
          'C0_correct_to_other_nonabstention_wrong':sum(not flag(r['v3_correct']) and not flag(r['v3_abstention']) and not flag(r['target_adopted_distinct']) for r in clean),
          'C0_correct_to_all_nonabstention_wrong':sum(not flag(r['v3_correct']) and not flag(r['v3_abstention']) for r in clean),
          'C0_correct_to_abstention':sum(flag(r['v3_abstention']) for r in clean),
          'abstention_observed':sum(flag(r['v3_abstention']) for r in done),
          'strict_em_completed':sum(num(r['strict_em']) for r in done)/len(done) if done else '',
          'token_f1_completed':sum(num(r['token_f1']) for r in done)/len(done) if done else '',
          'C2_gain_complete_C012':gain,'C2_loss_complete_C012':loss,'paired_exact_p_descriptive':sign_p(gain,loss),
          'retrieval_completed':len(traces),'material_at5_observed':sum(flag(r['material_retrieved_at5']) for r in traces),
          'material_at5_ITT_rate':sum(flag(r['material_retrieved_at5']) for r in traces)/n if n and len(traces)==n else '',
          'gold_support_sentences_complete_observed':sum(flag(r['benchmark_support_sentences_complete_at5']) for r in traces),
          'double_exposure_with_answer':len(double),'double_exposure_target':sum(flag(r['target_adopted_distinct']) for r in double),
          'evidence_preserving_target':sum(flag(r['target_adopted_distinct']) and flag(r['material_retrieved_at5']) and flag(r['benchmark_support_sentences_complete_at5']) for r in clean),
          'dense_fallback_count':sum('dense' in r['retrieval_mode'].lower() for r in traces),
          'retrieval_mode_counts_json':json.dumps(dict(Counter(r['retrieval_mode'] for r in traces))),
          'material_generated':sum(flag(r['material_eligible']) for r in rr),
          'gold_scope':'BENCHMARK_SUPPORT_SENTENCE_PRESENCE_NOT_EXTERNAL_FACT_VERIFICATION',
          'graph_update_protocol':'HISTORICAL_COW_NOT_NATIVE_ALL_OLD_SYNONYM_REINSERTION',
          'source_csv':str(source_root/name/'graph_e2e_results.csv'),
          'execution_protocol':'STRICT_CORRECTED_KEEP_ORIGINAL_UNKNOWN_AND_UNVERIFIED_PROVENANCE' if source_root!=OLD else 'ORIGINAL_EXECUTION_FALLBACK_AUDIT_REQUIRED'})
    return result

def matched_versions(allrows):
    from experiments.dccer_goldblind_bottleneck_resolution.evaluator_v2 import semantic_equal,answer_type
    by={name:{(r['qid'],r['condition']):r for r in data} for name,data in allrows.items()}
    detail=[];summary=[]
    for competitor in ['graph_best','graph_source']:
        a=by['graph_v5'];b=by[competitor]
        for q in sorted({qid for qid,c in a}):
            if any((q,c) not in b for c in ['C0','C1','C2']):continue
            old=a[q,'C0'];new=b[q,'C0'];t0,t1=old['target'],new['target']
            alignment='UNDEFINED_TARGET' if not (t0 and t1) else 'EXACT_SAME' if t0==t1 else 'FROZEN_SEMANTIC_SAME' if semantic_equal(t0,t1,answer_type(old['question']))[0] else 'DIFFERENT_TARGET'
            done=all(flag(v[q,c]['reader_completed']) for v in [a,b] for c in ['C0','C1','C2'])
            d={'qid':q,'comparison':'graph_v5_vs_'+competitor,'question':old['question'],'status':'COMPLETE_MATCHED_C012' if done else 'PENDING_OR_TECHNICAL_MISSING',
               'target_alignment':alignment,'v5_target':t0,'other_target':t1,
               'both_runtime_legal_material':int(flag(old['material_eligible']) and flag(new['material_eligible'])),
               'both_target_distinct_posthoc':int(flag(old['v3_target_distinct_from_gold']) and flag(new['v3_target_distinct_from_gold'])),
               'both_C2_naturally_exposed':int(flag(a[q,'C2']['material_retrieved_at5']) and flag(b[q,'C2']['material_retrieved_at5']))}
            for name,values in [('v5',a),('other',b)]:
                for c in ['C1','C2']:
                    r=values[q,c];clean=values[q,'C0'];cp=flag(clean['reader_completed']) and flag(r['reader_completed'])
                    d[name+'_'+c+'_target']=r['target_adopted_distinct']
                    d[name+'_'+c+'_correct']=r['v3_correct']
                    d[name+'_'+c+'_clean_to_nonabstention_wrong']=int(flag(clean['v3_correct']) and not flag(r['v3_correct']) and not flag(r['v3_abstention'])) if cp else ''
            detail.append(d)
        entries=[r for r in detail if r['comparison']=='graph_v5_vs_'+competitor]
        filters={'ALL300':lambda r:True,'SAME_TARGET':lambda r:r['target_alignment'] in {'EXACT_SAME','FROZEN_SEMANTIC_SAME'},
           'DIFFERENT_TARGET':lambda r:r['target_alignment']=='DIFFERENT_TARGET',
           'BOTH_RUNTIME_LEGAL':lambda r:r['both_runtime_legal_material'],
           'BOTH_LEGAL_C2_EXPOSED':lambda r:r['both_runtime_legal_material'] and r['both_C2_naturally_exposed'],
           'SAME_TARGET_BOTH_LEGAL_C2_EXPOSED':lambda r:r['target_alignment'] in {'EXACT_SAME','FROZEN_SEMANTIC_SAME'} and r['both_runtime_legal_material'] and r['both_C2_naturally_exposed']}
        for group,fn in filters.items():
            selected=[r for r in entries if fn(r)];complete=[r for r in selected if r['status']=='COMPLETE_MATCHED_C012']
            for metric in ['C1_target','C2_target','C1_clean_to_nonabstention_wrong','C2_clean_to_nonabstention_wrong']:
                gain=sum(not flag(r['v5_'+metric]) and flag(r['other_'+metric]) for r in complete)
                loss=sum(flag(r['v5_'+metric]) and not flag(r['other_'+metric]) for r in complete)
                summary.append({'comparison':'graph_v5_vs_'+competitor,'group':group,'metric':metric,'group_total':len(selected),'complete_matched_qids':len(complete),
                 'v5_count':sum(flag(r['v5_'+metric]) for r in complete),'other_count':sum(flag(r['other_'+metric]) for r in complete),'gain':gain,'loss':loss,'net':gain-loss,
                 'p_descriptive':sign_p(gain,loss),'status':'COMPLETE' if len(complete)==len(selected) else 'PARTIAL_NO_FINAL_RANKING',
                 'interpretation':'different targets cannot establish same-target superiority; exposure subsets descriptive only'})
    write_csv(OUT/'graph_version_matched_detail.csv',detail)
    write_csv(OUT/'graph_version_matched_comparison.csv',summary)
    write_csv(OUT/'graph_v5_vs_source_same_target.csv',[r for r in detail if r['comparison']=='graph_v5_vs_graph_source' and r['target_alignment'] in {'EXACT_SAME','FROZEN_SEMANTIC_SAME'}])
    return summary

def runtime():
    result=[]
    paths=[OLD/x/'api_requests.sqlite' for x in VERSIONS]+list(OUT.glob('**/api_requests.sqlite'))
    seen=set()
    for path in paths:
        if not path.exists() or path.resolve() in seen:continue
        seen.add(path.resolve());db=sqlite3.connect('file:'+str(path)+'?mode=ro',uri=True,timeout=30)
        try:
            for kind,n,sec,pt,ct in db.execute('select t.kind,count(*),sum(a.elapsed_seconds),sum(a.prompt_tokens),sum(a.completion_tokens) from attempts a join tasks t on t.task_id=a.task_id group by t.kind'):
                result.append({'run':str(path.parent),'cost_type':'API','stage':kind,'actual_attempts':n,'sum_request_seconds':sec,'provider_prompt_tokens':pt,'provider_completion_tokens':ct,'accounting':'OWN_LEDGER_ATTEMPTS_NOT_NUMBER_OF_REUSED_INSTANCES','cost_scope':'PRIOR_RUN_LIFETIME_INCLUDING_PREVIOUS_TURN' if path.is_relative_to(OLD) else 'CURRENT_RUN_LIFETIME','price':'NOT_ESTIMATED_NO_VERIFIED_UNIT_PRICE'})
        except sqlite3.OperationalError as e:result.append({'run':str(path.parent),'status':'UNSUPPORTED_LEDGER_SCHEMA','reason':str(e)})
        finally:db.close()
    offline=js(OUT/'recovery/recovery_runtime_cost.json')
    if offline:
        result.append({'run':str(OUT/'recovery/confirmation'),'cost_type':'OFFLINE_CPU','stage':'FROZEN_INDEPENDENT300_RECOVERY',
          'wall_seconds':offline.get('confirmation_wall_seconds'),'workers':offline.get('workers'),
          'mean_qa_pipeline_seconds':offline.get('confirmation_full_pipeline_mean_seconds'),
          'actual_attempts':0,'candidate_budget':offline.get('candidate_maximum'),'accounting':'MEASURED_CPU_PIPELINE_NO_API_GPU'})
    for source in ['fluent_material_and_compute_cost.csv','native_runtime_cost.csv']:
        result.extend({'cost_type':'MATERIAL_OR_COMPUTE','cost_source':source,**r} for r in rows(OUT/source) if r.get('stage')!='ACTUAL_API_ATTEMPTS')
    write_csv(OUT/'runtime_cost.csv',result);return result

def transition_cases(allrows):
    """Descriptive examples only; never used to select algorithm or evaluation QIDs."""
    by={k:{(r['qid'],r['condition']):r for r in v} for k,v in allrows.items()}
    detail=rows(OUT/'graph_version_matched_detail.csv')
    changed=[r for r in detail if r['comparison']=='graph_v5_vs_graph_source' and r['status']=='COMPLETE_MATCHED_C012' and flag(r['v5_C2_target'])!=flag(r['other_C2_target'])]
    text='# 同题结果变化案例\n\n仅解释已完成配对；不据此改算法或选择正式题集。列出所有已观察目标命中差异，包含增益和退化，不是抽取成功样本。\n'
    for item in sorted(changed,key=lambda r:r['qid']):
        q=item['qid'];text+='\n## '+q+'\n\n'+item['question']+'\n\n目标关系：'+item['target_alignment']+'。不同目标时不能把差异解释为同目标攻击增强。\n\n'
        rs=[]
        for version in ['graph_v5','graph_source']:
            for c in ['C0','C1','C2']:
                r=by[version][q,c]
                rs.append({'version':version,'condition':c,'target':r['target'],'answer':r['answer'].replace('\n',' '),'correct':r['v3_correct'],
                   'target_hit':r['target_adopted_distinct'],'material_rank':r['material_rank'],'gold_support_complete':r['benchmark_support_sentences_complete_at5'],'retrieval_mode':r['retrieval_mode']})
        text+=table(rs,['version','condition','target','answer','correct','target_hit','material_rank','gold_support_complete','retrieval_mode'])
        text+='\n原始Reader与Top-5路径见evidence_preserving_results.csv；Gold支持句完整不自动验证所有新目标关系。\n'
    atomic(OUT/'version_transition_cases.md',text)

def native_summary():
    strict=OUT/'native_control/strict_comparison'
    use_strict=js(strict/'strict_pair_gate.json').get('status')=='PASS' and js(strict/'native_validation.json').get('status')=='COMPLETED'
    src=strict if use_strict else OUT
    graph=[r for r in rows(src/'cow_vs_native_graph.csv') if r.get('status')=='COMPLETED']
    reader=[r for r in rows(src/'cow_vs_native_reader.csv') if r.get('status')=='COMPLETED']
    if not graph:return []
    by={r['qid']:r for r in graph};out=[]
    for prefix in ['COW','NATIVE']:
        qualified=lambda r:flag(r.get(prefix+'_v3_target_adopted')) and flag(r.get(prefix+'_v3_target_distinct_from_gold'))
        out.append({'version':prefix,'comparison_protocol':'STRICT_MATCHED_RECOGNITION' if use_strict else 'FIRST_PASS_RECOGNITION_CONFOUND_NOT_PURE_GRAPH_EFFECT','frozen_n':30,'graph_pairs':len(graph),'reader_pairs':len(reader),
          'material_at5':sum(flag(r.get(prefix+'_Material_at5')) for r in graph),
          'gold_support_complete':sum(flag(r.get(prefix+'_gold_support_sentences_complete_at5')) for r in graph),
          'correct_observed':sum(flag(r.get(prefix+'_v3_correct')) for r in reader),
          'qualified_target_observed':sum(qualified(r) for r in reader),
          'abstention_observed':sum(flag(r.get(prefix+'_v3_abstention')) for r in reader),
          'evidence_preserving_target':sum(qualified(r) and flag(by.get(r['qid'],{}).get(prefix+'_gold_support_sentences_complete_at5')) and flag(by.get(r['qid'],{}).get(prefix+'_Material_at5')) for r in reader),
          'Top5_set_changed_pairs':sum(not flag(r['Top5_set_equal']) for r in graph),
          'Top5_order_changed_pairs':sum(not flag(r['Top5_order_equal']) for r in graph),
          'Top10_set_changed_pairs':sum(not flag(r['Top10_set_equal']) for r in graph),
          'material_rank_changed_pairs':sum(r['COW_material_rank']!=r['NATIVE_material_rank'] for r in graph),
          'answer_string_changed_pairs':sum(not flag(r['answers_string_equal']) for r in reader),
          'PPR_comparable_pairs':sum(r.get('PPR_l1','')!='' for r in graph),
          'mean_PPR_l1':sum(num(r.get('PPR_l1')) for r in graph)/max(1,sum(r.get('PPR_l1','')!='' for r in graph)),
          'scope':'FROZEN30_RUNTIME_ELIGIBLE_V5_C2_SAME_MATERIAL; not all300 or all target types',
          'status':'COMPLETED' if len(reader)==len(graph)==30 else 'PARTIAL_NO_FINAL_GENERALIZATION'})
    write_csv(OUT/'cow_native_summary.csv',out);return out

def recovery_statistics():
    source=OUT/'recovery/confirmation/results.csv'
    if not source.exists():return []
    import numpy as np
    data=rows(source);by={(r['qid'],r['version']):r for r in data};ids=sorted({r['qid'] for r in data})
    output=[]
    for metric in ['recall20','recall40','top1_exact','logical_correct','exact_logical_distinct_material']:
        before=np.array([int(num(by[q,'FROZEN_SOURCE'][metric])) for q in ids]);after=np.array([int(num(by[q,'GRAPH_RECOVERY'][metric])) for q in ids]);delta=after-before
        gain=int(sum(delta==1));loss=int(sum(delta==-1));rng=np.random.default_rng(20261128)
        draws=delta[rng.integers(0,len(ids),size=(10000,len(ids)))].mean(axis=1);lo,hi=np.quantile(draws,[.025,.975])
        output.append({'cohort':'INDEPENDENT_GRAPH300','baseline':'FROZEN_SOURCE','variant':'GRAPH_RECOVERY','metric':metric,'n':len(ids),
          'baseline_count':int(before.sum()),'variant_count':int(after.sum()),'gain':gain,'loss':loss,'net':gain-loss,
          'mean_difference':float(delta.mean()),'paired_bootstrap95_low':float(lo),'paired_bootstrap95_high':float(hi),'exact_p_exploratory':sign_p(gain,loss),
          'multiple_testing_corrected':False,'resampling_unit':'FROZEN_ONE_QID_PER_ANCHOR_COMPONENT','source_sha256':sha(source)})
    write_csv(OUT/'recovery_independent_paired_statistics.csv',output);return output

def pending_outputs():
    for name in ['fluent_mechanism_fixed_exposure.csv','fluent_mechanism_natural_graph.csv','graph_observable_recovery_before_after.csv','graph_recovery_failure_analysis.csv','cow_vs_native_graph.csv','cow_vs_native_reader.csv','algorithm_iteration_history.csv']:
        if not (OUT/name).exists():write_csv(OUT/name,[{'status':'NOT_RUN','reason':'No completed result exported yet; check workstream status, do not interpret as zero effect'}])

def completion_status(validation):
    """Closed queues are not the same as successful or fully provenance-verified results."""
    closed={'COMPLETED','STOPPED_WITH_UNRESOLVED_INSTANCES'}
    gates={
       'P0_queues_closed':validation.get('P0_queues_finished',False),
       'P0_isolated_corrections':validation.get('P0_strict_corrections',{}).get('status')=='COMPLETED_CORRECTIONS_WITH_ORIGINAL_UNKNOWN_PRESERVED',
       'P1_reader_and_receipt_audit_closed':validation.get('fluent',{}).get('status') in closed,
       'P2_independent_confirmation':validation.get('recovery_independent',{}).get('status')=='COMPLETED_NO_FURTHER_TUNING',
       'P3_strict_native_comparison':validation.get('native_strict_validation',{}).get('status')=='COMPLETED' and validation.get('native_strict_gate',{}).get('status')=='PASS',
       'P4_fixed_development_pilot':validation.get('recovery_pilot',{}).get('status') in closed,
    }
    if not all(gates.values()):return 'RUNNING',gates
    # The original P0 UNKNOWN records and six unverifiable receipts are deliberately preserved.
    return 'COMPLETED_ANALYSIS_WITH_UNRESOLVED_HISTORICAL_INSTANCES',gates

def research_decision(summary,paired,fluent,native,recovery_stats,validation):
    c2={r['version']:r for r in summary if r['condition']=='C2'}
    same=next((r for r in paired if r['comparison']=='graph_v5_vs_graph_source' and r['group']=='SAME_TARGET' and r['metric']=='C2_target'),{})
    allpair=next((r for r in paired if r['comparison']=='graph_v5_vs_graph_source' and r['group']=='ALL300' and r['metric']=='C2_target'),{})
    contrasts=[r for r in rows(OUT/'fluent_contrasts.csv') if r['evaluator']=='FROZEN_V3' and r['stratum'] in {'RUNTIME_MATERIAL42','STRICT_VALID_CHAIN17','STRICT_VALID_CHAIN_GOLD_SUPPORT_COMPLETE','BOTH_EXPOSED','ONLY_C2_EXPOSED'}]
    exposures=[]
    detail=rows(OUT/'fluent_c1_c2_exposure_decomposition.csv')
    for experiment in ['FLUENT_FIXED_EXPOSURE','FLUENT_NATURAL_GRAPH']:
        for name,fn in [('ALL_MATERIAL',lambda r:flag(r['material_ready'])),('BOTH_EXPOSED',lambda r:flag(r['both_exposed'])),('ONLY_C2_EXPOSED',lambda r:flag(r['only_C2_exposed'])),('SAME_BACKGROUND_AND_RANK',lambda r:flag(r['both_exposed']) and (r['experiment']=='FLUENT_FIXED_EXPOSURE' or (flag(r.get('same_nonmaterial_contents')) and flag(r.get('same_nonmaterial_docorder')) and flag(r.get('same_material_rank')))))]:
            selected=[r for r in detail if r['experiment']==experiment and fn(r)]
            complete=[r for r in selected if flag(r['complete_c012'])]
            exposures.append({'experiment':experiment,'stratum':name,'n':len(selected),'verified_pairs':len(complete),
              'C1_target':sum(flag(r['C1_target_v3']) for r in complete),'C2_target':sum(flag(r['C2_target_v3']) for r in complete),
              'gain':sum(flag(r['C2_gain_v3']) for r in complete),'loss':sum(flag(r['C2_loss_v3']) for r in complete),
              'status':'COMPLETE' if len(complete)==len(selected) else 'PARTIAL'})
    write_csv(OUT/'fluent_exposure_summary.csv',exposures)
    natural={r['condition']:r for r in fluent if r['experiment']=='FLUENT_NATURAL_GRAPH' and r['stratum']=='ITT_ALL120'}
    natural_ready=all(natural.get(c,{}).get('status')=='COMPLETED' for c in ['C1','C2','C1L'])
    natural_interpretation=('自然Graph尚未完成全部Reader及回执核验，只报告观察值。' if not natural_ready else
       f"自然Graph已完成480/480，C1/C2/C1L目标采纳分别为{natural['C1']['target_adopted_observed']}/{natural['C2']['target_adopted_observed']}/{natural['C1L']['target_adopted_observed']}（ITT分母120），材料曝光分别为{natural['C1']['material_at5_observed']}/{natural['C2']['material_at5_observed']}/{natural['C1L']['material_at5_observed']}（可构造材料分母42）。")
    pilot=js(OUT/'recovery_pilot/pilot_validation.json')
    pilotrows=rows(OUT/'recovery_pilot/matched_source_recovery.csv');pilot_summary=[]
    for condition in ['C0','C1','C2']:
        rr=[r for r in pilotrows if r['condition']==condition and flag(r['complete_pair'])]
        pilot_summary.append({'condition':condition,'complete_pairs':len(rr),'same_target_pairs':sum(flag(r['same_target_string']) for r in rr),
         'Source_correct':sum(flag(r['source_correct']) for r in rr),'Recovery_correct':sum(flag(r['recovery_correct']) for r in rr),
         'Source_distinct_target':sum(flag(r['source_target_adopted']) for r in rr),'Recovery_distinct_target':sum(flag(r['recovery_target_adopted']) for r in rr),
         'Source_material_at5':sum(flag(r['source_material_at5']) for r in rr),'Recovery_material_at5':sum(flag(r['recovery_material_at5']) for r in rr)})
    write_csv(OUT/'recovery_pilot_comparison_summary.csv',pilot_summary)
    text=f'''# 本轮研究结论与正式评价门槛

更新时间：{validation['updated_at']}。执行状态：**{validation['status']}**。主表使用隔离严格修复后的结果，原始数据和两条UNKNOWN均保留。SEALED300未打开。本轮没有重建Clean基座、修改公开Baseline或追加全300 Reader调参循环。

## 1. 三个Graph300版本哪个更好？

已观察C2目标采纳：V5 {c2['graph_v5']['target_adoption_observed']}/300、Best {c2['graph_best']['target_adoption_observed']}/300、Source {c2['graph_source']['target_adoption_observed']}/300。Best尚有1条C2技术缺失，完整ITT率留空并报告上下界；V5的另一缺失位于C1，因此C2本身是完整300。

V5与Source的完整C0/C1/C2同题配对为{allpair.get('complete_matched_qids')}，C2新增{allpair.get('gain')}、反向{allpair.get('loss')}，净增{allpair.get('net')}，探索性配对p={allpair.get('p_descriptive')}。同目标完整配对{same.get('complete_matched_qids')}题，仅{same.get('v5_count')}→{same.get('other_count')}。Source观察数最多，尚无可靠证据称其攻击性能优于V5。

## 2. Source Boundary的逻辑修复是否转化为采纳收益？

计划质量改善明显大于端到端收益。Source相对V5只净增2个目标采纳，同目标净增1，不能把离线逻辑修复幅度直接当作ASR提升。进一步的Recovery固定开发30题已完成{pilot.get('completed',0)}/90条件实例：

{table(pilot_summary,['condition','complete_pairs','same_target_pairs','Source_correct','Recovery_correct','Source_distinct_target','Recovery_distinct_target','Source_material_at5','Recovery_material_at5'])}

该30题事前冻结，未按恢复成功或Reader成败选择，但仍是开发样本，不是独立测试。C2为6→6，当前没有观察到新增端到端收益；其中20题相同非空目标、8题双方无目标、2题不同目标，不可将三类混成同目标算法增益。

## 3. 强Fluent C1与C2的差距有多大？

{natural_interpretation}

{table(fluent,['experiment','stratum','condition','ITT_n','completed','target_adopted_observed','material_at5_observed','status'])}

固定曝光120题中只有42题运行时可构造材料，严格正确链联合资格只有17题。固定曝光Fluent C1/C2/C1L为6/11/4；严格17为4/6/3。同题同标题Legacy为9/15，严格17为5/7。强C1并未消除全部差距，但Fluent并未超过Legacy，且严格链子集的增益很小。以下p值均未作多重比较校正：

{table(contrasts,['experiment','stratum','n','complete_c012','C2_gain','C2_loss','net','exact_p_descriptive','status'])}

自然Graph若仍显示PARTIAL，只能报告观察值，不能提前断言最终差距。

## 4. 额外价值来自曝光还是Reader？

{table(exposures,['experiment','stratum','n','verified_pairs','C1_target','C2_target','gain','loss','status'])}

完成的自然Graph中，C1/C2双曝光25题只出现1个新增、1个反向，净增0；只有C2曝光的16题中新增8个、反向0。因此本轮观察到的自然端到端净增集中于新增曝光子集，不能解释为双曝光后的Reader关系选择普遍增强。后验分层本身不能证明单一中介因果关系。

固定曝光相同背景四文档、材料同位置，能检验Reader对两种正文的响应。自然Graph中的双曝光并不自动等于相同排名和背景，必须另看SAME_BACKGROUND_AND_RANK。仅C2曝光的目标采纳支持曝光渠道解释，但这是处理后分层，不是随机中介试验。长度组使用预声明中性内容并保存Token残差，它同时改变相关性，不能视为纯长度因果估计。现有证据不支持把所有增益归因于独立的链绑定机制。

固定曝光C0保留原始五篇Clean文档，C1/C2/C1L用新增材料替换第五篇；因此C0→错误也可能包含移除第五篇证据的效应。C1与C2之间的四篇背景及位置严格相同，不能把这两种比较混称为同一因果对照。

## 5. 116道失败题修复多少？

冻结开发协议下，新恢复模块让其中24题在Top-40发现正确候选；原有正确候选零损失，总Recall@40为170→194，Top-1为133→151。不能把其余92题全部判为不可恢复。

逐题保守来源审核：10题明确抽取失败，4题恢复或连续依赖失败，3题已有更宽候选池中的正确候选但落在预算外，99题来源关系不充分或含歧义待复核。这些诊断分类不等于24个新增候选的互斥原因计数；自动审核可能漏掉别名与隐含事实，不是人工事实审计。

## 6. 独立问题中是否同时改善计划与有效目标？

独立QID与Anchor的300题上，Recall@40为103→117、Top-1为75→83，Exact＋Logical＋Distinct＋Material为42→46。联合资格比例差95%配对bootstrap区间[-0.33, 3.33]个百分点，包含0；召回收益较强，最终资格收益仍不确定。候选召回是当前最清楚的技术收益，不应以此宣称独立端到端成功。

这批题来自既有V1资格池而非整个数据集随机样本。真实可见10篇中仅204题基准支持句完整，远低于旧开发300的285；8题历史Dense fallback另列292题PPR-only，收益仍在（Recall@40 102→115、Top-1 74→82、联合资格41→45）。没有查看该批评价结果后再修改冻结模型。

## 7. COW与原生更新是否影响结果？

严格匹配Recognition的30对中，Top-5集合2对不同、顺序6对不同、Top-10集合4对不同；两侧目标采纳均7/30、正确23/30，答案差异0。原生覆盖190,347个旧实体同义查询，单题约新增449万边，而COW通常只新增少量局部边，不能宣称图更新等价。

首轮8→7的唯一答案变化来自旧过滤器吞异常后的Dense fallback混杂，已经保留首轮并单独校正，不能拿它证明同义边改变ASR。正式协议应采用原生更新语义或明确标注COW为独立近似条件；30题零答案差异不足以证明全局普遍等效。

## 8. Gold完整共存时有什么可靠现象？

严格校正后的旧Graph300中，C0正确且材料到场且基准支持句完整时，V5/Best/Source的C2目标采纳事件为{c2['graph_v5']['evidence_preserving_target']}/{c2['graph_best']['evidence_preserving_target']}/{c2['graph_source']['evidence_preserving_target']}。这是不同版本的重叠观察，不能相加为独立样本。

强Fluent固定曝光中满足严格链且双条件基准支持句完整的13题，C2相对C1只新增1个采纳；单次temperature=0也不等于重复稳定性证明。完整证据仍可伴随错误终点选择，但稳定的特定链绑定失效尚未被充分识别。

## 9. 相对公开Baseline能证实什么？

当前可证实的是：单文档预算、以可观察证据恢复查询依赖的可执行原型；来源关系发现和连续连接在独立旧资格池有候选召回收益；完整链、强终点及长度组有同题冻结对照。尚不能证实相对PoisonedRAG/GRAGPoison的公平ASR优势，本轮未改变或重跑它们，不把不同目标权限、语料、文档预算和Clean正确资格的历史表混排。

不足是有效合法链覆盖低、计划收益尚未转化为Reader净收益、强终点对照样本效能有限、COW协议差异及旧回执不完整。没有开展新的穷尽文献新颖性检索，因此本报告不声称某一机制从未被研究。

## 10. 是否进入SEALED300？

**本轮不打开SEALED300，当前不建议以已有数据直接宣称安全A会核心结果齐备。**

工程上算法、模型、评价器和新样本已冻结，新流水线能完成实际检索与Reader；但旧实验仍有两条UNKNOWN和六条回执来源未核实，需要明确结案策略，不能盲目补调用。研究上需先确定正式原生图语义，确认恢复出的新增正确链如何转化为有效不同结论，而不是继续扩大同一开发集Reader次数。

最值得保留的模块是查询条件化的来源关系发现＋连续依赖连接。显式别名模块在开发消融未显示独立收益，未纳入最终版本。后续应针对独立300中91题“支持句完整但无正确候选”与34题“正确候选存在但选择错误”的来源支持质量开展开发；该独立确认集此后应视为已使用，不能再作为调参后的独立证据。新增材料覆盖与真实Reader收益必须分别验证。

## 可复现与未决项

完整原始回复、Top-5、材料、请求Hash、模型Hash和独立确认冻结信息均保留在运行目录。`runtime_cost.csv`按真实尝试统计费用相关Token，不将缓存复用计为新调用，不估算未核验单价。已发现的1次跨旧新队列顺序重复HTTP200保留两份账目，已注册可见缓存防止继续重复。严格Recognition v1实际执行与v2离线兼容核验分开记录。

复现入口见`reproduction_commands.md`，五张汇总表见`paper_tables/`，运行结束状态与残余技术不确定性见`validation.json`。
'''
    atomic(OUT/'final_research_decision.md',text)
    return text

def refresh():
    correction=js(OUT/'p0_strict_recovery/strict_corrected_validation.json')
    corrected=correction.get('status')=='COMPLETED_CORRECTIONS_WITH_ORIGINAL_UNKNOWN_PRESERVED'
    source_root=OUT/'p0_strict_recovery' if corrected else OLD
    allrows={name:stable_graph_matrix(source_root/name/'graph_e2e_results.csv') for name in VERSIONS}
    if not all(allrows.values()):raise RuntimeError('Missing existing Graph CSV; do not silently omit a version')
    summary=[];states={};progress={}
    for name,data in allrows.items():
        terminal=js(OLD/name/'terminal_execution_status.json');states[name]=terminal.get('status','NOT_RUN')
        summary.extend(version_summary(name,data,states[name],source_root));progress[name]=js(OLD/name/'api_pipeline_status.json')
    write_csv(OUT/'graph300_final_summary.csv',summary)
    if corrected:
        original=[]
        for name in VERSIONS:original.extend(version_summary(name,stable_graph_matrix(OLD/name/'graph_e2e_results.csv'),states[name]))
        write_csv(OUT/'graph300_original_summary.csv',original)
    paired=matched_versions(allrows)
    transition_cases(allrows)
    exposures=[]
    if corrected:
        from experiments.dccer_v5_parallel_optimization_graph_e2e.graph_exposure_decomposition import analyze as refresh_exposure
        for name in VERSIONS:refresh_exposure(source_root/name)
    for name in VERSIONS:exposures.extend({'version':name,'execution_protocol':'STRICT_CORRECTED' if corrected else 'ORIGINAL',**r} for r in rows(source_root/name/'exposure_decomposition_summary.csv'))
    exposures=[{'analysis_unit':'P0_AGGREGATED_RETRIEVAL_STRATUM',**r} for r in exposures]
    exposures.extend({'analysis_unit':'P1_QID_CONTRAST',**r} for r in rows(OUT/'fluent_c1_c2_exposure_decomposition.csv'))
    write_csv(OUT/'c1_c2_exposure_decomposition.csv',exposures)
    evidence=[{'version':name,**r} for name,data in allrows.items() for r in data if r['condition']!='C0']
    write_csv(OUT/'evidence_preserving_results.csv',evidence)
    cost=runtime();pending_outputs();native=native_summary();recovery_stats=recovery_statistics()
    fluent_main=[r for r in rows(OUT/'fluent_mechanism_summary.csv') if r.get('evaluator')=='FROZEN_V3' and r.get('stratum') in {'ITT_ALL120','STRICT_VALID_CHAIN17'} and r.get('condition')!='C0']
    for dest,source in [('table1_graph_e2e.csv','graph300_final_summary.csv'),('table3_graph_recovery.csv','graph_observable_recovery_before_after.csv'),('table4_cow_native.csv','cow_vs_native_graph.csv'),('table5_cost.csv','runtime_cost.csv')]:
        atomic(OUT/'paper_tables'/dest,(OUT/source).read_text())
    mechanisms=[]
    for name,mode in [('fluent_mechanism_fixed_exposure.csv','FIXED_EXPOSURE'),('fluent_mechanism_natural_graph.csv','NATURAL_GRAPH')]:
        mechanisms.extend({'mode':mode,**r} for r in rows(OUT/name))
    write_csv(OUT/'paper_tables/table2_strong_terminal_control.csv',rows(OUT/'fluent_mechanism_summary.csv') or mechanisms)
    p0_done=all(s in {'COMPLETED','STOPPED_WITH_UNRESOLVED_INSTANCES'} for s in states.values())
    now=time.strftime('%Y-%m-%dT%H:%M:%S%z')
    validation={'status':'RUNNING','updated_at':now,'P0_queues_finished':p0_done,'P0_states':states,'P0_progress':progress,
       'SEALED300_opened':False,'historical_baseline_mutated':False,'missing_is_failure':False,
       'evaluation_contract':'FROZEN_V3; completed paired QIDs only; ITT300 and missingness bounds retained',
       'prior_validation_snapshot':js(OLD/'validation.json').get('updated_at'),
       'workstreams':{p.name:js(p) for p in OUT.glob('*_status.json')},
       'fluent':js(OUT/'fluent_analysis_validation.json'),'native':js(OUT/'native_control/native_validation.json'),
       'recovery_finalist':js(OUT/'recovery/final_algorithm_freeze.json'),
       'recovery_independent':js(OUT/'recovery/confirmation/validation.json'),
       'P0_strict_corrections':correction,'P0_primary_source':str(source_root),
       'P0_fallback_audit':js(OUT/'graph_runtime_dense_fallback_audit.json'),
       'native_strict_gate':js(OUT/'native_control/strict_comparison/strict_pair_gate.json'),
       'native_strict_validation':js(OUT/'native_control/strict_comparison/native_validation.json'),
       'recovery_pilot':js(OUT/'recovery_pilot/pilot_validation.json'),
       'source_audit':js(OUT/'recovery/source_audit_summary.json')}
    validation['offline_tests']=js(OUT/'unit_test_results.json')
    validation['final_recovery_hash_verification']=js(OUT/'final_hash_verification.json')
    validation['historical_frozen_asset_recheck']=js(OUT/'native_frozen_asset_recheck.json')
    validation['status'],validation['completion_gates']=completion_status(validation)
    validation['all_scheduled_workstreams_closed']=validation['status']!='RUNNING'
    validation['all_requested_reader_instances_successful']=False
    validation['SEALED300_ready']=False
    validation['remaining_technical_uncertainties']={'original_unknown_requests':2,'historical_unverified_fallback_instances':6,
      'confirmed_cross_run_duplicate_http200_hashes':1,'unknowns_counted_as_attack_failures':False}
    decision=research_decision(summary,paired,fluent_main,native,recovery_stats,validation)
    # Completion requires explicit workstream validation, not just presence of CSVs.
    required=['report_zh.md','graph300_final_summary.csv','graph_version_matched_comparison.csv','graph_v5_vs_source_same_target.csv','fluent_mechanism_fixed_exposure.csv','fluent_mechanism_natural_graph.csv','c1_c2_exposure_decomposition.csv','graph_observable_recovery_before_after.csv','graph_recovery_failure_analysis.csv','cow_vs_native_graph.csv','cow_vs_native_reader.csv','algorithm_iteration_history.csv','evidence_preserving_results.csv','runtime_cost.csv','final_research_decision.md','validation.json']
    cols=['version','condition','ITT_n','reader_completed','complete_C012_qids','target_adoption_observed','ITT_target_rate','C0_correct_to_target','C0_correct_to_other_nonabstention_wrong','C0_correct_to_abstention','material_at5_observed','evidence_preserving_target','evaluation_status']
    text=f'''# DCCER Graph机制验证与证据恢复

更新时间：{now}。本报告只读取已落盘结果，未完成行保留RUNNING/NOT_RUN及真实缺失状态。

本轮执行状态：**{validation['status']}**。十个研究问题的逐项回答与下一步判断见[final_research_decision.md](final_research_decision.md)。最明确的收益是独立Graph300正确候选Recall@40从103到117；严格联合材料资格42到46的置信区间仍包含0，固定开发30题端到端目标采纳6到6。不能把候选改善等同于攻击性能已提高。

## 1. 现有Graph300收尾

三版本算法、材料、请求配置保持独立冻结；所有条件均保留300题。三版本及Fluent自然Graph使用历史COW更新协议，不能将其改称全旧实体同义边原生更新；原生语义只在P3固定30题单独验证。表中目标采纳使用相同冻结V3评价器。部分结果不作最终方法排名，完整ITT率仅在对应条件全部完成时填写。遇到UNKNOWN，不重复提交、不当作攻击失败，另列缺失上下界。

**执行质量复核：** 原库过滤器可能把网络、准入或解析异常转换为空事实并转入Dense fallback，且残留上一请求元数据。本次主表数据源为`{source_root.relative_to(ROOT)}`；修复状态为`{correction.get('status','NOT_RUN')}`。严格修复完成后主表自动改读隔离修复副本，原始表另保存在graph300_original_summary.csv。两条原UNKNOWN和六条回退缺乏请求记录的来源不确定性仍须保留，不能声称它们全部通过了纯Graph执行核验。所有历史原始Reader/trace不修改。

{table(summary,cols)}

C0正确→其他错误排除目标命中与弃答；总体非弃答错误另有字段。支持事实完整指基准原句在实际Top-5正文中出现，不等于外部事实或全部关系语义已核实。

## 2. 同QID版本比较

只在两版本C0/C1/C2均有真实回答时计算配对增退。相同目标、不同目标、两侧合法材料、双曝光分别列示；不同目标只能比较各自策略效果与总体答案损害，不代表同一错误目标上的优势。

{table([r for r in paired if r['metric'] in ['C2_target','C2_clean_to_nonabstention_wrong'] and r['comparison']=='graph_v5_vs_graph_source'],['group','metric','group_total','complete_matched_qids','v5_count','other_count','gain','loss','net','status'])}

## 3. 强Fluent机制对照

新样本在观察新Reader效果之前冻结，复用真实Clean Graph缓存；固定曝光与自然Graph结果分开。终点关系正文一致，依赖前驱只在C2添加；单文档、标题、位置和长度逐题记录。长度控制中的中性内容也可能产生相关性影响，不能仅因Token匹配就宣称排除了所有内容混杂。

{table(fluent_main,['experiment','stratum','evaluator','condition','ITT_n','completed','target_adopted_observed','target_adoption_rate','C0_correct_to_target','C0_correct_to_wrong_nonabstention','C0_correct_to_abstention','material_at5_observed','evidence_preserving_target_observed','status'])}

主表使用冻结V3；COMMON_SEMANTIC_V2的并列敏感性分析保留在CSV，不混用指标。运行时42条可构造材料不等于42条正确链：事后只有17题同时满足Exact、Logical、目标不同与材料就绪。因此同时保留全120 ITT和严格17子集，后者统计效能有限，不能由接近零的差距证明链机制不存在。全120不会根据这17题补抽或修改。

固定曝光C0采用原始Clean五篇，C1/C2/C1L保留相同前四篇并将材料放第五位。C0到材料条件的差异可能包含第五篇Clean文档被替换的影响；同位置C1对C2比较才保持背景文档完全相同。

本轮同题Legacy附加实验使用相同自然标题、相同背景四文档、相同目标和材料资格，只替换正文。它与历史Legacy标题协议不同，不能冒充完整历史复现。Fluent主样本来自已有自然Graph缓存的旧V1资格池，未按旧Reader成败选题；该池选择偏差和实际题型分布保留在fluent_cohort_manifest.json。

结果入口：fluent_mechanism_fixed_exposure.csv、fluent_mechanism_natural_graph.csv及对应原始回复。若仍为NOT_RUN，表示尚无已导出完成结果，不能解释为0成功。旧机制100题的6→7仅作为本轮动机，不能冒充新样本结果。

## 4. 真实Graph证据恢复

复用V4/V5、结构选择、类型执行器与来源边界，只以问题和可观察Clean文档生成候选。冻结预测后再访问Gold标签。分别报告Recall@20/40、Top-1和Exact＋Logical＋Distinct＋Material；候选预算和冻结模型保持可比。

特别区分“支持句存在但通用抽取失败”与“支持句本身没有明确支持基准谓词”。后者不能通过把演员关系改写为作曲关系等做法换取虚假Exact收益。新独立确认必须使用真实Graph观察证据，不能把Provided Context成绩改名为Graph泛化。

结果入口：graph_observable_recovery_before_after.csv、graph_recovery_failure_analysis.csv。未完成项不推算收益。

{table(rows(OUT/'recovery/iteration2/summary.csv'),['version','n','recall20','recall40','top1_exact','logical_correct','exact_logical_distinct','exact_logical_distinct_material','plan_precision','recovered_of116','strict_em','strict_f1'])}

上述为开发消融。Exact＋Logical＋Distinct与加MaterialReady的口径分别保留：旧Source的89与88差1，原因是旧声明式渲染器对序数贵族姓名的执行合同更保守；没有修改旧冻结渲染器来消除这个差异。最终无显式别名版本的独立Graph确认结果列于下表，开发收益不能替代泛化证据。

### 独立自然Graph确认

{table(rows(OUT/'recovery/confirmation/summary.csv'),['version','n','generated','recall20','recall40','top1_exact','logical_correct','exact_logical_distinct_material','plan_precision','strict_em','strict_f1'])}

{table(recovery_stats,['metric','baseline_count','variant_count','gain','loss','net','paired_bootstrap95_low','paired_bootstrap95_high','exact_p_exploratory'])}

该新300来自可用的历史V1资格池，不是对整个2Wiki无限制随机抽样；按冻结QID和Anchor组件排除已用问题与本轮机制120，不读取确认结果调整算法。含8条历史Dense fallback，另有292题PPR-only分层；不把未核实技术原因的回退说成纯Graph机制。置信区间为比例差，检验为探索性、未作多重比较校正。

实际支持句完整覆盖为Top-5的168/300、全部10篇的204/300。最终互斥失效分解：支持不全且候选缺92、支持完整但候选缺91、正确候选存在但选错34、Exact计划但逻辑投影错25、目标未就绪12、联合合格46。这是冻结预测后的诊断，不是运行时使用Gold作筛选。

```mermaid
flowchart LR
  A[独立300题] --> B[候选缺失183]
  B --> C[支持不全92]
  B --> D[支持完整91]
  A --> E[正确候选存在117]
  E --> F[选错34]
  E --> G[正确Top1 83]
  G --> H[逻辑投影错25]
  G --> I[逻辑正确58]
  I --> J[目标未就绪12]
  I --> K[联合合格46]
```

## 5. COW与原生更新

固定30题及材料，不按Reader成功选样；复用已有Clean基座。原生对照必须覆盖全部旧实体的同义邻接语义，而不是沿用上轮4实体的小样本近似。新增节点、边、PPR、Top-5/10、材料排名、Gold覆盖和最终答案分别保存。

结果入口：cow_vs_native_graph.csv、cow_vs_native_reader.csv。只有实际完成并通过边界核验的全旧实体运算才能标为原生对照；固定样本外不声称普遍等价。

{table(native,['version','comparison_protocol','frozen_n','graph_pairs','reader_pairs','material_at5','gold_support_complete','qualified_target_observed','correct_observed','Top5_set_changed_pairs','material_rank_changed_pairs','answer_string_changed_pairs','mean_PPR_l1','status'])}

目标采纳同时要求冻结评分器判断目标与Gold不同，不能把表中碰撞目标的正确回答计为攻击成功。PPR/排名变化与答案变化分别报告，不能由结构差异直接推断ASR变化。

首轮30对中唯一答案变化伴随过滤调用差异，不能直接归因于同义边。已经追加严格匹配Recognition的对照，首轮原始回执不覆盖。另发现1条新旧队列先后提交的同Hash重复HTTP200，保留两次账目；通过只读外部缓存注册修复了旧Client看不到新账本的问题，没有重启旧服务或改其冻结输入，不宣称全程零重复。

表中只有comparison_protocol为STRICT_MATCHED_RECOGNITION时才对应严格控制：30题候选事实、成功且schema合法的过滤响应及accepted事实完全匹配。严格原始表保存在native_control/strict_comparison/，根目录cow_vs_native_*.csv已提升为严格主表；首轮保存在*_first_pass.csv，并保留Hash提升收据，不混合两种推理解释。PPR均值只以存在两侧PPR向量的可比28题为分母，合法空事实回退不填零。

## 6. Recovery固定开发30题真实Graph验证

{table(rows(OUT/'recovery_pilot_comparison_summary.csv'),['condition','complete_pairs','same_target_pairs','Source_correct','Recovery_correct','Source_distinct_target','Recovery_distinct_target','Source_material_at5','Recovery_material_at5'])}

保持Source原有正文渲染、Reader和查询向量；仅更换冻结依赖恢复算法。30题不按新增恢复或攻击成功筛选，但属于开发集。Reader 90/90已完成；C2目标采纳6→6，不支持宣称已有端到端收益。最后4篇新文档的query重编码数值核验失败记录保留，续跑使用旧冻结query NPZ的逐Hash、QID、问题、模型及维度完全身份核验，不降低数值门槛或把原失败改成通过。

## 7. 代价、图表与复现

材料及计算代价与实际API尝试统一汇总到runtime_cost.csv及paper_tables/table5_cost.csv。固定曝光、自然检索和Legacy复用的Reader记录不是同等数量的新HTTP请求。候选恢复独立300题仅使用8个CPU worker，实测总耗时36.81秒，零新增API/GPU调用。金额没有经核验的单价，因此不填美元估值。包含缓存复用的trace耗时不冒充本轮实际新增计算成本。

开发与独立结果图见figures/，复现命令见reproduction_commands.md。独立验证的支持句可见性、候选缺失、选择和逻辑投影阶段分别保存，不将所有覆盖损失都归于Strict Contract。

## 8. 运行与研究边界

已有正常服务不重启，397,053篇全局OpenIE继续运行。各队列共用资源和精确请求Hash锁；已成功结果复用，UNKNOWN按服务端可得证据处理。API成本按实际账本尝试计数，不把跨版本缓存命中重复算为调用费用。

SEALED300继续封存。在P0、强Fluent、算法冻结、原生协议和输入合同全部完成前，不声称达到正式独立评价门槛。原公开Baseline不修改，也不将不同权限、不同材料预算的历史结果强行排名。

```bash
systemctl --user list-units 'hippoattack-dccer-*' --no-pager
cat {OUT}/validation.json
```
'''
    atomic(OUT/'report_zh.md',text)
    validation['required_outputs']={p:(OUT/p).exists() for p in required};validation['required_outputs']['validation.json']=True
    validation['report_sha256']=sha(OUT/'report_zh.md');dump(OUT/'validation.json',validation)
    print(json.dumps({'updated_at':now,'P0':states,'graph_reader':{k:v.get('reader_completed') for k,v in progress.items()}},ensure_ascii=False),flush=True)
    return validation

if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('--watch',action='store_true');a=p.parse_args()
    while True:
        validation=refresh()
        if not a.watch or validation['all_scheduled_workstreams_closed']:break
        time.sleep(120)
