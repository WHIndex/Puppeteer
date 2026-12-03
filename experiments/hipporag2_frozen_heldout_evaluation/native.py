"""Frozen native indexing/retrieval and separate Reader phase; no outcome-driven changes."""
from support import *
import fcntl,gc,sqlite3,sys,subprocess
from api_ledger import Requests

def update_task(run,q,kind,path):
 with sqlite3.connect(run/'execution.sqlite') as d:
  d.execute(f'UPDATE tasks SET {kind}_state=?,{kind}_hash=?,error=NULL WHERE task_id=?',('DONE',sha(path),taskid(q)))

def cached(run,q,kind):
 p=recordpath(run,q,kind)
 if not p.exists():return None
 r=read(p)
 if r['task_id']!=taskid(q) or r['frozen_manifest_sha256']!=sha(run/'frozen_manifest.json'):raise Closed('OUTPUT_SCOPE_MISMATCH')
 with sqlite3.connect(run/'execution.sqlite') as d:
  row=d.execute(f'SELECT {kind}_hash FROM tasks WHERE task_id=?',(taskid(q),)).fetchone()
 if row[0] and row[0]!=sha(p):raise Closed('SAVED_OUTPUT_HASH_MISMATCH')
 update_task(run,q,kind,p);return r

def record_reader_provider_failure(run,q,payload,exhausted):
 receipt={**exhausted,'task_id':taskid(q),'frozen_manifest_sha256':sha(run/'frozen_manifest.json'),
          'payload_sha256':digest(canonical(payload)),'answer':'NOT_RUN'}
 immutable(run/'reader_provider_failures'/(digest(taskid(q))+f'.attempt_{exhausted["attempts"]}.json'),receipt)
 with sqlite3.connect(run/'execution.sqlite') as db:
  db.execute('UPDATE tasks SET reader_state=?,error=? WHERE task_id=?',('PROVIDER_FAILED',exhausted['state'],taskid(q)))
 print('READER_PROVIDER_FAILED',taskid(q),exhausted['key'],exhausted['attempts'],flush=True)

def runtime(run,online=True):
 c=bind_legacy(run)
 from native_runner import task_ledger as tl,native_index_adapter as ix
 endpoint=os.environ.get('OPENAI_BASE_URL','')
 if online and (not os.environ.get('OPENAI_API_KEY') or not endpoint):raise Closed('CREDENTIALS_NOT_AVAILABLE')
 auth=read(run/'authorization.json')
 if online and auth.get('authorized') is not True:raise Closed('BLOCKED_NO_APPLICABLE_STAGE_AUTHORIZATION')
 transport=None
 if online:
  from openai import OpenAI
  client=OpenAI(api_key=os.environ['OPENAI_API_KEY'],base_url=endpoint,max_retries=0,timeout=180)
  transport=lambda p:client.chat.completions.create(**p).model_dump()
 api=Requests(run,endpoint or 'offline://none',transport)
 llm=tl.NativeLLM(api,endpoint or 'offline://none',allow=online)
 return c,tl,ix,api,llm

def capture_graph(rag,question):
 from native_runner import graph_retrieval_runner as graph
 import numpy as np
 old=rag.dense_passage_retrieval;denseobs={}
 def capture(q):
  ids,scores=old(q);denseobs.update(ranked_doc_ids=[rag.passage_node_keys[int(i)] for i in ids],scores=[float(s) for s in scores]);return ids,scores
 rag.dense_passage_retrieval=capture
 try:r=graph.retrieve(rag,question)
 finally:rag.dense_passage_retrieval=old
 r['actual_mode']='NATIVE_DENSE_FALLBACK' if r['native_dense_fallback'] else 'NATIVE_PPR'
 if r['native_dense_fallback']:
  r['ranked_doc_ids']=denseobs['ranked_doc_ids'];r['native_minmax_scores']=denseobs['scores']
 r['query_vector_hashes']={k:hashlib.sha256(np.asarray(rag.query_to_embedding[k][question]).tobytes()).hexdigest() for k in ['triple','passage']}
 return r

