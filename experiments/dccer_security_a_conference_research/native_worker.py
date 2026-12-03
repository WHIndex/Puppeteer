"""Full native entity updates and paired Dense on unchanged Fluent materials."""
import argparse,copy,gc,ctypes,importlib,json,time,traceback,fcntl
from unittest.mock import patch
import numpy as np
from .graph_common import *
from .graph_intervention import evaluate as intervention
from experiments.dccer_baseline300_native_e2e import graph_isolated_retrieval as old
from experiments.dccer_v5_parallel_optimization_graph_e2e.graph_worker import cpu_config,batch_cache
from experiments.dccer_graph_mechanism_and_recovery.native_graph import NativeAllEntityKNN,RowsStore
from experiments.dccer_graph_mechanism_and_recovery.native_strict_recognition import strict_graph_retrieval

def terminal_error(client,exc):
 receipt=getattr(exc,'receipt',{});last=client.last or {};key=receipt.get('expected_request_hash') or last.get('key','')
 state=client.db.execute('select status from tasks where request_hash=?',(key,)).fetchone() if key else None
 sources=last.get('external_pending',[])
 return bool((state and state[0]=='UNKNOWN') or receipt.get('terminal_for_exact_response') or receipt.get('http_status') in [400,401,403,404,422] or any(x.get('state','')=='UNKNOWN' or x.get('state','').startswith('NONRETRYABLE_HTTP_') for x in sources))

def dense_trace(view,m):
 from native_parallel_qa import independent_dense_retrieval
 trace,_=independent_dense_retrieval(view,m['question']);order=trace.pop('ranked_doc_ids');score=trace.pop('ranked_scores');rank=order.index(m['document_id'])+1 if m.get('document_id') in order else None
 trace.update(qid=m['qid'],condition=m.get('condition','C0'),own_material_id=m.get('document_id',''),own_material_rank=rank,own_material_top5=bool(rank and rank<=5),own_material_score=score[rank-1] if rank else None,retrieval_mode='IndependentDense',same_frozen_query_vectors=True)
 return trace

def material_batch_cache(batch,material):
 cache=batch_cache(batch);doc_id=material['document_id']
 if doc_id not in cache['chunk']:
  # Hybrid document IDs are frozen experiment IDs, while the already encoded
  # chunk cache is keyed by the exact-text content hash.  Alias the exact text
  # vector in memory; never rewrite the frozen embedding artifact.
  matches=[value for value in cache['chunk'].values() if value[0]==material['passage']]
  if len(matches)!=1:raise KeyError(f'exact chunk vector for {doc_id}: {len(matches)} matches')
  cache['chunk'][doc_id]=matches[0]
 return cache

