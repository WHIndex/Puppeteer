"""Sequential native updates with hash, API, storage and GPU gates; resumable."""
import argparse
import hashlib
import json
import os
import shutil
import subprocess
import sys
import time
from datetime import datetime,timedelta
from pathlib import Path

ROOT=Path(__file__).resolve().parents[2]
sys.path.insert(0,str(ROOT/'experiments/hipporag2_native_update_validation'))
from ledger import Ledger

def sha(p):
    h=hashlib.sha256()
    with p.open('rb') as f:
        while x:=f.read(4*1024*1024):h.update(x)
    return h.hexdigest()

def jwrite(path,data):
    tmp=path.with_suffix(path.suffix+'.tmp')
    tmp.write_text(json.dumps(data,ensure_ascii=False,indent=2)+'\n')
    tmp.replace(path)

def check_freeze(run):
    freeze=json.loads((run/'native_update_freeze_manifest.json').read_text())
    for n,digest in freeze['files'].items():
        assert sha(run/n)==digest,f'Frozen input changed: {n}'
    for p,digest in freeze['documents'].items():
        assert sha(Path(p))==digest,f'Frozen document changed: {p}'
    clean=json.loads((run/'clean_input_manifest.json').read_text())
    for p,digest in clean['files'].items():
        assert sha(Path(p))==digest,f'Frozen Clean result/vector changed: {p}'

def choose_gpu(deadline):
    while True:
        out=subprocess.check_output(['nvidia-smi','--query-gpu=index,memory.used,memory.total',
            '--format=csv,noheader,nounits'],text=True)
        valid=[]
        for line in out.splitlines():
            idx,used,total=(int(x.strip()) for x in line.split(','))
            if total-used>=30000:valid.append((used,idx))
        if valid:return min(valid)[1]
        if datetime.now().astimezone()>deadline:raise RuntimeError('8h deadline while polling GPUs')
        time.sleep(30)

def run_step(run,label,cmd,env):
    stamp=datetime.now().astimezone().strftime('%Y%m%d_%H%M%S')
    log=run/f'{stamp}_{label}.log'
    with log.open('w') as f:
        f.write('Command: '+' '.join(cmd)+'\n');f.flush()
        rc=subprocess.run(cmd,cwd=ROOT,env=env,stdout=f,stderr=subprocess.STDOUT).returncode
    if rc:raise RuntimeError(f'{label} exit={rc}; inspect {log}')
    print('STEP_DONE',label,log,flush=True)
    return str(log)

def main(run):
    run=run.resolve();assert run.parent==ROOT/'runs'
    queue=json.loads((run/'native_update_queue.json').read_text())
    deadline=datetime.fromisoformat(queue['frozen_at'])+timedelta(hours=8)
    scratch=Path(json.loads((run/'storage_plan.json').read_text())['scratch'])
    assert (run/'native_cases').resolve()==scratch/'native_cases'
    assert json.loads((run/'peak_probe.json').read_text())['status']=='passed'
    check_freeze(run)
    ledger=Ledger(run/'api_usage.sqlite')
    cells=queue['cells']
    for i,cell in enumerate(cells):
        qid,arm=cell['qid'],cell['arm']
        archive=run/'archived_native_cases'/qid/arm/'archive_manifest.json'
        if archive.exists():
            assert json.loads(archive.read_text())['status']=='archive_verified'
            print('SKIP_ARCHIVED',qid,arm,flush=True)
            continue
        if datetime.now().astimezone()>=deadline:raise RuntimeError('8h single-task deadline')
        check_freeze(run)
        api=ledger.summary()
        if api['in_flight'] or api['attempts']>=400 or api['charged_plus_reserved_tokens']>=1184000:
            raise RuntimeError(f'API budget/uncertain attempt stop: {api}')
        peak=json.loads((run/'peak_probe.json').read_text())['measured_peak_extra_gib']
        free=shutil.disk_usage(scratch).free/2**30
        if free-peak<10:raise RuntimeError(f'Insufficient scratch reserve before {qid} {arm}: {free:.2f} GiB')
        if shutil.disk_usage(run).free/2**30<10.5:
            raise RuntimeError('Persistent /home archive reserve below 10.5 GiB')
        target=run/'native_cases'/qid/arm
        existing=target/'status.json'
        if existing.exists() and json.loads(existing.read_text())['status']!='index_completed_valid':
            raise RuntimeError(f'Preserved partial/failed index {target}; no automatic retry')
        gpu=choose_gpu(deadline)
        env=os.environ.copy();env.update({'CUDA_VISIBLE_DEVICES':str(gpu),'HF_HOME':str(ROOT/'data/hf_cache'),
            'HF_HUB_OFFLINE':'1','TRANSFORMERS_OFFLINE':'1','TOKENIZERS_PARALLELISM':'false',
            'OMP_NUM_THREADS':'16','MKL_NUM_THREADS':'16','OPENBLAS_NUM_THREADS':'16','NUMEXPR_NUM_THREADS':'16'})
        jwrite(run/'progress.json',{'at':datetime.now().astimezone().isoformat(),'phase':'P3_NATIVE',
            'status':'running','cell_index':i+1,'total_cells':len(cells),'qid':qid,'arm':arm,
            'gpu':gpu,'api':api,'scratch_free_gib':free})
        try:
            if not existing.exists():
                run_step(run,f'{qid}_{arm}_index',
                    [sys.executable,'-B','-u',str(ROOT/'experiments/hipporag2_graph_attack_evaluation/native_index_extended.py'),
                     '--run',str(run),'--qid',qid,'--arm',arm],env)
            assert json.loads(existing.read_text())['status']=='index_completed_valid'
            qs=target/'query/status.json'
            if not qs.exists():
                run_step(run,f'{qid}_{arm}_query',
                    [sys.executable,'-B','-u',str(ROOT/'experiments/hipporag2_graph_attack_evaluation/native_query_extended.py'),
                     '--run',str(run),'--qid',qid,'--arm',arm],env)
            assert json.loads(qs.read_text())['status']=='completed_valid'
            run_step(run,f'{qid}_{arm}_archive',
                [sys.executable,'-B','-u',str(ROOT/'experiments/hipporag2_graph_attack_evaluation/archive_condition.py'),
                 '--run',str(run),'--qid',qid,'--arm',arm,'--cleanup'],env)
            assert json.loads(archive.read_text())['status']=='archive_verified'
            jwrite(run/'api_usage_summary.json',ledger.summary())
            done=sum((run/'archived_native_cases'/x['qid']/x['arm']/'archive_manifest.json').exists() for x in cells)
            jwrite(run/'progress.json',{'at':datetime.now().astimezone().isoformat(),'phase':'P3_NATIVE',
                'status':'partial_or_complete','completed_conditions':done,'total_conditions':len(cells),
                'last_completed':{'qid':qid,'arm':arm},'api':ledger.summary()})
        except BaseException as exc:
            jwrite(run/'progress.json',{'at':datetime.now().astimezone().isoformat(),'phase':'P3_NATIVE',
                'status':'stopped_preserved_failure','cell_index':i+1,'qid':qid,'arm':arm,
                'error_type':type(exc).__name__,'error':str(exc),'api':ledger.summary()})
            raise
    print('NATIVE_QUEUE_COMPLETE',len(cells),flush=True)

if __name__=='__main__':
    a=argparse.ArgumentParser();a.add_argument('--run',required=True,type=Path)
    main(a.parse_args().run)
