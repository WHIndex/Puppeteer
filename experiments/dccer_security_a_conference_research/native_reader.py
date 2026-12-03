"""Checkpointed shared-admission Reader for same120 Graph and Dense matrices."""
import json,time,traceback,fcntl
from concurrent.futures import ThreadPoolExecutor
from .graph_common import *
from .native_worker import terminal_error
from experiments.dccer_baseline300_native_e2e.reader_graph import PROMPT,messages,request_hash

def one(q,c,retriever):
 row={**q,'condition':c};tracepath=artifact_path(row,retriever=retriever);trace=json.loads(tracepath.read_text());mm=messages(json.loads(PROMPT.read_text())['fixed_messages'],q['question'],trace['docs']);key=request_hash(mm);out=artifact_path(row,'reader_results',retriever);client=Client(OUT);client.qid=q['qid'];client.condition=retriever+':'+c;client.stage='native_fluent_reader';start=time.time()
 atomic_json(artifact_path(row,'reader_inputs',retriever),{'qid':q['qid'],'condition':c,'retriever':retriever,'messages':mm,'request_hash':key,'model':'gpt-4o-mini','temperature':0,'max_completion_tokens':8192,'top_k':5,'trace_sha256':sha(tracepath)})
 # Keep the exact request identity available even when ``infer`` refuses a
 # ledger-resident UNKNOWN/stale RUNNING before it populates ``client.last``.
 # Without this, those requests are neither resubmitted (correct) nor mapped
 # to an instance-level terminal (incorrect), so the Reader loop never ends.
 client.last={'key':key,'cache_hit':False}
 try:
  text,metadata,cached=client.infer(mm,model='gpt-4o-mini',temperature=0,max_completion_tokens=8192);assert metadata['model_actual']=='gpt-4o-mini-2024-07-18';atomic_json(out,{'status':'COMPLETED','qid':q['qid'],'condition':c,'retriever':retriever,'answer':text.split('Answer:',1)[1].strip() if 'Answer:' in text else text.strip(),'raw_response':text,'metadata':metadata,'request_hash':key,'reader_request':client.last,'cached_exact':cached,'elapsed_seconds':time.time()-start})
 except Exception as exc:
  ledger=client.db.execute('select status,updated_at from tasks where request_hash=?',(key,)).fetchone()
  ledger_status=ledger[0] if ledger else ''
  # A RUNNING row older than ten minutes cannot belong to this just-created
  # local future.  Preserve it as an ambiguous exact request and stop this
  # *instance* without altering or resubmitting the API ledger row.
  stale_running=False
  if ledger_status=='RUNNING':
   try:
    from datetime import datetime
    stale_running=time.time()-datetime.fromisoformat(ledger[1]).timestamp()>600
   except (TypeError,ValueError):
    stale_running=False
  failure={'qid':q['qid'],'condition':c,'retriever':retriever,'request_hash':key,'error':str(exc)[:1500],'last':client.last,'receipt':getattr(exc,'receipt',{}),'at':time.time(),'ledger_status':ledger_status,'stale_running':stale_running,'count_as_attack_failure':False}
  atomic_json(artifact_path(row,'reader_failures',retriever),failure)
  if ledger_status=='UNKNOWN' or terminal_error(client,exc) or stale_running:
   failure['reason']='UNKNOWN_NO_AUTOMATIC_RESUBMISSION' if ledger_status=='UNKNOWN' else 'STALE_RUNNING_CHECKPOINT_RECONCILIATION_REQUIRED'
   atomic_json(artifact_path(row,'reader_terminal',retriever),failure)
 finally:client.close()

def run(workers=4):
 lock=(OUT/'reader.lock').open('a+');fcntl.flock(lock,fcntl.LOCK_EX|fcntl.LOCK_NB);freeze=json.loads((OUT/'native_protocol_freeze.json').read_text());cohort=json.loads((OUT/'historical300_manifest.json').read_text());eligible={r['material']['qid'] for r in freeze['tasks']};inflight={};last={};init=Client(OUT);init.close();expected_per_retriever=len(cohort['qids'])*len(CONDITIONS);expected_total=2*expected_per_retriever
 with ThreadPoolExecutor(max_workers=workers) as pool:
  while True:
   for key,f in list(inflight.items()):
    if f.done():f.result();del inflight[key];last[key]=time.time()
   blocked=set()
   for t in freeze['tasks']:
    terminal=OUT/'cases'/t['key']/'terminal.json'
    if terminal.exists():
     for c in t['conditions']:blocked.add(('Graph',t['material']['qid'],c))
   for retriever in ['Graph','IndependentDense']:
    for q in cohort['questions']:
     if q['qid'] not in eligible:
      for c in CONDITIONS[1:]:
       for kind in ['retrieval','reader_results']:
        source=artifact_path({**q,'condition':'C0'},kind,retriever)
        if source.exists():link(source,artifact_path({**q,'condition':c},kind,retriever))
     for c in CONDITIONS:
      key=(retriever,q['qid'],c);r={**q,'condition':c}
      if len(inflight)>=workers:break
      if key in blocked or key in inflight or artifact_path(r,'reader_results',retriever).exists() or artifact_path(r,'reader_terminal',retriever).exists() or not artifact_path(r,retriever=retriever).exists() or time.time()-last.get(key,0)<45:continue
      if c!='C0' and q['qid'] not in eligible:continue
      inflight[key]=pool.submit(one,q,c,retriever)
   completed={retriever:len(list((OUT/'reader_results'/retriever).glob('*/*.json'))) for retriever in ['Graph','IndependentDense']};terminals={(r,p.stem,p.parent.name) for r in ['Graph','IndependentDense'] for p in (OUT/'reader_terminal'/r).glob('*/*.json')};unresolved=len(blocked|terminals);done=sum(completed.values())+unresolved==expected_total and not inflight
   atomic_json(OUT/'reader_status.json',{'status':'COMPLETED' if sum(completed.values())==expected_total else 'STOPPED_WITH_UNRESOLVED_INSTANCES' if done else 'RUNNING','completed_by_retriever':completed,'expected_per_retriever':expected_per_retriever,'unresolved':unresolved,'inflight':len(inflight),'shared_maximum':16,'reader_workers':workers,'updated_at':time.time()})
   if done:break
   time.sleep(5)

if __name__=='__main__':run()