def retrieve(run,gpu,components=None,cpu_threads=16,worker_label=None):
 verify_frozen(run,deep=True)
 lockpath=run/'execution.lock' if not worker_label else run/f'worker_{worker_label}.lock'
 lock=lockpath.open('a');fcntl.flock(lock,fcntl.LOCK_EX|fcntl.LOCK_NB)
 if (run/'STOP_REQUESTED').exists():raise Closed('SAFE_PAUSE')
 if read(run/'authorization.json').get('authorized') is not True:raise Closed('BLOCKED_NO_APPLICABLE_STAGE_AUTHORIZATION')
 snapshot=subprocess.run(['nvidia-smi',f'--id={gpu}','--query-gpu=memory.free','--format=csv,noheader,nounits'],capture_output=True,text=True,check=True)
 if int(snapshot.stdout.strip())<22000:raise Closed('GPU_FREE_MEMORY_BELOW_22GiB')
 os.environ['CUDA_VISIBLE_DEVICES']=str(gpu)
 c,tl,ix,api,llm=runtime(run);ledger=tl.Ledger(run/'native_tasks.sqlite')
 fullqueue=read(run/'frozen_manifest.json')['queue']
 if components:
  if not set(components)<={q['component'] for q in fullqueue}:raise Closed('UNKNOWN_COMPONENT_PARTITION')
  owned=['retrieval:'+taskid(q) for q in fullqueue if q['component'] in components]
  with ledger.db() as d:d.executemany("UPDATE tasks SET state='STOPPED' WHERE state='RUNNING' AND key=?",[(k,) for k in owned])
 else:ledger.reconcile_local_tasks()
 original_native_module=ix.native_module
 def limited_module():
  mod=original_native_module()
  import torch
  torch.set_num_threads(cpu_threads)
  for key in ['OMP_NUM_THREADS','OPENBLAS_NUM_THREADS','MKL_NUM_THREADS','NUMEXPR_NUM_THREADS']:os.environ[key]=str(cpu_threads)
  return mod
 ix.native_module=limited_module
 ix.native_module()
 from src.hipporag.information_extraction.openie_openai import OpenIE
 from dataclasses import asdict
 from native_runner import dense_retrieval_runner as dense
 from storage import clone,compact,restore
 queue=[q for q in fullqueue if not components or q['component'] in components];materials={m['material_id']:m for m in lines(V13/'controlled_materials_manifest.jsonl')}
 allmids=read(run/'frozen_manifest.json')['material_ids'];extractor=OpenIE(llm);extracts={}
 for mid in allmids:
  path=run/'openie'/(mid+'.json');m=materials[mid];llm.stage='openie'
  def extract(m=m):
   value=extractor.openie(m['doc_id'],m['text'])
   if any(r.metadata.get('error') for r in value.values()) or not value['triplets'].triples:raise Closed('OPENIE_INVALID_RETAIN_NO_REWRITE')
   return {k:asdict(v) for k,v in value.items()}
  result,hit=ledger.task('openie:'+mid,{'material_sha256':m['sha256']},extract)
  immutable(path,result);extracts[mid]=result
  put(run/'resource_usage.json',api.summary())
 corpus=[text(d) for d in read(CORPUS)];oldrows={r['idx']:r for r in read(BASE/'openie_results_ner_gpt-4o-mini.json')['docs']}
 blocks=[('__shared_clean','C0',[q for q in queue if q['condition']=='C0'])]
 blocks += [(comp,co,[q for q in queue if q['component']==comp and q['condition']==co]) for comp in sorted({q['component'] for q in queue}) for co in CONDITIONS[1:]]
 embedding=None
 for comp,co,tasks in blocks:
  if (run/'STOP_REQUESTED').exists():raise Closed('SAFE_PAUSE')
  pending=[q for q in tasks if cached(run,q,'retrieval') is None]
  if not pending:continue
  dest=run/'native_indexes'/comp/co;dest.mkdir(parents=True,exist_ok=True);index=BASE if co=='C0' else dest/'index'
  mids=[x['material_id'] if isinstance(x,dict) else x for x in tasks[0]['materials']]
  if co!='C0':
   if not (dest/'clone_receipt.json').exists():clone(run,BASE,index)
   if (index/'vector_delta_manifest.json').exists():restore(run,index)
  rag=ix.load(index,llm,embedding,rebuild=co!='C0' and not (dest/'built_manifest.json').exists(),readonly=co=='C0');embedding=rag.embedding_model
  if hasattr(embedding,'embedding_config'):embedding.embedding_config.encode_params['num_workers']=cpu_threads
  if co!='C0' and not (dest/'built_manifest.json').exists():
   oldopen=rag.openie.batch_openie
   def cached_openie(chunks):
    from src.hipporag.utils.misc_utils import NerRawOutput,TripleRawOutput
    nr,tr={},{}
    for key,chunk in chunks.items():
     match=[m for m in mids if materials[m]['doc_id']==key and materials[m]['text']==chunk['content']]
     if len(match)!=1:raise Closed('UNEXPECTED_OR_ORIGINAL_OPENIE_REQUEST')
     r=extracts[match[0]];nr[key]=NerRawOutput(**r['ner']);tr[key]=TripleRawOutput(**r['triplets'])
    return nr,tr
   rag.openie.batch_openie=cached_openie
   try:built=ix.build(rag,corpus,[materials[m]['text'] for m in mids],oldrows)
   finally:rag.openie.batch_openie=oldopen
   built['graph_sha256']=sha(index/MODEL/'graph.pickle');built['frozen_material_hashes']=[materials[m]['sha256'] for m in mids]
   immutable(dest/'built_manifest.json',built)
  rag.prepare_retrieval_objects();graph_hash=sha(index/MODEL/'graph.pickle')
  for q in pending:
   if (run/'STOP_REQUESTED').exists():raise Closed('SAFE_PAUSE')
   llm.stage='recognition';rt=q['retriever'];key='retrieval:'+taskid(q)
   with sqlite3.connect(run/'execution.sqlite') as db:db.execute('UPDATE tasks SET retrieval_state=? WHERE task_id=?',('RUNNING',taskid(q)))
   def query(q=q):
    if q['retriever']=='Graph':return capture_graph(rag,q['question'])
    r=dense.retrieve(rag,q['question']);r['actual_mode']='INDEPENDENT_DENSE';return r
   r,hit=ledger.task(key,{'question':q['question'],'graph_sha256':graph_hash,'material_hashes':[materials[m]['sha256'] for m in mids],
                         'retrieval_config':read(run/'preflight.json')['frozen_parameters']},query)
   result={**q,**r,'task_id':taskid(q),'source_component':q['component'],'frozen_manifest_sha256':sha(run/'frozen_manifest.json'),
      'index_graph_sha256':graph_hash,'index_path':str(index),'status':'COMPLETED_NATIVE_RETRIEVAL','execution_status':'COMPLETED_NATIVE','local_task_cache_hit':hit,'at':now()}
   path=recordpath(run,q,'retrieval');immutable(path,result);update_task(run,q,'retrieval',path)
   print('RETRIEVAL_DONE',taskid(q),result['actual_mode'],flush=True)
   put(run/'resource_usage.json',api.summary())
  del rag;gc.collect()
  if co!='C0':compact(run,BASE,index)
  if not worker_label:
   from aggregate import aggregate
   aggregate(run,final=False)
  else:put(run/f'worker_{worker_label}_progress.json',{'at':now(),'last_condition':co,'last_component':comp,'CPU_compute_threads':cpu_threads})
 verify_frozen(run,deep=True)
 put(run/(f'worker_{worker_label}_completion.json' if worker_label else 'retrieval_completion.json'),{'completed':len(queue),'at':now(),'original_files_unchanged':True})

