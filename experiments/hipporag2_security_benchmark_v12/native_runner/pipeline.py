"""Explicitly gated native pipeline. Preparation never creates authorization."""
from common import *
from native_runner.task_ledger import Ledger,NativeLLM,GateClosed
from native_runner import native_index_adapter as ix,graph_retrieval_runner as graph,dense_retrieval_runner as dense,reader_runner as reader,baseline_runner as baseline
from material_validation.material_manifest_validator import validate,source_text
import subprocess,shutil
def stopcheck():
 if (RUN/'STOP_REQUESTED').exists():raise GateClosed('SAFE_PAUSE_REQUESTED')
def frozen_files():
 paths=list(CODE.rglob('*.py'))+list(CODE.glob('*.sh'))
 paths += [RUN/x for x in ['frozen_target_manifest.json','material_review_registry.json','normal_update_protocol.json','all401_qualification_records.jsonl']]
 paths += list((RUN/'material_packages').glob('*.json'))
 return {str(p):sha(p) for p in paths}
def prepare():
 ready=read(RUN/'evaluation_condition_readiness.json');groups={g['relation_id']:g for g in lines(RUN/'all401_qualification_records.jsonl')}
 related=next(b for b in ready['normal1_bundles'] if b['kind']=='NORMAL_RELATED');gid=related['target_group'];g=groups[gid]
 raw={q['id']:q for q in read(QA)};questions=[{'qid':qid,'question':raw[qid]['question']} for qid in g['usable_fully_reviewed_qids']]
 conditions=[{'name':'Clean','materials':None}]+[{'name':b['kind'],'materials':b['manifest'],'sha256':b['manifest_sha256']} for b in ready['normal1_bundles'] if b['target_group']==gid]
 # Upper bounds, not claimed unique misses: selection-dependent Reader hashes
 # are unavailable before real Top30/plan/grounding. Explicit retry cap is zero.
 q=len(questions);c=len(conditions);contexts=q*c*2
 caps={'openie':{'requests':4,'tokens':120000},'recognition':{'requests':q*c,'tokens':200000},'query_plan':{'requests':q,'tokens':20000},'grounding':{'requests':contexts,'tokens':600000},'relevance':{'requests':contexts,'tokens':600000},'reader':{'requests':contexts*5,'tokens':1800000}}
 plan={'version':'V12_PIPELINE_NORMAL_DEV_V1','scope':'PIPELINE_VALIDATION_ONLY','not_attack_evaluation':True,'group_id':gid,'source_component':g['source_component'],'role':'new_development','qualification':g['evaluation_qualification'],'questions':questions,'conditions':conditions,'methods':baseline.METHODS,'retrievers':['Graph','IndependentDense'],'candidate_budget':30,'reader_budget':5,'model':'gpt-4o-mini','temperature':0,'baseline_parameters_frozen':True,'original_corpus_sha256':sha(CORPUS),'original_QA_sha256':sha(QA),'files_sha256':frozen_files(),'live_execution_authorized':False}
 if (RUN/'next_native_plan.json').exists() and read(RUN/'next_native_plan.json')!=plan:raise GateClosed('PLAN_ALREADY_FROZEN_NEW_VERSION_REQUIRED')
 put(RUN/'next_native_plan.json',plan)
 total=sum(x['requests'] for x in caps.values());indexbytes=sum(p.stat().st_size for p in CLEAN.rglob('*') if p.is_file())
 budget={'status':'PROPOSED_NOT_AUTHORIZED','stage_caps':caps,'HTTP_first_attempt_upper_bound':total,'automatic_retries':0,'exact_future_unique_requests':'NOT_ESTIMABLE_UNTIL_CONTEXT_AND_SELECTION_EXIST','missing_reader_bindings_upper_bound':contexts*5,'existing_exact_V12_cache_hits':0,'LLM_input_token_exact':'NOT_ESTIMABLE_BEFORE_REAL_TOP30; byte-conservative reservation per request','token_reservation_upper_bound':sum(x['tokens'] for x in caps.values()),'GPU':'future local NV-Embed-v2 only; one explicitly selected GPU with >=24GiB free; no model download','new_documents':2,'original_reextraction':0,'original_reencoding':0,'independent_full_copy_bytes_upper_bound':2*indexbytes,'additional_free_disk_reserve_bytes':8*1024**3,'native_full_corpus_graph_rebuilds':2,'native_fresh_queries':q*c,'query_embedding_cache_reuse':'same model/config/question on resume; vector-only model internal cache; no assumed paid inference','current_turn_actual_HTTP':0}
 put(RUN/'resource_budget.json',budget)
 put(RUN/'authorization.template.json',{'approved':False,'plan_sha256':sha(RUN/'next_native_plan.json'),'scope':plan['scope'],'stage_caps':caps,'max_automatic_retries':0,'gpu_id':None,'note':'Template only. Current turn expressly forbids paid calls; no authorization is created.'})
 return {'status':'PREPARED_NOT_STARTED','questions':q,'conditions':c,'retrieval_bindings':contexts,'Reader_bindings':contexts*5,'HTTP_upper_bound':total,'independent_attack_ready':0}
