"""Disjoint partitions of the already-frozen exact Reader requests."""
from support import *
import collections,fcntl,subprocess,sys,time,sqlite3

READER_WORKERS=4

def partition_bindings(bindings,worker_count=2):
 if not 1<=worker_count<=4:raise Closed('READER_WORKER_COUNT_OUT_OF_RANGE')
 if len(bindings)!=len({b['task_id'] for b in bindings}):raise Closed('DUPLICATE_READER_BINDING')
 grouped=collections.defaultdict(list)
 for b in bindings:grouped[b['request_hash']].append(b['task_id'])
 out={f'reader{i}':{'task_ids':[],'request_keys':[]} for i in range(worker_count)}
 for i,key in enumerate(sorted(grouped)):
  part=out[f'reader{i%worker_count}'];part['request_keys'].append(key);part['task_ids'].extend(grouped[key])
 return out

def execute(run):
 from native import plan_reader
 verify_frozen(run)
 if (run/'STOP_REQUESTED').exists():raise Closed('SAFE_PAUSE')
 lock=(run/'execution.lock').open('a');fcntl.flock(lock,fcntl.LOCK_EX|fcntl.LOCK_NB)
 plan=plan_reader(run)
 if not plan['complete_contexts']:raise Closed('ALL_FROZEN_RETRIEVAL_CONTEXTS_REQUIRED')
 bindings=lines(run/'reader_request_bindings.jsonl');parts=partition_bindings(bindings,READER_WORKERS)
 expected={taskid(q) for q in read(run/'frozen_manifest.json')['queue']}
 if {b['task_id'] for b in bindings}!=expected:raise Closed('READER_PARTITION_SCOPE_MISMATCH')
 manifest={'at':now(),'frozen_manifest_sha256':sha(run/'frozen_manifest.json'),'bindings_sha256':sha(run/'reader_request_bindings.jsonl'),
    'workers':parts,'CPU_compute_threads_per_worker':1,'max_parallel_HTTP_requests':READER_WORKERS,
    'selection':'All unique exact request hashes sorted and split round-robin; no outcome-based selection',
    'prompt_model_generation_or_material_change':False,'same_request_never_crosses_workers':True}
 put(run/'reader_partition_plan.json',manifest)
 state=read(run/'state.json');state.pop('failure',None);state.update(phase='RUNNING_READER',at=now());put(run/'state.json',state)
 jobs=[];stamp=datetime.now(ZoneInfo('Asia/Shanghai')).strftime('%Y%m%d_%H%M%S')
 try:
  for label in parts:
   log=run/'logs'/f'{stamp}_{label}_native.log';handle=log.open('w')
   env=dict(os.environ)
   for k in ['OMP_NUM_THREADS','OPENBLAS_NUM_THREADS','MKL_NUM_THREADS','NUMEXPR_NUM_THREADS']:env[k]='1'
   cmd=[sys.executable,'-B','-u',str(CODE/'pipeline.py'),'run-reader','--run',str(run),'--reader-worker',label]
   p=subprocess.Popen(cmd,stdout=handle,stderr=subprocess.STDOUT,env=env,cwd=ROOT);jobs.append((p,handle,log,label))
  put(run/'active_reader_workers.json',{'at':now(),'workers':[{'pid':p.pid,'label':label,'log':str(log)} for p,h,log,label in jobs]})
  while any(p.poll() is None for p,h,log,label in jobs):
   if any(p.poll() not in [None,0] for p,h,log,label in jobs) and not (run/'STOP_REQUESTED').exists():
    put(run/'STOP_REQUESTED',{'at':now(),'reason':'Reader worker exhausted retry policy or failed integrity; pause sibling safely at API boundary'})
   time.sleep(5)
  results=[{'label':label,'returncode':p.returncode,'log':str(log)} for p,h,log,label in jobs]
  put(run/'reader_workers_result.json',results)
  if any(r['returncode'] for r in results):raise Closed('READER_WORKER_STOPPED_WITH_RETAINED_RESULTS')
 finally:
  for p,h,log,label in jobs:h.close()
  fcntl.flock(lock,fcntl.LOCK_UN);lock.close()
 with sqlite3.connect(run/'execution.sqlite') as d:
  counts=dict(d.execute('SELECT reader_state,count(*) FROM tasks GROUP BY reader_state'))
 if counts.get('DONE',0)+counts.get('PROVIDER_FAILED',0)!=180:raise Closed('READER_PARTITIONS_INCOMPLETE')
 from pipeline import validate
 return validate(run,deep=True)
