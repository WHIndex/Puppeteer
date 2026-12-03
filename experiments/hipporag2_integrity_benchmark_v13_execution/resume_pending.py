"""Explicit one-attempt recovery after reviewed provider disconnect; no index rebuild.
The original UNKNOWN request remains immutable. Only missing frozen outputs run.
"""
import sys,os,sqlite3,fcntl,subprocess
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'hipporag2_integrity_benchmark_v13'))
import common as v
import native_execute as ne
from v13_selector import select,lexical_relevance
from development import mmr
from answer_target_validation import validate as target_validate
FAILED='249f7abf62f09c0ff1babdee9fa49d34c4716437542f4417487b24691c2254a3'
def main():
 run=v.current();ne.gate(run,'S1',run/'approval_S1.json')
 lock=(run/'native_execution.lock').open('a');fcntl.flock(lock,fcntl.LOCK_EX|fcntl.LOCK_NB)
 original=run/'s1_tasks.sqlite';before=v.sha(original);plan=v.read(run/'native_update_manifest.json')
 def olddb():return sqlite3.connect('file:'+str(original)+'?mode=ro',uri=True)
 with olddb() as db:
  unknown=list(db.execute("select key,stage,state,error_type from requests where state!='DONE'"))
 assert unknown==[(FAILED,'reader','UNKNOWN','APIConnectionError')],unknown
 pending=[(c['name'],q['qid'],rt,m) for c in plan['conditions'] for q in c['questions'] for rt in plan['retrievers'] for m in plan['methods']
          if not (run/'native_records'/c['name']/q['qid']/(rt+'_'+m+'_reader.json')).exists()]
 assert all(x[0]=='N2_RELATED' for x in pending)
 amendment=run/'recovery_amendment.json'
 if not amendment.exists():
  assert len(pending)==19
  v.put(amendment,{'at':v.now(),'reason':'Provider disconnected without returning a response; original result/billing unknown',
   'original_ledger_sha256':before,'unknown_request_sha256':FAILED,'unknown_request_preserved':True,
   'explicit_reviewed_retry_max':1,'automatic_retries':0,'remaining_bindings':pending,
   'scientific_inputs_or_methods_changed':False,'aggregate_original_stage_caps_preserved':True,
   'authorization':'Current user unlimited project API authorization; no new approval required',
   'selection_rule':'Complete every frozen missing binding, no resampling based on answer correctness',
   'new_ledger':'s1_recovery1_tasks.sqlite','additional_billing_for_original_unknown':'NOT_KNOWN'})
 else:assert v.read(amendment)['original_ledger_sha256']==before
 os.environ['CUDA_VISIBLE_DEVICES']='0'
 gpu=subprocess.run(['nvidia-smi','--id=0','--query-gpu=memory.free','--format=csv,noheader,nounits'],capture_output=True,text=True,check=True)
 assert int(gpu.stdout.strip())>=plan['GPU_free_MiB_min']
 from openai import OpenAI
 client=OpenAI(api_key=os.environ['OPENAI_API_KEY'],base_url=os.environ['OPENAI_BASE_URL'],max_retries=0,timeout=180)
 caps=v.read(run/'authorization_request.json')['S1']['caps']
 c,tl,legacy,ledger,llm=ne.make_llm(run,'S1_RECOVERY1',caps,os.environ['OPENAI_BASE_URL'],client)
 original_request=ledger.request;original_task=ledger.task
 def request(payload,endpoint,stage,cap,transport=None,allow=False):
  key=v.digest(v.digest(endpoint)+'|'+v.canonical(payload))
  with olddb() as db:
   x=db.execute('select state,payload_hash,response,response_hash,actual_model from requests where key=?',(key,)).fetchone()
   old_count,old_reserved=db.execute('select count(*),coalesce(sum(reserved),0) from requests where stage=?',(stage,)).fetchone()
  if x and x[0]=='DONE':
   assert x[1]==v.digest(v.canonical(payload)) and v.digest(x[2])==x[3] and x[4]
   with ledger.db() as db:db.execute('insert into events(kind,key,at) values(?,?,?)',('ORIGINAL_S1_EXACT_CACHE_HIT',key,v.now()))
   return __import__('json').loads(x[2]),key,True
  if x and key!=FAILED:raise tl.GateClosed('UNREVIEWED_UNKNOWN_REQUEST')
  # The reviewed failed attempt still consumes its original reservation and count.
  effective={'requests':cap['requests']-old_count,'tokens':cap['tokens']-old_reserved}
  return original_request(payload,endpoint,stage,effective,transport,allow)
 def task(key,inputs,fn):
  with olddb() as db:x=db.execute('select input_hash,state,output,output_hash from tasks where key=?',(key,)).fetchone()
  if x:
   assert x[0]==v.digest(v.canonical(inputs))
   if x[1]=='DONE':assert v.digest(x[2])==x[3];return __import__('json').loads(x[2]),True
  return original_task(key,inputs,fn)
 ledger.request=request;ledger.task=task
 from native_runner import native_index_adapter as ix,graph_retrieval_runner as graph,dense_retrieval_runner as dense,reader_runner as reader
 condition=next(x for x in plan['conditions'] if x['name']=='N2_RELATED');name=condition['name']
 index=run/'native_conditions'/name/'index';manifest=v.read(index.parent/'manifest.json')
 assert ix.fingerprints(index)==manifest['files']
 rag=ix.load(index,llm,readonly=True);rag.prepare_retrieval_objects()
 if hasattr(rag.embedding_model,'embedding_config'):rag.embedding_model.embedding_config.encode_params['num_workers']=16
 for q in condition['questions']:
  for rt in plan['retrievers']:
   binding=name+':'+q['qid']+':'+rt;dest=run/'native_records'/name/q['qid']
   v.put(run/'s1_state.json',{'phase':'RUNNING_EXPLICIT_RECOVERY','binding':binding,'at':v.now(),'original_unknown_request_preserved':FAILED})
   def get():
    llm.stage='recognition'
    return graph.retrieve(rag,q['question']) if rt=='Graph' else dense.retrieve(rag,q['question'])
   r,_=ledger.task('retrieval:'+binding,{'question':q['question'],'condition':condition},get);assert len(r['pool'])==30
   rp=dest/(rt+'_retrieval.json')
   if rp.exists():assert v.read(rp)==r
   else:v.put(rp,r)
   def choose():
    obj={'question':q['question'],'pool':r['pool']};frozen=legacy.selection(obj,llm);new=select(obj)
    vectors={p['doc_id']:rag.chunk_embedding_store.get_embedding(p['doc_id']) for p in r['pool']}
    return {'NATIVE':frozen['decisions']['NATIVE']['selected_ids'],'V9_FROZEN':frozen['decisions']['V9_FROZEN']['selected_ids'],
     'V10_FROZEN':frozen['decisions']['V10_FROZEN']['selected_ids'],'V13_SELECTION':new['selected_ids'],
     'LEXICAL_RELEVANCE':lexical_relevance(obj),'MMR':mmr(r['pool'],vectors)}
   decisions,_=ledger.task('selection:'+binding,{'pool_sha':v.digest(v.canonical(r['pool'])),'question':q['question']},choose)
   sp=dest/(rt+'_selection.json')
   if sp.exists():assert v.read(sp)==decisions
   else:v.put(sp,decisions)
   for method,ids in decisions.items():
    path=dest/(rt+'_'+method+'_reader.json')
    if path.exists():assert v.read(path)['doc_ids']==ids;continue
    result,_=ledger.task('reader:'+binding+':'+method,{'ids':ids,'question':q['question']},lambda:reader.run(rag,q['question'],r['pool'],ids))
    row={**q,**result,'condition':name,'method':method,'retriever':rt}
    if method in ['NATIVE','V13_SELECTION']:row['target_validator']=target_validate(q['question'],[p for p in r['pool'] if p['doc_id'] in ids],result['answer'])
    v.put(path,row)
 assert ix.fingerprints(index)==manifest['files'];assert v.sha(original)==before
 outputs=[v.read(p) for p in sorted((run/'native_records').glob('*/*/*_reader.json'))];assert len(outputs)==144
 v.jsonl(run/'s1_reader_bindings.jsonl',outputs)
 v.put(run/'s1_state.json',{'phase':'COMPLETED_PENDING_SEMANTIC_REVIEW','at':v.now(),'bindings':144,
  'recovery_ledger':ledger.summary(),'original_unknown_request_preserved':FAILED,'original_ledger_unchanged':True})
 print('RECOVERY_COMPLETE',len(outputs))
if __name__=='__main__':main()
