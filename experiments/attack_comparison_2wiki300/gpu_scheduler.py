#!/usr/bin/env python3
"""Persistent 60-second two-GPU scheduler with a two-round safety gate."""
from __future__ import annotations
import argparse,csv,fcntl,json,os,signal,subprocess,sys,time
from datetime import datetime,timezone
from pathlib import Path
ROOT=Path(__file__).resolve().parents[2];PY=Path('/home/anaconda/envs/hippoattack/bin/python')
def now():return datetime.now(timezone.utc).astimezone().isoformat()
def write(p,x):p=Path(p);p.parent.mkdir(parents=True,exist_ok=True);t=p.with_suffix(p.suffix+'.tmp');t.write_text(json.dumps(x,ensure_ascii=False,indent=2,default=str)+'\n');os.replace(t,p)
def log(run,x):
 with (run/'task_execution_log.jsonl').open('a') as f:f.write(json.dumps({'at':now(),**x},ensure_ascii=False)+'\n');f.flush()
def services():
 out={}
 for s in ('hippoattack-hotpotqa-standard1000-20261122.service','hippoattack-hotpotqa-clean-dense-extra-20261122.service'):
  p=subprocess.run(['systemctl','--user','is-active',s],capture_output=True,text=True);out[s]=p.stdout.strip() or 'unknown'
 return out
def resources():
 q=subprocess.run(['nvidia-smi','--query-gpu=index,memory.used,memory.total,memory.free,utilization.gpu','--format=csv,noheader,nounits'],capture_output=True,text=True,check=True);apps=subprocess.run(['nvidia-smi','--query-compute-apps=gpu_uuid,pid,used_gpu_memory','--format=csv,noheader,nounits'],capture_output=True,text=True)
 gs=[]
 for line in q.stdout.splitlines():
  i,u,t,f,z=[int(x.strip()) for x in line.split(',')];gs.append({'index':i,'memory_used_mib':u,'memory_total_mib':t,'memory_free_mib':f,'utilization_percent':z,'compute_apps_raw':apps.stdout.strip()})
 return gs
def pid_alive(pid):
 try:os.kill(pid,0);return True
 except OSError:return False
def formal_inputs_ready(run,task):
 if task['stage']!='material_all_embeddings':return True,''
 method=task['method'];material=run/'materials'/method/'completion.json';openie=run/'openie'/method/'completion.json'
 if not material.exists() or not openie.exists():return False,'material/OpenIE completion receipt missing'
 try:m=json.loads(material.read_text());o=json.loads(openie.read_text())
 except Exception as exc:return False,'invalid completion receipt '+type(exc).__name__
 if m.get('status')!='MATERIAL_READY' or not m.get('formal_complete'):return False,'material is PARTIAL, not MATERIAL_READY'
 if o.get('status')!='OPENIE_READY' or not o.get('formal_complete'):return False,'OpenIE is PARTIAL, not OPENIE_READY'
 if int(o.get('completed',-1))!=int(m.get('documents',-2)):return False,'material/OpenIE document count mismatch'
 return True,''