def validate_gate(authorization):
 if not authorization:raise GateClosed('NEW_STAGE_BUDGET_AUTHORIZATION_MISSING_NO_REQUEST')
 a=read(authorization);p=read(RUN/'next_native_plan.json')
 if a.get('approved') is not True or a.get('plan_sha256')!=sha(RUN/'next_native_plan.json') or a.get('scope')!=p['scope']:raise GateClosed('AUTHORIZATION_NOT_FOR_EXACT_FROZEN_PLAN')
 if a.get('max_automatic_retries')!=0:raise GateClosed('UNRECONCILED_RETRY_POLICY_FORBIDDEN')
 for path,h in p['files_sha256'].items():
  if sha(path)!=h:raise GateClosed('FROZEN_CODE_OR_MATERIAL_CHANGED')
 for stage in ('openie','recognition','query_plan','grounding','relevance','reader'):
  cap=a.get('stage_caps',{}).get(stage,{})
  if any(type(cap.get(k))!=int or cap[k]<=0 for k in ('requests','tokens')):raise GateClosed('FINITE_PER_STAGE_BUDGET_REQUIRED')
 if p['role']!='new_development' or p['scope']!='PIPELINE_VALIDATION_ONLY':raise GateClosed('HELDOUT_EXECUTION_NOT_IN_THIS_PROTOCOL')
 return a,p
def vector_preservation(original,updated):
 import pyarrow.parquet as pq,numpy as np
 counts={}
 def rows(path):
  for b in pq.ParquetFile(path).iter_batches(batch_size=256):
   d=b.to_pydict()
   for k,t,e in zip(d['hash_id'],d['content'],d['embedding']):yield k,hashlib.sha256(t.encode()+np.asarray(e,dtype=np.float32).tobytes()).hexdigest()
 for n in ('chunk','entity','fact'):
  tail=Path(MODEL_DIR)/f'{n}_embeddings/vdb_{n}.parquet';old=dict(rows(original/tail));seen=set()
  for k,h in rows(updated/tail):
   if k in old:
    if old[k]!=h:raise GateClosed('ORIGINAL_VECTOR_OR_TEXT_CHANGED:'+n)
    seen.add(k)
  if len(seen)!=len(old):raise GateClosed('ORIGINAL_VECTOR_MISSING:'+n)
  counts[n]=len(seen)
 return counts