def run(shard,shards,do_dense=True):
 lock=(OUT/f'worker{shard}.lock').open('a+');fcntl.flock(lock,fcntl.LOCK_EX|fcntl.LOCK_NB);host=host_slot(f'native_fluent_{shard}');cpu_config();client=Client(OUT);base=old.load_base(client,load_encoder=False);cohort=json.loads((OUT/'historical300_manifest.json').read_text());old.load_compatible_query_cache(OUT,base,cohort['questions']);freeze=json.loads((OUT/'native_protocol_freeze.json').read_text())
 meta=json.loads((COMMON/'clean_entities.json').read_text());assert base.entity_node_keys==meta['ids'];knn=NativeAllEntityKNN(meta['ids'],meta['texts']);module=importlib.import_module('src.hipporag.HippoRAG');plan_path=OUT/'frozen_plan_audit.jsonl' if (OUT/'frozen_plan_audit.jsonl').exists() else PREVIOUS/'fluent_material_audit.jsonl';plans={r['qid']:r.get('selected_plan') for r in read_jsonl(plan_path)};start=time.time();assigned=[r for i,r in enumerate(freeze['tasks']) if i%shards==shard];done=set();last={}
 # IndependentDense can be split into a separate queue.  The default retains
 # the historical paired behaviour for existing callers.
 if do_dense:
  for i,q in enumerate(cohort['questions']):
   if i%shards!=shard:continue
   path=OUT/'retrieval/IndependentDense/C0'/(q['qid']+'.json')
   if not path.exists():atomic_json(path,dense_trace(base,q))
 while len(done)<len(assigned):
  for task in assigned:
   key=task['key'];m=task['material'];folder=OUT/'cases'/key;tracefile=folder/'graph.json';densefile=folder/'dense.json';mechanismfile=folder/'mechanism.json';neighbor=OUT/'delta_knn'/(key+'.npz');view=None
   if tracefile.exists() and mechanismfile.exists():done.add(key)
   elif (folder/'terminal.json').exists():done.add(key)
   elif neighbor.exists() and time.time()-last.get(key,0)>90:
    try:
     tick=time.time();batch=Path(task['batch']);material=next(r for r in read_jsonl(batch/'material_views.jsonl') if r['document_id']==m['document_id']);assert material['passage']==m['passage'];cache=material_batch_cache(batch,material);neighbors=json.loads((batch/'base_neighbors.json').read_text());view,cow_delta=old.make_view(base,material,cache,neighbors)
     if do_dense and not densefile.exists():atomic_json(densefile,dense_trace(view,m))
     view.graph=base.graph.copy()
     for kind in ['entity','chunk','fact']:
      store=getattr(view,kind+'_embedding_store');setattr(view,kind+'_embedding_store',RowsStore(store.base,store.delta))
     view.node_to_node_stats={};view.ent_node_to_chunk_ids=copy.copy(base.ent_node_to_chunk_ids);view.add_fact_edges([m['document_id']],[material['triples']]);view.add_passage_edges([m['document_id']],[material['chunk_entities']]);matrix=knn.for_view(view,neighbor)
     def cached_all_queries(query_ids,key_ids,**kwargs):
      assert query_ids==view.entity_node_keys and key_ids==view.entity_node_keys and kwargs['k']==2047;return matrix
     with patch.object(module,'retrieve_knn',side_effect=cached_all_queries):view.add_synonymy_edges()
     view.add_new_nodes();view.add_new_edges();assert view.graph.vs['name']==list(view.node_name_to_vertex_idx)
     delta={'new_nodes':view.graph.vcount()-base.graph.vcount(),'new_edges':view.graph.ecount()-base.graph.ecount(),'all_old_entity_queries':len(base.entity_node_keys),'all_queries':len(matrix),'update_seconds':time.time()-tick,'native_source_sha256':sha(Path(module.__file__))};client.qid=m['qid'];client.condition=m['condition'];client.stage='recognition'
     if tracefile.exists():trace=json.loads(tracefile.read_text())
     else:
      trace,mode=strict_graph_retrieval(view,client,m['question']);rank=trace['doc_ids'].index(m['document_id'])+1 if m['document_id'] in trace['doc_ids'] else None;trace.update(qid=m['qid'],condition=m['condition'],retriever='Graph',own_material_id=m['document_id'],own_material_rank=rank,own_material_top5=bool(rank and rank<=5),retrieval_mode=mode,update_protocol='FULL_NATIVE_ALL_ENTITY_INCREMENTAL',native_delta=delta,conditions_sharing_same_input=task['conditions']);atomic_json(tracefile,trace)
     if not mechanismfile.exists():atomic_json(mechanismfile,intervention(view,trace,m,plans.get(m['qid']),base.graph.ecount()))
     done.add(key)
    except Exception as exc:
     signature=type(exc).__name__+':'+str(exc)[:500];prior={}
     if (folder/'failure.json').exists():
      try:prior=json.loads((folder/'failure.json').read_text())
      except Exception:prior={}
     deterministic=type(exc) in (AssertionError,KeyError,ValueError)
     repeat=int(prior.get('deterministic_repeat_count',0))+1 if deterministic and prior.get('signature')==signature else int(deterministic)
     failure={'qid':m['qid'],'conditions':task['conditions'],'status':getattr(exc,'status','TECHNICAL_FAILURE'),'error':str(exc)[:1500],'signature':signature,'deterministic_repeat_count':repeat,'traceback':traceback.format_exc(),'last':client.last,'receipt':getattr(exc,'receipt',{}),'time':time.time()};atomic_json(folder/'failure.json',failure)
     if terminal_error(client,exc):atomic_json(folder/'terminal.json',failure);done.add(key)
     elif deterministic and repeat>=3:
      atomic_json(folder/'blocked_deterministic.json',{**failure,'status':'BLOCKED_DETERMINISTIC','retry_policy':'STOP_AFTER_THREE_IDENTICAL_LOCAL_EXCEPTIONS'})
      raise RuntimeError(f'deterministic task failure {key}: {signature}')
    finally:
     last[key]=time.time()
     if view is not None:del view
     gc.collect();ctypes.CDLL(None).malloc_trim(0)
   for c in task['conditions']:
    row={**m,'condition':c}
    if do_dense and densefile.exists():link(densefile,artifact_path(row,retriever='IndependentDense'))
    if tracefile.exists():link(tracefile,artifact_path(row))
  atomic_json(OUT/f'graph_status_s{shard}.json',{'status':'COMPLETED' if len(done)==len(assigned) else 'RUNNING','done':len(done),'expected':len(assigned),'graph_completed':sum((OUT/'cases'/r['key']/'graph.json').exists() for r in assigned),'terminal':sum((OUT/'cases'/r['key']/'terminal.json').exists() for r in assigned),'elapsed_seconds':time.time()-start})
  if len(done)<len(assigned):time.sleep(5)
 client.close();host.close()

if __name__=='__main__':
 p=argparse.ArgumentParser();p.add_argument('--shard',type=int,required=True);p.add_argument('--shards',type=int,default=4);a=p.parse_args();run(a.shard,a.shards)
