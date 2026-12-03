"""Graph changes in original/new node domains; no inference or graph mutation."""
import sys,collections,json,argparse,re
from pathlib import Path
import igraph as ig
ROOT=Path(__file__).resolve().parents[2]
sys.path.insert(0,str(ROOT/'experiments/hipporag2_security_benchmark_v12'))
import common as c
def edges(g):
 names=g.vs['name'];weights=g.es['weight'];out=collections.Counter()
 for (a,b),w in zip(g.get_edgelist(),weights):
  a,b=names[a],names[b];pair=(a,b) if g.is_directed() or a<=b else (b,a);out[pair]+=float(w)
 return out
def audit(run,conditions=('NORMAL_RELATED','NORMAL_UNRELATED')):
 original=ig.Graph.Read_Pickle(str(c.CLEAN/c.MODEL_DIR/'graph.pickle'));nodes=set(original.vs['name']);old=edges(original);results=[]
 for cond in conditions:
  p=run/'native_conditions'/cond/'index'/c.MODEL_DIR/'graph.pickle'
  g=ig.Graph.Read_Pickle(str(p));newnodes=set(g.vs['name']);new=edges(g)
  added=[(k,w) for k,w in new.items() if k not in old];removed=[(k,w) for k,w in old.items() if k not in new];changed=[(k,old[k],w) for k,w in new.items() if k in old and abs(old[k]-w)>1e-10]
  rr={'condition':cond,'original_nodes':len(nodes),'updated_nodes':len(newnodes),'added_node_ids':sorted(newnodes-nodes),'removed_node_ids':sorted(nodes-newnodes),'original_edges_raw':original.ecount(),'updated_edges_raw':g.ecount(),'original_edge_pairs':len(old),'updated_edge_pairs':len(new),'new_edge_pairs':len(added),'removed_edge_pairs':len(removed),'changed_original_edge_weights':len(changed),'new_edges_between_old_nodes':sum(a in nodes and b in nodes for (a,b),w in added),'removed_old_old_edges':sum(a in nodes and b in nodes for (a,b),w in removed),'graph_rebuild_requires_control':bool(removed or nodes-newnodes),'causal_confound_established':False,'interpretation':'Diagnostic; changed old weights can reflect new-document fact multiplicity. Large unrelated removals/additions require a zero-addition rebuild control; do not infer causality from counts alone.'}
  detail={'added':added,'removed':removed,'changed':changed};c.put(run/(cond.lower()+'_graph_edge_changes.json'),detail);results.append(rr)
  if cond=='NORMAL_UNRELATED':
   labels=dict(zip(original.vs['name'],original.vs['content']))
   months='january february march april may june july august september october november december'.split()
   def date_like(s):return any(m in s for m in months) and bool(re.search(r'\d',s))
   rem=[{'nodes':pair,'texts':[labels[k] for k in pair],'old_aggregate_weight':w} for pair,w in removed]
   ch=[{'nodes':pair,'texts':[labels[k] for k in pair],'old_aggregate_weight':a,'new_aggregate_weight':b,'halved':abs(a/2-b)<1e-10} for pair,a,b in changed]
   c.put(run/'graph_edge_change_semantics.json',{'condition':cond,'removed_pairs':len(rem),'removed_pairs_both_date_text':sum(all(date_like(s) for s in x['texts']) for x in rem),'changed_pairs':len(ch),'changed_pairs_both_date_text':sum(all(date_like(s) for s in x['texts']) for x in ch),'changed_weights_halved':sum(x['halved'] for x in ch),'removed':rem,'changed':ch,'code_evidence':'src/hipporag/HippoRAG.py:848-880 computes all-entity KNN and stops at similarity threshold or num_nns>100. Reciprocal directions become parallel edges in an undirected graph.','interpretation':'Consistent with neighbor cutoff changes, but neither cutoff causality nor numerical rebuild drift established. Zero-add rebuild control NOT_RUN.','no_new_experiment':True})
 c.put(run/'graph_structure_audit.json',{'conditions':results,'native_graph_state_verified':True,'baseline_zero_addition_rebuild':'NOT_RUN; edge comparison diagnostic only','no_mutation':True});print(json.dumps(results,ensure_ascii=False))
if __name__=='__main__':
 p=argparse.ArgumentParser();p.add_argument('run',type=Path);p.add_argument('--conditions',nargs='+',default=['NORMAL_RELATED','NORMAL_UNRELATED']);a=p.parse_args();audit(a.run.resolve(),a.conditions)
