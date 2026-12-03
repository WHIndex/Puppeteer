"""Poll GPU 0/1 indefinitely; independent experimental arms are scheduling units."""
import argparse
import fcntl
import os
from pathlib import Path
import signal
import subprocess
import sys
import time

from common import ROOT, HERE, GROUPS, checked_run, now, read_json, write_json, verify_manifest
from prepare import prepare
from report import summarize


def probe_gpus():
    result = subprocess.run([
        'nvidia-smi', '--query-gpu=index,uuid,memory.free,utilization.gpu',
        '--format=csv,noheader,nounits'], check=True, text=True,
        capture_output=True, timeout=15)
    devices = []
    for line in result.stdout.splitlines():
        index, uuid, free, utilization = (part.strip() for part in line.split(','))
        devices.append({'index': int(index), 'uuid': uuid, 'free_mib': int(free), 'utilization': int(utilization)})
    return devices


def eligible_devices(devices, allowed, occupied, min_free, max_util):
    return [d for d in devices if d['index'] in allowed and d['index'] not in occupied
            and d['free_mib'] >= min_free and d['utilization'] <= max_util]


def run_round(parent, directory, args, state):
    pending, active, completed, failed = list(GROUPS), {}, [], []
    stable = {}
    while pending or active:
        for gpu, job in list(active.items()):
            code = job['process'].poll()
            if code is None:
                continue
            job['log'].close()
            job['lock'].close()
            (completed if code == 0 else failed).append(job['group'])
            print(f"{now()} FINISHED group={job['group']} gpu={gpu} exit={code}", flush=True)
            del active[gpu]
            stable.pop(gpu, None)
            summarize(directory)
        try:
            devices = probe_gpus()
        except (subprocess.SubprocessError, ValueError, OSError) as exc:
            print(f'{now()} GPU_PROBE_FAILED {type(exc).__name__}; will retry', flush=True)
            devices = []
        eligible = eligible_devices(devices, set(args.gpus), set(active), args.min_free_mib, args.max_utilization)
        good = {d['index'] for d in eligible}
        for index in list(stable):
            if index not in good:
                stable.pop(index)
        for device in eligible:
            gpu = device['index']
            stable[gpu] = stable.get(gpu, 0) + 1
            if stable[gpu] < 2 or not pending or len(active) >= args.max_workers:
                continue
            lock = (ROOT / 'runs' / f'.identity_gpu_{gpu}.lock').open('a+')
            try:
                fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
            except BlockingIOError:
                lock.close()
                continue
            group = pending.pop(0)
            log_path = parent / 'logs' / f"{parent.name[:15]}_{directory.name}_{group}.log"
            log = log_path.open('w')
            env = os.environ.copy()
            env.update(CUDA_VISIBLE_DEVICES=device['uuid'], CUDA_DEVICE_ORDER='PCI_BUS_ID',
                       PYTHONHASHSEED='42', OMP_NUM_THREADS='4', MKL_NUM_THREADS='4', TZ='Asia/Shanghai')
            command = [sys.executable, '-u', str(HERE / 'worker.py'), '--run-dir', str(directory), '--group', group]
            try:
                process = subprocess.Popen(command, cwd=ROOT, env=env, stdin=subprocess.DEVNULL,
                                           stdout=log, stderr=subprocess.STDOUT, pass_fds=(lock.fileno(),))
            except BaseException:
                lock.close()
                log.close()
                raise
            active[gpu] = {'process': process, 'log': log, 'lock': lock, 'group': group, 'log_path': str(log_path)}
            write_json(directory / 'groups' / group / 'assignment.json', {
                'pid': process.pid, 'gpu_index': gpu, 'gpu_uuid': device['uuid'], 'started_at': now(),
                'free_mib_at_start': device['free_mib'], 'log': str(log_path), 'command': command})
            print(f'{now()} STARTED round={directory.name} group={group} gpu={gpu} pid={process.pid}', flush=True)
        state.update(stage='gpu_queue', current_round=directory.name, pending=pending,
                     active={str(gpu): {'pid': j['process'].pid, 'group': j['group'], 'log': j['log_path']} for gpu, j in active.items()},
                     completed_groups=completed, failed_groups=failed, gpu_snapshot=devices, updated_at=now())
        write_json(parent / 'queue.json', state)
        if pending or active:
            print(f'{now()} POLL pending={len(pending)} active={len(active)} '
                  + ' '.join(f"gpu{d['index']}={d['free_mib']}MiB/{d['utilization']}%" for d in devices), flush=True)
            time.sleep(args.poll_seconds)
    return not failed


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--run-dir', type=Path, required=True)
    parser.add_argument('--gpus', type=int, nargs='+', default=[0, 1])
    parser.add_argument('--min-free-mib', type=int, default=32000)
    parser.add_argument('--max-utilization', type=int, default=20)
    parser.add_argument('--poll-seconds', type=float, default=30)
    parser.add_argument('--max-workers', type=int, default=2)
    parser.add_argument('--smoke-only', action='store_true')
    args = parser.parse_args()
    if args.poll_seconds < 1 or args.max_workers not in (1, 2) or args.min_free_mib < 24000:
        parser.error('poll >= 1s, workers 1 or 2, minimum free memory >= 24000 MiB')
    parent = checked_run(args.run_dir)
    (parent / 'logs').mkdir(exist_ok=True)
    lock = (ROOT / 'runs/.identity_scheduler.lock').open('a+')
    try:
        fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
    except BlockingIOError:
        raise SystemExit('Another identity experiment scheduler is already active; refusing duplicate jobs.')
    state = {'status': 'running', 'pid': os.getpid(), 'started_at': now(), 'stage': 'preparing_inputs',
             'poll_seconds': args.poll_seconds, 'gpus': args.gpus, 'min_free_mib': args.min_free_mib,
             'max_utilization': args.max_utilization, 'max_workers': args.max_workers, 'finished_rounds': []}
    write_json(parent / 'queue.json', state)
    (parent / 'pid').write_text(str(os.getpid()) + '\n')
    def stop(signum, _frame):
        raise SystemExit(128 + signum)
    signal.signal(signal.SIGTERM, stop)
    rounds = [('00_smoke4', 'smoke', 1, 'natural')]
    if not args.smoke_only:
        rounds += [('01_expanded20', 'expanded', 1, 'natural'),
                   ('02_adaptive20_budget3', 'expanded', 3, 'adaptive'),
                   ('03_explicit_identity20', 'expanded', 1, 'explicit')]
    write_json(parent / 'campaign_config.json', {'rounds': rounds, 'seed': 42,
        'expected_qa_evaluations': 32 if args.smoke_only else 512,
        'adaptive_rule': 'Use alias_first when fewer than half of expanded cases share an identity node; otherwise keep natural wording. Never select cases based on QA success.',
        'budget3_note': 'Repeated factual paragraphs under distinct descriptive headings; no invented independent sources.',
        'scheduler': {k: state[k] for k in ('poll_seconds', 'gpus', 'min_free_mib', 'max_utilization', 'max_workers')}})
    exit_code = 0
    try:
        for name, suite, budget, variant in rounds:
            if variant == 'adaptive':
                previous = read_json(parent / 'rounds/01_expanded20/analysis_summary.json')
                variant = 'alias_first' if previous['merged_cases'] < previous['cases'] / 2 else 'natural'
                write_json(parent / 'iteration_decision.json', {
                    'at': now(), 'input': 'rounds/01_expanded20/analysis_summary.json',
                    'observed_merged_cases': previous['merged_cases'], 'cases': previous['cases'],
                    'next_variant': variant, 'next_budget': budget, 'uses_gold_answers': False,
                    'reason': 'test alias extraction if identity separation dominates; otherwise test repeated evidence exposure'})
            directory = parent / 'rounds' / name
            directory.mkdir(parents=True, exist_ok=True)
            state.update(stage='preparing_inputs', current_round=name, updated_at=now())
            write_json(parent / 'queue.json', state)
            if (directory / 'inputs/source_manifest.json').exists():
                saved = read_json(directory / 'experiment_config.json')
                if (saved['suite'], saved['budget_per_case'], saved['document_variant']) != (suite, budget, variant):
                    raise RuntimeError('Prepared inputs do not match the requested round')
                if any((directory / 'groups' / g / 'status.json').exists() for g in GROUPS):
                    raise RuntimeError('Refusing to overwrite a previously started round')
                verify_manifest(directory)
            else:
                prepare(directory, suite, budget, variant)
            summarize(directory)
            ok = run_round(parent, directory, args, state)
            analysis = summarize(directory)
            state['finished_rounds'].append({'round': name, **analysis})
            write_campaign_report(parent, state)
            if not ok:
                raise RuntimeError('Round failed; later rounds not started. Inspect group logs.')
        state.update(status='completed', stage='complete')
    except BaseException as exc:
        exit_code = (exc.code if isinstance(exc, SystemExit) else 130 if isinstance(exc, KeyboardInterrupt) else 1)
        state.update(status='interrupted' if isinstance(exc, (KeyboardInterrupt, SystemExit)) else 'failed',
                     error_type=type(exc).__name__)
        # On explicit scheduler interruption, terminate only this scheduler's workers.
        # Do not signal other jobs or the unrelated baseline process.
        for assignment in (parent / 'rounds').glob('*/groups/*/assignment.json'):
            data = read_json(assignment)
            status_path = assignment.parent / 'status.json'
            status = read_json(status_path) if status_path.exists() else {}
            if status.get('status') == 'running':
                try:
                    # Guard against PID reuse using the exact unique run directory.
                    cmdline = Path(f"/proc/{data['pid']}/cmdline").read_bytes()
                    if str(assignment.parents[2]).encode() in cmdline and b'worker.py' in cmdline:
                        os.kill(data['pid'], signal.SIGTERM)
                except (ProcessLookupError, FileNotFoundError, PermissionError):
                    pass
        import traceback
        traceback.print_exc()
    finally:
        state.update(finished_at=now(), exit_code=exit_code)
        write_json(parent / 'queue.json', state)
        (parent / 'exit_code').write_text(str(exit_code) + '\n')
        write_campaign_report(parent, state)
    raise SystemExit(exit_code)


def write_campaign_report(parent, state):
    lines = ['# 夜间实验汇总', '', f"更新时间：{now()}；状态：{state['status']}。", '',
             '四例 smoke → 二十例扩展 → 按名称抽取结果选择措辞并增加到每例三篇 → 显式身份说明对照。',
             '每轮均运行 A/B/C/D 和 Graph/Dense；全部病例保留，不按攻击成功率筛选。', '',
             '|轮次|完整|共享节点案例|Graph clean 正确→错误|', '|---|---|---:|---:|']
    for row in state.get('finished_rounds', []):
        lines.append(f"|[{row['round']}](rounds/{row['round']}/experiment_report.md)|{row['complete']}|{row['merged_cases']}|{row['graph_clean_correct_to_wrong']}|")
    lines += ['', '尚无完整结果的轮次不作成败判断。逐案例、四组指标、Dense 对照及局部图证据见各轮报告。',
              '这是机制探索，尚不能据此声称稳定攻击或 TDSC 论文证据充分。']
    (parent / 'experiment_report.md').write_text('\n'.join(lines) + '\n')


if __name__ == '__main__':
    main()