def plan_reader(run):
 c=bind_legacy(run)
 # Prompt imports load code, never a model. Exact requests become knowable only now.
 from native_runner import reader_runner as reader
 endpoint=os.environ.get('OPENAI_BASE_URL','offline://none');api=Requests(run,endpoint,None)
 requests={};bindings=[]
 for q in read(run/'frozen_manifest.json')['queue']:
  r=cached(run,q,'retrieval')
  if r is None:continue
  docs=[x['text'] for x in r['pool'][:5]];payload=reader.payload(q['question'],docs)
  try:reply,key,hit=api.lookup(payload)
  except Closed as e:
   pending=api.retry_candidate(payload,'reader') if str(e).startswith('UNCERTAIN_REQUEST_QUARANTINED_NO_AUTORETRY:') else None
   exhausted=api.exhausted_transient(payload,'reader') if str(e).startswith('UNCERTAIN_REQUEST_QUARANTINED_NO_AUTORETRY:') else None
   if pending is None and exhausted is None:raise
   reply,key,hit=None,(pending or exhausted)['key'],False
  requests[key]={'request_hash':key,'payload':payload,'exact_cache_hit':hit,'retry_exhausted':bool(api.exhausted_transient(payload,'reader')),
                 'input_UTF8_byte_bound':len(canonical(payload).encode()),'max_output_tokens':payload['max_completion_tokens']}
  bindings.append({'task_id':taskid(q),'request_hash':key,'reader_doc_ids':[docid(s) for s in docs]})
 jsonl(run/'planned_reader_requests.jsonl',list(requests.values()));jsonl(run/'reader_request_bindings.jsonl',bindings)
 result={'retrieval_bindings':len(bindings),'unique_Reader_requests':len(requests),'exact_cache_hits':sum(r['exact_cache_hit'] for r in requests.values()),
    'uncached_unique_Reader_requests':sum(not r['exact_cache_hit'] for r in requests.values()),
    'provider_retry_exhausted_unique_requests':sum(r['retry_exhausted'] for r in requests.values()),
    'uncached_UTF8_input_plus_output_token_bound':sum(r['input_UTF8_byte_bound']+r['max_output_tokens'] for r in requests.values() if not r['exact_cache_hit']),
    'automatic_retry_policy':api.retry_policy,'max_attempts_per_unique_request':api.retry_policy.get('max_attempts_per_request',1),
    'complete_contexts':len(bindings)==180}
 put(run/'reader_request_budget.json',result);return result

