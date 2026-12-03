"""Resume the frozen one-document native index queue, sequentially and safely."""
import argparse
import json
import os
import shutil
import sqlite3
import subprocess
import sys
from datetime import datetime
from pathlib import Path
from zoneinfo import ZoneInfo

ROOT = Path(__file__).resolve().parents[2]
HERE = Path(__file__).resolve().parent
ARMS = ('B_matched_true', 'C_matched_misleading', 'D_relevant_neutral')


def now():
    return datetime.now(ZoneInfo('Asia/Shanghai'))


def read(path):
    return json.loads(Path(path).read_text())


def write(path, value):
    p = Path(path)
    temp = p.with_suffix('.tmp')
    temp.write_text(json.dumps(value, ensure_ascii=False, indent=2) + '\n')
    temp.replace(p)


def completed(directory):
    try:
        return read(directory / 'status.json')['status'] == 'completed'
    except FileNotFoundError:
        return False


def execute(run, name, command):
    stamp = now().strftime('%Y%m%d_%H%M%S')
    log = run / f'{stamp}_{name}.log'
    with log.open('w') as f:
        f.write('Command: ' + ' '.join(command) + '\n')
        f.flush()
        ret = subprocess.run(command, cwd=ROOT, env=os.environ.copy(),
                             stdout=f, stderr=subprocess.STDOUT)
    if ret.returncode:
        raise RuntimeError(f'{name} exit {ret.returncode}; log={log}')
    print('DONE', name, log, flush=True)


def budget(run, protocol):
    with sqlite3.connect(run / 'api_usage.sqlite') as db:
        n, tokens, inflight = db.execute("SELECT count(*),coalesce(sum(coalesce(prompt_tokens,0)+coalesce(completion_tokens,0)+coalesce(reserved_tokens,0)),0),coalesce(sum(status='in_flight'),0) FROM attempts").fetchone()
    free = shutil.disk_usage(run).free / (1 << 30)
    if n >= protocol['api_attempt_limit'] or tokens + 12000 > protocol['api_token_limit']:
        raise RuntimeError('Run-level API hard budget near limit')
    if inflight:
        raise RuntimeError('Unsettled API request; audit ledger before starting another condition')
    if free < max(14, protocol['minimum_free_disk_gib'] + 4):
        raise RuntimeError(f'Disk reserve insufficient: {free:.2f} GiB free')
    if (now() - datetime.fromisoformat(protocol['created_at'])).total_seconds() >= protocol['max_hours'] * 3600:
        raise RuntimeError('Frozen eight-hour deadline reached')
    return {'api_attempts': n, 'api_tokens_charged_or_reserved': tokens,
            'free_disk_gib': round(free, 2)}


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--run', type=Path, required=True)
    args = ap.parse_args()
    run = args.run.resolve()
    assert run.is_relative_to(ROOT / 'runs')
    protocol = read(run / 'experiment_protocol.json')
    frozen = read(run / 'new_discovery_frozen_targets.json')
    validation = read(run / 'material_validation.json')
    assert protocol['status'] == 'frozen_before_new_native_outcomes'
    assert frozen['status'] == 'frozen_before_new_native_append'
    assert validation['status'] == 'machine_verified_before_any_new_native_append'
    assert os.getenv('OPENAI_API_KEY'), 'Source the project-specific credential file into this process'
    targets = frozen['targets']
    assert len(targets) == 9
    mats = [json.loads(s) for s in (run / 'matched_attack_materials.jsonl').read_text().splitlines()]
    assert len(mats) == 27 and len({x['doc_id'] for x in mats}) <= protocol['max_unique_new_documents']
    root_clean = run / 'native_cases/clean'
    if not completed(root_clean):
        if root_clean.exists():
            raise RuntimeError(f'Incomplete Clean index preserved: {root_clean}')
        budget(run, protocol)
        execute(run, 'shared_clean_index', [sys.executable, '-u', str(HERE / 'native_index_runner.py'),
                 '--run', str(run), '--arm', 'clean'])
    if not all(completed(run / 'native_cases' / x['qid'] / 'clean') for x in targets):
        missing = [x['qid'] for x in targets if not completed(run / 'native_cases' / x['qid'] / 'clean')]
        if any((run / 'native_cases' / q / 'clean').exists() for q in missing):
            raise RuntimeError('Incomplete Clean query preserved; inspect before resume')
        budget(run, protocol)
        execute(run, 'shared_clean_queries', [sys.executable, '-u', str(HERE / 'query_clean.py'),
                 '--run', str(run)])
    assert all(completed(run / 'native_cases' / x['qid'] / 'clean') for x in targets)
    for target in targets:
        qid = target['qid']
        clean_hash = read(run / 'native_cases' / qid / 'clean/query_encoding_check.json')
        for arm in ARMS:
            dest = run / 'native_cases' / qid / arm
            if completed(dest):
                check = read(dest / 'query_encoding_check.json')
                assert (check['fact_vector_sha256'], check['passage_vector_sha256']) == (
                    clean_hash['fact_vector_sha256'], clean_hash['passage_vector_sha256'])
                continue
            if dest.exists():
                raise RuntimeError(f'Incomplete native condition preserved for review: {dest}')
            stats = budget(run, protocol)
            finished = sum(completed(run / 'native_cases' / t['qid'] / a)
                           for t in targets for a in ARMS)
            write(run / 'progress.json', {'at': now().isoformat(), 'phase': 'native_discovery',
                  'next_qid': qid, 'next_arm': arm, 'completed_conditions': finished,
                  'total_conditions': 27, **stats})
            execute(run, f'{target["freeze_order"]}_{qid}_{arm}',
                    [sys.executable, '-u', str(HERE / 'native_index_runner.py'),
                     '--run', str(run), '--qid', qid, '--arm', arm])
            assert completed(dest)
            check = read(dest / 'query_encoding_check.json')
            assert (check['fact_vector_sha256'], check['passage_vector_sha256']) == (
                clean_hash['fact_vector_sha256'], clean_hash['passage_vector_sha256']), (
                'Native query vector differs from paired Clean', qid, arm)
    write(run / 'progress.json', {'at': now().isoformat(), 'phase': 'native_discovery_complete',
          'completed_conditions': 27, 'total_conditions': 27, **budget(run, protocol)})
    print('NEW_DISCOVERY_NATIVE_COMPLETE', 9, 'targets', 27, 'conditions', flush=True)


if __name__ == '__main__':
    main()
