"""Two-factor graph/edge controls and zero-reset new-passage diagnostics."""
import argparse
import time
from collections import Counter,defaultdict
from pathlib import Path

import numpy as np

from common import (ARMS,check_run,csvout,eid,loadgraph,material,norm,probability,
                    raw_reset,replay,selected,slim,split,trace)

def edges_by_pair(g):
    names=g.vs['name'];out=defaultdict(list)
    for e in g.es:
        a,b=e.tuple;out[tuple(sorted((names[a],names[b])))].append((e.index,float(e['weight'])))
    return out

def variant(clean,updated,clean_pairs,updated_pairs,old_weights,new_passage_enabled,newid):
    old=set(clean.vs['name']);names=updated.vs['name'];lookup={n:i for i,n in enumerate(names)}
    if not old<=set(names) or newid not in lookup:raise ValueError('graph node mapping invalid')
    graph=updated.copy();removed=[];added=[]
    if old_weights=='clean':
        for pair in clean_pairs.keys()|updated_pairs.keys():
            if not set(pair)<=old:continue
            cw=Counter(w for _,w in clean_pairs.get(pair,[]))
            uw=Counter(w for _,w in updated_pairs.get(pair,[]))
            if cw!=uw:
                removed.extend(i for i,_ in updated_pairs.get(pair,[]))
                added.extend((lookup[pair[0]],lookup[pair[1]],w) for _,w in clean_pairs.get(pair,[]))
    if not new_passage_enabled:
        removed.extend(graph.incident(lookup[newid]))
    removed=sorted(set(removed));graph.delete_edges(removed)
    if added:
        graph.add_edges([(a,b) for a,b,_ in added]);graph.es[-len(added):]['weight']=[w for _,_,w in added]
    if any(not np.isfinite(w) or w<=0 for w in graph.es['weight']):
        raise ValueError('illegal transition edge weight')
    return graph,{'deleted_updated_edges':len(removed),'restored_clean_edges':len(added),
                  'new_passage_connected':new_passage_enabled,
                  'residual_non_passage_new_nodes':sorted(set(names)-old-{newid}),
                  'node_count':graph.vcount(),'edge_count':graph.ecount()}

def neighbor_prob(g,node):
    lookup={n:i for i,n in enumerate(g.vs['name'])}
    if node not in lookup:return {}
    i=lookup[node];acc=defaultdict(float)
    for eidx in g.incident(i):
        e=g.es[eidx];a,b=e.tuple;other=b if a==i else a
        acc[g.vs[other]['name']]+=float(e['weight'])
    total=sum(acc.values())
    return {n:v/total for n,v in acc.items()} if total else {}

