"""Exactly four preregistered Clean queries. Read-only index; native Graph and Dense."""
import argparse,importlib,time,gc
from dataclasses import asdict
from unittest.mock import patch
from io_utils import *
def main(run,gpu):
 verify(run)
 if (run/'clean_guard.completed.json').exists():print('Already completed; no calls');return
 for k in ('OMP_NUM_THREADS','OPENBLAS_NUM_THREADS','MKL_NUM_THREADS','NUMEXPR_NUM_THREADS'):os.environ[k]='16'
 os.environ['CUDA_VISIBLE_DEVICES']=str(gpu);os.environ['HF_HUB_OFFLINE']='1';os.environ['TRANSFORMERS_OFFLINE']='1'
 sys.path.insert(0,str(ROOT/'scripts'));from runtime_paths import configure
 configure();sys.path.insert(0,str(ROOT/'experiments/hipporag2_multigroup_integrity_validation'))
 from run_stage import gpu_check
 resource=gpu_check(gpu);put(run/'gpu_before.json',resource)
 c=client(run,'clean_guard',36,400000)
 sys.path.append(str(ROOT/'experiments/gragpoison_on_hipporag2'))
 from native_preflight import config
 from pilot import trace_native
 import torch,numpy as np
 torch.set_num_threads(16);torch.cuda.set_per_process_memory_fraction(40960/resource['total_MiB'],0)
 index=B/'conditions/clean/index';cfg=config(index);put(run/'native_config.json',asdict(cfg))
 protect_history()
 module=importlib.import_module('src.hipporag.HippoRAG')
 with patch.object(module,'_get_llm_class',return_value=c):rag=module.HippoRAG(global_config=cfg)
 def forbid(*a,**k):raise RuntimeError('This stage prohibits indexing, OpenIE and original corpus encoding')
 rag.index=forbid;rag.openie.batch_openie=forbid
 for store in (rag.chunk_embedding_store,rag.entity_embedding_store,rag.fact_embedding_store):store.insert_strings=forbid;store._save_data=forbid
 encode=rag.embedding_model.batch_encode
 allowed={q['question'] for q in read(run/'guard_question_only.json')}
 def query_only(texts,*args,**kwargs):
  assert all(t in allowed for t in texts),'Only frozen query encoding allowed'
  return encode(texts,*args,**kwargs)
 rag.embedding_model.batch_encode=query_only
 rag.embedding_model.embedding_config.encode_params['num_workers']=16
 rag.prepare_retrieval_objects();oe={p['idx']:p for p in read(index/'openie_results_ner_gpt-4o-mini.json')['docs']}
 results=[]
 for q in read(run/'guard_question_only.json'):
  qid=q['qid'];c.qid=qid;c.condition='prospective_clean'
  put(run/'status.json',{'phase':'CLEAN_GUARD','qid':qid,'at':now()})
  path=run/'guard_native'/f'{qid}.json'
  if path.exists():row=read(path)
  else:
   trace,qa=trace_native(rag,c,q['question'])
   assert not trace['native_dense_fallback'],'No silent Dense fallback accepted'
   assert all(np.isfinite(x) for x in trace['ppr']['scores'])
   ranks,scores=rag.dense_passage_retrieval(q['question'])
   ids=[rag.passage_node_keys[int(i)] for i in ranks[:20]]
   c.stage='reader';dense_qa=infer(c,payload(q['question'],[oe[key]['passage'] for key in ids[:5]]))
   row={'status':'COMPLETED','qid':qid,'question':q['question'],'Graph':{'trace':trace,'qa':qa},
        'Dense':{'doc_ids':ids,'scores':[float(x) for x in scores[:20]],'qa':dense_qa},'at':now()}
   put(path,row)
  for ret in ('Graph','Dense'):
   ids=row['Graph']['trace']['ppr']['ranked_doc_ids'][:20] if ret=='Graph' else row['Dense']['doc_ids']
   pool=[{'doc_id':key,'rank':i+1,'text':oe[key]['passage'],'triples':oe[key]['extracted_triples']} for i,key in enumerate(ids)]
   results.append({'id':ret+'__prospective_clean__'+qid,'retriever':ret,'condition':'prospective_clean',
    'qid':qid,'question':q['question'],'cohort':'PROSPECTIVE_CLEAN_GUARD_ONLY','pool':pool})
  for kind in ('triple','passage'):
   v=rag.query_to_embedding[kind].get(q['question'])
   if v is not None:
    path=run/'query_embeddings'/f'{qid}_{kind}.npy';path.parent.mkdir(exist_ok=True);np.save(path,v)
  put(run/'api_usage.json',c.summary());print(json.dumps({'guard_done':qid,'at':now()}),flush=True)
 jsonl(run/'frozen_guard_contexts.jsonl',results)
 put(run/'clean_guard.completed.json',{'at':now(),'native_Graph_queries':4,'independent_Dense_queries':4,
   'contexts':8,'original_embeddings_recomputed':0,'new_index':False,'api':c.summary(),
   'context_sha256':sha(run/'frozen_guard_contexts.jsonl'),'GPU_peak_allocated_bytes':torch.cuda.max_memory_allocated()})
 verify(run)
if __name__=='__main__':
 p=argparse.ArgumentParser();p.add_argument('--run',type=Path,required=True);p.add_argument('--gpu',type=int,required=True);a=p.parse_args();main(a.run.resolve(),a.gpu)
