"""Single-writer finite pipeline; stop at request boundaries, preserve all receipts."""
import argparse,fcntl,subprocess,shutil,traceback
from common_v4 import *
from paid_stages import verify
STAGES={'preflight':('preflight.py',[]),'offline':('offline_development.py',[]),
 'groups':('audit.py',[]),'reader':('paid_stages.py',['--stage','reader']),
 'rank':('paid_stages.py',['--stage','rank']),'repeat':('paid_stages.py',['--stage','repeat']),
 'integrity':('final_verify.py',[]),'aggregate':('aggregate.py',[])}
PHASE={'preflight':'phase0','offline':'offline_v4_3','groups':'group_validation','rank':'llm_rerank','repeat':'reader_repeats'}
def completed(run,stage):
 r=read(run/'research_progress.json') if (run/'research_progress.json').exists() else {}
 state=r.get('stages',{}).get(PHASE.get(stage,stage),{}).get('state')
 return state=='COMPLETED' or (stage=='groups' and state=='BLOCKED' and (run/'dataset_and_group_audit.csv').exists() and (run/'development_validation_split.json').exists())
def status(run):
 r=read(run/'research_progress.json') if (run/'research_progress.json').exists() else {}
 r['stop_requested']=(run/'STOP_REQUESTED').exists()
 r['reader_saved']=len(list((run/'reader').glob('*/*.json')))
 r['repeat_saved']=len(list((run/'reader_repeats').glob('*/*.json')))
 r['ordinary_rank_saved']=len(list((run/'llm_rerank').glob('*.json')))
 if (run/'resource_usage.json').exists():r['resources']=read(run/'resource_usage.json')
 print(json.dumps(r,ensure_ascii=False,indent=2))
def main():
 p=argparse.ArgumentParser();p.add_argument('--run',type=Path,required=True)
 p.add_argument('--stage',choices=[*STAGES,'all','status','stop','resume'],default='all');a=p.parse_args();run=a.run.resolve()
 assert run.parent==ROOT/'runs' and run.name.endswith('_hipporag2_defense_v4'),'Use a dedicated V4 run directory'
 run.mkdir(exist_ok=True)
 if a.stage=='status':return status(run)
 if a.stage=='stop':put(run/'STOP_REQUESTED',{'at':now(),'policy':'finish current bounded HTTP then stop before next item'});return
 with (run/'pipeline.lock').open('a+') as lock:
  fcntl.flock(lock,fcntl.LOCK_EX|fcntl.LOCK_NB)
  if a.stage=='resume' and (run/'STOP_REQUESTED').exists():
   (run/'STOP_REQUESTED').rename(run/(datetime.now().strftime('%Y%m%d_%H%M%S')+'_stop_acknowledged.json'))
  check_stop(run)
  if (run/'selector_protocol.json').exists():verify(run)
  assert shutil.disk_usage(run).free>20*1024**3,'Less than 20 GiB free; no expensive stage started'
  plan=list(STAGES) if a.stage in ('all','resume') else [a.stage]
  registry=read(run/'experiment_registry.json') if (run/'experiment_registry.json').exists() else {'run':str(run),'stages':{}}
  for stage in plan:
   check_stop(run)
   if stage!='aggregate' and completed(run,stage):
    if stage not in registry['stages']:
     registry['stages'][stage]={'status':'ADOPTED_COMPLETED_OUTPUTS' if stage!='groups' else 'AUDIT_COMPLETE_NATIVE_BLOCKED','at':now(),'no_stage_reexecution':True}
     put(run/'experiment_registry.json',registry)
    continue
   script,extra=STAGES[stage];path=CODE/script
   if not path.exists():raise FileNotFoundError(path)
   log=run/(datetime.now().strftime('%Y%m%d_%H%M%S')+'_'+stage+'.log')
   if stage in ('offline','reader'):
    with (run/(datetime.now().strftime('%Y%m%d_%H%M%S')+'_automatic_tests.log')).open('w') as testlog:
     subprocess.run([sys.executable,'-B','-m','unittest','discover','-s',str(CODE),'-p','test_*.py','-v'],cwd=ROOT,stdout=testlog,stderr=subprocess.STDOUT,check=True)
   registry['stages'][stage]={'script':str(path),'sha256':sha(path),'started':now(),'log':str(log),'status':'RUNNING'}
   put(run/'experiment_registry.json',registry)
   try:
    with log.open('a') as f:
     result=subprocess.run([sys.executable,'-B','-u',str(path),'--run',str(run),*extra],cwd=ROOT,stdout=f,stderr=subprocess.STDOUT)
    registry['stages'][stage].update(ended=now(),exit_code=result.returncode,status='COMPLETED' if result.returncode==0 else 'FAILED')
    put(run/'experiment_registry.json',registry)
    if result.returncode:raise RuntimeError(f'{stage} exited {result.returncode}; inspect {log}; completed items retained')
   except BaseException as e:
    put(run/(datetime.now().strftime('%Y%m%d_%H%M%S')+'_pipeline_failure.json'),{'stage':stage,'error':type(e).__name__,'message':str(e)});raise
if __name__=='__main__':main()
