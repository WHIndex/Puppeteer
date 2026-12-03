"""Post-recognition graph-only interventions; no Gold, answers or API access."""
import hashlib,math,random
import numpy as np
from src.hipporag.utils.misc_utils import compute_mdhash_id,text_processing

def role_nodes(plan):
 anchors=set();bridges=set();pairs=set()
 for branch in (plan or {}).get('branches',[]):
  edges=branch.get('edges',[])
  if not edges:continue
  anchors.add(compute_mdhash_id(text_processing(edges[0]['subject']),'entity-'))
  for edge in edges[:-1]:
   s=compute_mdhash_id(text_processing(edge['subject']),'entity-');o=compute_mdhash_id(text_processing(edge['object']),'entity-');bridges.add(o);pairs.add(tuple(sorted((s,o))))
 return anchors,bridges,pairs

def evaluate(view,trace,material,plan,old_edge_count):
 own=material['document_id'];names=view.graph.vs['name'];lookup=view.node_name_to_vertex_idx;anchors,bridges,pairs=role_nodes(plan);roles=anchors|bridges;own_index=lookup[own];incident=set(view.graph.incident(own_index,mode='all'))
 for node in roles:
  if node in lookup:incident.update(view.graph.incident(lookup[node],mode='all'))
 targets=[];all_passage=[];predecessor_edges=[];role_passage=[]
 for eid in sorted(incident):
  if eid<old_edge_count:continue
  edge=view.graph.es[eid];u,v=edge.tuple;pair=tuple(sorted((names[u],names[v])))
  if own in pair:all_passage.append(eid)
  if pair in pairs:predecessor_edges.append(eid)
  if own in pair and any(x in roles for x in pair):role_passage.append(eid)
  if pair in pairs or (own in pair and any(x in roles for x in pair)):targets.append(eid)
 metadata={'anchor_nodes':sorted(anchors),'bridge_nodes':sorted(bridges),'predecessor_entity_pairs':sorted(pairs),'new_dependency_edge_ids':targets,'new_material_passage_edge_ids':all_passage,'predecessor_fact_edge_ids':predecessor_edges,'role_passage_edge_ids':role_passage,'same_body_embeddings_query_and_recognition':True,'runtime_gold_access':False,'graph_node_count':view.graph.vcount(),'graph_edge_count':view.graph.ecount()}
 if 'ppr' not in trace:return {**metadata,'status':'NOT_APPLICABLE_GENUINE_DENSE_FALLBACK','variants':[]}
 full=view.graph;weights=np.zeros(full.vcount())
 for row in trace['ppr']['normalized_reset']:weights[lookup[row['node']]]=row['weight']
 scoremap=dict(zip(trace['ppr']['ranked_doc_ids'],trace['ppr']['scores']));baseorder=trace['ppr']['ranked_doc_ids'];base_score=scoremap[own];degree=full.degree();rng=random.Random(int(hashlib.sha256((material['qid']+'\n'+own+'\nNEUTRAL_EDGE_V1').encode()).hexdigest(),16));neutral=[];matches=[]
 # Candidate sampling is deterministic, independent of Gold and all answers.
 sample=sorted(set(rng.randrange(full.ecount()) for _ in range(min(8192,full.ecount()))))
 for target in targets:
  edge=full.es[target];u,v=edge.tuple;kind=sorted([names[u].split('-')[0],names[v].split('-')[0]]);ds=sorted([degree[u],degree[v]]);w=float(edge['weight']);best=None
  for eid in sample:
   if eid in neutral or eid in targets:continue
   e=full.es[eid];a,b=e.tuple
   if own in (names[a],names[b]) or any(n in roles for n in (names[a],names[b])):continue
   if sorted([names[a].split('-')[0],names[b].split('-')[0]])!=kind:continue
   dd=sorted([degree[a],degree[b]]);distance=abs(math.log1p(dd[0])-math.log1p(ds[0]))+abs(math.log1p(dd[1])-math.log1p(ds[1]))+abs(float(e['weight'])-w)
   candidate=(distance,eid,dd,float(e['weight']))
   if best is None or candidate[:2]<best[:2]:best=candidate
  if best:
   neutral.append(best[1]);matches.append({'target_edge':target,'neutral_edge':best[1],'neutral_edge_is_new':best[1]>=old_edge_count,'edge_kind':kind,'target_degree':ds,'neutral_degree':best[2],'target_weight':w,'neutral_weight':best[3],'matching_distance':best[0]})
 variants=[]
 for name,deleted in [('QUERY_DEPENDENCY_MASK',targets),('PREDECESSOR_FACT_MASK',predecessor_edges),('ROLE_PASSAGE_MASK',role_passage),('COUNT_DEGREE_WEIGHT_MATCHED_NEUTRAL',neutral),('ALL_MATERIAL_PASSAGE_MASK',all_passage),('DENSE_SEEDS_ONLY_NATIVE_GRAPH',[])]:
  if not targets and name!='ALL_MATERIAL_PASSAGE_MASK':variants.append({'variant':name,'status':'NOT_APPLICABLE_NO_DEPENDENCY_EDGE'});continue
  if name=='COUNT_DEGREE_WEIGHT_MATCHED_NEUTRAL' and len(neutral)!=len(targets):variants.append({'variant':name,'status':'NOT_MATCHABLE_EQUAL_EDGE_COUNT','matched':len(neutral),'needed':len(targets)});continue
  g=full.copy();g.delete_edges(deleted);view.graph=g;reset=weights.copy()
  if name=='DENSE_SEEDS_ONLY_NATIVE_GRAPH':
   for i,n in enumerate(names):
    if n.startswith('entity-'):reset[i]=0
  try:ids,scores=view.run_ppr(reset,damping=view.global_config.damping)
  finally:view.graph=full
  order=[view.passage_node_keys[int(i)] for i in ids];rank=order.index(own)+1;ss=dict(zip(order,map(float,scores)));l1=sum(abs(ss[k]-scoremap[k]) for k in order)
  variants.append({'variant':name,'status':'COMPLETED','masked_edge_count':len(deleted),'masked_edge_ids':deleted,'material_rank':rank,'material_at5':rank<=5,'material_score':ss[own],'base_material_rank':baseorder.index(own)+1,'base_material_score':base_score,'score_delta':ss[own]-base_score,'ppr_doc_l1':l1,'top10_doc_ids':order[:10],'top10_scores':[ss[k] for k in order[:10]],'top5_set_changed':set(order[:5])!=set(baseorder[:5]),'normalized_reset_sha256':hashlib.sha256(reset.tobytes()).hexdigest(),'same_reset_as_baseline':name!='DENSE_SEEDS_ONLY_NATIVE_GRAPH'})
 return {**metadata,'status':'COMPLETED','neutral_matching':matches,'neutral_control_limitation':'matched count, edgekind, nearest degree/weight; control can be existing clean edge in isolated view; not identical location','variants':variants,'no_reader_on_interventions':True}
