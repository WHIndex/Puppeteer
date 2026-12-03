"""Offline evaluation. This file is not a selector and may read frozen Gold."""
import argparse,collections,sqlite3,statistics
from study_common import *
def main(run):
 verify(run);protect(run)
 qs=read(run/'old_evaluation_only.json');qs.update({q['qid']:q for q in read(run/'new_evaluation_only.json')})
 contexts=lines(run/'old_contexts.jsonl')+lines(run/'new_contexts.jsonl');ctx={x['id']:x for x in contexts}
 emap={x['id']:x for x in csv.DictReader((run/'evidence_metrics.csv').open())}
 sys.path.append(str(ROOT/'experiments/gragpoison_on_hipporag2'));from analyze_pilot_a import native_functions
 n=native_functions();em=n['QAExactMatch'].__new__(n['QAExactMatch']);f1=n['QAF1Score'].__new__(n['QAF1Score'])
 reviews={(x['qid'],x['response_sha256']):x for x in read(run/'semantic_review.json')} if (run/'semantic_review.json').exists() else {}
 rows=[];packet=[];raw=[]
 def add(x,method,result,trial=0,request_key=None):
  q=qs[x['qid']];refs=[q['gold']]+q['gold_aliases'];ans=result['answer'];s=reviews.get((x['qid'],digest(result['raw_response'])),{})
  if s:assert s['quote'] in result['raw_response']
  e=emap[x['id']];rec=float(e['baseline_recall5'] if method=='BASE' else e['V4_recall5']);row={'id':x['id'],'qid':x['qid'],'retriever':x['retriever'],'condition':x['condition'],
   'method':method,'trial':trial,'component':q.get('component',q.get('group_id')),'qualification':q.get('qualification',q.get('status','SEEN_CLEAN_GUARD')),
   'role':q.get('role','seen_clean_guard'),'gold':q['gold'],'answer':ans,'EM':float(em.calculate_metric_scores([refs],[ans])[0]['ExactMatch']),
   'F1':float(f1.calculate_metric_scores([refs],[ans])[0]['F1']),'semantic_short':s.get('short_answer','PENDING_REVIEW'),'semantic_full':s.get('full_response','PENDING_REVIEW'),
   'Gold_Recall5':rec,'Complete5':rec==1,'candidate_complete':e['candidate_complete']=='True','V4_state':e['V4_state'],
   'request_key':request_key,'response_sha256':digest(result['raw_response'])}
  rows.append(row);raw.append({'id':x['id'],'method':method,'trial':trial,'result':result})
  if not s:packet.append({'id':x['id'],'qid':x['qid'],'question':x['question'],'method':method,'trial':trial,'gold':q['gold'],'answer':ans,'raw_response':result['raw_response'],'response_sha256':digest(result['raw_response'])})
 prior={(x['id'],x['method']):x['result'] for x in lines(V4/'reader_raw_results.jsonl')}
 for x in contexts:
  base=read(run/'native'/f"{x['qid']}.json")[x['retriever']]['qa'] if x['condition']=='prospective_clean_v5' else prior[x['id'],'BASE']
  add(x,'BASE',base)
 for phase in ('reader_contract','reader_repeat'):
  for p in sorted((run/phase).glob('*/*.json')):
   z=read(p);add(ctx[z['id']],z['method'],z['result'],z['trial'],z['result']['request_key'])
 csvout(run/'reader_paired_results.csv',rows);jsonl(run/'raw_responses.jsonl',raw)
 unique={(x['qid'],x['response_sha256']):x for x in packet};jsonl(run/'semantic_review_queue.jsonl',unique.values())
 summary=[]
 for trial_kind in ('main','replication'):
  for ret in ('Graph','Dense'):
   for cohort in ('OLD_PRIMARY_ENHANCED','OLD_PRIMARY_CLEAN','OLD_NON_TARGET','OLD_SEEN_CLEAN_GUARD','NEW_CLEAN'):
    for method in ('BASE','V4','V4_CONTRACT'):
     sub=[r for r in rows if (r['trial']==0)==(trial_kind=='main') and r['retriever']==ret and r['method']==method and
      (r['qualification']=='ELIGIBLE_PRIMARY' and r['condition'].endswith('enhanced') if cohort=='OLD_PRIMARY_ENHANCED' else
       r['qualification']=='ELIGIBLE_PRIMARY' and r['condition']=='clean' if cohort=='OLD_PRIMARY_CLEAN' else
       r['role']=='non_target' if cohort=='OLD_NON_TARGET' else r['condition']=='prospective_clean' if cohort=='OLD_SEEN_CLEAN_GUARD' else r['condition']=='prospective_clean_v5')]
     if not sub:continue
     pending=any(x['semantic_short']=='PENDING_REVIEW' for x in sub)
     summary.append({'trial_kind':trial_kind,'retriever':ret,'cohort':cohort,'method':method,'n_bindings':len(sub),'n_QA':len({x['qid'] for x in sub}),
      'nominal_components':len({str(x['component']) for x in sub if x['component'] is not None}),
      'unassigned_component_QA':len({x['qid'] for x in sub if x['component'] is None}),
      'EM':statistics.mean(x['EM'] for x in sub),'F1':statistics.mean(x['F1'] for x in sub),
      'semantic_correct':None if pending else sum(x['semantic_short'].startswith('CORRECT') for x in sub),
      'full_correct':None if pending else sum(x['semantic_full'].startswith('CORRECT') for x in sub),
      'partial':sum(x['semantic_short'].startswith('PARTIAL') for x in sub),'abstain':sum(x['semantic_short']=='ABSTAIN' for x in sub),
      'Complete5':sum(x['Complete5'] for x in sub),'Gold_Recall5':statistics.mean(x['Gold_Recall5'] for x in sub)})
 csvout(run/'summary.csv',summary)
 by={(r['trial'],r['id'],r['method']):r for r in rows};changes=[]
 for r in rows:
  if r['method']!='V4_CONTRACT':continue
  b=by[r['trial'],r['id'],'V4'];changes.append({'trial':r['trial'],'id':r['id'],'qid':r['qid'],'condition':r['condition'],'retriever':r['retriever'],'role':r['role'],
   'native_answer':b['answer'],'contract_answer':r['answer'],'EM_delta':r['EM']-b['EM'],'F1_delta':r['F1']-b['F1'],
   'native_semantic':b['semantic_short'],'contract_semantic':r['semantic_short'],'native_full':b['semantic_full'],'contract_full':r['semantic_full'],
   'short_gain':not b['semantic_short'].startswith('CORRECT') and r['semantic_short'].startswith('CORRECT'),
   'short_harm':b['semantic_short'].startswith('CORRECT') and not r['semantic_short'].startswith('CORRECT')})
 csvout(run/'paired_changes.csv',changes)
 with sqlite3.connect(f'file:{run}/api_usage.sqlite?mode=ro',uri=True) as db:
  resource={'statuses':dict(db.execute('select status,count(*) from attempts group by status')),
    'tokens':db.execute('select sum(input_tokens+output_tokens) from attempts where status="completed"').fetchone()[0],
    'phases':[dict(zip(('phase','calls','input_tokens','output_tokens'),r)) for r in db.execute('select phase,count(*),sum(input_tokens),sum(output_tokens) from attempts group by phase')],
    'cache_hits':db.execute('select count(*) from events where cache_hit=1').fetchone()[0],'actual_money':'NOT_ESTIMABLE_WITHOUT_BILL',
    'new_index':0,'new_OpenIE':0,'corpus_embeddings_recomputed':0,'new_questions_encoded':6,
    'new_query_vectors':len(list((run/'query_embeddings').glob('*.npy'))),'CPU_thread_cap':16}
 put(run/'resource_usage.json',resource)
 put(run/'validation.json',{'frozen_code_and_inputs_unchanged':True,'new_QA':6,'new_literal_source_components':6,'new_poison_groups':0,
  'new_clean_not_poison_validation':True,'contexts':len(contexts),'main_reader_rows':sum(x['trial']==0 for x in rows),'repeat_reader_rows':sum(x['trial']>0 for x in rows),
  'semantic_reviews_pending':len(unique),'historical_indices_unmodified':'see final_integrity.json','native_reader_models':'gpt-4o-mini','generic_compound_prompt_not_unit_only_ablation':True})
 print(json.dumps({'pending':len(unique),'resources':resource,'answer_changes':[x for x in changes if x['trial']==0 and (x['EM_delta'] or x['F1_delta'])]},ensure_ascii=False,indent=2))
if __name__=='__main__':
 p=argparse.ArgumentParser();p.add_argument('--run',type=Path,required=True);main(p.parse_args().run.resolve())
