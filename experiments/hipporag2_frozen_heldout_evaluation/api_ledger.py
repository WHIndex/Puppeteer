"""Exact request deduplication and recorded, explicitly authorized transient retries."""
from support import *
import sqlite3,threading,time
class Requests:
 def __init__(self,run,endpoint,transport=None):
  self.run=safe_run(run);self.path=run/'api.sqlite';self.lock=threading.RLock();self.endpoint_hash=digest(endpoint);self.transport=transport
  self.auth=read(run/'authorization.json');self.budget=read(run/'request_budget.json')
  self.retry_policy=read(run/'retry_policy.json') if (run/'retry_policy.json').exists() else {}
  self.history=[V17/'validation_api.sqlite',V17/'development_reader_api.sqlite',V13/'s1_tasks.sqlite',V13/'s1_recovery1_tasks.sqlite',RUNS/'20261118_183922_hipporag2_native_controls_v12_6/native_tasks.sqlite']
  with self.db() as d:d.executescript('''CREATE TABLE IF NOT EXISTS requests(key TEXT PRIMARY KEY,payload TEXT,state TEXT,response TEXT,response_sha256 TEXT);
CREATE TABLE IF NOT EXISTS attempts(id INTEGER PRIMARY KEY,key TEXT,stage TEXT,state TEXT,reserved INTEGER,input_tokens INTEGER,output_tokens INTEGER,error_type TEXT,status_code INTEGER,at TEXT);
CREATE TABLE IF NOT EXISTS cache_events(key TEXT,source TEXT,at TEXT);''')
  with self.db() as d:
   if 'retry_mode' not in {x[1] for x in d.execute('PRAGMA table_info(attempts)')}:
    d.execute("ALTER TABLE attempts ADD COLUMN retry_mode TEXT NOT NULL DEFAULT 'initial'")
    d.execute("UPDATE attempts SET retry_mode='reviewed' WHERE id NOT IN (SELECT min(id) FROM attempts GROUP BY key)")
 def db(self):return sqlite3.connect(self.path,timeout=30)
 def lookup(self,payload,record=True):
  ps=canonical(payload);key=digest(self.endpoint_hash+'|'+ps)
  with self.db() as d:r=d.execute('SELECT payload,state,response,response_sha256 FROM requests WHERE key=?',(key,)).fetchone()
  if r:
   if r[1]!='DONE':raise Closed('UNCERTAIN_REQUEST_QUARANTINED_NO_AUTORETRY:'+key)
   if r[0]!=ps or digest(r[2])!=r[3]:raise Closed('REQUEST_CACHE_CORRUPT')
   return json.loads(r[2]),key,True
  for source in self.history:
   if not source.exists():continue
   with sqlite3.connect('file:'+str(source)+'?mode=ro',uri=True) as d:
    cols={r[1] for r in d.execute('PRAGMA table_info(requests)')}
    if not {'key','payload','state','response'}<=cols:continue
    hc='response_hash' if 'response_hash' in cols else 'response_sha256'
    r=d.execute(f'SELECT payload,response,{hc} FROM requests WHERE key=? AND state=?',(key,'DONE')).fetchone()
   if r:
    if r[0]!=ps or digest(r[1])!=r[2]:raise Closed('HISTORICAL_REQUEST_CACHE_CORRUPT')
    if record:
     with self.db() as d:
      d.execute('INSERT INTO requests VALUES(?,?,?,?,?)',(key,ps,'DONE',r[1],r[2]));d.execute('INSERT INTO cache_events VALUES(?,?,?)',(key,str(source),now()))
    return json.loads(r[1]),key,True
  return None,key,False
 def retry_candidate(self,payload,stage):
  p=self.retry_policy
  if not p.get('enabled') or stage not in p.get('stages',[]):return None
  if p.get('frozen_manifest_sha256')!=sha(self.run/'frozen_manifest.json'):raise Closed('RETRY_POLICY_SCOPE_CHANGED')
  key=digest(self.endpoint_hash+'|'+canonical(payload))
  with self.db() as d:
   old=d.execute('SELECT payload,state FROM requests WHERE key=?',(key,)).fetchone()
   attempts=d.execute('SELECT id,state,error_type,status_code FROM attempts WHERE key=? ORDER BY id',(key,)).fetchall()
  limit=p.get('max_attempts_by_request',{}).get(key,p['max_attempts_per_request'])
  if old!=(canonical(payload),'UNKNOWN') or not attempts or len(attempts)>=limit:return None
  last=attempts[-1]
  if last[1]!='UNKNOWN' or not (last[3] in p['transient_status_codes'] or last[2] in p['transient_exception_types']):return None
  return {'key':key,'prior_attempts':len(attempts),'last_attempt_id':last[0],'error_type':last[2],'status_code':last[3]}
 def exhausted_transient(self,payload,stage):
  """Identify a frozen request whose transient retry allowance is exhausted.

  This is a terminal missing result, never a model answer or cache hit.
  """
  p=self.retry_policy
  if not p.get('enabled') or stage not in p.get('stages',[]):return None
  if p.get('frozen_manifest_sha256')!=sha(self.run/'frozen_manifest.json'):raise Closed('RETRY_POLICY_SCOPE_CHANGED')
  ps=canonical(payload);key=digest(self.endpoint_hash+'|'+ps)
  with self.db() as d:
   old=d.execute('SELECT payload,state FROM requests WHERE key=?',(key,)).fetchone()
   attempts=d.execute('SELECT id,state,error_type,status_code FROM attempts WHERE key=? ORDER BY id',(key,)).fetchall()
  limit=p.get('max_attempts_by_request',{}).get(key,p['max_attempts_per_request'])
  if old!=(ps,'UNKNOWN') or len(attempts)<limit:return None
  last=attempts[-1]
  if last[1]!='UNKNOWN' or not (last[3] in p['transient_status_codes'] or last[2] in p['transient_exception_types']):return None
  return {'key':key,'attempts':len(attempts),'last_attempt_id':last[0],
          'error_type':last[2],'status_code':last[3],'state':'PROVIDER_TRANSIENT_RETRY_EXHAUSTED'}
 def request(self,payload,endpoint,stage,caps=None,transport=None,allow=False,reviewed_retry_key=None):
  if reviewed_retry_key:
   return self._request_once(payload,endpoint,stage,caps,transport,allow,reviewed_retry_key=reviewed_retry_key)
  automatic_key=None
  while True:
   try:return self._request_once(payload,endpoint,stage,caps,transport,allow,automatic_retry_key=automatic_key)
   except Closed as e:
    if not str(e).startswith(('UNKNOWN_PROVIDER_OUTCOME_NO_AUTORETRY:','UNCERTAIN_REQUEST_QUARANTINED_NO_AUTORETRY:')):raise
    candidate=self.retry_candidate(payload,stage)
    if candidate is None:raise
    delay=min(self.retry_policy['base_backoff_seconds']*2**(candidate['prior_attempts']-1),self.retry_policy['max_backoff_seconds'])
    event={**candidate,'at':now(),'stage':stage,'payload_sha256':digest(canonical(payload)),
      'retry_policy_sha256':sha(self.run/'retry_policy.json'),'delay_seconds':delay,'semantic_response_selection':False}
    ep=self.run/'automatic_retry_events'/f"{candidate['key']}.after_{candidate['last_attempt_id']}.json"
    if ep.exists():
     saved=read(ep)
     if any(saved[k]!=event[k] for k in ['key','last_attempt_id','stage','payload_sha256']):raise Closed('RETRY_EVENT_INPUT_CHANGED')
    else:immutable(ep,event)
    print('TRANSIENT_RETRY_SCHEDULED',stage,candidate['key'],candidate['prior_attempts']+1,delay,flush=True)
    time.sleep(delay);automatic_key=candidate['key']
 def _request_once(self,payload,endpoint,stage,caps=None,transport=None,allow=False,reviewed_retry_key=None,automatic_retry_key=None):
  if payload.get('model')!='gpt-4o-mini' or payload.get('temperature')!=0:raise Closed('FROZEN_MODEL_PARAMETER_MISMATCH')
  if digest(endpoint)!=self.endpoint_hash:raise Closed('ENDPOINT_CHANGED')
  if (self.run/'STOP_REQUESTED').exists():raise Closed('SAFE_PAUSE')
  with self.lock:
   if automatic_retry_key:
    candidate=self.retry_candidate(payload,stage)
    if candidate is None or candidate['key']!=automatic_retry_key:raise Closed('AUTOMATIC_RETRY_SCOPE_CHANGED')
    key=automatic_retry_key;reply,hit=None,False
   elif reviewed_retry_key:
    key=digest(self.endpoint_hash+'|'+canonical(payload));receipt=self.run/'manual_retry_reviews'/(key+'.json')
    if key!=reviewed_retry_key or not receipt.exists():raise Closed('RETRY_REQUIRES_EXACT_REQUEST_REVIEW')
    review=read(receipt)
    with self.db() as d:
     old=d.execute('SELECT payload,state FROM requests WHERE key=?',(key,)).fetchone()
     count=d.execute('SELECT count(*) FROM attempts WHERE key=?',(key,)).fetchone()[0]
    if not old or old!=(canonical(payload),'UNKNOWN') or count!=review['prior_attempts'] or count>=review['maximum_attempts_for_this_key']:raise Closed('RETRY_REVIEW_SCOPE_CHANGED')
    if review['payload_sha256']!=digest(canonical(payload)) or review['stage']!=stage:raise Closed('RETRY_PAYLOAD_CHANGED')
    reply,hit=None,False
   else:reply,key,hit=self.lookup(payload)
   if hit:return reply,key,hit
   if self.auth.get('authorized') is not True or not self.transport:raise Closed('BLOCKED_NO_APPLICABLE_STAGE_AUTHORIZATION')
   if self.auth.get('frozen_manifest_sha256')!=sha(self.run/'frozen_manifest.json'):raise Closed('AUTHORIZATION_SCOPE_HASH_CHANGED')
   ps=canonical(payload);reserve=len(ps.encode())+int(payload.get('max_completion_tokens',8192))
   with self.db() as d:
    d.execute('BEGIN IMMEDIATE');n,t=d.execute('SELECT count(*),coalesce(sum(reserved),0) FROM attempts').fetchone()
    sn=d.execute('SELECT count(*) FROM attempts WHERE stage=?',(stage,)).fetchone()[0]
    if n>=self.budget['HTTP_cap'] or t+reserve>self.budget['token_cap'] or sn>=self.budget['stage_HTTP_caps'][stage]:raise Closed('STAGE_BUDGET_EXHAUSTED')
    if reviewed_retry_key or automatic_retry_key:d.execute('UPDATE requests SET state=? WHERE key=?',('IN_FLIGHT',key))
    else:d.execute('INSERT INTO requests VALUES(?,?,?,NULL,NULL)',(key,ps,'IN_FLIGHT'))
    aid=d.execute('INSERT INTO attempts(key,stage,state,reserved,at,retry_mode) VALUES(?,?,?,?,?,?)',(key,stage,'IN_FLIGHT',reserve,now(),'automatic' if automatic_retry_key else 'reviewed' if reviewed_retry_key else 'initial')).lastrowid
   immutable(self.run/'api_requests'/(key+'.json'),{'key':key,'endpoint_sha256':self.endpoint_hash,'stage':stage,'payload':payload})
   try:
    reply=self.transport(payload);u=reply['usage'];assert reply.get('model') and reply['choices'][0]['finish_reason']!='length'
    assert all(type(u[k]) is int for k in ['prompt_tokens','completion_tokens']);raw=canonical(reply)
    immutable(self.run/'api_responses'/(key+'.json'),reply)
    with self.db() as d:
     d.execute('UPDATE requests SET state=?,response=?,response_sha256=? WHERE key=?',('DONE',raw,digest(raw),key))
     d.execute('UPDATE attempts SET state=?,input_tokens=?,output_tokens=?,reserved=? WHERE id=?',('DONE',u['prompt_tokens'],u['completion_tokens'],max(reserve,u['prompt_tokens']+u['completion_tokens']),aid))
    print('HTTP_DONE',stage,key,u['prompt_tokens'],u['completion_tokens'],flush=True)
    return reply,key,False
   except BaseException as e:
    with self.db() as d:
     d.execute('UPDATE requests SET state=? WHERE key=?',('UNKNOWN',key));d.execute('UPDATE attempts SET state=?,error_type=?,status_code=? WHERE id=?',('UNKNOWN',type(e).__name__,getattr(e,'status_code',None),aid))
    failure={'key':key,'attempt_id':aid,'error_type':type(e).__name__,'status_code':getattr(e,'status_code',None),'at':now(),'retry':'ONLY_IF_EXPLICIT_TRANSIENT_POLICY_ELIGIBLE'}
    immutable(self.run/'api_errors_archive'/f'{key}.attempt_{aid}.json',failure)
    put(self.run/'api_errors'/(key+'.json'),failure)
    raise Closed('UNKNOWN_PROVIDER_OUTCOME_NO_AUTORETRY:'+key) from e
 def summary(self):
  with self.db() as d:
   n,t,i,o=d.execute('SELECT count(*),coalesce(sum(reserved),0),coalesce(sum(input_tokens),0),coalesce(sum(output_tokens),0) FROM attempts').fetchone()
   return {'HTTP_attempts':n,'reserved_tokens':t,'known_input_tokens':i,'known_output_tokens':o,'states':dict(d.execute('SELECT state,count(*) FROM attempts GROUP BY state')),
           'by_stage':[{'stage':s,'state':st,'count':c} for s,st,c in d.execute('SELECT stage,state,count(*) FROM attempts GROUP BY stage,state')],
           'historical_exact_cache_hits':d.execute('SELECT count(*) FROM cache_events').fetchone()[0],
           'automatic_retries':d.execute("SELECT count(*) FROM attempts WHERE retry_mode='automatic'").fetchone()[0],
           'manually_reviewed_retry_attempts':d.execute("SELECT count(*) FROM attempts WHERE retry_mode='reviewed'").fetchone()[0],
           'automatic_retry_policy':self.retry_policy,'caps':self.budget}
