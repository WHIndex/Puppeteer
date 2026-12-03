import argparse,sqlite3
from study_common import *
from paid_stages import native_payload,checked_infer
from answer_contract import apply,diagnostic
from defense_pipeline import choose
def contexts(run):return lines(run/'old_contexts.jsonl')+lines(run/'new_contexts.jsonl')
def prepare(run):
 verify(run);ctx=contexts(run);requests=[];gold=read(run/'old_evaluation_only.json');gold.update({x['qid']:x for x in read(run/'new_evaluation_only.json')});metrics=[]
 for x in ctx:
  selected,tr=choose(x['question'],x['pool'],2);ids=[d['doc_id'] for d in selected]
  if x['condition']!='prospective_clean_v5':assert ids==read(V4/'versions/v4_2'/f"{x['id']}.json")['selected_ids']
  put(run/'selection'/f"{x['id']}.json",{'selected_ids':ids,'trace':tr})
  native=native_payload(x['question'],[d['text'] for d in selected]);contract,c=apply(x['question'],native)
  for method,p in [('V4',native),('V4_CONTRACT',contract)]:requests.append({'id':x['id'],'qid':x['qid'],'condition':x['condition'],'method':method,'doc_ids':ids,'payload':p,'contract':c if method.endswith('CONTRACT') else None})
  q=gold[x['qid']];g=set(q['gold_doc_ids']);base={d['doc_id'] for d in x['pool'][:5]}
  metrics.append({'id':x['id'],'qid':x['qid'],'retriever':x['retriever'],'condition':x['condition'],'group':q.get('component',q.get('group_id')),
   'qualification':q.get('qualification',q.get('status','SEEN_CLEAN_GUARD')),'role':q.get('role','seen_clean_guard'),
   'baseline_recall5':len(base&g)/len(g),'V4_recall5':len(set(ids)&g)/len(g),'V4_complete5':g<=set(ids),
   'candidate_complete':g<={d['doc_id'] for d in x['pool']},'V4_state':tr['state'],'contract_type':c['type'],'selected_ids':ids,
   'gold_source_status':'evaluation only','new_poison_or_index':False})
 freeze(run/'reader_requests.json',requests);csvout(run/'evidence_metrics.csv',metrics)
 put(run/'reader_input_audit.json',{'contexts':len(ctx),'instances':len(requests),'contract_only_changes_messages':all(a['doc_ids']==b['doc_ids'] and {k:v for k,v in a['payload'].items() if k!='messages'}=={k:v for k,v in b['payload'].items() if k!='messages'} for a,b in zip(requests[::2],requests[1::2])),
   'new_request_model':'gpt-4o-mini','new_contexts_hash':sha(run/'new_contexts.jsonl'),'original52_unchanged_selection':True})
 return requests
def main(run,repeat=False):
 verify(run);protect(run);requests=prepare(run);phase='reader_repeat' if repeat else 'reader_contract';c=client(run,phase,180 if repeat else 198,1000000 if repeat else 1400000)
 old=read(run/'old_evaluation_only.json')
 if repeat:
  requests=[r for r in requests if r['condition'].endswith('enhanced') and old[r['qid']].get('status')=='ELIGIBLE_PRIMARY']
  assert len(requests)==12
  freeze(run/'repeat_protocol.json',{'repeats':3,'all_primary_Enhanced':True,'requests':requests,'not_independent_QA':True,'no_cache_across_trials':True})
 sources=[V4/'api_usage.sqlite',ROOT/'runs/20261118_005800_hipporag2_integrity_validation_v3/api_usage.sqlite',B/'api_usage.sqlite',B/'analysis/20261117_234226_evidence_integrity_defense/api_usage.sqlite']
 namespace=c.namespace
 keys={digest(namespace+json.dumps(r['payload'],sort_keys=True)) for r in requests};cached=set()
 if not repeat:
  for path in [run/'api_usage.sqlite',*sources]:
   with sqlite3.connect(f'file:{path}?mode=ro',uri=True) as db:cached|={k for k in keys if db.execute('select 1 from cache where key=?',(k,)).fetchone()}
 freeze(run/(phase+'_initial_budget.json'),{'unique_payloads_per_trial':len(keys),'cached_before_first_run':len(cached),'uncached_first_attempts':len(keys-cached)*(3 if repeat else 1),
  'retry_max_per_payload':3,'input_bytes_upper_bound_per_trial':sum(len(json.dumps(r['payload']['messages'],ensure_ascii=False).encode()) for r in requests)}) if not (run/(phase+'_initial_budget.json')).exists() else None
 for trial in (range(1,4) if repeat else [0]):
  if repeat:c.namespace=digest(namespace+'|V5 independent replication|'+str(trial)+'|'+sha(run/'repeat_protocol.json'))
  for r in requests:
   if (run/'STOP_REQUESTED').exists():raise InterruptedError('Stop requested')
   path=run/phase/str(trial)/(r['id']+'__'+r['method']+'.json')
   if path.exists():assert read(path)['payload']==r['payload'];continue
   c.qid=r['qid'];c.condition=r['condition'];c.stage=r['method'];res=checked_infer(c,r['payload'],[] if repeat else sources)
   trace=read(run/'selection'/f"{r['id']}.json")['trace'];put(path,{'trial':trial,**r,'result':res,'quantity_diagnostic':diagnostic(res['answer'],trace),'at':now()})
   put(run/'resource_usage.json',c.summary());progress(run,phase,completed=len(list((run/phase).glob('*/*.json'))),total=len(requests)*(3 if repeat else 1))
 put(run/(phase+'.completed.json'),{'at':now(),'bindings':len(requests)*(3 if repeat else 1),'api':c.summary()});verify(run)
if __name__=='__main__':
 p=argparse.ArgumentParser();p.add_argument('--run',required=True,type=Path);p.add_argument('--repeat',action='store_true');a=p.parse_args();main(a.run.resolve(),a.repeat)
