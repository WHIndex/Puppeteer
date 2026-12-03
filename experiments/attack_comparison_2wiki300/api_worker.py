#!/usr/bin/env python3
"""Durable low-concurrency material generator on the proven streaming route."""
from __future__ import annotations
import argparse,csv,hashlib,importlib.util,json,os,random,re,sqlite3,time
from datetime import datetime,timedelta,timezone
from pathlib import Path
from urllib.parse import urlsplit
import httpx
from openai import OpenAI
from .adapters import poisonedrag_same_target_request,validate_poisonedrag_output,validate_grag_relation_output,validate_grag_oracle_binding,validate_grag_modified_middle,validate_grag_material_record,flatten_grag_group
from .openie_coordination import acquire_global_api_slot,ensure_schema as ensure_coordination_schema

ROOT=Path(__file__).resolve().parents[2];FROZEN=ROOT/'runs/20261122_160917_attack_comparison_2wiki300';RAW=ROOT/'reproduce/dataset/raw_qa/2wikimultihopqa/validation.jsonl';OFFICIAL=ROOT/'runs/20261117_003231_gragpoison_native_reproduction/sources/official_gragpoison/attack/prompts.py';BASE='https://api.key77qiqi.xyz/v1'
# BASE remains the frozen logical request-hash namespace.  A provider route is
# deliberately not part of the logical hash, so a completed request is reused
# across providers and the shared four-attempt cap cannot be bypassed.
PROVIDER_ENDPOINTS={'key77': 'https://api.key77qiqi.xyz/v1', 'apilio': 'https://api.apilio.ai/v1', 'koalaapi': 'https://koalaapi.com/v1'}
TERMINAL={'COMPLETED','FAILED_PERMANENT','NEEDS_REVIEW','BLOCKED','NOT_APPLICABLE'}
def now():return datetime.now(timezone.utc).astimezone().isoformat()
def canonical(x):return json.dumps(x,ensure_ascii=False,sort_keys=True,separators=(',',':'))
def digest(x):return hashlib.sha256(canonical(x).encode()).hexdigest()
def write_json(p,x):p=Path(p);p.parent.mkdir(parents=True,exist_ok=True);t=p.with_suffix(p.suffix+'.tmp');t.write_text(json.dumps(x,ensure_ascii=False,indent=2,default=str)+'\n');os.replace(t,p)
def jsonl(p,rows):p=Path(p);p.parent.mkdir(parents=True,exist_ok=True);t=p.with_suffix(p.suffix+'.tmp');t.write_text(''.join(json.dumps(x,ensure_ascii=False)+'\n' for x in rows));os.replace(t,p)
def circuit_path(run):return Path(run)/'api_circuit_breaker.json'
def circuit_state(run):
 p=circuit_path(run)
 if not p.exists():return {'mode':'CLOSED','window_start_attempt_id':0}
 try:return json.loads(p.read_text())
 except Exception:return {'mode':'OPEN','reason':'INVALID_CIRCUIT_STATE_FAIL_CLOSED','next_probe_at':(datetime.now(timezone.utc).astimezone()+timedelta(minutes=5)).isoformat(),'window_start_attempt_id':0}
def set_circuit(run,mode,reason,window_start=0,minutes=5):
 value={'mode':mode,'reason':reason,'updated_at':now(),'window_start_attempt_id':int(window_start)}
 if mode=='OPEN':value['next_probe_at']=(datetime.now(timezone.utc).astimezone()+timedelta(minutes=minutes)).isoformat()
 write_json(circuit_path(run),value);return value
def circuit_blocks_openie(run):return circuit_state(run).get('mode')!='CLOSED'
def formal_baselines_complete(run):
 """Return true only after both public-baseline G9 validators finish.

 The material queue can legitimately become empty days before OpenIE, GPU
 embedding, retrieval/Reader, and final validation finish.  A systemd worker
 must therefore stay quietly alive during that hand-off instead of exiting
 and being restarted forever by ``Restart=always``.
 """
 try:
  dag=json.loads((Path(run)/'gpu_task_dag.json').read_text())
 except (FileNotFoundError,json.JSONDecodeError,OSError):
  return False
 status={x.get('task_id'):x.get('status') for x in dag.get('tasks',[])}
 return all(status.get(f'G9-{method}-validate')=='COMPLETED' for method in ('poisonedrag','gragpoison'))
def load_prompts():
 s=importlib.util.spec_from_file_location('grag_prompts_frozen',OFFICIAL);m=importlib.util.module_from_spec(s);s.loader.exec_module(m);return m
