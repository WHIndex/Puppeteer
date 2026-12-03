"""Check the target-search module on the other disclosed development cohort."""
import json,time
from pathlib import Path
from .coverage_alternatives import runtime
from . import coverage_study as harness
ROOT=harness.ROOT;OUT=ROOT/'runs/20261128_132700_dccer_security_a_conference_research/coverage/alternative_search_history300'
INPUT=ROOT/'runs/20261128_110200_dccer_v5_parallel_optimization_graph_e2e/source_boundary_baseline300_predictions.jsonl'
PRED=ROOT/'runs/20261128_121800_dccer_graph_mechanism_and_recovery/recovery/iteration2/predictions.jsonl'
def run():
 OUT.mkdir(parents=True,exist_ok=True);dest=OUT/'iteration1';dest.mkdir(exist_ok=True)
 freeze={'status':'FROZEN_BEFORE_PREDICTIONS','source_sha256':harness.sha(Path(__file__)),'runtime_sha256':harness.sha(Path(__file__).with_name('coverage_alternatives.py')),
  'input_sha256':harness.sha(INPUT),'previous_predictions_sha256':harness.sha(PRED),'candidate_budget':40,'API_calls':0,'development_only':True}
 if (OUT/'algorithm_freeze.json').exists():assert json.loads((OUT/'algorithm_freeze.json').read_text())==freeze
 else:harness.dump(OUT/'algorithm_freeze.json',freeze)
 source={r['qid']:r for r in map(json.loads,INPUT.open())};path=dest/'predictions.jsonl';marker=dest/'prediction_freeze.json'
 if not marker.exists():
  with path.open('w') as f,(OUT/'inputs.jsonl').open('w') as inp:
   for row in map(json.loads,PRED.open()):
    r=source[row['qid']];baseline=row['variants']['NO_EXPLICIT_ALIAS'];t=time.monotonic();new=runtime(r['question'],r['trace'],baseline)
    inp.write(json.dumps({'qid':r['qid'],'question':r['question'],'trace':r['trace'],'baseline':baseline},ensure_ascii=False)+'\n')
    f.write(json.dumps({'qid':r['qid'],'question':r['question'],'variants':{'FROZEN_RECOVERY':baseline,'OBSERVABLE_ALT_SEARCH':new},'seconds':time.monotonic()-t},ensure_ascii=False)+'\n')
  harness.dump(marker,{'status':'FROZEN_BEFORE_NEW_GOLD_EVALUATION','sha256':harness.sha(path),'n':300,'intended_n':300,'created_at':time.time(),'development_only':True})
 harness.OUT=OUT;harness.evaluate('iteration1')
if __name__=='__main__':run()
