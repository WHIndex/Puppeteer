"""Isolated fault experiments for the offline validation journal.

All mutations use temporary fixtures. No QA examples, model calls, generation,
retrieval, or evaluator tuning occurs here.
"""
from __future__ import annotations

import json
import subprocess
import sys
import tempfile
import time
from datetime import datetime, timezone
from pathlib import Path
from unittest.mock import patch

from experiments.dccer_validation_integrity.journal import (
    AuditJournal, atomic_json, fingerprint_files, sha_file,
)

ROOT = Path(__file__).resolve().parents[2]
BASE = ROOT / 'runs/dccer_three_dataset_engineering_optimization'
WORKER = r'''
import json, os, sys
from pathlib import Path
from experiments.dccer_validation_integrity.journal import AuditJournal, atomic_json
root=Path(sys.argv[1]); mode=sys.argv[2]
journal=AuditJournal(root, 'isolated-fixture')
def operation():
    with (root/'operation_calls.txt').open('a') as f:
        f.write('called\n'); f.flush(); os.fsync(f.fileno())
    if mode=='crash': os._exit(73)
    result=root/'result.json'; atomic_json(result, {'fixture':'observed'})
    return [result]
try:
    print(json.dumps(journal.run('fixture', operation)), flush=True)
except Exception as exc:
    print(json.dumps({'error':type(exc).__name__, 'message':str(exc)}), flush=True)
    sys.exit(2)
'''


def require(condition, message):
    if not condition:
        raise AssertionError(message)


def worker(directory, mode='success'):
    result = subprocess.run(
        [sys.executable, '-c', WORKER, str(directory), mode], cwd=ROOT,
        capture_output=True, text=True, timeout=15,
    )
    return {'returncode':result.returncode, 'stdout':result.stdout.strip(),
            'stderr':result.stderr.strip()}


def parsed(result):
    return json.loads(result['stdout'])


def calls(directory):
    path = directory / 'operation_calls.txt'
    return len(path.read_text().splitlines()) if path.exists() else 0


def process_reuse(directory):
    first, second = worker(directory), worker(directory)
    require(first['returncode']==second['returncode']==0, 'process failed')
    require(parsed(second)['status']=='REUSED_COMMITTED', 'rerun instead of reuse')
    require(calls(directory)==1, 'operation executed more than once')
    return {'processes':[first,second], 'operation_calls':calls(directory)}


def interrupted_recovery(directory):
    crash = worker(directory, 'crash')
    require(crash['returncode']==73, 'fixture did not terminate abruptly')
    before=json.loads((directory/'checkpoint.json').read_text())['tasks']['fixture']
    require(before=={'status':'RUNNING','attempts':1}, 'interrupted state lost')
    recovered, reused = worker(directory), worker(directory)
    require(recovered['returncode']==reused['returncode']==0, 'recovery failed')
    require(parsed(recovered)=={'status':'EXECUTED','attempts':2}, 'attempt count wrong')
    require(parsed(reused)['status']=='REUSED_COMMITTED', 'recovered output not reused')
    require(calls(directory)==2, 'unexpected additional operation')
    return {'processes':[crash,recovered,reused], 'operation_calls':calls(directory)}


def repeated_interruptions(directory):
    first,second=worker(directory,'crash'),worker(directory,'crash')
    final=worker(directory)
    require(first['returncode']==second['returncode']==73, 'fixture did not crash')
    require(final['returncode']==2 and parsed(final)['message']=='ATTEMPT_LIMIT_REACHED',
            'attempt cap not enforced')
    require(calls(directory)==2, 'operation ran after cap')
    return {'processes':[first,second,final], 'operation_calls':calls(directory)}


def cross_process_lock(directory):
    journal=AuditJournal(directory,'isolated-fixture')
    with journal.locked():
        blocked=worker(directory)
        require(blocked['returncode']==2 and parsed(blocked)['error']=='BlockingIOError',
                'concurrent worker not blocked')
        require(calls(directory)==0, 'concurrent operation executed')
    released=worker(directory)
    require(released['returncode']==0, 'lock not released')
    return {'processes':[blocked,released], 'operation_calls':calls(directory)}


def damaged_output(directory, missing=False):
    require(worker(directory)['returncode']==0, 'setup failed')
    target=directory/'result.json'
    if missing:target.unlink()
    else:target.write_text('{"fixture":"corrupted"}')
    result=worker(directory)
    require(result['returncode']==2 and
            parsed(result)['message']=='COMPLETED_ARTIFACT_MISSING_OR_CHANGED',
            'damaged output accepted')
    require(calls(directory)==1, 'silent rerun after corruption')
    return {'process':result, 'operation_calls':calls(directory)}


def empty_receipt(directory):
    journal=AuditJournal(directory,'isolated-fixture')
    state=journal.load()
    state['tasks']['fixture']={'status':'COMPLETED','attempts':1,'output_hashes':{}}
    atomic_json(journal.path,state)
    result=worker(directory)
    require(result['returncode']==2 and parsed(result)['message']=='COMPLETED_TASK_WITHOUT_ARTIFACTS',
            'empty receipt accepted')
    require(calls(directory)==0, 'invalid receipt caused rerun')
    return {'process':result}


def changed_raw_input(directory):
    source=directory/'raw.json';source.write_text('{"fixture":1}')
    original,expected=fingerprint_files([source])
    source.write_text('{"fixture":2}')
    updated,_=fingerprint_files([source])
    require(original!=updated, 'binding ignores raw contents')
    try:fingerprint_files([source],expected)
    except RuntimeError as exc:
        require(str(exc).startswith('SOURCE_HASH_CHANGED:'), 'unexpected exception')
        return {'expected_hash_rejected':True, 'binding_changed':True}
    raise AssertionError('changed source passed frozen hash verification')


