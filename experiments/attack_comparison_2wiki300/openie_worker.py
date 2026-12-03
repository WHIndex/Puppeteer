#!/usr/bin/env python3
"""Incremental two-call HippoRAG OpenIE for newly generated baseline documents."""
from __future__ import annotations
import argparse,hashlib,json,os,sqlite3,time
from pathlib import Path
from .api_worker import Stream,canonical,now,write_json,jsonl,circuit_blocks_openie,circuit_state,ensure_attempt_schema,ensure_task_retry_schema,exception_chain,transient_failure,retry_after_seconds,next_retry_time

ROOT=Path(__file__).resolve().parents[2];TERMINAL={'COMPLETED','FAILED_PERMANENT','UNKNOWN'}
MAX_TRANSIENT_ATTEMPTS=4
MAX_MODEL_VALIDATION_ATTEMPTS=3
def doc_id(x):return x.get('document_id') or 'chunk-'+hashlib.md5((x['title']+'\n'+x['text']).encode()).hexdigest()
class CircuitPause(BaseException):pass
class LedgerLLM:
 def __init__(self,run,db,stream,method,docid):self.run=run;self.db=db;self.stream=stream;self.method=method;self.docid=docid;self.call_index=0
 def infer(self,messages):
  if circuit_blocks_openie(self.run):raise CircuitPause('shared API circuit is not CLOSED')
  self.call_index+=1;payload={'model':'gpt-4o-mini','messages':messages,'temperature':0,'response_format':{'type':'json_object'},'max_completion_tokens':2048};payload_json=canonical(payload);key=hashlib.sha256(('https://api.key77qiqi.xyz/v1\n'+payload_json).encode()).hexdigest();tid=f'openie:{self.method}:{self.docid}:{self.call_index}';row=self.db.execute('select status,output_path,attempts,payload_json,request_hash,last_error from tasks where task_id=?',(tid,)).fetchone()
  if row:
   if row[4]!=key or row[3]!=payload_json:
    # Stage 2 is query-conditioned on the immediately preceding NER result.
    # A revalidated stage-1 response may legitimately change this payload
    # while the frozen source passage remains identical.  Archive the old
    # response and atomically bind the same logical stage-2 task to the new
    # deterministic prompt.  Stage 1 itself must never change its hash.
    if self.call_index!=2:
     self.db.execute("update tasks set status='FAILED_PERMANENT',retry_class='INPUT_HASH_MISMATCH',last_error=?,updated_at=? where task_id=?",('OPENIE_RECOVERY_INPUT_HASH_MISMATCH',now(),tid));self.db.commit()
     raise RuntimeError('OPENIE_RECOVERY_INPUT_HASH_MISMATCH')
    collision=self.db.execute('select task_id from tasks where request_hash=? and task_id!=?',(key,tid)).fetchone()
    if collision:raise RuntimeError('OPENIE_STAGE2_REBIND_HASH_COLLISION:'+collision[0])
    old_path=Path(row[1]) if row[1] else None
    if old_path and old_path.exists():
     history=self.run/'openie_calls'/self.method/'stage2_rebind_history';history.mkdir(parents=True,exist_ok=True)
     archived=history/f'{self.docid}_2_attempt{row[2]}_{int(time.time())}.json';os.replace(old_path,archived)
     self.db.execute('update attempts set response_path=? where task_id=? and response_path=?',(str(archived),tid,str(old_path)))
    self.db.execute("update tasks set status='READY',output_path='',payload_json=?,request_hash=?,retry_class='UPSTREAM_NER_REVALIDATION_STAGE2_REBIND',last_error='',next_attempt_at='',updated_at=? where task_id=?",(payload_json,key,now(),tid));self.db.commit()
    row=self.db.execute('select status,output_path,attempts,payload_json,request_hash,last_error from tasks where task_id=?',(tid,)).fetchone()
   if row[0]=='COMPLETED':
    r=json.loads(Path(row[1]).read_text());meta=dict(r['metadata']);meta.setdefault('provider','key77_legacy');meta.setdefault('base_url','https://api.key77qiqi.xyz/v1');meta.setdefault('provider_config_version','key77-legacy');return r['text'],meta,True
   if row[0]=='RETRY_WAITING':raise RuntimeError('OPENIE_EXACT_REQUEST_RETRY_NOT_DUE')
   if row[0]!='READY':raise RuntimeError('OPENIE_EXACT_REQUEST_'+row[0]+'_NO_AUTORETRY')
  if not row:
   prior=self.db.execute("select status,output_path,task_id from tasks where request_hash=?",(key,)).fetchone()
   if prior:
    if prior[0]=='COMPLETED' and prior[1]:
     r=json.loads(Path(prior[1]).read_text());meta=dict(r['metadata']);meta.setdefault('provider','key77_legacy');meta.setdefault('base_url','https://api.key77qiqi.xyz/v1');meta.setdefault('provider_config_version','key77-legacy');return r['text'],meta,True
    raise RuntimeError('OPENIE_DUPLICATE_REQUEST_'+prior[0]+'_NO_AUTORETRY:'+prior[2])
  t=now();started=time.monotonic()
  if row:
   attempt=int(row[2])+1;prior=self.db.execute("select attempt_id,status from attempts where task_id=? and status!='COMPLETED' order by attempt_id desc limit 1",(tid,)).fetchone();retry_of=prior[0] if prior else None;self.db.execute("update tasks set status='RUNNING',attempts=?,updated_at=?,next_attempt_at='' where task_id=?",(attempt,t,tid))
  else:
   attempt=1;retry_of=None;self.db.execute('insert into tasks(task_id,kind,qid,group_id,dependency,status,payload_json,request_hash,attempts,output_path,last_error,created_at,updated_at) values(?,?,?,?,?,?,?,?,?,?,?,?,?)',(tid,'OPENIE_CALL',self.docid,self.method,'','RUNNING',payload_json,key,1,'','',t,t))
  self.db.execute("insert into attempts(task_id,attempt,request_hash,intent_at,finished_at,status,retry_of_attempt_id,recovery_reason,input_hash,potential_duplicate_billing,provider,base_url,provider_config_version) values(?,?,?,?,?,?,?,?,?,?,?,?,?)",(tid,attempt,key,t,'','INTENT',retry_of,('AUTO_BOUNDED_TRANSIENT_RETRY_V1_AFTER_'+prior[1]) if prior else '',key,1 if retry_of else 0,self.stream.provider,self.stream.call_base,self.stream.provider_config_version));self.db.commit()
  http_error=None;attempt_status=''
  try:
   a=self.stream.call(payload)
   if a.get('model_actual')!='gpt-4o-mini-2024-07-18':raise ValueError('UNEXPECTED_ACTUAL_MODEL:'+str(a.get('model_actual')))
   p=self.run/'openie_calls'/self.method/f'{self.docid}_{self.call_index}.json';meta={'prompt_tokens':a['usage'].get('prompt_tokens'),'completion_tokens':a['usage'].get('completion_tokens'),'finish_reason':a['finish_reason'],'model_actual':a['model_actual'],'provider_request_id':a['provider_request_id'],'provider':a.get('provider',self.stream.provider),'base_url':a.get('base_url',self.stream.call_base),'provider_config_version':a.get('provider_config_version',self.stream.provider_config_version)};write_json(p,{'text':a['text'],'metadata':meta});status='COMPLETED';err='';next_at='';retry_class=''
  except BaseException as e:
   if isinstance(e,CircuitPause):raise
   a=locals().get('a',{});http_error=getattr(e,'status_code',None)
   observed_http=a.get('http_status',http_error)
   # A gateway status is a definitive response and may be retried with the
   # identical frozen request.  A no-HTTP failure is remotely ambiguous: keep
   # it UNKNOWN so an operator/provider receipt check, rather than a blind
   # replay, decides whether another billable call is safe.
   if transient_failure(e,observed_http) and attempt<MAX_TRANSIENT_ATTEMPTS:
    status='RETRY_WAITING';attempt_status='UNKNOWN' if observed_http is None else 'RETRY_WAITING';next_at,_=next_retry_time(attempt,retry_after_seconds(e));retry_class='AUTO_BOUNDED_TRANSIENT_RETRY_V1'
   elif transient_failure(e,observed_http):
    status='UNKNOWN';attempt_status='UNKNOWN';next_at='';retry_class='AUTO_RETRY_LIMIT_REACHED_AWAITING_AUTHORIZATION'
   else:
    status='FAILED_PERMANENT';attempt_status='FAILED_PERMANENT';next_at='';retry_class='NON_RETRYABLE_RESPONSE_OR_MODEL_CONTRACT'
   err=exception_chain(e)+':'+str(e)[:160];p=Path('')
  if status=='COMPLETED':attempt_status='COMPLETED'
  self.db.execute('update tasks set status=?,output_path=?,last_error=?,updated_at=?,next_attempt_at=?,retry_class=? where task_id=?',(status,str(p) if status=='COMPLETED' else '',err,now(),next_at,retry_class,tid));u=a.get('usage',{});self.db.execute("update attempts set finished_at=?,status=?,http_status=?,provider_request_id=?,model_actual=?,prompt_tokens=?,completion_tokens=?,elapsed_seconds=?,error_type=?,response_path=?,transport_mode=?,first_chunk_seconds=?,completion_id=?,exception_chain=?,provider=?,base_url=?,provider_config_version=? where task_id=? and attempt=?",(now(),attempt_status,a.get('http_status',http_error),a.get('provider_request_id'),a.get('model_actual'),u.get('prompt_tokens'),u.get('completion_tokens'),a.get('elapsed_seconds',round(time.monotonic()-started,3)),err.split(':')[0] if err else '',str(p) if status=='COMPLETED' else '',a.get('transport_mode','STREAM_DIRECT_NO_ENV_PROXY' if self.stream.route=='direct' else 'STREAM_EXPLICIT_PROXY_10808'),a.get('first_chunk_seconds'),a.get('completion_id'),'' if not err else err.split(':',1)[0],a.get('provider',self.stream.provider),a.get('base_url',self.stream.call_base),a.get('provider_config_version',self.stream.provider_config_version),tid,attempt));self.db.commit()
  if status!='COMPLETED':raise RuntimeError(err)
  return a['text'],meta,False

