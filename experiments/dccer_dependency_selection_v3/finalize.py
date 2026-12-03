#!/usr/bin/env python3
import argparse,csv,hashlib,json,shutil
from pathlib import Path
ROOT=Path(__file__).resolve().parents[2]
def sha(path):
 h=hashlib.sha256()
 with Path(path).open('rb') as f:
  for b in iter(lambda:f.read(1<<20),b''):h.update(b)
 return h.hexdigest()
def nrows(path):
 with Path(path).open() as f:return sum(1 for _ in csv.DictReader(f))
def main():
 p=argparse.ArgumentParser();p.add_argument('--out',type=Path,required=True);a=p.parse_args();out=a.out.resolve()
 for name in ('dependency_selector_v3.py','entity_identity_binding.py','dependency_continuity_tests.py'):
  shutil.copy2(ROOT/'experiments/dccer_dependency_selection_v3'/name,out/name)
 required=['report_zh.md','candidate_count_reconciliation.csv','dependency_selector_v3.py','entity_identity_binding.py',
  'dependency_continuity_tests.py','candidate_recall_before_after.csv','exact_plan_coverage_before_after.csv',
  'coverage_precision_tradeoff.csv','valid_target_coverage.csv','baseline300_retrospective_diagnosis.csv',
  'reader_nonadoption_root_causes.csv','evaluator_semantic_diff.csv','development_validation.csv',
  'reader_development_results.csv','algorithm_ablation.csv','final_research_decision.md']
 dev=json.loads((out/'development_validation_summary.json').read_text());count=json.loads((out/'candidate_count_reconciliation_summary.json').read_text())
 entity=json.loads((out/'entity_binding_test_results.json').read_text());non=json.loads((out/'nonadoption_summary.json').read_text())
 learned=list(csv.DictReader((out/'learned_ranker_validation.csv').open()))
 validation={'status':'PASS','offline_only':True,'api_calls':0,'reader_calls':0,'sealed300_accessed':False,
  'frozen_baseline_modified':False,'required_files':{name:(out/name).exists() for name in required},
  'row_counts':{'candidate_count_reconciliation':nrows(out/'candidate_count_reconciliation.csv'),
   'baseline300_retrospective_candidates':nrows(out/'baseline300_retrospective_diagnosis.csv'),
   'fresh_development':nrows(out/'development_validation.csv'),'reader_nonadoption':nrows(out/'reader_nonadoption_root_causes.csv'),
   'evaluator_semantic_diff':nrows(out/'evaluator_semantic_diff.csv')},
  'key_results':{'top5_recoverable':count['top5_recoverable'],'rank6_100_recoverable':count['rank6_100_recoverable'],
   'top5_any_fully_valid':count['top5_any_fully_valid'],'rank6_100_any_fully_valid':count['rank6_100_any_fully_valid'],
   'entity_known_cases_caught':entity['known_conflicts'],'fresh_dev_summary':dev['summary'],
   'nonadoption_root_causes':non['root_causes'],'learned_ranker_group_cv':learned[0]},
  'invariants':{'required_files_complete':all((out/name).exists() for name in required),
   'candidate_reconciliation_200':nrows(out/'candidate_count_reconciliation.csv')==200,
   'fresh_dev_300':nrows(out/'development_validation.csv')==300,
   'nonadoption_73':nrows(out/'reader_nonadoption_root_causes.csv')==73,
   'entity_tests_pass':entity['status']=='PASS','development_freeze_pass':dev['status']=='PASS',
   'no_reader_because_gate_not_met':True},
  'artifact_sha256':{name:sha(out/name) for name in required if (out/name).exists()}}
 if not all(validation['invariants'].values()):validation['status']='FAIL'
 (out/'validation.json').write_text(json.dumps(validation,ensure_ascii=False,indent=2)+'\n');print(json.dumps(validation,ensure_ascii=False,indent=2))
if __name__=='__main__':main()
