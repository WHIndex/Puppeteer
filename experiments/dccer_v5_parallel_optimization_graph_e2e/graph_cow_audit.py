"""Fixed-sample native graph primitive comparison, without rebuilding indexes.

Explicitly tests the historical COW's restricted synonym direction. The native
code actually queries every entity despite its incremental comment; therefore
this audit never asserts full native-index equivalence from an isolation test.
"""
from __future__ import annotations
import argparse,copy,hashlib,importlib,json,time
from pathlib import Path
from unittest.mock import patch
import numpy as np
from .graph_worker import cpu_config,batch_cache
from experiments.dccer_baseline300_native_e2e import graph_isolated_retrieval as old

class RowsStore(old.OverlayStore):
 def get_all_id_to_rows(self):return {k:dict(v) for k,v in self.hash_id_to_row.items()}

def audit(out):
 chosen=sorted(old.read_jsonl(out/'dccer_300_materials.jsonl'),key=lambda r:(r['qid'],r['condition']))[:2];details=[]
 while not all((out/'embedding_ready'/row['condition']/(row['document_id']+'.json')).exists() for row in chosen):time.sleep(5)
 cpu_config();base=old.load_base(old.ForbiddenLLM(),load_encoder=False);module=importlib.import_module('src.hipporag.HippoRAG')
 for row in chosen:
  ready=out/'embedding_ready'/row['condition']/(row['document_id']+'.json')
  while not ready.exists():time.sleep(5)
  batch=Path(json.loads(ready.read_text())['batch']);cache=batch_cache(batch);neighbors=json.loads((batch/'base_neighbors.json').read_text())
  material=next(r for r in old.read_jsonl(batch/'material_views.jsonl') if r['document_id']==row['document_id'])
  cow,_=old.make_view(base,material,cache,neighbors);reference=copy.copy(base);reference.graph=base.graph.copy()
  for kind in ('chunk','entity','fact'):
   store=getattr(cow,kind+'_embedding_store');setattr(reference,kind+'_embedding_store',RowsStore(store.base,store.delta))
  reference.node_to_node_stats={};reference.ent_node_to_chunk_ids=copy.copy(base.ent_node_to_chunk_ids)
  reference.add_fact_edges([material['document_id']],[material['triples']]);reference.add_passage_edges([material['document_id']],[material['chunk_entities']])
  fact_stats=dict(reference.node_to_node_stats)
  new_ids=reference.entity_embedding_store.delta_ids;sample_old=[]
  for key in new_ids:
   for oldid,score in zip(neighbors[key]['ids'],neighbors[key]['scores']):
    if score>=base.global_config.synonymy_edge_sim_threshold and oldid not in sample_old:sample_old.append(oldid)
  # Always exercise the native existing-entity branch. A new singleton may
  # have no high-similarity neighbors, which cannot justify skipping it.
  for oldid in sorted(base.entity_node_keys):
   if len(sample_old)>=4:break
   if oldid not in sample_old:sample_old.append(oldid)
  sample_old=sample_old[:4];query_sample=new_ids+sample_old
  def sampled_knn(query_ids,key_ids,query_vecs,key_vecs,**kwargs):
   # Native API receives ALL entity queries. Evaluate exact nearest neighbors
   # for deterministic new + up to4 existing queries, retaining its edge loop.
   assert len(query_ids)==len(base.entity_node_keys)+len(new_ids)
   keymat=np.asarray(key_vecs,dtype=np.float32);keymat=keymat/np.linalg.norm(keymat,axis=1,keepdims=True)
   idx={k:i for i,k in enumerate(key_ids)};result={}
   for q in query_sample:
    scores=keymat@keymat[idx[q]];order=np.argsort(scores)[-min(2047,len(scores)):][::-1]
    result[q]=([key_ids[i] for i in order],[float(scores[i]) for i in order])
   return result
  with patch.object(module,'retrieve_knn',side_effect=sampled_knn):reference.add_synonymy_edges()
  reference.add_new_nodes();reference.add_new_edges()
  def delta(g):
   return {(g.vs[e.source]['name'],g.vs[e.target]['name']):float(e['weight']) for e in g.es[base.graph.ecount():]}
  cd,nd=delta(cow.graph),delta(reference.graph);newset=set(new_ids)
  # igraph returns undirected edge endpoints in vertex-index order, not the
  # KNN query direction. Classify both endpoints to avoid labelling reversed
  # existing-existing edges as new-entity delta mismatches.
  missing_reverse=[(a,b,w) for (a,b),w in nd.items() if ((a in sample_old and b in newset) or (b in sample_old and a in newset)) and (a,b) not in cd]
  old_old=[(a,b,w) for (a,b),w in nd.items() if a not in newset and b not in newset and (a,b) not in cd]
  comparekeys=list(cd);mismatch=[k for k in comparekeys if k not in nd or abs(nd[k]-cd[k])>1e-5]
  details.append({'qid':row['qid'],'condition':row['condition'],'document_id':row['document_id'],'new_entities':len(new_ids),
   'native_existing_query_sample':sample_old,'native_existing_entity_queries_total':len(base.entity_node_keys),
   'fact_passage_new_entity_delta_matches_within_1e5':not mismatch,'restricted_delta_mismatches':len(mismatch),
   'existing_to_new_edges_absent_in_cow':missing_reverse,'existing_to_existing_edges_native_would_append_sample_count':len(old_old),
   'native_sampled_delta_edges':len(nd),'historical_cow_delta_edges':len(cd),'full_native_index_equivalent':False})
  del cow,reference
 result={'status':'LIMITED_DELTA_AUDIT_COMPLETED_FULL_EQUIVALENCE_NOT_ESTABLISHED','sample_selection':'first2(qid,condition) frozen before results; existing-query fallback first4 sorted IDs independent of answers',
  'sample_size':len(details),'native_primitives_executed':['add_fact_edges','add_passage_edges','add_synonymy_edges','add_new_nodes','add_new_edges'],
  'native_synonym_knn_scope':'exact allkeys KNN for allnew plus max4existing deterministic queries; not allentity rebuild',
  'full_native_rebuild_executed':False,'full_native_index_equivalent':False,
  'experiment_interpretation':'actual unmodified HippoRAG query retrieval over historical NEW_ENTITY_ONLY COW update; same update protocol as historicalV2, not native rebuild equality',
  'native_source_sha256':old.sha(Path(module.__file__)),'base_graph_unchanged':base.graph.vcount()==old.EXPECTED_BASE['vcount'] and base.graph.ecount()==old.EXPECTED_BASE['ecount'],
  'details':details,'api_calls':0,'gpu_calls':0}
 old.atomic_json(out/'graph_cow_native_equivalence_audit.json',result);print(json.dumps(result,ensure_ascii=False,indent=2))

if __name__=='__main__':
 p=argparse.ArgumentParser();p.add_argument('--out',type=Path,required=True);a=p.parse_args();audit(a.out.resolve())
