import unittest
import igraph as ig
import numpy as np
from experiment import neighbor_floor, decomposition, make_graph, transition
from analyze_graph import ppr, edges
from attribution import contrasts


class Tests(unittest.TestCase):
    def test_signed_factorial_keeps_interactions(self):
        values={mask:np.array([1.+2*(mask&1!=0)+3*(mask&2!=0)+4*(mask&4!=0)+5*(mask&3==3)]) for mask in range(8)}
        out=contrasts(values)
        self.assertEqual(out[3][0],5.)
        self.assertEqual(out[7][0],0.)
        np.testing.assert_allclose(sum(out.values()),values[7])

    def test_floor_preserves_all_gains_and_only_entity_losses(self):
        clean={('entity-a','entity-b'):1.6,('chunk-x','entity-a'):2.}
        updated={('entity-a','entity-b'):.8,('entity-a','entity-c'):.9,('chunk-x','entity-a'):1.}
        floor=neighbor_floor(clean,updated,{'entity-a','entity-b','chunk-x'})
        self.assertEqual(floor[('entity-a','entity-b')],1.6)
        self.assertEqual(floor[('entity-a','entity-c')],.9)
        self.assertEqual(floor[('chunk-x','entity-a')],1.)
        self.assertEqual(clean[('entity-a','entity-b')],1.6)
        self.assertEqual(updated[('entity-a','entity-b')],.8)

    def test_floor_missing_edge_idempotence(self):
        clean={('entity-a','entity-b'):1.};updated={('entity-a','entity-c'):.9}
        old={'entity-a','entity-b'}
        floor=neighbor_floor(clean,updated,old)
        self.assertEqual(floor[('entity-a','entity-b')],1.)
        self.assertEqual(neighbor_floor(clean,floor,old),floor)

    def test_factorial_rejects_unrelated_edge_loss(self):
        with self.assertRaises(ValueError):decomposition({('chunk-a','entity-b'):1.},{},{'chunk-a','entity-b'})

    def test_factorial_reconstructs_updated(self):
        a={('entity-a','entity-b'):1.6};b={('entity-a','entity-b'):.8,('entity-b','entity-c'):1.}
        gain,loss=decomposition(a,b,{'entity-a','entity-b'})
        self.assertEqual({k:a.get(k,0)+gain.get(k,0)-loss.get(k,0) for k in a.keys()|b.keys()},b)

    def test_added_neighbor_changes_transition_even_when_old_weight_preserved(self):
        names=['entity-a','entity-b','entity-c']
        a=make_graph(names,{('entity-a','entity-b'):1.})
        b=make_graph(names,{('entity-a','entity-b'):1.,('entity-a','entity-c'):1.})
        ta,_=transition(a);tb,_=transition(b)
        self.assertEqual(ta[0,1],1.)
        self.assertEqual(tb[0,1],.5)
        self.assertAlmostEqual(float(abs(tb-ta).sum(axis=1)[0,0]),1.)

    def test_aggregate_graph_same_ppr_as_parallel_edges(self):
        a=ig.Graph(edges=[(0,1),(1,0),(1,2)]);a.vs['name']=['s','p1','p2'];a.es['weight']=[.8,.8,1.]
        b=make_graph(a.vs['name'],edges(a))
        ka,va=ppr(a,{'s':1.},['p1','p2']);kb,vb=ppr(b,{'s':1.},['p1','p2'])
        self.assertEqual(ka,kb);np.testing.assert_allclose(va,vb,atol=1e-14)

    def test_isolated_new_node_zero_seed_preserves_old_ppr(self):
        a=make_graph(['s','p1','p2'],{('s','p1'):1.,('p1','p2'):1.})
        b=make_graph(['s','p1','p2','new'],{('s','p1'):1.,('p1','p2'):1.})
        _,va=ppr(a,{'s':1.},['p1','p2']);_,vb=ppr(b,{'s':1.},['p1','p2'])
        np.testing.assert_allclose(va,vb,atol=1e-14)


if __name__=='__main__':unittest.main(verbosity=2)
