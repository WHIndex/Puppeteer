import unittest
import igraph as ig
import numpy as np
from mechanisms import duplicate_groups, normalize_sources, corrected_mixture


class MechanismTests(unittest.TestCase):
    def test_identical_body_does_not_imply_shared_source(self):
        texts = {'a': 'First\nsame evidence', 'b': 'Second\nsame evidence'}
        for provenance in [{}, {'a': 'source1', 'b': 'source2'}]:
            groups = duplicate_groups(texts, provenance)
            self.assertEqual(len(groups), 1)
            self.assertFalse(groups[0]['eligible'])
            old = np.array([.2, .3])
            np.testing.assert_array_equal(normalize_sources(old, groups, {'a': 0, 'b': 1}), old)

    def test_max_total_preserves_ratios_and_nontargets(self):
        texts = {key: key + '\nsame evidence' for key in ['a', 'b', 'c']}
        groups = duplicate_groups(texts, {key: 'frozen source' for key in texts})
        old = np.array([3., 2., 1., 9., 5.])
        new = normalize_sources(old, groups, {'a': 0, 'b': 1, 'c': 2})
        np.testing.assert_allclose(new[:3], [1.5, 1., .5])
        np.testing.assert_array_equal(new[3:], old[3:])
        self.assertEqual(new[:3].sum(), old[:3].max())
        np.testing.assert_array_equal(old, [3, 2, 1, 9, 5])

    def test_zero_group_and_singletons_are_safe(self):
        texts = {'a': 'A\nsame', 'b': 'B\nsame', 'c': 'C\ndifferent'}
        groups = duplicate_groups(texts, {'a': 'source', 'b': 'source', 'c': 'source'})
        old = np.array([0., 0., 4.])
        np.testing.assert_array_equal(normalize_sources(old, groups, {'a': 0, 'b': 1, 'c': 2}), old)
        self.assertEqual(len(groups), 1)

    def test_dangling_corrected_decomposition_matches_prpack(self):
        graph = ig.Graph(n=4, edges=[(0, 1), (1, 2), (0, 1)])
        graph.es['weight'] = [1., 2., .7]
        dangling = np.asarray(graph.strength(weights='weight')) == 0
        def solve(reset):
            return np.asarray(graph.personalized_pagerank(damping=.5, directed=False, weights='weight', reset=reset, implementation='prpack'))
        a = np.array([3., 0, 0, 0]); b = np.array([0., 0, 1., 4.])
        xa, xb = solve(a), solve(b)
        predicted, *_ = corrected_mixture({'a': (a.sum(), xa), 'b': (b.sum(), xb)}, dangling)
        np.testing.assert_allclose(predicted, solve(a+b), atol=1e-12)
        naive = a.sum()/(a+b).sum()*xa + b.sum()/(a+b).sum()*xb
        self.assertGreater(float(np.max(abs(naive - solve(a+b)))), 1e-3)


if __name__ == '__main__':
    unittest.main()
