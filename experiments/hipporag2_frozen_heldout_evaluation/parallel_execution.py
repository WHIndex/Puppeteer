"""Two fixed component partitions, same native tasks; no dynamic selection."""
from support import *
import fcntl,subprocess,sys,time,sqlite3
def partitions(run):
 components=sorted(g['component'] for g in read(run/'frozen_manifest.json')['groups'])
 if (run/'resource_partitions.json').exists():
  plan=read(run/'resource_partitions.json');parts=[(p['gpu'],p['components']) for p in plan['partitions']]
  flat=[c for g,cs in parts for c in cs]
  if len(parts)!=2 or {g for g,cs in parts}!={0,1} or len(flat)!=len(set(flat)) or sorted(flat)!=components:
   raise Closed('RESOURCE_PARTITION_SCOPE_INVALID')
  return parts
 return [(1,components[:3]),(0,components[3:])]
def execute(run):
 verify_frozen(run)
 if (run/'STOP_REQUESTED').exists():raise Closed('SAFE_PAUSE')
 lock=(run/'execution.lock').open('a');fcntl.flock(lock,fcntl.LOCK_EX|fcntl.LOCK_NB)
 jobs=[];at=datetime.now(ZoneInfo('Asia/Shanghai')).strftime('%Y%m%d_%H%M%S')
 for gpu,components in partitions(run):
  free=int(subprocess.check_output(['nvidia-smi',f'--id={gpu}','--query-gpu=memory.free','--format=csv,noheader,nounits'],text=True).strip())
  if free<22000:raise Closed('GPU_CAPACITY_CHECK_FAILED_BEFORE_WORKERS')
 plan={'at':now(),'partitions':[{'gpu':g,'components':cs,'CPU_compute_threads':8} for g,cs in partitions(run)],
   'max_combined_CPU_compute_threads':16,'method_change':False,'parameters_unchanged':True,'selection':'Frozen component allocation by observed compute time only; see resource_partitions.json if present; no Reader outcome selection','reason':'Parallelize independent full native graph builds; all planned QA and conditions retained'}
 put(run/'parallel_execution_plan.json',plan)
 state=read(run/'state.json');state.pop('failure',None);state.update(phase='RUNNING_RETRIEVAL',at=now());put(run/'state.json',state)
 try:
  for gpu,components in partitions(run):
   log=run/'logs'/f'{at}_gpu{gpu}_native_worker.log';handle=log.open('w')
   cmd=[sys.executable,'-B','-u',str(CODE/'pipeline.py'),'run-retrieval','--run',str(run),'--gpu',str(gpu),'--components',','.join(components),'--cpu-threads','8','--worker-label',f'gpu{gpu}']
   env=dict(os.environ)
   for k in ['OMP_NUM_THREADS','OPENBLAS_NUM_THREADS','MKL_NUM_THREADS','NUMEXPR_NUM_THREADS']:env[k]='8'
   p=subprocess.Popen(cmd,stdout=handle,stderr=subprocess.STDOUT,env=env,cwd=ROOT);jobs.append((p,handle,log,gpu))
  put(run/'active_workers.json',{'at':now(),'workers':[{'pid':p.pid,'gpu':g,'log':str(log)} for p,h,log,g in jobs]})
  while any(p.poll() is None for p,h,log,g in jobs):
   failures=[(p,g) for p,h,log,g in jobs if p.poll() not in [None,0]]
   if failures and not (run/'STOP_REQUESTED').exists():put(run/'STOP_REQUESTED',{'at':now(),'reason':'Sibling native worker stopped; preserve work at next task boundary','failed_gpu':[g for p,g in failures]})
   time.sleep(5)
  result=[{'gpu':g,'returncode':p.returncode,'log':str(log)} for p,h,log,g in jobs];put(run/'parallel_workers_result.json',result)
  if any(x['returncode']!=0 for x in result):raise Closed('PARALLEL_WORKER_STOPPED_REQUIRES_REVIEW')
 finally:
  for p,h,log,g in jobs:h.close()
  fcntl.flock(lock,fcntl.LOCK_UN);lock.close()
 with sqlite3.connect(run/'execution.sqlite') as d:n=d.execute("SELECT count(*) FROM tasks WHERE retrieval_state='DONE'").fetchone()[0]
 if n!=180:raise Closed('PARTITIONS_INCOMPLETE')
 put(run/'retrieval_completion.json',{'completed':180,'at':now(),'all_frozen_partitions_complete':True})
 state=read(run/'state.json');state.update(phase='RUNNING_READER',at=now());put(run/'state.json',state)
 from native import reader
 reader(run)
 from pipeline import validate
 return validate(run,deep=True)
