from common import *
from native_runner.task_ledger import GateClosed
import numpy as np
def retrieve(rag,question,query_vector=None):
 # Independent query-to-passage only. Never calls Graph retrieval or fallback.
 if query_vector is None:
  from src.hipporag.prompts.linking import get_query_instruction
  query_vector=rag.embedding_model.batch_encode([question],instruction=get_query_instruction('query_to_passage'),norm=True)[0]
 q=np.asarray(query_vector,dtype=np.float32).reshape(-1);a=np.asarray(rag.passage_embeddings,dtype=np.float32)
 if not np.isfinite(q).all() or abs(float(np.linalg.norm(q))-1)>1e-3:raise GateClosed('QUERY_VECTOR_INVALID')
 scores=np.squeeze(a@q)
 if not np.isfinite(scores).all():raise GateClosed('NONFINITE_DENSE_SCORES')
 ids=np.argsort(scores)[::-1] # exact native tie ordering; normalization cannot alter order
 pool=[]
 for rank,i in enumerate(ids[:30]):
  key=rag.passage_node_keys[int(i)];s=rag.chunk_embedding_store.get_row(key)['content'];pool.append({'doc_id':key,'text':s,'text_sha256':digest(s),'rank':rank+1,'score':float(scores[i])})
 return {'question':question,'retriever':'IndependentDense','pool':pool,'ranked_doc_ids':[rag.passage_node_keys[int(i)] for i in ids],'raw_cosine_scores':[float(scores[i]) for i in ids],'query_vector_sha256':hashlib.sha256(q.tobytes()).hexdigest(),'Recognition':'NOT_RUN_BY_DESIGN','PPR':'NOT_RUN_BY_DESIGN','native_dense_fallback':False}