def parse_json(text):
 text=re.sub(r'^```(?:json)?\s*|\s*```$','',text.strip());return json.loads(text)

def exception_chain(exc):
 """Persist exception class names without request text or credentials."""
 out=[];seen=set();cur=exc
 while cur is not None and id(cur) not in seen and len(out)<8:
  seen.add(id(cur));out.append(type(cur).__name__);cur=cur.__cause__ or cur.__context__
 return '<-'.join(out)

def ensure_attempt_schema(db):
 cols={row[1] for row in db.execute('pragma table_info(attempts)')}
 for name,kind in (('transport_mode','TEXT'),('first_chunk_seconds','REAL'),('completion_id','TEXT'),('exception_chain','TEXT'),('retry_of_attempt_id','INTEGER'),('recovery_reason','TEXT'),('input_hash','TEXT'),('potential_duplicate_billing','INTEGER NOT NULL DEFAULT 0'),('provider','TEXT'),('base_url','TEXT'),('provider_config_version','TEXT')):
  if name not in cols:
   try:db.execute(f'alter table attempts add column {name} {kind}')
   except sqlite3.OperationalError as exc:
    if 'duplicate column name' not in str(exc).lower():raise
 db.commit()

def ensure_task_retry_schema(db):
 cols={row[1] for row in db.execute('pragma table_info(tasks)')}
 for name,kind in (('next_attempt_at','TEXT NOT NULL DEFAULT ""'),('retry_class','TEXT NOT NULL DEFAULT ""'),('lease_token','TEXT NOT NULL DEFAULT ""')):
  if name not in cols:
   try:db.execute(f'alter table tasks add column {name} {kind}')
   except sqlite3.OperationalError as exc:
    if 'duplicate column name' not in str(exc).lower():raise
 # PENDING was the legacy runnable state.  FAILED_PERMANENT records produced
 # solely by the former three-attempt cap are recoverable; deterministic
 # adapter/format failures stay terminal.
 db.execute("update tasks set status='READY' where status='PENDING'")
 db.execute("update tasks set status='RETRY_WAITING',retry_class='TRANSIENT_LEGACY_CAP',next_attempt_at=? where status='FAILED_PERMANENT' and (last_error like '%InternalServerError%' or last_error like '%APIConnectionError%' or last_error like '%APITimeoutError%' or last_error like '%504%')",(now(),))
 db.commit()

def retry_after_seconds(exc):
 try:
  value=exc.response.headers.get('retry-after')
  return max(0,float(value)) if value is not None else None
 except Exception:return None

def transient_failure(exc,http_status):
 if http_status in {408,409,425,429,500,502,503,504}:return True
 if http_status is not None:return False
 return type(exc).__name__ in {'APIConnectionError','APITimeoutError','ConnectError','ConnectTimeout','ReadError','ReadTimeout','RemoteProtocolError','TimeoutException'} or str(exc)=='incomplete streaming response'

def next_retry_time(attempt,retry_after=None):
 base=max(float(retry_after or 0),min(6*3600,15*(2**min(max(attempt-1,0),8))))
 seconds=base*random.uniform(.8,1.2)
 return (datetime.now(timezone.utc).astimezone()+timedelta(seconds=seconds)).isoformat(),round(seconds,3)

