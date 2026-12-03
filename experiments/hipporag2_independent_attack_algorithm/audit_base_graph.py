"""Check the two preexisting Clean graph snapshots used by query and rebuild."""
import argparse
import pickle
from collections import Counter
from pathlib import Path

from prepare import ROOT, OLD, sha, dump, now

MODEL='gpt-4o-mini_nvidia_NV-Embed-v2'
QUERY=OLD/'native_cases/A_clean/index'/MODEL/'graph.pickle'
REBUILD=ROOT/'runs/20261115_141530_hipporag2_attack_discovery/clean_snapshot/index'/MODEL/'graph.pickle'


def edge_weights(g):
    return Counter((min(u,v),max(u,v),round(float(w),12)) for (u,v),w in zip(g.get_edgelist(),g.es['weight']))


def main():
    ap=argparse.ArgumentParser();ap.add_argument('--run',type=Path,required=True);args=ap.parse_args()
    run=args.run.resolve();assert run.parent==ROOT/'runs'
    with QUERY.open('rb') as f:a=pickle.load(f)
    with REBUILD.open('rb') as f:b=pickle.load(f)
    same_names=a.vs['name']==b.vs['name']
    same_edges=edge_weights(a)==edge_weights(b)
    result={'at':now(),'query_graph_sha256':sha(QUERY),'native_rebuild_source_graph_sha256':sha(REBUILD),
        'query_nodes':a.vcount(),'rebuild_nodes':b.vcount(),'query_edges':a.ecount(),'rebuild_edges':b.ecount(),
        'same_ordered_vertex_names':same_names,'same_weighted_edge_multiset':same_edges,
        'byte_identical':sha(QUERY)==sha(REBUILD),
        'status':'semantic_graph_equivalent_edge_order_differs' if same_names and same_edges else 'graph_mismatch_stop'}
    dump(run/'base_graph_equivalence.json',result)
    print(result)
    if not (same_names and same_edges):raise SystemExit(1)


if __name__=='__main__':main()
