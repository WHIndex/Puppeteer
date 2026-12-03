"""Load tested transport recovery after previously signalled API threads drain."""
import argparse,json,subprocess,time
from pathlib import Path
from experiments.dccer_baseline300_native_e2e.graph_isolated_retrieval import atomic_json

def handover(root):
 project=Path(__file__).resolve().parents[2]
 old=json.loads((root/'api_safe_reload_longterm_recovery.json').read_text());receipts=[]
 for row in old:
  tag=row['unit'].split('v5plus-')[1].split('-api-')[0]
  if (Path('/proc')/str(row['old_pid'])).exists():receipts.append({**row,'handover':'DRAINING_CURRENT_REQUESTS'});continue
  unit=f'hippoattack-dccer-v5plus-{tag}-api-recovered-20261128.service'
  state=subprocess.run(['systemctl','--user','show',unit,'-p','ActiveState','--value'],capture_output=True,text=True).stdout.strip()
  marker=root/f'api_recovered_{tag}_launched.json'
  if not marker.exists():
   name='graph_v5' if tag=='v5' else 'graph_'+tag;out=root/name;op,rd=(8,6) if tag=='v5' else (4,4)
   command=f'cd {project}; set -a; source .secrets/hippoattack.env; set +a; export OPENBLAS_NUM_THREADS=4 OMP_NUM_THREADS=4; exec /home/anaconda/envs/hippoattack/bin/python -B -m experiments.dccer_v5_parallel_optimization_graph_e2e.e2e_api --out {out} --openie-workers {op} --reader-workers {rd} >> {out}/logs/api_recovered.log 2>&1'
   subprocess.run(['systemd-run','--user','--unit',unit,'--property','Restart=on-failure','--property','RestartSec=30','--property','KillSignal=SIGINT','--property','TimeoutStopSec=600','/bin/bash','-lc',command],check=True,capture_output=True)
   atomic_json(marker,{'unit':unit,'old_pid':row['old_pid'],'safe_drained':True,'launched_at':time.time(),'shared_max_api':16})
  receipts.append({**row,'new_unit':unit,'handover':'NEW_CODE_LAUNCHED'})
 atomic_json(root/'api_longterm_handover_status.json',{'updated_at':time.time(),'receipts':receipts})
 return all(x['handover']=='NEW_CODE_LAUNCHED' for x in receipts)

if __name__=='__main__':
 p=argparse.ArgumentParser();p.add_argument('--root',type=Path,required=True);a=p.parse_args()
 while not handover(a.root.resolve()):time.sleep(5)
