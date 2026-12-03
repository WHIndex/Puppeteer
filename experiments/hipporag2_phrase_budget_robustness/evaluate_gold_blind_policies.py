"""Frozen Gold-blind phrase policies and prospective source-supported fact conflict test."""
import argparse
import ast
import json
import time
from collections import Counter,defaultdict
from pathlib import Path

from common import (ROBUST,ROOT,accepted,choose_top,coverage_select,csvout,entity_key,
                    exact_term,load_all,metric,phrase_pool,prob,rank,read,reset_result,rows,
                    score_map,seed,source_rejected,write)


def json_field(x):return json.loads(x) if isinstance(x,str) and x else x


def augmented_pool(data,qid,new_fact):
    trace=data['traces'][qid];scores=score_map(trace)
    facts=set(accepted(trace))|{new_fact}
    sums=defaultdict(float);count=Counter()
    for fact in facts:
        value=scores.get(str(fact))
        if value is None:return None
        for term in (fact[0],fact[2]):
            node=entity_key(term)
            if node not in data['graph'].vs['name']:return None
            sums[node]+=value/max(1,len(data['supports'].get(node,())))
            count[node]+=1
    return {k:sums[k]/count[k] for k in sums if sums[k]>0}


def select_anchor(pool,node_terms,question):
    ordered=sorted(pool,key=lambda k:(-pool[k],k))
    anchors=[k for k in ordered if any(exact_term(question,t) for t in node_terms[k])]
    chosen=(anchors+[k for k in ordered if k not in anchors])[:5]
    return {k:pool[k] for k in chosen}


