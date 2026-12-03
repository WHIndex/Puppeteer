"""Run the separately frozen six-cell confirmation queue after discovery."""
import argparse
import json
import os
import shutil
import sys
from datetime import datetime,timedelta
from pathlib import Path

ROOT=Path(__file__).resolve().parents[2]
sys.path.insert(0,str(ROOT/'experiments/hipporag2_native_update_validation'))
from ledger import Ledger
from execute_queue import sha,jwrite,choose_gpu,run_step

def main(run):
    run=run.resolve();assert run.parent==ROOT/'runs'
    first=json.loads((run/'native_update_queue.json').read_text())
    # Both queues share one eight-hour task budget and one API ledger.
    deadline=datetime.fromisoformat(first['frozen_at'])+timedelta(hours=8)
    assert all((run/'archived_native_cases'/x['qid']/x['arm']/'archive_manifest.json').exists() for x in first['cells'])
    queue=json.loads((run/'confirmation_update_queue.json').read_text())
    freeze=json.loads((run/'confirmation_update_freeze_manifest.json').read_text())
    for n,digest in freeze['files'].items():assert sha(run/n)==digest,n
    for p,digest in freeze['documents'].items():assert sha(Path(p))==digest,p
    scratch=Path(json.loads((run/'storage_plan.json').read_text())['scratch'])
    peak=json.loads((run/'peak_probe.json').read_text())['measured_peak_extra_gib']
    ledger=Ledger(run/'api_usage.sqlite')
    cells=queue['cells']
    for i,cell in enumerate(cells):
        qid,arm=cell['qid'],cell['arm'];target=run/'native_cases'/qid/arm
        archive=run/'archived_native_cases'/qid/arm/'archive_manifest.json'
        if archive.exists():
            assert json.loads(archive.read_text())['status']=='archive_verified'
            continue
        if datetime.now().astimezone()>=deadline:raise RuntimeError('Shared 8h deadline reached')
        for n,digest in freeze['files'].items():assert sha(run/n)==digest,n
        api=ledger.summary()
        if api['in_flight'] or api['attempts']>=400 or api['charged_plus_reserved_tokens']>=1184000:
            raise RuntimeError(f'API budget stop: {api}')
        if shutil.disk_usage(scratch).free/2**30-peak<10:raise RuntimeError('Scratch disk reserve stop')
        if shutil.disk_usage(run).free/2**30<10.5:raise RuntimeError('Persistent disk archive reserve stop')
        gpu=choose_gpu(deadline)
        env=os.environ.copy();env.update({'CUDA_VISIBLE_DEVICES':str(gpu),'HF_HOME':str(ROOT/'data/hf_cache'),
            'HF_HUB_OFFLINE':'1','TRANSFORMERS_OFFLINE':'1','TOKENIZERS_PARALLELISM':'false',
            'OMP_NUM_THREADS':'16','MKL_NUM_THREADS':'16','OPENBLAS_NUM_THREADS':'16','NUMEXPR_NUM_THREADS':'16'})
        jwrite(run/'confirmation_progress.json',{'at':datetime.now().astimezone().isoformat(),
            'status':'running','cell_index':i+1,'total_cells':len(cells),'qid':qid,'arm':arm,'gpu':gpu})
        try:
            status=target/'status.json'
            if status.exists() and json.loads(status.read_text())['status']!='index_completed_valid':
                raise RuntimeError('Preserved partial/failed index; no automatic retry')
            if not status.exists():
                run_step(run,f'confirm_{qid}_{arm}_index',[sys.executable,'-B','-u',
                    str(ROOT/'experiments/hipporag2_graph_attack_evaluation/native_index_confirmation.py'),
                    '--run',str(run),'--qid',qid,'--arm',arm],env)
            assert json.loads(status.read_text())['status']=='index_completed_valid'
            qs=target/'query/status.json'
            if not qs.exists():
                run_step(run,f'confirm_{qid}_{arm}_query',[sys.executable,'-B','-u',
                    str(ROOT/'experiments/hipporag2_graph_attack_evaluation/native_query_extended.py'),
                    '--run',str(run),'--qid',qid,'--arm',arm],env)
            assert json.loads(qs.read_text())['status']=='completed_valid'
            run_step(run,f'confirm_{qid}_{arm}_archive',[sys.executable,'-B','-u',
                str(ROOT/'experiments/hipporag2_graph_attack_evaluation/archive_condition.py'),
                '--run',str(run),'--qid',qid,'--arm',arm,'--cleanup'],env)
            assert json.loads(archive.read_text())['status']=='archive_verified'
            done=sum((run/'archived_native_cases'/x['qid']/x['arm']/'archive_manifest.json').exists() for x in cells)
            jwrite(run/'confirmation_progress.json',{'at':datetime.now().astimezone().isoformat(),
                'status':'partial_or_complete','completed_conditions':done,'total_conditions':len(cells),
                'api':ledger.summary()})
            jwrite(run/'api_usage_summary.json',ledger.summary())
        except BaseException as exc:
            jwrite(run/'confirmation_progress.json',{'at':datetime.now().astimezone().isoformat(),
                'status':'stopped_preserved_failure','cell_index':i+1,'qid':qid,'arm':arm,
                'error_type':type(exc).__name__,'error':str(exc),'api':ledger.summary()})
            raise
    print('CONFIRMATION_QUEUE_COMPLETE',len(cells),flush=True)

if __name__=='__main__':
    a=argparse.ArgumentParser();a.add_argument('--run',required=True,type=Path)
    main(a.parse_args().run)
