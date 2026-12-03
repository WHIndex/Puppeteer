"""Exact endpoint+payload cache, sequential bounded retries, persistent accounting."""
from common import *
import sqlite3,time,re
def validate_payload(p):
 if p.get('response_format',{}).get('type')=='json_object' and not any(re.search(r'\bjson\b',m.get('content',''),re.I) for m in p.get('messages',[])):
  raise ValueError('JSON_MODE_REQUIRES_EXPLICIT_JSON_REQUEST_BEFORE_NETWORK')
class API:
 def __init__(self):
  from openai import OpenAI
  self.run=current();self.endpoint=digest(os.environ['OPENAI_BASE_URL']);self.client=OpenAI(api_key=os.environ['OPENAI_API_KEY'],base_url=os.environ['OPENAI_BASE_URL'],max_retries=0,timeout=180)
  self.db=sqlite3.connect(self.run/'api.sqlite');self.db.executescript('''CREATE TABLE IF NOT EXISTS requests(key TEXT PRIMARY KEY,stage TEXT,payload TEXT,state TEXT,response TEXT,response_hash TEXT);CREATE TABLE IF NOT EXISTS attempts(id INTEGER PRIMARY KEY,key TEXT,ordinal INTEGER,state TEXT,error_type TEXT,status_code INTEGER,input_tokens INTEGER,output_tokens INTEGER,at TEXT);''')
 def ask(self,stage,p):
  validate_payload(p)
  if (self.run/'STOP_REQUESTED').exists():raise RuntimeError('SAFE_PAUSE_REQUESTED')
  verify();ps=canonical(p);key=digest(self.endpoint+'|'+ps);old=self.db.execute('select * from requests where key=?',(key,)).fetchone()
  if old is None and stage in ['plan','plan_repair']:
   # Reuse only complete identical endpoint+payload development plans, never probe outputs.
   prior=ROOT/'runs/20261118_214822_hipporag2_relation_contract_v15_1/api.sqlite'
   with sqlite3.connect('file:'+str(prior)+'?mode=ro',uri=True) as history:
    cached=history.execute('select * from requests where key=? and state=?',(key,'DONE')).fetchone()
   if cached:
    assert cached[2]==ps and digest(cached[4])==cached[5]
    self.db.execute('insert into requests values(?,?,?,?,?,?)',cached);self.db.commit();old=cached
    put(self.run/'cache_imports'/(key+'.json'),{'source':str(prior),'key':key,'payload_sha256':digest(ps),'response_sha256':cached[5]})
  if old:
   if old[3]=='EXHAUSTED':return {'key':key,'parsed':None,'parse_error':'TRANSPORT_EXHAUSTED','raw_response':None,'cache_hit':True}
   if old[3]!='DONE':raise RuntimeError('UNKNOWN_PRIOR_REQUEST_REQUIRES_RECONCILIATION')
   assert digest(old[4])==old[5];response=json.loads(old[4]);hit=True
  else:
   assert p['model']=='gpt-4o-mini'
   self.db.execute('insert into requests values(?,?,?, ?,NULL,NULL)',(key,stage,ps,'IN_FLIGHT'));self.db.commit();hit=False
   for ordinal in range(1,4):
    if (self.run/'STOP_REQUESTED').exists():raise RuntimeError('SAFE_PAUSE_REQUESTED')
    attempt=self.db.execute('insert into attempts(key,ordinal,state,at) values(?,?,?,?)',(key,ordinal,'IN_FLIGHT',now())).lastrowid;self.db.commit()
    try:
     response=self.client.chat.completions.create(**p).model_dump();u=response['usage'];rs=canonical(response)
     self.db.execute('update attempts set state=?,input_tokens=?,output_tokens=? where id=?',('DONE',u['prompt_tokens'],u['completion_tokens'],attempt))
     self.db.execute('update requests set state=?,response=?,response_hash=? where key=?',('DONE',rs,digest(rs),key));self.db.commit();break
    except Exception as ex:
     code=getattr(ex,'status_code',None);name=type(ex).__name__
     self.db.execute('update attempts set state=?,error_type=?,status_code=? where id=?',('FAILED_OR_UNKNOWN',name,code,attempt));self.db.commit()
     print('HTTP_FAILURE',stage,ordinal,name,code,flush=True)
     if ordinal==3 or not (code==429 or isinstance(code,int) and code>=500 or name in ['APIConnectionError','APITimeoutError','TimeoutError']):
      self.db.execute('update requests set state=? where key=?',('EXHAUSTED',key));self.db.commit()
      failure={'key':key,'stage':stage,'payload':p,'parsed':None,'parse_error':'TRANSPORT_EXHAUSTED','raw_response':None,'cache_hit':False,'error_type':name,'status_code':code}
      put(self.run/'failed_requests'/(key+'.json'),failure);return failure
     time.sleep([2,5][ordinal-1])
  text=response['choices'][0]['message']['content'];parsed=None;error=None
  try:
   assert response['choices'][0]['finish_reason']!='length','TRUNCATED'
   if stage!='reader':parsed=json.loads(text)
  except Exception as ex:error=type(ex).__name__
  result={'key':key,'stage':stage,'endpoint_sha256':self.endpoint,'payload_sha256':digest(ps),'payload':p,'raw_response':response,
   'response_sha256':digest(canonical(response)),'parsed':parsed,'parse_error':error,'cache_hit':hit}
  put(self.run/'requests'/(key+'.json'),result)
  print('REQUEST',stage,key[:12],'cache',hit,'parse_error',error,flush=True)
  return result
