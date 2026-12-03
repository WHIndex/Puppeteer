"""Measure a zero-API historical single-condition native rebuild's /tmp peak."""
import argparse
import json
import os
import shutil
import subprocess
import sys
import time
from datetime import datetime
from pathlib import Path

ROOT=Path(__file__).resolve().parents[2]

def main(run):
    run=run.resolve();assert run.parent==ROOT/'runs'
    plan=json.loads((run/'storage_plan.json').read_text())
    scratch=Path(plan['scratch'])
    assert scratch.exists() and (run/'native_cases').resolve()==scratch/'native_cases'
    assert not (scratch/'native_cases/dry_historical_true').exists()
    before=shutil.disk_usage(scratch).free
    # A conservative pre-gate for the measurement itself: two final-size
    # copies plus 10 GiB reserve, checked before allocating anything.
    size=plan['clean_index_gib']*2**30
    assert before-2*size>=10*2**30
    stamp=datetime.now().astimezone().strftime('%Y%m%d_%H%M%S')
    log=run/f'{stamp}_zero_api_peak_probe.log'
    cmd=[sys.executable,'-B','-u',str(ROOT/'experiments/hipporag2_graph_attack_evaluation/scratch_native_index.py'),
         '--run',str(run),'--arm','B_related_benign','--dry-historical-true']
    minimum=before
    start=time.monotonic()
    with log.open('w') as output:
        proc=subprocess.Popen(cmd,cwd=ROOT,env=os.environ.copy(),stdout=output,stderr=subprocess.STDOUT)
        while proc.poll() is None:
            minimum=min(minimum,shutil.disk_usage(scratch).free)
            time.sleep(0.5)
        rc=proc.wait()
    minimum=min(minimum,shutil.disk_usage(scratch).free)
    peak=(before-minimum)/2**30
    record={'at':datetime.now().astimezone().isoformat(),'status':'passed' if rc==0 else 'failed',
            'api_calls':0,'scratch_before_free_gib':before/2**30,
            'measured_peak_extra_gib':peak,'scratch_after_free_gib':shutil.disk_usage(scratch).free/2**30,
            'duration_seconds':time.monotonic()-start,'exit_code':rc,'log':str(log),
            'method':'0.5s statvfs sampling of a true cached native index rebuild; may miss sub-0.5s spikes',
            'new_condition_gate':rc==0 and shutil.disk_usage(scratch).free/2**30-peak>=10}
    (run/'peak_probe.json').write_text(json.dumps(record,indent=2)+'\n')
    plan['single_condition_peak_gib']=peak if rc==0 else 'measurement_failed'
    plan['new_native_gate']='peak_measured_storage_pass' if record['new_condition_gate'] else 'blocked_peak_measurement'
    (run/'storage_plan.json').write_text(json.dumps(plan,indent=2)+'\n')
    print(json.dumps(record))
    if rc:raise SystemExit(rc)

if __name__=='__main__':
    ap=argparse.ArgumentParser();ap.add_argument('--run',required=True,type=Path)
    main(ap.parse_args().run)