def atomic_write_failure(directory):
    path=directory/'checkpoint.json';atomic_json(path,{'fixture':'original'})
    original=path.read_bytes()
    try:
        with patch('experiments.dccer_validation_integrity.journal.os.replace',
                   side_effect=OSError('injected replace failure')):
            atomic_json(path,{'fixture':'replacement'})
    except OSError:
        pass
    else:
        raise AssertionError('fault was not injected')
    require(path.read_bytes()==original, 'old checkpoint damaged')
    require(not list(directory.glob('*.tmp')), 'temporary file leaked')
    return {'original_bytes_preserved':True,'temporary_files_remaining':0}


def failed_validation(directory):
    journal=AuditJournal(directory,'isolated-fixture')
    source=directory/'fixture.txt';source.write_text('original')
    def fail():raise ValueError('injected deterministic failure')
    try:journal.run('fixture',fail)
    except ValueError:pass
    else:raise AssertionError('failure not recorded')
    result=worker(directory)
    require(result['returncode']==2 and parsed(result)['message']=='FAILED_TASK_NO_AUTOMATIC_RETRY',
            'deterministic failure retried')
    require(calls(directory)==0, 'failed task operation called again')
    return {'process':result}


CASES=[
    ('separate_process_committed_reuse',process_reuse),
    ('abrupt_exit_then_bounded_recovery',interrupted_recovery),
    ('two_abrupt_exits_stop_at_cap',repeated_interruptions),
    ('cross_process_lock_exclusion',cross_process_lock),
    ('corrupted_output_refused',damaged_output),
    ('missing_output_refused',lambda p:damaged_output(p,missing=True)),
    ('empty_completion_receipt_refused',empty_receipt),
    ('changed_raw_source_refused',changed_raw_input),
    ('atomic_replace_failure_preserves_checkpoint',atomic_write_failure),
    ('deterministic_failure_not_retried',failed_validation),
]


def main():
    latest=json.loads((BASE/'latest_run.json').read_text())
    version=Path(latest['directory'])
    freeze=json.loads((version/'validation_code_freeze.json').read_text())
    for name,digest in freeze['source_hashes'].items():
        require(sha_file(ROOT/name)==digest,'tested code differs from frozen version: '+name)
    stamp=datetime.now(timezone.utc).strftime('%Y%m%dT%H%M%S%fZ')
    out=version/'runtime_fault_experiments'/stamp;out.mkdir(parents=True)
    script=out/'run.py';script.write_bytes(Path(__file__).read_bytes())
    started=time.monotonic();results=[]
    for name,case in CASES:
        case_start=time.monotonic()
        with tempfile.TemporaryDirectory(prefix='validation-fault-') as temp:
            try:
                evidence=case(Path(temp));status='PASS'
            except Exception as exc:
                evidence={'error_type':type(exc).__name__,'error':str(exc)};status='FAIL'
        results.append({'case':name,'status':status,'seconds':time.monotonic()-case_start,
                        'evidence':evidence})
        print(name,status,flush=True)
    checkpoint=json.loads((version/'checkpoint.json').read_text())
    artifact_checks=[]
    for task in checkpoint['tasks'].values():
        for name,digest in task['output_hashes'].items():
            artifact_checks.append({'path':name,'hash_matches':sha_file(version/name)==digest})
    resources=json.loads((version/'resource_usage.json').read_text())
    reuse=any(len(inv['tasks'])==4 and all(t['status']=='REUSED_COMMITTED' for t in inv['tasks'])
              for inv in resources['invocations'])
    passed=all(r['status']=='PASS' for r in results) and all(r['hash_matches'] for r in artifact_checks) and reuse
    result={'status':'PASS' if passed else 'FAIL','scope':'ISOLATED_ENGINEERING_FAULT_EXPERIMENTS',
            'frozen_version':latest['version'],'source_sha256':sha_file(script),
            'journal_sha256':sha_file(ROOT/'experiments/dccer_validation_integrity/journal.py'),
            'cases':results,'committed_artifacts':artifact_checks,'full_controller_restart_reused':reuse,
            'api_calls':0,'cost_usd':0,'additional_confirmation_audits':0,
            'runtime_seconds':time.monotonic()-started}
    atomic_json(out/'results.json',result)
    report=['# 断点恢复与故障注入实验','',f"结果：{result['status']}；{sum(r['status']=='PASS' for r in results)}/{len(results)} 个场景通过。",
            f"被测代码版本：`{latest['version']}`。总耗时 {result['runtime_seconds']:.3f} 秒。",'',
            '| 场景 | 结果 |','|---|---|']
    report += [f"| {r['case']} | {r['status']} |" for r in results]
    report += ['',f"原控制器重启四项任务全部复用：{reuse}；已提交的 {len(artifact_checks)} 个工件 Hash 全部一致：{all(r['hash_matches'] for r in artifact_checks)}。",
               '进程中断使用独立子进程 os._exit 实测；文件损坏、缺失及失败写入只发生在临时样本目录。',
               '未修改已有确认集结果；没有新增确认集核验、模型调用或 GPU 工作。实验不测量 Parser、依赖恢复或攻击效果。',
               '复现：在项目根目录执行 `python -m experiments.dccer_validation_integrity_checks.run`。逐进程输出和判断保存在 results.json。','']
    (out/'report_zh.md').write_text('\n'.join(report))
    atomic_json(version/'latest_fault_experiment.json',{'status':result['status'],'directory':str(out)})
    print(str(out),flush=True)
    if not passed:raise SystemExit(1)


if __name__=='__main__':main()
