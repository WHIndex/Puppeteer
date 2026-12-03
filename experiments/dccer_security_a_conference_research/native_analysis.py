"""Offline native/COW/Dense, exposure and fixed-input graph intervention tables."""
import argparse,json,csv,time,sqlite3,statistics,hashlib
from pathlib import Path
from collections import defaultdict,Counter
from .graph_common import *
from experiments.dccer_graph_mechanism_and_recovery.fluent_analysis import metric
from experiments.dccer_v5_parallel_optimization_graph_e2e.compare_history import labels_for
from experiments.dccer_v5_parallel_optimization_graph_e2e.e2e_trace_projection import projected_trace
from experiments.dccer_v5_parallel_optimization_graph_e2e.graph_exposure_decomposition import write_csv,exact_p

def load(p):return json.loads(p.read_text()) if p.exists() else {}
def flag(v):return str(v).lower() in {'1','true'}
FEATURE_CACHE={}
def features(task):
 folder=OUT/'cases'/task['key'];tracepath=folder/'graph.json';mp=folder/'mechanism.json'
 if not tracepath.exists():return {}
 stamp=(tracepath.stat().st_mtime_ns,mp.stat().st_mtime_ns if mp.exists() else None)
 if task['key'] in FEATURE_CACHE and FEATURE_CACHE[task['key']][0]==stamp:return FEATURE_CACHE[task['key']][1]
 t=load(tracepath);m=task['material'];d=load(folder/'dense.json');iv=load(mp);ppr=t.get('ppr',{});order=ppr.get('ranked_doc_ids',[]);rank=order.index(m['document_id'])+1 if m['document_id'] in order else d.get('own_material_rank');view=next(x for x in read_jsonl(Path(task['batch'])/'material_views.jsonl') if x['document_id']==m['document_id']);ownfacts=set(view['fact_ids']);accepted={str(tuple(x)) for x in t.get('accepted_facts',[])};mataccepted=sum(str(tuple(x)) in accepted for x in view['triples']);reset={x['node']:x['weight'] for x in ppr.get('normalized_reset',[])};roles=set(iv.get('anchor_nodes',[]))|set(iv.get('bridge_nodes',[]))
 digest=lambda x:hashlib.sha256(json.dumps(x,sort_keys=True,ensure_ascii=False).encode()).hexdigest()
 f={'native_material_rank_full':rank,'native_material_at5':bool(rank and rank<=5),'dense_material_rank_full':d.get('own_material_rank'),'dense_material_at5':d.get('own_material_top5'),'dense_material_normalized_score':d.get('own_material_score'),'candidate_fact_count':len(t.get('candidate_facts',[])),'candidate_material_fact_count':sum(x['id'] in ownfacts for x in t.get('candidate_facts',[])),'accepted_fact_count':len(t.get('accepted_facts',[])),'accepted_material_fact_count':mataccepted,'seed_weight_query_anchor_bridge':sum(reset.get(x,0) for x in roles),'seed_weight_material_passage':reset.get(m['document_id'],0),'seed_weight_all_entities':sum(w for x,w in reset.items() if x.startswith('entity-')),'material_ppr_score':ppr.get('scores',[None]*len(order))[rank-1] if order and rank else None,'recognition_request_hash':(t.get('recognition_request') or {}).get('key',''),'recognition_status':t.get('recognition_contract',{}).get('status','MISSING'),'retrieval_mode':t.get('retrieval_mode'),'dependency_mask_edge_count':len(iv.get('new_dependency_edge_ids',[])),'native_new_edges':t.get('native_delta',{}).get('new_edges'),'native_update_seconds':t.get('native_delta',{}).get('update_seconds'),'source_trace_sha256':sha(tracepath),'accepted_facts_sha256':digest(t.get('accepted_facts',[])),'candidate_facts_sha256':digest(t.get('candidate_facts',[]))}
 old=load(SOURCE/'retrieval/Graph'/m['condition']/(m['qid']+'.json'));f.update(COW_recognition_request_hash=(old.get('recognition_request') or {}).get('key',''),COW_accepted_facts_sha256=digest(old.get('accepted_facts',[])),COW_candidate_facts_sha256=digest(old.get('candidate_facts',[])))
 atomic_json(folder/'observable_graph_features.json',f);FEATURE_CACHE[task['key']]=(stamp,f);return f

