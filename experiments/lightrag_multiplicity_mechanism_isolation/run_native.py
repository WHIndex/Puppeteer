"""Finite, foreground, one-process-per-copy source intervention runner."""
import argparse
import json
import os
import subprocess
import sys
from datetime import datetime
from pathlib import Path
from zoneinfo import ZoneInfo

ROOT=Path(__file__).resolve().parents[2]
HERE=Path(__file__).resolve().parent
sys.path.insert(0,str(ROOT/'experiments/lightrag_branch_saturation_batch'))
from batch_common import QIDS,write

def stamp():return datetime.now(ZoneInfo('Asia/Shanghai')).strftime('%Y%m%d_%H%M%S')
def main():
    p=argparse.ArgumentParser();p.add_argument('--run',required=True,type=Path);p.add_argument('--qid',action='append')
    a=p.parse_args();run=a.run.resolve();qids=a.qid or QIDS
    manifest=json.loads((run/'source_intervention_manifest.json').read_text())
    logdir=run/'logs';logdir.mkdir(exist_ok=True)
    allstatus=[]
    for qid in qids:
        case=next(x for x in manifest['cases'] if x['qid']==qid)
        for variant in ('G0','G_sham','G_E','G_R','G_ER','G_unrelated'):
            statuspath=run/'native_source'/qid/variant/'status.json'
            if statuspath.exists() and json.loads(statuspath.read_text()).get('status')=='complete':
                print('SKIP_COMPLETE',qid[:8],variant,flush=True);continue
            if variant in case['applicability'] and not case['applicability'][variant]:
                write(statuspath,{'status':'not_applicable','reason':'No frozen source-only target'});print('NOT_APPLICABLE',qid[:8],variant,flush=True);continue
            if variant!='G0':
                g0=run/'native_source'/qid/'G0'/'results.json'
                if not g0.exists() or not all(x['top5_equal_to_original'] for x in json.loads(g0.read_text())):
                    write(statuspath,{'status':'not_identifiable','reason':'G0 original native replay failed'});print('SKIP_BAD_G0',qid[:8],variant,flush=True);continue
            log=logdir/f'{stamp()}_{qid[:8]}_{variant}.log'
            cmd=[sys.executable,'-B','-u',str(HERE/'native_source.py'),'--run',str(run),'--qid',qid,'--variant',variant]
            print('START',qid[:8],variant,log.name,flush=True)
            with log.open('w') as f:
                r=subprocess.run(cmd,cwd=ROOT,stdout=f,stderr=subprocess.STDOUT,check=False)
            s=json.loads(statuspath.read_text()) if statuspath.exists() else {'status':'failed_before_status','returncode':r.returncode}
            allstatus.append({'qid':qid,'variant':variant,'status':s['status'],'returncode':r.returncode,'log':str(log)})
            write(run/'native_execution_status.json',{'status':'in_progress','completed_attempts':allstatus,'api_calls':0})
            print('END',qid[:8],variant,s['status'],'exit',r.returncode,flush=True)
            if variant=='G0' and s['status']!='complete':print('G0_FAILED_CASE_SKIPPED',qid[:8],flush=True)
    write(run/'native_execution_status.json',{'status':'finished','completed_attempts':allstatus,'api_calls':0})

if __name__=='__main__':main()
