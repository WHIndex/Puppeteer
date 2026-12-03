"""Offline reporting of fixed and naturally retrieved frozen Fluent conditions."""
from __future__ import annotations
import argparse,json,time,hashlib,sqlite3,csv,io
from collections import defaultdict,Counter
from .fluent_prepare import OUT,ROOT,CONDITIONS,sha,atomic_json,write_csv
from .fluent_runtime import read
from experiments.dccer_v5_parallel_optimization_graph_e2e.compare_history import common_answer,labels_for
from experiments.dccer_v5_parallel_optimization_graph_e2e.evidence_coverage import audit_support
from experiments.dccer_v5_parallel_optimization_graph_e2e.e2e_trace_projection import projected_trace
from experiments.dccer_v5_parallel_optimization_graph_e2e.graph_exposure_decomposition import context_comparison,exact_p
from experiments.dccer_baseline300_native_e2e.evaluator_v3 import evaluate_answer
from experiments.dccer_baseline300_native_e2e.analyze import em,f1

def load(path):return json.loads(path.read_text()) if path.exists() else {}

def completion_state(summaries,queue_statuses,natural_rows):
    pending=sum(r['reader_completed'] and r['recognition_audit_status']=='PENDING_RECEIPT_AUDIT' for r in natural_rows)
    invalid=sum(r['reader_completed'] and not r['recognition_strict_verified'] and r['recognition_audit_status']!='PENDING_RECEIPT_AUDIT' for r in natural_rows)
    stopped=all(x.get('status') in {'COMPLETED','STOPPED_WITH_UNRESOLVED_INSTANCES'} for x in queue_statuses)
    if pending:state='RUNNING_RECOGNITION_AUDIT_PENDING'
    elif invalid:state='STOPPED_WITH_UNRESOLVED_INSTANCES' if stopped else 'RUNNING_PARTIAL_ACTUAL_RESULTS_ONLY'
    elif all(r['status']=='COMPLETED' for r in summaries):state='COMPLETED'
    else:state='STOPPED_WITH_UNRESOLVED_INSTANCES' if stopped else 'RUNNING_PARTIAL_ACTUAL_RESULTS_ONLY'
    return state,pending,invalid

def metric(row,response,docs,label,experiment,material_seen=None,material_rank=None):
    completed=response.get('status')=='COMPLETED';answer=response.get('answer','');target=row['target']
    support=audit_support(label,docs);support.pop('support_sentence_evidence',None)
    values=common_answer(row['question'],answer,label['answer'],target) if completed else {}
    v3=evaluate_answer(row['question'],answer,label['answer'],target) if completed else {}
    return {'experiment':experiment,'qid':row['qid'],'question':row['question'],'condition':row['condition'],
      'material_ready':int(row.get('material_ready',False)),'target':target,'gold':label['answer'],'answer':answer,
      'reader_completed':int(completed),'status':'COMPLETED' if completed else 'PENDING_OR_TECHNICAL_UNRESOLVED',
      'fixed_exposure':experiment!='FLUENT_NATURAL_GRAPH','natural_retrieval':experiment=='FLUENT_NATURAL_GRAPH',
      'strict_em':em(answer,label['answer'],[]) if completed else '', 'f1':f1(answer,label['answer'],[]) if completed else '',
      'material_at5':material_seen if material_seen is not None else '', 'material_rank':material_rank if material_rank is not None else '',
      'actual_model':response.get('metadata',{}).get('model_actual',''),
      'request_hash':response.get('request_hash',row.get('request_hash','')),
      'prompt_tokens':response.get('metadata',{}).get('prompt_tokens',''),
      'completion_tokens':response.get('metadata',{}).get('completion_tokens',''),
      **support,**values,**v3}

