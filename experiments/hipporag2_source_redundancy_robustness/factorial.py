"""Exact two-seed and graph/reset factorials; all graph edits stay in memory."""
import argparse
from collections import Counter,defaultdict
from pathlib import Path

import numpy as np

from common import (ROOT,OLD,csvout,csvrows,exact,loadgraph,material,probability,raw_reset,read,replay,
                    selected,slim,split,trace,write)
from policies import source_aware_phrase,source_cap_passage

PRIMARY=('84d024380bdd11eba7f7acde48001122','49ccfdfa08ce11ebbd94ac1f6bf848b6')


def evaluate(graph,reset,gold,newid=None):
    v=replay(graph,reset,gold)
    if newid and newid in v['node_lookup']:
        v['new_passage_ppr']=float(v['node_scores'][v['node_lookup'][newid]])
        v['new_passage_rank']=v['ranked_ids'].index(newid)+1 if newid in v['ranked_ids'] else None
    else:v['new_passage_rank']=None
    return v


def old_pair_collapse(clean,updated,remove_passage=None,remove_new_nodes=False):
    """Restore old-old weighted multiedges; retain node IDs and the native updated reset."""
    c_names=clean.vs['name'];u_names=updated.vs['name']
    oldset=set(c_names);lookup={x:i for i,x in enumerate(u_names)}
    c_edges=defaultdict(list);u_edges=defaultdict(list)
    for e in clean.es:
        a,b=e.tuple;pair=(min(c_names[a],c_names[b]),max(c_names[a],c_names[b]))
        c_edges[pair].append(float(e['weight']))
    for e in updated.es:
        a,b=e.tuple;pair=(min(u_names[a],u_names[b]),max(u_names[a],u_names[b]))
        if pair[0] in oldset and pair[1] in oldset:u_edges[pair].append((e.index,float(e['weight'])))
    changed=[pair for pair in c_edges.keys()|u_edges.keys()
             if Counter(c_edges.get(pair,[]))!=Counter(w for _,w in u_edges.get(pair,[]))]
    g=updated.copy();delete_ids=[i for pair in changed for i,_ in u_edges.get(pair,[])]
    if remove_passage:
        if remove_passage not in lookup:raise ValueError('missing new passage')
        delete_ids.extend(g.incident(lookup[remove_passage]))
    if remove_new_nodes:
        for node in set(u_names)-oldset:
            delete_ids.extend(g.incident(lookup[node]))
    delete_ids=sorted(set(delete_ids))
    g.delete_edges(delete_ids)
    add_pairs=[(lookup[pair[0]],lookup[pair[1]],w) for pair in changed for w in c_edges.get(pair,[])]
    if add_pairs:
        g.add_edges([(a,b) for a,b,_ in add_pairs])
        g.es[-len(add_pairs):]['weight']=[w for _,_,w in add_pairs]
    if any(not np.isfinite(w) or w<=0 for w in g.es['weight']):raise ValueError('illegal graph weight')
    return g,{'changed_old_old_pairs':len(changed),'deleted_updated_edges':len(delete_ids),
              'restored_clean_edges':len(add_pairs),'new_nodes_kept_isolated':remove_new_nodes,
              'new_passage_edges_removed':bool(remove_passage)}