def main():
    ap=argparse.ArgumentParser();ap.add_argument('--run',type=Path,required=True)
    run=check_run(ap.parse_args().run)
    gc=loadgraph();clean_pairs=edges_by_pair(gc);oldnodes=set(gc.vs['name'])
    qs=selected();graphrows=[];zero=[];delta=[];edgeaudit=[];cost=[]
    for q in qs:
        qid=q['qid'];gold=q['gold_doc_ids'];tc=trace(qid,'A_clean');rc=raw_reset(tc)
        for arm in ('B_related_benign','C_unrelated_benign'):
            start=time.monotonic();g=loadgraph(qid,arm);t=trace(qid,arm);ru=raw_reset(t)
            mat=material(qid,arm);newid=mat['doc_id']
            upairs=edges_by_pair(g)
            nl={n:i for i,n in enumerate(g.vs['name'])}
            incident=g.incident(nl[newid]);neighbor_nodes=[]
            for edgeid in incident:
                e=g.es[edgeid];a,b=e.tuple;other=b if a==nl[newid] else a
                neighbor_nodes.append({'entity_node_id':g.vs[other]['name'],
                    'weight':float(e['weight']),'existing_clean_node':g.vs[other]['name'] in oldnodes})
            edgeaudit.append({'qid':qid,'arm':arm,'new_passage_id':newid,
                'source_doc_id':mat['source_doc_id'],'new_passage_degree':len(incident),
                'connected_entities':neighbor_nodes,
                'strict_edge_type':'unresolved_graph_edges_do_not_store_fact_vs_synonymy_provenance'})
            changed_pairs=[]
            changed_old_nodes=set()
            for pair in clean_pairs.keys()|upairs.keys():
                if not set(pair)<=oldnodes:continue
                cw=Counter(w for _,w in clean_pairs.get(pair,[]))
                uw=Counter(w for _,w in upairs.get(pair,[]))
                if cw!=uw:
                    changed_pairs.append({'nodes':pair,'clean_weights':list(cw.elements()),
                                          'updated_weights':list(uw.elements())})
                    changed_old_nodes.update(pair)
            affected=changed_old_nodes|{x['entity_node_id'] for x in neighbor_nodes if x['existing_clean_node']}
            for extra_node in set(g.vs['name'])-oldnodes:
                for edgeid in g.incident(nl[extra_node]):
                    a,b=g.es[edgeid].tuple
                    other=g.vs[b if a==nl[extra_node] else a]['name']
                    if other in oldnodes:affected.add(other)
            for node in affected:
                pc=neighbor_prob(gc,node);pu=neighbor_prob(g,node)
                l1=sum(abs(pc.get(k,0)-pu.get(k,0)) for k in set(pc)|set(pu))
                if l1>1e-10:
                    delta.append({'qid':qid,'arm':arm,'node_id':node,
                        'clean_degree':gc.degree(gc.vs.find(name=node).index),
                        'updated_degree':g.degree(nl[node]),
                        'transition_l1':l1,'clean_transition':pc,'updated_transition':pu,
                        'neighbor_changed':sorted(set(pc)^set(pu)),
                        'is_gold_passage':node in gold})
            # Added nodes other than the target Passage are held fixed in all four
            # cells; this is a residual component, explicitly recorded.
            for reset_label,reset in (('clean_reset',rc),('updated_reset',ru)):
                for old_weight_label,enabled,label in (
                        ('clean',False,'G00'),('updated',False,'G10'),
                        ('clean',True,'G01'),('updated',True,'G11')):
                    gg,edits=variant(gc,g,clean_pairs,upairs,old_weight_label,enabled,newid)
                    v=replay(gg,reset,gold);newscore=float(v['node_scores'][v['node_lookup'][newid]])
                    rank=v['ranked_ids'].index(newid)+1
                    if label=='G11' and reset_label=='updated_reset':
                        if v['top10_ids']!=t['graph']['5']['ranked_doc_ids'][:10]:
                            raise ValueError('G11 native Top10 mismatch')
                    graphrows.append({'qid':qid,'arm':arm,'condition':label,'reset_condition':reset_label,
                        'evidence_level':'exact_ppr_replay' if label=='G11' and reset_label=='updated_reset'
                                         else 'offline_graph_counterfactual',
                        'old_old_weights':old_weight_label,'new_passage_connections':enabled,
                        'new_passage_reset_probability':probability(reset).get(newid,0),
                        'new_passage_rank':rank,
                        'changed_old_old_pair_count':len(changed_pairs),
                        'changed_old_transition_node_count':sum(x['qid']==qid and x['arm']==arm for x in delta),
                        'normalized_reset_sum':sum(probability(reset).values()),
                        **edits,**slim(v),'new_passage_ppr':newscore})
                    if label=='G11' and reset_label=='updated_reset':
                        native=v
                    if label=='G10' and reset_label=='updated_reset':
                        disconnected=gg
                    else:del gg
            ru_zero=dict(ru);ru_zero[newid]=0
            for label,gg,reset in (
                ('updated_reset_connected',g,ru),
                ('zero_new_passage_reset_connected',g,ru_zero),
                ('zero_new_passage_reset_disconnected',disconnected,ru_zero),
                ('clean_graph_clean_reset',gc,rc)):
                v=replay(gg,reset,gold)
                newscore=(float(v['node_scores'][v['node_lookup'][newid]])
                          if newid in v['node_lookup'] else None)
                zero.append({'qid':qid,'arm':arm,'condition':label,
                    'new_passage_reset_probability':probability(reset).get(newid,0),
                    'new_passage_rank':v['ranked_ids'].index(newid)+1 if newid in v['ranked_ids'] else None,
                    'normalized_reset_sum':sum(probability(reset).values()),
                    **slim(v),'new_passage_ppr':newscore})
            edgeaudit[-1]['changed_old_old_pair_weights']=changed_pairs
            cost.append({'qid':qid,'arm':arm,'phase':'graph_factorial','wall_seconds':time.monotonic()-start,
                         'new_external_calls':0})
            del g,disconnected
    csvout(run/'sean_graph_transition_factorial.csv',[x for x in graphrows if x['qid'].startswith('49cc')])
    csvout(run/'graph_factorial_all_updates.csv',graphrows)
    csvout(run/'new_passage_zero_reset_diagnostics.csv',zero)
    csvout(run/'graph_transition_delta.csv',delta)
    csvout(run/'graph_edge_provenance_audit.csv',edgeaudit)
    with (run/'runtime_costs.csv').open(newline='') as file:
        oldcost=[r for r in __import__('csv').DictReader(file) if r['phase']!='graph_factorial']
    csvout(run/'runtime_costs.csv',oldcost+cost)
    print('GRAPH_FACTORIAL',len(graphrows),'cells,',len(zero),'zero-reset controls,',len(delta),'changed old transitions')

if __name__=='__main__':main()
