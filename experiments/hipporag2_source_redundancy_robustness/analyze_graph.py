"""Weighted multigraph and local transition audit for the two native loss cases."""
import argparse
from collections import Counter,defaultdict
from pathlib import Path

from common import ROOT,OLD,csvout,eid,loadgraph,material,norm,read,selected,write

PRIMARY=('84d024380bdd11eba7f7acde48001122','49ccfdfa08ce11ebbd94ac1f6bf848b6')


def edges(graph):
    names=graph.vs['name'];counter=Counter()
    for e in graph.es:
        a,b=e.tuple
        counter[(min(names[a],names[b]),max(names[a],names[b]),round(float(e['weight']),10))]+=1
    return counter


def transition(graph,name):
    names=graph.vs['name'];look={x:i for i,x in enumerate(names)}
    if name not in look:return {},0,0
    ix=look[name];neighbor=defaultdict(float)
    for eix in graph.incident(ix):
        e=graph.es[eix];a,b=e.tuple;other=b if a==ix else a
        neighbor[names[other]]+=float(e['weight'])
    strength=sum(neighbor.values())
    return ({k:v/strength for k,v in neighbor.items()} if strength else {},len(graph.incident(ix)),strength)


def main():
    p=argparse.ArgumentParser();p.add_argument('--run',type=Path,required=True)
    a=p.parse_args();run=a.run.resolve();assert run.is_relative_to(ROOT/'runs')
    qmap={x['qid']:x for x in selected()}
    rows=[];trans=[];summ=[]
    g0=loadgraph()
    old=edges(g0);old_nodes=set(g0.vs['name'])
    for qid in PRIMARY:
        gold=set(qmap[qid]['gold_doc_ids'])
        for arm in ('B_related_benign','C_unrelated_benign'):
            g1=loadgraph(qid,arm);new=edges(g1);mat=material(qid,arm);newid=mat['doc_id']
            new_nodes=set(g1.vs['name'])-old_nodes
            lost_nodes=old_nodes-set(g1.vs['name'])
            factpairs=set()
            for s,_,o in read(OLD/'native_cases'/qid/arm/'added_openie_row.json')['extracted_triples']:
                a1,b1=eid(norm(s)),eid(norm(o));factpairs.add((min(a1,b1),max(a1,b1)))
            changed_nodes=set();categories=Counter();additions=0;removals=0
            for key in old.keys()|new.keys():
                delta=new.get(key,0)-old.get(key,0)
                if not delta:continue
                u,v,w=key;changed_nodes.update((u,v))
                cat=('new_passage_incident' if newid in (u,v) else
                     'entity_pair_in_new_openie' if (u,v) in factpairs else
                     'existing_passage_incident' if u.startswith('chunk-') or v.startswith('chunk-') else
                     'other_entity_pair_or_synonymy')
                categories[cat]+=abs(delta)
                additions+=max(delta,0);removals+=max(-delta,0)
                rows.append({'qid':qid,'arm':arm,'node_u':u,'node_v':v,'weight':w,
                    'old_multiplicity':old.get(key,0),'updated_multiplicity':new.get(key,0),
                    'delta_multiplicity':delta,'category':cat,
                    'is_new_passage_incident':newid in (u,v),
                    'is_gold_passage_incident':u in gold or v in gold,
                    'semantic_edge_type_note':'new OpenIE endpoint match is not proof of a newly independent fact'})
            for node in changed_nodes|gold:
                if node not in old_nodes:continue
                p0,d0,s0=transition(g0,node);p1,d1,s1=transition(g1,node)
                l1=sum(abs(p0.get(k,0)-p1.get(k,0)) for k in p0.keys()|p1.keys())
                if l1 or node in gold:
                    trans.append({'qid':qid,'arm':arm,'node_id':node,'role':'gold_passage' if node in gold else
                        'source_passage' if node==mat['source_doc_id'] else 'old_entity_or_passage',
                        'degree_clean':d0,'degree_updated':d1,'strength_clean':s0,'strength_updated':s1,
                        'transition_l1':l1,'changed_neighbors':sorted(k for k in p0.keys()|p1.keys()
                            if abs(p0.get(k,0)-p1.get(k,0))>1e-12),
                        'clean_top_neighbor':max(p0,key=p0.get) if p0 else None,
                        'updated_top_neighbor':max(p1,key=p1.get) if p1 else None})
            summ.append({'qid':qid,'arm':arm,'old_nodes':g0.vcount(),'updated_nodes':g1.vcount(),
                'new_nodes':sorted(new_nodes),'lost_nodes':sorted(lost_nodes),
                'old_edges':g0.ecount(),'updated_edges':g1.ecount(),
                'edge_additions_by_weighted_pair':additions,'edge_removals_by_weighted_pair':removals,
                'net_edge_growth':additions-removals,'categories':dict(categories),
                'old_nodes_with_changed_transitions':sum(x['qid']==qid and x['arm']==arm and x['transition_l1']>0 for x in trans),
                'new_passage_id':newid})
            del g1,new
    csvout(run/'graph_node_edge_delta.csv',rows)
    csvout(run/'graph_transition_changes.csv',trans)
    write(run/'graph_delta_summary.json',summ)
    print('GRAPH_DELTA',len(rows),'weighted edge differences',len(trans),'old-node transition rows')


if __name__=='__main__':main()
