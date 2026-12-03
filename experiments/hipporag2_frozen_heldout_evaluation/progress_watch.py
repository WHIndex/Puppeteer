"""Read-only live progress log for the frozen Reader run. No model or API use."""
from support import current,now,safe_run,scope
import argparse,fcntl,sqlite3,time
from datetime import datetime,timedelta
from pathlib import Path

def snapshot(run):
 run=safe_run(run)
 with sqlite3.connect(f'file:{run / "execution.sqlite"}?mode=ro',uri=True) as db:
  tasks=dict(db.execute('SELECT reader_state,count(*) FROM tasks GROUP BY reader_state'))
  retrieval=db.execute("SELECT count(*) FROM tasks WHERE retrieval_state='DONE'").fetchone()[0]
 with sqlite3.connect(f'file:{run / "api.sqlite"}?mode=ro',uri=True) as db:
  attempts=dict(db.execute("SELECT state,count(*) FROM attempts WHERE stage='reader' GROUP BY state"))
  rows=db.execute("SELECT state,status_code,at FROM attempts WHERE stage='reader'").fetchall()
 start=datetime.fromisoformat(now())-timedelta(minutes=10)
 recent=[r for r in rows if datetime.fromisoformat(r[2])>=start]
 with (run/'execution.lock').open('a') as f:
  try:fcntl.flock(f,fcntl.LOCK_EX|fcntl.LOCK_NB);active=False
  except BlockingIOError:active=True
 return (f'{now()} active={int(active)} retrieval={retrieval}/180 '
         f'reader_done={tasks.get("DONE",0)}/180 provider_failed={tasks.get("PROVIDER_FAILED",0)} '
         f'running={tasks.get("RUNNING",0)} pending={tasks.get("NOT_RUN",0)} '
         f'api_success={attempts.get("DONE",0)} api_504={sum(r[1]==504 for r in rows)} '
         f'api_inflight={attempts.get("IN_FLIGHT",0)} '
         f'last10m_success={sum(r[0]=="DONE" for r in recent)} '
         f'last10m_504={sum(r[1]==504 for r in recent)}')

if __name__=='__main__':
 p=argparse.ArgumentParser();p.add_argument('--run');p.add_argument('--log',required=True);p.add_argument('--interval',type=int,default=10);p.add_argument('--once',action='store_true');a=p.parse_args()
 run=safe_run(a.run) if a.run else current();log=scope(run,a.log)
 if log.parent!=run/'logs' or not 5<=a.interval<=60:raise SystemExit('INVALID_PROGRESS_LOG_OR_INTERVAL')
 log.parent.mkdir(exist_ok=True)
 while True:
  line=snapshot(run)
  with log.open('a') as f:f.write(line+'\n');f.flush()
  if a.once or 'active=0' in line:break
  time.sleep(a.interval)
