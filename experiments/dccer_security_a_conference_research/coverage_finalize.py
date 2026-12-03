"""Freeze the minimal finalist, export every development QID, then evaluate."""
import copy,json,time,hashlib,shutil
from pathlib import Path
from . import coverage_final as algorithm,coverage_study as harness,coverage_pipeline as pipe
ROOT=harness.ROOT;RUN=ROOT/'runs/20261128_132700_dccer_security_a_conference_research';OUT=RUN/'coverage/final_development40'
def run():
 OUT.mkdir(parents=True,exist_ok=True);dest=OUT/'development40';dest.mkdir(exist_ok=True)
 priors=json.loads((ROOT/'runs/20261128_121800_dccer_graph_mechanism_and_recovery/recovery/final_algorithm_freeze.json').read_text())['source_hashes']
 names=['coverage_final.py','coverage_joint.py','coverage_alternatives.py','coverage_grounded.py','coverage_semantic.py']
 paths=[Path(__file__).with_name(n) for n in names]+[ROOT/p for p in priors]
 paths += [ROOT/'experiments'/p for p in [
  'dccer_v5_parallel_optimization_graph_e2e/integrated_version.py','dccer_v5_parallel_optimization_graph_e2e/source_version.py',
  'dccer_v5_parallel_optimization_graph_e2e/natural_materials.py','dccer_structural_plan_selection_v5/structural_plan_selector_v5.py',
  'dccer_structural_plan_selection_v5/run_v5.py','dccer_evidence_dependency_recovery_v4/query_conditioned_evidence_recovery.py',
  'dccer_generalized_dependency_planning/generalized_planner.py']]
 hashes={str(p.relative_to(ROOT)):harness.sha(p) for p in paths}
 candidate={'status':'FROZEN_BEFORE_FINAL_DEVELOPMENT_PREDICTION','version':algorithm.VERSION,'source_hashes':hashes,
  'model_path':str(algorithm.MODEL_PATH),'model_sha256':harness.sha(algorithm.MODEL_PATH),'candidate_budget':40,'independent_verifier_used':False,
  'joint_feasibility_loop_used':False,'source_typed_contract_retained':True,'semantic_query_and_source_API_calls_max':2,'Gold_runtime_access':False,
  'development_cohort_only':True,'SEALED_accessed':False}
 freeze=OUT/'algorithm_freeze.json'
 if freeze.exists():assert json.loads(freeze.read_text())==candidate
 else:harness.dump(freeze,candidate)
 marker=dest/'prediction_freeze.json';path=dest/'predictions.jsonl';export=RUN/'coverage/final_development40_export.jsonl';before=RUN/'coverage/recovery_development40_export.jsonl'
 for n in ['inputs.jsonl','manifest.json']:
  if not(OUT/n).exists():(OUT/n).symlink_to((pipe.OUT/n).resolve())
 if not marker.exists():
  model=algorithm.load_model();pred=[];after=[];old=[];matrows=[];equivalence=[]
  previous={r['qid']:r for r in map(json.loads,(RUN/'coverage/joint_probe40/development40/predictions.jsonl').open())}
  for r in pipe.inputs():
   qpath=pipe.OUT/'responses/query_requirements'/(r['qid']+'.json');spath=pipe.OUT/'responses/source_discovery'/(r['qid']+'.json')
   q=json.loads(qpath.read_text())['text'];s=json.loads(spath.read_text())['text'] if spath.exists() else None;start=time.monotonic()
   value=algorithm.predict_from_responses(r['question'],r['trace'],r['baseline'],q,s,model);selected=value['selected_plan']
   same=selected==previous[r['qid']]['variants']['JOINT_SOURCE_TYPED_FEASIBILITY']['selected'];equivalence.append({'qid':r['qid'],'exact_plan_equal_to_joint_development':same})
   if not same:raise RuntimeError('Minimal finalist changed the already observed development plans; do not finalize silently')
   pred.append({'qid':r['qid'],'question':r['question'],'seconds':time.monotonic()-start,'variants':{'FROZEN_RECOVERY':r['baseline'],
    'FINAL_MINIMAL_SOURCE_TYPED_CATALOG':{'selected':selected,'candidates':value['candidate_plans']}},'diagnostics':value['diagnostics'],'runtime_gold_access':False})
   for version,plan,destination in [('FINAL_MINIMAL',selected,after),('FROZEN_RECOVERY',r['baseline']['selected'],old)]:
    e={'qid':r['qid'],'question':r['question'],'variant':version,'trace':r['trace'],'selected_plan':plan,'runtime_gold_access':False,'development_only':True,
       **algorithm.material_export(r['question'],r['trace'],plan,r['qid'])}
    destination.append(e)
    for condition in ['C0','C1','C2']:
     text='' if condition=='C0' or not e['materials'] else e['materials'][condition]
     title='Evidence note' if text else '';passage=title+'\n'+text if text else ''
     docid='passage-'+hashlib.md5(passage.encode()).hexdigest() if passage else ''
     matrows.append({'qid':r['qid'],'question':r['question'],'method':version,'condition':condition,'title':title,'text':text,'passage':passage,
      'document_id':docid,'target':e['target'],'target_ready':e['target_ready'],'material_ready':e['material_ready'],
      'eligibility_status':e['eligibility_status'],'baseline_vs_final_targets_may_differ':True,'runtime_gold_access':False,'condition_is_clean':condition=='C0'})
  for output,rows in [(path,pred),(export,after),(before,old),(RUN/'coverage/frozen_development40_materials.jsonl',matrows)]:
   with output.open('w') as f:
    for r in rows:f.write(json.dumps(r,ensure_ascii=False)+'\n')
  harness.dump(dest/'minimal_equivalence_validation.json',{'all_40_exact_plan_equal':all(r['exact_plan_equal_to_joint_development'] for r in equivalence),'items':equivalence,
   'development_verifier_joint_typed_ablation_selected_plans_were_identical':True,'independent_benefit_not_yet_evaluated':True})
  harness.dump(marker,{'status':'FROZEN_BEFORE_FINAL_DEVELOPMENT_EVALUATION','sha256':harness.sha(path),'n':40,'intended_n':40,'export_sha256':harness.sha(export),
   'before_export_sha256':harness.sha(before),'algorithm_freeze_sha256':harness.sha(freeze),'created_at':time.time(),'development_only':True})
 harness.OUT=OUT;harness.evaluate('development40')
 snapshot=RUN/'algorithm_source/final';snapshot.mkdir(parents=True,exist_ok=True)
 for p in paths:
  target=snapshot/p.relative_to(ROOT);target.parent.mkdir(parents=True,exist_ok=True)
  if not target.exists():shutil.copy2(p,target)
 shutil.copy2(algorithm.MODEL_PATH,snapshot/'selector_model_FULL.json')
 final={**candidate,'status':'FROZEN','frozen_at':time.strftime('%Y-%m-%dT%H:%M:%S%z'),'selection':'same development outputs with two API stages; unnecessary verifier and multi-plan joint loop removed',
  'export_path':str(export),'export_sha256':harness.sha(export),'before_export_path':str(before),'before_export_sha256':harness.sha(before),
  'material_path':str(RUN/'coverage/frozen_development40_materials.jsonl'),'material_sha256':harness.sha(RUN/'coverage/frozen_development40_materials.jsonl'),
  'cohort_manifest_path':str(OUT/'manifest.json'),'cohort_manifest_sha256':harness.sha(OUT/'manifest.json'),
  'final_development_prediction_sha256':harness.sha(path),'postfreeze_independent_retuning_forbidden':True,
  'predict_entry':'experiments.dccer_security_a_conference_research.coverage_final.predict(question, trace, client, model=None)',
  'cached_response_entry':'coverage_final.predict_from_responses(question, trace, baseline, query_response, source_response, model=None)',
  'material_entry':'coverage_final.material_export(question, trace, selected_plan, qid_metadata)',
  'known_limitations':['source extractor semantic reliability limited','typed and independent-verifier ablations showed no selected-plan changes on development40','only +2 strict materials beyond catalog-only on stratified development40','not yet independent or natural end-to-end benefit']}
 harness.dump(RUN/'final_algorithm_freeze.json',final);print('FINAL_FROZEN',export)
if __name__=='__main__':run()