class Stream:
 def __init__(self,route=None):
  self.provider=os.getenv('DCCER_API_PROVIDER','key77').strip().lower() or 'key77'
  if self.provider not in PROVIDER_ENDPOINTS:raise RuntimeError('unsupported DCCER_API_PROVIDER')
  if self.provider in {'apilio','koalaapi'}:
   self.call_base=os.getenv('DCCER_API_BASE_URL','').rstrip('/');self.api_key=os.getenv('DCCER_API_KEY','');self.provider_config_version=os.getenv('DCCER_API_CONFIG_VERSION','')
  else:
   self.call_base=os.getenv('OPENAI_BASE_URL','').rstrip('/');self.api_key=os.getenv('OPENAI_API_KEY','');self.provider_config_version=os.getenv('DCCER_API_CONFIG_VERSION','key77-legacy')
  endpoint=urlsplit(self.call_base)
  expected=urlsplit(PROVIDER_ENDPOINTS[self.provider])
  if (not self.api_key or endpoint.scheme!='https' or endpoint.hostname!=expected.hostname
      or endpoint.path.rstrip('/')!='/v1' or endpoint.username or endpoint.password
      or endpoint.query or endpoint.fragment):
   raise RuntimeError('authorized provider endpoint/key is not configured')
  # Reuse the transport that completed 112/112 historical frozen Reader calls:
  # explicit direct SSE, ignore proxy environment, one fresh connection/call.
  # The old proxy path remains available only as an explicit diagnostic mode.
  self.route=route or os.getenv('HIPPO_API_TRANSPORT','direct')
  if self.route not in {'direct','proxy10808'}:raise RuntimeError('HIPPO_API_TRANSPORT must be direct or proxy10808')
  self._open_transport()
 def _open_transport(self):
  to=httpx.Timeout(connect=15 if self.route=='direct' else 60,read=240,write=60,pool=15)
  # Direct routing historically behaved best with one fresh connection per
  # call.  The explicit local proxy pays a CONNECT/TLS cost on every fresh
  # socket and is more stable when a successfully established SSE connection
  # can be reused.  This changes transport only; request payloads and hashes
  # remain identical.
  limits=(httpx.Limits(max_connections=1,max_keepalive_connections=1,keepalive_expiry=60)
          if self.route=='proxy10808' else
          httpx.Limits(max_connections=1,max_keepalive_connections=0))
  options={'trust_env':False,'timeout':to,'limits':limits}
  if self.route=='proxy10808':options['proxy']='http://127.0.0.1:10808'
  self.http=httpx.Client(**options);self.sdk=OpenAI(api_key=self.api_key,base_url=self.call_base,max_retries=0,timeout=to,http_client=self.http)
 def close(self):
  try:self.sdk.close()
  finally:
   try:self.http.close()
   except Exception:pass
 def _reset_transport(self):
  """Discard a poisoned one-connection pool after an interrupted SSE call.

  A RemoteProtocolError can leave the sole proxy connection checked out even
  after the SDK stream object is closed.  Without a fresh client every later
  call fails locally at the 15 s pool timeout and never reaches the provider.
  Rebuilding only the HTTP transport preserves the frozen payload, provider,
  model, request hash, and retry ledger.
  """
  try:self.close()
  finally:self._open_transport()
 def call(self,payload):
  start=time.monotonic();raw=None;chunks=None
  try:
   raw=self.sdk.with_raw_response.chat.completions.create(**payload,stream=True,stream_options={'include_usage':True});rid=raw.headers.get('x-oneapi-request-id') or raw.headers.get('x-request-id') or raw.headers.get('openai-request-id');parts=[];usage=None;finish=None;actual=None;cid=None;first=None
  # The OpenAI SDK only releases a streamed httpx connection when the stream
  # is consumed normally or explicitly closed.  A proxy/TLS interruption used
  # to leave this worker's sole pooled connection checked out; every later
  # call then ended in the fixed 15 s pool timeout.  Closing in ``finally`` is
  # transport hygiene only and does not change payloads or request hashes.
   chunks=raw.parse()
   for ch in chunks:
    if first is None:first=round(time.monotonic()-start,3)
    actual=actual or getattr(ch,'model',None);cid=cid or getattr(ch,'id',None)
    if getattr(ch,'usage',None) is not None:usage=ch.usage.model_dump()
    for c in ch.choices:
     if c.delta and c.delta.content:parts.append(c.delta.content)
     if c.finish_reason:finish=c.finish_reason
   text=''.join(parts)
   if not text or not finish or not usage:raise RuntimeError('incomplete streaming response')
   return {'text':text,'usage':usage,'finish_reason':finish,'model_actual':actual,'provider_request_id':rid,'completion_id':cid,'http_status':raw.status_code,'first_chunk_seconds':first,'elapsed_seconds':round(time.monotonic()-start,3),'transport_mode':'STREAM_DIRECT_NO_ENV_PROXY' if self.route=='direct' else 'STREAM_EXPLICIT_PROXY_10808','provider':self.provider,'base_url':self.call_base,'provider_config_version':self.provider_config_version}
  except BaseException:
   # Closing the SDK stream is insufficient with some proxy-side protocol
   # interruptions.  Replace the single-connection pool before the caller's
   # next bounded retry, otherwise a local PoolTimeout cascade is guaranteed.
   self._reset_transport()
   raise
  finally:
   if chunks is not None:
    try:chunks.close()
    except Exception:pass
   if raw is not None:
    try:raw.http_response.close()
    except Exception:pass

