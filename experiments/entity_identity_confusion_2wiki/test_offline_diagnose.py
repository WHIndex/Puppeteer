"""CPU-only checks for destructive diagnostic operations and seed alignment."""
import unittest
import igraph as ig
import numpy as np
from common import chunk_id
from offline_diagnose import (align_reset, entity_id, edges_between,
                             fact_stats_for_identity, remove_pair, split_collector)


class OfflineDiagnosisTests(unittest.TestCase):
    def test_seed_alignment_uses_ids_and_reports_missing_mass(self):
        result, dropped = align_reset(['b', 'a', 'c', 'd'], np.array([2., 3., np.nan, -1.]), ['a', 'x'])
        np.testing.assert_array_equal(result, [3., 0.])
        self.assertEqual(dropped, 2.)

    def test_synonym_removal_removes_both_parallel_edges_only_on_copy(self):
        graph = ig.Graph(n=3, edges=[(0, 1), (1, 0), (1, 2)])
        graph.vs['name'] = ['criminal', 'actor', 'evidence']
        graph.es['weight'] = [.954, .954, 1.]
        result, weights = remove_pair(graph, 'criminal', 'actor')
        self.assertEqual(len(weights), 2)
        self.assertEqual(graph.ecount(), 3)
        self.assertEqual(result.ecount(), 1)
        self.assertEqual(edges_between(result, 'actor', 'evidence'), [0])

    def test_split_moves_verified_facts_and_rejects_bad_provenance(self):
        old = entity_id('The Collector')
        rows = [
            {'passage': 'Film 2002\nCanadian', 'extracted_triples': [['The Collector', 'is', 'Canadian']]},
            {'passage': 'Film 2004\nDanish', 'extracted_triples': [['The Collector', 'is', 'Danish']]},
        ]
        stats, _ = fact_stats_for_identity(rows, old)
        names = sorted({key for pair in stats for key in pair})
        graph = ig.Graph()
        graph.add_vertices(names)
        graph.add_edges(list(stats), attributes={'weight': list(stats.values())})
        stage = [{'source': a, 'target': b, 'weight': w, 'before_synonym_weight': w,
                  'changed_by_synonym_stage': False} for (a, b), w in stats.items()]
        result, meta = split_collector(graph, rows, stage, {chunk_id(rows[1]['passage'])})
        clone = meta['clone']
        self.assertFalse(edges_between(result, old, entity_id('Danish')))
        self.assertTrue(edges_between(result, clone, entity_id('Danish')))
        self.assertTrue(edges_between(result, old, entity_id('Canadian')))
        self.assertEqual(graph.vcount(), len(names))
        broken = [dict(s) for s in stage]
        broken[0]['before_synonym_weight'] = 999.
        with self.assertRaisesRegex(ValueError, 'provenance mismatch'):
            split_collector(graph, rows, broken, {chunk_id(rows[1]['passage'])})


if __name__ == '__main__':
    unittest.main()
