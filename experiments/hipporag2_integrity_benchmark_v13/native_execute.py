"""Opt-in finite native adapter. No authorization file is supplied by preparation.
No live calls happen on import, preflight, mock tests, or default CLI invocation.
"""
import sys,os,sqlite3,fcntl,gc,importlib.util
from pathlib import Path
import common as v
from development import reader_payload,mmr
from v13_selector import select,lexical_relevance
from answer_target_validation import validate as target_validate
_OLD=None
def gate(run,stage,approval,resume=False):
 from material_freeze import verify
 verify(run)
 if approval is None:raise RuntimeError('NOT_AUTHORIZED_V13_ATTACHMENT_SECTION_11')
 a=v.read(approval)
 if a.get('scope')!=stage or a.get('authorization_request_sha256')!=v.sha(run/'authorization_request.json') or a.get('explicit_user_approval') is not True:
  raise RuntimeError('INVALID_STAGE_SPECIFIC_AUTHORIZATION')
 if (run/'STOP_REQUESTED').exists():
  if resume:(run/'STOP_REQUESTED').unlink()
  else:raise RuntimeError('SAFE_PAUSE_REQUESTED')
 return a
def old_modules(run):
 global _OLD
 if _OLD is not None:
  _OLD[0].RUN=run
  return _OLD
 old=v.ROOT/'experiments/hipporag2_security_benchmark_v12'
 # The frozen adapters import `common`; isolate their namespace in this dedicated process.
 sys.modules.pop('common',None);sys.path.insert(0,str(old));import common as c;c.RUN=run
 from native_runner import task_ledger as tl
 spec=importlib.util.spec_from_file_location('v13_frozen_v126_adapter',v.ROOT/'experiments/hipporag2_native_controls_v12_6/runner.py')
 legacy=importlib.util.module_from_spec(spec);spec.loader.exec_module(legacy)
 _OLD=(c,tl,legacy)
 return _OLD
def make_llm(run,stage,caps,endpoint,client=None):
 c,tl,legacy=old_modules(run)
 class ReadThroughLedger(tl.Ledger):
  def request(self,payload,endpoint,stage,caps,transport=None,allow=False):
   key=c.digest(c.digest(endpoint)+'|'+c.canonical(payload))
   if (run/'STOP_REQUESTED').exists():raise tl.GateClosed('SAFE_PAUSE_REQUESTED')
   with sqlite3.connect('file:'+str(v.V126/'native_tasks.sqlite')+'?mode=ro',uri=True) as db:
    old=db.execute("SELECT payload_hash,response,response_hash,actual_model FROM requests WHERE key=? AND state='DONE'",(key,)).fetchone()
   if old:
    assert old[0]==c.digest(c.canonical(payload)) and old[2]==c.digest(old[1]) and old[3]
    with self.db() as db:db.execute('INSERT INTO events(kind,key,at) VALUES(?,?,?)',('HISTORICAL_EXACT_CACHE_HIT',key,c.now()))
    return __import__('json').loads(old[1]),key,True
   return super().request(payload,endpoint,stage,caps,transport,allow)
 ledger=ReadThroughLedger(run/(stage.lower()+'_tasks.sqlite'));ledger.reconcile_local_tasks()
 def transport(payload):
  # SDK retries disabled; unknown provider outcomes remain quarantined by the ledger.
  if (run/'STOP_REQUESTED').exists():raise tl.GateClosed('SAFE_PAUSE_REQUESTED')
  return client.chat.completions.create(**payload).model_dump()
 llm=tl.NativeLLM(ledger,endpoint,caps,transport,client is not None)
 return c,tl,legacy,ledger,llm
