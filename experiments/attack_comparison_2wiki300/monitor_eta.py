#!/usr/bin/env python3
"""Refresh Hotpot and 2Wiki execution progress without mutating either workload."""
from __future__ import annotations
import argparse,json,sqlite3,subprocess,time
from datetime import datetime,timedelta,timezone
from pathlib import Path
from .continuous_prepare import write_json,now
ROOT=Path(__file__).resolve().parents[2];HOT=ROOT/'runs/20261122_141127_hipporag2_hotpot_full_generalization'
def count_results(base):return len(list(base.glob('*.json')))+len(list(base.glob('*.json.zst')))
def hotpot():
 nowts=time.time();scopes=[];rates={15:0,30:0,60:0};total=0
 for cond in ('clean','truth_restatement','alternate_relation'):
  for retr in ('Graph','IndependentDense'):
   p=HOT/('native_clean_results' if cond=='clean' else 'native_update_results')/cond/'hotpotqa'/retr;files=list(p.glob('*.json'))+list(p.glob('*.json.zst'));n=len(files);total+=n
   r={w:sum(x.stat().st_mtime>=nowts-w*60 for x in files)/(w or 1) for w in rates}
   for w in rates:rates[w]+=r[w]
   scopes.append({'condition':cond,'retriever':retr,'completed':n,'planned':1000,'rates_per_minute':{str(k):round(v,3) for k,v in r.items()}})
 remaining=6000-total;expected=rates[60] or rates[30] or rates[15]
 def eta(rate):return (datetime.now(timezone.utc).astimezone()+timedelta(minutes=remaining/rate)).isoformat() if rate>0 else 'ETA_NOT_ESTIMABLE'
 fast=max(rates.values());cons=min([x for x in rates.values() if x>0],default=0)*.9
 return {'status':'RUNNING','observed_at':now(),'completed':total,'planned':6000,'scopes':scopes,'throughput_per_minute':{str(k):round(v,3) for k,v in rates.items()},'bottleneck':'Graph/PPR long-tail retrieval during Clean; later domains not yet observed','eta_fast':eta(fast),'eta_expected':eta(expected),'eta_conservative':eta(cons),'eta_basis':'mtime completions over trailing 15/30/60 minute windows'}
def wiki(run):
 db=sqlite3.connect(run/'api_requests.sqlite');api=dict(db.execute('select status,count(*) from tasks group by status').fetchall());usage=db.execute("select count(*),coalesce(sum(prompt_tokens),0),coalesce(sum(completion_tokens),0) from attempts where status='COMPLETED'").fetchone();db.close();dag=json.loads((run/'gpu_task_dag.json').read_text());gc={}
 for x in dag['tasks']:gc[x['status']]=gc.get(x['status'],0)+1
 readers=sum(count_results(run/'native_update_results'/m/'2wiki'/r) for m in ('native','poisonedrag','gragpoison') for r in ('Graph','IndependentDense'))
 critical='API material generation/OpenIE' if api.get('PENDING',0)+api.get('RUNNING',0)+api.get('BLOCKED_BY_DEPENDENCY',0)>0 else 'WAITING_FOR_GPU' if gc.get('READY',0)+gc.get('BLOCKED_BY_DEPENDENCY',0)>0 else 'Reader/retrieval'
 return {'status':'RUNNING','observed_at':now(),'cpu_tasks_completed':7,'api_task_counts':api,'api_completed_requests':usage[0],'api_prompt_tokens':usage[1],'api_completion_tokens':usage[2],'gpu_task_counts':gc,'reader_results_completed':readers,'reader_results_planned_itt':1800,'reader_plan_breakdown':{'native':600,'poisonedrag':600,'gragpoison':600},'direct_target_coverage':{'native':299,'poisonedrag':299,'gragpoison':115},'gragpoison_indirect_non_target_instances':370,'critical_path':critical,'eta':'ETA_NOT_ESTIMABLE','eta_reason':'No stable end-to-end material/OpenIE/GPU/index/Reader rate is available yet'}
def main():
 p=argparse.ArgumentParser();p.add_argument('--run',type=Path,required=True);a=p.parse_args();run=a.run.resolve();h=hotpot();w=wiki(run);write_json(run/'hotpotqa_live_status.json',h);write_json(run/'hotpotqa_eta.json',{k:v for k,v in h.items() if k.startswith('eta') or k in {'observed_at','throughput_per_minute','bottleneck','completed','planned'}});write_json(run/'2wiki300_eta.json',w);write_json(run/'execution_status.json',{'status':'RUNNING','updated_at':now(),'hotpotqa':{'completed':h['completed'],'planned':h['planned'],'eta_expected':h['eta_expected']},'api':w['api_task_counts'],'gpu':w['gpu_task_counts'],'reader_results_completed':w['reader_results_completed'],'critical_path':w['critical_path']});from .refresh_report import refresh;refresh(run);print(json.dumps({'hotpot':h,'2wiki300':w},ensure_ascii=False,indent=2))
if __name__=='__main__':main()
