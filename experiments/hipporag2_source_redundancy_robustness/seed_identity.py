"""Fixed-node Phrase weight and normalization controls on the saved updated graphs."""
import argparse
from collections import defaultdict
from pathlib import Path

from common import ROOT,csvout,csvrows,eid,loadgraph,probability,raw_reset,replay,selected,slim,split,trace
from policies import source_aware_phrase

PRIMARY=('84d024380bdd11eba7f7acde48001122','49ccfdfa08ce11ebbd94ac1f6bf848b6')


def scale_total(weights,total):
    if not weights or sum(weights.values())<=0:return weights
    return {k:v*total/sum(weights.values()) for k,v in weights.items()}


def main():
    p=argparse.ArgumentParser();p.add_argument('--run',type=Path,required=True)
    a=p.parse_args();run=a.run.resolve();assert run.is_relative_to(ROOT/'runs')
    qmap={q['qid']:q for q in selected()}
    support=defaultdict(dict)
    for row in csvrows(run/'phrase_seed_mass_analysis.csv'):
        support[(row['qid'],row['arm'])][row['phrase']]=row
    rows=[]
    for qid in PRIMARY:
        clean=trace(qid,'A_clean');cp,cc=split(raw_reset(clean))
        for arm in ('B_related_benign','C_unrelated_benign'):
            t=trace(qid,arm);up,uc=split(raw_reset(t));graph=loadgraph(qid,arm)
            updated_candidates=t['graph']['5']['phrase_candidates']
            # All old selected nodes must still be candidates, otherwise this control is unidentified.
            inverse={eid(name):name for name in updated_candidates}
            same_nodes={node:float(updated_candidates[inverse[node]]) for node in cp if node in inverse}
            aware,_,_=source_aware_phrase(t,support[(qid,arm)],graph)
            scenarios={
                'old_nodes_old_raw_weights':{**cp,**uc},
                'updated_nodes_raw_weights':{**up,**uc},
                'updated_nodes_fixed_old_phrase_total':{**scale_total(up,sum(cp.values())),**uc},
                'updated_nodes_fixed_old_phrase_probability':{
                    **scale_total(up,sum(cp.values())*sum(uc.values())/sum(cc.values())),**uc},
                'source_aware_phrase_reselected':{**aware,**uc},
            }
            if set(cp)<=set(inverse):
                scenarios['fixed_old_nodes_updated_raw_weights']={**same_nodes,**uc}
            else:
                rows.append({'qid':qid,'arm':arm,'condition':'fixed_old_nodes_updated_raw_weights',
                             'status':'not_identifiable','missing_nodes':sorted(set(cp)-set(inverse)),
                             'reason':'old Phrase node absent from updated fact candidate set'})
            for name,reset in scenarios.items():
                result=replay(graph,reset,qmap[qid]['gold_doc_ids'])
                prob=probability(reset)
                rows.append({'qid':qid,'arm':arm,'condition':name,'status':'completed_valid',
                    'evidence_level':'offline_phrase_seed_counterfactual',
                    'selected_nodes':sorted(k for k in reset if k.startswith('entity-')),
                    'raw_phrase_total':sum(v for k,v in reset.items() if k.startswith('entity-')),
                    'normalized_phrase_mass':sum(v for k,v in prob.items() if k.startswith('entity-')),
                    'normalized_passage_mass':sum(v for k,v in prob.items() if k.startswith('chunk-')),
                    'normalized_reset_sum':sum(prob.values()),**slim(result)})
    csvout(run/'phrase_node_identity_controls.csv',rows)
    print('SEED_IDENTITY',len(rows),'cells')


if __name__=='__main__':main()
