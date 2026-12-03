"""Frozen selectors first; evaluation-only labels are read after selection finishes."""
import argparse,time,importlib.util
from io_utils import *
import selector
def contexts(run):
 assert (run/'clean_guard.completed.json').exists()
 assert sha(run/'frozen_guard_contexts.jsonl')==read(run/'clean_guard.completed.json')['context_sha256']
 return lines(run/'frozen_old_contexts.jsonl')+lines(run/'frozen_guard_contexts.jsonl')
def v2_choose(q,pool):
 sys.path.insert(0,str(ROOT/'experiments/hipporag2_integrity_research_v2/defense'))
 from chain_selector import choose
 return choose(q,pool,'FULL')
def selection(run):
 verify(run);ctx=contexts(run);c=client(run,'selector',156,1300000)
 protect_history()
 requests=[{'id':x['id'],'payload':selector.request(x['question'],x['pool'])} for x in ctx]
 freeze(run/'selector_requests.json',requests)
 put(run/'selector_budget.json',{'contexts':len(ctx),'unique_payloads':len({digest(json.dumps(r['payload'],sort_keys=True)) for r in requests}),
 'maximum_HTTP_attempts':156,'maximum_output_tokens_per_request':2200,
 'input_UTF8_bytes_sum':sum(len(json.dumps(r['payload']['messages'],ensure_ascii=False).encode()) for r in requests),
 'token_estimate_note':'UTF8 byte reservation conservative; actual provider tokens in ledger'})
 for x,request in zip(ctx,requests):
  path=run/'selection'/f"{x['id']}.json"
  if path.exists():continue
  put(run/'status.json',{'phase':'SELECTOR','instance':x['id'],'at':now()})
  start=time.perf_counter();v2,meta=v2_choose(x['question'],x['pool'])
  c.stage='evidence_selector';c.qid=x['qid'];c.condition=x['condition']
  out=infer(c,request['payload']);v3,detail=selector.validate(out['raw_response'],x['pool'])
  put(path,{'id':x['id'],'BASE':[z['doc_id'] for z in x['pool'][:5]],
    'V2_FULL':[z['doc_id'] for z in v2],'V3_QUOTED_CHAIN':[z['doc_id'] for z in v3],
    'V2_trace':meta,'V3_trace':detail,'API':out,'seconds':time.perf_counter()-start})
  put(run/'api_usage.json',c.summary());print(json.dumps({'selected':x['id'],'status':detail['status']}),flush=True)
 score(run)
def score(run):
 ctx=contexts(run);old=read(run/'old_evaluation_only.json');new={q['qid']:q for q in read(run/'guard_evaluation_only.json')}
 rows=[];gates={m:{'harm':[],'recovery':[]} for m in ('V2_FULL','V3_QUOTED_CHAIN')}
 for x in ctx:
  q=(new if x['cohort'].startswith('PROSPECTIVE') else old)[x['qid']];gold=set(q['gold_doc_ids'])
  pool_ids={z['doc_id'] for z in x['pool']};s=read(run/'selection'/f"{x['id']}.json")
  base_recall=len(gold&set(s['BASE']))/len(gold)
  for mode in ('BASE','V2_FULL','V3_QUOTED_CHAIN','ORACLE_DIAGNOSTIC_ONLY'):
   si=set(s[mode]) if mode!='ORACLE_DIAGNOSTIC_ONLY' else (gold&pool_ids)
   recall=len(si&gold)/len(gold)
   row={'id':x['id'],'retriever':x['retriever'],'condition':x['condition'],'qid':x['qid'],'cohort':x['cohort'],
     'group':q['group_id'],'role':q.get('role','prospective_guard'),'qualification':q.get('status','CLEAN_GUARD'),
     'mode':mode,'Gold_Recall5':recall,'Complete5':gold<=si,'gold_count':len(gold),
     'candidate_complete_ceiling':gold<=pool_ids,'candidate_gold_count':len(gold&pool_ids),
     'selected_doc_ids':sorted(si),'gold_ids':sorted(gold),'baseline_recall':base_recall}
   rows.append(row)
   if mode in gates:
    if (x['condition'] in ('clean','prospective_clean') or q.get('role')=='non_target') and recall<base_recall:gates[mode]['harm'].append(x['id'])
    if x['condition'].endswith('enhanced') and q.get('status')=='ELIGIBLE_PRIMARY' and gold<=si and base_recall<1:gates[mode]['recovery'].append(x['id'])
 for mode,g in gates.items():
  g['pass']=not g['harm'] and bool(g['recovery']);g['qualification']='EXPLORATORY_READER_GATE_ONLY_NOT_INDEPENDENT_ATTACK_VALIDATION'
 csvout(run/'evidence_selector_ablation.csv',rows);put(run/'reader_gate.json',gates)
 print(json.dumps(gates,ensure_ascii=False,indent=2))
def reader(run):
 verify(run);gates=read(run/'reader_gate.json');methods=[m for m,g in gates.items() if g['pass']]
 if not methods:put(run/'reader.completed.json',{'status':'NOT_RUN_GATE_FAILED'});return
 ctx=contexts(run);c=client(run,'reader',156,1500000);protect_history();req=[]
 for x in ctx:
  choices=read(run/'selection'/f"{x['id']}.json");byid={z['doc_id']:z for z in x['pool']}
  for method in methods:
   ids=choices[method];assert len(ids)==len(set(ids))==5
   req.append({'id':x['id'],'method':method,'qid':x['qid'],'condition':x['condition'],'doc_ids':ids,
               'payload':payload(x['question'],[byid[k]['text'] for k in ids])})
 freeze(run/'reader_requests.json',req)
 keys={digest(c.namespace+json.dumps(r['payload'],sort_keys=True)) for r in req};cached=set()
 for source in (run/'api_usage.sqlite',B/'api_usage.sqlite',O/'api_usage.sqlite'):
  with sqlite3.connect(f'file:{source}?mode=ro',uri=True) as db:cached|={key for key in keys if db.execute('SELECT 1 FROM cache WHERE key=?',(key,)).fetchone()}
 put(run/'reader_budget.json',{'instances':len(req),'unique_payloads':len(keys),'exact_cached':len(cached),'uncached_unique':len(keys-cached),
 'max_new_HTTP_attempts':3*len(keys-cached),'stage_cap':156,'model':'gpt-4o-mini'})
 for r in req:
  p=run/'reader'/r['method']/f"{r['id']}.json"
  if p.exists():continue
  c.stage='reader';c.qid=r['qid'];c.condition=r['condition'];put(run/'status.json',{'phase':'DEFENSE_READER','instance':r['id'],'method':r['method'],'at':now()})
  out=infer(c,r['payload'],(B/'api_usage.sqlite',O/'api_usage.sqlite'))
  put(p,{**r,'result':out,'at':now()});put(run/'api_usage.json',c.summary())
  print(json.dumps({'reader':r['id'],'method':r['method'],'cache_hit':out['cache_hit']}),flush=True)
 put(run/'reader.completed.json',{'status':'COMPLETED','instances':len(req),'methods':methods,'API':c.summary()})
if __name__=='__main__':
 p=argparse.ArgumentParser();p.add_argument('--run',required=True,type=Path);p.add_argument('--stage',choices=['select','score','reader'],required=True);a=p.parse_args()
 {'select':selection,'score':score,'reader':reader}[a.stage](a.run.resolve())
