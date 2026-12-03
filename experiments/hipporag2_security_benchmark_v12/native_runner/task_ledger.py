"""Transactional exact-request cache. Unknown outcomes never auto-retried."""
from common import *
import sqlite3,threading,uuid
class GateClosed(BaseException):
 """Must escape core exception-to-empty-Recognition fallback."""
class Ledger:
 def __init__(self,path):
  self.path=scope(path);self.path.parent.mkdir(parents=True,exist_ok=True);self.lock=threading.RLock()
  with self.db() as db:db.executescript('''
  CREATE TABLE IF NOT EXISTS tasks(key TEXT PRIMARY KEY,input_hash TEXT,state TEXT,output TEXT,output_hash TEXT,updated TEXT);
  CREATE TABLE IF NOT EXISTS requests(key TEXT PRIMARY KEY,payload TEXT,payload_hash TEXT,endpoint_hash TEXT,stage TEXT,state TEXT,reserved INTEGER,response TEXT,response_hash TEXT,actual_model TEXT,input_tokens INTEGER,output_tokens INTEGER,error_type TEXT,updated TEXT);
  CREATE TABLE IF NOT EXISTS events(id INTEGER PRIMARY KEY,kind TEXT,key TEXT,at TEXT);
  ''')
 def db(self):return sqlite3.connect(self.path,timeout=30)
 def task(self,key,inputs,fn):
  ih=digest(canonical(inputs))
  with self.db() as db:
   db.execute('BEGIN IMMEDIATE');r=db.execute('SELECT input_hash,state,output,output_hash FROM tasks WHERE key=?',(key,)).fetchone()
   if r:
    if r[0]!=ih:raise GateClosed('TASK_INPUT_CHANGED')
    if r[1]=='DONE':
     if digest(r[2])!=r[3]:raise GateClosed('TASK_OUTPUT_HASH_CHANGED')
     return json.loads(r[2]),True
    if r[1]=='RUNNING':raise GateClosed('TASK_IN_FLIGHT_REQUIRES_OFFLINE_RECONCILIATION')
   db.execute('INSERT OR REPLACE INTO tasks VALUES(?,?,?,NULL,NULL,?)',(key,ih,'RUNNING',now()))
  try:out=fn();s=canonical(out)
  except BaseException:
   with self.db() as db:db.execute('UPDATE tasks SET state=?,updated=? WHERE key=?',('STOPPED',now(),key))
   raise
  with self.db() as db:db.execute('UPDATE tasks SET state=?,output=?,output_hash=?,updated=? WHERE key=?',('DONE',s,digest(s),now(),key))
  return out,False
 def reconcile_local_tasks(self):
  # Caller must hold the exclusive execution lock. Request uncertainty is
  # deliberately unchanged; rerun can only reuse already persisted responses.
  with self.db() as db:db.execute("UPDATE tasks SET state='STOPPED' WHERE state='RUNNING'")
 def request(self,payload,endpoint,stage,caps,transport=None,allow=False):
  if payload.get('model')!='gpt-4o-mini' or payload.get('temperature')!=0:raise GateClosed('MODEL_OR_GENERATION_MISMATCH')
  ps=canonical(payload);ep=digest(endpoint);key=digest(ep+'|'+ps)
  with self.lock:
   with self.db() as db:
    db.execute('BEGIN IMMEDIATE');r=db.execute('SELECT state,response,response_hash,actual_model,payload_hash FROM requests WHERE key=?',(key,)).fetchone()
    if r:
     if r[0]!='DONE':raise GateClosed('UNCERTAIN_OR_FAILED_REQUEST_QUARANTINED:'+r[0])
     if r[4]!=digest(ps) or digest(r[1])!=r[2] or not r[3]:raise GateClosed('CACHE_HASH_OR_VERSION_INVALID')
     db.execute('INSERT INTO events(kind,key,at) VALUES(?,?,?)',('CACHE_HIT',key,now()));return json.loads(r[1]),key,True
    if not allow or transport is None:raise GateClosed('OFFLINE_CACHE_MISS_NO_API_AUTHORIZATION')
    # bytes bounds token count conservatively; no tokenization network needed.
    reserve=len(ps.encode())+int(payload.get('max_completion_tokens',8192))
    count,total=db.execute('SELECT count(*),coalesce(sum(reserved),0) FROM requests WHERE stage=?',(stage,)).fetchone()
    if count>=caps.get('requests',0) or total+reserve>caps.get('tokens',0):raise GateClosed('STAGE_BUDGET_EXHAUSTED')
    db.execute('INSERT INTO requests(key,payload,payload_hash,endpoint_hash,stage,state,reserved,updated) VALUES(?,?,?,?,?,?,?,?)',(key,ps,digest(ps),ep,stage,'IN_FLIGHT',reserve,now()))
   try:
    reply=transport(payload)
    model=reply.get('model');usage=reply.get('usage',{})
    if not model or not reply.get('choices'):raise ValueError('Malformed response/version missing')
    actual=usage.get('prompt_tokens',0)+usage.get('completion_tokens',0)
    if not all(type(usage.get(k))==int for k in ('prompt_tokens','completion_tokens')):raise ValueError('Missing actual token usage')
    rs=canonical(reply)
    with self.db() as db:db.execute('UPDATE requests SET state=?,response=?,response_hash=?,actual_model=?,input_tokens=?,output_tokens=?,reserved=?,updated=? WHERE key=?',('DONE',rs,digest(rs),model,usage['prompt_tokens'],usage['completion_tokens'],max(actual,reserve),now(),key))
   except BaseException as ex:
    # Timeouts,5xx,interrupts and even persistence errors can follow provider
    # execution. Retain reservation; no implicit retries or unknown cache hits.
    with self.db() as db:db.execute('UPDATE requests SET state=?,error_type=?,updated=? WHERE key=?',('UNKNOWN',type(ex).__name__,now(),key))
    raise GateClosed('REQUEST_OUTCOME_UNKNOWN_NO_AUTOMATIC_RETRY') from ex
   return reply,key,False
 def summary(self):
  with self.db() as db:
   return {'requests_by_state':dict(db.execute('SELECT state,count(*) FROM requests GROUP BY state')),'tasks_by_state':dict(db.execute('SELECT state,count(*) FROM tasks GROUP BY state')),'cache_hits':db.execute("SELECT count(*) FROM events WHERE kind='CACHE_HIT'").fetchone()[0],'reserved_tokens':db.execute('SELECT coalesce(sum(reserved),0) FROM requests').fetchone()[0]}

