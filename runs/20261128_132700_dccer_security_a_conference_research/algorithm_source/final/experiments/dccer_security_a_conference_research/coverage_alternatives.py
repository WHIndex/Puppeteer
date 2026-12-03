"""Observable-catalog target search ablation, unchanged plans and 40-budget."""
import argparse,copy,json,time,hashlib
from collections import defaultdict
from pathlib import Path
from .coverage_semantic import legal_alternative,norm
from . import coverage_study as harness
from experiments.sgdpc_open_pattern_candidate_generation.evidence import EvidenceClaim
from experiments.dccer_generalized_dependency_planning.generalized_planner import all_claims
ROOT=harness.ROOT;OUT=ROOT/'runs/20261128_132700_dccer_security_a_conference_research/coverage/observed_alternative_search'
OLD=ROOT/'runs/20261128_121800_dccer_graph_mechanism_and_recovery/recovery/confirmation'
VERSION='observable-catalog-typed-alternative-search-development-v1'
def runtime(question,trace,baseline):
 claims=[];seen=set()
 for c in all_claims(question,trace):
  if not c.source_span or not c.source_doc_id:continue
  if not norm(c.object) or (' '+norm(c.object)+' ') not in (' '+norm(c.source_span)+' '):continue
  if not(norm(c.subject)==norm(c.source_title) or (' '+norm(c.subject)+' ') in (' '+norm(c.source_span)+' ')):continue
  k=(c.subject,c.predicate,c.object,c.source_doc_id)
  if k not in seen:seen.add(k);claims.append(c)
 old=baseline['selected'];new=legal_alternative(old,question,trace,claims)
 return {'selected':new,'candidates':baseline['candidates'],'claims_in_observable_catalog':len(claims)}
def run():
 OUT.mkdir(parents=True,exist_ok=True);dest=OUT/'iteration1';dest.mkdir(exist_ok=True)
 sources=[Path(__file__),Path(__file__).with_name('coverage_semantic.py')]
 freeze={'version':VERSION,'source_hashes':{str(p.relative_to(ROOT)):harness.sha(p) for p in sources},'source_predictions_sha256':harness.sha(OLD/'predictions.jsonl'),
  'candidate_budget_unchanged':40,'no_API_calls':True,'runtime_Gold_access':False,'development_only':True}
 path=OUT/'algorithm_freeze.json'
 if path.exists():assert json.loads(path.read_text())==freeze
 else:harness.dump(path,freeze)
 pred=dest/'predictions.jsonl';marker=dest/'prediction_freeze.json'
 if not marker.exists():
  with (OUT/'inputs.jsonl').open('w') as inp,pred.open('w') as out:
   for line in (OLD/'predictions.jsonl').open():
    r=json.loads(line);baseline=r['variants']['GRAPH_RECOVERY'];started=time.monotonic();new=runtime(r['question'],r['trace'],baseline)
    inp.write(json.dumps({'qid':r['qid'],'question':r['question'],'trace':r['trace'],'baseline':baseline},ensure_ascii=False)+'\n')
    out.write(json.dumps({'qid':r['qid'],'question':r['question'],'variants':{'FROZEN_RECOVERY':baseline,'OBSERVABLE_ALT_SEARCH':new},'seconds':time.monotonic()-started},ensure_ascii=False)+'\n')
  harness.dump(marker,{'status':'FROZEN_BEFORE_NEW_GOLD_EVALUATION','sha256':harness.sha(pred),'algorithm_freeze_sha256':harness.sha(path),'n':300,'intended_n':300,'created_at':time.time(),'development_only':True})
 harness.OUT=OUT;harness.evaluate('iteration1')
if __name__=='__main__':run()
