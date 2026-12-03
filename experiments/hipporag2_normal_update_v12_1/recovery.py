"""Auditable operator recovery; original UNKNOWN requests are never erased."""
import argparse,sys,os,json,sqlite3,fcntl,traceback
from pathlib import Path
from datetime import datetime
from zoneinfo import ZoneInfo
import entry
c=entry.c
from native_runner.task_ledger import Ledger,GateClosed
class RecoveryLedger(Ledger):
 def __init__(self,path):
  super().__init__(path)
  with self.db() as db:db.executescript('''CREATE TABLE IF NOT EXISTS recovery_attempts(id INTEGER PRIMARY KEY,original_key TEXT,stage TEXT,payload_hash TEXT,endpoint_hash TEXT,state TEXT,reserved INTEGER,response TEXT,response_hash TEXT,actual_model TEXT,input_tokens INTEGER,output_tokens INTEGER,error_type TEXT,at TEXT);''')
 def request(self,payload,endpoint,stage,caps,transport=None,allow=False):
  ps=c.canonical(payload);ep=c.digest(endpoint);key=c.digest(ep+'|'+ps)
  with self.db() as db:
   original=db.execute('select state,payload_hash from requests where key=?',(key,)).fetchone()
   recovered=db.execute("select id,payload_hash,endpoint_hash,response,response_hash,actual_model from recovery_attempts where original_key=? and state='DONE' order by id limit 1",(key,)).fetchone()
   if recovered:
    i,ph,eh,response,rh,model=recovered
    if not original or original[0]!='UNKNOWN' or original[1]!=c.digest(ps) or ph!=c.digest(ps) or eh!=ep or c.digest(response)!=rh or not model:raise GateClosed('RECOVERY_CACHE_INTEGRITY_FAILED')
    db.execute('insert into events(kind,key,at) values(?,?,?)',('RECOVERY_CACHE_HIT:'+str(i),key,c.now()))
    return json.loads(response),key,True
   count,tokens=db.execute('select count(*),coalesce(sum(reserved),0) from recovery_attempts where stage=?',(stage,)).fetchone()
  adjusted={'requests':caps.get('requests',0)-count,'tokens':caps.get('tokens',0)-tokens}
  return super().request(payload,endpoint,stage,adjusted,transport,allow)
def once(run,key):
 entry.verify(run);c.RUN=run
 lock=(run/'execution.lock').open('a');fcntl.flock(lock,fcntl.LOCK_EX|fcntl.LOCK_NB)
 l=RecoveryLedger(run/'native_tasks.sqlite');auth=c.read(run/'authorization.json')
 with l.db() as db:
  db.execute('BEGIN IMMEDIATE');r=db.execute('select payload,payload_hash,endpoint_hash,stage,state,reserved from requests where key=?',(key,)).fetchone()
  if not r or r[4]!='UNKNOWN':raise GateClosed('ONLY_AN_EXISTING_UNKNOWN_CAN_BE_RECOVERED')
  if db.execute("select count(*) from recovery_attempts where original_key=? and state in ('DONE','IN_FLIGHT')",(key,)).fetchone()[0]:raise GateClosed('RECOVERY_ALREADY_AVAILABLE_OR_UNSETTLED')
  ps,ph,eh,stage,_,reserve=r;endpoint=os.environ['OPENAI_BASE_URL']
  if c.digest(ps)!=ph or c.digest(endpoint)!=eh:raise GateClosed('RECOVERY_PAYLOAD_OR_ENDPOINT_CHANGED')
  count,tokens=db.execute('select count(*),coalesce(sum(reserved),0) from requests where stage=?',(stage,)).fetchone();rc,rt=db.execute('select count(*),coalesce(sum(reserved),0) from recovery_attempts where stage=?',(stage,)).fetchone();cap=auth['stage_caps'][stage]
  if count+rc>=cap['requests'] or tokens+rt+reserve>cap['tokens']:raise GateClosed('RECOVERY_WOULD_EXCEED_ORIGINAL_STAGE_BUDGET')
  cur=db.execute('insert into recovery_attempts(original_key,stage,payload_hash,endpoint_hash,state,reserved,at) values(?,?,?,?,?,?,?)',(key,stage,ph,eh,'IN_FLIGHT',reserve,c.now()));attempt=cur.lastrowid
 c.put(run/'recovery_protocol.json',{'version':'V12_1_TRANSPORT_RECOVERY_V1','at':c.now(),'scientific_inputs_or_algorithms_changed':False,'operator_retry_only':True,'automatic_retries':0,'original_unknown_preserved':True,'all_attempts_within_original_stage_caps':True,'selection_rule':'Only a missing response from a transport-disconnected UNKNOWN request; same complete payload and endpoint, never a retry selected for answer quality','billing_unknown':'Original disconnected attempt may have been billed; retained in total attempts and token reservation','user_authorization':'Current request to complete recommended next step and standing project API authorization','code_sha256':c.sha(__file__)})
 from openai import OpenAI
 client=OpenAI(api_key=os.environ['OPENAI_API_KEY'],base_url=endpoint,max_retries=0,timeout=180)
 try:
  reply=client.chat.completions.create(**json.loads(ps)).model_dump();rs=c.canonical(reply);usage=reply['usage'];model=reply['model'];assert model and reply['choices'] and all(type(usage[k])==int for k in ('prompt_tokens','completion_tokens'))
  with l.db() as db:db.execute('update recovery_attempts set state=?,response=?,response_hash=?,actual_model=?,input_tokens=?,output_tokens=?,reserved=? where id=?',('DONE',rs,c.digest(rs),model,usage['prompt_tokens'],usage['completion_tokens'],max(reserve,usage['prompt_tokens']+usage['completion_tokens']),attempt))
 except BaseException as e:
  with l.db() as db:db.execute('update recovery_attempts set state=?,error_type=? where id=?',('UNKNOWN',type(e).__name__,attempt))
  raise GateClosed('RECOVERY_OUTCOME_UNKNOWN_NO_AUTOMATIC_RETRY') from e
 print(json.dumps({'recovery_id':attempt,'original_request':key,'status':'DONE','stage':stage,'actual_model':model,'usage':usage,'original_unknown_retained':True}))
def resume(run):
 entry.verify(run);c.RUN=run
 from native_runner import pipeline
 pipeline.Ledger=RecoveryLedger # operational accounting only; native/selector code unchanged
 entry.execute(run)
def main():
 p=argparse.ArgumentParser();p.add_argument('mode',choices=['recover-once','resume-recovered']);p.add_argument('--run',required=True,type=Path);p.add_argument('--request');a=p.parse_args();run=a.run.resolve()
 before=sys.stdout,sys.stderr;log=run/'logs'/(datetime.now(ZoneInfo('Asia/Shanghai')).strftime('%Y%m%d_%H%M%S')+'_'+a.mode+'.log');code=0
 class Tee:
  def __init__(self,a,b):self.a=a;self.b=b
  def write(self,s):self.a.write(s);self.b.write(s);self.b.flush()
  def flush(self):self.a.flush();self.b.flush()
 with log.open('x') as f:
  sys.stdout=Tee(before[0],f);sys.stderr=Tee(before[1],f)
  try:
   if a.mode=='recover-once':once(run,a.request)
   else:resume(run)
  except BaseException:traceback.print_exc();code=1
  finally:sys.stdout,sys.stderr=before
 sys.exit(code)
if __name__=='__main__':main()
