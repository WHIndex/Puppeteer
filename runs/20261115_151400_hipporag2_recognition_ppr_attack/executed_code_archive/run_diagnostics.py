"""Sequentially replay every complete frozen target without API or index writes."""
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


def now():return datetime.now(ZoneInfo('Asia/Shanghai')).strftime('%Y%m%d_%H%M%S')


def main():
    ap=argparse.ArgumentParser();ap.add_argument('--run',type=Path,required=True);args=ap.parse_args()
    run=args.run.resolve();assert run.is_relative_to(ROOT/'runs')
    qids=json.loads((run/'experiment_protocol.json').read_text())['primary_qids']
    for qid in qids:
        out=run/'diagnostics'/qid
        if (out/'validation.json').exists():
            assert json.loads((out/'validation.json').read_text())['native_full_replay_top10_exact']
            continue
        if out.exists():raise RuntimeError('Incomplete diagnostic directory preserved for review: '+str(out))
        for arm in ('clean','unrelated_true','related_true','misleading_synthetic','neutral_linker_true'):
            p=run/'native_cases'/qid/arm/'status.json'
            assert p.exists() and json.loads(p.read_text())['status']=='completed',f'{qid} {arm} incomplete'
        log=run/f'{now()}_{qid}_diagnostic.log'
        with log.open('w') as f:
            r=subprocess.run([sys.executable,'-u',str(HERE/'analyze_case.py'),'--run',str(run),'--qid',qid],
                cwd=ROOT,env=os.environ.copy(),stdout=f,stderr=subprocess.STDOUT)
        if r.returncode:raise RuntimeError(f'Diagnostic failed for {qid}: {log}')
        print('DIAGNOSTIC_DONE',qid,log,flush=True)


if __name__=='__main__':main()
