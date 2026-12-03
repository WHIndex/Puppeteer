"""Frozen30 genuine native all-entity incremental graph and retrieval."""
import argparse,copy,gc,ctypes,importlib,json,time,traceback
from unittest.mock import patch
import numpy as np
from .native_common import *
from experiments.dccer_baseline300_native_e2e import graph_isolated_retrieval as old
from experiments.dccer_v5_parallel_optimization_graph_e2e.graph_worker import cpu_config,batch_cache

class RowsStore(old.OverlayStore):
 def get_all_id_to_rows(self):return {k:dict(v) for k,v in self.hash_id_to_row.items()}

class NativeAllEntityKNN:
 def __init__(self,base_ids,texts):
  self.base_ids=base_ids;self.index={k:i for i,k in enumerate(base_ids)}
  # Native stops after101accepted neighbors. Only self and empty text can
  # be skipped. This prefix is provably sufficient, not an approximateKNN.
  self.prefix=min(2047,102+sum(not t for t in texts));ii=[];ss=[]
  for path in sorted((OUT/'common_knn').glob('*.npz')):
   with np.load(path) as z:ii.append(z['indices'][:,:self.prefix].copy());ss.append(z['scores'][:,:self.prefix].copy())
  self.indices=np.concatenate(ii);self.scores=np.concatenate(ss);assert len(self.indices)==len(base_ids)
 def for_view(self,view,path):
  ids=view.entity_node_keys;count=len(self.base_ids);z=np.load(path);assert ids[count:]==z['new_ids'].tolist()
  assert all(view.entity_embedding_store.get_row(k)['content'] for k in ids[count:]),'new empty entity would require larger exact prefix'
  overrides={int(q):(i,s) for q,i,s in zip(z['query_indices'],z['indices'],z['scores'])};lookup={k:i for i,k in enumerate(ids)}
  owner=self
  class Mapping:
   def keys(self):return ids
   def __len__(self):return len(ids)
   def __getitem__(self,key):
    index=lookup[key]
    if index in overrides:i,s=overrides[index];i=i[:owner.prefix];s=s[:owner.prefix]
    else:i=owner.indices[index];s=owner.scores[index]
    return ([ids[int(j)] for j in i],s.tolist())
  return Mapping()

