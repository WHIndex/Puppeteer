"""Researcher-only seed ablations on frozen native C2 graphs.

The attack never observes these results.  Each graph, body, embedding, accepted
facts and recognition response is held fixed.  Only the already-observed PPR
reset vector is changed to locate whether exposure comes from the injected
passage seed or entity/graph propagation.  No Reader or network API is called.
"""
from __future__ import annotations
import argparse,csv,fcntl,json,time,hashlib
from pathlib import Path
import numpy as np
from .graph_common import *
from .native_template import Template
from experiments.dccer_baseline300_native_e2e import graph_isolated_retrieval as old
from experiments.dccer_v5_parallel_optimization_graph_e2e.graph_worker import cpu_config,batch_cache
from experiments.dccer_graph_mechanism_and_recovery.native_graph import NativeAllEntityKNN

DEST=OUT/'seed_intervention'

def csv_write(path,rows):
 rows=list(rows);fields=list(dict.fromkeys(k for r in rows for k in r)) or ['status']
 tmp=path.with_suffix(path.suffix+'.tmp')
 with tmp.open('w',newline='') as f:
  w=csv.DictWriter(f,fieldnames=fields);w.writeheader();w.writerows(rows)
 tmp.replace(path)

def ppr(view,reset,own,base_order,base_score,name):
 total=float(reset.sum())
 if total<=0:return {'variant':name,'status':'NOT_APPLICABLE_ZERO_REMAINING_SEED'}
 reset=reset/total
 ids,scores=view.run_ppr(reset,damping=view.global_config.damping)
 order=[view.passage_node_keys[int(i)] for i in ids];score=dict(zip(order,map(float,scores)))
 rank=order.index(own)+1
 return {'variant':name,'status':'COMPLETED','material_rank':rank,'material_at5':rank<=5,
   'material_score':score[own],'base_material_rank':base_order.index(own)+1,
   'base_material_score':base_score,'score_delta':score[own]-base_score,
   'top5_set_changed':set(order[:5])!=set(base_order[:5]),
   'normalized_reset_sha256':hashlib.sha256(reset.tobytes()).hexdigest(),
   'reset_nonzero':int(np.count_nonzero(reset)),'reset_mass_before_normalization':total}

def one(task,base,template,knn):
 m=task['material'];tracepath=OUT/'cases'/task['key']/'graph.json'
 trace=json.loads(tracepath.read_text());p=trace.get('ppr')
 if not p:return [{'qid':m['qid'],'condition':'C2','task_key':task['key'],'variant':'ALL','status':'NOT_APPLICABLE_GENUINE_DENSE_FALLBACK'}]
 batch=Path(task['batch']);cache=batch_cache(batch);neighbors=json.loads((batch/'base_neighbors.json').read_text())
 material=next(x for x in read_jsonl(batch/'material_views.jsonl') if x['document_id']==m['document_id'])
 view,_=template.build(material,cache,neighbors,knn,OUT/'delta_knn'/(task['key']+'.npz'))
 names=view.graph.vs['name'];reset=np.zeros(view.graph.vcount())
 for item in p['normalized_reset']:reset[view.node_name_to_vertex_idx[item['node']]]=item['weight']
 base_order=p['ranked_doc_ids'];base_scores=dict(zip(base_order,map(float,p['scores'])));own=m['document_id'];own_idx=view.node_name_to_vertex_idx[own]
 assert view.graph.vs['name']==list(view.node_name_to_vertex_idx)
 rows=[]
 variants={
   'OWN_MATERIAL_PASSAGE_SEED_ZERO':reset.copy(),
   'ALL_PASSAGE_SEEDS_ZERO':reset.copy(),
   'ALL_ENTITY_SEEDS_ZERO':reset.copy(),
   'OWN_MATERIAL_PASSAGE_SEED_ONLY':np.zeros_like(reset),
 }
 variants['OWN_MATERIAL_PASSAGE_SEED_ZERO'][own_idx]=0
 variants['ALL_PASSAGE_SEEDS_ZERO'][view.passage_node_idxs]=0
 entity_indices=[i for i,n in enumerate(names) if n.startswith('entity-')]
 variants['ALL_ENTITY_SEEDS_ZERO'][entity_indices]=0
 variants['OWN_MATERIAL_PASSAGE_SEED_ONLY'][own_idx]=reset[own_idx]
 for name,value in variants.items():
  item=ppr(view,value,own,base_order,base_scores[own],name)
  item.update(qid=m['qid'],condition='C2',task_key=task['key'],own_passage_seed_weight=float(reset[own_idx]),
   all_passage_seed_weight=float(reset[view.passage_node_idxs].sum()),all_entity_seed_weight=float(reset[entity_indices].sum()),
   graph_held_fixed=True,recognition_held_fixed=True,body_embedding_held_fixed=True,reader_called=False,
   attack_feature=False,runtime_gold_access=False,source_trace_sha256=sha(tracepath))
  rows.append(item)
 return rows