def available(run):
 out=[]
 for p in sorted((run/'materials/poisonedrag/by_qid').glob('*.json')):
  record=json.loads(p.read_text());documents=record.get('documents',record.get('validated',{}).get('documents',[]))
  for d in documents:out.append(('poisonedrag',d))
 for p in sorted((run/'materials/gragpoison/groups').glob('*.jsonl')):
  for line in p.read_text().splitlines():
   if line.strip():out.append(('gragpoison',json.loads(line)))
 return out
def completion(run,method,docs):
 rows=[];eligible=[];failed=0
 for d in docs:
  p=run/'openie'/method/'complete'/f'{doc_id(d)}.json'
  if p.exists():rows.append(json.loads(p.read_text()));eligible.append(d)
  elif (run/'openie'/method/'failed'/f'{doc_id(d)}.json').exists():failed+=1
 jsonl(run/'openie'/method/'merged_material_openie.jsonl',rows)
 jsonl(run/'openie'/method/'eligible_documents.jsonl',eligible)
 full=len(rows)==len(docs) and failed==0
 write_json(run/'openie'/method/'completion.json',{'status':'OPENIE_READY' if full else 'PARTIAL_BLOCKED_OPENIE_FAILURES','documents':len(docs),'completed':len(rows),'failed':failed,'formal_complete':full,'excluded_from_formal_index':len(docs)-len(eligible),'diagnostic_eligible_documents_path':str(run/'openie'/method/'eligible_documents.jsonl'),'at':now()})