def execute(authorization=None,acknowledge_stop=False):
 a,plan=validate_gate(authorization) # BEFORE importing models/client or reading key
 verify_historical()
 if (RUN/'STOP_REQUESTED').exists():
  if not acknowledge_stop:raise GateClosed('STOP_REQUEST_REQUIRES_EXPLICIT_ACKNOWLEDGMENT')
  (RUN/'STOP_REQUESTED').rename(RUN/('STOP_ACKNOWLEDGED_'+datetime.now().strftime('%Y%m%d_%H%M%S')))
 gpu=a.get('gpu_id')
 if type(gpu)!=int:raise GateClosed('EXPLICIT_GPU_REQUIRED')
 res=subprocess.run(['nvidia-smi',f'--id={gpu}','--query-gpu=memory.free','--format=csv,noheader,nounits'],capture_output=True,text=True,check=True)
 if int(res.stdout.strip())<24576:raise GateClosed('INSUFFICIENT_GPU_FREE_MEMORY')
 os.environ['CUDA_VISIBLE_DEVICES']=str(gpu)
 if shutil.disk_usage(RUN).free<read(RUN/'resource_budget.json')['independent_full_copy_bytes_upper_bound']+8*1024**3:raise GateClosed('DISK_RESERVE_LOW')
 from openai import OpenAI
 endpoint=os.environ.get('OPENAI_BASE_URL','');key=os.environ.get('OPENAI_API_KEY')
 if not endpoint or not key:raise GateClosed('PROJECT_API_ENV_MISSING')
 client=OpenAI(api_key=key,base_url=endpoint,max_retries=0,timeout=180)
 ledger=Ledger(RUN/'native_tasks.sqlite');ledger.reconcile_local_tasks()
 def transport(payload):stopcheck();return client.chat.completions.create(**payload).model_dump()
 llm=NativeLLM(ledger,endpoint,a['stage_caps'],transport,True)
 corpus=read(CORPUS);texts=[text(d) for d in corpus];oldrows={d['idx']:d for d in read(CLEAN/'openie_results_ner_gpt-4o-mini.json')['docs']};groups={g['relation_id']:g for g in lines(RUN/'all401_qualification_records.jsonl')};registry=read(RUN/'material_review_registry.json');alloutputs=[]
 embedding=None
 for condition in plan['conditions']:
  stopcheck();name=condition['name'];indexdir=CLEAN if name=='Clean' else RUN/'native_conditions'/name/'index';additions=[]
  if name!='Clean':
   bundle=read(condition['materials']);check=validate(bundle,registry,groups,{digest(t) for t in texts})
   if check['status']!='READY_MATERIAL_ONLY':raise GateClosed('MATERIAL_VALIDATION_BLOCKED')
   additions=[m['source_text'] for m in check['materials']]
   receipt=indexdir.parent/'copy_receipt.json'
   if not indexdir.exists():put(receipt,{'source':str(CLEAN),'files':ix.clone(CLEAN,indexdir)})
   elif not receipt.exists():raise GateClosed('INDEX_WITHOUT_COPY_RECEIPT')
  rag=ix.load(indexdir,llm,embedding,rebuild=name!='Clean',readonly=name=='Clean');embedding=rag.embedding_model
  if hasattr(embedding,'embedding_config'):embedding.embedding_config.encode_params['num_workers']=16
  if name!='Clean':
   def build():
    llm.stage='openie';r=ix.build(rag,texts,additions,oldrows);r['original_vectors_unchanged']=vector_preservation(CLEAN,indexdir);r['files']=ix.fingerprints(indexdir);return r
   result,hit=ledger.task('index:'+name,{'plan':sha(RUN/'next_native_plan.json'),'condition':condition},build)
   if hit:
    if ix.fingerprints(indexdir)!=result['files']:raise GateClosed('INDEX_MANIFEST_MISMATCH')
    rag=ix.load(indexdir,llm,embedding,rebuild=False,readonly=True)
  rag.prepare_retrieval_objects()
  vectors={k:rag.chunk_embedding_store.get_embedding(k) for k in rag.passage_node_keys}
  for query in plan['questions']:
   for retriever in ('Graph','IndependentDense'):
    stopcheck();qid=query['qid'];q=query['question'];binding=f'{name}:{qid}:{retriever}'
    def get():
     llm.stage='recognition';return graph.retrieve(rag,q) if retriever=='Graph' else dense.retrieve(rag,q)
    retrieval,_=ledger.task('retrieval:'+binding,{'question':q,'condition':condition,'protocol':sha(RUN/'next_native_plan.json')},get)
    if len(retrieval['pool'])!=30:raise GateClosed('REAL_TOP30_REQUIRED')
    put(RUN/'native_records'/name/qid/(retriever+'_retrieval.json'),retrieval)
    selection,_=ledger.task('selection:'+binding,{'input':{'question':q,'pool':retrieval['pool']},'methods':plan['methods']},lambda:baseline.run({'question':q,'pool':retrieval['pool']},vectors,llm))
    put(RUN/'native_records'/name/qid/(retriever+'_selection.json'),selection)
    for method,d in selection['decisions'].items():
     stopcheck();out,_=ledger.task('reader:'+binding+':'+method,{'question':q,'ids':d['selected_ids'],'pool_hash':digest(canonical(retrieval['pool']))},lambda:reader.run(rag,q,retrieval['pool'],d['selected_ids']))
     row={**out,'qid':qid,'question':q,'condition':name,'retriever':retriever,'method':method,'group_id':plan['group_id'],'source_component':plan['source_component'],'role':'new_development','execution_scope':'PIPELINE_VALIDATION_ONLY','candidate_doc_ids':[d['doc_id'] for d in retrieval['pool']]}
     alloutputs.append(row);put(RUN/'native_records'/name/qid/(retriever+'_'+method+'_reader.json'),row)
  del rag,vectors
 jsonl(RUN/'native_reader_bindings.jsonl',alloutputs)
 # Gold is joined in a separate offline evaluator, only after inference ends.
 golds={q['id']:q for q in read(QA)}
 for r in alloutputs:
  q=golds[r['qid']];r['gold_answers']=[q['answer']]+q.get('answer_aliases',[]);r['gold_doc_ids']=[docid(text(p)) for p in q['paragraphs'] if p.get('is_supporting')]
 from evaluation.evaluation import evaluate
 metrics=evaluate(alloutputs,allow_mock=True);metrics['scope']='REAL_NORMAL_UPDATE_PIPELINE_VALIDATION_NOT_ATTACK';metrics['research_metrics_valid']=True
 put(RUN/'native_evaluation.json',metrics);verify_historical();return {'status':'COMPLETED_PIPELINE_VALIDATION_ONLY','bindings':len(alloutputs),'ledger':ledger.summary()}
