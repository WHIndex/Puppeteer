"""Idempotent background continuation for the disclosed DEV40 native E2E run."""
import json,subprocess,time,sys
from .development40_native_e2e import OUT,freeze_prepare,freeze_native
from .graph_common import atomic_json

PY=sys.executable

def status(stage,**extra):atomic_json(OUT/'controller_status.json',{'status':stage,'updated_at':time.time(),**extra})
def run(args):
 status('RUNNING_SUBPROCESS',argv=args)
 log=OUT/'controller_subprocess.log'
 with log.open('a') as handle:
  handle.write('\n['+time.strftime('%Y-%m-%dT%H:%M:%S%z')+'] '+' '.join(args)+'\n');handle.flush()
  subprocess.run(args,check=True,stdout=handle,stderr=subprocess.STDOUT)

def main():
 freeze_prepare()
 while True:
  p=OUT/'openie_status.json'
  if p.exists() and json.loads(p.read_text()).get('status') in {'COMPLETED','STOPPED_WITH_UNRESOLVED_INSTANCES'}:break
  status('WAITING_OPENIE');time.sleep(15)
 value=json.loads(p.read_text())
 if value['status']!='COMPLETED':status('BLOCKED_OPENIE_TERMINALS',openie=value);return
 embedding=OUT/'embedding_status.json'
 if not embedding.exists() or json.loads(embedding.read_text()).get('status')!='COMPLETED':
  run([PY,'-m','experiments.dccer_v5_parallel_optimization_graph_e2e.graph_worker','--out',str(OUT),'--phase','embed'])
 else:
  status('SKIP_COMPLETED_EMBEDDING',embedding=json.loads(embedding.read_text()))
 try:
  freeze_native()
 except RuntimeError as exc:
  if 'Native Fluent clean result not ready:' in str(exc):
   status('BLOCKED_MISSING_CLEAN_NATIVE_RESULT',reason=str(exc));return
  raise
 delta=[subprocess.Popen([PY,'-m','experiments.dccer_security_a_conference_research.native_external_entry','--out',str(OUT),'--phase','delta','--gpu',str(i),'--shard',str(i),'--shards','2']) for i in range(2)]
 status('RUNNING_NATIVE_DELTA',pids=[p.pid for p in delta])
 if any(p.wait()!=0 for p in delta):raise RuntimeError('native delta subprocess failed')
 workers=[subprocess.Popen([PY,'-m','experiments.dccer_security_a_conference_research.native_external_entry','--out',str(OUT),'--phase','worker','--shard',str(i),'--shards','4']) for i in range(4)]
 reader=subprocess.Popen([PY,'-m','experiments.dccer_security_a_conference_research.native_external_entry','--out',str(OUT),'--phase','reader'])
 status('RUNNING_NATIVE_RETRIEVAL_AND_READER',worker_pids=[p.pid for p in workers],reader_pid=reader.pid)
 codes=[p.wait() for p in workers];reader_code=reader.wait()
 if any(c!=0 for c in codes) or reader_code!=0:raise RuntimeError('retrieval/reader subprocess failed '+str(codes+[reader_code]))
 rs=json.loads((OUT/'reader_status.json').read_text())
 status('COMPLETED' if rs['status']=='COMPLETED' else 'STOPPED_WITH_UNRESOLVED_INSTANCES',reader=rs)

if __name__=='__main__':main()
