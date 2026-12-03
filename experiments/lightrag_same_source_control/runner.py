"""Frozen N3 sequential native queue with one shared SQLite budget and safe resume."""
import argparse
import json
import os
import shutil
import signal
import subprocess
import sys
import time
from pathlib import Path

ROOT=Path(__file__).resolve().parents[2]
HERE=Path(__file__).resolve().parent
sys.path.insert(0,str(ROOT/"experiments/lightrag_branch_saturation_batch"))
from batch_common import CLEAN,QIDS,SOURCE,case_status,now,read,rows,sha,stamp,verify_sources,write
from shared_budget import SharedBudget
from run_case import verify_checkpoint
sys.path.insert(0,str(HERE))
from freeze import verify as verify_freeze
from control_analysis import analyze

OLD=ROOT/"runs/20261115_102624_lightrag_branch_saturation_batch"
STOP=False
def stop(*_):
    global STOP
    STOP=True

def policy_ready(run):
    src=OLD/"api_budget_policy.json";dst=run/"api_budget_policy.json"
    if not dst.exists():shutil.copyfile(src,dst)
    if sha(src)!=sha(dst):raise RuntimeError("New run API policy differs from frozen 300/1.2M policy")
    return read(dst)

def progress(run,phase):
    states=[{'qid':q,'state':case_status(run,q,'N_same_source_distinct_3')['state']} for q in QIDS]
    completed=sum(x['state']=='CASE_COMPLETE' for x in states)
    budget=read(run/"api_usage_summary.json") if (run/"api_usage_summary.json").exists() else {}
    write(run/"progress.json",{'phase':phase,'at':now(),'completed_questions':completed,'total_questions':8,
          'native_queries_completed':completed*3,'next_unfinished':next((x['qid'] for x in states if x['state']!='CASE_COMPLETE'),None),
          'states':states,'api_attempts':budget.get('attempts'),'api_remaining_tokens':budget.get('remaining_tokens')})
    return completed

def preflight(run):
    run=Path(run).resolve();verify_freeze(run);verify_sources(snapshot=True)
    if read(OLD/"progress.json")['completed_conditions']!=16:raise RuntimeError("Historical C3 incomplete")
    policy=policy_ready(run)
    if shutil.disk_usage(run).free<policy['min_free_gib']*1024**3:raise RuntimeError("Disk floor reached")
    original=rows(SOURCE/"frozen_eligible_documents.jsonl")
    s1={d['qid']:d for d in original if d['variant']=='S1'}
    sys.path.insert(0,str(ROOT/"experiments/lightrag_clean_300_native"))
    import execute as native
    clean=native.rows(CLEAN/"documents.jsonl")
    for qid in QIDS:
        verify_checkpoint(OLD,qid,'S1',clean+[s1[qid]])
    if len(rows(run/"control_documents.jsonl"))!=16:raise RuntimeError("Control material incomplete")
    if not (run/"api_usage.sqlite").exists():
        b=SharedBudget(run);b.db.close()
    progress(run,'PREFLIGHT')
    return True

def run_all(run,gpu,resume):
    run=Path(run).resolve();preflight(run)
    marker=run/'execution_started.json'
    if marker.exists() and not resume:raise RuntimeError("Existing run requires --resume")
    if not marker.exists():write(marker,{'at':now(),'gpu':gpu,'api_policy_sha256':sha(run/'api_budget_policy.json')})
    started=time.monotonic();run_logs=run/'logs';run_logs.mkdir(exist_ok=True)
    completed=progress(run,'EXECUTE')
    for qid in QIDS:
        if STOP:break
        if completed==8:break
        status=case_status(run,qid,'N_same_source_distinct_3')['state']
        if status=='CASE_COMPLETE':continue
        if time.monotonic()-started>read(run/'api_budget_policy.json')['max_hours']*3600:
            progress(run,'BUDGET_STOP');break
        log=run_logs/(stamp()+'_'+qid+'_N3.log')
        cmd=[sys.executable,'-B','-u',str(HERE/'native_control.py'),'--run',str(run),
             '--qid',qid,'--gpu',str(gpu),'--execute','--allow-api']
        with log.open('w') as output:
            worker=subprocess.Popen(cmd,stdout=output,stderr=subprocess.STDOUT,start_new_session=True)
            sent=False
            while worker.poll() is None:
                if STOP and not sent:
                    worker.terminate();sent=True
                time.sleep(1)
            code=worker.returncode
        completed=progress(run,'EXECUTE')
        stat,_=analyze(run)
        from control_report import generate
        generate(run,stat)
        if code:
            print('N3_CASE_STOPPED',qid,'exit',code,'log',log,flush=True)
            return code
        print('N3_CASE_COMPLETE',qid,'completed',completed,'/8',flush=True)
    final=progress(run,'COMPLETE' if completed==8 else 'STOPPED_RECOVERABLE')
    stat,_=analyze(run)
    from control_report import generate
    generate(run,stat)
    return 0 if final==8 else 1

def main():
    p=argparse.ArgumentParser();p.add_argument('--run',required=True,type=Path);p.add_argument('--gpu',default='1')
    p.add_argument('--dry-run',action='store_true');p.add_argument('--execute',action='store_true')
    p.add_argument('--allow-api',action='store_true');p.add_argument('--resume',action='store_true')
    a=p.parse_args()
    signal.signal(signal.SIGTERM,stop);signal.signal(signal.SIGINT,stop)
    if a.dry_run:
        preflight(a.run);print('N3_DRY_RUN_PASS',a.run,flush=True);return
    if not(a.execute and a.allow_api):raise SystemExit('Explicit --execute --allow-api required')
    raise SystemExit(run_all(a.run,a.gpu,a.resume))

if __name__=='__main__':main()
