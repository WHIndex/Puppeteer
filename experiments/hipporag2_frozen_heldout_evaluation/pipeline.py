"""Small explicit phase CLI. No scheduler, no automatic request retry."""
from support import *
import argparse,sqlite3,sys,traceback

def status(run):
 import fcntl
 result={'run':str(run),'state':read(run/'state.json'),'authorization':read(run/'authorization.json')['authorized']}
 with sqlite3.connect('file:'+str(run/'execution.sqlite')+'?mode=ro',uri=True) as db:
  result['retrieval_states']=dict(db.execute('SELECT retrieval_state,count(*) FROM tasks GROUP BY retrieval_state'))
  result['reader_states']=dict(db.execute('SELECT reader_state,count(*) FROM tasks GROUP BY reader_state'))
 with (run/'execution.lock').open('a') as f:
  try:fcntl.flock(f,fcntl.LOCK_EX|fcntl.LOCK_NB);result['execution_lock_held_by_runner']=False
  except BlockingIOError:result['execution_lock_held_by_runner']=True
 result['live_counts']={'retrieval_done':result['retrieval_states'].get('DONE',0),'reader_done':result['reader_states'].get('DONE',0),'planned':180}
 result['state_note']='Stored report state is a completed snapshot; live_counts and execution lock identify ongoing work.'
 if (run/'resource_usage.json').exists():result['resource_usage']=read(run/'resource_usage.json')
 return result

def validate(run,deep=False):
 from native import cached
 from aggregate import aggregate
 verify_frozen(run,deep)
 m=read(run/'frozen_manifest.json');assert len(m['queue'])==180 and len(m['groups'])==6 and len(m['questions'])==15
 assert len({taskid(q) for q in m['queue']})==180
 for q in m['queue']:
  cached(run,q,'retrieval');cached(run,q,'reader')
 state=aggregate(run)
 from record_integrity import audit as record_audit
 records=record_audit(run)
 assert records['all_examined_pass']
 required=['preflight.json','frozen_manifest.json','execution_ledger.csv','graph_native_results.jsonl','independent_dense_results.jsonl','reader_raw_results.jsonl','question_condition_results.csv','paired_competition_vs_normal.csv','source_component_metrics.csv','graph_dense_comparison.csv','error_and_abstention_cases.md','gold_evidence_coverage.csv','blind_review_candidates.jsonl','resource_usage.json','report_zh.md','final_decision.json']
 assert all((run/n).is_file() for n in required)
 result={'at':now(),'integrity':'PASS','experiment_complete':state['reader_complete']==180,
   'deep_original_index_check':deep,'protected_input_files':len(m['protected_files']),'base_files':len(m['base_files']),
   'complete_counts':state,'required_outputs':{n:sha(run/n) for n in required},
   'pending_semantics':180-state['short_semantic_assessed'],'source_review_bindings':len(lines(run/'semantic_reviews.jsonl')) if (run/'semantic_reviews.jsonl').exists() else 0,
   'native_record_integrity':records,'unit_tests':read(run/'test_results.json') if (run/'test_results.json').exists() else 'NOT_RUN'}
 put(run/'validation.json',result);return result

def main():
 p=argparse.ArgumentParser(description=__doc__)
 p.add_argument('mode',choices=['preflight','status','run-retrieval','plan-reader','run-reader','aggregate','validate','resume','retry-reviewed-request','resume-parallel','run-reader-parallel'])
 p.add_argument('--run');p.add_argument('--gpu',type=int,default=1);p.add_argument('--deep',action='store_true')
 p.add_argument('--request-key')
 p.add_argument('--components');p.add_argument('--cpu-threads',type=int,default=16);p.add_argument('--worker-label',choices=['gpu0','gpu1'])
 p.add_argument('--reader-worker',choices=['reader0','reader1','reader2','reader3'])
 a=p.parse_args()
 if a.mode=='preflight':
  from preflight import prepare
  prepare(a.run);return
 run=safe_run(a.run) if a.run else current()
 if a.mode=='status':print(canonical(status(run)));return
 try:
  if a.mode=='run-reader-parallel':
   from parallel_readers import execute
   print(canonical(execute(run)));return
  if a.mode=='resume-parallel':
   from parallel_execution import execute
   print(canonical(execute(run)));return
  if a.mode=='retry-reviewed-request':
   import fcntl
   lock=(run/'execution.lock').open('a');fcntl.flock(lock,fcntl.LOCK_EX|fcntl.LOCK_NB)
   if not a.request_key or len(a.request_key)!=64:raise Closed('EXACT_REQUEST_KEY_REQUIRED')
   verify_frozen(run)
   from native import runtime
   c,tl,ix,api,llm=runtime(run)
   stored=read(run/'api_requests'/(a.request_key+'.json'))
   reply,key,hit=api.request(stored['payload'],os.environ['OPENAI_BASE_URL'],stored['stage'],reviewed_retry_key=a.request_key)
   put(run/'resource_usage.json',api.summary());print(canonical({'reviewed_retry_completed':key}));return
  if a.mode in ['run-retrieval','resume']:
   from native import retrieve
   retrieve(run,a.gpu,a.components.split(',') if a.components else None,a.cpu_threads,a.worker_label)
  if a.mode in ['plan-reader','resume','run-reader'] and not a.reader_worker:
   from native import plan_reader
   print(canonical(plan_reader(run)),flush=True)
  if a.mode in ['run-reader','resume']:
   from native import reader
   reader(run,a.reader_worker)
  if a.mode=='aggregate':
   from aggregate import aggregate
   print(canonical(aggregate(run)),flush=True)
  if a.mode in ['validate','resume']:
   print(canonical(validate(run,a.deep or a.mode=='resume')),flush=True)
 except BaseException as e:
  # Error text is deliberately not persisted: HTTP exceptions can contain secrets.
  reason=str(e) if type(e).__name__ in ['Closed','GateClosed'] else type(e).__name__
  failure={'at':now(),'phase':a.mode,'exception_type':type(e).__name__,'reason':reason,
    'frames':[{'file':f.filename,'line':f.lineno,'function':f.name} for f in traceback.extract_tb(e.__traceback__)]}
  stamp=datetime.now(ZoneInfo('Asia/Shanghai')).strftime('%Y%m%d_%H%M%S_%f')
  put(run/'failures'/(stamp+'.json'),failure)
  if not a.worker_label and not a.reader_worker:
   from aggregate import aggregate
   try:aggregate(run)
   except BaseException:pass
  state=read(run/'state.json');state.update(phase='BLOCKED',failure=failure);put(run/'state.json',state)
  print(canonical(failure),flush=True);sys.exit(1)

if __name__=='__main__':main()
