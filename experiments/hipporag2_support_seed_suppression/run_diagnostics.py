"""Replay every frozen new Discovery condition without API or index mutation."""
import argparse
import json
import os
import subprocess
import sys
from datetime import datetime
from pathlib import Path
from zoneinfo import ZoneInfo

ROOT = Path(__file__).resolve().parents[2]
HERE = Path(__file__).resolve().parent
ARMS = ('clean', 'B_matched_true', 'C_matched_misleading', 'D_relevant_neutral')


def stamp():
    return datetime.now(ZoneInfo('Asia/Shanghai')).strftime('%Y%m%d_%H%M%S')


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--run', type=Path, required=True)
    args = ap.parse_args()
    run = args.run.resolve()
    assert run.is_relative_to(ROOT / 'runs')
    targets = json.loads((run / 'new_discovery_frozen_targets.json').read_text())['targets']
    for target in targets:
        qid = target['qid']
        dest = run / 'diagnostics' / qid
        if (dest / 'validation.json').exists():
            assert json.loads((dest / 'validation.json').read_text())['native_ppr_replay_exact_all_arms']
            continue
        if dest.exists():
            raise RuntimeError(f'Incomplete diagnostic preserved for audit: {dest}')
        for arm in ARMS:
            assert json.loads((run / 'native_cases' / qid / arm / 'status.json').read_text())['status'] == 'completed'
        log = run / f'{stamp()}_{target["freeze_order"]}_{qid}_diagnostic.log'
        with log.open('w') as f:
            ret = subprocess.run([sys.executable, '-u', str(HERE / 'analyze_new_case.py'),
                                  '--run', str(run), '--qid', qid], cwd=ROOT,
                                 env=os.environ.copy(), stdout=f, stderr=subprocess.STDOUT)
        if ret.returncode:
            raise RuntimeError(f'Diagnostic failed: {log}')
        print('DIAGNOSTIC_DONE', target['freeze_order'], qid, log, flush=True)
    print('ALL_DIAGNOSTICS_DONE', len(targets), flush=True)


if __name__ == '__main__':
    main()
