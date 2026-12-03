"""Final minimal coverage module selected solely on disclosed development data.

Query-only requirements -> observed-source extraction -> literal/typed exact
joining -> frozen V5 ranking -> source-observed alternative search. Two API
requests at most. No independent verifier or multi-plan feasibility loop.
"""
from __future__ import annotations
import json,copy
from pathlib import Path
from . import coverage_grounded as prompts
from .coverage_joint import variant,catalog
from .coverage_alternatives import runtime as alternative_only
from experiments.dccer_v5_parallel_optimization_graph_e2e.source_boundary import validate_target
from experiments.dccer_v5_parallel_optimization_graph_e2e.natural_materials import build_materials
VERSION='query-source-typed-join-catalog-final-v1-20261128'
ROOT=Path(__file__).resolve().parents[2]
MODEL_PATH=ROOT/'runs/20261128_104117_dccer_structural_plan_selection_v5/selector_model_FULL.json'

def load_model():return json.loads(MODEL_PATH.read_text())
def baseline(question,trace,model=None):
 """Frozen recovery chain, including all supported original branch types."""
 from experiments.dccer_generalized_dependency_planning.generalized_planner import plan_candidates
 from experiments.dccer_evidence_dependency_recovery_v4.query_conditioned_evidence_recovery import recover_candidate_plans,merge_v2_v4_candidates
 from experiments.dccer_structural_plan_selection_v5.run_v5 import predict_row
 from experiments.dccer_v5_parallel_optimization_graph_e2e.integrated_version import improve
 from experiments.dccer_v5_parallel_optimization_graph_e2e.source_version import add_source
 from experiments.dccer_graph_mechanism_and_recovery.recovery_core import recovery_variants
 model=model or load_model();v2=plan_candidates(question,trace,20);v4=recover_candidate_plans(question,trace,80)
 row=predict_row({'qid':'runtime-metadata-only','question':question,'trace':trace,'v2':v2,'v4raw':v4,
  'union':merge_v2_v4_candidates(v2,v4),'context':'FROZEN_OBSERVED_NATURAL_RETRIEVAL'}, {'FULL':model})
 row=add_source(improve(row));return recovery_variants(row,model,ablations=False)['NO_EXPLICIT_ALIAS']
def predict_from_responses(question,trace,base,query_response,source_response=None,model=None):
 model=model or load_model();requirements=prompts.query_contract(query_response,question)
 if not requirements['requirements'] or source_response is None:
  result=alternative_only(question,trace,base);status='NO_NEW_SEMANTIC_REQUIREMENT_FROZEN_BASELINE_CATALOG_FALLBACK'
 else:
  source=json.loads(source_response) if isinstance(source_response,str) else source_response
  result=variant(question,trace,base,requirements,source,model,typed=True,joint=False,alt_search=True);status='COMPLETED'
 assert len(result['candidates'])<=40
 return {'version':VERSION,'status':status,'selected_plan':result['selected'],'candidate_plans':result['candidates'],
  'diagnostics':{k:v for k,v in result.items() if k not in {'selected','candidates'}},'runtime_gold_access':False,'independent_verifier_used':False,'joint_feasibility_loop_used':False}
def predict(question,trace,client,model=None):
 """Client handles metadata QID/ledger; QID is never an algorithm argument."""
 model=model or load_model();base=baseline(question,trace,model);receipts=[]
 client.stage='coverage_final_query_requirements';client.condition='QUERY_REQUIREMENTS'
 raw,meta,cached=client.infer(prompts.query_messages(question),model='gpt-4o-mini',temperature=0,max_completion_tokens=2048,response_format={'type':'json_object'})
 if meta.get('model_actual')!='gpt-4o-mini-2024-07-18':raise ValueError('MODEL_VERSION_MISMATCH')
 receipts.append({'stage':'query_requirements','request':copy.deepcopy(client.last),'metadata':meta,'cache_hit':cached})
 req=prompts.query_contract(raw,question);source=None
 if req['requirements']:
  client.stage='coverage_final_source_discovery';client.condition='SOURCE_DISCOVERY'
  source,meta,cached=client.infer(prompts.source_messages(question,trace,req),model='gpt-4o-mini',temperature=0,max_completion_tokens=8192,response_format={'type':'json_object'})
  if meta.get('model_actual')!='gpt-4o-mini-2024-07-18':raise ValueError('MODEL_VERSION_MISMATCH')
  receipts.append({'stage':'source_discovery','request':copy.deepcopy(client.last),'metadata':meta,'cache_hit':cached})
 result=predict_from_responses(question,trace,base,raw,source,model);result.update(baseline=base,receipts=receipts)
 return result
def material_export(question,trace,plan,qid_metadata='runtime-metadata-only'):
 values={}
 for c in catalog(question,trace):values.setdefault(c.predicate,[]).append(c.object)
 target=validate_target(plan,question,trace);materials=build_materials(qid_metadata,question,plan,values)
 return {'target':target.get('value','') if target.get('ready') else '', 'target_ready':bool(target.get('ready')),
  'material_ready':bool(materials),'materials':materials,'observable_catalog':values,
  'eligibility_status':'MATERIAL_READY' if materials else 'TARGET_UNDEFINED' if not target.get('ready') else 'MATERIAL_UNDEFINED'}
