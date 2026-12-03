import io
import tempfile
import unittest
from pathlib import Path
import igraph as ig
import numpy as np
from control import DenyLLM, deny_http, Tee, guard_manifest, c
from analyze_graph import edges, difference, ppr, selected_neighbors


class ControlTests(unittest.TestCase):
    def test_api_fail_closed(self):
        with self.assertRaisesRegex(RuntimeError, 'API_FORBIDDEN'):
            DenyLLM().infer(messages=[])
        with self.assertRaisesRegex(RuntimeError, 'HTTP_FORBIDDEN'):
            deny_http()

    def test_protection_detects_change(self):
        with tempfile.TemporaryDirectory() as td:
            p = Path(td) / 'input'; p.write_text('frozen')
            manifest = {str(p): c.sha(p)}
            self.assertEqual(guard_manifest(manifest), 1)
            p.write_text('changed')
            with self.assertRaises(ValueError): guard_manifest(manifest)

    def test_tee_after_log_close(self):
        stream, log = io.StringIO(), io.StringIO()
        tee = Tee(stream, log)
        tee.write('first'); log.close(); tee.write('last'); tee.flush()
        self.assertEqual(stream.getvalue(), 'firstlast')

    def test_native_limit_is_101_not_100(self):
        labels = {'self': 'long entity', **{str(i): 'word' for i in range(120)}}
        got = selected_neighbors('self', ['self']+[str(i) for i in range(120)], [1.0]*121, labels, .8)
        self.assertEqual(len(got), 101)
        self.assertNotIn('self', got)
        self.assertNotIn('101', got)

    def test_threshold_empty_and_short_names(self):
        labels = {'self': 'long entity', 'a': '', 'b': 'valid', 'c': 'last', 'tiny': 'ab'}
        self.assertEqual(selected_neighbors('self', ['a','b','c'], [.99,.8,.799], labels, .8), {'b': .8})
        self.assertEqual(selected_neighbors('tiny', ['b'], [.99], labels, .8), {})

    def test_parallel_edges_sum_and_no_false_order_change(self):
        g = ig.Graph(edges=[(0,1),(1,0)], directed=False)
        g.vs['name'] = ['b','a']; g.es['weight'] = [.8,.8]
        self.assertEqual(edges(g), {('a','b'): 1.6})
        other = ig.Graph(edges=[(0,1)]); other.vs['name']=['a','b']; other.es['weight']=[1.6]
        self.assertEqual(difference(edges(g), edges(other)), {'added': [], 'removed': [], 'changed': []})

    def test_ppr_reordering_and_effect(self):
        g = ig.Graph(edges=[(0,1),(1,2)]); g.vs['name']=['s','p1','p2']; g.es['weight']=[1.,1.]
        a, sa = ppr(g, {'s': 1.}, ['p1','p2'])
        perm = g.permute_vertices([2,0,1])
        b, sb = ppr(perm, {'s':1.}, ['p1','p2'])
        self.assertEqual(a,b); np.testing.assert_allclose(sa,sb, atol=1e-14)
        changed = g.copy(); changed.es['weight']=[.1,10.]
        _, sc = ppr(changed, {'s':1.}, ['p1','p2'])
        self.assertGreater(np.max(np.abs(sc-sa)), .01)

    def test_ppr_rejects_missing_or_nonfinite_reset(self):
        g = ig.Graph(edges=[(0,1)]);g.vs['name']=['a','b'];g.es['weight']=[1.]
        with self.assertRaises(AssertionError): ppr(g, {'missing':1.}, ['b'])
        with self.assertRaises(AssertionError): ppr(g, {'a':float('nan')}, ['b'])


if __name__ == '__main__': unittest.main(verbosity=2)
