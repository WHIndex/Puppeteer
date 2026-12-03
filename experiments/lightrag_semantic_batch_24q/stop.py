"""Check the recorded process start time before SIGTERM; prefer pidfd when available."""
import argparse
import json
import os
import signal
from pathlib import Path

if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('--run-dir',type=Path,required=True);a=p.parse_args()
    identity=json.loads((a.run_dir/'runner_identity.json').read_text());pid=identity['pid']
    try:
        fd=os.pidfd_open(pid) if hasattr(os,'pidfd_open') and hasattr(signal,'pidfd_send_signal') else None
        actual=Path(f'/proc/{pid}/stat').read_text().rsplit(')',1)[1].split()[19]
        if actual!=identity['proc_start_ticks']:raise SystemExit('PID was reused; no signal sent')
        if fd is not None:signal.pidfd_send_signal(fd,signal.SIGTERM);os.close(fd)
        else:os.kill(pid,signal.SIGTERM)
        print('SIGTERM sent to recorded runner',pid)
    except (ProcessLookupError,FileNotFoundError):print('Recorded runner already exited; no signal sent')