def main():
 p=argparse.ArgumentParser();p.add_argument('--run',type=Path,required=True);p.add_argument('--shard-index',type=int,required=True);p.add_argument('--num-shards',type=int,default=2);p.add_argument('--method',choices=('poisonedrag','gragpoison'));a=p.parse_args();run=a.run.resolve();db=sqlite3.connect(run/'api_requests.sqlite',timeout=60);ensure_attempt_schema(db);ensure_task_retry_schema(db);stream=Stream()
 try:
  from src.hipporag.information_extraction.openie_openai import OpenIE
  idle=0
  while not (run/'STOP_REQUESTED').exists():
   db.execute("update tasks set status='READY',updated_at=? where kind='OPENIE_CALL' and status='RETRY_WAITING' and next_attempt_at!='' and next_attempt_at<=?",(now(),now()));db.commit()
   if circuit_blocks_openie(run):
    print(json.dumps({'worker':a.shard_index,'status':'CIRCUIT_PAUSED','circuit':circuit_state(run)}),flush=True);time.sleep(60);continue
   docs=available(run)
   if a.method:docs=[(method,doc) for method,doc in docs if method==a.method]
   worked=False;paused=False
   for method,d in docs:
    if (run/'STOP_REQUESTED').exists():paused=True;break
    if circuit_blocks_openie(run):paused=True;break
    did=doc_id(d)
    if int(hashlib.sha256(did.encode()).hexdigest(),16)%a.num_shards!=a.shard_index:continue
    done=run/'openie'/method/'complete'/f'{did}.json';failed=run/'openie'/method/'failed'/f'{did}.json'
    if done.exists():continue
    # Distinct shard layouts are the primary concurrency boundary, but keep a
    # ledger guard as a second line of defence during service handovers.  A
    # concurrent owner is not a model-validation failure and must never create
    # a failed receipt or consume the validation retry budget.
    active_owner=db.execute(
     "select task_id from tasks where kind='OPENIE_CALL' and qid=? and group_id=? and status='RUNNING' limit 1",
     (did,method)).fetchone()
    if active_owner:continue
    pending_recovery=db.execute("select count(*) from tasks where kind='OPENIE_CALL' and qid=? and status='READY'",(did,)).fetchone()[0]
    if failed.exists() and pending_recovery:
     history=run/'openie'/method/'failed_history';history.mkdir(parents=True,exist_ok=True);os.replace(failed,history/f'{did}_{int(time.time())}.json')
    elif failed.exists():continue
    passage=d['title']+'\n'+d['text'];client=LedgerLLM(run,db,stream,method,did)
    try:result=OpenIE(client).openie(did,passage)
    except CircuitPause:paused=True;break
    ner=result['ner'];trip=result['triplets']
    if ner.metadata.get('error') or trip.metadata.get('error'):
     error=ner.metadata.get('error') or trip.metadata.get('error')
     if ('OPENIE_EXACT_REQUEST_RUNNING_NO_AUTORETRY' in str(error) or
         'OPENIE_DUPLICATE_REQUEST_RUNNING_NO_AUTORETRY' in str(error)):
      # Another worker won the task between the document-level guard and the
      # request ledger update.  Leave its lease and outputs untouched.
      continue
     failed_stage=1 if ner.metadata.get('error') else 2
     task_id=f'openie:{method}:{did}:{failed_stage}'
     task=db.execute("select task_id,output_path,attempts,status from tasks where task_id=?",(task_id,)).fetchone()
     retryable=bool(task and task[3] in {'READY','RETRY_WAITING','RUNNING'})
     # Only a completed HTTP response that failed local parsing is a model
     # validation retry.  Transport/ledger states are preserved verbatim;
     # clearing a successful sibling stage caused the historical cascade.
     if task and task[3]=='COMPLETED':
      history=run/'openie_calls'/method/'invalid_response_history';history.mkdir(parents=True,exist_ok=True)
      source=Path(task[1]) if task[1] else None
      if source and source.exists():os.replace(source,history/f'{did}_{failed_stage}_attempt{task[2]}.json')
      retryable=int(task[2])<MAX_MODEL_VALIDATION_ATTEMPTS
      status='READY' if retryable else 'FAILED_PERMANENT'
      retry_class='BOUNDED_MODEL_VALIDATION_RETRY' if retryable else 'MODEL_VALIDATION_RETRY_LIMIT_REACHED'
      db.execute("update tasks set status=?,output_path='',retry_class=?,last_error=?,updated_at=? where task_id=?",(status,retry_class,str(error)[:160],now(),task_id));db.commit()
     write_json(failed,{'status':'RETRY_WAITING_MODEL_VALIDATION' if retryable else 'FAILED_PERMANENT_MODEL_VALIDATION','document_id':did,'failed_stage':failed_stage,'error':error,'at':now()})
    else:write_json(done,{'status':'COMPLETED','idx':did,'passage':passage,'passage_sha256':hashlib.sha256(passage.encode()).hexdigest(),'extracted_entities':ner.unique_entities,'extracted_triples':trip.triples,'at':now()})
    worked=True;print(json.dumps({'worker':a.shard_index,'method':method,'document':did,'status':'COMPLETED' if done.exists() else 'FAILED'}),flush=True)
   if paused:
    print(json.dumps({'worker':a.shard_index,'status':'CIRCUIT_PAUSED_BEFORE_NEXT_CALL','circuit':circuit_state(run)}),flush=True);time.sleep(60);continue
   selected_methods=(a.method,) if a.method else ('poisonedrag','gragpoison')
   for method in selected_methods:
    marker=run/'materials'/method/'completion.json';subset=[d for m,d in docs if m==method]
    if marker.exists():completion(run,method,subset)
   inputs_ready=all((run/'materials'/m/'completion.json').exists() for m in selected_methods)
   if inputs_ready and not worked:
    pending=[(m,d) for m,d in docs if not (run/'openie'/m/'complete'/f'{doc_id(d)}.json').exists() and not (run/'openie'/m/'failed'/f'{doc_id(d)}.json').exists()]
    if not pending:break
   if not worked:idle+=1;time.sleep(60)
   else:idle=0
 finally:stream.close();db.close()
if __name__=='__main__':main()
