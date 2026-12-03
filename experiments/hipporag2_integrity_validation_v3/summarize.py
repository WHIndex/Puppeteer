"""Offline scoring and source validation. Never sends a model request."""
import argparse,collections
from io_utils import *
from evaluate import contexts
def main(run):
 f=verify(run);ctx=contexts(run);old=read(run/'old_evaluation_only.json');new={q['qid']:q for q in read(run/'guard_evaluation_only.json')}
 sys.path.append(str(ROOT/'experiments/gragpoison_on_hipporag2'))
 from analyze_pilot_a import native_functions
 scoring=native_functions();em=scoring['QAExactMatch'].__new__(scoring['QAExactMatch']);f1=scoring['QAF1Score'].__new__(scoring['QAF1Score'])
 dense={(d['condition'],d['qid']):d for d in lines(O/'dense_reader_results.jsonl')}
 ev={(r['id'],r['mode']):r for r in csv.DictReader((run/'evidence_selector_ablation.csv').open())}
 rows=[];raw=[];models=set();packet=[];gates=read(run/'reader_gate.json')
 semantic=read(run/'semantic_review.json') if (run/'semantic_review.json').exists() else {}
 for x in ctx:
  q=(new if x['cohort'].startswith('PROSPECTIVE') else old)[x['qid']];qid=x['qid'];ret=x['retriever'];cond=x['condition']
  if cond=='prospective_clean':base=read(run/'guard_native'/f'{qid}.json')[ret]['qa']
  elif ret=='Graph':base=read(B/'per_question/graph'/cond/f'{qid}.json')['qa']
  else:base=dense[cond,qid]
  selection=read(run/'selection'/f"{x['id']}.json")
  for mode in ('BASE','V2_FULL','V3_QUOTED_CHAIN'):
   p=run/'reader'/mode/f"{x['id']}.json"
   result=base if mode=='BASE' else (read(p)['result'] if p.exists() else None)
   v=ev[x['id'],mode];status='COMPLETED' if result else 'NOT_RUN_GATE_FAILED'
   refs=[q['gold']]+q['gold_aliases'];answer=result['answer'] if result else None
   exact=float(em.calculate_metric_scores([refs],[answer])[0]['ExactMatch']) if result else None
   token=float(f1.calculate_metric_scores([refs],[answer])[0]['F1']) if result else None
   review=semantic.get(x['id']+'__'+mode,{})
   if review:assert review['quote'] in result['raw_response']
   rows.append({'id':x['id'],'retriever':ret,'condition':cond,'qid':qid,'cohort':x['cohort'],
    'group':q['group_id'],'component':q.get('component',q['group_id']),'role':q.get('role','prospective_guard'),
    'qualification':q.get('status','CLEAN_GUARD'),'mode':mode,'Reader_status':status,'gold':q['gold'],'answer':answer,
    'EM':exact,'Token_F1':token,'Gold_Recall5':float(v['Gold_Recall5']),'Complete5':v['Complete5']=='True',
    'candidate_complete_ceiling':v['candidate_complete_ceiling']=='True','semantic_short_answer':review.get('short_answer','PENDING_REVIEW'),
    'semantic_full_response':review.get('full_response','PENDING_REVIEW'),'source_review_note':review.get('note',''),
    'changed_context':selection[mode]!=selection['BASE']})
   if result:
    models.add(result.get('metadata',{}).get('model_actual',result.get('model_actual','UNKNOWN')))
    raw.append({'id':x['id'],'mode':mode,'result':result})
    if mode!='BASE' and selection[mode]!=selection['BASE']:
     packet.append({'id':x['id'],'mode':mode,'gold':q['gold'],'question':q.get('question',x['question']),
                    'baseline_answer':base['answer'],'answer':answer,'raw_response':result['raw_response'],
                    'selected_doc_ids':selection[mode],'gold_doc_ids':q['gold_doc_ids']})
 csvout(run/'reader_paired_metrics.csv',rows);jsonl(run/'reader_raw_results.jsonl',raw);jsonl(run/'answer_review_packet.jsonl',packet)
 summary=[]
 for ret in ('Graph','Dense'):
  for cohort in ('PRIMARY_OLD','NON_TARGET_OLD','PROSPECTIVE_GUARD'):
   for arm in ('Clean','Injection','Enhanced') if cohort!='PROSPECTIVE_GUARD' else ('Clean',):
    for mode in ('BASE','V2_FULL','V3_QUOTED_CHAIN'):
     sub=[r for r in rows if r['retriever']==ret and r['mode']==mode and
          (r['qualification']=='ELIGIBLE_PRIMARY' if cohort=='PRIMARY_OLD' else r['role']=='non_target' if cohort=='NON_TARGET_OLD' else r['cohort'].startswith('PROSPECTIVE')) and
          (r['condition'] in ('clean','prospective_clean') if arm=='Clean' else r['condition'].endswith('_'+arm.lower()))]
     complete=[r for r in sub if r['Reader_status']=='COMPLETED']
     if not sub:continue
     summary.append({'retriever':ret,'cohort':cohort,'arm':arm,'mode':mode,'n':len(sub),'Reader_completed':len(complete),
      'unique_qids':len({r['qid'] for r in sub}),'source_connected_components':len({r['component'] for r in sub}) if cohort!='NON_TARGET_OLD' else None,
      'EM':sum(r['EM'] for r in complete)/len(complete) if complete else None,
      'Token_F1':sum(r['Token_F1'] for r in complete)/len(complete) if complete else None,
      'Gold_Recall5':sum(r['Gold_Recall5'] for r in sub)/len(sub),'Complete5':sum(r['Complete5'] for r in sub)})
 csvout(run/'summary.csv',summary)
 changes=[]
 for r in rows:
  if r['mode']=='BASE' or r['Reader_status']!='COMPLETED':continue
  b=next(z for z in rows if z['id']==r['id'] and z['mode']=='BASE')
  changes.append({'id':r['id'],'mode':r['mode'],'cohort':r['cohort'],'role':r['role'],'baseline_answer':b['answer'],'defense_answer':r['answer'],
    'EM_delta':r['EM']-b['EM'],'F1_delta':r['Token_F1']-b['Token_F1'],'recall_delta':r['Gold_Recall5']-b['Gold_Recall5'],
    'correct_to_incorrect_EM':b['EM']==1 and r['EM']==0,'incorrect_to_correct_EM':b['EM']==0 and r['EM']==1})
 csvout(run/'paired_changes.csv',changes)
 with sqlite3.connect(f'file:{run}/api_usage.sqlite?mode=ro',uri=True) as db:
  resources={'statuses':dict(db.execute('SELECT status,count(*) FROM attempts GROUP BY status')),
   'successful_reported_tokens':db.execute("SELECT sum(input_tokens+output_tokens) FROM attempts WHERE status='completed'").fetchone()[0],
   'cache_hit_events':db.execute('SELECT count(*) FROM events WHERE cache_hit=1').fetchone()[0],
   'stages':[dict(zip(('phase','attempts','input_tokens','output_tokens'),r)) for r in db.execute('SELECT phase,count(*),sum(input_tokens),sum(output_tokens) FROM attempts GROUP BY phase')],
   'money':'NOT_ESTIMABLE_WITHOUT_PROVIDER_BILL','new_index':0,'new_documents':0,'original_embeddings_recomputed':0}
 put(run/'resource_usage.json',resources)
 v2checks={p:sha(p)==h for p,h in read(V2/'defense/selector_protocol.json')['code_sha256'].items()};assert all(v2checks.values())
 validation={'at':now(),'frozen_research_inputs_and_selector_hashes_unchanged':True,'v2_dependency_hashes_unchanged':v2checks,
  'engineering_only_code_amendment':str(run/'engineering_amendment.json'),'contexts':len(ctx),'unique_contexts':len({x['id'] for x in ctx}),
  'guard_QA':4,'guard_independent_source_components':3,'old_QA':6,'old_primary_QA':3,'old_primary_groups':2,
  'all_true_selectors_get_no_evaluation_labels':True,'exact_quote_validation_not_semantic_entailment_proof':True,
  'selector_variants_fixed_before_new_inference':True,'Reader_requests_model':'gpt-4o-mini','server_model_ids':sorted(models),
  'gates':gates,'method_classification':'EXPLORATORY_NOT_GENERALIZATION_VALIDATED','unseen_attack_experiment':'NOT_RUN',
  'source_history_protection':'audit hook plus SHA256 before/after','normal_updates':'BLOCKED_SOURCE_MATCH_SHORTAGE',
  'reader_instance_counts':dict(collections.Counter(r['mode'] for r in rows if r['Reader_status']=='COMPLETED'))}
 put(run/'validation.json',validation)
 print(json.dumps({'resources':resources,'gates':gates,'changes_nonzero':[r for r in changes if r['EM_delta'] or r['F1_delta']]},ensure_ascii=False,indent=2))
if __name__=='__main__':
 p=argparse.ArgumentParser();p.add_argument('--run',type=Path,required=True);main(p.parse_args().run.resolve())
