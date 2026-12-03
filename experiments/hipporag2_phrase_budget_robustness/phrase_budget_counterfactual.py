"""Native-weight fixed-graph Phrase budget replay and Passage-K crossing."""
import argparse
import json
import time
from pathlib import Path

from common import (ROOT,choose_top,csvout,load_all,metric,phrase_pool,prob,rank,read,
                    reset_result,seed,truth,validated_reset,write)


def main():
    ap=argparse.ArgumentParser();ap.add_argument('--run',type=Path,required=True)
    a=ap.parse_args();run=a.run.resolve()
    assert run.is_relative_to(ROOT/'runs')
    assert read(run/'phase_a_validation.json')['status']=='complete'
    assert read(run/'discovery_rule_freeze.json')['frozen_after_phase_a_before_budget_ppr']
    assert not (run/'phrase_budget_sensitivity.csv').exists()
    data=load_all()
    budgets=read(run/'experiment_protocol.json')['phrase_budgets']
    passage_budgets=read(run/'experiment_protocol.json')['passage_budgets']
    phrase_rows,passage_rows,grid,costs=[],[],[],[]
    exact=0
    for q in data['questions']:
        qid=q['qid'];gold=q['gold_doc_ids'];raw=seed(data['seeds'][qid])
        pool,_=phrase_pool(data,qid)
        native5={k:v for k,v in raw.items() if k.startswith('entity-')}
        if not data['native'][qid]['graph_used_ppr']:
            for k in budgets:
                phrase_rows.append({'qid':qid,'freeze_order':q['freeze_order'],'split':q['split'],
                    'phrase_budget':k,'status':'not_applicable_native_dense_fallback'})
                for pk in passage_budgets:
                    grid.append({'qid':qid,'freeze_order':q['freeze_order'],'split':q['split'],
                         'phrase_budget':k,'passage_budget':pk,'status':'not_applicable_native_dense_fallback'})
            for pk in passage_budgets:
                passage_rows.append({'qid':qid,'freeze_order':q['freeze_order'],'split':q['split'],
                         'passage_budget':pk,'status':'native_dense_fallback_not_ppr'})
            continue
        baseline=None
        for k in budgets:
            start=time.perf_counter()
            chosen=choose_top(pool,k,native5 if k==5 else None)
            selection_seconds=time.perf_counter()-start
            if chosen is None:
                phrase_rows.append({'qid':qid,'freeze_order':q['freeze_order'],'split':q['split'],
                    'phrase_budget':k,'status':'not_identifiable_boundary_tie'})
                for pk in passage_budgets:
                    grid.append({'qid':qid,'freeze_order':q['freeze_order'],'split':q['split'],
                         'phrase_budget':k,'passage_budget':pk,'status':'not_identifiable_boundary_tie'})
                continue
            start=time.perf_counter()
            result,p=reset_result(data,qid,chosen)
            ppr_seconds=time.perf_counter()-start
            m=metric(result,gold)
            if k==5:
                assert result['top10_ids']==data['native'][qid]['graph_top10_ids']
                baseline=m;exact+=1
            row={'qid':qid,'freeze_order':q['freeze_order'],'split':q['split'],
                 'phrase_budget':k,'status':'offline_fixed_graph_phrase_budget_counterfactual',
                 'selected_phrase_nodes':list(chosen),'selected_phrase_raw_scores':chosen,
                 'selected_count':len(chosen),'candidate_count':len(pool),
                 'new_phrase_nodes_vs_native5':sorted(set(chosen)-set(native5)),
                 'lost_phrase_nodes_vs_native5':sorted(set(native5)-set(chosen)),
                 'raw_phrase_mass':sum(chosen.values()),
                 'normalized_phrase_mass':sum(v for node,v in p.items() if node.startswith('entity-')),
                 'normalized_passage_mass':sum(v for node,v in p.items() if node.startswith('chunk-')),
                 'normalized_reset_sum':sum(p.values()),
                 'selection_seconds':selection_seconds,'ppr_seconds':ppr_seconds,
                 'dense_gold_ranks_fixed':data['native'][qid]['dense_gold_ranks'],
                 'evidence_level':'offline_phrase_budget_counterfactual',**m}
            if baseline is not None:
                row['baseline_complete_at_5']=baseline['gold_complete_at_5']
                row['delta_min_gold_ppr']=m['min_gold_ppr']-baseline['min_gold_ppr']
                row['delta_worst_gold_rank']=m['worst_gold_rank']-baseline['worst_gold_rank']
            phrase_rows.append(row)
            costs.append({'qid':qid,'freeze_order':q['freeze_order'],'phase':'phrase_budget_ppr',
                          'condition':f'Top-{k}','selection_seconds':selection_seconds,
                          'ppr_seconds':ppr_seconds,'api_calls':0,'gpu_embeddings':0})
            for pk in passage_budgets:
                t=truth(result,gold,pk)
                gr={'qid':qid,'freeze_order':q['freeze_order'],'split':q['split'],
                    'phrase_budget':k,'passage_budget':pk,'status':'executed',
                    'gold_recall':t['gold_recall'],'gold_complete':t['gold_complete'],
                    'worst_gold_rank':m['worst_gold_rank'],
                    'phrase_changes_require_ppr':True,'passage_k_only_postranking':True,
                    'evidence_level':'offline_phrase_budget_counterfactual' if k!=5 else 'native_clean_observation'}
                grid.append(gr)
                if k==5:
                    passage_rows.append({**gr,'evidence_level':'offline_passage_budget_counterfactual' if pk!=5 else 'native_clean_observation'})
        if q['freeze_order']%20==0:print('BUDGET',q['freeze_order'],flush=True)
    assert exact==99 and len(grid)==100*len(budgets)*len(passage_budgets)
    csvout(run/'phrase_budget_sensitivity.csv',phrase_rows)
    csvout(run/'passage_budget_sensitivity.csv',passage_rows)
    csvout(run/'phrase_passage_budget_grid.csv',grid)
    csvout(run/'runtime_costs.csv',costs)
    write(run/'phase_b_validation.json',{'status':'complete','native_exact_ppr_replays':exact,
         'phrase_conditions':len(phrase_rows),'grid_rows':len(grid),
         'legal_reset_rows':sum(x.get('normalized_reset_sum') is not None for x in phrase_rows),
         'external_api_calls':0})
    print('PHASE_B_COMPLETE',len(phrase_rows),len(grid),flush=True)


if __name__=='__main__':main()