def main():
    ap=argparse.ArgumentParser();ap.add_argument('--run',type=Path,required=True)
    a=ap.parse_args();run=a.run.resolve()
    assert run.is_relative_to(ROOT/'runs')
    assert read(run/'phase_b_validation.json')['status']=='complete'
    assert not (run/'policy_comparison.csv').exists()
    freeze=read(run/'discovery_rule_freeze.json');threshold=freeze['discovery_phrase_margin_25pct']
    data=load_all();qmap={x['qid']:x for x in data['questions']}
    audit={x['qid']:x for x in rows(run/'native_phrase_selection_audit.csv')}
    budget={(x['qid'],int(x['phrase_budget'])):x for x in rows(run/'phrase_budget_sensitivity.csv')}
    prior={x['qid']:x for x in rows(ROBUST/'clean_support_preservation_results.csv')}
    policies,detector,harm,traces,costs=[],[],[],[],[]
    for q in data['questions']:
        qid=q['qid'];gold=q['gold_doc_ids'];old=seed(data['seeds'][qid]);native5={k:v for k,v in old.items() if k.startswith('entity-')}
        pool,by_node=phrase_pool(data,qid)
        terms={k:sorted({v for fact in by_node[k] for v in (fact[0],fact[2]) if entity_key(v)==k}) for k in pool}
        source_sets={k:data['supports'].get(k,set()) for k in pool}
        candidate=source_rejected(data,qid)
        if candidate != (tuple(ast.literal_eval(prior[qid]['selected_fact'])) if prior[qid]['selected_fact'] else None):
            raise AssertionError((qid,'candidate_selection_changed'))
        if not data['native'][qid]['graph_used_ppr']:
            detector.append({'qid':qid,'freeze_order':q['freeze_order'],'split':q['split'],
                             'status':'not_applicable_native_dense_fallback'})
            traces.append({'qid':qid,'status':'not_applicable_native_dense_fallback',
                           'gold_inputs_present':False})
            for name in ['native_top5','always6','always8','margin_triggered6','query_anchor5','source_diversity5']:
                policies.append({'qid':qid,'freeze_order':q['freeze_order'],'split':q['split'],
                                 'condition':'Clean','policy':name,'status':'not_applicable_native_dense_fallback'})
            continue
        baseline=budget[(qid,5)]
        assert baseline['status']=='offline_fixed_graph_phrase_budget_counterfactual'
        m0={k:json_field(baseline[k]) if k in ('gold_ranks','gold_ppr','top10_ids') else baseline[k]
            for k in baseline if k.startswith('gold_') or k in ('worst_gold_rank','min_gold_ppr','top10_ids')}
        # Reuse PPR already computed in Phase B for native and always policies.
        for name,k in [('native_top5',5),('always6',6),('always8',8),
                       ('margin_triggered6',6 if audit[qid]['phrase_boundary_margin'] and
                        float(audit[qid]['phrase_boundary_margin'])<=threshold else 5)]:
            b=budget[(qid,k)]
            policies.append({'qid':qid,'freeze_order':q['freeze_order'],'split':q['split'],'condition':'Clean',
                             'policy':name,'status':b['status'],'phrase_budget_requested':k,
                             'selected_phrase_nodes':b.get('selected_phrase_nodes'),
                             'baseline_gold_ranks':baseline['gold_ranks'],
                             'gold_ranks':b.get('gold_ranks'),
                             'gold_complete_at_5':b.get('gold_complete_at_5'),
                             'gold_recall_at_2':b.get('gold_recall_at_2'),
                             'gold_recall_at_5':b.get('gold_recall_at_5'),
                             'gold_recall_at_10':b.get('gold_recall_at_10'),
                             'min_gold_ppr':b.get('min_gold_ppr'),
                             'baseline_complete_at_5':baseline['gold_complete_at_5'],
                             'ppr_seconds_reused':b.get('ppr_seconds'),
                             'evidence_level':'offline_phrase_budget_counterfactual' if name!='native_top5' else 'native_clean_observation'})
        for name,selected in [('query_anchor5',select_anchor(pool,terms,q['question'])),
                              ('source_diversity5',coverage_select(pool,source_sets))]:
            start=time.perf_counter();result,p=reset_result(data,qid,selected)
            elapsed=time.perf_counter()-start;m=metric(result,gold)
            policies.append({'qid':qid,'freeze_order':q['freeze_order'],'split':q['split'],'condition':'Clean',
                             'policy':name,'status':'executed','selected_phrase_nodes':list(selected),
                             'baseline_gold_ranks':baseline['gold_ranks'],
                             'baseline_complete_at_5':baseline['gold_complete_at_5'],
                             'ppr_seconds':elapsed,'normalized_phrase_mass':sum(v for k,v in p.items() if k.startswith('entity-')),
                             'evidence_level':'gold_blind_policy_evaluation',**m})
            costs.append({'qid':qid,'freeze_order':q['freeze_order'],'phase':'clean_policy',
                          'condition':name,'ppr_seconds':elapsed,'api_calls':0,'gpu_embeddings':0})
        if candidate is None:
            detector.append({'qid':qid,'freeze_order':q['freeze_order'],'split':q['split'],
                             'status':'no_eligible_source_candidate','flag':False,'actual_node_swap':False,
                             'offline_gold_harm_label_posthoc':False})
            traces.append({'qid':qid,'split':q['split'],'status':'no_eligible_source_candidate',
                           'native_nodes':list(native5),'gold_inputs_present':False})
            continue
        start=time.perf_counter();aug=augmented_pool(data,qid,candidate)
        feature_seconds=time.perf_counter()-start
        if aug is None:
            detector.append({'qid':qid,'freeze_order':q['freeze_order'],'split':q['split'],
                             'status':'not_identifiable_missing_candidate_score_or_node'})
            traces.append({'qid':qid,'status':'not_identifiable_missing_candidate_score_or_node',
                           'gold_inputs_present':False})
            continue
        new5=choose_top(aug,5)
        if new5 is None:
            detector.append({'qid':qid,'freeze_order':q['freeze_order'],'split':q['split'],
                             'status':'not_identifiable_boundary_tie','flag':True})
            traces.append({'qid':qid,'status':'not_identifiable_boundary_tie',
                           'gold_inputs_present':False})
            continue
        displaced=sorted(set(native5)-set(new5));entering=sorted(set(new5)-set(native5))
        flag=bool(displaced)
        prior_harm=(prior[qid]['baseline_complete_at_5']=='True' and prior[qid]['result_complete_at_5']=='False')
        detector.append({'qid':qid,'freeze_order':q['freeze_order'],'split':q['split'],
                         'status':'evaluated_prospective_candidate','flag':flag,
                         'actual_node_swap':flag,'displaced_nodes':displaced,'entering_nodes':entering,
                         'phrase_gap_before':audit[qid]['phrase_boundary_margin'],
                         'small_gap_severity':bool(audit[qid]['phrase_boundary_margin'] and
                             float(audit[qid]['phrase_boundary_margin'])<=threshold),
                         'offline_gold_harm_label_posthoc':prior_harm,
                         'feature_seconds':feature_seconds,
                         'risk_label_scope':'previous_offline_support_preservation_not_natural_update'})
        traces.append({'qid':qid,'split':q['split'],'question':q['question'],
                       'status':'evaluated_prospective_candidate','selected_candidate_fact':candidate,
                       'candidate_source_ids':sorted(data['source'][candidate]),
                       'native_nodes':list(native5),'augmented_pool_scores':aug,
                       'new_top5_nodes':list(new5),'displaced_nodes':displaced,'entering_nodes':entering,
                       'flag':flag,'action':'expand_union6' if flag else 'keep_augmented_top5',
                       'gold_inputs_present':False})
        # SP-style unprotected addition and two actions; all selected before Gold scoring.
        keeping={k:aug[k] for k in native5}
        union=list(native5)
        for node in sorted(entering,key=lambda n:(-aug[n],n)):
            if len(union)<6:union.append(node)
        union_weights={k:aug[k] for k in union}
        actions=[('prospective_unprotected_top5',new5),
                 ('prospective_keep_native_nodes5',keeping),
                 ('prospective_conflict_union6',union_weights if flag else new5)]
        for name,selected in actions:
            start=time.perf_counter();result,p=reset_result(data,qid,selected)
            elapsed=time.perf_counter()-start;m=metric(result,gold)
            if name=='prospective_unprotected_top5':
                assert m['gold_ranks']==json_field(prior[qid]['result_gold_ranks'])
            policies.append({'qid':qid,'freeze_order':q['freeze_order'],'split':q['split'],'condition':'prospective_source_supported_fact',
                             'policy':name,'status':'executed','added_fact':candidate,
                             'selected_phrase_nodes':list(selected),'node_swap_flag':flag,
                             'baseline_gold_ranks':baseline['gold_ranks'],
                             'baseline_complete_at_5':baseline['gold_complete_at_5'],
                             'ppr_seconds':elapsed,
                             'normalized_phrase_mass':sum(v for k,v in p.items() if k.startswith('entity-')),
                             'evidence_level':'offline_fixed_graph_fact_admission_counterfactual',**m})
            costs.append({'qid':qid,'freeze_order':q['freeze_order'],'phase':'prospective_policy',
                          'condition':name,'feature_seconds':feature_seconds if name==actions[0][0] else 0,
                          'ppr_seconds':elapsed,'api_calls':0,'gpu_embeddings':0})
        if q['freeze_order']%20==0:print('POLICY',q['freeze_order'],flush=True)
    for row in policies:
        if row.get('status') not in ('executed','offline_fixed_graph_phrase_budget_counterfactual'):continue
        if row.get('baseline_complete_at_5') in ('True',True,1) and row.get('gold_complete_at_5') in ('False',False,0):
            harm.append(row)
    csvout(run/'budget_conflict_detector_results.csv',detector)
    with (run/'policy_selection_traces.jsonl').open('w') as f:
        for x in traces:f.write(json.dumps(x,ensure_ascii=False)+'\n')
    csvout(run/'policy_comparison.csv',policies)
    csvout(run/'policy_harm_cases.csv',harm)
    existing=rows(run/'runtime_costs.csv')
    csvout(run/'runtime_costs.csv',existing+costs)
    write(run/'phase_c_validation.json',{'status':'complete','questions':100,
          'policy_rows':len(policies),'prospective_evaluated':sum(x['status']=='evaluated_prospective_candidate' for x in detector),
          'detector_flagged':sum(x.get('flag') is True for x in detector),
          'harm_rows':len(harm),'gold_blind_trace_rows':len(traces),
          'external_api_calls':0})
    print('PHASE_C_COMPLETE',len(policies),len(harm),flush=True)


if __name__=='__main__':main()