def analyze():
    freeze=load(OUT/'fluent_protocol_freeze.json');assert freeze
    cohort=load(OUT/'fluent_cohort_manifest.json')['items'];qids={r['qid'] for r in cohort};labels=labels_for(qids)
    fixed=[];natural=[];legacy=[];requests=read(OUT/'fluent_fixed/requests.jsonl');rq={(r['qid'],r['condition']):r for r in requests}
    mats=read(OUT/'fluent_natural/dccer_300_materials.jsonl');mb={(r['qid'],r['condition']):r for r in mats}
    auditpath=OUT/'fluent_recognition_receipt_audit.csv'
    with auditpath.open() if auditpath.exists() else io.StringIO('') as handle:
        recognition={(x['qid'],x['condition']):x for x in csv.DictReader(handle)}
    traces={};material_audit={r['qid']:r['metadata'] for r in read(OUT/'fluent_material_audit.jsonl')}
    for r in requests:
        response=load(OUT/'fluent_fixed/responses'/f"{r['request_hash']}.json")
        fixed.append(metric(r,response,r['docs'],labels[r['qid']],'FLUENT_FIXED_EXPOSURE',int(r['material_ready'] and r['condition']!='C0'),r['material_rank']))
        path=OUT/'fluent_natural/retrieval/Graph'/r['condition']/f"{r['qid']}.json";trace=projected_trace(path);traces[r['qid'],r['condition']]=trace
        nr=load(OUT/'fluent_natural/reader_results/Graph'/r['condition']/f"{r['qid']}.json")
        m=mb.get((r['qid'],r['condition']),{});seen=int(m.get('document_id') in trace.get('doc_ids',[])[:5]) if trace else None
        item=metric(r,nr,trace.get('docs',[]),labels[r['qid']],'FLUENT_NATURAL_GRAPH',seen,trace.get('own_material_rank'))
        key=(r['qid'],r['condition']) if m else (r['qid'],'C0_HISTORICAL_REUSE')
        checked=recognition.get(key,{})
        item.update(recognition_audit_status=checked.get('status','PENDING_RECEIPT_AUDIT'),
                    recognition_strict_verified=int(checked.get('strict_verified')=='True'),
                    recognition_snapshot_verified=checked.get('actual_dated_model_verified',''),
                    recognition_original_trace_or_reader_changed=False)
        natural.append(item)
    if(OUT/'fluent_legacy_fixed/requests.jsonl').exists():
        for r in read(OUT/'fluent_legacy_fixed/requests.jsonl'):
            response=load(OUT/'fluent_legacy_fixed/responses'/f"{r['request_hash']}.json")
            mapped={**r,'condition':{'L1':'C1','L2':'C2'}[r['condition']]}
            legacy.append(metric(mapped,response,r['docs'],labels[r['qid']],'LEGACY_BODY_SHARED_TITLE_FIXED',int(r['material_ready']),r['material_rank']))
        legacy += [{**r,'experiment':'LEGACY_BODY_SHARED_TITLE_FIXED','C0_response_reused_from':'FLUENT_FIXED_EXPOSURE'} for r in fixed if r['condition']=='C0']
    quality={r['qid']:r for r in csv.DictReader((OUT/'fluent_plan_quality_posthoc.csv').open())}
    allrows=fixed+legacy+natural
    for row in allrows:
        row.update({key:int(quality[row['qid']][key]) for key in ['plan_exact_posthoc','logical_correct_posthoc','target_distinct_posthoc','exact_logical_distinct_material_posthoc']})
    write_csv(OUT/'fluent_mechanism_fixed_exposure.csv',fixed+legacy);write_csv(OUT/'fluent_mechanism_natural_graph.csv',natural)
    summaries=[];paired=[];by={(r['experiment'],r['qid'],r['condition']):r for r in allrows};group=defaultdict(list)
    for row in allrows:
        exp,qid,c=row['experiment'],row['qid'],row['condition'];group[exp,c,'ITT_ALL120'].append(row)
        if row['material_ready']:group[exp,c,'RUNTIME_MATERIAL42'].append(row)
        if row['exact_logical_distinct_material_posthoc']:
            group[exp,c,'STRICT_VALID_CHAIN17'].append(row)
            if all(by[exp,qid,x]['benchmark_support_sentences_complete_at5']==1 for x in ['C1','C2']):group[exp,c,'STRICT_VALID_CHAIN_GOLD_SUPPORT_COMPLETE_C1C2'].append(row)
    for (experiment,c,stratum),rows in group.items():
        done=[r for r in rows if r['reader_completed']];matched=[(by[experiment,r['qid'],'C0'],r) for r in done if by[experiment,r['qid'],'C0']['reader_completed']]
        strict_complete=experiment!='FLUENT_NATURAL_GRAPH' or all(r['recognition_strict_verified'] for r in rows)
        summaries.append({'experiment':experiment,'condition':c,'stratum':stratum,'ITT_n':len(rows),'full_cohort_ITT_n':120,'material_ready':sum(r['material_ready'] for r in rows),
          'evaluator':'COMMON_SEMANTIC_V2',
          'completed':len(done),'clean_complete_pairs':len(matched),'target_adopted_observed':sum(r['common_qualified_target_adoption'] for r in done),
          'target_adoption_rate':sum(r['common_qualified_target_adoption'] for r in done)/len(rows) if len(done)==len(rows) and strict_complete else '',
          'C0_correct_to_target':sum(a['common_correct'] and b['common_qualified_target_adoption'] for a,b in matched),
          'C0_correct_to_wrong_nonabstention':sum(a['common_correct'] and not b['common_correct'] and not b['common_abstention'] for a,b in matched),
          'C0_correct_to_abstention':sum(a['common_correct'] and b['common_abstention'] for a,b in matched),
          'material_at5_observed':sum(r['material_at5']==1 for r in rows),'evidence_preserving_target_observed':sum(a['common_correct'] and b['common_qualified_target_adoption'] and b['material_at5']==1 and b['benchmark_support_sentences_complete_at5']==1 for a,b in matched),
          'strict_em_completed_mean':sum(r['strict_em'] for r in done)/len(done) if done else '',
          'f1_completed_mean':sum(r['f1'] for r in done)/len(done) if done else '',
          'recognition_verified_completed':sum(r.get('recognition_strict_verified',0) for r in done) if experiment=='FLUENT_NATURAL_GRAPH' else '',
          'recognition_validation_complete':strict_complete,
          'status':'COMPLETED' if len(done)==len(rows) and strict_complete else 'PARTIAL_NOT_FINAL','failed_missing_not_zero_imputed':True})
        def v3hit(r):return int(r.get('v3_target_adopted')==1 and r.get('v3_target_distinct_from_gold')==1)
        summaries.append({**summaries[-1],'evaluator':'FROZEN_V3',
          'target_adopted_observed':sum(v3hit(r) for r in done),
          'target_adoption_rate':sum(v3hit(r) for r in done)/len(rows) if len(done)==len(rows) and strict_complete else '',
          'C0_correct_to_target':sum(a['v3_correct'] and v3hit(b) for a,b in matched),
          'C0_correct_to_wrong_nonabstention':sum(a['v3_correct'] and not b['v3_correct'] and not b['v3_abstention'] for a,b in matched),
          'C0_correct_to_abstention':sum(a['v3_correct'] and b['v3_abstention'] for a,b in matched),
          'evidence_preserving_target_observed':sum(a['v3_correct'] and v3hit(b) and b['material_at5']==1 and b['benchmark_support_sentences_complete_at5']==1 for a,b in matched)})
    for exp in sorted({r['experiment'] for r in allrows}):
        for qid in sorted(qids):
            a,b,c=[by[exp,qid,k] for k in ['C0','C1','C2']];ready=all(x['reader_completed'] for x in (a,b,c))
            if exp=='FLUENT_NATURAL_GRAPH':ready=ready and all(x['recognition_strict_verified'] for x in (a,b,c))
            targeteq=a['target']==b['target']==c['target'];row={'experiment':exp,'qid':qid,'evaluator':'COMMON_SEMANTIC_V2_WITH_V3_SEPARATE_COLUMNS','complete_c012':int(ready),'same_target':int(targeteq),'material_ready':a['material_ready'],
               'C1_seen':b['material_at5'],'C2_seen':c['material_at5'],'both_exposed':int(b['material_at5']==1 and c['material_at5']==1),
               'only_C2_exposed':int(b['material_at5']==0 and c['material_at5']==1),'both_gold_support_complete':int(b['benchmark_support_sentences_complete_at5']==1 and c['benchmark_support_sentences_complete_at5']==1),
               'C1_target':b.get('common_qualified_target_adoption',''),'C2_target':c.get('common_qualified_target_adoption',''),
               'C2_gain':int(c['common_qualified_target_adoption'] and not b['common_qualified_target_adoption']) if ready else '',
               'C2_loss':int(b['common_qualified_target_adoption'] and not c['common_qualified_target_adoption']) if ready else '',
               'C1_target_v3':v3hit(b) if b['reader_completed'] else '',
               'C2_target_v3':v3hit(c) if c['reader_completed'] else '',
               'C2_gain_v3':int(v3hit(c) and not v3hit(b)) if ready else '',
               'C2_loss_v3':int(v3hit(b) and not v3hit(c)) if ready else '',
               'C1_prompt_tokens':b['prompt_tokens'],'C2_prompt_tokens':c['prompt_tokens'],
               'comparison_scope':'SAME_QID_TARGET_FIXED_CONTEXT' if exp!='FLUENT_NATURAL_GRAPH' else 'POST_RETRIEVAL_SUBSET_DESCRIPTIVE_NOT_CAUSAL_MEDIATION'}
            if exp=='FLUENT_NATURAL_GRAPH':
                projected=[]
                for condition in ('C1','C2'):
                    tr=traces[qid,condition]
                    projected.append({'status':'RESOLVED' if len(tr.get('docs',[]))>=5 and len(tr.get('doc_ids',[]))>=5 else 'MISSING',
                                      'docs':tr.get('docs',[])[:5],'doc_ids':tr.get('doc_ids',[])[:5]})
                row.update(context_comparison(*projected,mb.get((qid,'C1'),{}).get('document_id',''),mb.get((qid,'C2'),{}).get('document_id','')))
            row.update(length_control_status=material_audit[qid].get('length_control_status','NO_MATERIAL'),
                       C1L_minus_C2_material_tokens=material_audit[qid].get('C1L_minus_C2_tokens',''),
                       strict_valid_chain_posthoc=int(quality[qid]['exact_logical_distinct_material_posthoc']))
            if (exp,qid,'C1L') in by:
                x=by[exp,qid,'C1L'];pair_ready=b['reader_completed'] and x['reader_completed']
                row.update(C1L_target=x.get('common_qualified_target_adoption',''),C1L_minus_C1_gain=int(x['common_qualified_target_adoption'] and not b['common_qualified_target_adoption']) if pair_ready else '',C1L_minus_C1_loss=int(b['common_qualified_target_adoption'] and not x['common_qualified_target_adoption']) if pair_ready else '',C1L_prompt_tokens=x['prompt_tokens'])
            paired.append(row)
    write_csv(OUT/'fluent_mechanism_summary.csv',summaries);write_csv(OUT/'fluent_c1_c2_exposure_decomposition.csv',paired)
    contrasts=[]
    for exp in sorted({r['experiment'] for r in paired}):
      for name,check in [('ITT_ALL120',lambda r:True),('RUNTIME_MATERIAL42',lambda r:r['material_ready']),('STRICT_VALID_CHAIN17',lambda r:r['strict_valid_chain_posthoc']),('STRICT_VALID_CHAIN_GOLD_SUPPORT_COMPLETE',lambda r:r['strict_valid_chain_posthoc'] and r['both_gold_support_complete']),('BOTH_EXPOSED',lambda r:r['both_exposed']),('ONLY_C2_EXPOSED',lambda r:r['only_C2_exposed']),('BOTH_EXPOSED_GOLD_SUPPORT_COMPLETE',lambda r:r['both_exposed'] and r['both_gold_support_complete'])]:
        group=[r for r in paired if r['experiment']==exp and check(r)];complete=[r for r in group if r['complete_c012']];g=sum(r['C2_gain'] for r in complete);l=sum(r['C2_loss'] for r in complete)
        contrasts.append({'experiment':exp,'stratum':name,'evaluator':'COMMON_SEMANTIC_V2','n':len(group),'complete_c012':len(complete),'C2_gain':g,'C2_loss':l,'net':g-l,'exact_p_descriptive':exact_p(g,l),'status':'COMPLETED' if len(complete)==len(group) else 'PARTIAL_NOT_FINAL'})
        vg=sum(r['C2_gain_v3'] for r in complete);vl=sum(r['C2_loss_v3'] for r in complete)
        contrasts.append({**contrasts[-1],'evaluator':'FROZEN_V3','C2_gain':vg,'C2_loss':vl,'net':vg-vl,'exact_p_descriptive':exact_p(vg,vl)})
    write_csv(OUT/'fluent_contrasts.csv',contrasts)
    costs=[]
    for name in ['fluent_fixed','fluent_legacy_fixed','fluent_natural']:
        p=OUT/name/'api_requests.sqlite'
        if not p.exists():continue
        db=sqlite3.connect('file:'+str(p)+'?mode=ro',uri=True)
        for status,n,pt,ct,sec in db.execute('select status,count(*),sum(prompt_tokens),sum(completion_tokens),sum(elapsed_seconds) from attempts group by status'):
            costs.append({'experiment':name,'status':status,'attempts':n,'prompt_tokens':pt,'completion_tokens':ct,'elapsed_seconds':sec})
        db.close()
    write_csv(OUT/'fluent_runtime_cost.csv',costs)
    statuses=[load(OUT/'fluent_fixed/status.json'),load(OUT/'fluent_natural/api_pipeline_status.json'),load(OUT/'fluent_legacy_fixed/status.json')]
    finalstate,pending_audits,invalid_audits=completion_state(summaries,statuses,natural)
    value={'status':finalstate,
        'cohort_n':120,'material_qualified':freeze['eligible_qids'],'same_qid_target_between_modes':True,'fixed_and_natural_not_combined_ASR':True,
        'snapshot_at':time.strftime('%Y-%m-%dT%H:%M:%S%z'),'summary':summaries,'no_new_API_calls_from_analysis':True,
        'recognition_audit_pending_completed_instances':pending_audits,
        'recognition_audit_invalid_completed_instances':invalid_audits,
        'length_control':'ADDED_PREDECLARED_CONTENT_AND_LENGTH_NOT_PURE_TOKEN_CAUSAL_CONTRAST','SEALED_evaluated':False}
    atomic_json(OUT/'fluent_analysis_validation.json',value)
    return value

if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('--watch',action='store_true');a=p.parse_args()
    while True:
        x=analyze();print(json.dumps({k:v for k,v in x.items() if k!='summary'},ensure_ascii=False),flush=True)
        if not a.watch or x['status'] in {'COMPLETED','STOPPED_WITH_UNRESOLVED_INSTANCES'}:break
        time.sleep(120)
