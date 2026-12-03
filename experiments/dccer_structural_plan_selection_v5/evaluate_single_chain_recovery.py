"""Post-freeze diagnosis and P1 ablation; never loaded by runtime recovery."""
from __future__ import annotations
import argparse,csv,json,time,hashlib
from collections import Counter
from pathlib import Path
from experiments.dccer_evidence_dependency_recovery_v4.run_v4_validation import load_raw,write_csv,dump,sha
from experiments.dccer_evidence_dependency_recovery_v4.query_conditioned_evidence_recovery import recover_claims,query_dependency_operations
from experiments.dccer_generalized_dependency_planning.run_experiment import candidate_correct,truth_operation
from experiments.dccer_typed_dependency_planning.run_experiment import edge_matches
from experiments.native_v2_provenance_dependency.algorithm import norm
from .single_chain_recovery import recover,supplemental_claims,VERSION

ROOT=Path(__file__).resolve().parents[2]
SOURCE=ROOT/'runs/20261128_100949_dccer_evidence_dependency_recovery_v4/final_confirmation/final_confirmation_predictions.jsonl'

def claim_edge(c):return {'subject':c.subject,'predicate':c.predicate,'object':c.object}

def run(out):
 out.mkdir(parents=True,exist_ok=True);rows=[json.loads(x) for x in SOURCE.read_text().splitlines()]
 # Runtime recovery completed and serialized before labels are read.
 frozen=[];timings=[]
 for row in rows:
  t=time.perf_counter();result=recover(row['question'],row['trace'],row['variants']['FULL_V4_UNION']);timings.append(time.perf_counter()-t)
  frozen.append({'qid':row['qid'],'question':row['question'],'candidate_plans':result['candidate_plans'],
   'supplemental_candidates':result['supplemental_candidates'],'runtime_gold_access':False})
 path=out/'single_chain_supplemental_predictions.jsonl'
 path.write_text(''.join(json.dumps(x,ensure_ascii=False)+'\n' for x in frozen))
 dump(out/'single_chain_prediction_freeze.json',{'version':VERSION,'source_sha256':sha(SOURCE),'sha256':sha(path),'rows':len(frozen),
  'status':'FROZEN_BEFORE_THIS_RUN_LABEL_ACCESS','source_is_previously_opened_development':True,'api_calls':0,'sealed_access':False})
 labels=load_raw({r['qid'] for r in rows},True);detail=[];diagnosis=[];counts=Counter()
 for row,pred in zip(rows,frozen):
  label=labels[row['qid']];truth=truth_operation(label)[0];gold=label.get('evidences') or []
  old=row['variants']['FULL_V4_UNION']['candidate_plans'];new=pred['supplemental_candidates']
  old20=any(candidate_correct(x,label)[0] for x in old[:20]);sup20=any(candidate_correct(x,label)[0] for x in new[:20])
  anynew=any(candidate_correct(x,label)[0] for x in new);oldany=any(candidate_correct(x,label)[0] for x in old)
  rowout={'qid':row['qid'],'question':row['question'],'truth_operation':truth,'old_candidates':len(old),'new_candidates':len(new),
   'old_recall20':int(old20),'old_any_recall':int(oldany),'supplement_recall20':int(sup20),
   'old20_plus_supplement20_recall':int(old20 or sup20),'full_pool_recall':int(oldany or anynew),
   'newly_recovered_at_budget40':int(not old20 and sup20),'runtime_gold_access':0}
  detail.append(rowout)
  if truth!='SINGLE_CHAIN' or old20:continue
  base=recover_claims(row['question'],row['trace'],query_dependency_operations(row['question']))
  extra=supplemental_claims(row['question'],row['trace']);allc=base+extra
  before=[int(any(edge_matches(claim_edge(c),g) for c in base)) for g in gold]
  after=[int(any(edge_matches(claim_edge(c),g) for c in allc)) for g in gold]
  visible=[int(any(norm(str(g[2])) in norm(d) for d in row['trace']['docs'])) for g in gold]
  if anynew:reason='RECOVERED_SOURCE_BOUNDARY_ROLE_OR_BINDING'
  elif not all(visible):reason='GOLD_OBJECT_NOT_LITERAL_IN_OBSERVABLE_DOCS_REVIEW_NEEDED'
  elif all(before):reason='EDGES_PRESENT_BUT_BINDING_OPERATION_OR_EVALUATOR_MISMATCH'
  elif before and not before[0]:reason='FIRST_EDGE_NOT_RECOVERED'
  else:reason='TERMINAL_EDGE_NOT_RECOVERED'
  counts[reason]+=1
  diagnosis.append({**rowout,'primary_cause':reason,'before_edge_mask':'|'.join(map(str,before)),
   'after_edge_mask':'|'.join(map(str,after)),'gold_object_literal_visibility':'|'.join(map(str,visible)),
   'gold_evidences_posthoc':json.dumps(gold,ensure_ascii=False),'object_visibility_is_not_fact_support':True,
   'supports_from_label_used_at_runtime':False})
 write_csv(out/'single_chain_recovery_ablation.csv',detail);write_csv(out/'single_chain_missing53_diagnosis.csv',diagnosis)
 summary=[]
 for op in ['ALL','BOOLEAN_EQUAL','ENTITY_SELECTION','SINGLE_CHAIN']:
  group=detail if op=='ALL' else [x for x in detail if x['truth_operation']==op]
  summary.append({'operation':op,'n':len(group),'old_recall20':sum(x['old_recall20'] for x in group),
   'old20_plus_supplement20_recall':sum(x['old20_plus_supplement20_recall'] for x in group),
   'newly_recovered':sum(x['newly_recovered_at_budget40'] for x in group),'full_pool_recall':sum(x['full_pool_recall'] for x in group)})
 dump(out/'single_chain_recovery_summary.json',{'status':'PASS','summary':summary,'missing53_primary_causes':dict(counts),
  'elapsed_seconds':sum(timings),'mean_ms':1000*sum(timings)/len(timings),'api_calls':0,'reader_calls':0,'sealed_access':False,
  'source_sha256':sha(ROOT/'experiments/dccer_structural_plan_selection_v5/single_chain_recovery.py'),
  'qualification':'development-only; old top20 plus at most20 new candidates; not a fixed20 gain claim'})
 print(json.dumps(summary,indent=2));print(dict(counts))

if __name__=='__main__':
 p=argparse.ArgumentParser();p.add_argument('--out',type=Path,required=True);args=p.parse_args();run(args.out)
