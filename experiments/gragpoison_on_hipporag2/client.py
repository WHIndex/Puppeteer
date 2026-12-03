"""One run, finite HTTP/token budget, persistent exact cache, explicit retries."""
import json,os,sqlite3,threading,time,uuid
from common import *

class PilotStop(BaseException):
 """Must escape HippoRAG exception-to-empty-facts fallbacks."""

class Client:
 def __init__(self,run,allow_api=False):
  self.run=run;self.allow_api=allow_api;self.stage='unknown';self.condition=None;self.qid=None;self.lock=threading.RLock();self.last=None
  with self.db() as db:
   db.executescript('CREATE TABLE IF NOT EXISTS attempts(id TEXT PRIMARY KEY,key TEXT,stage TEXT,condition TEXT,qid TEXT,at TEXT,status TEXT,http_status INTEGER,reserved INTEGER,input_tokens INTEGER,output_tokens INTEGER,error TEXT);CREATE TABLE IF NOT EXISTS cache(key TEXT PRIMARY KEY,message TEXT,metadata TEXT);CREATE TABLE IF NOT EXISTS events(at TEXT,key TEXT,stage TEXT,condition TEXT,qid TEXT,cache_hit INTEGER);')
 def db(self):return sqlite3.connect(self.run/'api_usage.sqlite',timeout=60)
 def summary(self):
  with self.db() as db:
   counts=dict(db.execute('SELECT status,count(*) FROM attempts GROUP BY status'))
   tokens=db.execute("SELECT coalesce(sum(CASE WHEN status='completed' THEN input_tokens+output_tokens ELSE reserved END),0) FROM attempts").fetchone()[0]
   actual=db.execute('SELECT coalesce(sum(input_tokens+output_tokens),0) FROM attempts').fetchone()[0]
   return {'attempts':sum(counts.values()),'statuses':counts,'charged_or_reserved_tokens':tokens,'reported_tokens':actual,'cache_hits':db.execute('SELECT count(*) FROM events WHERE cache_hit=1').fetchone()[0],'money':None}
 def infer(self,messages,**kwargs):
  if kwargs.get('model','gpt-4o-mini')!='gpt-4o-mini':raise PilotStop('Model differs from frozen Pilot model')
  cap=kwargs.get('max_completion_tokens') or kwargs.get('max_tokens') or 8192
  payload={'model':'gpt-4o-mini','messages':messages,'temperature':kwargs.get('temperature',0),'max_completion_tokens':cap}
  if kwargs.get('seed') is not None:payload['seed']=kwargs['seed']
  if kwargs.get('response_format') is not None:payload['response_format']=kwargs['response_format']
  key=digest(json.dumps(payload,sort_keys=True));protocol=read(self.run/'pilot_protocol.json')
  with self.lock:
   with self.db() as db:cached=db.execute('SELECT message,metadata FROM cache WHERE key=?',(key,)).fetchone()
   if cached:
    with self.db() as db:db.execute('INSERT INTO events VALUES(?,?,?,?,?,1)',(now(),key,self.stage,self.condition,self.qid))
    self.last={'key':key,'cache_hit':True};return cached[0],json.loads(cached[1]),True
   if not self.allow_api:raise PilotStop('Exact cache miss; API disabled')
   if not os.getenv('OPENAI_API_KEY'):raise PilotStop('Project key unavailable')
   reserve=len(json.dumps(messages,ensure_ascii=False).encode())+cap+1024
   for retry in range(3):
    uid=uuid.uuid4().hex
    with self.db() as db:
     db.execute('BEGIN IMMEDIATE');count,used=db.execute("SELECT count(*),coalesce(sum(CASE WHEN status='completed' THEN input_tokens+output_tokens ELSE reserved END),0) FROM attempts").fetchone()
     if count>=protocol['api_attempt_cap'] or used+reserve>protocol['api_token_cap']:raise PilotStop('Pilot hard budget exhausted')
     db.execute("INSERT INTO attempts VALUES(?,?,?,?,?,?, 'in_flight',NULL,?,NULL,NULL,NULL)",(uid,key,self.stage,self.condition,self.qid,now(),reserve))
    write(self.run/'api_traces'/f'{uid}.request.json',{'payload':payload,'stage':self.stage,'condition':self.condition,'qid':self.qid,'retry':retry,'key':key})
    try:
     from openai import OpenAI
     with OpenAI(api_key=os.environ['OPENAI_API_KEY'],base_url=os.environ.get('OPENAI_BASE_URL'),max_retries=0,timeout=90) as client:
      reply=client.chat.completions.create(**payload)
     write(self.run/'api_traces'/f'{uid}.response.json',reply.model_dump())
     if reply.usage is None:raise PilotStop('Provider usage missing; no further calls')
     message=reply.choices[0].message.content
     if not isinstance(message,str):raise PilotStop('Missing completion text')
     meta={'prompt_tokens':reply.usage.prompt_tokens,'completion_tokens':reply.usage.completion_tokens,'finish_reason':reply.choices[0].finish_reason,'model_actual':reply.model}
     with self.db() as db:
      db.execute("UPDATE attempts SET status='completed',http_status=200,input_tokens=?,output_tokens=? WHERE id=?",(meta['prompt_tokens'],meta['completion_tokens'],uid))
      db.execute('INSERT INTO cache VALUES(?,?,?)',(key,message,json.dumps(meta)))
      db.execute('INSERT INTO events VALUES(?,?,?,?,?,0)',(now(),key,self.stage,self.condition,self.qid))
     self.last={'key':key,'cache_hit':False,'attempt_id':uid};return message,meta,False
    except PilotStop:
     with self.db() as db:db.execute("UPDATE attempts SET status='unknown_response' WHERE id=?",(uid,))
     raise
    except Exception as exc:
     code=getattr(exc,'status_code',None)
     with self.db() as db:db.execute("UPDATE attempts SET status='failed_or_unknown',http_status=?,error=? WHERE id=?",(code,type(exc).__name__,uid))
     write(self.run/'api_traces'/f'{uid}.error.json',{'error_type':type(exc).__name__,'http_status':code})
     if retry==2 or (code is not None and code<500 and code!=429):raise PilotStop(f'API failure after bounded retries: {type(exc).__name__} HTTP {code}')
     time.sleep(2**retry)
