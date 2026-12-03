"""Replay Clean PPR and audit native Phrase Top-5 and Passage Top-5 boundaries."""
import argparse
import ast
import json
import statistics
from collections import Counter
from pathlib import Path

from common import (MECH,ROBUST,ROOT,accepted,csvout,entity_key,exact_term,load_all,
                    metric,phrase_pool,prob,rank,read,rows,score_map,seed,source_rejected,write)


def percentile(values,q):
    v=sorted(values)
    if not v:return None
    p=(len(v)-1)*q;lo=int(p);hi=min(len(v)-1,lo+1)
    return v[lo]+(v[hi]-v[lo])*(p-lo)


def main():
    ap=argparse.ArgumentParser();ap.add_argument('--run',type=Path,required=True)
    a=ap.parse_args();run=a.run.resolve()
    assert run.is_relative_to(ROOT/'runs') and read(run/'experiment_protocol.json')['status']=='offline_scope_frozen_before_new_outcomes'
    assert not (run/'discovery_rule_freeze.json').exists()
    data=load_all();names=data['graph'].vs['name'];lookup={n:i for i,n in enumerate(names)}
    prior_critical={x['qid'] for x in rows(ROBUST/'critical_seed_dependence.csv') if x['critical_seed_coverage_impact']=='True'}
    prior_pairs=rows(MECH/'joint_seed_ablation.csv')
    joint_loss={x['qid'] for x in prior_pairs if json.loads(x['baseline'])['gold_complete_at_5'] and not json.loads(x['joint'])['gold_complete_at_5']}
    native_rows,boundary,ties,passage_rows=[],[],[],[]
    replay=0
    for q in data['questions']:
        qid=q['qid'];trace=data['traces'][qid];raw=seed(data['seeds'][qid])
        selected={k:v for k,v in raw.items() if k.startswith('entity-')}
        pool,by_node=phrase_pool(data,qid)
        ordered=sorted(pool,key=lambda k:(-pool[k],k))
        fifth=pool[ordered[4]] if len(ordered)>=5 else None
        sixth=pool[ordered[5]] if len(ordered)>=6 else None
        gap=fifth-sixth if sixth is not None else None
        relative=gap/max(abs(fifth),1e-12) if gap is not None else None
        exact=bool(gap is not None and gap==0)
        near=bool(gap is not None and (abs(gap)<=1e-7 or relative<=1e-4))
        native_set=set(selected)
        sorted_top5=set(ordered[:5])
        if len(pool)>=5:
            assert native_set==sorted_top5 or exact,(qid,'unexpected_native_phrase_selection')
        else:
            assert native_set==set(pool)
        source_sets={k:sorted(data['supports'].get(k,set())) for k in pool}
        node_terms={k:sorted({term for fact in by_node[k] for term in (fact[0],fact[2]) if entity_key(term)==k}) for k in pool}
        anchor={k:any(exact_term(q['question'],term) for term in node_terms[k]) for k in pool}
        source_overlap=0.0
        for i,k in enumerate(selected):
            for l in list(selected)[i+1:]:
                a,b=set(source_sets[k]),set(source_sets[l])
                source_overlap=max(source_overlap,len(a&b)/len(a|b) if a|b else 0)
        common={'qid':qid,'freeze_order':q['freeze_order'],'split':q['split'],'question':q['question'],
                'graph_used_ppr':data['native'][qid]['graph_used_ppr'],
                'candidate_fact_count':len(trace['candidates']),'accepted_fact_count':len(accepted(trace)),
                'phrase_candidate_count':len(pool),'native_selected_count':len(selected),
                'native_top5_nodes':list(selected),'native_top5_raw_scores':selected,
                'all_phrase_raw_scores':pool,'node_terms':node_terms,
                'node_facts':{k:by_node[k] for k in pool},'node_source_ids':source_sets,
                'node_degree':{k:data['graph'].degree(lookup[k]) for k in pool},
                'query_anchor_by_node':anchor,'selected_source_max_jaccard':source_overlap,
                'phrase_score_5':fifth,'phrase_score_6':sixth,'phrase_boundary_margin':gap,
                'phrase_relative_gap':relative,'exact_boundary_tie':exact,'near_boundary_tie':near,
                'prospective_rejected_source_fact':source_rejected(data,qid),
                'critical_single_fact_qid_label_posthoc':qid in prior_critical,
                'joint_fact_loss_qid_label_posthoc':qid in joint_loss}
        native_rows.append(common)
        boundary.append({k:common[k] for k in ['qid','freeze_order','split','phrase_candidate_count','native_selected_count',
                        'native_top5_nodes','phrase_score_5','phrase_score_6','phrase_boundary_margin',
                        'phrase_relative_gap','exact_boundary_tie','near_boundary_tie',
                        'critical_single_fact_qid_label_posthoc','joint_fact_loss_qid_label_posthoc']})
        if exact or near:
            ties.append({'qid':qid,'freeze_order':q['freeze_order'],'exact':exact,'near':near,
                         'top5_native_observed':list(selected),'candidate_order_lexicographic':ordered,
                         'fifth_sixth':(fifth,sixth),'boundary_nodes':[k for k in ordered if fifth is not None and abs(pool[k]-fifth)<=1e-12],
                         'native_set_iteration_order_saved':False,
                         'diagnostic_lexicographic_not_native_when_tied':True})
        if data['native'][qid]['graph_used_ppr']:
            result=rank(data['graph'],raw,data['passages'],q['gold_doc_ids'])
            assert result['top10_ids']==data['native'][qid]['graph_top10_ids']
            assert [result['gold_ranks'][g] for g in q['gold_doc_ids']]==data['native'][qid]['graph_gold_ranks']
            replay+=1
            m=metric(result,q['gold_doc_ids'])
            passage_rows.append({'qid':qid,'freeze_order':q['freeze_order'],'split':q['split'],
                                 'status':'native_clean_exact_ppr_replay',
                                 'gold_doc_ids':q['gold_doc_ids'],'min_complete_k':m['worst_gold_rank'],
                                 **m})
        else:
            passage_rows.append({'qid':qid,'freeze_order':q['freeze_order'],'split':q['split'],
                                 'status':'native_dense_fallback_no_ppr',
                                 'gold_doc_ids':q['gold_doc_ids'],'min_complete_k':max(data['native'][qid]['graph_gold_ranks']),
                                 'gold_ranks':data['native'][qid]['graph_gold_ranks'],
                                 'gold_margin_to_sixth':None,'rank5_ppr':None,'rank6_ppr':None})
        if q['freeze_order']%20==0:print('BOUNDARY',q['freeze_order'],flush=True)
    assert replay==99
    csvout(run/'native_phrase_selection_audit.csv',native_rows)
    csvout(run/'phrase_top5_boundary.csv',boundary)
    csvout(run/'phrase_tie_diagnostics.csv',ties)
    csvout(run/'passage_gold_margin.csv',passage_rows)
    # Gold margin is used solely for retrospective two-axis description, never rules.
    phrase_disc=[x['phrase_boundary_margin'] for x in boundary if x['split']=='discovery' and x['phrase_boundary_margin'] is not None]
    passage_disc=[x['gold_margin_to_sixth'] for x in passage_rows if x['split']=='discovery' and x.get('gold_complete_at_5') and x['gold_margin_to_sixth'] is not None]
    phrase_med=statistics.median(phrase_disc) if phrase_disc else None
    passage_med=statistics.median(passage_disc) if passage_disc else None
    interaction=[]
    pmap={x['qid']:x for x in passage_rows}
    for x in boundary:
        p=pmap[x['qid']]
        if x['phrase_boundary_margin'] is None or p['gold_margin_to_sixth'] is None:
            stratum='not_applicable_no_sixth_phrase_or_native_ppr'
        else:
            stratum=('small_phrase' if x['phrase_boundary_margin']<=phrase_med else 'large_phrase')+'__'+('small_passage' if p['gold_margin_to_sixth']<=passage_med else 'large_passage')
        interaction.append({'qid':x['qid'],'freeze_order':x['freeze_order'],'split':x['split'],
                            'stratum':stratum,'phrase_margin':x['phrase_boundary_margin'],
                            'passage_gold_margin':p['gold_margin_to_sixth'],
                            'gold_complete_at_5':p.get('gold_complete_at_5'),
                            'critical_single_fact_qid_label_posthoc':x['critical_single_fact_qid_label_posthoc'],
                            'joint_fact_loss_qid_label_posthoc':x['joint_fact_loss_qid_label_posthoc'],
                            'stratum_rule':'Discovery medians for retrospective description only'})
    csvout(run/'dual_budget_interaction.csv',interaction)
    threshold=percentile([v for v in phrase_disc if v>=0],0.25)
    freeze={'frozen_after_phase_a_before_budget_ppr':True,'discovery_phrase_margin_25pct':threshold,
            'discovery_phrase_margin_median_for_descriptive_strata':phrase_med,
            'policy_uses_gold':False,
            'margin_triggered_expansion':'allow native Top-6 if sixth exists and phrase gap <= discovery 25th percentile',
            'conflict_detection':'flag any prospective source-supported candidate causing native Top-5 set replacement; no Gold labels',
            'query_anchor_selection':'exact query phrase anchors first then native score, fixed Top-5',
            'source_diversity_selection':'score/(1+0.5*max source Jaccard), fixed Top-5',
            'protection_on_conflict':'keep native Top-5 or union native Top-5 and new node up to 6; both evaluated',
            'threshold_source_qids':'Discovery only, no outcome or Gold used',
            'confirmation_40_status':'retrospective_reuse_not_independent_confirmation'}
    write(run/'discovery_rule_freeze.json',freeze)
    write(run/'gold_blind_feature_manifest.json',{
        'allowed':['question_text','candidate_facts','recognition_accepted','phrase_scores','phrase_boundary_margin',
                   'phrase_candidate_count','source_doc_ids','phrase_node_degree','query_anchor','prospective_node_swap'],
        'forbidden_online':['gold_doc_ids','answer','gold_supporting_facts','gold_ppr','gold_margin',
                            'critical_fact_label','post_intervention_gold_result'],
        'extra_ppr_required_for_detector':False,
        'candidate_phrase_reconstruction_cost':'CPU phrase aggregation only; measured in policy rows',
        'feature_source':'current query and Clean index trace, prior to any PPR policy outcome'})
    write(run/'phase_a_validation.json',{'status':'complete','questions':100,'native_exact_ppr_replays':replay,
          'native_dense_fallback':1,'exact_boundary_ties':sum(x['exact_boundary_tie'] for x in boundary),
          'near_boundary_ties':sum(x['near_boundary_tie'] for x in boundary),
          'threshold_frozen_before_budget_outcomes':True,'external_api_calls':0})
    print('PHASE_A_COMPLETE',replay,threshold,flush=True)


if __name__=='__main__':main()
