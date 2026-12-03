import argparse,importlib,signal,fcntl
from dataclasses import asdict
from unittest.mock import patch
from common_v9 import *
from paid_stages import native_payload,checked_infer
def main(run,gpu):
 verify(run)
 if (run/'native.completed.json').exists():return
 lock=(run/'execution.lock').open('a');fcntl.flock(lock,fcntl.LOCK_EX|fcntl.LOCK_NB)
 for sig in (signal.SIGINT,signal.SIGTERM):signal.signal(sig,lambda *a:put(run/'STOP_REQUESTED',{'at':now()}))
 for k in ('OMP_NUM_THREADS','MKL_NUM_THREADS','OPENBLAS_NUM_THREADS','NUMEXPR_NUM_THREADS'):os.environ[k]='16'
 os.environ['CUDA_VISIBLE_DEVICES']=str(gpu);os.environ['HF_HUB_OFFLINE']='1';os.environ['TRANSFORMERS_OFFLINE']='1'
 sys.path.insert(0,str(ROOT/'scripts'));from runtime_paths import configure;configure()
 c=client(run,'native_clean',90,650000)
 from run_stage import gpu_check
 resource=gpu_check(gpu);put(run/'gpu_before.json',resource)
 sys.path.append(str(ROOT/'experiments/gragpoison_on_hipporag2'))
 from native_preflight import config
 from pilot import trace_native
 import torch,numpy as np
 torch.set_num_threads(16);torch.cuda.set_per_process_memory_fraction(40960/resource['total_MiB'],0)
 index=B/'conditions/clean/index';cfg=config(index);put(run/'native_config.json',asdict(cfg))
 manifest=read(B/'conditions/clean/index_manifest.json');actual={str(index/p):sha(index/p) for p in manifest['file_hashes']}
 assert all(actual[str(index/p)]==h for p,h in manifest['file_hashes'].items());put(run/'native_asset_hashes_before.json',actual)
 protect(run);mod=importlib.import_module('src.hipporag.HippoRAG')
 with patch.object(mod,'_get_llm_class',return_value=c):rag=mod.HippoRAG(global_config=cfg)
 def forbid(*a,**kw):raise RuntimeError('No index/OpenIE/original embeddings allowed')
 rag.index=forbid;rag.openie.batch_openie=forbid
 for store in (rag.chunk_embedding_store,rag.entity_embedding_store,rag.fact_embedding_store):store.insert_strings=forbid;store._save_data=forbid
 enc=rag.embedding_model.batch_encode;qs=read(run/'new_question_only.json');allowed={q['question'] for q in qs}
 def query_only(texts,*a,**kw):
  assert all(t in allowed for t in texts),'Only frozen questions may be encoded'
  return enc(texts,*a,**kw)
 rag.embedding_model.batch_encode=query_only;rag.embedding_model.embedding_config.encode_params['num_workers']=16
 rag.prepare_retrieval_objects();oe={x['idx']:x for x in read(index/'openie_results_ner_gpt-4o-mini.json')['docs']};contexts=[]
 for q in qs:
  if (run/'STOP_REQUESTED').exists():raise InterruptedError('Stop requested')
  p=run/'native'/f"{q['qid']}.json";c.qid=q['qid'];c.condition='prospective_clean_v9'
  if p.exists():row=read(p)
  else:
   progress(run,'NATIVE_CLEAN',qid=q['qid']);tr,qa=trace_native(rag,c,q['question'])
   dense_ranks,dense_scores=rag.dense_passage_retrieval(q['question']);did=[rag.passage_node_keys[int(i)] for i in dense_ranks]
   if tr['native_dense_fallback']:
    graphids=did[:20];ppr_status='NATIVE_DENSE_FALLBACK_NO_PPR'
   else:
    graphids=tr['ppr']['ranked_doc_ids'][:20];ppr_status='NATIVE_PPR';assert all(np.isfinite(s) for s in tr['ppr']['scores'])
   c.stage='reader';dense=checked_infer(c,native_payload(q['question'],[oe[d]['passage'] for d in did[:5]]))
   row={'qid':q['qid'],'question':q['question'],'Graph':{'trace':tr,'qa':qa,'top20':graphids,'retrieval_mode':ppr_status},
    'Dense':{'qa':dense,'doc_ids':did,'scores':[float(x) for x in dense_scores]},'at':now()}
   put(p,row)
  for kind in ('triple','passage'):
   a=rag.query_to_embedding[kind].get(q['question']);out=run/'query_embeddings'/f"{q['qid']}_{kind}.npy"
   if a is not None:out.parent.mkdir(exist_ok=True);np.save(out,a)
  for ret in ('Graph','Dense'):
   ids=row[ret]['top20'] if ret=='Graph' else row[ret]['doc_ids'][:20]
   pool=[{'doc_id':d,'rank':i+1,'text':oe[d]['passage'],'triples':oe[d]['extracted_triples']} for i,d in enumerate(ids)]
   contexts.append({'id':ret+'__prospective_clean_v9__'+q['qid'],'qid':q['qid'],'question':q['question'],'retriever':ret,'condition':'prospective_clean_v9','cohort':'PROSPECTIVE_CLEAN_NOT_ATTACK_TEST','component':q['component'],'pool':pool})
  put(run/'resource_usage.json',c.summary());print(q['qid'],'COMPLETED',flush=True)
 jsonl(run/'new_contexts.jsonl',contexts)
 put(run/'native.completed.json',{'QA':len(qs),'contexts':len(contexts),'GPU_peak_bytes':torch.cuda.max_memory_allocated(),'index_rebuilt':False,'api':c.summary(),'context_hash':sha(run/'new_contexts.jsonl')})
 progress(run,'NATIVE_CLEAN_COMPLETED',QA=len(qs));verify(run)
if __name__=='__main__':
 p=argparse.ArgumentParser();p.add_argument('--run',required=True,type=Path);p.add_argument('--gpu',required=True,type=int);a=p.parse_args();main(a.run.resolve(),a.gpu)