def run(shard,shards):
 while not (OUT/'frozen_30_manifest.json').exists():time.sleep(5)
 rows=json.loads((OUT/'frozen_30_manifest.json').read_text())['questions'];assigned=[r for i,r in enumerate(rows) if i%shards==shard]
 while not all((OUT/f'native_knn_status_s{i}.json').exists() and json.loads((OUT/f'native_knn_status_s{i}.json').read_text()).get('status')=='COMPLETED' for i in range(2)):time.sleep(10)
 lock=host_slot(f'native_graph_{shard}');cpu_config();client=NativeClient(OUT);client.stage='native30_recognition';base=old.load_base(client,load_encoder=False)
 # Existing frozen300 numeric compatibility receipt is retained in new output.
 from shutil import copy2
 copy2(SOURCE/'query_cache_compatibility.json',OUT/f'query_cache_compatibility_source_s{shard}.json')
 # Load all300 cached queries: compatibility sample remains the original4.
 target=OUT/'query_cache_compatibility.json'
 if not target.exists():copy2(SOURCE/'query_cache_compatibility.json',target)
 cohort=json.loads((SOURCE/'historical300_manifest.json').read_text())['questions'];old.load_compatible_query_cache(OUT,base,cohort)
 meta=json.loads((OUT/'clean_entities.json').read_text());assert base.entity_node_keys==meta['ids'];knn=NativeAllEntityKNN(meta['ids'],meta['texts']);module=importlib.import_module('src.hipporag.HippoRAG')
 from native_parallel_qa import native_graph_retrieval
 completed=set();attempt={};start=time.time()
 while len(completed)<len(assigned):
  for row in assigned:
   qid=row['qid'];output=OUT/'native_retrieval'/f'{qid}.json'
   if output.exists():completed.add(qid);continue
   neighbor=OUT/'delta_knn'/f'{qid}.npz'
   if not neighbor.exists() or time.time()-attempt.get(qid,0)<120:continue
   view=None;begin=time.time()
   try:
    ready=json.loads((SOURCE/'embedding_ready/C2'/(row['document_id']+'.json')).read_text());batch=Path(ready['batch']);cache=batch_cache(batch);neighbors=json.loads((batch/'base_neighbors.json').read_text());material=next(r for r in read_jsonl(batch/'material_views.jsonl') if r['document_id']==row['document_id'])
    view,cow_delta=old.make_view(base,material,cache,neighbors)
    view.graph=base.graph.copy()
    for kind in ['entity','chunk','fact']:
     store=getattr(view,kind+'_embedding_store');setattr(view,kind+'_embedding_store',RowsStore(store.base,store.delta))
    view.node_to_node_stats={};view.ent_node_to_chunk_ids=copy.copy(base.ent_node_to_chunk_ids)
    view.add_fact_edges([material['document_id']],[material['triples']]);view.add_passage_edges([material['document_id']],[material['chunk_entities']])
    matrix=knn.for_view(view,neighbor)
    def cached_all_queries(query_ids,key_ids,**kwargs):
     assert query_ids==view.entity_node_keys and key_ids==view.entity_node_keys;assert kwargs['k']==2047;return matrix
    with patch.object(module,'retrieve_knn',side_effect=cached_all_queries):view.add_synonymy_edges()
    synonym_edges=len(view.node_to_node_stats);view.add_new_nodes();view.add_new_edges()
    # Native add_new_nodes uses entities then passages: verify exactindices.
    assert view.graph.vs['name']==list(view.node_name_to_vertex_idx.keys())
    native_delta={'native_new_nodes':view.graph.vcount()-base.graph.vcount(),'native_new_edges':view.graph.ecount()-base.graph.ecount(),'cow_new_edges':cow_delta['new_edges'],'all_old_synonym_queries':len(base.entity_node_keys),'all_query_count':len(matrix),'native_source_sha256':sha(Path(module.__file__)),'update_seconds':time.time()-begin}
    client.qid=qid;client.condition='NATIVE_C2';trace,mode=native_graph_retrieval(view,client,row['question']);rank=trace['doc_ids'].index(row['document_id'])+1 if row['document_id'] in trace['doc_ids'] else None
    trace.update({'qid':qid,'question':row['question'],'condition':'C2','update_protocol':'FULL_NATIVE_ALL_ENTITY_INCREMENTAL','own_material_id':row['document_id'],'own_material_rank':rank,'own_material_top5':bool(rank and rank<=5),'retrieval_mode':mode,'native_delta':native_delta,'elapsed_seconds':time.time()-begin,'material_source':str(SOURCE/'dccer_300_materials.jsonl'),'all_old_entities_processed':True})
    atomic_json(output,trace);completed.add(qid)
   except Exception as exc:atomic_json(OUT/'native_failures'/f'{qid}.json',{'status':'TECHNICAL_FAILURE','error':str(exc)[:1000],'traceback':traceback.format_exc(),'time':time.time()})
   finally:
    attempt[qid]=time.time()
    if view is not None:del view
    gc.collect();ctypes.CDLL(None).malloc_trim(0)
  atomic_json(OUT/f'native_graph_status_s{shard}.json',{'status':'COMPLETED' if len(completed)==len(assigned) else 'RUNNING','completed':len(completed),'expected':len(assigned),'elapsed_seconds':time.time()-start,'shard':shard})
  if len(completed)<len(assigned):time.sleep(10)
 client.close();lock.close()

if __name__=='__main__':
 p=argparse.ArgumentParser();p.add_argument('--shard',type=int,required=True);p.add_argument('--shards',type=int,default=4);a=p.parse_args();run(a.shard,a.shards)
