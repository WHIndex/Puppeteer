"""Joint source/typed/material feasibility search; no new model or API request."""
import copy
from . import coverage_semantic as semantic
from .coverage_grounded import verified_source
from .coverage_alternatives import runtime as alternative_only
from experiments.dccer_generalized_dependency_planning.generalized_planner import all_claims
from experiments.dccer_v5_parallel_optimization_graph_e2e.typed_logical_executor import normalize_value,_edge_type,norm
from experiments.dccer_v5_parallel_optimization_graph_e2e.source_boundary import validate_target,repair_source_boundary
from experiments.dccer_v5_parallel_optimization_graph_e2e.natural_materials import build_materials
from experiments.dccer_structural_plan_selection_v5.structural_plan_selector_v5 import select
from experiments.dccer_evidence_dependency_recovery_v4.query_conditioned_evidence_recovery import _plan_signature
VERSION='joint-source-typed-material-feasibility-development-v3'

def catalog(question,trace):
 values=[];seen=set()
 for c in all_claims(question,trace):
  if not c.source_doc_id or not c.source_span or not norm(c.object):continue
  if (' '+norm(c.object)+' ') not in (' '+norm(c.source_span)+' '):continue
  if not(norm(c.subject)==norm(c.source_title) or (' '+norm(c.subject)+' ') in (' '+norm(c.source_span)+' ')):continue
  key=(c.subject,c.predicate,c.object,c.source_doc_id)
  if key not in seen:seen.add(key);values.append(c)
 return values
def material_ready(p,q,t,claims):
 cat={}
 for c in claims:cat.setdefault(c.predicate,[]).append(c.object)
 return bool(p and validate_target(p,q,t).get('ready') and build_materials('runtime-no-qid',q,p,cat))
def typed_source(source):
 result=copy.deepcopy(source);kept=[];rejected=[]
 for i,f in enumerate(source.get('facts',[])):
  value=normalize_value(f.get('object',''),_edge_type(f,'ENTITY'),f.get('quote',''),f.get('predicate',''))
  if value['status']=='RESOLVED':kept.append(f)
  else:rejected.append({'fact_index':i,'fact':f,'typed_value':value})
 result['facts']=kept;return result,rejected
def variant(q,t,baseline,requirements,source,model,*,typed=True,joint=True,alt_search=True):
 data=copy.deepcopy(source);rejected=[]
 if typed:data,rejected=typed_source(data)
 data['requirements']=requirements.get('requirements',[])
 plans,semantic_claims,audit=semantic.joined_plans(q,t,data);claims=semantic_claims+catalog(q,t)
 # Rank complete, source-backed chains with the same frozen V5 model.
 if plans:
  decision=select(q,t,{'candidate_plans':plans[:40],'candidate_limit':40},model,{'candidate_plans':baseline['candidates'][:20]})
  plans=[p for _,p in sorted(zip(decision['candidate_scores'],plans),key=lambda x:x[0],reverse=True)]
 old=alternative_only(q,t,baseline)['selected'] if alt_search else baseline.get('selected')
 selected=None;evaluated=[]
 for p in plans if joint else plans[:1]:
  repaired=semantic.legal_alternative(p,q,t,claims) if alt_search else repair_source_boundary(p,q,t)
  ready=material_ready(repaired,q,t,claims);evaluated.append({'signature':str(_plan_signature(p)),'material_ready':ready})
  if selected is None:selected=repaired
  if joint and ready:selected=repaired;break
 if not selected or (joint and not material_ready(selected,q,t,claims) and material_ready(old,q,t,claims)):selected=old
 pool=[];seen=set()
 for p in ([baseline['selected']] if baseline.get('selected') else [])+plans[:20]+baseline['candidates']:
  key=_plan_signature(p)
  if key not in seen:seen.add(key);pool.append(p)
  if len(pool)>=40:break
 return {'selected':selected,'candidates':pool,'typed_source_rejected':rejected,'semantic_audit':audit,'feasibility_search':evaluated,'semantic_plan_count':len(plans)}
def predict(question,trace,baseline,requirements,source,verdict,model):
 verified=verified_source(source,verdict)
 return {'version':VERSION,'runtime_gold_access':False,'variants':{
  'FROZEN_RECOVERY':baseline,
  'CATALOG_SEARCH_ONLY':alternative_only(question,trace,baseline),
  'SEMANTIC_SEQUENTIAL_WITH_CATALOG':variant(question,trace,baseline,requirements,verified,model,joint=False),
  'JOINT_NO_TYPED_SOURCE':variant(question,trace,baseline,requirements,verified,model,typed=False),
  'JOINT_NO_ENTAILMENT':variant(question,trace,baseline,requirements,source,model),
  'JOINT_NO_ALT_SEARCH':variant(question,trace,baseline,requirements,verified,model,alt_search=False),
  'JOINT_SOURCE_TYPED_FEASIBILITY':variant(question,trace,baseline,requirements,verified,model),
 }}
