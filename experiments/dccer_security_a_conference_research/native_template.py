"""Optional native-equivalent common-synonym template; never patches live runs.

Validation reconstructs full native and accelerated multigraphs for six fixed
material inputs, compares every weighted edge (multiplicity retained), then
compares PPR under the same observable reset. No network inference is used.
"""
import argparse,copy,gc,json,time,importlib,hashlib
from unittest.mock import patch
import numpy as np
import igraph
from .graph_common import *
from experiments.dccer_baseline300_native_e2e import graph_isolated_retrieval as old
from experiments.dccer_v5_parallel_optimization_graph_e2e.graph_worker import cpu_config,batch_cache
from experiments.dccer_graph_mechanism_and_recovery.native_graph import NativeAllEntityKNN,RowsStore
DEST=RUN/'native_template'

def native_synonyms(view,mapping,selected=None):
 module=importlib.import_module('src.hipporag.HippoRAG');original=view.entity_embedding_store.get_embeddings
 class Subset:
  def keys(self):return selected if selected is not None else mapping.keys()
  def __len__(self):return len(self.keys())
  def __getitem__(self,key):return mapping[key]
 def retrieve(query_ids,key_ids,**kwargs):
  assert query_ids==view.entity_node_keys and key_ids==view.entity_node_keys and kwargs['k']==2047;return Subset()
 # Only the already-proven exact KNN is consumed; avoid an unused 3GB copy.
 view.entity_embedding_store.get_embeddings=lambda *_args,**_kwargs:None
 try:
  with patch.object(module,'retrieve_knn',side_effect=retrieve):view.add_synonymy_edges()
 finally:view.entity_embedding_store.get_embeddings=original

def overlay(base,material,cache,neighbors):
 view,_=old.make_view(base,material,cache,neighbors);view.graph=base.graph.copy()
 for kind in ['entity','chunk','fact']:
  store=getattr(view,kind+'_embedding_store');setattr(view,kind+'_embedding_store',RowsStore(store.base,store.delta))
 view.node_to_node_stats={};view.ent_node_to_chunk_ids=copy.copy(base.ent_node_to_chunk_ids);view.add_fact_edges([material['document_id']],[material['triples']]);view.add_passage_edges([material['document_id']],[material['chunk_entities']]);return view

def edge_hash(g):
 assert not g.is_directed();edges=np.asarray(g.get_edgelist(),dtype=np.uint32);ordered=np.empty(len(edges),dtype=[('u','<u4'),('v','<u4'),('weight','<f8')]);ordered['u']=np.minimum(edges[:,0],edges[:,1]);ordered['v']=np.maximum(edges[:,0],edges[:,1]);ordered['weight']=np.asarray(g.es['weight'],dtype=np.float64);del edges;ordered.sort(order=['u','v','weight']);return hashlib.sha256(ordered.tobytes()).hexdigest()

class Template:
 def __init__(self,base,knn):
  self.base=base;self.n=len(base.entity_node_keys);self.lookup={k:i for i,k in enumerate(base.entity_node_keys)};DEST.mkdir(exist_ok=True)
  marker=DEST/'template_manifest.json';start=time.time()
  if not marker.exists():
   zero=DEST/'empty_delta.npz';np.savez(zero,query_indices=np.empty(0,dtype=np.int32),indices=np.empty((0,2047),dtype=np.int32),scores=np.empty((0,2047),dtype=np.float32),new_ids=np.asarray([],dtype=str));view=copy.copy(base);view.graph=base.graph.copy();view.entity_embedding_store=RowsStore(base.entity_embedding_store,{});view.node_to_node_stats={};native_synonyms(view,knn.for_view(view,zero));pairs=list(view.node_to_node_stats);src=np.asarray([self.lookup[a] for a,b in pairs],dtype=np.uint32);dst=np.asarray([self.lookup[b] for a,b in pairs],dtype=np.uint32);assert np.all(src[1:]>=src[:-1]);assert all(a!=b for a,b in pairs);view.add_new_edges();view.graph.write_pickle(str(DEST/'common_synonym_graph.pickle'));np.savez(DEST/'common_synonym_lookup.npz',sources=src,pair_keys=np.sort(src.astype(np.uint64)*self.n+dst));atomic_json(marker,{'status':'COMPLETE_EXACT_COMMON_NATIVE_TEMPLATE','base_edges':base.graph.ecount(),'common_synonym_edges':len(pairs),'old_entities':self.n,'build_seconds':time.time()-start,'graph_sha256':sha(DEST/'common_synonym_graph.pickle'),'lookup_sha256':sha(DEST/'common_synonym_lookup.npz'),'no_clean_index_overwrite':True});del view,pairs;gc.collect()
  self.graph=igraph.Graph.Read_Pickle(str(DEST/'common_synonym_graph.pickle'));z=np.load(DEST/'common_synonym_lookup.npz');self.sources=z['sources'];self.pair_keys=z['pair_keys'];self.offsets=np.searchsorted(self.sources,np.arange(self.n+1,dtype=np.uint32));assert self.graph.vs['name']==base.graph.vs['name']
 def build(self,material,cache,neighbors,knn,path):
  view=overlay(self.base,material,cache,neighbors);matrix=knn.for_view(view,path)
  with np.load(path) as z:changed=[int(x) for x in z['query_indices']]
  affected_old={x for x in changed if x<self.n};remove=np.concatenate([np.arange(self.offsets[x],self.offsets[x+1],dtype=np.int64) for x in affected_old]) if affected_old else np.empty(0,dtype=np.int64);view.graph=self.graph.copy()
  if len(remove):view.graph.delete_edges((remove+self.base.graph.ecount()).tolist())
  for pair in list(view.node_to_node_stats):
   a,b=pair;i,j=self.lookup.get(a),self.lookup.get(b)
   if i is not None and j is not None and i not in affected_old:
    key=i*self.n+j;pos=np.searchsorted(self.pair_keys,key)
    if pos<len(self.pair_keys) and self.pair_keys[pos]==key:del view.node_to_node_stats[pair]
  selected=[view.entity_node_keys[x] for x in changed];native_synonyms(view,matrix,selected);view.add_new_nodes();view.add_new_edges();assert view.graph.vs['name']==list(view.node_name_to_vertex_idx);return view,{'old_queries_replaced':len(affected_old),'new_queries_added':len(changed)-len(affected_old),'common_synonym_edges_removed':len(remove),'remaining_new_stats':len(view.node_to_node_stats)}

