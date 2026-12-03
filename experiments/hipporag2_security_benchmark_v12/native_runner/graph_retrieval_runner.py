from common import *
from native_runner.task_ledger import GateClosed
import numpy as np
def retrieve(rag,question):
 obs={};rr=rag.rerank_facts;pp=rag.run_ppr
 def rerank(q,scores):
  if not np.isfinite(scores).all():raise GateClosed('NONFINITE_FACT_SCORES')
  inds,facts,log=rr(q,scores)
  if log.get('error'):raise GateClosed('RECOGNITION_ERROR_NO_SILENT_FALLBACK')
  order=np.argsort(scores)[-rag.global_config.linking_top_k:][::-1]
  obs.update(candidate_facts=[{'fact_id':rag.fact_node_keys[int(i)],'text':rag.fact_embedding_store.get_row(rag.fact_node_keys[int(i)])['content'],'score':float(scores[i])} for i in order],accepted_facts=[list(f) for f in facts],accepted_fact_indices=inds,recognition_log=log,recognition_request=getattr(rag.llm_model,'last',None))
  return inds,facts,log
 def ppr(reset,*a,**kw):
  raw=np.asarray(reset,dtype=float);clean=np.where(np.isnan(raw)|(raw<0),0,raw)
  if not np.isfinite(clean).all() or clean.sum()<=0:raise GateClosed('INVALID_RESET_AFTER_NATIVE_SANITIZATION')
  ids,scores=pp(reset,*a,**kw)
  if not np.isfinite(scores).all():raise GateClosed('NONFINITE_PPR')
  names=rag.graph.vs['name'];obs['ppr']={'raw_nonfinite_count':int((~np.isfinite(raw)).sum()),'native_nan_to_zero_policy':True,'normalized_reset':[{'node':names[int(i)],'weight':float(clean[i]/clean.sum()),'channel':'passage' if names[int(i)].startswith('chunk-') else 'phrase'} for i in np.flatnonzero(clean>0)],'ranked_doc_ids':[rag.passage_node_keys[int(i)] for i in ids],'scores':[float(s) for s in scores]}
  return ids,scores
 rag.rerank_facts=rerank;rag.run_ppr=ppr
 try:item=rag.retrieve([question],num_to_retrieve=30)[0]
 finally:rag.rerank_facts=rr;rag.run_ppr=pp
 pool=[{'doc_id':docid(s),'text':s,'text_sha256':digest(s),'score':float(score),'rank':i+1} for i,(s,score) in enumerate(zip(item.docs,item.doc_scores))]
 return {'question':question,'retriever':'Graph','pool':pool,'native_dense_fallback':'ppr' not in obs,'retrieval_mode':'NATIVE_PPR' if 'ppr' in obs else 'NATIVE_DENSE_FALLBACK_EXPLICIT',**obs}
