"""Observable-source dependency recovery, isolated from all frozen planners.

No QID, benchmark answers or supporting-fact labels are accepted. Candidate
budgets are fixed at 40. Existing source spans are retained for every repair.
"""
from __future__ import annotations
import copy,re
from dataclasses import asdict
from experiments.dccer_v5_parallel_optimization_graph_e2e.source_boundary import resolve_boundary,repair_source_boundary
from experiments.dccer_v5_parallel_optimization_graph_e2e.typed_logical_executor import _edge_type
from experiments.dccer_v5_parallel_optimization_graph_e2e.structural_refinement import refine
from experiments.dccer_evidence_dependency_recovery_v4.query_conditioned_evidence_recovery import _plan_signature
from experiments.dccer_structural_plan_selection_v5.structural_plan_selector_v5 import select
from experiments.dccer_generalized_dependency_planning.generalized_planner import _clean_conclusion

VERSION='graph-source-edge-recovery-v0.1-20261128'

def normalized_plan(plan,question,trace):
    fixed=copy.deepcopy(plan);changes=[]
    for bi,branch in enumerate(fixed.get('branches',[])):
        for ei,edge in enumerate(branch.get('edges',[])):
            raw=edge['object'];kind=_edge_type(edge,fixed['operation'].get('output_type','ENTITY'))
            value=resolve_boundary(raw,kind,edge.get('original_span',''),edge['predicate'],trace)
            if value['status']=='RESOLVED' and value['value']!=raw:
                edge['object']=value['value'];edge['recovery_raw_object']=raw;edge['recovery_method']=value['boundary_rule']
                changes.append({'branch':bi,'edge':ei,'before':raw,'after':value['value'],'method':value['boundary_rule'],
                    'predicate':edge['predicate'],'direction':edge.get('direction','SUBJECT_TO_OBJECT'),
                    'document_id':edge.get('document_id'),'source_span':edge.get('original_span')})
        if branch.get('edges'):branch['output']=branch['edges'][-1]['object']
    fixed['observable_clean_conclusion']=_clean_conclusion(fixed['operation'],fixed['branches'])
    fixed['recovery_changes']=changes;fixed['recovery_version']=VERSION
    return fixed

def boundary_variants(row,model):
    q,t=row['question'],row['trace'];old=row['augmented']['candidate_plans'][:40]
    pool=[normalized_plan(p,q,t) for p in old]
    baseline=row['decisions']['STRUCTURE_ONLY'].get('selected')
    old_index=next((i for i,p in enumerate(old) if baseline and _plan_signature(p)==_plan_signature(baseline)),None)
    keep=pool[old_index] if old_index is not None else None
    v2={**row['v2'],'candidate_plans':[normalized_plan(p,q,t) for p in row['v2'].get('candidate_plans',[])[:20]]}
    planner={**row['augmented'],'candidate_plans':pool,'candidate_limit':40,'candidate_count':len(pool)}
    decision=select(q,t,planner,model,v2);decision=refine(q,t,planner,decision,policy='ALL_CONTRACTS')
    return {'EDGE_BOUNDARY_KEEP_SELECTION':{'candidates':pool,'selected':repair_source_boundary(keep,q,t)},
            'EDGE_BOUNDARY_RERANK':{'candidates':pool,'selected':repair_source_boundary(decision.get('selected'),q,t)}}