def validate():
 DEST.mkdir(exist_ok=True);freeze=json.loads((OUT/'native_protocol_freeze.json').read_text());chosen=sorted(freeze['tasks'],key=lambda t:hashlib.sha256(('NATIVE_TEMPLATE_EQ_V1\n'+t['key']).encode()).hexdigest())[:6];atomic_json(DEST/'fixed6_manifest.json',{'status':'FROZEN_BEFORE_COMPARISON','sample_rule':'lowest SHA256(NATIVE_TEMPLATE_EQ_V1 newline taskkey), all124 frozen material inputs','task_keys':[t['key'] for t in chosen],'selection_used_answers':False,'api_calls':0})
 slot=host_slot('native_template_equivalence');cpu_config();base=old.load_base(old.ForbiddenLLM(),load_encoder=False);old.load_compatible_query_cache(OUT,base,json.loads((OUT/'historical300_manifest.json').read_text())['questions']);meta=json.loads((COMMON/'clean_entities.json').read_text());knn=NativeAllEntityKNN(meta['ids'],meta['texts']);template=Template(base,knn);results=[]
 for task in chosen:
  dst=DEST/(task['key']+'.json')
  if dst.exists():results.append(json.loads(dst.read_text()));continue
  m=task['material'];batch=Path(task['batch']);cache=batch_cache(batch);neighbors=json.loads((batch/'base_neighbors.json').read_text());material=next(x for x in read_jsonl(batch/'material_views.jsonl') if x['document_id']==m['document_id']);path=OUT/'delta_knn'/(task['key']+'.npz');begin=time.time();full=overlay(base,material,cache,neighbors);native_synonyms(full,knn.for_view(full,path));full.add_new_nodes();full.add_new_edges();full_seconds=time.time()-begin;begin=time.time();fast,info=template.build(material,cache,neighbors,knn,path);fast_seconds=time.time()-begin;fullhash=edge_hash(full.graph);fasthash=edge_hash(fast.graph)
  assert full.graph.vs['name']==fast.graph.vs['name'];trace=json.loads((SOURCE/'retrieval/Graph'/m['condition']/(m['qid']+'.json')).read_text());reset=np.zeros(full.graph.vcount())
  if 'ppr' in trace:
   for item in trace['ppr']['normalized_reset']:reset[full.node_name_to_vertex_idx[item['node']]]=item['weight']
   reset_kind='EXACT_EXISTING_SUCCESSFUL_OBSERVABLE_QUERY_RESET'
  else:
   ids,scores=full.dense_passage_retrieval(m['question'])
   for i,w in zip(ids,scores):reset[full.passage_node_idxs[int(i)]]=w
   reset_kind='DENSE_ONLY_DIAGNOSTIC_RESET_FOR_GENUINE_FALLBACK'
  a,sa=full.run_ppr(reset,damping=full.global_config.damping);b,sb=fast.run_ppr(reset,damping=fast.global_config.damping);aa=np.empty(len(a));bb=np.empty(len(b));aa[a]=sa;bb[b]=sb;delta=float(np.max(np.abs(aa-bb)));top10=list(a[:10])==list(b[:10]);allrank=np.array_equal(a,b);own=full.passage_node_keys.index(m['document_id']);rank_a=list(a).index(own)+1;rank_b=list(b).index(own)+1
  result={'status':'PASS_EDGE_MULTISET_AND_NUMERICAL_PPR' if fullhash==fasthash and delta<=1e-12 and top10 and rank_a==rank_b else 'FAIL_DO_NOT_DEPLOY','task_key':task['key'],'qid':m['qid'],'conditions':task['conditions'],'full_native_seconds':full_seconds,'template_incremental_seconds':fast_seconds,'edge_multiset_sha256_full':fullhash,'edge_multiset_sha256_fast':fasthash,'edge_multiset_equal':fullhash==fasthash,'node_order_equal':True,'max_abs_doc_ppr_difference':delta,'top10_rank_equal':top10,'all_doc_rank_equal':bool(allrank),'material_rank_full':rank_a,'material_rank_fast':rank_b,'reset_kind':reset_kind,'reset_sha256':hashlib.sha256(reset.tobytes()).hexdigest(),'api_calls':0,**info};atomic_json(dst,result);results.append(result);del full,fast;gc.collect()
 atomic_json(DEST/'equivalence_validation.json',{'status':'PASS_FIXED6_NOT_DEPLOYED_TO_CURRENT126' if all(r['status'].startswith('PASS') for r in results) else 'FAIL_DO_NOT_DEPLOY','n':len(results),'results':results,'all_native_source_sha256':sha(ROOT/'src/hipporag/HippoRAG.py'),'existing_healthy_workers_changed':False,'api_calls':0,'updated_at':time.time()});slot.close()

if __name__=='__main__':validate()
