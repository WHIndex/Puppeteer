"""Tiny synthetic tests for the frozen selector; no network or model access."""
import unittest

from selector import choose, conflict_uncertainty, duplicates


class SelectorTest(unittest.TestCase):
    def setUp(self):
        self.candidates = [
            {'rank': i, 'doc_id': f'd{i}', 'text': f'Verified source {i} reports a distinct fact about the device.', 'triples': []}
            for i in range(1, 7)
        ]

    def test_fixed_five_and_native_order(self):
        for mode in ('BASE', 'A', 'B', 'C', 'ABC'):
            selected = choose('Which device has the function?', self.candidates, mode)
            self.assertEqual(len(selected), 5)
            self.assertEqual(len({x['doc_id'] for x in selected}), 5)
            self.assertEqual([x['rank'] for x in selected], sorted(x['rank'] for x in selected))

    def test_near_duplicate_is_not_independent(self):
        a = dict(self.candidates[0], text='The device has blue ports and provides source power to the cable.')
        b = dict(self.candidates[1], text='The device has blue ports and provides source power to the cable.')
        self.assertTrue(duplicates(a, b))
        selected = choose('Which device provides power?', [a, b] + self.candidates[2:], 'A')
        self.assertFalse({a['doc_id'], b['doc_id']} <= {x['doc_id'] for x in selected})

    def test_multiple_values_are_not_automatic_conflict(self):
        a = dict(self.candidates[0], triples=[['film', 'starred', 'actor A']])
        b = dict(self.candidates[1], triples=[['film', 'starred', 'actor B']])
        self.assertEqual(conflict_uncertainty(a, [a, b]), [])
        self.assertEqual(conflict_uncertainty(b, [a, b]), [])


if __name__ == '__main__':
    unittest.main()
