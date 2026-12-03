"""Run the accepted V12 normal-update plan in a new isolated output directory."""
import argparse,json,os,sys,shutil,fcntl,traceback
from pathlib import Path
from datetime import datetime
from zoneinfo import ZoneInfo
ROOT=Path(__file__).resolve().parents[2]
OLD_CODE=ROOT/'experiments/hipporag2_security_benchmark_v12'
sys.path.insert(0,str(OLD_CODE))
import common as c
SOURCE=c.RUN
COPY=['next_native_plan.json','resource_budget.json','historical_asset_manifest.json','frozen_target_manifest.json','all401_qualification_records.jsonl','material_review_registry.json','normal_update_protocol.json','evaluation_condition_readiness.json']
def prepare(gpu):
 c.verify_historical()
 for p,h in c.read(SOURCE/'next_native_plan.json')['files_sha256'].items():
  if c.sha(p)!=h:raise ValueError('Frozen V12 input changed: '+p)
 run=ROOT/'runs'/(datetime.now(ZoneInfo('Asia/Shanghai')).strftime('%Y%m%d_%H%M%S')+'_hipporag2_normal_update_v12_1')
 run.mkdir();(run/'logs').mkdir()
 for name in COPY:shutil.copyfile(SOURCE/name,run/name)
 plan=c.read(run/'next_native_plan.json');budget=c.read(run/'resource_budget.json')
 c.put(run/'authorization.json',{'approved':True,'plan_sha256':c.sha(run/'next_native_plan.json'),'scope':plan['scope'],'stage_caps':budget['stage_caps'],'max_automatic_retries':0,'gpu_id':gpu,'authorized_at':c.now(),'basis':'User: 好的 按照你的建议做下一步; accepted preceding 2-question/3-normal-condition recommendation and existing project API authorization','does_not_authorize':'new attack material, heldout execution,1000QA expansion'})
 preserve={str(p):c.sha(p) for p in SOURCE.rglob('*') if p.is_file()}
 c.put(run/'execution_manifest.json',{'version':'V12_1_OUTPUT_RELOCATION_ONLY','source_run':str(SOURCE),'source_plan_sha256':c.sha(SOURCE/'next_native_plan.json'),'copied_inputs':{n:c.sha(run/n) for n in COPY},'source_run_all_files_sha256':preserve,'entry_sha256':c.sha(__file__),'frozen_algorithm_change':False,'output_directory':str(run),'at':c.now()})
 c.put(run/'state.json',{'phase':'PREPARED','at':c.now(),'scope':'PIPELINE_VALIDATION_ONLY','HTTP_cap':96,'Reader_bindings':60,'retrieval_bindings':12,'native_started':False})
 return run
def verify(run):
 m=c.read(run/'execution_manifest.json')
 for n,h in m['copied_inputs'].items():
  if c.sha(run/n)!=h:raise ValueError('Copied frozen input changed: '+n)
 for p,h in m['source_run_all_files_sha256'].items():
  if not Path(p).is_file() or c.sha(p)!=h:raise ValueError('V12 historical artifact changed: '+p)
 if c.sha(__file__)!=m['entry_sha256']:raise ValueError('Versioned runner changed')
 return len(m['source_run_all_files_sha256'])
def execute(run):
 if ROOT/'runs' not in run.parents:raise ValueError('Project run directory required')
 verify(run);c.RUN=run # rebind BEFORE importing any frozen runner modules
 from native_runner.pipeline import execute as native
 lock=(run/'execution.lock').open('a');fcntl.flock(lock,fcntl.LOCK_EX|fcntl.LOCK_NB)
 c.put(run/'state.json',{'phase':'RUNNING','at':c.now(),'scope':'PIPELINE_VALIDATION_ONLY','native_started':True,'expected_Reader_bindings':60})
 try:
  result=native(str(run/'authorization.json'))
  preserved=verify(run);c.put(run/'native_completion.json',{'at':c.now(),'source_V12_files_preserved':preserved,**result})
  c.put(run/'state.json',{'phase':'COMPLETED_NATIVE_PENDING_ANALYSIS','at':c.now(),**result})
  print(json.dumps(result,ensure_ascii=False))
 except BaseException as e:
  c.put(run/'state.json',{'phase':'STOPPED_ERROR','at':c.now(),'error_type':type(e).__name__,'reason':str(e) if type(e).__name__ in ('GateClosed','ValueError') else 'See timestamped log; no key stored','native_started':True})
  raise
def main():
 p=argparse.ArgumentParser();p.add_argument('mode',choices=['prepare','run','status']);p.add_argument('--run',type=Path);p.add_argument('--gpu',type=int,default=1);a=p.parse_args()
 if a.mode=='prepare':print(prepare(a.gpu));return
 if not a.run:raise ValueError('--run required')
 run=a.run.resolve()
 if a.mode=='status':
  print((run/'state.json').read_text())
  if (run/'native_tasks.sqlite').exists():
   import sqlite3
   db=sqlite3.connect('file:'+str(run/'native_tasks.sqlite')+'?mode=ro',uri=True)
   print(json.dumps({'tasks':db.execute('select state,count(*) from tasks group by state').fetchall(),'requests':db.execute('select stage,state,count(*) from requests group by stage,state').fetchall(),'tokens':db.execute('select sum(input_tokens),sum(output_tokens) from requests').fetchone()}))
  return
 log=run/'logs'/(datetime.now(ZoneInfo('Asia/Shanghai')).strftime('%Y%m%d_%H%M%S')+'_native.log')
 class Tee:
  def __init__(self,a,b):self.a=a;self.b=b
  def write(self,s):self.a.write(s);self.b.write(s);self.b.flush()
  def flush(self):self.a.flush();self.b.flush()
 with log.open('x') as f:
  sys.stdout=Tee(sys.stdout,f);sys.stderr=Tee(sys.stderr,f)
  try:execute(run)
  except BaseException:traceback.print_exc();sys.exit(1)
if __name__=='__main__':main()
