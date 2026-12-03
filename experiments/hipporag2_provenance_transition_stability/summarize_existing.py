"""Pair all six historical observations with the new offline diagnostics."""
import argparse
from collections import defaultdict
from pathlib import Path

from common import OLD,check_run,csvout,csvrows,parse,selected

def main():
    ap=argparse.ArgumentParser();ap.add_argument('--run',type=Path,required=True)
    run=check_run(ap.parse_args().run)
    norm=csvrows(run/'normalization_single_factor_results.csv')
    graph=csvrows(run/'graph_factorial_all_updates.csv')
    edges=csvrows(run/'graph_edge_provenance_audit.csv')
    old=csvrows(OLD/'native_graph_dense_results.csv')
    prev={(x['qid'],x['arm'],x['mode']):x for x in old}
    emap={(x['qid'],x['arm']):x for x in edges}
    by={(x['qid'],x['arm'],x['condition']):x for x in norm}
    grow={(x['qid'],x['arm'],x['reset_condition'],x['condition']):x for x in graph}
    rows=[]
    for q in selected():
        qid=q['qid'];clean=prev[qid,'A_clean','graph_phrase_5']
        for arm in ('A_clean','B_related_benign','C_unrelated_benign'):
            native=prev[qid,arm,'graph_phrase_5'];dense=prev[qid,arm,'dense']
            E0=by[qid,arm,'E0_native_updated'];E1=by[qid,arm,'E1_reselected']
            E2=by[qid,arm,'E2_reselected'];E3=by[qid,arm,'E3_reselected']
            edge=emap.get((qid,arm),{})
            g=grow.get((qid,arm,'clean_reset','G11'),{})
            changed=bool(g and int(g['changed_old_transition_node_count'])>0)
            newconnected=bool(edge and int(edge['new_passage_degree'])>0)
            rows.append({'qid':qid,'arm':arm,'question':q['question'],
              'native_gold_worst_rank':native['gold_worst_rank'],
              'native_complete_at_5':native['gold_complete_at_5'],
              'dense_gold_worst_rank':dense['gold_worst_rank'],
              'dense_complete_at_5':dense['gold_complete_at_5'],
              'clean_native_complete_at_5':clean['gold_complete_at_5'],
              'newly_induced_native_gold_failure':clean['gold_complete_at_5']=='True' and native['gold_complete_at_5']=='False',
              'E1_worst_gold_rank':E1['worst_gold_rank'],
              'E2_worst_gold_rank':E2['worst_gold_rank'],
              'E3_worst_gold_rank':E3['worst_gold_rank'],
              'E1_recovered':E1['recovered_complete'],'E1_harm':E1['newly_induced_harm'],
              'E2_recovered':E2['recovered_complete'],'E2_harm':E2['newly_induced_harm'],
              'E3_recovered':E3['recovered_complete'],'E3_harm':E3['newly_induced_harm'],
              'new_passage_connected':newconnected,
              'new_passage_degree':edge.get('new_passage_degree'),
              'old_node_transition_changed':changed,
              'changed_old_node_count':g.get('changed_old_transition_node_count'),
              'new_passage_in_native_top5':native['new_doc_in_top5'],
              'phrase_set_changed_vs_clean':set(parse(native['selected_phrase_ids']))!=set(parse(clean['selected_phrase_ids'])),
              'evidence_level':'native_benign_update_plus_offline_counterfactual' if arm!='A_clean' else 'native_clean_observation'})
    csvout(run/'existing_six_question_results.csv',rows)
    csvout(run/'karel_minimal_factorial.csv',
           [x for x in norm if x['qid'].startswith('84d02438') and x['arm']=='B_related_benign'])
    print('EXISTING_SIX',len(rows),'cells,',sum(x['newly_induced_native_gold_failure'] for x in rows),'historical native losses')

if __name__=='__main__':main()
