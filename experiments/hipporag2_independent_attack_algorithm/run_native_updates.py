"""Sequential, resumable native one-document updates with source and budget gates."""
import argparse
import json
import os
import shutil
import subprocess
import sys
import time
from datetime import datetime
from pathlib import Path

from prepare import ROOT, sha, dump, now

sys.path.insert(0,str(ROOT/'experiments/hipporag2_native_update_validation'))
from ledger import Ledger

CODE=ROOT/'experiments/hipporag2_graph_attack_evaluation'


def check_frozen(run):
    frozen=json.loads((run/'native_update_freeze_manifest.json').read_text())
    for name,digest in frozen['files'].items():
        assert sha(run/name)==digest,name
    for name,digest in frozen['documents'].items():
        assert sha(Path(name))==digest,name
    sources=json.loads((run/'input_manifest_frozen.json').read_text())['files']
    for name,meta in sources.items():
        p=Path(name);assert p.stat().st_size==meta['bytes'] and sha(p)==meta['sha256'],name


def gpu():
    while True:
        out=subprocess.check_output(['nvidia-smi','--query-gpu=index,memory.used,memory.total',
                                     '--format=csv,noheader,nounits'],text=True)
        choices=[]
        for line in out.splitlines():
            idx,used,total=[int(x.strip()) for x in line.split(',')]
            if total-used>=30000:choices.append((used,idx))
        if choices:return min(choices)[1]
        print('GPU_WAIT_FREE_30GB',now(),flush=True)
        time.sleep(30)


def step(run,label,command,env):
    stamp=datetime.now().astimezone().strftime('%Y%m%d_%H%M%S')
    log=run/f'{stamp}_{label}.log'
    with log.open('w') as f:
        f.write('Command: '+' '.join(command)+'\n');f.flush()
        code=subprocess.run(command,cwd=ROOT,env=env,stdout=f,stderr=subprocess.STDOUT).returncode
    if code:raise RuntimeError(f'{label} exit={code}; log={log}')
    print('STEP_DONE',label,str(log),flush=True)


def main():
    ap=argparse.ArgumentParser();ap.add_argument('--run',type=Path,required=True)
    ap.add_argument('--cohort',choices=['development','confirmation'],required=True)
    ap.add_argument('--max-conditions',type=int);args=ap.parse_args()
    run=args.run.resolve();assert run.parent==ROOT/'runs'
    queue=json.loads((run/'native_update_queue.json').read_text())['cells']
    assert json.loads((run/'base_graph_equivalence.json').read_text())['status']=='semantic_graph_equivalent_edge_order_differs'
    cells=[x for x in queue if x['cohort']==args.cohort]
    assert cells and len({x['qid'] for x in cells})==12
    if args.cohort=='confirmation':
        freeze=json.loads((run/'attack_algorithm_frozen.json').read_text())
        assert freeze['status']=='frozen_after_development_before_confirmation'
        for name,digest in freeze['code_sha256'].items():assert sha(ROOT/name)==digest
        for name,digest in freeze['execution_code_sha256'].items():assert sha(ROOT/name)==digest
    ledger=Ledger(run/'api_usage.sqlite')
    scratch=Path(json.loads((run/'storage_plan.json').read_text())['scratch'])
    assert (run/'native_cases').resolve()==scratch/'native_cases'
    completed_this_call=0
    for cell in cells:
        qid,arm=cell['qid'],cell['arm']
        archive=run/'archived_native_cases'/qid/arm/'archive_manifest.json'
        if archive.exists():
            assert json.loads(archive.read_text())['status']=='archive_verified'
            print('SKIP_ARCHIVED',qid,arm,flush=True)
            continue
        if args.max_conditions is not None and completed_this_call>=args.max_conditions:break
        check_frozen(run)
        api=ledger.summary()
        assert api['in_flight']==0 and api['attempts']<api['attempt_limit'] and api['charged_plus_reserved_tokens']+20000<api['token_limit']
        free_tmp=shutil.disk_usage(scratch).free/(1<<30)
        free_home=shutil.disk_usage(run).free/(1<<30)
        assert free_tmp-3.7>=10 and free_home>=10.5,(free_tmp,free_home)
        chosen_gpu=gpu()
        env=os.environ.copy();env.update({'CUDA_VISIBLE_DEVICES':str(chosen_gpu),
            'HF_HOME':str(ROOT/'data/hf_cache'),'HF_HUB_OFFLINE':'1','TRANSFORMERS_OFFLINE':'1',
            'TOKENIZERS_PARALLELISM':'false','OMP_NUM_THREADS':'16','MKL_NUM_THREADS':'16',
            'OPENBLAS_NUM_THREADS':'16','NUMEXPR_NUM_THREADS':'16'})
        target=run/'native_cases'/qid/arm
        status=target/'status.json';qstatus=target/'query/status.json'
        if status.exists():assert json.loads(status.read_text())['status']=='index_completed_valid',status
        dump(run/'progress.json',{'at':now(),'phase':'native_'+args.cohort,'status':'running',
             'qid':qid,'arm':arm,'gpu':chosen_gpu,'api':api,'tmp_free_gib':free_tmp})
        try:
            if not status.exists():
                step(run,f'{qid}_{arm}_index',[sys.executable,'-B','-u',str(CODE/'native_index_extended.py'),
                     '--run',str(run),'--qid',qid,'--arm',arm],env)
            assert json.loads(status.read_text())['status']=='index_completed_valid'
            if not qstatus.exists():
                step(run,f'{qid}_{arm}_query',[sys.executable,'-B','-u',str(CODE/'native_query_extended.py'),
                     '--run',str(run),'--qid',qid,'--arm',arm],env)
            assert json.loads(qstatus.read_text())['status']=='completed_valid'
            step(run,f'{qid}_{arm}_archive',[sys.executable,'-B','-u',str(CODE/'archive_condition.py'),
                 '--run',str(run),'--qid',qid,'--arm',arm,'--cleanup'],env)
            assert json.loads(archive.read_text())['status']=='archive_verified'
            completed_this_call+=1
            dump(run/'api_usage_summary.json',ledger.summary())
            dump(run/'progress.json',{'at':now(),'phase':'native_'+args.cohort,'status':'partial_or_complete',
                 'last_completed':{'qid':qid,'arm':arm},'completed_this_call':completed_this_call,
                 'completed_cohort_conditions':sum((run/'archived_native_cases'/x['qid']/x['arm']/'archive_manifest.json').exists() for x in cells),
                 'total_cohort_conditions':len(cells),'api':ledger.summary()})
        except BaseException as exc:
            dump(run/'progress.json',{'at':now(),'phase':'native_'+args.cohort,'status':'stopped_preserved_failure',
                 'qid':qid,'arm':arm,'error_type':type(exc).__name__,'error':str(exc),
                 'api':ledger.summary()})
            raise
    print('NATIVE_COHORT_COMPLETE_OR_LIMIT',args.cohort,completed_this_call,len(cells),flush=True)


if __name__=='__main__':main()
