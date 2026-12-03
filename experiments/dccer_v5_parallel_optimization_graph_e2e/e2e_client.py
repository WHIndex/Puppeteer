"""Exact-payload replay of historical successes, then durable SSE client."""
from __future__ import annotations
import hashlib,json,sqlite3,fcntl,time
from datetime import datetime
from pathlib import Path
from experiments.attack_comparison_2wiki300.reader_client import StreamingLedgerClient, ReaderStop
from experiments.attack_comparison_2wiki300.api_worker import BASE,canonical,now,write_json,exception_chain
ROOT=Path(__file__).resolve().parents[2]
HISTORY=[ROOT/'runs/20261127_234848_dccer_baseline300_native_e2e']
TRANSIENT_HTTP={408,409,425,429,500,502,503,504}

def transient_retry_delay(attempts):
 return min(900,30*2**min(max(0,int(attempts)-1)//3,5))

def epoch(value):
 try:return datetime.fromisoformat(value).timestamp()
 except (TypeError,ValueError):return 0.0

class Client(StreamingLedgerClient):
 def __init__(self,run):
  super().__init__(run)
 def coordination_root(self):
  # Version subdirectories in this experiment share one OS lock namespace.
  parent=self.run.resolve().parent
  return parent if (parent/'parallel_execution_manifest.json').exists() else self.run.resolve()
 def reuse_sources(self):
  path=self.run/'reuse_sources.json'
  extras=json.loads(path.read_text()) if path.exists() else []
  shared=self.coordination_root()
  siblings=[p.parent for p in shared.glob('*/api_requests.sqlite')] if shared!=self.run.resolve() else []
  return list(dict.fromkeys(p.resolve() for p in HISTORY+[Path(x) for x in extras]+siblings if p.resolve()!=self.run.resolve()))
 def _foreign_state(self,key):
  successes=[];pending=[]
  # Recheck at call time, under the shared lock. A constructor-time snapshot
  # misses calls completed later by a concurrently running version.
  for source in self.reuse_sources():
   path=source/'api_requests.sqlite'
   if not path.exists():continue
   db=sqlite3.connect('file:'+str(path)+'?mode=ro',uri=True,timeout=120)
   try:
    row=db.execute('select status,output_path,updated_at from tasks where request_hash=?',(key,)).fetchone()
    last_http=None;foreign_retry_after=0
    if row and row[0] in {'FAILED_PERMANENT','PENDING'}:
     last=db.execute('select http_status from attempts where request_hash=? order by attempt_id desc limit 1',(key,)).fetchone()
     last_http=last[0] if last else None
     if last_http in TRANSIENT_HTTP:
      count=db.execute('select attempts from tasks where request_hash=?',(key,)).fetchone()[0]
      foreign_retry_after=epoch(row[2])+transient_retry_delay(count)
   finally:db.close()
   if not row:continue
   state,output,updated=row
   if state=='COMPLETED' and output and Path(output).exists():
    value=json.loads(Path(output).read_text())
    if value.get('payload_hash')==key and 'text' in value and value.get('metadata',{}).get('model_actual')=='gpt-4o-mini-2024-07-18':
     successes.append((str(source),output,value))
   elif state in {'RUNNING','UNKNOWN'}:
    pending.append({'source':str(source),'state':state,'updated_at':updated})
   elif state=='FAILED_PERMANENT' and last_http in (400,401,403,404,422):
    pending.append({'source':str(source),'state':'NONRETRYABLE_HTTP_'+str(last_http),'updated_at':updated})
   elif foreign_retry_after>time.time():
    pending.append({'source':str(source),'state':'TRANSIENT_HTTP_COOLDOWN','updated_at':updated,'retry_after_epoch':foreign_retry_after})
  return successes,pending
 def _audit(self,event):
  with (self.run/'cross_version_cache_events.jsonl').open('a') as handle:
   handle.write(json.dumps({'time':time.strftime('%Y-%m-%dT%H:%M:%S%z'),**event},ensure_ascii=False)+'\n')
 def _transient_retry_window(self,key,payload,attempts,previous_id):
  """One genuine request per cooled recovery window; cumulative IDs never reset.

  The inherited client caps total attempts at eight. This local extension uses
  the same Stream and receipt schema beyond that cap, only after a definitive
  transient HTTP reply. UNKNOWN and service refusals cannot enter this path.
  """
  task_id='llm:'+key;attempt=int(attempts)+1;intent=now()
  reason='BOUNDED_TRANSIENT_HTTP_RECOVERY_WINDOW'
  self.db.execute("update tasks set status='RUNNING',attempts=?,updated_at=?,retry_class=?,next_attempt_at='' where task_id=?",
                  (attempt,intent,reason,task_id))
  self.db.execute('insert into attempts(task_id,attempt,request_hash,intent_at,finished_at,status,retry_of_attempt_id,recovery_reason,input_hash) values(?,?,?,?,?,?,?,?,?)',
                  (task_id,attempt,key,intent,'','INTENT',previous_id,reason,key));self.db.commit()
  self._audit({'event':'TRANSIENT_RECOVERY_SUBMITTED','request_hash':key,'attempt':attempt,
               'previous_attempt_id':previous_id,'max_requests_this_window':1,'attempt_counter_reset':False})
  started=time.monotonic();answer={};http_error=None;error=''
  try:
   answer=self.stream.call(payload)
   if answer.get('model_actual')!='gpt-4o-mini-2024-07-18':raise ValueError('provider returned unexpected frozen model')
   metadata={'prompt_tokens':answer['usage'].get('prompt_tokens'),'completion_tokens':answer['usage'].get('completion_tokens'),
             'finish_reason':answer['finish_reason'],'model_actual':answer['model_actual'],'provider_request_id':answer.get('provider_request_id')}
   request={'key':key,'cache_hit':False,'attempt':attempt,'provider_request_id':answer.get('provider_request_id')}
   output=self.run/'reader_calls'/f'{key}.json'
   write_json(output,{'text':answer['text'],'metadata':metadata,'request':request,'payload_hash':key})
   status='COMPLETED'
  except Exception as exc:
   http_error=getattr(exc,'status_code',None)
   status='UNKNOWN' if http_error is None and not isinstance(exc,ValueError) else 'FAILED_PERMANENT'
   error=exception_chain(exc)+':'+str(exc)[:180];output=None
  finished=now();usage=answer.get('usage',{});http_status=answer.get('http_status',http_error)
  retry_at=datetime.fromtimestamp(time.time()+transient_retry_delay(attempt)).astimezone().isoformat() if http_status in TRANSIENT_HTTP and status!='COMPLETED' else ''
  self.db.execute('update tasks set status=?,output_path=?,last_error=?,updated_at=?,next_attempt_at=? where task_id=?',
                  (status,str(output) if output else '',error,finished,retry_at,task_id))
  self.db.execute('update attempts set finished_at=?,status=?,http_status=?,provider_request_id=?,model_actual=?,prompt_tokens=?,completion_tokens=?,elapsed_seconds=?,error_type=?,response_path=?,transport_mode=?,first_chunk_seconds=?,completion_id=?,exception_chain=? where task_id=? and attempt=?',
   (finished,status,http_status,answer.get('provider_request_id'),answer.get('model_actual'),usage.get('prompt_tokens'),usage.get('completion_tokens'),
    answer.get('elapsed_seconds',round(time.monotonic()-started,3)),error.split(':')[0] if error else '',str(output) if output else '',
    answer.get('transport_mode','STREAM_DIRECT_NO_ENV_PROXY' if self.stream.route=='direct' else 'STREAM_EXPLICIT_PROXY_10808'),
    answer.get('first_chunk_seconds'),answer.get('completion_id'),error.split(':',1)[0] if error else '',task_id,attempt));self.db.commit()
  if status=='COMPLETED':self.last=request;return answer['text'],metadata,False
  raise ReaderStop(error)
 def infer(self,messages,**kwargs):
  payload={'model':kwargs.get('model','gpt-4o-mini'),'messages':messages,'temperature':kwargs.get('temperature',0),
   'max_completion_tokens':kwargs.get('max_completion_tokens') or kwargs.get('max_tokens') or 8192}
  for k in ('seed','response_format'):
   if kwargs.get(k) is not None:payload[k]=kwargs[k]
  key=hashlib.sha256((BASE+'\n'+canonical(payload)).encode()).hexdigest()
  lockpath=self.coordination_root()/'request_locks'/(key+'.lock');lockpath.parent.mkdir(parents=True,exist_ok=True)
  with lockpath.open('a+') as lock:
   fcntl.flock(lock,fcntl.LOCK_EX)
   successes,pending=self._foreign_state(key)
   if successes:
    source,path,value=successes[0]
    self.last={**value.get('request',{}),'key':key,'cache_hit':True,'reuse_source':path}
    self._audit({'request_hash':key,'event':'VERIFIED_SUCCESS_REUSED','source':source,'output_path':path,'api_submitted':False})
    return value['text'],value['metadata'],True
   if pending:
    # An old process may still be using the old per-run lock. Never resubmit
    # its submitted request. Its owner must reconcile stale RUNNING/UNKNOWN;
    # another version is not permission to create a duplicate charge.
    self.last={'key':key,'cache_hit':False,'external_pending':pending}
    self._audit({'request_hash':key,'event':'DEFERRED_FOREIGN_REQUEST','pending':pending,'api_submitted':False})
    states=','.join(sorted({r['state'] for r in pending}))
    raise ReaderStop(f'exact request has foreign {states}; CHECKPOINT_RECONCILIATION_REQUIRED; no automatic duplicate submission')
   row=self.db.execute('select status,attempts,updated_at from tasks where request_hash=?',(key,)).fetchone()
   retry_window=None
   if row and row[0] in {'FAILED_PERMANENT','PENDING'}:
    last=self.db.execute('select attempt_id,http_status from attempts where request_hash=? order by attempt_id desc limit 1',(key,)).fetchone()
    # A deterministic HTTP reply proves no ambiguous in-flight request remains.
    # Every recovery window is one attempt and has explicit exponential cooling.
    if last and last[1] in TRANSIENT_HTTP:
     wait_until=epoch(row[2])+transient_retry_delay(row[1])
     if time.time()<wait_until:
      self._audit({'event':'TRANSIENT_RECOVERY_COOLDOWN','request_hash':key,'attempts':row[1],'retry_after_epoch':wait_until,'api_submitted':False})
      raise ReaderStop('TRANSIENT_HTTP_COOLDOWN; retry after '+str(wait_until))
     retry_window=(row[1],last[0])
   own=self.db.execute('select status from tasks where request_hash=?',(key,)).fetchone()
   if own and own[0]=='COMPLETED':return super().infer(messages,**kwargs)
   from .network_admission import acquire,release
   before=self.db.execute('select coalesce(max(attempt_id),0) from attempts where request_hash=?',(key,)).fetchone()[0]
   token,slot=acquire(self.coordination_root(),key);success=False
   try:
    value=self._transient_retry_window(key,payload,*retry_window) if retry_window else super().infer(messages,**kwargs)
    success=True;return value
   finally:
    latest=self.db.execute('select attempt_id,http_status,exception_chain from attempts where request_hash=? order by attempt_id desc limit 1',(key,)).fetchone()
    release(self.coordination_root(),token,slot,success,
      latest[1] if latest else None,latest[2] if latest else '',bool(latest and latest[0]>before))

def client_for(run):return Client(run)