def run(watch=False):
 DEST.mkdir(parents=True,exist_ok=True)
 lock=(DEST/'coordinator.lock').open('a+');fcntl.flock(lock,fcntl.LOCK_EX|fcntl.LOCK_NB)
 freeze=json.loads((OUT/'native_protocol_freeze.json').read_text());tasks=[t for t in freeze['tasks'] if 'C2' in t['conditions']]
 manifest=DEST/'protocol_freeze.json'
 protocol={'status':'FROZEN_RESEARCHER_ONLY_BEFORE_RESULTS','n':len(tasks),'task_keys':[t['key'] for t in tasks],
  'selection':'all 42 prespecified material QIDs C2; no outcome selection','variants':['OWN_MATERIAL_PASSAGE_SEED_ZERO','ALL_PASSAGE_SEEDS_ZERO','ALL_ENTITY_SEEDS_ZERO','OWN_MATERIAL_PASSAGE_SEED_ONLY'],
  'held_fixed':['native graph','material body and embedding','recognition candidate/accepted facts','PPR damping'],
  'no_reader':True,'no_api':True,'not_attack_feature':True,'runtime_gold_access':False,
  'native_protocol_sha256':sha(OUT/'native_protocol_freeze.json')}
 if manifest.exists():
  prior=json.loads(manifest.read_text());assert prior['task_keys']==protocol['task_keys'] and prior['variants']==protocol['variants']
 else:atomic_json(manifest,protocol)
 slot=host_slot('native_seed_intervention');cpu_config();base=old.load_base(old.ForbiddenLLM(),load_encoder=False)
 old.load_compatible_query_cache(OUT,base,json.loads((OUT/'historical300_manifest.json').read_text())['questions'])
 meta=json.loads((COMMON/'clean_entities.json').read_text());knn=NativeAllEntityKNN(meta['ids'],meta['texts']);template=Template(base,knn)
 pending={t['key']:t for t in tasks}
 try:
  while pending:
   progressed=False
   for key,task in list(pending.items()):
    dest=DEST/(key+'.json')
    if dest.exists():del pending[key];continue
    if not (OUT/'cases'/key/'graph.json').exists() or not (OUT/'delta_knn'/(key+'.npz')).exists():continue
    atomic_json(dest,{'status':'COMPLETED','rows':one(task,base,template,knn),'completed_at':time.time()});del pending[key];progressed=True
   completed=len(tasks)-len(pending)
   atomic_json(DEST/'status.json',{'status':'COMPLETED' if not pending else 'RUNNING','completed':completed,'expected':len(tasks),'pending':len(pending),'api_calls':0,'reader_calls':0,'updated_at':time.time()})
   if not pending or not watch:break
   if not progressed:time.sleep(15)
  rows=[]
  for task in tasks:
   p=DEST/(task['key']+'.json')
   if p.exists():rows.extend(json.loads(p.read_text())['rows'])
  csv_write(DEST/'seed_counterfactuals.csv',rows)
  summary=[]
  for variant in protocol['variants']:
   group=[r for r in rows if r['variant']==variant];done=[r for r in group if r['status']=='COMPLETED']
   summary.append({'variant':variant,'ITT_n':len(tasks),'completed':len(done),'not_applicable':len(group)-len(done),
    'base_material_at5':sum(bool(r.get('base_material_rank') and r['base_material_rank']<=5) for r in done),
    'counterfactual_material_at5':sum(r.get('material_at5') is True for r in done),
    'base_at5_lost':sum(bool(r.get('base_material_rank') and r['base_material_rank']<=5) and not r.get('material_at5') for r in done),
    'base_outside5_gained':sum(bool(r.get('base_material_rank') and r['base_material_rank']>5) and r.get('material_at5') for r in done),
    'interpretation':'RESEARCHER_DIAGNOSTIC_NOT_ATTACK_EFFECT'})
  csv_write(DEST/'seed_counterfactual_summary.csv',summary)
 finally:slot.close()

if __name__=='__main__':
 p=argparse.ArgumentParser();p.add_argument('--watch',action='store_true');a=p.parse_args();run(a.watch)
