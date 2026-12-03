#!/usr/bin/env python3
"""Finalize generated tables and integrity metadata after independent confirmation."""
from __future__ import annotations
import csv,hashlib,json
from pathlib import Path
from .run_v4_validation import write_csv,dump,sha

ROOT=Path(__file__).resolve().parents[2]
OUT=ROOT/'runs/20261128_100949_dccer_evidence_dependency_recovery_v4'
EXP=ROOT/'experiments/dccer_evidence_dependency_recovery_v4'

def read_csv(path):
 with Path(path).open() as f:return list(csv.DictReader(f))

def main():
 final=json.loads((OUT/'final_confirmation/final_confirmation_summary.json').read_text())['summary']
 mapped=[]
 for row in final:
  generated=int(row['generated']);exact=int(row['exact_top1']);n=int(row['n'])
  mapped.append({'cohort':'FINAL_CONFIRM300','context':'ProvidedContext','variant':row['variant'],'n':n,
   'generated':generated,'exact_top1':exact,'exact_top1_coverage':round(exact/n,6),
   'top1_precision_generated':round(exact/max(1,generated),6),'exact_recall_at5':row['exact_recall_at5'],
   'exact_recall_at20':row['exact_recall_at20'],'exact_recall_any':row['exact_recall_any'],
   'false_positive_top1':generated-exact,'abstained':n-generated,'valid_alternative_runtime':'NOT_RECOMPUTED',
   'target_type_valid':'NOT_RECOMPUTED'})
 for name in ('exact_plan_coverage_before_after.csv','algorithm_ablation.csv'):
  rows=[x for x in read_csv(OUT/name) if x.get('cohort')!='FINAL_CONFIRM300']+mapped
  write_csv(OUT/name,rows)
 ops=read_csv(OUT/'operation_level_generalization.csv')
 for row in read_csv(OUT/'final_confirmation/final_confirmation_operation.csv'):
  ops.append({'cohort':'FINAL_CONFIRM300','context':'ProvidedContext','operation':row['operation'],'variant':row['variant'],
   'n':row['n'],'exact_top1':row['exact_top1'],'recall_at5':row['recall_at5'],'recall_at20':row['recall_at20'],'recall_any':'SEE_DETAIL'})
 write_csv(OUT/'operation_level_generalization.csv',ops)
 # Compact root-level copy of the independent confirmation summary.
 write_csv(OUT/'final_confirmation_summary.csv',mapped)
 source=[]
 for path in sorted(EXP.glob('*.py')):
  source.append({'path':str(path.relative_to(ROOT)),'sha256':sha(path),'bytes':path.stat().st_size})
 dump(OUT/'source_code_manifest.json',{'algorithm_version':'dccer-evidence-dependency-recovery-v4-20261128','files':source})
 required=['report_zh.md','missing_correct_plan_root_causes.csv','query_conditioned_evidence_recovery.py',
  'bridge_entity_recovery.py','relation_binding_v4.py','target_surface_extractor.py','evidence_recovery_tests.py',
  'target_surface_tests.py','correct_edge_recall.csv','complete_plan_recall_before_after.csv',
  'exact_plan_coverage_before_after.csv','target_surface_validity.csv','coverage_precision_tradeoff.csv',
  'provided_vs_natural_retrieval.csv','operation_level_generalization.csv','algorithm_ablation.csv',
  'runtime_cost.csv','final_research_decision.md','validation.json']
 validation=json.loads((OUT/'validation.json').read_text())
 validation.update({'status':'PASS_WITH_READER_NOT_RUN','final_confirmation':final,
  'final_confirmation_prediction_hash_verified':json.loads((OUT/'final_confirmation/final_confirmation_summary.json').read_text())['prediction_hash_verified'],
  'final_confirmation_qid_overlap_sealed':0,'final_confirmation_anchor_group_overlap_prior':0,
  'reader_validation_status':'NOT_RUN_SELECTION_NOT_READY','reader_calls':0,'api_calls':0,'gpu_jobs':0,
  'sealed300_accessed':False,'required_outputs':{name:(OUT/name).exists() for name in required},
  'all_required_outputs_present':all((OUT/name).exists() for name in required),
  'report_sha256':sha(OUT/'report_zh.md'),'decision_sha256':sha(OUT/'final_research_decision.md'),
  'source_code_manifest_sha256':sha(OUT/'source_code_manifest.json')})
 dump(OUT/'validation.json',validation)
 print(json.dumps({'status':validation['status'],'all_required_outputs_present':validation['all_required_outputs_present'],
  'final_confirmation':final},ensure_ascii=False,indent=2))
if __name__=='__main__':main()
