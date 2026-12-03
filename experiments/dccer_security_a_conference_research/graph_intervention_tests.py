"""Offline intervention invariants; no models, network or experiment labels."""
import unittest
from types import SimpleNamespace
import numpy as np
import igraph as ig
from .graph_intervention import evaluate,role_nodes

class Tests(unittest.TestCase):
 def setup_view(self):
  plan={'branches':[{'edges':[{'subject':'A','object':'B'},{'subject':'B','object':'C'}]}]};a,b,pairs=role_nodes(plan);anchor=next(iter(a));bridge=next(iter(b));names=[anchor,bridge,'entity-other0','entity-other1','entity-other2','chunk-material','chunk-other'];g=ig.Graph(n=len(names),edges=[(2,3),(3,4),(4,6),(2,6),(0,1),(5,0),(5,1),(5,2),(0,2)]);g.vs['name']=names;g.es['weight']=[1.]*g.ecount();view=SimpleNamespace(graph=g,node_name_to_vertex_idx={n:i for i,n in enumerate(names)},passage_node_keys=names[-2:],global_config=SimpleNamespace(damping=.5));weights=np.asarray([.2,.2,0,0,0,.3,.3])
  def ppr(reset,**kwargs):
   s=np.asarray(view.graph.personalized_pagerank(damping=.5,directed=False,weights='weight',reset=reset))[[-2,-1]];order=np.argsort(s)[::-1];return order,s[order]
  view.run_ppr=ppr;ids,ss=ppr(weights);trace={'ppr':{'normalized_reset':[{'node':names[i],'weight':float(x)} for i,x in enumerate(weights) if x],'ranked_doc_ids':[view.passage_node_keys[i] for i in ids],'scores':list(ss)}}
  return view,trace,{'qid':'synthetic','document_id':'chunk-material'},plan
 def test_roles_are_query_plan_only(self):
  a,b,p=role_nodes({'branches':[{'edges':[{'subject':'A','object':'B'},{'subject':'B','object':'C'}]}]});self.assertEqual((len(a),len(b),len(p)),(1,1,1))
 def test_graph_restored_and_only_new_dependency_deleted(self):
  v,t,m,p=self.setup_view();before=v.graph.get_edgelist();r=evaluate(v,t,m,p,4);self.assertEqual(v.graph.get_edgelist(),before);self.assertTrue(all(e>=4 for e in r['new_dependency_edge_ids']));self.assertFalse(r['runtime_gold_access']);self.assertTrue(r['no_reader_on_interventions'])
  for x in r['variants']:
   if x['status']=='COMPLETED':self.assertTrue(np.isfinite(x['material_score']));self.assertEqual(x['masked_edge_count'],len(x['masked_edge_ids']))
 def test_true_dense_fallback_not_mislabelled_PPR(self):
  v,t,m,p=self.setup_view();r=evaluate(v,{},m,p,4);self.assertEqual(r['status'],'NOT_APPLICABLE_GENUINE_DENSE_FALLBACK');self.assertEqual(r['variants'],[])

if __name__=='__main__':unittest.main()
