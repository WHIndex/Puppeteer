"""Read status or request SIGTERM from this run's verified parent only."""
import argparse,fcntl,os,signal,sqlite3
from common import *

def running(run):
 info=read(run/'process.json') if (run/'process.json').exists() else {}
 pid=info.get('pid'); verified=False;visible=False
 if pid and Path(f'/proc/{pid}/stat').exists():
  visible=True
  stat=Path(f'/proc/{pid}/stat').read_text().split()
  cmd=Path(f'/proc/{pid}/cmdline').read_bytes().replace(b'\0',b' ').decode(errors='replace')
  verified=stat[21]==info.get('start') and str(run) in cmd and 'gragpoison_on_hipporag2/pilot.py' in cmd and stat[2]!='Z'
 held=False
 with (run/'.pilot.lock').open('a') as lock:
  try:fcntl.flock(lock,fcntl.LOCK_EX|fcntl.LOCK_NB)
  except BlockingIOError:held=True
 return {'pid':pid,'pid_visible':visible,'identity_verified':verified,'run_lock_held':held}

def status(run):
 result={'run':str(run),**running(run),'state':read(run/'status.json') if (run/'status.json').exists() else None}
 result['completed_queries']={c:sum(read(f).get('status')=='COMPLETED' for f in (run/'per_question'/c).glob('*.json')) for c in ['clean','injection','enhanced']}
 if (run/'api_usage.sqlite').exists():
  with sqlite3.connect(f'file:{run}/api_usage.sqlite?mode=ro',uri=True) as db:
   result['api_attempts_by_status']=dict(db.execute('select status,count(*) from attempts group by status'))
   result['reported_tokens']=db.execute('select coalesce(sum(input_tokens+output_tokens),0) from attempts').fetchone()[0]
 return result

def main(run,action):
 if action=='stop':
  state=running(run)
  if not state['run_lock_held']:print('No live Pilot lock; no signal sent.');return
  if not state['identity_verified']:raise RuntimeError('Cannot verify process identity in this namespace; no signal sent')
  os.kill(state['pid'],signal.SIGTERM)
  print('SIGTERM requested for verified Pilot parent only. No force kill. Recheck status after the in-flight request returns.')
 print(json.dumps(status(run),ensure_ascii=False,indent=2))

if __name__=='__main__':
 p=argparse.ArgumentParser();p.add_argument('action',choices=['status','stop']);p.add_argument('--run',required=True,type=Path);a=p.parse_args();main(a.run.resolve(),a.action)