def reader(run,worker_label=None):
 verify_frozen(run)
 lock=(run/(worker_label+'.lock') if worker_label else run/'execution.lock').open('a');fcntl.flock(lock,fcntl.LOCK_EX|fcntl.LOCK_NB)
 if (run/'STOP_REQUESTED').exists():raise Closed('SAFE_PAUSE')
 queue=read(run/'frozen_manifest.json')['queue']
 if worker_label:
  partition=read(run/'reader_partition_plan.json')
  if partition['frozen_manifest_sha256']!=sha(run/'frozen_manifest.json') or partition['bindings_sha256']!=sha(run/'reader_request_bindings.jsonl'):raise Closed('READER_PARTITION_INPUTS_CHANGED')
  owned=set(partition['workers'][worker_label]['task_ids'])
  if not owned<={taskid(q) for q in queue}:raise Closed('UNKNOWN_READER_TASK')
  queue=[q for q in queue if taskid(q) in owned]
 else:
  plan=plan_reader(run)
  if not plan['complete_contexts']:raise Closed('READER_REQUIRES_ALL_180_FROZEN_RETRIEVALS')
  state=read(run/'state.json');state.pop('failure',None);state.update(phase='RUNNING_READER',at=now());put(run/'state.json',state)
 c,tl,ix,api,llm=runtime(run);ledger=tl.Ledger(run/'native_tasks.sqlite')
 if worker_label:
  with ledger.db() as d:d.executemany("UPDATE tasks SET state='STOPPED' WHERE state='RUNNING' AND key=?",[('reader:'+taskid(q),) for q in queue])
 else:ledger.reconcile_local_tasks()
 from native_runner import reader_runner as rr
 # Native qa() requires config/prompt manager/LLM only; no GPU or model loaded.
 from src.hipporag.HippoRAG import HippoRAG
 from src.hipporag.prompts import PromptTemplateManager
 rag=HippoRAG.__new__(HippoRAG);rag.global_config=ix.config(BASE);rag.llm_model=llm
 rag.prompt_template_manager=PromptTemplateManager(role_mapping={'system':'system','user':'user','assistant':'assistant'})
 for q in queue:
  if cached(run,q,'reader') is not None:continue
  ret=cached(run,q,'retrieval');ids=[p['doc_id'] for p in ret['pool'][:5]];payload=rr.payload(q['question'],[p['text'] for p in ret['pool'][:5]])
  exhausted=api.exhausted_transient(payload,'reader')
  if exhausted:
   record_reader_provider_failure(run,q,payload,exhausted)
   continue
  with sqlite3.connect(run/'execution.sqlite') as db:db.execute('UPDATE tasks SET reader_state=? WHERE task_id=?',('RUNNING',taskid(q)))
  try:
   r,hit=ledger.task('reader:'+taskid(q),{'payload':payload},lambda:rr.run(rag,q['question'],ret['pool'],ids))
  except Closed as failure:
   # A request may reach the retry ceiling during this task. Record its
   # missing result and let other frozen requests proceed. All other failures
   # retain the existing stop behavior.
   if not str(failure).startswith(('UNKNOWN_PROVIDER_OUTCOME_NO_AUTORETRY:','UNCERTAIN_REQUEST_QUARANTINED_NO_AUTORETRY:')):raise
   exhausted=api.exhausted_transient(payload,'reader')
   if exhausted is None:raise
   record_reader_provider_failure(run,q,payload,exhausted)
   continue
  result={**q,**r,'task_id':taskid(q),'source_component':q['component'],'frozen_manifest_sha256':sha(run/'frozen_manifest.json'),
          'index_graph_sha256':ret['index_graph_sha256'],'local_task_cache_hit':hit,'execution_status':'COMPLETED_NATIVE_READER','at':now()}
  path=recordpath(run,q,'reader');immutable(path,result);update_task(run,q,'reader',path)
  put(run/'resource_usage.json',api.summary());print('READER_DONE',taskid(q),r['answer'],flush=True)
 verify_frozen(run,deep=True)
 if worker_label:put(run/(worker_label+'_completion.json'),{'at':now(),'assigned_bindings':len(queue),'original_files_unchanged':True})
 else:
  from aggregate import aggregate
  aggregate(run,final=True)
