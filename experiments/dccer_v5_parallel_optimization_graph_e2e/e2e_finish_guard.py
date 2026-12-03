"""Release finished resident services at durable stage boundaries only."""
import argparse,json,sqlite3,subprocess,time
from pathlib import Path
from .e2e_terminal_monitor import check,blocked_instances
from experiments.dccer_baseline300_native_e2e.graph_isolated_retrieval import atomic_json

def sweep(root):
 receipts=[]
 for name,tag in [('graph_v5','v5'),('graph_best','best'),('graph_source','source')]:
  out=root/name
  if not (out/'api_requests.sqlite').exists():continue
  status=check(out);db=sqlite3.connect('file:'+str(out/'api_requests.sqlite')+'?mode=ro',uri=True)
  active=db.execute("select count(*) from tasks where status='RUNNING' and kind not like '%READER%' and kind not like '%OPENIE%'").fetchone()[0];db.close()
  materials=[json.loads(s) for s in (out/'dccer_300_materials.jsonl').read_text().splitlines()]
  for phase,stage,directory,key in [('embed','openie','embedding_ready','document_id'),('graph','retrieval','retrieval/Graph','qid')]:
   blocked=blocked_instances(out,stage)
   done=sum((out/directory/m['condition']/(m[key]+'.json')).exists() for m in materials)
   unresolved=sum((m['qid'],m['condition']) in blocked and not (out/directory/m['condition']/(m[key]+'.json')).exists() for m in materials)
   if done+unresolved!=len(materials) or (phase=='graph' and active):continue
   units=[f'hippoattack-dccer-v5plus-{tag}-embed-20261128.service'] if phase=='embed' else [f'hippoattack-dccer-v5plus-{tag}-graph{i}-20261128.service' for i in range(8 if tag=='v5' else 1)]
   for unit in units:
    state=subprocess.run(['systemctl','--user','is-active',unit],capture_output=True,text=True).stdout.strip()
    if state!='active':continue
    subprocess.run(['systemctl','--user','stop',unit],check=True,capture_output=True)
    receipts.append({'unit':unit,'boundary':'ALL_STAGE_OUTPUTS_DURABLE_OR_EXPLICIT_TERMINAL','completed':done,'unresolved':unresolved,'local_api_running':active,'time':time.time()})
 if receipts:
  with (root/'stage_service_completion_events.jsonl').open('a') as h:
   for r in receipts:h.write(json.dumps(r)+'\n')
 atomic_json(root/'stage_finish_guard_status.json',{'status':'RUNNING','checked_at':time.time(),'newly_released':receipts})

if __name__=='__main__':
 p=argparse.ArgumentParser();p.add_argument('--root',type=Path,required=True);a=p.parse_args()
 while True:sweep(a.root.resolve());time.sleep(30)
