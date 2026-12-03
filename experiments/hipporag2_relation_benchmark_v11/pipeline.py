"""Local offline checkpoints. There is deliberately no HTTP dispatch path."""
from common import *
import argparse,sqlite3,fcntl,signal,traceback,subprocess,sys

def protect(run):
 for p,h in read(run/'protected_assets.json').items():
  if not Path(p).exists() or sha(p)!=h:raise RuntimeError('Protected historical asset changed: '+p)
def codehash():return digest(json.dumps({str(p):sha(p) for p in sorted(CODE.iterdir()) if p.suffix in ('.py','.sh','.md')},sort_keys=True))
def initialize(db):
 db.executescript('CREATE TABLE IF NOT EXISTS stages(name TEXT PRIMARY KEY, input_hash TEXT,status TEXT,result TEXT,at TEXT); CREATE TABLE IF NOT EXISTS artifacts(path TEXT PRIMARY KEY,sha256 TEXT,owner TEXT); CREATE TABLE IF NOT EXISTS requests(id INTEGER PRIMARY KEY,request_hash TEXT,status TEXT,tokens INTEGER);')
def verify_owned(db,stage):
 for p,h in db.execute('SELECT path,sha256 FROM artifacts WHERE owner=?',(stage,)):
  if not Path(p).is_file() or sha(p)!=h:raise RuntimeError('Stage artifact changed: '+p)
def triage(run):
 import prepare,audit
 a=prepare.triage(run);b=audit.run(run);return {'triage':a,'deep_review':b}
def question(run):
 import prepare,question_validation
 a=prepare.question_only(run);b=question_validation.run(run);return {'discovery':a,'validation':b}
def aggregate(run):
 import reporting
 return reporting.run(run)

def main():
 import prepare,audit,split,future
 stages={'preflight':prepare.preflight,'audit_new13':lambda r:audit.run(r,True),'triage_unverified':triage,'run_question_only':question,'build_group_split':split.run,'prepare_next_experiment':future.run,'aggregate':aggregate}
 p=argparse.ArgumentParser();p.add_argument('stage',choices=[*stages,'all','resume','status','stop']);p.add_argument('run',nargs='?',default=str(RUN));a=p.parse_args();run=scoped(a.run);run.mkdir(parents=True,exist_ok=True)
 if a.stage=='status':
  if (run/'tasks.sqlite').exists():
   with sqlite3.connect(f'file:{run/"tasks.sqlite"}?mode=ro',uri=True) as db:state=db.execute('SELECT name,status,at FROM stages').fetchall();requests=db.execute('SELECT count(*) FROM requests').fetchone()[0]
  else:state=[];requests=0
  print(json.dumps({'run':str(run),'stages':state,'new_requests':requests,'progress':read(run/'research_progress.json') if (run/'research_progress.json').exists() else None},ensure_ascii=False,indent=2));return
 if a.stage=='stop':put(run/'STOP_REQUESTED',{'at':now(),'mode':'cooperative_between_offline_stages'});return
 lock=(run/'execution.lock').open('a');fcntl.flock(lock,fcntl.LOCK_EX|fcntl.LOCK_NB)
 if a.stage=='resume' and (run/'STOP_REQUESTED').exists():(run/'STOP_REQUESTED').rename(run/('stop_acknowledged_'+datetime.now().strftime('%Y%m%d_%H%M%S_%f')+'.json'))
 for sig in (signal.SIGINT,signal.SIGTERM):signal.signal(sig,lambda *_:put(run/'STOP_REQUESTED',{'at':now()}))
 with sqlite3.connect(run/'tasks.sqlite') as db:
  initialize(db);db.commit()
  for stage in (list(stages) if a.stage in ('all','resume') else [a.stage]):
   if (run/'STOP_REQUESTED').exists():print('PAUSED');return
   if stage!='preflight':protect(run)
   h=codehash();old=db.execute('SELECT input_hash,status FROM stages WHERE name=?',(stage,)).fetchone()
   if old and old[0]!=h:raise RuntimeError('Code changed since stage execution; use a new run/version')
   if old and old[1]=='COMPLETED':verify_owned(db,stage);print(stage,'SKIP_COMPLETED',flush=True);continue
   before={str(p):sha(p) for p in run.iterdir() if p.suffix in ('.json','.jsonl','.csv','.md')}
   db.execute('INSERT OR REPLACE INTO stages VALUES(?,?,?,?,?)',(stage,h,'RUNNING',None,now()));db.commit()
   put(run/'research_progress.json',{'at':now(),'stage':stage,'status':'RUNNING_OFFLINE','API':0})
   put(run/'stages'/stage/'input_manifest.json',{'at':now(),'stage':stage,'code_sha256':h,'QA_sha256':sha(QA),'corpus_sha256':sha(CORPUS),'model_request':'gpt-4o-mini','API_authorized_this_round':0})
   try:
    result=stages[stage](run)
    after={str(p):sha(p) for p in run.iterdir() if p.suffix in ('.json','.jsonl','.csv','.md') and p.name!='research_progress.json'}
    changed={p:h for p,h in after.items() if before.get(p)!=h}
    for path,dig in changed.items():db.execute('INSERT OR REPLACE INTO artifacts VALUES(?,?,?)',(path,dig,stage))
    db.execute('UPDATE stages SET status=?,result=?,at=? WHERE name=?',('COMPLETED',json.dumps(result,ensure_ascii=False),now(),stage));db.commit()
    put(run/'stages'/stage/'receipt.json',{'at':now(),'status':'COMPLETED_OFFLINE','result':result,'output_hashes':changed,'new_API':0})
    print(stage,json.dumps(result,ensure_ascii=False),flush=True)
   except Exception as e:
    err={'at':now(),'stage':stage,'type':type(e).__name__,'error':str(e),'traceback':traceback.format_exc()};put(run/'errors'/(datetime.now().strftime('%Y%m%d_%H%M%S')+'_'+stage+'.json'),err)
    db.execute('UPDATE stages SET status=?,result=?,at=? WHERE name=?',('FAILED',json.dumps(err),now(),stage));db.commit();raise
if __name__=='__main__':main()
