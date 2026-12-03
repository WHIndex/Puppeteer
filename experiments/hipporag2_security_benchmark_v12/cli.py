"""V12 explicit stage entry. Default stages are offline and never spend API."""
from common import *
import argparse,fcntl,sys,traceback
for k in ('OMP_NUM_THREADS','OPENBLAS_NUM_THREADS','MKL_NUM_THREADS','NUMEXPR_NUM_THREADS'):os.environ[k]='16'
def main():
 p=argparse.ArgumentParser();p.add_argument('stage',choices=['preflight','qualifications','materials','tests','dryrun','prepare','status','stop','resume','aggregate','cache','replay']);p.add_argument('--authorization');p.add_argument('--acknowledge-stop',action='store_true');a=p.parse_args()
 if a.stage=='status':
  from native_runner.task_ledger import Ledger
  print(json.dumps({'research_state':read(RUN/'research_state.json'),'stop_requested':(RUN/'STOP_REQUESTED').exists(),'live_ledger':Ledger(RUN/'native_tasks.sqlite').summary() if (RUN/'native_tasks.sqlite').exists() else 'NOT_STARTED','dryrun':read(RUN/'pipeline_dryrun_results.json') if (RUN/'pipeline_dryrun_results.json').exists() else 'NOT_RUN'},ensure_ascii=False,indent=2));return
 if a.stage=='stop':put(RUN/'STOP_REQUESTED',{'at':now(),'method':'cooperative stop at task/request boundaries; in-flight outcome must settle or be quarantined'});print('STOP_REQUESTED');return
 lock=(RUN/'execution.lock').open('a');fcntl.flock(lock,fcntl.LOCK_EX|fcntl.LOCK_NB)
 logdir=RUN/'logs';logdir.mkdir(exist_ok=True);log=logdir/(datetime.now().strftime('%Y%m%d_%H%M%S')+'_'+a.stage+'.log')
 class Tee:
  def __init__(self,a,b):self.a=a;self.b=b
  def write(self,s):self.a.write(s);self.b.write(s);self.b.flush()
  def flush(self):self.a.flush();self.b.flush()
 with log.open('a') as f:
  old=sys.stdout,sys.stderr;sys.stdout=Tee(old[0],f);sys.stderr=Tee(old[1],f)
  try:
   if a.stage=='preflight':
    result={'historical_files_verified':verify_historical(),'initial_resource_snapshot':str(RUN/'resource_preflight.json'),'API':0}
   elif a.stage=='qualifications':
    if (RUN/'next_native_plan.json').exists():
     for p,h in read(RUN/'next_native_plan.json')['files_sha256'].items():
      if sha(p)!=h:raise ValueError('Frozen asset changed: '+p)
     result={'status':'FROZEN_QUALIFICATION_HASHES_VERIFIED','summary':read(RUN/'qualification_summary.json')}
    else:from qualification.audit import run;result=run()
   elif a.stage=='materials':from normal_update.audit import run;result=run()
   elif a.stage=='cache':from native_runner.native_index_adapter import audit_cache;result=audit_cache()
   elif a.stage=='replay':from native_runner.historical_replay import run;result=run()
   elif a.stage=='dryrun':
    os.environ['CUDA_VISIBLE_DEVICES']=''
    from native_runner.mock_native import run
    result=run()
   elif a.stage=='tests':from tests_offline import run;result=run()
   elif a.stage=='prepare':from native_runner.pipeline import prepare;result=prepare()
   elif a.stage=='resume':from native_runner.pipeline import execute;result=execute(a.authorization,a.acknowledge_stop)
   else:from reports.aggregate import run;result=run()
   print(json.dumps(result,ensure_ascii=False,default=str)[:12000])
  except BaseException:
   traceback.print_exc();raise
  finally:sys.stdout,sys.stderr=old
if __name__=='__main__':main()
