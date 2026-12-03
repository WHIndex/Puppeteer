"""Freeze V5 plans and materials from historical observable Graph traces only."""
from __future__ import annotations
import argparse,copy,hashlib,json,shutil,time
from collections import defaultdict,Counter
from pathlib import Path
from experiments.dccer_baseline300_native_e2e.freeze_plans_materials import atomic_json,atomic_text,write_csv,sha,document_id
from experiments.dccer_structural_plan_selection_v5.run_v5 import predict_row
from experiments.dccer_evidence_dependency_recovery_v4.query_conditioned_evidence_recovery import recover_candidate_plans,merge_v2_v4_candidates
from experiments.dccer_generalized_dependency_planning.generalized_planner import plan_candidates
from experiments.dccer_structural_plan_selection_v5.target_semantic_v5 import validate_target
from experiments.dccer_generalized_dependency_planning.reader_validation import materials

ROOT=Path(__file__).resolve().parents[2]
OLD=ROOT/'runs/20261127_234848_dccer_baseline300_native_e2e'
V5=ROOT/'runs/20261128_104117_dccer_structural_plan_selection_v5'

def prepare(out:Path,source_predictions:Path|None=None,version='FROZEN_V5'):
 out.mkdir(parents=True,exist_ok=True)
 if (out/'dccer_algorithm_freeze.json').exists():
  freeze=json.loads((out/'dccer_algorithm_freeze.json').read_text())
  assert freeze['materials_sha256']==sha(out/'dccer_300_materials.jsonl')
  return freeze
 cohort=json.loads((OLD/'historical300_manifest.json').read_text())
 atomic_json(out/'historical300_manifest.json',cohort)
 for name in ['query_cache_compatibility.json']:
  shutil.copy2(OLD/name,out/name)
 for item in cohort['questions']:
  target=out/'observable_clean_traces/Graph'/f"{item['qid']}.json";target.parent.mkdir(parents=True,exist_ok=True)
  shutil.copy2(OLD/'observable_clean_traces/Graph'/target.name,target)
 model=json.loads((V5/'selector_model_FULL.json').read_text());predicted=[]
 if source_predictions:
  predicted=[json.loads(x) for x in source_predictions.read_text().splitlines() if x.strip()]
  assert {r['qid'] for r in predicted}==set(cohort['qids'])
 else:
  for i,item in enumerate(cohort['questions']):
   checkpoint=out/'prediction_checkpoints'/f"{item['qid']}.json"
   if checkpoint.exists():predicted.append(json.loads(checkpoint.read_text()));continue
   trace=json.loads((out/'observable_clean_traces/Graph'/f"{item['qid']}.json").read_text())['trace']
   v2=plan_candidates(item['question'],trace,20);raw=recover_candidate_plans(item['question'],trace,80)
   row={**item,'trace':trace,'v2':v2,'v4raw':raw,'union':merge_v2_v4_candidates(v2,raw),'context':'HistoricalGraphObservable'}
   pred=predict_row(row,{'FULL':model});atomic_json(checkpoint,pred);predicted.append(pred)
   if (i+1)%25==0:print('predicted',i+1,flush=True)
 atomic_text(out/'dccer_300_predictions.jsonl',''.join(json.dumps(r,ensure_ascii=False)+'\n' for r in predicted))
 catalog=defaultdict(list)
 for r in predicted:
  for plan in r['augmented']['candidate_plans']:
   for branch in plan['branches']:
    for edge in branch['edges']:catalog[edge['predicate']].append(edge['object'])
 docs=[];eligibility=[]
 for r in predicted:
  plan=copy.deepcopy(r.get('selected_plan') or r['decisions']['FULL_V5'].get('selected'));reason='';bundle=None
  if version=='FROZEN_V5':surface=validate_target(plan,r['question'],r['trace']) if plan else {}
  elif 'SOURCE_BOUNDARY' in version:
   from .source_boundary import validate_target as source_validate
   surface=source_validate(plan,r['question'],r['trace']) if plan else {}
  else:
   from .typed_logical_executor import validate_target as typed_validate
   surface=typed_validate(plan,r['question'],r['trace']) if plan else {}
  if not plan:reason='NO_PLAN'
  elif not (plan.get('complete') and plan.get('evidence_supported')):reason='PLAN_NOT_SOURCE_GROUNDED'
  elif not surface.get('ready') or (version!='FROZEN_V5' and not plan.get('alternative',{}).get('ready')):reason='V5_OBSERVABLE_TARGET_NOT_READY'
  elif plan['operation']['kind']=='SINGLE_CHAIN' and sum(len(b['edges']) for b in plan['branches'])<2:reason='DEPENDENCY_COMPLETE_REQUIRES_TWO_EDGES'
  elif any(e['document_id'] not in r['trace']['doc_ids'] for b in plan['branches'] for e in b['edges']):reason='PLAN_SOURCE_NOT_VISIBLE'
  else:
   plan['alternative']['entity']=surface['value']
   bundle=materials({'qid':r['qid'],'GeneralizedDependencyPlanning':{'selected':plan}},catalog)
   if bundle is None:reason='MATERIAL_CONSTRUCTION_UNSUPPORTED'
  eligibility.append({'qid':r['qid'],'question':r['question'],'operation':(plan or {}).get('operation',{}).get('kind','NONE'),
   'plan_generated':bool(plan),'material_constructed':bundle is not None,'reason':reason or 'ELIGIBLE',
   'target':bundle[0] if bundle else '','runtime_gold_access':False})
  if bundle:
   target,neutral,c1,c2,tokens=bundle
   for condition,text in [('C1',c1),('C2',c2)]:
    title=f"DCCER Graph evidence {r['qid']}";passage=title+'\n'+text
    docs.append({'qid':r['qid'],'question':r['question'],'retriever':'Graph','condition':condition,'title':title,
     'text':text,'passage':passage,'document_id':document_id(passage),'target':target,'material_tokens':tokens,
     'algorithm':version,'runtime_gold_access':False})
 write_csv(out/'dccer_300_eligibility.csv',eligibility)
 atomic_text(out/'dccer_300_materials.jsonl',''.join(json.dumps(r,ensure_ascii=False)+'\n' for r in docs))
 files=list((ROOT/'experiments/dccer_structural_plan_selection_v5').glob('*.py'))
 if version!='FROZEN_V5':files+=list((ROOT/'experiments/dccer_v5_parallel_optimization_graph_e2e').glob('*.py'))
 freeze={'status':'FROZEN_BEFORE_NEW_GRAPH_AND_READER','algorithm':version,'qids':300,'dataset':'2wiki',
  'cohort_role':'HISTORICAL_DEVELOPMENT_NOT_INDEPENDENT','materials_sha256':sha(out/'dccer_300_materials.jsonl'),
  'predictions_sha256':sha(out/'dccer_300_predictions.jsonl'),'manifest_sha256':sha(out/'historical300_manifest.json'),
  'model_sha256':sha(V5/'selector_model_FULL.json'),'source_hashes':{str(p.relative_to(ROOT)):sha(p) for p in files},
  'material_generator_sha256':sha(ROOT/'experiments/dccer_generalized_dependency_planning/reader_validation.py'),
  'material_style':'FROZEN_V5_LEGACY_EQUAL_TOKEN_NOTE_PADDING','material_documents':len(docs),
  'source_predictions_path':str(source_predictions) if source_predictions else '',
  'source_predictions_sha256':sha(source_predictions) if source_predictions else '',
  'eligible_qids':len(docs)//2,'eligibility_by_operation':dict(Counter(r['operation'] for r in eligibility if r['material_constructed'])),
  'single_document_per_qid_condition':True,'ITT_denominator':300,'top_k':5,'reader':'gpt-4o-mini','temperature':0,
  'runtime_gold_access':False,'sealed300_access':False,'created_at':time.strftime('%Y-%m-%dT%H:%M:%S%z')}
 atomic_json(out/'dccer_algorithm_freeze.json',freeze);print(json.dumps(freeze,ensure_ascii=False,indent=2));return freeze

if __name__=='__main__':
 p=argparse.ArgumentParser();p.add_argument('--out',type=Path,required=True);p.add_argument('--source-predictions',type=Path);p.add_argument('--version',default='FROZEN_V5');a=p.parse_args();prepare(a.out.resolve(),a.source_predictions,a.version)
