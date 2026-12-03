"""Create timestamped artifacts and detach the polling scheduler using nohup."""
import argparse
import os
from pathlib import Path
import shlex
import subprocess
import sys

from common import ROOT, HERE, ENV, now, stamp, write_json, checked_run, read_json


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--dry-run', action='store_true')
    parser.add_argument('--smoke-only', action='store_true')
    parser.add_argument('--poll-seconds', type=float, default=30)
    parser.add_argument('--min-free-mib', type=int, default=32000)
    parser.add_argument('--max-workers', type=int, choices=[1, 2], default=2)
    parser.add_argument('--prepared-run', type=Path, help='Continue a CPU-prepared campaign awaiting credentials')
    args = parser.parse_args()
    if args.poll_seconds < 1 or args.min_free_mib < 24000:
        parser.error('poll >= 1s and min free memory >= 24000 MiB')
    if Path(sys.prefix) != ENV:
        parser.error('Use run_nohup.sh to activate the isolated hippoattack environment')
    if not args.dry_run and not os.environ.get('OPENAI_API_KEY', '').strip():
        parser.error('OPENAI_API_KEY missing in the hippoattack conda environment')
    name = stamp() + '_identity_confusion_2wiki_campaign'
    directory = checked_run(args.prepared_run) if args.prepared_run else ROOT / 'runs' / name
    if args.prepared_run:
        state = read_json(directory / 'queue.json')
        if state.get('status') != 'awaiting_credentials':
            parser.error('--prepared-run requires an unstarted campaign awaiting credentials')
        name = directory.name
    logfile = directory / 'logs' / (name + '.nohup.log')
    command = [sys.executable, '-u', str(HERE / 'scheduler.py'), '--run-dir', str(directory),
               '--gpus', '0', '1', '--poll-seconds', str(args.poll_seconds),
               '--min-free-mib', str(args.min_free_mib), '--max-workers', str(args.max_workers)]
    if args.smoke_only:
        command.append('--smoke-only')
    display = f'nohup {shlex.join(command)} > {shlex.quote(str(logfile))} 2>&1 < /dev/null &'
    if args.dry_run:
        print(f'RUN_DIR={directory}\n{display}')
        return
    (directory / 'logs').mkdir(parents=True, exist_ok=bool(args.prepared_run))
    (directory / 'command.sh').write_text('# API credentials are inherited, never recorded.\n' + display + '\n')
    env = os.environ.copy()
    env.update(PYTHONHASHSEED='42', TZ='Asia/Shanghai')
    with logfile.open('w') as log:
        process = subprocess.Popen(['nohup', *command], cwd=ROOT, env=env, stdin=subprocess.DEVNULL,
                                   stdout=log, stderr=subprocess.STDOUT, start_new_session=True)
    (directory / 'pid').write_text(str(process.pid) + '\n')
    write_json(directory / 'launch.json', {'pid': process.pid, 'started_at': now(), 'command': command, 'log': str(logfile)})
    temporary = ROOT / 'runs' / ('.latest_identity.' + str(process.pid))
    temporary.symlink_to(name, target_is_directory=True)
    temporary.replace(ROOT / 'runs/latest_identity_confusion')
    print(f'SCHEDULER_PID={process.pid}\nRUN_DIR={directory}\nLOG_FILE={logfile}')
    print('Status: cat runs/latest_identity_confusion/queue.json')


if __name__ == '__main__':
    main()