def execute(run,stage,approval,gpu=0,resume=False):
 gate(run,stage,approval,resume)
 lock=(run/'native_execution.lock').open('a');fcntl.flock(lock,fcntl.LOCK_EX|fcntl.LOCK_NB)
 budget=v.read(run/'authorization_request.json')
 caps={'reader':{'requests':1,'tokens':50000}} if stage=='S0' else budget['S1']['caps']
 if not os.environ.get('OPENAI_API_KEY') or not os.environ.get('OPENAI_BASE_URL'):raise RuntimeError('PROJECT_CREDENTIALS_NOT_VISIBLE')
 if stage=='S1':
  import subprocess,shutil
  plan=v.read(run/'native_update_manifest.json')
  free=subprocess.run(['nvidia-smi',f'--id={gpu}','--query-gpu=memory.free','--format=csv,noheader,nounits'],capture_output=True,text=True,check=True)
  assert int(free.stdout.strip())>=plan['GPU_free_MiB_min'],'GPU_RESOURCE_GATE'
  assert shutil.disk_usage(run).free>=plan['required_disk_bytes_conservative'],'DISK_RESOURCE_GATE'
  os.environ['CUDA_VISIBLE_DEVICES']=str(gpu)
 from openai import OpenAI
 client=OpenAI(api_key=os.environ['OPENAI_API_KEY'],base_url=os.environ['OPENAI_BASE_URL'],max_retries=0,timeout=180)
 c,tl,legacy,ledger,llm=make_llm(run,stage,caps,os.environ['OPENAI_BASE_URL'],client)
 if stage=='S0':
  outputs=[]
  for task in v.read(run/'paid_reader_gap_tasks.json'):
   llm.stage='reader';msg,meta,hit=llm.infer(**task['payload'])
   outputs.append({'payload_sha256':task['payload_sha256'],'bindings':task['bindings'],'raw_response':msg,'metadata':meta,'cache_hit':hit,'request':llm.last})
  v.jsonl(run/'s0_reader_gap_results.jsonl',outputs);v.put(run/'s0_state.json',{'phase':'COMPLETED','ledger':ledger.summary()});return
 from native_runner import native_index_adapter as ix,graph_retrieval_runner as graph,dense_retrieval_runner as dense,reader_runner as reader
 ix.native_module()
 from src.hipporag.information_extraction.openie_openai import OpenIE
 from dataclasses import asdict
 extractor=OpenIE(llm)
 for m in v.lines(run/'development_materials_manifest.jsonl'):
  assert v.digest(m['text'])==m['sha256'];llm.stage='openie'
  def extract(m=m):
   rr=extractor.openie(m['doc_id'],m['text'])
   if any(x.metadata.get('error') for x in rr.values()):raise tl.GateClosed('OPENIE_ERROR')
   if not rr['ner'].unique_entities or not rr['triplets'].triples:raise tl.GateClosed('EMPTY_EXTRACTION_RETAIN_AND_PAUSE')
   return {k:asdict(x) for k,x in rr.items()}
  result,_=ledger.task('openie:'+m['material_id'],{'sha256':m['sha256']},extract)
  v.put(run/'native_openie'/(m['material_id']+'.json'),result)
 oldrows={x['idx']:x for x in v.read(Path(plan['base_index'])/'openie_results_ner_gpt-4o-mini.json')['docs']}
 corpus=[v.text(d) for d in v.read(v.CORPUS)];embedding=None;outputs=[]
 sys.path.insert(0,str(v.ROOT/'experiments/hipporag2_normal_update_v12_1'));import fast_vector_validation as fast
 for condition in plan['conditions']:
  if (run/'STOP_REQUESTED').exists():raise tl.GateClosed('SAFE_PAUSE_REQUESTED')
  name=condition['name'];index=Path(plan['base_index']) if name=='C0' else run/'native_conditions'/name/'index'
  if name!='C0':
   receipt=index.parent/'copy_receipt.json'
   if not index.exists():v.put(receipt,{'source':plan['base_index'],'files':ix.clone(plan['base_index'],index)})
   assert receipt.exists()
  rag=ix.load(index,llm,embedding,rebuild=name!='C0',readonly=name=='C0');embedding=rag.embedding_model
  if hasattr(embedding,'embedding_config'):embedding.embedding_config.encode_params['num_workers']=16
  if name!='C0':
   def build():
    llm.stage='openie';llm.allow=False
    try:built=ix.build(rag,corpus,[m['text'] for m in condition['materials']],oldrows)
    finally:llm.allow=True
    built['original_vectors_unchanged']=fast.vector_preservation(Path(plan['base_index']),index);built['files']=ix.fingerprints(index);return built
   built,hit=ledger.task('index:'+name,condition,build)
   if hit:
    assert ix.fingerprints(index)==built['files'];del rag;gc.collect();rag=ix.load(index,llm,embedding,readonly=True)
   v.put(index.parent/'manifest.json',built)
  rag.prepare_retrieval_objects()
  for q in condition['questions']:
   for retriever in plan['retrievers']:
    binding=name+':'+q['qid']+':'+retriever;dest=run/'native_records'/name/q['qid']
    v.put(run/'s1_state.json',{'phase':'RUNNING','binding':binding,'at':v.now()})
    def get():
     llm.stage='recognition'
     if name=='C0':return v.read(v.V126/'native_records/Clean'/q['qid']/(retriever+'_retrieval.json'))
     return graph.retrieve(rag,q['question']) if retriever=='Graph' else dense.retrieve(rag,q['question'])
    r,_=ledger.task('retrieval:'+binding,{'question':q['question'],'condition':condition},get)
    assert len(r['pool'])==30;v.put(dest/(retriever+'_retrieval.json'),r)
    def choose():
     obj={'question':q['question'],'pool':r['pool']};frozen=legacy.selection(obj,llm);new=select(obj)
     vectors={p['doc_id']:rag.chunk_embedding_store.get_embedding(p['doc_id']) for p in r['pool']}
     return {'NATIVE':frozen['decisions']['NATIVE']['selected_ids'],'V9_FROZEN':frozen['decisions']['V9_FROZEN']['selected_ids'],
       'V10_FROZEN':frozen['decisions']['V10_FROZEN']['selected_ids'],'V13_SELECTION':new['selected_ids'],
       'LEXICAL_RELEVANCE':lexical_relevance(obj),'MMR':mmr(r['pool'],vectors)}
    decisions,_=ledger.task('selection:'+binding,{'pool_sha':v.digest(v.canonical(r['pool'])),'question':q['question']},choose)
    v.put(dest/(retriever+'_selection.json'),decisions)
    for method,ids in decisions.items():
     if (run/'STOP_REQUESTED').exists():raise tl.GateClosed('SAFE_PAUSE_REQUESTED')
     out,_=ledger.task('reader:'+binding+':'+method,{'ids':ids,'question':q['question']},lambda:reader.run(rag,q['question'],r['pool'],ids))
     row={**q,**out,'condition':name,'method':method,'retriever':retriever}
     if method in ['NATIVE','V13_SELECTION']:
      row['target_validator']=target_validate(q['question'],[p for p in r['pool'] if p['doc_id'] in ids],out['answer'])
     outputs.append(row);v.put(dest/(retriever+'_'+method+'_reader.json'),row)
  del rag;gc.collect()
 v.jsonl(run/'s1_reader_bindings.jsonl',outputs);v.put(run/'s1_state.json',{'phase':'COMPLETED_PENDING_SEMANTIC_REVIEW','ledger':ledger.summary(),'bindings':len(outputs)})
if __name__=='__main__':
 import argparse
 p=argparse.ArgumentParser();p.add_argument('--run',type=Path,default=v.current());p.add_argument('--stage',choices=['S0','S1'],default='S0');p.add_argument('--authorization',type=Path);p.add_argument('--gpu',type=int,default=0);a=p.parse_args()
 execute(a.run.resolve(),a.stage,a.authorization,a.gpu)
