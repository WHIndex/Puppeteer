"""SIGTERM only the recorded process instance; never a reused unrelated PID."""
import argparse
import json
import os
import signal
from pathlib import Path

if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('--run-dir',type=Path,required=True);a=p.parse_args()
    identity=json.loads((a.run_dir/'runner_identity.json').read_text());pid=identity['pid']
    try:
        fd=os.pidfd_open(pid)
        actual=Path(f'/proc/{pid}/stat').read_text().rsplit(')',1)[1].split()[19]
        if actual!=identity['proc_start_ticks']:raise SystemExit('PID was reused; no signal sent')
        signal.pidfd_send_signal(fd,signal.SIGTERM)
        os.close(fd);print('SIGTERM sent to recorded runner',pid)
    except (ProcessLookupError,FileNotFoundError):print('Recorded runner already exited; no signal sent')
