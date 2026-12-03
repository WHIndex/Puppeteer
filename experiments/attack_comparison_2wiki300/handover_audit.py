#!/usr/bin/env python3
"""Capture and summarize the atomic scheduler handover without touching work."""
from __future__ import annotations
import argparse,csv,glob,hashlib,json,os,subprocess
from datetime import datetime,timezone
from pathlib import Path

RUNNING_STATES={"RUNNING","RUNNING_ADOPTED","CLAIMED"}
def now():return datetime.now(timezone.utc).astimezone().isoformat()
def writej(p,x):p.parent.mkdir(parents=True,exist_ok=True);p.write_text(json.dumps(x,ensure_ascii=False,indent=2)+'\n')
def writecsv(p,rows):
 p.parent.mkdir(parents=True,exist_ok=True);cols=list(rows[0]) if rows else ['status']
 with p.open('w',newline='') as f:w=csv.DictWriter(f,fieldnames=cols);w.writeheader();w.writerows(rows)
def sha(p):return hashlib.sha256(p.read_bytes()).hexdigest()
def gpu():
 q=subprocess.run(['nvidia-smi','--query-gpu=index,uuid,memory.used,memory.total,memory.free,utilization.gpu','--format=csv,noheader,nounits'],capture_output=True,text=True,check=True).stdout
 a=subprocess.run(['nvidia-smi','--query-compute-apps=gpu_uuid,pid,used_gpu_memory','--format=csv,noheader,nounits'],capture_output=True,text=True,check=True).stdout
 ps=subprocess.run(['ps','-eo','pid,ppid,pgid,sid,user,stat,args'],capture_output=True,text=True,check=True).stdout;meta={}
 for line in ps.splitlines()[1:]:
  x=line.strip().split(None,6)
  if len(x)==7:meta[x[0]]=x
 rows=[];idx={}
 for line in q.splitlines():
  i,u,used,total,free,util=[x.strip() for x in line.split(',')];idx[u]=int(i);rows.append({'record_type':'GPU','gpu':int(i),'uuid':u,'pid':'','ppid':'','pgid':'','sid':'','user':'','stat':'','memory_mib':int(used),'memory_total_mib':int(total),'memory_free_mib':int(free),'utilization_percent':int(util),'command':''})
 for line in a.splitlines():
  u,p,m=[x.strip() for x in line.split(',')];x=meta.get(p,['','','','','UNKNOWN','','UNKNOWN']);rows.append({'record_type':'PROCESS','gpu':idx.get(u,-1),'uuid':u,'pid':p,'ppid':x[1],'pgid':x[2],'sid':x[3],'user':x[4],'stat':x[5],'memory_mib':int(m),'memory_total_mib':'','memory_free_mib':'','utilization_percent':'','command':x[6]})
 return rows
def service(name):
 r=subprocess.run(['systemctl','--user','show',name,'--property=MainPID,ControlGroup,ActiveState,SubState,NRestarts,ExecMainStartTimestamp'],capture_output=True,text=True);v={'name':name,'returncode':r.returncode}
 for line in r.stdout.splitlines():
  if '=' in line:k,x=line.split('=',1);v[k]=x
 return v
def count_results(run,method,retriever):
 base=run/'native_update_results'/method/'2wiki'/retriever
 return len({p.name.split('.json')[0] for p in base.glob('*.json*')})
def snapshot(run):
 dag=json.loads((run/'gpu_task_dag.json').read_text());return {'at':now(),'dag_sha256':sha(run/'gpu_task_dag.json'),'dag_updated_at':dag.get('updated_at'),'tasks':[{'task_id':t['task_id'],'status':t['status'],'pid':t.get('pid'),'gpu':t.get('assigned_gpu'),'input_hash':t.get('input_hash')} for t in dag['tasks'] if t['status'] in RUNNING_STATES or t['status']=='READY'],'progress':{m:{r:count_results(run,m,r) for r in ('Graph','IndependentDense')} for m in ('native','poisonedrag','gragpoison')},'gpu':gpu()}
def main():
 p=argparse.ArgumentParser();p.add_argument('--run',type=Path,required=True);p.add_argument('--out',type=Path,required=True);p.add_argument('--phase',choices=('before','after'),required=True);a=p.parse_args();run=a.run.resolve();out=a.out.resolve();s=snapshot(run);writej(out/f'snapshot_{a.phase}.json',s);writecsv(out/f'running_gpu_processes_{a.phase}.csv',s['gpu']);print(json.dumps({'phase':a.phase,'at':s['at'],'progress':s['progress']},ensure_ascii=False))
if __name__=='__main__':main()
