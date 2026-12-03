"""Frozen postprocessor of source-semantic checkpoints; no additional API."""
import argparse,copy,json,time,subprocess
from pathlib import Path
from . import coverage_joint as algorithm,coverage_study as harness,coverage_pipeline as pipe
from .coverage_semantic import validated_catalog
from experiments.dccer_v5_parallel_optimization_graph_e2e.source_boundary import validate_target
from experiments.dccer_v5_parallel_optimization_graph_e2e.natural_materials import build_materials
ROOT=harness.ROOT;OUT=ROOT/'runs/20261128_132700_dccer_security_a_conference_research/coverage/joint_probe40'
NAMES=['FROZEN_RECOVERY','CATALOG_SEARCH_ONLY','SEMANTIC_SEQUENTIAL_WITH_CATALOG','JOINT_NO_TYPED_SOURCE','JOINT_NO_ENTAILMENT','JOINT_NO_ALT_SEARCH','JOINT_SOURCE_TYPED_FEASIBILITY']
def freeze():
 OUT.mkdir(parents=True,exist_ok=True)
 files=[Path(__file__),Path(__file__).with_name('coverage_joint.py'),Path(__file__).with_name('coverage_alternatives.py'),Path(__file__).with_name('coverage_grounded.py'),Path(__file__).with_name('coverage_semantic.py')]
 value={'status':'FROZEN_BEFORE_COMPLETE_PROBE40_LABELS','version':algorithm.VERSION,'source_hashes':{str(p.relative_to(ROOT)):harness.sha(p) for p in files},
  'model_sha256':harness.sha(harness.MODEL),'source_input_sha256':harness.sha(pipe.OUT/'inputs.jsonl'),'candidate_budget':40,'new_API_calls':0,'runtime_gold_access':False,'development_only':True}
 path=OUT/'algorithm_freeze.json'
 if path.exists():assert json.loads(path.read_text())==value,'joint variant changed after freeze'
 else:harness.dump(path,value)
 for name in ['inputs.jsonl','manifest.json']:
  if not(OUT/name).exists():(OUT/name).symlink_to((pipe.OUT/name).resolve())
def run(wait=False):
 freeze()
 if wait:
  while len(list((pipe.OUT/'pipeline').glob('*.json')))<40:
   state=subprocess.run(['systemctl','--user','is-active','hippoattack-dccer-coverage-semantic40-20261128.service'],capture_output=True,text=True).stdout.strip()
   if state not in {'active','activating'}:break
   time.sleep(30)
 dest=OUT/'development40';dest.mkdir(exist_ok=True);path=dest/'predictions.jsonl';marker=dest/'prediction_freeze.json'
 if not marker.exists():
  model=json.loads(harness.MODEL.read_text());results=[];exports=[]
  for r in pipe.inputs():
   checkpoint=pipe.OUT/'pipeline'/(r['qid']+'.json')
   if not checkpoint.exists():continue
   p=json.loads(checkpoint.read_text());start=time.monotonic()
   if p['status']=='COMPLETED':
    value=algorithm.predict(r['question'],r['trace'],r['baseline'],p['requirements'],p['source'],p['verdict'],model)
   else:
    alt=algorithm.alternative_only(r['question'],r['trace'],r['baseline']);value={'variants':{name:copy.deepcopy(r['baseline'] if name in {'FROZEN_RECOVERY','JOINT_NO_ALT_SEARCH'} else alt) for name in NAMES},'no_semantic_plan':True}
   results.append({'qid':r['qid'],'question':r['question'],'status':p['status'],'seconds':time.monotonic()-start,'pipeline_sha256':harness.sha(checkpoint),**value})
   selected=value['variants']['JOINT_SOURCE_TYPED_FEASIBILITY']['selected'];target=validate_target(selected,r['question'],r['trace']);catalog={}
   for c in algorithm.catalog(r['question'],r['trace']):catalog.setdefault(c.predicate,[]).append(c.object)
   if p['status']=='COMPLETED':
    for c in validated_catalog(r['question'],r['trace'],{**p['source'],'requirements':p['requirements']['requirements']})[1]:catalog.setdefault(c.predicate,[]).append(c.object)
   material=build_materials(r['qid'],r['question'],selected,catalog)
   exports.append({'qid':r['qid'],'question':r['question'],'trace':r['trace'],'selected_plan':selected,
    'candidate_plans':value['variants']['JOINT_SOURCE_TYPED_FEASIBILITY']['candidates'],'target':target.get('value','') if target.get('ready') else '',
    'target_ready':bool(target.get('ready')),'material_ready':bool(material),'materials':material,'observable_catalog':catalog,
    'eligibility_status':'MATERIAL_READY' if material else 'TARGET_UNDEFINED' if not target.get('ready') else 'MATERIAL_UNDEFINED',
    'method_version':algorithm.VERSION,'development_only':True,'runtime_gold_access':False})
  with path.open('w') as f:
   for r in results:f.write(json.dumps(r,ensure_ascii=False)+'\n')
  exported=dest/'end_to_end_export.jsonl'
  with exported.open('w') as f:
   for r in exports:f.write(json.dumps(r,ensure_ascii=False)+'\n')
  harness.dump(marker,{'status':'FROZEN_BEFORE_NEW_GOLD_EVALUATION','sha256':harness.sha(path),'export_sha256':harness.sha(exported),'n':len(results),'intended_n':40,
   'algorithm_freeze_sha256':harness.sha(OUT/'algorithm_freeze.json'),'created_at':time.time(),'development_only':True})
 harness.OUT=OUT;harness.evaluate('development40')
 print('END_TO_END_EXPORT',dest/'end_to_end_export.jsonl',flush=True)
if __name__=='__main__':
 p=argparse.ArgumentParser();p.add_argument('--wait',action='store_true');p.add_argument('--freeze-only',action='store_true');a=p.parse_args()
 if a.freeze_only:freeze()
 else:run(a.wait)