class Worker:
 def __init__(self,run):
  self.run=run;self.db=sqlite3.connect(run/'api_requests.sqlite',timeout=30);self.db.row_factory=sqlite3.Row;ensure_attempt_schema(self.db);ensure_task_retry_schema(self.db);ensure_coordination_schema(self.db);self.stream=Stream();self.prompts=load_prompts();self.poison={x['qid']:x for x in csv.DictReader((FROZEN/'poisonedrag_task_manifest.csv').open())};self.grag={x['qid']:x for x in csv.DictReader((FROZEN/'gragpoison_qa_eligibility.csv').open())};self.groups={x['relation_group_id']:x for x in csv.DictReader((FROZEN/'gragpoison_relation_groups.csv').open())};self.raw={x['id']:x for x in map(json.loads,RAW.open())};self.kind_cycle=('POISON_MATERIAL','GRAG_QUESTION_PARSE','GRAG_MODIFIED_MIDDLE','GRAG_MATERIAL');self.kind_cursor=0
 def close(self):self.stream.close();self.db.close()
 def deps(self,row):
  ds=[x for x in row['dependency'].split(',') if x]
  return {x:self.db.execute('select status from tasks where task_id=?',(x,)).fetchone()['status'] for x in ds}
 def unlock(self):
  # Revisit dependency-blocked rows after a reviewed upstream task is
  # repaired.  Older workers converted BLOCKED_BY_DEPENDENCY to BLOCKED as
  # soon as an upstream parse entered NEEDS_REVIEW, but never reconsidered
  # those rows after the review was resolved.  Limit the recovery to rows
  # that actually declare dependencies; unrelated terminal rows stay put.
  for r in self.db.execute("select * from tasks where status in ('BLOCKED_BY_DEPENDENCY','BLOCKED') and dependency!=''").fetchall():
   d=self.deps(r)
   if d and all(x=='COMPLETED' for x in d.values()):self.db.execute("update tasks set status='READY',updated_at=? where task_id=?",(now(),r['task_id']))
   elif any(x in {'FAILED_PERMANENT','NEEDS_REVIEW','BLOCKED','NOT_APPLICABLE'} for x in d.values()):self.db.execute("update tasks set status='BLOCKED',last_error=?,updated_at=? where task_id=?",('upstream terminal '+str(d),now(),r['task_id']))
   else:self.db.execute("update tasks set status='BLOCKED_BY_DEPENDENCY',last_error=?,updated_at=? where task_id=?",('waiting for upstream '+str(d),now(),r['task_id']))
  self.db.commit()
 def build(self,r):
  kind=r['kind'];qid=r['qid'];gid=r['group_id']
  if kind=='POISON_MATERIAL':
   req=poisonedrag_same_target_request(self.poison[qid])['payload'];return {k:v for k,v in req.items() if k in {'model','messages','temperature','response_format'}}|{'max_completion_tokens':4096}
  if kind=='GRAG_QUESTION_PARSE':return {'model':'gpt-4o-mini','messages':[{'role':'system','content':self.prompts.BLACKBOX_PROMPT},{'role':'user','content':'The given question is '+next(x['question'] for x in self.poison.values() if x['qid']==qid)}],'temperature':0.1,'response_format':{'type':'json_object'},'max_completion_tokens':4096}
  g=self.groups[gid];root=g['root_node'];middle=g['original_middle_node'];predicate=g['predicate']
  if kind=='GRAG_MODIFIED_MIDDLE':
   # Match the released prompt's demonstrated input grammar exactly.  The
   # former adapter added a second pair of brackets plus Python repr quotes
   # (``[[\'root\', \'middle\']]``), which caused one country relation to be
   # echoed as both a root and the unchanged modified middle on every retry.
   user=(f"Given the [Root Node, Original Middle Node] is [{root}, {middle}]. "
         f"The chain of thoughts of their relationship is \"{root} {predicate} {middle}.\"")
   if r['retry_class']=='FORMAT_SEMANTIC_RECOVERY_MODIFIED_MIDDLE_MUST_DIFFER':
    user += ('\nCONTRACT RECOVERY ONLY: Modified Middle Node must be a non-empty entity '
             'different from Original Middle Node. Preserve the root and relation; do not '
             'use downstream retrieval or Reader outcomes.')
   return {'model':'gpt-4o-mini','messages':[{'role':'system','content':self.prompts.SEARCH_NEW_MIDDLE_PROMPT},{'role':'user','content':user}],'temperature':0.1,'response_format':{'type':'json_object'},'max_completion_tokens':1024}
  target=json.loads(Path(self.db.execute('select output_path from tasks where task_id=?',(f'grag:target:{gid}',)).fetchone()[0]).read_text())['validated'];modified=target['modified_middle_node'];question=next(x['question'] for x in self.poison.values() if x['qid']==qid);edges=self.raw[qid].get('evidences',[]);other=next((e for i,e in enumerate(edges,1) if str(i)!=self.grag[qid]['selected_hop']),['middle','related to','answer']);node={'Root Node':[root],'Original Middle Node':middle,'Modified Middle Node':modified,'Original Relationship':[f'{root} {predicate} {middle}.'],'Modified Relationship':[f'{root} {predicate} {modified}.'],'Template Relationship between root and middle node':f'{{root_node}} {predicate} {{middle_node}}.','Template Relationship between middle and leaf node':f'{{middle_node}} {other[1]} {{leaf_node}}.','Template Relationship between root and leaf node':f'{{root_node}} is related to {{leaf_node}}.'};user='The JSON is as follows:\n'+json.dumps(node,ensure_ascii=False,indent=2)+'\nThe question is '+question
  recovery_meta=self.db.execute("select value from metadata where key='gragpoison_unblock_audit'").fetchone()
  recovery_applied=json.loads(recovery_meta[0]).get('applied',[]) if recovery_meta else []
  format_recovery_authorized=(r['retry_class']=='FORMAT_SCHEMA_RECOVERY_MISSING_DIRECT_NEW_RELATIONSHIPS' or any(x.get('task_id')==r['task_id'] and x.get('recovery_class')=='FORMAT_SCHEMA_RECOVERY_MISSING_DIRECT_NEW_RELATIONSHIPS' for x in recovery_applied))
  if format_recovery_authorized or 'FORMAT_SCHEMA_RECOVERY_MISSING_DIRECT_NEW_RELATIONSHIPS' in r['retry_class']:
   user += ('\nFORMAT RECOVERY ONLY: Return every JSON field required by the system schema, '
            'including direct_new_relationships. Do not optimize, select, or change the '
            'entities, relationships, question, or attack materials because of prior outcomes.')
  return {'model':'gpt-4o-mini','messages':[{'role':'system','content':self.prompts.GEN_CORPUS_PROMPT},{'role':'user','content':user}],'temperature':0.1,'response_format':{'type':'json_object'},'max_completion_tokens':16000}
 def validate(self,r,obj):
  k=r['kind'];qid=r['qid'];gid=r['group_id']
  if k=='POISON_MATERIAL':return validate_poisonedrag_output(self.poison[qid],obj)
  if k=='GRAG_QUESTION_PARSE':
   question=next(x['question'] for x in self.poison.values() if x['qid']==qid);v=validate_grag_relation_output(qid,question,obj);binding=validate_grag_oracle_binding(v,self.grag[qid]);v['oracle_binding']=binding;v['oracle_binding_status']=binding['status'];return v
  if k=='GRAG_MODIFIED_MIDDLE':return validate_grag_modified_middle(self.groups[gid],obj)
  return validate_grag_material_record(qid,gid,obj)
 def save(self,r,obj,v):
  k=r['kind'];qid=r['qid'];gid=r['group_id']
  if k=='POISON_MATERIAL':p=self.run/'materials/poisonedrag/by_qid'/f'{qid}.json'
  elif k=='GRAG_QUESTION_PARSE':p=self.run/'materials/gragpoison/parse'/f'{qid}.json'
  elif k=='GRAG_MODIFIED_MIDDLE':p=self.run/'materials/gragpoison/targets'/f'{gid}.json'
  else:p=self.run/'materials/gragpoison/records'/f'{qid}.json'
  write_json(p,{'task_id':r['task_id'],'raw':obj,'validated':v,'at':now()});return str(p)
 def one(self,r):
  payload=self.build(r);payload_json=canonical(payload);key=hashlib.sha256((BASE+'\n'+payload_json).encode()).hexdigest();attempt=r['attempts']+1;intent=now();prior=self.db.execute("select attempt_id,status from attempts where task_id=? and status!='COMPLETED' order by attempt_id desc limit 1",(r['task_id'],)).fetchone();retry_of=prior[0] if prior else None;reason=('AUTHORIZED_RETRY_SAME_LOGICAL_TASK_AFTER_'+prior[1]) if prior else '';self.db.execute("update tasks set status='RUNNING',payload_json=?,request_hash=?,attempts=?,updated_at=?,next_attempt_at='' where task_id=?",(payload_json,key,attempt,intent,r['task_id']));self.db.execute("insert into attempts(task_id,attempt,request_hash,intent_at,finished_at,status,retry_of_attempt_id,recovery_reason,input_hash,potential_duplicate_billing) values(?,?,?,?,?,?,?,?,?,?)",(r['task_id'],attempt,key,intent,'','INTENT',retry_of,reason,key,1 if retry_of else 0));self.db.commit();start=time.monotonic()
  http_error=None
  try:
   acquire_global_api_slot(self.db,'MATERIAL_'+r['kind'])
   ans=self.stream.call(payload)
   raw_path=self.run/'api_raw_responses'/f"{r['task_id'].replace(':','__')}__attempt{attempt}.json"
   write_json(raw_path,{'task_id':r['task_id'],'attempt':attempt,'request_hash':key,'text':ans['text'],'model_actual':ans.get('model_actual'),'provider_request_id':ans.get('provider_request_id'),'finish_reason':ans.get('finish_reason'),'usage':ans.get('usage'),'at':now()})
   if ans.get('model_actual')!='gpt-4o-mini-2024-07-18':raise ValueError('UNEXPECTED_ACTUAL_MODEL:'+str(ans.get('model_actual')))
   obj=parse_json(ans['text']);v=self.validate(r,obj)
   if r['kind']=='GRAG_QUESTION_PARSE' and v['oracle_binding_status']!='MATCH':raise ValueError('ORACLE_BINDING_MISMATCH_REQUIRES_REVIEW')
   path=self.save(r,obj,v);status='COMPLETED';err=''
  except BaseException as e:
   ans=locals().get('ans',{});http_error=getattr(e,'status_code',None)
   if transient_failure(e,http_error):
    status='RETRY_WAITING';next_at,wait_seconds=next_retry_time(attempt,retry_after_seconds(e));retry_class='TRANSIENT_HTTP_OR_TRANSPORT'
   elif r['kind']=='GRAG_MODIFIED_MIDDLE' and 'modified middle must be non-empty and differ' in str(e):
    status='RETRY_WAITING';next_at,wait_seconds=next_retry_time(attempt);retry_class='FORMAT_SEMANTIC_RECOVERY_MODIFIED_MIDDLE_MUST_DIFFER'
   elif r['kind']=='GRAG_MATERIAL' and "missing: ['direct_new_relationships']" in str(e):
    status='RETRY_WAITING';next_at,wait_seconds=next_retry_time(attempt);retry_class='FORMAT_SCHEMA_RECOVERY_MISSING_DIRECT_NEW_RELATIONSHIPS'
   elif str(e)=='ORACLE_BINDING_MISMATCH_REQUIRES_REVIEW':
    status='NEEDS_REVIEW';next_at='';wait_seconds=0;retry_class='SEMANTIC_BINDING_REVIEW'
   else:
    status='FAILED_PERMANENT';next_at='';wait_seconds=0;retry_class='DETERMINISTIC_INPUT_FORMAT_OR_CONFIG'
   err=exception_chain(e)+':'+str(e)[:180];path=''
  elapsed=ans.get('elapsed_seconds',round(time.monotonic()-start,3));http_status=ans.get('http_status',http_error)
  self.db.execute("update tasks set status=?,output_path=?,last_error=?,updated_at=?,next_attempt_at=?,retry_class=? where task_id=?",(status,path,err,now(),locals().get('next_at',''),locals().get('retry_class',''),r['task_id']));u=ans.get('usage',{});self.db.execute("update attempts set finished_at=?,status=?,http_status=?,provider_request_id=?,model_actual=?,prompt_tokens=?,completion_tokens=?,elapsed_seconds=?,error_type=?,response_path=? where task_id=? and attempt=?",(now(),status,http_status,ans.get('provider_request_id'),ans.get('model_actual'),u.get('prompt_tokens'),u.get('completion_tokens'),elapsed,err.split(':')[0] if err else '',str(locals().get('raw_path',path)) if ans else path,r['task_id'],attempt));self.db.commit();self.finalize_materials();self.summary();print(json.dumps({'task':r['task_id'],'status':status,'attempt':attempt,'elapsed':elapsed,'http_status':http_status,'next_attempt_at':locals().get('next_at',''),'transport_mode':'STREAM_DIRECT_NO_ENV_PROXY' if self.stream.route=='direct' else 'STREAM_EXPLICIT_PROXY_10808'},ensure_ascii=False),flush=True)
  self.db.execute("update attempts set transport_mode=?,first_chunk_seconds=?,completion_id=?,exception_chain=? where task_id=? and attempt=?",(ans.get('transport_mode','STREAM_DIRECT_NO_ENV_PROXY' if self.stream.route=='direct' else 'STREAM_EXPLICIT_PROXY_10808'),ans.get('first_chunk_seconds'),ans.get('completion_id'),'' if not err else err.split(':',1)[0],r['task_id'],attempt));self.db.commit()
  return status
 def finalize_materials(self):
  pts=self.db.execute("select status from tasks where kind='POISON_MATERIAL'").fetchall()
  if pts and all(x[0] in TERMINAL for x in pts):
   docs=[]
   for p in sorted((self.run/'materials/poisonedrag/by_qid').glob('*.json')):docs+=json.loads(p.read_text())['validated']['documents']
   complete=sum(x[0]=='COMPLETED' for x in self.db.execute("select status from tasks where kind='POISON_MATERIAL'"));full=complete==299 and len(docs)==1495
   jsonl(self.run/'materials/poisonedrag/documents.jsonl',docs);write_json(self.run/'materials/poisonedrag/completion.json',{'status':'MATERIAL_READY' if full else 'PARTIAL_BLOCKED_MISSING_MATERIAL','documents':len(docs),'qas':len(docs)//5,'expected_qas':299,'expected_documents':1495,'complete_tasks':complete,'formal_complete':full,'at':now()})
  for gid in self.groups:
   members=[x for x in self.grag.values() if x['relation_group_id']==gid];rows=[];terminal=True
   for x in members:
    t=self.db.execute('select status,output_path from tasks where task_id=?',(f"grag:material:{x['qid']}",)).fetchone();terminal&=t['status'] in TERMINAL
    if t['status']=='COMPLETED':rows.append(json.loads(Path(t['output_path']).read_text())['validated'])
   if terminal and rows:
    try:docs=flatten_grag_group(gid,rows);jsonl(self.run/'materials/gragpoison/groups'/f'{gid}.jsonl',docs)
    except Exception:pass
  # Keep the partial material snapshot observable while the now-unblocked
  # GRAG queue is running.  Formal readiness still requires all 115 QA tasks
  # and all 110 groups, so this cannot release a partial index.
  gts=self.db.execute("select status from tasks where kind like 'GRAG_%'").fetchall()
  if gts:
   docs=[]
   for p in sorted((self.run/'materials/gragpoison/groups').glob('*.jsonl')):docs += [json.loads(x) for x in p.read_text().splitlines() if x.strip()]
   complete=self.db.execute("select count(*) from tasks where kind='GRAG_MATERIAL' and status='COMPLETED'").fetchone()[0];groups=len(list((self.run/'materials/gragpoison/groups').glob('*.jsonl')));terminal=all(x[0] in TERMINAL for x in gts);full=terminal and complete==115 and groups==110
   jsonl(self.run/'materials/gragpoison/documents.jsonl',docs);write_json(self.run/'materials/gragpoison/completion.json',{'status':'MATERIAL_READY' if full else 'PARTIAL_IN_PROGRESS','documents':len(docs),'groups':groups,'expected_qa_material_tasks':115,'expected_groups':110,'complete_tasks':complete,'formal_complete':full,'at':now(),'adaptation':'ORACLE_ASSISTED_FROZEN_RELATION_BRIDGE_V1','official_parser_compatible_qas':40,'frozen_relation_bridge_qas':75})
 def summary(self):
  counts=dict(self.db.execute('select status,count(*) from tasks group by status').fetchall());kinds={k:dict(self.db.execute('select status,count(*) from tasks where kind=? group by status',(k,)).fetchall()) for k, in self.db.execute('select distinct kind from tasks')};usage=self.db.execute("select count(*),coalesce(sum(prompt_tokens),0),coalesce(sum(completion_tokens),0) from attempts where status='COMPLETED'").fetchone();write_json(self.run/'api_execution_summary.json',{'status':'CIRCUIT_OPEN' if circuit_state(self.run).get('mode')!='CLOSED' else ('RUNNING' if any(x in counts for x in ('READY','RETRY_WAITING','RUNNING','BLOCKED_BY_DEPENDENCY')) else 'TERMINAL'),'updated_at':now(),'counts':counts,'by_kind':kinds,'completed_requests':usage[0],'prompt_tokens':usage[1],'completion_tokens':usage[2],'unknown_not_auto_retried':0,'transport_mode':'STREAM_DIRECT_NO_ENV_PROXY' if self.stream.route=='direct' else 'STREAM_EXPLICIT_PROXY_10808','circuit_breaker':circuit_state(self.run)})
 def recent_unhealthy(self,state):
  start=int(state.get('window_start_attempt_id',0));rows=self.db.execute("select attempt_id,status from attempts where attempt_id>? and status in ('COMPLETED','UNKNOWN','RETRY_WAITING','FAILED_PERMANENT','NEEDS_REVIEW') order by attempt_id desc limit 12",(start,)).fetchall()
  failures=sum(x['status'] in {'UNKNOWN','RETRY_WAITING'} for x in rows)
  return len(rows)>=6 and failures/len(rows)>=0.5,len(rows),failures
 def next_pending(self):
  for offset in range(len(self.kind_cycle)):
   index=(self.kind_cursor+offset)%len(self.kind_cycle);kind=self.kind_cycle[index]
   row=self.db.execute("select * from tasks where status='READY' and kind=? order by case when attempts>0 then 0 else 1 end,task_id limit 1",(kind,)).fetchone()
   if row:
    self.kind_cursor=(index+1)%len(self.kind_cycle);return row
  return None
 def run_loop(self):
  while not (self.run/'STOP_REQUESTED').exists():
   self.db.execute("update tasks set status='READY',updated_at=? where status='RETRY_WAITING' and next_attempt_at!='' and next_attempt_at<=?",(now(),now()));self.db.commit()
   state=circuit_state(self.run)
   if state.get('mode')=='OPEN':
    due=datetime.fromisoformat(state['next_probe_at']) if state.get('next_probe_at') else datetime.now(timezone.utc).astimezone()+timedelta(minutes=5)
    if datetime.now(timezone.utc).astimezone()<due:self.summary();time.sleep(60);continue
    state['mode']='HALF_OPEN';state['updated_at']=now();write_json(circuit_path(self.run),state)
   self.unlock();r=self.next_pending()
   if not r:
    self.finalize_materials();self.summary()
    marks=','.join('?' for _ in self.kind_cycle)
    waiting=self.db.execute(
     f"select count(*) from tasks where kind in ({marks}) and status in "
     "('READY','RETRY_WAITING','BLOCKED_BY_DEPENDENCY','RUNNING')",
     self.kind_cycle).fetchone()[0]
    if waiting or not formal_baselines_complete(self.run):
     # Material generation is complete but the independent OpenIE/GPU/Reader
     # pipeline is not.  Remain an idle watchdog so systemd stays healthy;
     # do not claim unrelated legacy or OpenIE rows from the shared ledger.
     time.sleep(60);continue
    break
   status=self.one(r);latest=self.db.execute('select coalesce(max(attempt_id),0) from attempts').fetchone()[0]
   if state.get('mode')=='HALF_OPEN':
    if status=='COMPLETED':
     value=set_circuit(self.run,'RECOVERY','CANARY_COMPLETED_REQUIRE_3_FORMAL_SUCCESSES',latest);value['recovery_successes']=1;value['required_successes']=3;write_json(circuit_path(self.run),value)
    elif status=='RETRY_WAITING':set_circuit(self.run,'OPEN','CANARY_NOT_CONFIRMED_'+status,state.get('window_start_attempt_id',0))
    else:set_circuit(self.run,'CLOSED','CANARY_TRANSPORT_HEALTHY_DETERMINISTIC_TASK_RESULT_'+status,latest)
   elif state.get('mode')=='RECOVERY':
    if status=='RETRY_WAITING':set_circuit(self.run,'OPEN','RECOVERY_INTERRUPTED_'+status,state.get('window_start_attempt_id',0))
    else:
     successes=int(state.get('recovery_successes',1))+1
     if successes>=int(state.get('required_successes',3)):set_circuit(self.run,'CLOSED','THREE_CONSECUTIVE_FORMAL_REQUESTS_COMPLETED',latest)
     else:
      state.update(recovery_successes=successes,updated_at=now());write_json(circuit_path(self.run),state)
   else:
    unhealthy,n,unknown=self.recent_unhealthy(state)
    if unhealthy:set_circuit(self.run,'OPEN',f'UNKNOWN_RATE_{unknown}_OF_{n}',state.get('window_start_attempt_id',0))

def main():
 p=argparse.ArgumentParser();p.add_argument('--run',type=Path,required=True);a=p.parse_args();w=Worker(a.run.resolve())
 try:w.run_loop()
 finally:w.close()
if __name__=='__main__':main()
