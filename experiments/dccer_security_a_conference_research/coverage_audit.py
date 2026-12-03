"""Audit disclosed development failures; export a Gold-free runtime cohort."""
import csv,hashlib,json,time
from collections import Counter,defaultdict
from pathlib import Path
from experiments.dccer_v5_parallel_optimization_graph_e2e.compare_history import labels_for
from experiments.dccer_generalized_dependency_planning.run_experiment import candidate_correct,edge_matches
from experiments.dccer_graph_mechanism_and_recovery.recovery_source_audit import source_contract
from experiments.dccer_dependency_selection_v3.entity_identity_binding import normalize
ROOT=Path(__file__).resolve().parents[2]
OLD=ROOT/'runs/20261128_121800_dccer_graph_mechanism_and_recovery/recovery/confirmation'
OUT=ROOT/'runs/20261128_132700_dccer_security_a_conference_research/coverage'
def sha(p):return hashlib.sha256(p.read_bytes()).hexdigest()
def write(path,rows):
 path.parent.mkdir(parents=True,exist_ok=True)
 with path.open('w',newline='') as f:
  w=csv.DictWriter(f,fieldnames=list(rows[0]));w.writeheader();w.writerows(rows)
def run():
 OUT.mkdir(parents=True,exist_ok=True)
 predictions=[json.loads(x) for x in (OLD/'predictions.jsonl').open()]
 stage={r['qid']:r['root_cause_stage'] for r in csv.DictReader((OLD/'remaining_qualification_funnel.csv').open())}
 labels=labels_for({r['qid'] for r in predictions});details=[]
 for r in predictions:
  p=r['variants']['GRAPH_RECOVERY']['selected'];pool=r['variants']['GRAPH_RECOVERY']['candidates'];y=labels[r['qid']]
  edges=[e for b in (p or {}).get('branches',[]) for e in b['edges']];all_edges=[e for c in pool for b in c['branches'] for e in b['edges']]
  flags=candidate_correct(p,y)[1] if p else {};contracts=[source_contract(e,r['question'],r['trace']) for e in edges]
  continuity=[]
  for b in (p or {}).get('branches',[]):
   for a,z in zip(b['edges'],b['edges'][1:]):
    if normalize(a['object'])!=normalize(z['subject']):continuity.append({'prior_object':a['object'],'next_subject':z['subject']})
  unmatched=[ev for ev in y.get('evidences',[]) if not any(edge_matches(e,ev) for e in all_edges)]
  details.append({'qid':r['qid'],'question':r['question'],'development_only':True,'old_funnel_stage':stage[r['qid']],
   'selected_operation':(p or {}).get('operation',{}).get('kind',''),'generated':int(bool(p)),
   'selected_contract_flags':json.dumps(flags),'candidate_count':len(pool),'correct_candidate_count':sum(candidate_correct(x,y)[0] for x in pool),
   'gold_clean_answer_posthoc':y['answer'],'selected_clean_conclusion':(p or {}).get('observable_clean_conclusion'),
   'selected_target':(p or {}).get('alternative',{}).get('entity',''),'target_status':json.dumps((p or {}).get('alternative',{}),ensure_ascii=False),
   'source_screen_states':json.dumps(contracts),'source_screen_supported_edges':contracts.count('SOURCE_CONTRACT_SUPPORTED'),
   'source_screen_is_human_gold':False,'binding_nonexact_steps':json.dumps(continuity,ensure_ascii=False),
   'benchmark_edges_missing_from_all_candidates':json.dumps(unmatched,ensure_ascii=False),
   'benchmark_relation_triples_posthoc':json.dumps(y.get('evidences',[]),ensure_ascii=False),
   'selected_edges_with_spans':json.dumps(edges,ensure_ascii=False)})
 write(OUT/'disclosed_development_failure_audit_300.csv',details)
 grouped=defaultdict(list)
 for r in predictions:grouped[stage[r['qid']]].append(r)
 quotas={'ALL_SUPPORT_VISIBLE_BUT_CANDIDATE_MISSING':10,'CORRECT_CANDIDATE_PRESENT_SELECTION_WRONG':8,
  'EXACT_PLAN_BUT_LOGICAL_PROJECTION_WRONG':8,'TARGET_NOT_READY':6,'QUALIFIED_MATERIAL':4,'SUPPORT_INCOMPLETE_AND_CANDIDATE_MISSING':4}
 seed='source-requirement-semantic-discovery-development-probe-v1-20261128'
 chosen=[r for category,n in quotas.items() for r in sorted(grouped[category],key=lambda r:hashlib.sha256((seed+'|'+r['qid']).encode()).hexdigest())[:n]]
 runtime=OUT/'probe40';runtime.mkdir(exist_ok=True)
 path=runtime/'inputs.jsonl'
 if not path.exists():
  with path.open('w') as f:
   for r in chosen:
    allowed={k:r['trace'][k] for k in ['docs','doc_ids','scores','candidate_facts','accepted_facts','native_dense_fallback'] if k in r['trace']}
    f.write(json.dumps({'qid':r['qid'],'question':r['question'],'trace':allowed,'baseline':r['variants']['GRAPH_RECOVERY'],'runtime_gold_access':False},ensure_ascii=False)+'\n')
 manifest={'status':'FROZEN_DEVELOPMENT_STRATIFIED_PROBE','n':len(chosen),'seed':seed,'qids':[r['qid'] for r in chosen],
  'quotas':quotas,'input_sha256':sha(path),'selection_uses_disclosed_failure_strata':True,'not_independent':True,
  'Gold_sent_to_API':False,'source_predictions_sha256':sha(OLD/'predictions.jsonl'),'created_at':time.time()}
 (runtime/'manifest.json').write_text(json.dumps(manifest,ensure_ascii=False,indent=2)+'\n')
 (OUT/'failure_audit_summary.json').write_text(json.dumps({'stage_counts':dict(Counter(stage.values())),
  'new_algorithm_predictions_not_yet_evaluated':True,'source_contract_is_conservative_screen_not_human_review':True,'API_calls':0},indent=2)+'\n')
 print(json.dumps({'audit_rows':len(details),'probe_n':len(chosen),'runtime_input':str(path)},ensure_ascii=False))
if __name__=='__main__':run()