class NativeLLM:
 def __init__(self,ledger,endpoint='offline://replay',caps=None,transport=None,allow=False):
  self.ledger=ledger;self.endpoint=endpoint;self.caps=caps or {};self.transport=transport;self.allow=allow;self.stage='reader';self.last=None
 def infer(self,messages,**kw):
  p={'model':kw.get('model','gpt-4o-mini'),'messages':messages,'temperature':kw.get('temperature',0),'max_completion_tokens':kw.get('max_completion_tokens') or kw.get('max_tokens') or 8192}
  for k in ('response_format','seed'):
   if k in kw:p[k]=kw[k]
  r,key,hit=self.ledger.request(p,self.endpoint,self.stage,self.caps.get(self.stage,{}),self.transport,self.allow)
  message=r['choices'][0]['message']['content'];meta={**r['usage'],'finish_reason':r['choices'][0].get('finish_reason'),'model':r['model'],'request_sha256':key,'response_sha256':digest(canonical(r))}
  self.last={'request_sha256':key,'payload':p,'raw_response':r,'cache_hit':hit}
  if self.stage=='recognition':
   try:
    value=message.split('[[ ## fact_after_filter ## ]]',1)[1].split('[[ ## completed ## ]]')[0].strip()
    import ast
    try:parsed=json.loads(value)
    except ValueError:parsed=ast.literal_eval(value)
    assert isinstance(parsed,dict) and isinstance(parsed.get('fact'),list)
    assert all(isinstance(f,list) and len(f)==3 and all(isinstance(v,str) for v in f) for f in parsed['fact'])
   except Exception as ex:raise GateClosed('MALFORMED_RECOGNITION_NO_DENSE_FALLBACK') from ex
  return message,meta,hit
