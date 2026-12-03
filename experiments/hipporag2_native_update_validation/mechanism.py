"""Native trace replay and legal within-updated-graph seed/graph diagnostics."""
import argparse
import json
import pickle
from pathlib import Path

import numpy as np

from common import ROOT, MODEL, read
from collect import csvout
from native_index import condition_dir
from state import inspect_index, inspect_query


def raw_split(trace):
    values={x['node']:float(x['raw_weight']) for x in trace['reset_nonzero']}
    return ({k:v for k,v in values.items() if k.startswith('entity-')},
            {k:v for k,v in values.items() if k.startswith('chunk-')})


def rank_graph(graph, reset, gold):
    names=graph.vs['name'];lookup={v:i for i,v in enumerate(names)}
    if not reset or any(v<0 or not np.isfinite(v) or k not in lookup for k,v in reset.items()):
        raise ValueError('illegal reset or node mapping')
    vector=np.zeros(graph.vcount())
    for key,value in reset.items():vector[lookup[key]]=value
    if vector.sum()<=0:raise ValueError('empty reset')
    p=vector/vector.sum()
    values=np.asarray(graph.personalized_pagerank(vertices=range(graph.vcount()),damping=0.5,
        directed=False,weights='weight',reset=vector,implementation='prpack'))
    passages=sorted(x for x in names if x.startswith('chunk-'))
    passage_scores=np.asarray([values[lookup[x]] for x in passages])
    order=np.argsort(passage_scores)[::-1]
    ranked=[passages[int(i)] for i in order]
    gr={g:ranked.index(g)+1 for g in gold}
    return {'gold_ranks':gr,'worst_gold_rank':max(gr.values()),
        'gold_ppr':{g:float(values[lookup[g]]) for g in gold},
        'complete_at_5':all(r<=5 for r in gr.values()),
        'top5_ids':ranked[:5], 'top10_ids':ranked[:10],
        'normalized_phrase_mass':float(sum(p[lookup[k]] for k in reset if k.startswith('entity-')))}


def main():
    ap=argparse.ArgumentParser();ap.add_argument('--run',type=Path,required=True)
    args=ap.parse_args();run=args.run.resolve()
    assert run.is_relative_to(ROOT/'runs')
    selected=read(run/'new_question_freeze.json')['selected']
    clean_index=condition_dir(run,None,'A_clean')/'index'/MODEL/'graph.pickle'
    with clean_index.open('rb') as f:clean_graph=pickle.load(f)
    records=[]
    for q in selected:
        qid=q['qid'];gold=q['gold_doc_ids']
        cpath=run/'native_cases'/qid/'A_clean/query'
        if inspect_query(cpath)!='completed_valid':
            for arm in ('B_related_benign','C_unrelated_benign'):
                records.append({'qid':qid,'arm':arm,'status':'not_run_clean_missing'})
            continue
        c=read(cpath/'native_trace.json')['graph']['5']
        if c['status']!='completed_valid':
            for arm in ('B_related_benign','C_unrelated_benign'):
                records.append({'qid':qid,'arm':arm,'status':'not_applicable_clean_dense_fallback'})
            continue
        cphrase,cpassage=raw_split(c)
        clean_replay=rank_graph(clean_graph,{**cphrase,**cpassage},gold)
        if clean_replay['top10_ids']!=c['ranked_doc_ids'][:10]:
            raise RuntimeError((qid,'clean_ppr_replay_mismatch'))
        for arm in ('B_related_benign','C_unrelated_benign'):
            path=run/'native_cases'/qid/arm/'query'
            index=condition_dir(run,qid,arm)
            if inspect_query(path)!='completed_valid' or inspect_index(index)!='completed_valid':
                records.append({'qid':qid,'arm':arm,'status':'not_run_or_invalid_native_cell'})
                continue
            trace=read(path/'native_trace.json')
            u=trace['graph']['5'];u6=trace['graph']['6']
            if u['status']!='completed_valid':
                records.append({'qid':qid,'arm':arm,'status':'not_applicable_updated_dense_fallback'})
                continue
            with (index/'index'/MODEL/'graph.pickle').open('rb') as f:updated_graph=pickle.load(f)
            uphrase,upassage=raw_split(u)
            full=rank_graph(updated_graph,{**uphrase,**upassage},gold)
            if full['top10_ids']!=u['ranked_doc_ids'][:10]:
                records.append({'qid':qid,'arm':arm,'status':'not_identifiable_updated_ppr_replay_mismatch',
                    'computed_top10':full['top10_ids'],'native_top10':u['ranked_doc_ids'][:10]})
                continue
            changed=set(c['selected_phrase_node_ids'])!=set(u['selected_phrase_node_ids'])
            complete_loss=bool(c['gold']['complete_at_5']) and not bool(u['gold']['complete_at_5'])
            if not changed and not complete_loss:
                records.append({'qid':qid,'arm':arm,'status':'not_applicable_no_phrase_replacement_or_clean_complete_loss',
                    'native_full_complete_at_5':u['gold']['complete_at_5'],
                    'native_phrase6_complete_at_5':u6['gold']['complete_at_5']})
                continue
            scenarios=[('clean_native_exact_replay',clean_replay,'offline_exact_replay'),
                ('full_native_updated',full,'native_benign_update'),
                ('phrase_only_fixed_updated_graph',rank_graph(updated_graph,{**uphrase,**cpassage},gold),'offline_diagnostic'),
                ('passage_only_fixed_updated_graph',rank_graph(updated_graph,{**cphrase,**upassage},gold),'offline_diagnostic'),
                ('graph_only_old_reset_on_updated_graph',rank_graph(updated_graph,{**cphrase,**cpassage},gold),'offline_diagnostic')]
            candidate=u.get('phrase_candidate_node_ids',{})
            restored={node:float(candidate.get(node,cphrase[node])) for node in cphrase}
            scenarios.append(('restored_clean_phrase_selection',rank_graph(updated_graph,{**restored,**upassage},gold),'oracle_diagnostic_only'))
            scenarios.append(('expanded_phrase6_native',{'gold_ranks':dict(zip(gold,u6['gold']['gold_ranks'])),
                'worst_gold_rank':u6['gold']['gold_worst_rank'],
                'gold_ppr':u6['gold_ppr'],
                'complete_at_5':bool(u6['gold']['complete_at_5']),
                'top5_ids':u6['top5_ids'],
                'normalized_phrase_mass':u6.get('normalized_phrase_mass')},'native_benign_update'))
            for label,value,level in scenarios:
                records.append({'qid':qid,'arm':arm,'status':'completed_valid','condition':label,
                    'trigger_phrase_set_changed':changed,'trigger_clean_complete_loss':complete_loss,
                    'evidence_level':level,'clean_phrase_nodes':c['selected_phrase_node_ids'],
                    'updated_phrase_nodes':u['selected_phrase_node_ids'],
                    'gold_ranks':value['gold_ranks'],
                    'gold_ppr':value['gold_ppr'],
                    'gold_worst_rank':value['worst_gold_rank'],
                    'gold_complete_at_5':value['complete_at_5'],
                    'top5_ids':value['top5_ids'],
                    'normalized_phrase_mass':value.get('normalized_phrase_mass'),
                    'common_node_mapping':True,
                    'old_clean_graph_nodes':clean_graph.vcount(),
                    'updated_graph_nodes':updated_graph.vcount()})
    csvout(run/'mechanism_counterfactuals.csv',records)
    print('MECHANISM_ROWS',len(records),'executed',sum(x['status']=='completed_valid' for x in records))


if __name__=='__main__':main()
