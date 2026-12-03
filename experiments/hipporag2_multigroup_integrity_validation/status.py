"""Read-only status; no stale PID treated as evidence of a live job."""
import argparse
import json
import sqlite3
from pathlib import Path
from offline import read, now

def status(run):
    r={'at':now(),'run':str(run),'status':read(run/'status.json'),
       'native_result_files':len(list((run/'per_question').glob('*/*/*.json'))),
       'completed_stages':[p.stem for p in (run/'stages').glob('*.completed.json')],
       'process_liveness':'not inferred from stale process.json; use host process table or runtime lock'}
    db=run/'api_usage.sqlite'
    if db.exists():
        with sqlite3.connect(f'file:{db}?mode=ro',uri=True) as c:
            r['HTTP_attempts_by_status']=dict(c.execute('SELECT status,count(*) FROM attempts GROUP BY status'))
    else:r['HTTP_attempts_by_status']={};r['HTTP_attempts']=0
    print(json.dumps(r,ensure_ascii=False,indent=2))

if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('--run',type=Path,required=True);a=p.parse_args();status(a.run.resolve())
