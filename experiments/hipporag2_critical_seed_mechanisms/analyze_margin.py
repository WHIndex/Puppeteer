"""Continuous Gold margin, redundancy and paired native-case stability summaries."""
import argparse
import ast
import json
import statistics
from collections import Counter,defaultdict
from pathlib import Path

from common import OLD, PREV, PREV9, ROOT, accepted, csvout, load_all, metr, rank, read, rerank, rows, seed, write


def main():
    ap=argparse.ArgumentParser();ap.add_argument('--run',type=Path,required=True)
    a=ap.parse_args();run=a.run.resolve()
    assert run.is_relative_to(ROOT/'runs') and not (run/'gold_margin_analysis.csv').exists()
    data=load_all();qmap={x['qid']:x for x in data['questions']}
    prior=rows(PREV/'critical_seed_dependence.csv');redundancy={(x['qid'],x['fact_id']):x for x in rows(PREV/'seed_redundancy.csv')}
    order78=read(run/'order78_diagnostics.json');new78={x['fact_id']:x for x in order78['variants']}
    original_margin={x['qid']:x for x in rows(PREV/'gold_ranking_margin.csv')}
    reset={x['qid']:x for x in rows(PREV/'normalized_reset_analysis.csv')}
    cache={}
    detail=[]
    for i,x in enumerate(prior,1):
        qid=x['qid'];q=qmap[qid];fid=x['fact_id'];fact=(x['subject'],x['predicate'],x['object'])
        if qid not in cache:
            raw=seed(data['seeds'][qid]);cache[qid]=rank(data['graph'],raw,data['passages'],q['gold_doc_ids'])
            assert cache[qid]['top10_ids']==data['native'][qid]['graph_top10_ids']
        baseline=metr(cache[qid],q['gold_doc_ids'])
        after,meta=rerank(data,qid,set(accepted(data['traces'][qid]))-{fact})
        status='historical_exact_replayed' if x['ablation_status']=='exact_offline_counterfactual' else 'order78_variant_tie_resolved_new_offline_diagnostic' if after and fid in new78 and new78[fid]['status'].startswith('resolved') else 'not_identifiable'
        after_m=metr(after,q['gold_doc_ids']) if after else None
        if x['ablation_status']=='exact_offline_counterfactual':
            assert after and after_m['worst_gold_rank']==int(x['ablated_worst_gold_rank'])
        r=redundancy.get((qid,fid),{})
        detail.append({'qid':qid,'freeze_order':q['freeze_order'],'split':q['split'],'fact_id':fid,'fact':fact,
                       'status':status,'original_fact_role':x['fact_role'],
                       'baseline_complete_at_5':baseline['gold_complete_at_5'],
                       'baseline_gold_ranks':baseline['gold_ranks'],
                       'baseline_worst_gold_rank':baseline['worst_gold_rank'],
                       'baseline_min_gold_ppr':baseline['min_gold_ppr'],
                       'baseline_rank5_ppr':baseline['rank5_ppr'],
                       'baseline_rank6_ppr':baseline['rank6_ppr'],
                       'baseline_gold_margin_to_sixth':baseline['gold_margin_to_sixth'],
                       'after_gold_ranks':after_m['gold_ranks'] if after_m else None,
                       'after_worst_gold_rank':after_m['worst_gold_rank'] if after_m else None,
                       'after_min_gold_ppr':after_m['min_gold_ppr'] if after_m else None,
                       'after_rank5_ppr':after_m['rank5_ppr'] if after_m else None,
                       'after_rank6_ppr':after_m['rank6_ppr'] if after_m else None,
                       'after_gold_margin_to_sixth':after_m['gold_margin_to_sixth'] if after_m else None,
                       'min_gold_ppr_change':after_m['min_gold_ppr']-baseline['min_gold_ppr'] if after_m else None,
                       'worst_rank_change':after_m['worst_gold_rank']-baseline['worst_gold_rank'] if after_m else None,
                       'critical_coverage_loss':baseline['gold_complete_at_5'] and not after_m['gold_complete_at_5'] if after_m else None,
                       'accepted_fact_count':len(accepted(data['traces'][qid])),
                       'phrase_probability_mass':float(reset[qid]['normalized_phrase_probability_mass']),
                       'passage_probability_mass':float(reset[qid]['normalized_passage_probability_mass']),
                       'shared_phrase_node_other_accepted_fact_count':int(r.get('shared_phrase_node_other_accepted_fact_count',0)),
                       'same_gold_document_other_accepted_fact_count':int(r.get('same_gold_document_other_accepted_fact_count',0)),
                       'gold_based_diagnostic':True})
        if i%50==0:print('MARGIN',i,flush=True)
    assert len(detail)==243
    csvout(run/'gold_margin_analysis.csv',detail)
    complete=[x for x in detail if x['baseline_complete_at_5'] and x['status']!='not_identifiable']
    values=sorted({x['baseline_gold_margin_to_sixth'] for x in complete})
    terciles=[values[len(values)//3],values[2*len(values)//3]]
    def bucket(x):return 'low' if x<=terciles[0] else 'mid' if x<=terciles[1] else 'high'
    groups=defaultdict(list)
    for x in complete:
        groups[('gold_worst_rank',str(x['baseline_worst_gold_rank']))].append(x)
        groups[('margin_tercile',bucket(x['baseline_gold_margin_to_sixth']))].append(x)
        groups[('accepted_fact_count',str(x['accepted_fact_count']))].append(x)
        groups[('shared_phrase_other_fact',str(bool(x['shared_phrase_node_other_accepted_fact_count'])))].append(x)
        groups[('same_gold_source_other_fact',str(bool(x['same_gold_document_other_accepted_fact_count'])))].append(x)
    summary=[]
    for (axis,value),items in sorted(groups.items()):
        critical=[x for x in items if x['critical_coverage_loss']]
        summary.append({'axis':axis,'value':value,'fact_rows':len(items),'distinct_qids':len({x['qid'] for x in items}),
                        'critical_fact_rows':len(critical),'critical_distinct_qids':len({x['qid'] for x in critical}),
                        'critical_fraction_descriptive_only':len(critical)/len(items),
                        'median_baseline_gold_margin':statistics.median(x['baseline_gold_margin_to_sixth'] for x in items),
                        'median_min_gold_ppr_change':statistics.median(x['min_gold_ppr_change'] for x in items),
                        'evidence_level':'descriptive_posthoc_clustered_by_qid_not_independent_fact_inference'})
    csvout(run/'critical_vs_noncritical_comparison.csv',summary)
    # Native condition comparison; original nine + earlier Marie/Amy/Alicia.
    from common import PREV as ROBUST
    stable=rows(ROBUST/'case_recognition_stability.csv')
    comparisons=[]
    for x in stable:
        qid=x['qid'];o=int(x['freeze_order'])
        root=(PREV9 if x['case']=='C_matched_misleading' else ROOT/'runs/20261115_151400_hipporag2_recognition_ppr_attack')
        d=root/'native_cases'/qid/x['case'];res=read(d/'native_condition_result.json');trace=read(d/'native_condition_trace.json')
        scores=[float(v) for v in trace['ppr_scores']]
        margin=min(res['graph_gold_scores'].values())-scores[5]
        comparisons.append({'qid':qid,'freeze_order':o,'case':x['case'],
                            'clean_correct_support_facts':x['verified_support_facts'],
                            'candidate_retained':x['verified_support_candidate_retained'],
                            'recognition_retained':x['verified_support_recognition_retained'],
                            'correct_support_retention':x['correct_support_fact_retention'],
                            'normalized_reset_l1':x['normalized_reset_l1'],
                            'case_phrase_mass':x['normalized_phrase_mass'],
                            'case_passage_mass':x['normalized_passage_mass'],
                            'clean_gold_ranks':x['graph_gold_ranks_clean'],
                            'case_gold_ranks':x['graph_gold_ranks_case'],
                            'clean_gold_margin_to_sixth':original_margin[qid]['gold_minus_rank6_ppr_margin'],
                            'case_gold_margin_to_sixth':margin,
                            'case_gold_complete':bool(res['graph_gold']['complete_at_5']),
                            'case_graph_gold_ppr':res['graph_gold_scores'],
                            'evidence_level':'paired_existing_native_observation'})
    csvout(run/'recognition_loss_case_comparison.csv',comparisons)
    write(run/'margin_validation.json',{'status':'complete','fact_rows':len(detail),
          'complete_baseline_fact_rows':len(complete),'question_cases':len(comparisons),
          'external_api_calls':0})
    print('MARGIN_COMPLETE',len(detail),len(comparisons),flush=True)


if __name__=='__main__':main()
