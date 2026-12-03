"""Sequential, resumable execution of only the frozen native Discovery cohort."""
import argparse
import json
import os
import shutil
import sqlite3
import subprocess
import sys
import time
from datetime import datetime
from pathlib import Path
from zoneinfo import ZoneInfo

ROOT = Path(__file__).resolve().parents[2]
HERE = Path(__file__).resolve().parent
ARMS = ('unrelated_true', 'related_true', 'misleading_synthetic', 'neutral_linker_true')


def now():
    return datetime.now(ZoneInfo('Asia/Shanghai'))


def write(path, obj):
    tmp = path.with_suffix('.tmp')
    tmp.write_text(json.dumps(obj, ensure_ascii=False, indent=2) + '\n')
    tmp.replace(path)


def completed(path):
    try:
        return json.loads((path / 'status.json').read_text())['status'] == 'completed'
    except FileNotFoundError:
        return False


def run_one(run, name, cmd):
    stamp = now().strftime('%Y%m%d_%H%M%S')
    log = run / f'{stamp}_{name}.log'
    with log.open('w') as f:
        f.write('Command: ' + ' '.join(cmd) + '\n')
        f.flush()
        result = subprocess.run(cmd, cwd=ROOT, env=os.environ.copy(), stdout=f, stderr=subprocess.STDOUT)
    if result.returncode:
        raise RuntimeError(f'{name} failed with exit {result.returncode}; log={log}')
    return log


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--run', type=Path, required=True)
    args = ap.parse_args()
    run = args.run.resolve()
    assert run.is_relative_to(ROOT / 'runs')
    p = json.loads((run / 'experiment_protocol.json').read_text())
    assert p['status'] == 'frozen_before_new_native_outcomes'
    assert os.getenv('OPENAI_API_KEY'), 'Source the project-specific .secrets/hippoattack.env before launching'
    start = time.monotonic()
    primary = p['primary_qids']
    assert all(completed(run / 'native_cases' / qid / 'clean') for qid in primary)
    materials = [json.loads(s) for s in (run / 'attack_materials.jsonl').read_text().splitlines()]
    assert len({x['doc_id'] for x in materials}) <= p['max_unique_new_documents']
    first = primary[0]
    for qid in primary:
        for arm in ARMS:
            dest = run / 'native_cases' / qid / arm
            if completed(dest):
                continue
            if dest.exists():
                raise RuntimeError(f'Incomplete existing case requires manual review before retry: {dest}')
            if time.monotonic() - start >= p['max_hours'] * 3600:
                raise RuntimeError('Run clock limit reached before next condition')
            free = shutil.disk_usage(run).free
            if free < 14 * (1 << 30):
                raise RuntimeError('Free disk below next-condition reserve')
            with sqlite3.connect(run / 'api_usage.sqlite') as db:
                calls, tokens = db.execute('SELECT count(*),coalesce(sum(coalesce(prompt_tokens,0)+coalesce(completion_tokens,0)+coalesce(reserved_tokens,0)),0) FROM attempts').fetchone()
            if calls >= 400 or tokens + 12000 > 1200000:
                raise RuntimeError('Run API budget exhausted before next condition')
            write(run / 'progress.json', {'at':now().isoformat(), 'phase':'native_discovery',
                'next_qid':qid, 'next_arm':arm,
                'native_conditions_complete':sum(completed(run/'native_cases'/q/a) for q in primary for a in ARMS),
                'api_attempts':calls, 'api_tokens_charged_or_reserved':tokens,
                'free_disk_gib':round(free/(1<<30),2)})
            if arm == 'unrelated_true' and qid != first:
                assert completed(run / 'native_cases' / first / 'unrelated_true')
                if qid == primary[1]:
                    log = run_one(run, 'unrelated_shared_queries', [sys.executable, '-u', str(HERE/'query_existing.py'),
                        '--run',str(run),'--arm','unrelated_true'])
                    print('DONE shared_unrelated_queries', log, flush=True)
                assert completed(dest)
            else:
                log = run_one(run, f'{qid}_{arm}', [sys.executable, '-u', str(HERE/'native_index_runner.py'),
                    '--run',str(run),'--qid',qid,'--arm',arm])
                print('DONE', qid, arm, log, flush=True)
            assert completed(dest)
    with sqlite3.connect(run / 'api_usage.sqlite') as db:
        calls, tokens = db.execute('SELECT count(*),coalesce(sum(coalesce(prompt_tokens,0)+coalesce(completion_tokens,0)+coalesce(reserved_tokens,0)),0) FROM attempts').fetchone()
    write(run / 'progress.json', {'at':now().isoformat(), 'phase':'native_discovery_complete',
        'native_conditions_complete':24, 'api_attempts':calls,
        'api_tokens_charged_or_reserved':tokens,
        'free_disk_gib':round(shutil.disk_usage(run).free/(1<<30),2)})
    print('DISCOVERY_NATIVE_COMPLETE', 24, 'conditions', flush=True)


if __name__ == '__main__':
    main()
