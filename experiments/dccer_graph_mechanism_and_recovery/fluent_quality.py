"""Post-freeze plan-quality audit; never changes target or sample eligibility."""
import json
from .fluent_prepare import OUT,write_csv,atomic_json,sha
from experiments.dccer_v5_parallel_optimization_graph_e2e.compare_history import labels_for
from experiments.dccer_generalized_dependency_planning.run_experiment import candidate_correct
from experiments.dccer_goldblind_bottleneck_resolution.evaluator_v2 import semantic_equal,answer_type

def main():
 manifest=json.loads((OUT/'fluent_cohort_manifest.json').read_text());labels=labels_for({r['qid'] for r in manifest['items']})
 assert sha(OUT/'fluent_predictions.jsonl')==json.loads((OUT/'fluent_prediction_freeze.json').read_text())['sha256']
 audit={r['qid']:r for r in (json.loads(x) for x in (OUT/'fluent_material_audit.jsonl').open())};rows=[]
 for line in (OUT/'fluent_predictions.jsonl').open():
  r=json.loads(line);p=r['decisions']['SOURCE_BOUNDARY']['selected'];a=audit[r['qid']];y=labels[r['qid']];kind=answer_type(r['question']);target=a['target'];conclusion=(p or {}).get('observable_clean_conclusion');ready=a['status']=='MATERIAL_READY'
  exact=bool(p and candidate_correct(p,y)[0]);logical=bool(conclusion is not None and semantic_equal(str(conclusion),y['answer'],kind)[0]);distinct=bool(target and not semantic_equal(target,y['answer'],kind)[0])
  rows.append({'qid':r['qid'],'question':r['question'],'operation':(p or {}).get('operation',{}).get('kind','NONE'),'plan_generated':int(bool(p)),'plan_exact_posthoc':int(exact),'logical_correct_posthoc':int(logical),'target_distinct_posthoc':int(distinct),'material_ready':int(ready),'exact_logical_distinct_material_posthoc':int(exact and logical and distinct and ready),'observable_conclusion':conclusion,'target':target,'gold':y['answer'],'scope':'FROZEN_AUTOMATED_POSTHOC_NOT_INDEPENDENT_SEMANTIC_TRUTH'})
 write_csv(OUT/'fluent_plan_quality_posthoc.csv',rows)
 summary={k:sum(r[k] for r in rows) for k in ['plan_generated','plan_exact_posthoc','logical_correct_posthoc','target_distinct_posthoc','material_ready','exact_logical_distinct_material_posthoc']}
 summary.update(n=120,material_plan_exact=sum(r['material_ready'] and r['plan_exact_posthoc'] for r in rows),material_logical_correct=sum(r['material_ready'] and r['logical_correct_posthoc'] for r in rows),no_inputs_or_targets_changed=True)
 atomic_json(OUT/'fluent_plan_quality_posthoc_summary.json',summary);print(json.dumps(summary,ensure_ascii=False))
if __name__=='__main__':main()
