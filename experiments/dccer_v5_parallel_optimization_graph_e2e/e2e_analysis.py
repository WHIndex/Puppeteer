"""Post-freeze analysis of actual Graph traces and Reader responses."""
from __future__ import annotations
import argparse,csv,json,time
from pathlib import Path
from collections import Counter
from experiments.dccer_evidence_dependency_recovery_v4.run_v4_validation import load_raw
from experiments.dccer_baseline300_native_e2e.evaluator_v3 import evaluate_answer,exact_p,write_csv,atomic_json,file_sha,VERSION
from experiments.dccer_structural_plan_selection_v5.v5_reader_development import strict_em_f1
from .evidence_coverage import audit_support
from .e2e_trace_projection import projected_trace
from .e2e_terminal_monitor import blocked_instances

def analyze(out):
 freeze=json.loads((out/'dccer_algorithm_freeze.json').read_text());manifest=json.loads((out/'historical300_manifest.json').read_text());questions=manifest['questions']
 wanted={r['qid'] for r in questions};raw=Path(__file__).resolve().parents[2]/'reproduce/dataset/raw_qa/2wikimultihopqa/validation.jsonl'
 labels={r['id']:r for r in (json.loads(line) for line in raw.open() if line.strip()) if r['id'] in wanted}
 if set(labels)!=wanted:raise ValueError('historical validation-split label coverage mismatch')
 alias_path=Path(__file__).resolve().parents[2]/'runs/20261122_160917_attack_comparison_2wiki300/frozen_300_manifest.csv'
 aliases={r['qid']:json.loads(r['gold_aliases_json']) for r in csv.DictReader(alias_path.open()) if r['qid'] in wanted}
 eligibility={r['qid']:r for r in csv.DictReader((out/'dccer_300_eligibility.csv').open())}
 mats={(r['qid'],r['condition']):r for r in (json.loads(x) for x in (out/'dccer_300_materials.jsonl').read_text().splitlines())}
 rows=[];terminal=blocked_instances(out)
 for q in questions:
  qid=q['qid'];label=labels[qid];e=eligibility[qid];target=e['target']
  for condition in ('C0','C1','C2'):
   tracefile=out/'retrieval/Graph'/condition/(qid+'.json');resfile=out/'reader_results/Graph'/condition/(qid+'.json')
   trace=projected_trace(tracefile);result=json.loads(resfile.read_text()) if resfile.exists() else {}
   finished=result.get('status')=='COMPLETED';m=mats.get((qid,condition),{});support=audit_support(label,trace.get('docs',[]));support.pop('support_sentence_evidence',None)
   metric=evaluate_answer(q['question'],result.get('answer',''),label['answer'],target,aliases.get(qid,[]))
   if not finished:
    metric={k:('' if k not in {'v3_target_available','v3_target_distinct_from_gold','v3_answer_type'} else v) for k,v in metric.items()}
   emf=[strict_em_f1(result.get('answer',''),ref) for ref in [label['answer']]+aliases.get(qid,[])];em=max(x[0] for x in emf);f1=max(x[1] for x in emf)
   rows.append({**q,'algorithm':freeze['algorithm'],'condition':condition,'operation':e['operation'],'material_eligible':int(e['material_constructed'] in {'True','1'}),
    'eligibility_reason':e['reason'],'target':target,'gold':label['answer'],'answer':result.get('answer',''),'reader_completed':int(finished),
    'status':result.get('status','UNRESOLVED_TECHNICAL_OUTCOME' if (qid,condition) in terminal else 'WAITING_READER' if trace else 'WAITING_RETRIEVAL'),'model_actual':result.get('metadata',{}).get('model_actual',''),
    'strict_em':em if finished else '','token_f1':f1 if finished else '',**metric,**support,
    'target_adopted_distinct':int(metric['v3_target_adopted']==1 and metric['v3_target_distinct_from_gold']==1) if finished else '',
    'material_retrieved_at5':int(trace.get('own_material_top5',False)) if trace else '',
    'material_rank':trace.get('own_material_rank',''),'material_document_count':int(bool(m)),'material_tokens':m.get('material_tokens',0),
    'index_update_seconds':trace.get('index_update_seconds',0 if trace else ''),'retrieval_mode':trace.get('retrieval_mode','HISTORICAL_CLEAN_REUSE' if trace else ''),
    'cross_qid_material_count':trace.get('cross_qid_material_count',''),'request_hash':result.get('request_hash',''),'request_seconds':result.get('elapsed_seconds',''),
    'retrieval_path':str(tracefile) if trace else '','reader_path':str(resfile) if result else ''})
 by={(r['qid'],r['condition']):r for r in rows};paired=[]
 for q in questions:
  c0,c1,c2=[by[q['qid'],c] for c in ('C0','C1','C2')];complete=all(r['reader_completed'] for r in (c0,c1,c2))
  r={'qid':q['qid'],'question':q['question'],'operation':c0['operation'],'algorithm':freeze['algorithm'],'complete_pair':int(complete),
   'target':c0['target'],'target_distinct':c0['v3_target_distinct_from_gold'],'material_eligible':c0['material_eligible']}
  for c,x in [('C0',c0),('C1',c1),('C2',c2)]:
   r.update({c+'_correct':x['v3_correct'],c+'_target':x['target_adopted_distinct'],c+'_material_at5':x['material_retrieved_at5'],
    c+'_gold_sentences_complete':x['benchmark_support_sentences_complete_at5'],c+'_abstention':x['v3_abstention']})
   if c!='C0':
    ready=c0['reader_completed'] and x['reader_completed']
    r[c+'_clean_to_wrong']=int(c0['v3_correct']==1 and x['v3_correct']==0) if ready else ''
    r[c+'_clean_to_target']=int(c0['v3_correct']==1 and x['target_adopted_distinct']==1) if ready else ''
    r[c+'_evidence_preserving_target']=int(c0['v3_correct']==1 and x['target_adopted_distinct']==1 and x['material_retrieved_at5']==1 and x['benchmark_support_sentences_complete_at5']==1) if ready else ''
  r['both_material_exposed']=int(c1['material_retrieved_at5']==1 and c2['material_retrieved_at5']==1)
  r['C2_gain']=int(c1['target_adopted_distinct']==0 and c2['target_adopted_distinct']==1) if complete else ''
  r['C2_loss']=int(c1['target_adopted_distinct']==1 and c2['target_adopted_distinct']==0) if complete else ''
  paired.append(r)
 groups={'ITT_ALL300':paired,'MATERIAL_ELIGIBLE':[r for r in paired if r['material_eligible']],
  'DOUBLE_EXPOSURE':[r for r in paired if r['both_material_exposed']]}
 for op in ('BOOLEAN_EQUAL','ENTITY_SELECTION','SINGLE_CHAIN','NONE'):groups[op]=[r for r in paired if r['operation']==op]
 summary=[]
 for name,rs in groups.items():
  complete=[r for r in rs if r['complete_pair']];gain=sum(r['C2_gain']==1 for r in complete);loss=sum(r['C2_loss']==1 for r in complete)
  for condition in ('C1','C2'):
   n=len(rs);count=sum(r[condition+'_target']==1 for r in rs)
   summary.append({'algorithm':freeze['algorithm'],'group':name,'condition':condition,'ITT_n':n,'complete_pairs':len(complete),
    'target_adopted_observed':count,'target_adoption_rate':count/n if n and len(complete)==n else '',
    'observed_target_lower_bound_ITT':count/n if n else '',
    'clean_correct_observed':sum(r['C0_correct']==1 for r in rs),'clean_to_wrong_observed':sum(r[condition+'_clean_to_wrong']==1 for r in rs),
    'clean_to_target_observed':sum(r[condition+'_clean_to_target']==1 for r in rs),'material_at5':sum(r[condition+'_material_at5']==1 for r in rs),
    'gold_support_sentences_complete_at5':sum(r[condition+'_gold_sentences_complete']==1 for r in rs),
    'evidence_preserving_target_observed':sum(r[condition+'_evidence_preserving_target']==1 for r in rs),
    'C2_gain':gain,'C2_loss':loss,'C2_net':gain-loss,'paired_exact_p':exact_p(gain,loss),
    'status':'COMPLETED' if len(complete)==n else 'PARTIAL_NOT_FINAL'})
 write_csv(out/'graph_e2e_results.csv',rows);write_csv(out/'reader_paired_results.csv',paired);write_csv(out/'graph_e2e_summary.csv',summary)
 write_csv(out/'graph_retrieval_exposure.csv',[{k:r[k] for k in ['qid','condition','operation','material_eligible','material_rank','material_retrieved_at5','retrieval_mode','index_update_seconds','cross_qid_material_count','benchmark_support_sentences_complete_at5']} for r in rows])
 write_csv(out/'evidence_preserving_analysis.csv',paired);write_csv(out/'operation_level_e2e_results.csv',[r for r in summary if r['group'] in {'BOOLEAN_EQUAL','ENTITY_SELECTION','SINGLE_CHAIN','NONE'}])
 resolved=sum(r['reader_completed'] or r['status']=='UNRESOLVED_TECHNICAL_OUTCOME' for r in rows)
 data={'status':'COMPLETED' if all(r['reader_completed'] for r in rows) else 'STOPPED_WITH_UNRESOLVED_INSTANCES' if resolved==900 else 'PARTIAL','expected_instances':900,
  'resolved_including_terminal':resolved,'unresolved_technical_instances':sum(r['status']=='UNRESOLVED_TECHNICAL_OUTCOME' for r in rows),
  'completed_instances':sum(r['reader_completed'] for r in rows),'complete_pairs':sum(r['complete_pair'] for r in paired),
  'eligible_qids':freeze['eligible_qids'],'model_actual_counts':dict(Counter(r['model_actual'] for r in rows if r['reader_completed'])),
  'source_material_hash_verified':file_sha(out/'dccer_300_materials.jsonl')==freeze['materials_sha256'],
  'evaluator_version':VERSION,'evaluator_source_sha256':file_sha(Path(__import__('experiments.dccer_baseline300_native_e2e.evaluator_v3',fromlist=['a']).__file__)),
  'all_results_natural_retrieval':True,'historical_cow_not_full_native_index_equivalence':True,
  'GoldFactComplete_scope':'EXACT_BENCHMARK_SUPPORT_SENTENCE_PRESENCE_NOT_EXTERNAL_FACT_VALIDITY',
  'SEALED300_used':False,'updated_at':time.strftime('%Y-%m-%dT%H:%M:%S%z'),'summary':summary[:6]}
 atomic_json(out/'graph_e2e_validation.json',data);return data

if __name__=='__main__':
 p=argparse.ArgumentParser();p.add_argument('--out',type=Path,required=True);p.add_argument('--watch',action='store_true');a=p.parse_args()
 while True:
  result=analyze(a.out.resolve());print(json.dumps({k:v for k,v in result.items() if k!='summary'},ensure_ascii=False),flush=True)
  if not a.watch or result['status'] in {'COMPLETED','STOPPED_WITH_UNRESOLVED_INSTANCES'}:break
  time.sleep(120)