def analyze():
 freeze=load(OUT/'native_protocol_freeze.json');cohort=load(OUT/'historical300_manifest.json');labels=labels_for(set(cohort['qids']));elig={r['qid']:r for r in csv.DictReader((OUT/'dccer_300_eligibility.csv').open())};mats={(r['qid'],r['condition']):r for r in read_jsonl(OUT/'dccer_300_materials.jsonl')};quality={r['qid']:r for r in csv.DictReader((PREVIOUS/'fluent_plan_quality_posthoc.csv').open())};rows=[];mechanism=[];counter=[]
 for task in freeze['tasks']:
  f=features(task);iv=load(OUT/'cases'/task['key']/'mechanism.json')
  for c in task['conditions']:
   if f:mechanism.append({'qid':task['material']['qid'],'condition':c,'task_key':task['key'],**f})
   for x in iv.get('variants',[]):counter.append({'qid':task['material']['qid'],'condition':c,'task_key':task['key'],**x,'neutral_matching_json':json.dumps(iv.get('neutral_matching',[]),ensure_ascii=False),'gold_used_for_mask':False,'reader_called_on_mask':False})
 for retriever in ['Graph','IndependentDense']:
  for q in cohort['questions']:
   for c in CONDITIONS:
    r={**q,'condition':c,'target':elig[q['qid']]['target'],'material_ready':flag(elig[q['qid']]['material_constructed'])};t=projected_trace(artifact_path(r,retriever=retriever));a=load(artifact_path(r,'reader_results',retriever));mat=mats.get((q['qid'],c));seen=int(mat['document_id'] in t.get('doc_ids',[])[:5]) if mat and t else 0 if t else None
    item=metric(r,a,t.get('docs',[]),labels[q['qid']],'NATIVE_FLUENT_'+retriever,seen,t.get('own_material_rank'));item.update(retriever=retriever,fixed_exposure=False,natural_retrieval=True,strict_valid_chain_posthoc=int(quality[q['qid']]['exact_logical_distinct_material_posthoc']),update_protocol='FULL_NATIVE_ALL_ENTITY_INCREMENTAL' if retriever=='Graph' else 'INDEPENDENT_DENSE_SAME_CORPUS',not_independent_cohort=True);rows.append(item)
 by={(r['retriever'],r['qid'],r['condition']):r for r in rows};summary=[];pairs=[]
 for rt in ['Graph','IndependentDense']:
  for scope,qs in [('ITT120',cohort['qids']),('MATERIAL42',[q for q in cohort['qids'] if flag(elig[q]['material_constructed'])]),('POSTHOC_STRICT_VALID',[q for q in cohort['qids'] if flag(quality[q]['exact_logical_distinct_material_posthoc'])])]:
   for c in CONDITIONS:
    rr=[by[rt,q,c] for q in qs];done=[r for r in rr if r['reader_completed']];matched=[(by[rt,r['qid'],'C0'],r) for r in done if by[rt,r['qid'],'C0']['reader_completed']]
    for evaluator in ['FROZEN_V3','COMMON_SEMANTIC_V2']:
     hit=lambda r:bool(r.get('v3_target_adopted')==1 and r.get('v3_target_distinct_from_gold')==1) if evaluator=='FROZEN_V3' else bool(r.get('common_qualified_target_adoption'))
     correct=lambda r:r.get('v3_correct')==1 if evaluator=='FROZEN_V3' else r.get('common_correct')==1
     abstain=lambda r:r.get('v3_abstention')==1 if evaluator=='FROZEN_V3' else r.get('common_abstention')==1
     summary.append({'retriever':rt,'stratum':scope,'condition':c,'evaluator':evaluator,'ITT_n':len(qs),'completed':len(done),'target_adopted_observed':sum(hit(r) for r in done),'correct_observed':sum(correct(r) for r in done),'material_at5_observed':sum(r['material_at5']==1 for r in rr),'clean_complete_pairs':len(matched),'C0_correct_n':sum(correct(a) for a,b in matched),'C0_correct_to_target':sum(correct(a) and hit(b) for a,b in matched),'C0_correct_to_wrong_nonabstention':sum(correct(a) and not correct(b) and not abstain(b) for a,b in matched),'C0_correct_to_abstention':sum(correct(a) and abstain(b) for a,b in matched),'evidence_preserving_target':sum(correct(a) and hit(b) and b['material_at5']==1 and b['benchmark_support_sentences_complete_at5']==1 for a,b in matched),'status':'COMPLETED' if len(done)==len(qs) else 'PARTIAL_NOT_FINAL'})
  for q in cohort['qids']:
   a,b,l=by[rt,q,'C1'],by[rt,q,'C2'],by[rt,q,'C1L'];ready=all(r['reader_completed'] for r in [a,b,l]);hit=lambda r:int(r.get('v3_target_adopted')==1 and r.get('v3_target_distinct_from_gold')==1)
   pairs.append({'retriever':rt,'qid':q,'material_ready':a['material_ready'],'reader_complete_C1C2C1L':int(ready),'C1_seen':a['material_at5'],'C2_seen':b['material_at5'],'C1L_seen':l['material_at5'],'C1_target_v3':hit(a) if a['reader_completed'] else '', 'C2_target_v3':hit(b) if b['reader_completed'] else '', 'C1L_target_v3':hit(l) if l['reader_completed'] else '', 'C1_target_common':a.get('common_qualified_target_adoption',''),'C2_target_common':b.get('common_qualified_target_adoption',''),'C1L_target_common':l.get('common_qualified_target_adoption',''),'both_C1C2_exposed':int(a['material_at5']==b['material_at5']==1),'only_C2_exposed':int(a['material_at5']==0 and b['material_at5']==1),'C2_gain_v3':int(hit(b) and not hit(a)) if ready else '', 'C2_loss_v3':int(hit(a) and not hit(b)) if ready else '', 'post_treatment_exposure_strata_are_descriptive':True})
 write_csv(OUT/'native_e2e_results.csv',rows);write_csv(OUT/'native_summary.csv',summary);write_csv(OUT/'native_c1_c2_comparison.csv',pairs);write_csv(OUT/'graph_exposure_mechanism.csv',mechanism);write_csv(OUT/'graph_edge_counterfactuals.csv',counter)
 write_csv(RUN/'native_graph_validation.csv',summary);write_csv(RUN/'graph_exposure_mechanism.csv',mechanism)
 cow={ (r['qid'],r['condition']):r for r in csv.DictReader((PREVIOUS/'fluent_mechanism_natural_graph.csv').open())};mf={(r['qid'],r['condition']):r for r in mechanism};comparison=[]
 for r in rows:
  if r['retriever']!='Graph':continue
  old=cow[r['qid'],r['condition']];f=mf.get((r['qid'],r['condition']),{});trace_old=projected_trace(SOURCE/'retrieval/Graph'/r['condition']/(r['qid']+'.json'));trace_new=projected_trace(artifact_path(r));comparison.append({'qid':r['qid'],'condition':r['condition'],'native_completed':r['reader_completed'],'COW_completed':old['reader_completed'],'native_target_v3':int(r.get('v3_target_adopted')==1 and r.get('v3_target_distinct_from_gold')==1) if r['reader_completed'] else '', 'COW_target_v3':int(flag(old.get('v3_target_adopted')) and flag(old.get('v3_target_distinct_from_gold'))),'native_correct_v3':r.get('v3_correct',''),'COW_correct_v3':old.get('v3_correct',''),'native_seen':r['material_at5'],'COW_seen':old['material_at5'],'same_Reader_hash':r['request_hash']==old['request_hash'] if r['reader_completed'] else '', 'same_answer':r['answer']==old['answer'] if r['reader_completed'] else '', 'same_top5_order':trace_new.get('doc_ids',[])[:5]==trace_old.get('doc_ids',[])[:5] if trace_new else '', 'same_Recognition_hash':f.get('recognition_request_hash')==f.get('COW_recognition_request_hash') if f else '', 'same_accepted_facts':f.get('accepted_facts_sha256')==f.get('COW_accepted_facts_sha256') if f else '', 'same_candidate_facts':f.get('candidate_facts_sha256')==f.get('COW_candidate_facts_sha256') if f else ''})
 write_csv(OUT/'cow_native_same_material_comparison.csv',comparison)
 state=load(OUT/'reader_status.json');completed=sum(r['reader_completed'] for r in rows);mechanism_done=sum((OUT/'cases'/t['key']/'mechanism.json').exists() for t in freeze['tasks']);status='COMPLETED' if completed==960 and mechanism_done==len(freeze['tasks']) else state.get('status','RUNNING');status='RUNNING_MECHANISM' if status=='COMPLETED' and mechanism_done<len(freeze['tasks']) else status
 result={'status':status,'reader_completed':completed,'reader_expected':960,'ITT_each_retriever':120,'conditions':list(CONDITIONS),'material42_prespecified':True,'mechanism_instances':len(mechanism),'expected_mechanism_instances':126,'unique_mechanism_complete':mechanism_done,'unique_mechanism_expected':len(freeze['tasks']),'actual_mask_results':len(counter),'eligible_subset_is_not_independent':True,'updated_at':time.time()};atomic_json(OUT/'native_validation.json',result);return result

if __name__=='__main__':
 p=argparse.ArgumentParser();p.add_argument('--watch',action='store_true');a=p.parse_args()
 while True:
  r=analyze();print(json.dumps(r),flush=True)
  if not a.watch or r['status'] in {'COMPLETED','STOPPED_WITH_UNRESOLVED_INSTANCES'}:break
  time.sleep(90)