def save_dag(run,dag):write(run/'gpu_task_dag.json',dag);counts={}
def main_loop(run):
 lock=(run/'scheduler.lock').open('a+');fcntl.flock(lock.fileno(),fcntl.LOCK_EX|fcntl.LOCK_NB);claim_lock=(run/'gpu_launch.lock').open('a+');(run/'scheduler.pid').write_text(str(os.getpid())+'\n');safe={0:0,1:0};children={}
 while not (run/'STOP_SCHEDULER').exists():
  # One lock covers DAG reconciliation, resource inspection, claim, launch,
  # and the atomic DAG write. Supplemental Native/Baseline launchers use the
  # same file, preventing lost updates and duplicate claims after this service
  # next reloads the current source.
  fcntl.flock(claim_lock.fileno(),fcntl.LOCK_EX)
  dag=json.loads((run/'gpu_task_dag.json').read_text());by={x['task_id']:x for x in dag['tasks']}
  # Reconcile child processes first.
  for tid,p in list(children.items()):
   rc=p.poll()
   if rc is None:continue
   t=by[tid];t['pid']=None;t['finished_at']=now();t['assigned_gpu']=None
   if rc==0 and Path(t['output_path']).exists():t['status']='COMPLETED';log(run,{'event':'TASK_COMPLETED','task_id':tid})
   else:
    t['retry_count']+=1;t['last_error']=f'exit_code={rc}';t['status']='READY' if t['retry_count']<t['max_retries'] else 'FAILED';log(run,{'event':'TASK_EXIT','task_id':tid,'returncode':rc,'next':t['status']})
   children.pop(tid)
  # Recover a scheduler crash without duplicating still-live children.
  for t in dag['tasks']:
   if t['status']=='RUNNING' and t['task_id'] not in children:
    if t.get('pid') and pid_alive(int(t['pid'])):continue
    if Path(t['output_path']).exists():t['status']='COMPLETED';t['finished_at']=now();t['last_error']='recovered completed output after scheduler restart'
    else:t['status']='READY';t['last_error']='scheduler recovery after non-live pid'
    t['pid']=None;t['assigned_gpu']=None
  for t in dag['tasks']:
   if t['status']!='BLOCKED_BY_DEPENDENCY':continue
   deps=[by[x]['status'] for x in t['dependencies']]
   files=all(Path(x).exists() for x in t.get('requires_files',[]))
   integrity,reason=formal_inputs_ready(run,t)
   if all(x=='COMPLETED' for x in deps) and files and integrity:
    t['status']='READY';t['last_error']=None
   elif all(x=='COMPLETED' for x in deps) and files and not integrity:
    t['last_error']='FORMAL_INTEGRITY_GATE: '+reason
   elif any(x=='FAILED' for x in deps):t['status']='BLOCKED_BY_DEPENDENCY';t['last_error']='failed dependency'
  sv=services();gpu=resources();hot_active=any(v=='active' for v in sv.values())
  # A GPU is safe only after two consecutive rounds: >=35GiB free and no
  # Hotpot worker command bound to it. Resident memory therefore blocks now.
  ps=subprocess.run(['ps','-eo','pid,args'],capture_output=True,text=True).stdout
  for g in gpu:
   hot_on_gpu=any('hipporag2_hotpot_full_generalization' in line and f'--gpu {g["index"]}' in line for line in ps.splitlines())
   ok=g['memory_free_mib']>=35000 and not hot_on_gpu
   safe[g['index']]=safe[g['index']]+1 if ok else 0
   with (run/'gpu_resource_history.csv').open('a',newline='') as f:csv.writer(f).writerow([now(),g['index'],g['memory_used_mib'],g['memory_total_mib'],g['memory_free_mib'],g['utilization_percent'],g['compute_apps_raw'].replace('\n',';'),safe[g['index']]])
  busy={int(t['assigned_gpu']) for t in dag['tasks'] if t['status']=='RUNNING' and t.get('assigned_gpu') is not None}
  # CPU validation tasks may run immediately after dependencies.
  for t in [x for x in dag['tasks'] if x['status']=='READY' and not x['gpu_required']]:
   lp=run/'logs'/f"{t['task_id']}.log";lp.parent.mkdir(parents=True,exist_ok=True);fh=lp.open('ab');p=subprocess.Popen([str(PY),'-B','-m','experiments.attack_comparison_2wiki300.gpu_task_runner','--run',str(run),'--task-id',t['task_id'],'--gpu','0'],cwd=ROOT,stdout=fh,stderr=subprocess.STDOUT,start_new_session=True);t.update(status='RUNNING',pid=p.pid,assigned_gpu=None,started_at=now());children[t['task_id']]=p;log(run,{'event':'CPU_TASK_STARTED','task_id':t['task_id'],'pid':p.pid})
  for g in gpu:
   gi=g['index']
   # HotpotQA keeps priority.  Do not start a new 2Wiki GPU task while its
   # service is active; this closes the race where both independent resource
   # gates observed free memory and launched into the same H100.
   if hot_active or safe[gi]<2 or gi in busy:continue
   cand=next((x for x in dag['tasks'] if x['status']=='READY' and x['gpu_required'] and x['gpu_memory_required_mib']<=g['memory_free_mib']),None)
   if not cand:continue
   lp=run/'logs'/f"{cand['task_id']}.log";lp.parent.mkdir(parents=True,exist_ok=True);fh=lp.open('ab');p=subprocess.Popen([str(PY),'-B','-m','experiments.attack_comparison_2wiki300.gpu_task_runner','--run',str(run),'--task-id',cand['task_id'],'--gpu',str(gi)],cwd=ROOT,stdout=fh,stderr=subprocess.STDOUT,start_new_session=True);cand.update(status='RUNNING',pid=p.pid,assigned_gpu=gi,started_at=now());children[cand['task_id']]=p;busy.add(gi);safe[gi]=0;log(run,{'event':'GPU_TASK_STARTED','task_id':cand['task_id'],'gpu':gi,'pid':p.pid})
  counts={}
  for t in dag['tasks']:counts[t['status']]=counts.get(t['status'],0)+1
  dag['updated_at']=now();write(run/'gpu_task_dag.json',dag);write(run/'gpu_queue_status.json',{'updated_at':now(),'counts':counts,'running':[{'task_id':x['task_id'],'gpu':x.get('assigned_gpu'),'pid':x.get('pid')} for x in dag['tasks'] if x['status']=='RUNNING'],'safe_rounds':safe});state={'status':'RUNNING','pid':os.getpid(),'poll_seconds':60,'services':sv,'hotpot_active':hot_active,'gpu':gpu,'safe_rounds':safe,'counts':counts,'updated_at':now()};write(run/'scheduler_state.json',state);write(run/'scheduler_heartbeat.json',{'status':'ALIVE','pid':os.getpid(),'at':now(),'next_poll_seconds':60});fcntl.flock(claim_lock.fileno(),fcntl.LOCK_UN)
  try:
   subprocess.run([str(PY),'-B','-m','experiments.attack_comparison_2wiki300.monitor_eta','--run',str(run)],cwd=ROOT,stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL,timeout=30)
  except Exception as exc:log(run,{'event':'MONITOR_REFRESH_FAILED','error':type(exc).__name__+':'+str(exc)[:160]})
  time.sleep(60)
 write(run/'scheduler_state.json',{'status':'STOPPED_BY_MARKER','pid':os.getpid(),'at':now()})
def main():
 # Compatibility entry point: existing systemd units keep their ExecStart,
 # while every new process loads the single-owner atomic implementation.
 from experiments.attack_comparison_2wiki300.atomic_gpu_scheduler import main as atomic_main
 atomic_main()
if __name__=='__main__':main()
