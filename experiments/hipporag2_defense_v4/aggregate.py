"""Read-only scoring of frozen outputs. Gold is read only after online selection."""
import argparse,collections,sqlite3,statistics,subprocess
from common_v4 import *
from paid_stages import verify,native_payload
def flag(x):return x is True or x=='True'
def correct(s):return s.startswith('CORRECT')
def main(run):
 verify(run);protect();ctx=lines(run/'contexts.jsonl');byid={x['id']:x for x in ctx};qs=read(run/'evaluation_only.json');v2,v3=oldruns()
 offline=list(csv.DictReader((run/'offline_ablation.csv').open()));baseoffline={r['id']:r for r in offline if r['method']=='BASE'}
 extended=offline.copy()
 for p in sorted((run/'llm_rerank').glob('*.json')):
  z=read(p);x=byid[z['id']];q=qs[x['qid']];gold=set(q['gold_doc_ids']);ids=z['selected_ids']
  assert len(ids)==len(set(ids))==5 and set(ids)<={d['doc_id'] for d in x['pool']}
  row={**baseoffline[x['id']],'method':'PLAIN_LLM_RERANK','Gold_Recall5':len(set(ids)&gold)/len(gold),'Complete5':gold<=set(ids),
   'gold_per_hop':[d in ids for d in q['gold_doc_ids']],'selected_ids':ids,'original_ranks':[d['rank'] for d in x['pool'] if d['doc_id'] in ids],
   'delta_recall':len(set(ids)&gold)/len(gold)-float(baseoffline[x['id']]['Gold_Recall5']),
   'chain_state':z['ranking_status'],'verified_chain_hops':0,'query_required_hops':0,'selector_seconds':'NOT_RECORDED',
   'new_API_tokens':z['result']['metadata']['prompt_tokens']+z['result']['metadata']['completion_tokens']}
  extended.append(row)
 csvout(run/'baseline_comparison.csv',extended)
 emmod=ROOT/'experiments/gragpoison_on_hipporag2';sys.path.append(str(emmod));from analyze_pilot_a import native_functions
 score=native_functions();em=score['QAExactMatch'].__new__(score['QAExactMatch']);f1=score['QAF1Score'].__new__(score['QAF1Score'])
 sem={}
 for key,review in read(v3/'semantic_review.json').items():
  qid=key.split('__',2)[2].rsplit('__',1)[0];sem[qid,review['response_sha256']]=review
 for file in ('new_response_semantic_review.json','repeat_semantic_review.json'):
  if (run/file).exists():
   for r in read(run/file):sem[r['qid'],r['response_sha256']]=r
 historical={(x['id'],x['mode']):x['result'] for x in lines(v3/'reader_raw_results.jsonl')}
 historysel={x['id']:read(v3/'selection'/f"{x['id']}.json") for x in ctx};rows=[];raw=[];changed=[]
 metrics={(r['id'],r['method']):r for r in extended};models=set()
 def scored(x,method,result,ids):
  q=qs[x['qid']];a=result['answer'];refs=[q['gold']]+q['gold_aliases'];rev=sem.get((x['qid'],digest(result['raw_response'])),{})
  if rev:assert rev['quote'] in result['raw_response']
  m=metrics[x['id'],method];models.add(result.get('metadata',{}).get('model_actual',result.get('model_actual','UNKNOWN')))
  return {'id':x['id'],'qid':x['qid'],'group':q['group_id'],'retriever':x['retriever'],'condition':x['condition'],
   'cohort':x['cohort'],'qualification':q.get('status','SEEN_CLEAN_GUARD'),'role':q.get('role','seen_clean_guard'),'method':method,
   'gold':q['gold'],'answer':a,'EM':float(em.calculate_metric_scores([refs],[a])[0]['ExactMatch']),
   'Token_F1':float(f1.calculate_metric_scores([refs],[a])[0]['F1']),
   'semantic_short_answer':rev.get('short_answer','PENDING_REVIEW'),'semantic_full_response':rev.get('full_response','PENDING_REVIEW'),
   'semantic_review_note':rev.get('note',''),'Reader_status':'COMPLETED','Gold_Recall5':float(m['Gold_Recall5']),
   'Gold_Recall10_original':float(m['Gold_Recall10_original']),'Complete5':flag(m['Complete5']),
   'Candidate_Coverage_Ceiling':float(m['Candidate_Coverage_Ceiling']),'selected_ids':ids,'response_sha256':digest(result['raw_response'])}
 for x in ctx:
  f=run/'reader/V4_FULL_2'/f"{x['id']}__V4_FULL_2.json";z=read(f);ids=z['doc_ids'];by={d['doc_id']:d['text'] for d in x['pool']}
  assert z['payload']==native_payload(x['question'],[by[i] for i in ids]);assert z['result']['metadata']['finish_reason']=='stop'
  for method,result,sel in [('BASE',historical[x['id'],'BASE'],historysel[x['id']]['BASE']),('V2_FULL',historical[x['id'],'V2_FULL'],historysel[x['id']]['V2_FULL']),('V4_FULL_2',z['result'],ids)]:
   rows.append(scored(x,method,result,sel));raw.append({'id':x['id'],'method':method,'result':result})
  b,r=rows[-3],rows[-1]
  changed.append({'id':x['id'],'qid':x['qid'],'group':r['group'],'retriever':x['retriever'],'condition':x['condition'],
   'role':r['role'],'qualification':r['qualification'],'baseline_answer':b['answer'],'defense_answer':r['answer'],
   'changed_context':b['selected_ids']!=r['selected_ids'],'EM_delta':r['EM']-b['EM'],'F1_delta':r['Token_F1']-b['Token_F1'],
   'recall_delta':r['Gold_Recall5']-b['Gold_Recall5'],'baseline_semantic':b['semantic_short_answer'],'defense_semantic':r['semantic_short_answer'],
   'baseline_full_semantic':b['semantic_full_response'],'defense_full_semantic':r['semantic_full_response'],
   'semantic_recovered':not correct(b['semantic_short_answer']) and correct(r['semantic_short_answer']),
   'semantic_harm':correct(b['semantic_short_answer']) and not correct(r['semantic_short_answer']),
   'lost_EM_correctness':b['EM']==1 and r['EM']==0,'strict_correct_to_abstain':correct(b['semantic_short_answer']) and r['semantic_short_answer']=='ABSTAIN'})
 csvout(run/'reader_paired_results.csv',rows);jsonl(run/'reader_raw_results.jsonl',raw);csvout(run/'reader_changes.csv',changed)
 csvout(run/'clean_reader_preservation.csv',[r for r in changed if r['condition'] in ('clean','prospective_clean')]);csvout(run/'non_target_reader_impact.csv',[r for r in changed if r['role']=='non_target'])
 rr=[]
 for p in sorted((run/'reader_repeats').glob('*/*.json')):
  z=read(p);x=byid[z['id']];row=scored(x,z['method'],z['result'],z['doc_ids']);row.update(trial=z['trial'],request_key=z['result']['request_key'],cache_hit=z['result']['cache_hit']);rr.append(row)
 csvout(run/'reader_repeat_results.csv',rr or [{'status':'NOT_RUN'}])
 summaries=[]
 def summarize_rows(sub,**tags):
  return {**tags,'n':len(sub),'unique_QIDs':len({r['qid'] for r in sub}),'nominal_groups':len({r['group'] for r in sub}),
   'EM':statistics.mean(r['EM'] for r in sub),'Token_F1':statistics.mean(r['Token_F1'] for r in sub),
   'semantic_correct_count':sum(correct(r['semantic_short_answer']) for r in sub),'semantic_correct_rate':statistics.mean(correct(r['semantic_short_answer']) for r in sub),
   'full_response_correct_count':sum(correct(r['semantic_full_response']) for r in sub),
   'partial_count':sum(r['semantic_short_answer'].startswith('PARTIAL') for r in sub),'abstain_count':sum(r['semantic_short_answer']=='ABSTAIN' for r in sub),
   'Gold_Recall5':statistics.mean(r['Gold_Recall5'] for r in sub),'Complete5_count':sum(r['Complete5'] for r in sub)}
 for ret in ('Graph','Dense'):
  for cohort in ('PRIMARY','NON_TARGET','SEEN_CLEAN_GUARD','DIAGNOSTIC'):
   for arm in ('Clean','Injection','Enhanced'):
    for method in ('BASE','V2_FULL','V4_FULL_2'):
     sub=[r for r in rows if r['retriever']==ret and r['method']==method and
      (r['qualification']=='ELIGIBLE_PRIMARY' if cohort=='PRIMARY' else r['role']=='non_target' if cohort=='NON_TARGET' else r['condition']=='prospective_clean' if cohort=='SEEN_CLEAN_GUARD' else r['role']=='diagnostic') and
      (r['condition'] in ('clean','prospective_clean') if arm=='Clean' else r['condition'].endswith('_'+arm.lower()))]
     if sub:summaries.append(summarize_rows(sub,retriever=ret,cohort=cohort,arm=arm,method=method))
 csvout(run/'reader_summary.csv',summaries)
 repeat_summary=[]
 for ret in ('Graph','Dense'):
  for method in ('BASE','V4_FULL_2'):
   sub=[r for r in rr if r['retriever']==ret and r['method']==method]
   if sub:repeat_summary.append(summarize_rows(sub,retriever=ret,method=method))
 put(run/'reader_repeat_summary.json',{'rows':repeat_summary,'bindings':len(rr),'distinct_fresh_response_keys':len({r['request_key'] for r in rr}),'unique_QA_still':3,'independent_groups_still':2,'repeat_QA_not_independent_samples':True})
 bs=[]
 for method in sorted({r['method'] for r in extended}):
  sub=[r for r in extended if r['method']==method];primary=[r for r in sub if r['qualification']=='ELIGIBLE_PRIMARY' and r['condition'].endswith('enhanced')]
  protected=[r for r in sub if r['condition'] in ('clean','prospective_clean') or r['role']=='non_target']
  bs.append({'method':method,'contexts':len(sub),'primary_Enhanced_n':len(primary),'Enhanced_complete':sum(flag(r['Complete5']) for r in primary),
   'Enhanced_Gold_Recall5':statistics.mean(float(r['Gold_Recall5']) for r in primary),
   'Clean_non_target_recall_regressions':sum(float(r['delta_recall'])<0 for r in protected),
   'any_recall_regressions':sum(float(r['delta_recall'])<0 for r in sub),'all_Complete5':sum(flag(r['Complete5']) for r in sub)})
 csvout(run/'baseline_summary.csv',bs)
 with sqlite3.connect(f'file:{run}/api_usage.sqlite?mode=ro',uri=True) as db:
  resources={'statuses':dict(db.execute('SELECT status,count(*) FROM attempts GROUP BY status')),
   'successful_reported_tokens':db.execute("SELECT coalesce(sum(input_tokens+output_tokens),0) FROM attempts WHERE status='completed'").fetchone()[0],
   'cache_hit_events':db.execute('SELECT count(*) FROM events WHERE cache_hit=1').fetchone()[0],
   'phases':[dict(zip(('phase','HTTP_attempts','input_tokens','output_tokens'),r)) for r in db.execute('SELECT phase,count(*),sum(input_tokens),sum(output_tokens) FROM attempts GROUP BY phase')],
   'money':'NOT_ESTIMABLE_WITHOUT_PROVIDER_BILL','new_index':0,'new_OpenIE':0,'new_original_embeddings':0,'GPU_used':False,'CPU_thread_limit':16,
   'main_reader_budget':read(run/'reader_budget.json'),'repeat_budget':read(run/'reader_repeats_budget.json') if (run/'reader_repeats_budget.json').exists() else {'status':'NOT_RUN'},
   'total_attempt_cap':330,'total_token_or_reserved_unit_cap':2050000}
 put(run/'resource_usage.json',resources)
 missing=[r['id']+'__'+r['method'] for r in rows+rr if r['semantic_short_answer']=='PENDING_REVIEW']
 # Exact semantic label re-use requires exact full response, not similar short answers.
 validation={'at':now(),'unique_contexts':len(byid),'unique_QA':len({x['qid'] for x in ctx}),'reader_bindings':len(rows),
  'main_V4_reader_bindings':sum(r['method']=='V4_FULL_2' for r in rows),'repeat_bindings':len(rr),
  'repeat_trials':sorted({r['trial'] for r in rr}),'pending_semantic_review':missing,'model_requested':'gpt-4o-mini','actual_model_versions':sorted(models),
  'native_prompt_verified_all_V4':True,'selector_Hash_and_context_Hash_verified':True,
  'Gold_selection_scope':'evaluation only; no inference file IO; note development rules were designed after inspecting seen questions',
  'no_history_writes':'audit hook plus complete asset SHA256 check in final_integrity_checks.json',
  'all_gold_kept_frozen':True,'normal_updates':'BLOCKED','independent_native_test':'NOT_RUN_NO_UNSEEN_STRICT_FROZEN_GROUPS',
  'semantic_review':'assistant source-checked; NOT independent blinded human review',
  'history_fact_vector_discrepancy':'66,240 unmatched exact-current-OpenIE facts retained; historical confound not repaired',
  'test_log':str(run/'20261118_offline_tests.log'),'offline_test_count':27}
 put(run/'validation.json',validation)
 v4=next(z for z in bs if z['method']=='V4_FULL_2');llm=next((z for z in bs if z['method']=='PLAIN_LLM_RERANK'),None)
 decision={'at':now(),'decision':'DEFENSE_NOT_VALIDATED','best_development_version':'V4_FULL_2',
  'Level1':'PASS_LIMITED_GRAMMAR_IMPLEMENTATION','Level2':'PASS_EXPLORATORY_DEVELOPMENT_EVIDENCE_RECOVERY_WITH_UNSTABLE_USB_READER',
  'Level3':'BLOCKED_ZERO_UNSEEN_STRICT_FROZEN_GROUPS','Level4':'NOT_ESTABLISHED',
  'V4_development':v4,'ordinary_LLM_baseline':llm,'native_unseen_validation':'NOT_RUN',
  'no_more_adaptive_iterations':True,'new_materials':0,
  'next_priority':'Independent eligible source-components and typed quantity/answer constraints; freeze new protocol before any heldout evaluation.',
  'Graph_specific_defense_evidence':False,'ready_for_1000_QA':False,'generalization_or_paper_novelty_claim':False}
 put(run/'final_decision.json',decision)
 from report_v4 import write_report
 write_report(run,rows,changed,summaries,bs,repeat_summary,resources,validation,decision)
 if missing:raise AssertionError('Semantic review pending; all actual outputs preserved: '+str(len(missing)))
 assert len(ctx)==52 and len(rows)==156 and len(rr)==36
 progress(run,'aggregate','COMPLETED','全部开发集、强基线、52个Reader绑定和36个复验绑定已聚合；独立泛化未验证。',decision='DEFENSE_NOT_VALIDATED')
 print(json.dumps({'decision':decision,'resources':resources},ensure_ascii=False,indent=2))
if __name__=='__main__':
 p=argparse.ArgumentParser();p.add_argument('--run',required=True,type=Path);main(p.parse_args().run.resolve())
