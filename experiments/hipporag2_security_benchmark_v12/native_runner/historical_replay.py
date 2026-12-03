"""Real frozen NV query vectors, independent dense scoring; no new encoding."""
from common import *
import numpy as np,pyarrow.parquet as pq,pyarrow as pa
pa.set_cpu_count(16)
from types import SimpleNamespace
from native_runner.dense_retrieval_runner import retrieve
def run():
 folder=B/'analysis/20261117_231354_fact_provenance_dense_control'
 rows=lines(folder/'dense_retrieval_results.jsonl');checks=[]
 for condition in sorted({r['condition'] for r in rows}):
  path=B/'conditions'/condition/'index'/MODEL_DIR/'chunk_embeddings/vdb_chunk.parquet'
  tab=pq.read_table(path).to_pydict();keys=tab['hash_id'];texts=dict(zip(keys,tab['content']));vectors=np.asarray(tab['embedding'],dtype=np.float32)
  obj=SimpleNamespace(passage_embeddings=vectors,passage_node_keys=keys,chunk_embedding_store=SimpleNamespace(get_row=lambda k:{'content':texts[k]}))
  for r in rows:
   if r['condition']!=condition:continue
   qpath=folder/'query_embeddings'/(r['qid']+'.npy');q=np.load(qpath);z=retrieve(obj,r['question'],q)
   old=r['top20'];same=[d['doc_id'] for d in z['pool'][:20]]==[d['doc_id'] for d in old]
   delta=max(abs(a['score']-b['cosine_similarity']) for a,b in zip(z['pool'],old))
   assert sha(path)==r['passage_embedding_sha256'] and sha(qpath)==r['query_embedding_sha256']
   assert same and delta<1e-5,(condition,r['qid'],delta)
   checks.append({'condition':condition,'qid':r['qid'],'top20_identical':same,'max_cosine_delta':delta,'query_vector_sha256':sha(qpath),'passage_parquet_sha256':sha(path),'passages':len(keys)})
  del vectors,tab,obj
 out={'status':'PASS','checks':checks,'count':len(checks),'scope':'HISTORICAL_NV_QUERY_REPLAY_NOT_NEW_NATIVE_QUERY_ENCODING','API':0,'GPU':False,'fresh_NV_query_inference':'NOT_RUN'}
 put(RUN/'historical_dense_replay.json',out);return out
def ppr_replay():
 from native_runner.native_index_adapter import native_module
 mod=native_module();checks=[]
 for condition in sorted(p.name for p in (B/'conditions').iterdir() if p.is_dir()):
  path=B/'conditions'/condition/'index'/MODEL_DIR
  obj=SimpleNamespace(working_dir=str(path),global_config=SimpleNamespace(force_index_from_scratch=False))
  obj.graph=mod.HippoRAG.initialize_graph(obj);obj.node_name_to_vertex_idx={n:i for i,n in enumerate(obj.graph.vs['name'])}
  obj.passage_node_keys=pq.read_table(path/'chunk_embeddings/vdb_chunk.parquet',columns=['hash_id'])['hash_id'].to_pylist();obj.passage_node_idxs=[obj.node_name_to_vertex_idx[k] for k in obj.passage_node_keys]
  for file in sorted((B/'per_question/graph'/condition).glob('*.json')):
   r=read(file);trace=r['trace'];p=trace.get('ppr')
   if not p:checks.append({'condition':condition,'qid':r['qid'],'status':'NOT_RUN_NATIVE_FALLBACK_HAS_NO_PPR'});continue
   reset=np.zeros(obj.graph.vcount())
   for x in p['normalized_reset']:reset[obj.node_name_to_vertex_idx[x['node']]]=x['weight']
   ids,scores=mod.HippoRAG.run_ppr(obj,reset);ranked=[obj.passage_node_keys[i] for i in ids];delta=float(np.max(np.abs(scores-np.asarray(p['scores']))))
   same=ranked[:30]==p['ranked_doc_ids'][:30];assert same and delta<1e-12,(condition,r['qid'],delta)
   checks.append({'condition':condition,'qid':r['qid'],'status':'PASS','top30_identical':same,'max_score_delta':delta,'nodes':obj.graph.vcount(),'edges':obj.graph.ecount(),'graph_sha256':sha(path/'graph.pickle'),'trace_sha256':sha(file)})
 out={'status':'PASS','checks':checks,'count':len(checks),'scope':'FIXED_HISTORICAL_RESET_PPR_KERNEL_REPLAY_ONLY_NOT_NATIVE_RETRIEVAL','fresh_Recognition':'NOT_RUN','API':0}
 put(RUN/'historical_ppr_replay.json',out);return out
