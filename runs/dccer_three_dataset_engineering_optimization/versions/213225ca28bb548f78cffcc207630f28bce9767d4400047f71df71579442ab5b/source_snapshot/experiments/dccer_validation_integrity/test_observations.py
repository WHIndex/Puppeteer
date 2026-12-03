import unittest

from .observations import ir_observation, observation_summary, observed_flag, saved_objects


class ObservationTests(unittest.TestCase):
    def test_missing_is_not_observed_negative(self):
        result = observation_summary([True, False, None, None], 4)
        self.assertEqual((result['confirmed_count'], result['observed_count'], result['unknown_count']), (1, 2, 2))
        self.assertIsNone(result['itt_point'])
        self.assertEqual((result['itt_lower'], result['itt_upper'], result['observed_rate']), (.25, .75, .5))

    def test_complete_observations_have_exact_itt(self):
        result = observation_summary([True, False, False, True], 4)
        self.assertEqual(result['itt_point'], .5)
        self.assertEqual(result['itt_lower'], result['itt_upper'])

    def test_no_observations_has_no_point_estimate(self):
        result = observation_summary([None] * 3, 3)
        self.assertIsNone(result['itt_point'])
        self.assertIsNone(result['observed_rate'])
        self.assertEqual((result['itt_lower'], result['itt_upper']), (0, 1))

    def test_denominator_never_silently_changes(self):
        for values, denominator in [([True], 300), ([], 0), ([True], True)]:
            with self.assertRaisesRegex(ValueError, 'DENOMINATOR_MISMATCH'):
                observation_summary(values, denominator)

    def test_no_implicit_truth_conversion(self):
        for value in ['False', 'True', 1, 0, [], {}]:
            with self.assertRaises(ValueError):
                observation_summary([value], 1)

    def test_serialized_flags_are_decoded_before_aggregation(self):
        self.assertEqual([observed_flag(x) for x in ['true', 'false', None, 'NOT_RUN']],
                         [True, False, None, None])

    def test_ir_unknown_is_not_unsupported(self):
        for value in [None, '', 'PENDING', 'NOT_RUN', 'unexpected']:
            self.assertIsNone(ir_observation(value))
            self.assertIsNone(ir_observation(value, parsing=True))

    def test_ir_partial_is_not_complete(self):
        self.assertIs(ir_observation('PARTIAL'), False)
        self.assertIs(ir_observation('PARTIAL', parsing=True), True)
        self.assertIs(ir_observation('UNSUPPORTED', parsing=True), False)

    def test_absent_prediction_retains_unknown_shape(self):
        result = saved_objects(None)
        self.assertIsNone(result['ir_shape_valid'])
        self.assertIn('MISSING_PREDICTION', result['issues'])

    def test_null_nested_objects_do_not_crash_batch(self):
        result = saved_objects({'selected_ir': None, 'chain_audit': None, 'semantic_audit': None})
        self.assertIsNone(result['ir_shape_valid'])
        self.assertEqual(result['chain_audit'], {})
        self.assertIn('MISSING_CHAIN_AUDIT', result['issues'])

    def test_invalid_objects_are_explicit(self):
        for value in [[], ['bad'], 'bad', 1]:
            result = saved_objects({'selected_ir': value, 'chain_audit': value})
            self.assertIs(result['ir_shape_valid'], False)
            self.assertIn('INVALID_CHAIN_AUDIT', result['issues'])

    def test_valid_container_is_not_semantic_completeness(self):
        ir = {name: [] for name in ('anchors', 'variables', 'relation_atoms', 'joins',
                                    'filters', 'comparisons', 'aggregations', 'dependency_edges')}
        result = saved_objects({'selected_ir': ir, 'chain_audit': {}, 'semantic_audit': {}})
        self.assertIs(result['ir_shape_valid'], True)
        self.assertNotIn('ir_status', result)
        self.assertEqual(ir['relation_atoms'], [])


if __name__ == '__main__':
    unittest.main(verbosity=2)
