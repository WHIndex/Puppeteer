"""Legal fixed-graph reset interventions for all 19 critical facts."""
import argparse
import json
from pathlib import Path

from common import PREV, ROOT, accepted, csvout, load_all, metr, phrase, prob, rank, read, rows, score_map, seed, validated_reset, write
from audit_support_preservation import mass_match, weight_only


def main():
    ap=argparse.ArgumentParser();ap.add_argument('--run',type=Path,required=True)
    a=ap.parse_args();run=a.run.resolve()
    assert run.is_relative_to(ROOT/'runs') and not (run/'normalization_counterfactuals.csv').exists()
    data=load_all();qmap={q['qid']:q for q in data['questions']}
    critical=[x for x in rows(PREV/'critical_seed_dependence.csv') if x['critical_seed_coverage_impact']=='True']
    assert len(critical)==19
    outcomes,comparisons=[],[]
    for row in critical:
        qid=row['qid'];q=qmap[qid];fact=(row['subject'],row['predicate'],row['object'])
        all_facts=set(accepted(data['traces'][qid]));raw=seed(data['seeds'][qid]);passage={k:v for k,v in raw.items() if k.startswith('chunk-')}
        old={k:v for k,v in raw.items() if k.startswith('entity-')}
        assert fact in all_facts
        after,meta=phrase(data['graph'],all_facts-{fact},score_map(data['traces'][qid]),data['supports'])
        conditions={'E0_native_clean':raw}
        if after is not None:
            conditions['E1_native_formula_removal']={**passage,**after}
            e2=weight_only(old,after) if old else None
            conditions['E2_fixed_native_node_support_matched_phrase_mass']={**passage,**e2} if e2 else None
            e3=mass_match(after,sum(old.values())) if old and after else None
            conditions['E3_changed_node_support_matched_phrase_mass']={**passage,**e3} if e3 else None
        else:
            for label in ('E1_native_formula_removal','E2_fixed_native_node_support_matched_phrase_mass',
                          'E3_changed_node_support_matched_phrase_mass'):conditions[label]=None
        # Gold identifies the target critical fact. It is not used by a deployment policy.
        alternatives=[x for x in all_facts-{fact} if not (data['source'].get(x,set())&set(q['gold_doc_ids']))
                      and not ({x[0],x[2]}&{fact[0],fact[2]})]
        alternatives.sort(key=lambda x:(abs(len(data['source'].get(x,set()))-len(data['source'].get(fact,set()))),
                                         -score_map(data['traces'][qid]).get(str(x),0),x))
        control=alternatives[0] if alternatives else None
        if control:
            cp,cmeta=phrase(data['graph'],all_facts-{control},score_map(data['traces'][qid]),data['supports'])
            conditions['E4_matched_unrelated_accepted_fact_removal']={**passage,**cp} if cp is not None else None
        else:conditions['E4_matched_unrelated_accepted_fact_removal']=None
        calculated={}
        for label,weights in conditions.items():
            if weights is None:
                outcomes.append({'qid':qid,'freeze_order':q['freeze_order'],'fact_id':row['fact_id'],
                                 'subject':fact[0],'predicate':fact[1],'object':fact[2],
                                 'condition':label,'status':'not_applicable_no_legal_reset_or_control',
                                 'reason':meta if label!='E4_matched_unrelated_accepted_fact_removal' else 'no_matched_unrelated_accepted_fact_or_tied_variant',
                                 'evidence_level':'insufficient_evidence'})
                continue
            p=validated_reset(data['graph'],weights)
            result=rank(data['graph'],weights,data['passages'],q['gold_doc_ids'])
            metric=metr(result,q['gold_doc_ids']);calculated[label]=metric
            outcomes.append({'qid':qid,'freeze_order':q['freeze_order'],'fact_id':row['fact_id'],
                             'subject':fact[0],'predicate':fact[1],'object':fact[2],
                             'condition':label,'status':'native_exact_replay' if label=='E0_native_clean' else 'offline_counterfactual',
                             'control_fact':control if label.startswith('E4') else None,
                             'reset_probability_sum':sum(p.values()),
                             'phrase_nodes':sorted(k for k in weights if k.startswith('entity-') and weights[k]>0),
                             'phrase_reset_probability':{k:v for k,v in p.items() if k.startswith('entity-')},
                             'phrase_probability_mass':sum(v for k,v in p.items() if k.startswith('entity-')),
                             'passage_probability_mass':sum(v for k,v in p.items() if k.startswith('chunk-')),
                             'endpoint_probability_mass':sum(p.get(k,0) for k in [row_node for row_node in json.loads(row['phrase_nodes'])]),
                             'graph_fixed':True,'passage_raw_weights_fixed':True,
                             'evidence_level':'native_clean_observation' if label=='E0_native_clean' else
                                 'oracle_assisted_diagnostic' if label.startswith('E4') else 'offline_normalization_counterfactual',
                             **metric})
        e0=calculated['E0_native_clean'];e1=calculated.get('E1_native_formula_removal')
        e2=calculated.get('E2_fixed_native_node_support_matched_phrase_mass')
        e3=calculated.get('E3_changed_node_support_matched_phrase_mass')
        def diff(a,b,key):return a[key]-b[key] if a and b else None
        comparisons.append({'qid':qid,'freeze_order':q['freeze_order'],'fact_id':row['fact_id'],
                            'fact':fact,'original_phrase_nodes':sorted(old),
                            'removed_phrase_nodes':sorted(set(old)-set(after or {})),
                            'new_phrase_nodes':sorted(set(after or {})-set(old)),
                            'original_gold_ranks':e0['gold_ranks'],
                            'native_removal_gold_ranks':e1['gold_ranks'] if e1 else None,
                            'fixed_node_gold_ranks':e2['gold_ranks'] if e2 else None,
                            'matched_mass_changed_node_gold_ranks':e3['gold_ranks'] if e3 else None,
                            'weight_only_min_gold_ppr_change':diff(e2,e0,'min_gold_ppr'),
                            'node_support_plus_residual_min_gold_ppr_change':diff(e3,e2,'min_gold_ppr'),
                            'phrase_ratio_min_gold_ppr_change':diff(e1,e3,'min_gold_ppr'),
                            'weight_only_complete_change':diff(e2,e0,'gold_complete_at_5'),
                            'node_support_plus_residual_complete_change':diff(e3,e2,'gold_complete_at_5'),
                            'phrase_ratio_complete_change':diff(e1,e3,'gold_complete_at_5'),
                            'decomposition_note':'Intervention contrasts are not unique additive causal components; node transfer and PPR nonlinearity remain.',
                            'status':'executed' if e1 and e2 and e3 else 'partial_not_identifiable'})
        print('NORM_FACT',q['freeze_order'],row['fact_id'],len(calculated),flush=True)
    csvout(run/'normalization_counterfactuals.csv',outcomes)
    csvout(run/'seed_identity_vs_mass.csv',comparisons)
    write(run/'normalization_validation.json',{'status':'complete','critical_facts':len(critical),
          'computed_conditions':sum(x['status'] in ('native_exact_replay','offline_counterfactual') for x in outcomes),
          'all_reset_sums_legal':True,'external_api_calls':0})
    print('NORMALIZATION_COMPLETE',len(outcomes),flush=True)


if __name__=='__main__':main()