def main():
    p=argparse.ArgumentParser();p.add_argument('--run',type=Path,required=True)
    a=p.parse_args();run=a.run.resolve();assert run.is_relative_to(ROOT/'runs')
    qmap={x['qid']:x for x in selected()}
    pmap=defaultdict(dict)
    for row in csvrows(run/'phrase_seed_mass_analysis.csv'):
        pmap[(row['qid'],row['arm'])][row['phrase']]=row
    matrix=[];graph_rows=[];contrib=[];lineage_graph=[]
    gc=loadgraph()
    for qid in PRIMARY:
        gold=qmap[qid]['gold_doc_ids'];tc=trace(qid,'A_clean');rc=raw_reset(tc);cp,cc=split(rc)
        clean_exact=exact(gc,rc,tc,gold)
        for arm in ('B_related_benign','C_unrelated_benign'):
            g=loadgraph(qid,arm);t=trace(qid,arm);ru=raw_reset(t);up,uc=split(ru)
            newid=material(qid,arm)['doc_id'];updated_exact=exact(g,ru,t,gold)
            scenarios={
                'R00_clean_phrase_clean_passage_on_updated_graph':{**cp,**cc},
                'R10_updated_phrase_clean_passage_on_updated_graph':{**up,**cc},
                'R01_clean_phrase_updated_passage_on_updated_graph':{**cp,**uc},
                'R11_updated_phrase_updated_passage_on_updated_graph':{**up,**uc},
            }
            for name,reset in scenarios.items():
                v=evaluate(g,reset,gold,newid)
                if name.startswith('R11') and v['top10_ids']!=updated_exact['top10_ids']:
                    raise ValueError('R11 not native exact')
                pp=probability(reset)
                matrix.append({'qid':qid,'arm':arm,'condition':name,'evidence_level':
                    'exact_ppr_replay' if name.startswith('R11') else 'offline_phrase_passage_seed_counterfactual',
                    'reset_normalized_sum':sum(pp.values()),'phrase_probability_mass':sum(v for k,v in pp.items() if k.startswith('entity-')),
                    'passage_probability_mass':sum(v for k,v in pp.items() if k.startswith('chunk-')),
                    'new_doc_reset_probability':pp.get(newid,0),**slim(v)})
            if arm=='B_related_benign':
                source=material(qid,arm)['source_doc_id']
                pair_native=uc.get(newid,0)+uc.get(source,0)
                cap=max(cc.get(source,0),uc.get(newid,0),uc.get(source,0))
                # Same-source mass cap: proportional reduction, no Gold input.
                controlled=dict(uc)
                if pair_native>cap>0:
                    controlled[newid]=uc[newid]*cap/pair_native
                    controlled[source]=uc[source]*cap/pair_native
                equal=dict(uc);equal[newid]=pair_native/2;equal[source]=pair_native/2
                zero=dict(uc);zero[newid]=0
                seed_scenarios={
                    'native_updated':ru,
                    'source_pair_total_cap':{**up,**controlled},
                    'source_pair_equal_split':{**up,**equal},
                    'new_passage_reset_zero':{**up,**zero},
                }
                for name,reset in seed_scenarios.items():
                    v=evaluate(g,reset,gold,newid);pr=probability(reset)
                    graph_rows.append({'qid':qid,'arm':arm,'condition':name,'evidence_level':
                        'native_benign_update_observation' if name=='native_updated' else 'offline_passage_seed_counterfactual',
                        'source_pair_reset_raw_before':pair_native,
                        'source_pair_reset_raw_after':reset.get(newid,0)+reset.get(source,0),
                        'new_doc_reset_probability':pr.get(newid,0),
                        'original_source_reset_probability':pr.get(source,0),
                        'reset_normalized_sum':sum(pr.values()),**slim(v)})
                # Fixed-updated-graph linear PPR decomposition. The residual is all other passage seeds.
                full_scores=updated_exact['node_scores'];lookup=updated_exact['node_lookup'];pp=probability(ru)
                target_seeds={k:v for k,v in pp.items() if k.startswith('entity-') or k==newid}
                other={k:v for k,v in pp.items() if k not in target_seeds}
                if other:target_seeds['all_other_passage_seeds']=sum(other.values())
                recovered={x:0 for x in gold}
                for seed,mass in target_seeds.items():
                    if seed=='all_other_passage_seeds':
                        vec=np.zeros(g.vcount())
                        for k,v in other.items():vec[lookup[k]]=v
                    else:
                        vec=np.zeros(g.vcount());vec[lookup[seed]]=mass
                    # igraph normalizes reset internally; multiply by this component's mass.
                    component_mass=float(vec.sum());unit=vec/component_mass
                    score=np.asarray(g.personalized_pagerank(vertices=range(g.vcount()),damping=0.5,
                        directed=False,weights='weight',reset=unit,implementation='prpack'))
                    for doc in gold:
                        value=float(component_mass*score[lookup[doc]]);recovered[doc]+=value
                        contrib.append({'qid':qid,'arm':arm,'graph':'fixed_updated',
                            'seed_component':seed,'component_reset_probability':component_mass,
                            'gold_doc_id':doc,'ppr_contribution':value,
                            'full_native_gold_ppr':float(full_scores[lookup[doc]]),
                            'evidence_level':'offline_fixed_graph_linear_decomposition'})
                deviations={x:float(recovered[x]-full_scores[lookup[x]]) for x in gold}
                if any(abs(v)>1e-7 for v in deviations.values()):
                    raise ValueError(f'PPR component decomposition mismatch {qid} {deviations}')
                for item in contrib:
                    if item['qid']==qid and item['arm']==arm:
                        item['max_linearity_residual']=max(abs(v) for v in deviations.values())
                # Graph counterfactuals: clean+updated reset needs isolated new node(s).
                aug=gc.copy();missing=[k for k in ru if k not in set(gc.vs['name'])]
                if missing:aug.add_vertices(len(missing),attributes={'name':missing})
                graph_scenarios=[
                    ('G00_clean_graph_clean_reset',gc,rc,'exact_ppr_replay'),
                    ('G10_updated_graph_clean_reset',g,rc,'offline_graph_counterfactual'),
                    ('G01_clean_graph_updated_reset_isolated_new_nodes',aug,ru,
                     'offline_graph_counterfactual_isolated_node_assumption'),
                    ('G11_updated_graph_updated_reset',g,ru,'exact_ppr_replay'),
                ]
                for name,gg,reset,level in graph_scenarios:
                    v=evaluate(gg,reset,gold,newid)
                    if name.startswith('G00') and v['top10_ids']!=clean_exact['top10_ids']:
                        raise ValueError('G00 replay mismatch')
                    if name.startswith('G11') and v['top10_ids']!=updated_exact['top10_ids']:
                        raise ValueError('G11 replay mismatch')
                    graph_rows.append({'qid':qid,'arm':arm,'condition':name,'evidence_level':level,
                        'isolated_new_reset_nodes':missing if name.startswith('G01') else [],
                        'reset_normalized_sum':sum(probability(reset).values()),**slim(v)})
                # Independent in-memory graph lineage interventions.
                for label,remove_passage,remove_nodes in (
                    ('D4_restore_old_pair_weights_keep_new_passage',None,False),
                    ('D4_remove_new_passage_edges_keep_reset',newid,False),
                    ('D4_full_lineage_collapse_keep_new_reset',newid,True)):
                    gd,edits=old_pair_collapse(gc,g,remove_passage,remove_nodes)
                    v=evaluate(gd,ru,gold,newid)
                    lineage_graph.append({'qid':qid,'arm':arm,'condition':label,
                        'evidence_level':'offline_source_lineage_counterfactual',
                        'graph_nodes':gd.vcount(),'graph_edges':gd.ecount(),
                        'reset_unchanged':True,'new_passage_reset_probability':probability(ru).get(newid,0),
                        'isolated_node_assumption':bool(remove_passage),**edits,**slim(v)})
                    # Holding the entire Clean reset isolates candidate/transition changes
                    # from the new document seed itself on the same diagnostic graph.
                    v_clean=evaluate(gd,rc,gold,newid)
                    lineage_graph.append({'qid':qid,'arm':arm,
                        'condition':label+'__clean_both_reset',
                        'evidence_level':'offline_graph_counterfactual',
                        'graph_nodes':gd.vcount(),'graph_edges':gd.ecount(),
                        'reset_unchanged':False,'new_passage_reset_probability':0,
                        'isolated_node_assumption':bool(remove_passage),**edits,**slim(v_clean)})
                    if label=='D4_full_lineage_collapse_keep_new_reset':
                        aware_phrase,_,_=source_aware_phrase(t,pmap[qid,arm],g)
                        confirmed=sum(x['qid']==qid and x['arm']==arm and x['same_source_same_fact']=='True'
                                      for x in csvrows(run/'source_fact_equivalence.csv'))
                        cap_pass,_=source_cap_passage(t,material(qid,arm),tc,confirmed)
                        combinations={
                            'clean_both_reset':rc,
                            'source_aware_passage_only':{**up,**cap_pass},
                            'source_aware_phrase_only':{**aware_phrase,**uc},
                            'source_aware_phrase_and_passage':{**aware_phrase,**cap_pass},
                            'updated_phrase_clean_passage':{**up,**cc},
                        }
                        for seed_label,mixed_reset in combinations.items():
                            vv=evaluate(gd,mixed_reset,gold,newid)
                            lineage_graph.append({'qid':qid,'arm':arm,
                                'condition':'D4_full_lineage_collapse__'+seed_label,
                                'evidence_level':'offline_source_lineage_counterfactual',
                                'graph_nodes':gd.vcount(),'graph_edges':gd.ecount(),
                                'reset_unchanged':False,'new_passage_reset_probability':probability(mixed_reset).get(newid,0),
                                'isolated_node_assumption':True,**edits,**slim(vv)})
                    del gd
            del g
    csvout(run/'ppr_factorial_replay.csv',matrix)
    csvout(run/'ppr_gold_contributions.csv',contrib)
    csvout(run/'passage_source_control_results.csv',graph_rows)
    csvout(run/'graph_source_lineage_diagnostics.csv',lineage_graph)
    print('FACTORIAL',len(matrix),'R cells',len(graph_rows),'reset/graph cells',len(lineage_graph),'graph-collapse cells')


if __name__=='__main__':main()
