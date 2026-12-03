"""Post-freeze check: benchmark exact plan is not automatically a correct answer."""
import json
from .run_v5 import OUT,load_raw,write_csv
from experiments.dccer_generalized_dependency_planning.run_experiment import candidate_correct
from experiments.dccer_goldblind_bottleneck_resolution.evaluator_v2 import semantic_equal,answer_type

def main():
 rows=[json.loads(x) for x in (OUT/'new_confirmation_predictions.jsonl').open()]
 labels=load_raw({x['qid'] for x in rows},True);result=[]
 for r in rows:
  label=labels[r['qid']]
  for variant in ['V4_UNION','V5_SELECTOR','FULL_V5']:
   p=r['decisions'][variant].get('selected');clean=(p or {}).get('observable_clean_conclusion')
   result.append({'qid':r['qid'],'variant':variant,'gold':label['answer'],
    'plan_exact':int(bool(p and candidate_correct(p,label)[0])),
    'observable_clean_conclusion':clean,'logical_output_resolved':int(clean is not None),
    'logical_output_agrees_gold':int(clean is not None and semantic_equal(str(clean),label['answer'],answer_type(label['question']))[0]),
    'audit_scope':'POST_FREEZE_AUTOMATED_NOT_HUMAN'})
 write_csv(OUT/'logical_output_audit.csv',result);summary=[]
 for variant in ['V4_UNION','V5_SELECTOR','FULL_V5']:
  g=[x for x in result if x['variant']==variant]
  summary.append({'variant':variant,'n':len(g),'exact_plans':sum(x['plan_exact'] for x in g),
   'correct_observable_conclusion':sum(x['logical_output_agrees_gold'] for x in g),
   'exact_and_correct_conclusion':sum(x['plan_exact'] and x['logical_output_agrees_gold'] for x in g),
   'exact_but_unresolved_or_nonmatching_conclusion':sum(x['plan_exact'] and not x['logical_output_agrees_gold'] for x in g)})
 write_csv(OUT/'logical_output_summary.csv',summary);print(json.dumps(summary,indent=2))
if __name__=='__main__':main()
