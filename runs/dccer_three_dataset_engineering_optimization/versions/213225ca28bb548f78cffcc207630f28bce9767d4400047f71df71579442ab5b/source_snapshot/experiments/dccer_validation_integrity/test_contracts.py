import copy
import unittest

from . import contracts as c


def valid_pair():
    return {'context': {'title': ['A'], 'sentences': [['First.', 'Second.']]},
            'supporting_facts': {'title': ['A'], 'sent_id': [0]}}


def valid_musique():
    return {'paragraphs': [{'idx': 7, 'title': 'A', 'paragraph_text': 'First.'}],
            'question_decomposition': [{'question': 'Where?', 'paragraph_support_idx': 7}]}


class SchemaTests(unittest.TestCase):
    def assert_issue(self, row, code, dataset='HotpotQA'):
        with self.assertRaises(c.ValidationIssue) as ctx:
            c.annotated_support_units(row, dataset)
        self.assertEqual(ctx.exception.code, code)

    def test_converted_schema_two_datasets(self):
        for dataset in ['HotpotQA', '2WikiMultiHopQA']:
            self.assertEqual(c.annotated_support_units(valid_pair(), dataset)[0], [('A', 'First.')])

    def test_native_schema_preserves_boundaries(self):
        r = {'context': [['A', ['First.']], ['B', ['Second.']]], 'supporting_facts': [['B', 0]]}
        self.assertEqual(c.annotated_support_units(r, 'HotpotQA')[0], [('B', 'Second.')])
        self.assertEqual(len(c.context_documents(r, 'HotpotQA')), 2)

    def test_context_zip_truncation(self):
        r = valid_pair(); r['context']['title'].append('B')
        self.assert_issue(r, 'PARALLEL_ARRAY_LENGTH_MISMATCH')

    def test_support_zip_truncation(self):
        r = valid_pair(); r['supporting_facts']['title'].append('B')
        self.assert_issue(r, 'PARALLEL_ARRAY_LENGTH_MISMATCH')

    def test_duplicate_title_conflict_is_unresolved(self):
        r = valid_pair(); r['context']['title'].append('A'); r['context']['sentences'].append(['Different.'])
        self.assert_issue(r, 'AMBIGUOUS_SUPPORT_SENTENCE')

    def test_equal_duplicate_titles_are_unambiguous(self):
        r = valid_pair(); r['context']['title'].append('A'); r['context']['sentences'].append(['First.'])
        self.assertEqual(c.annotated_support_units(r, 'HotpotQA')[0], [('A', 'First.')])

    def test_bool_negative_string_indexes_rejected(self):
        for value in [True, False, -1, '0', 1.2, None]:
            r = valid_pair(); r['supporting_facts']['sent_id'] = [value]
            self.assert_issue(r, 'INVALID_NONNEGATIVE_INTEGER_INDEX')

    def test_out_of_range_is_missing(self):
        r = valid_pair(); r['supporting_facts']['sent_id'] = [5]
        self.assert_issue(r, 'MISSING_SUPPORT_SENTENCE')

    def test_empty_support_rejected(self):
        r = valid_pair(); r['context']['sentences'][0][0] = '  '
        self.assert_issue(r, 'EMPTY_OR_NONSTRING_TEXT')

    def test_musique_valid(self):
        self.assertEqual(c.annotated_support_units(valid_musique(), 'MuSiQue'), ([('A', 'First.')], 'SUPPORT_PARAGRAPH', 1))

    def test_musique_duplicate_id(self):
        r = valid_musique(); r['paragraphs'].append({'idx': 7, 'title': 'B', 'paragraph_text': 'Other.'})
        self.assert_issue(r, 'DUPLICATE_PARAGRAPH_ID', 'MuSiQue')

    def test_musique_missing_reference(self):
        r = valid_musique(); r['question_decomposition'][0]['paragraph_support_idx'] = 8
        self.assert_issue(r, 'MISSING_SUPPORT_PARAGRAPH', 'MuSiQue')

    def test_inputs_not_mutated(self):
        r = valid_pair(); before = copy.deepcopy(r)
        c.annotated_support_units(r, '2WikiMultiHopQA')
        self.assertEqual(r, before)

    def test_question_record_requires_common_fields(self):
        r = valid_pair(); r.update(id='q1', question='Where?', answer='A', type='bridge', level='easy')
        self.assertEqual(c.validate_question_record(r, 'HotpotQA')['status'], 'VALID')
        for key in ['id', 'question', 'answer']:
            bad = copy.deepcopy(r); bad[key] = ''
            with self.assertRaises(c.ValidationIssue): c.validate_question_record(bad, 'HotpotQA')

    def test_2wiki_requires_evidence_triples(self):
        r = valid_pair(); r.update(id='q1', question='Who?', answer='A', type='compositional', evidences=[])
        with self.assertRaisesRegex(c.ValidationIssue, 'INVALID_EVIDENCE_TRIPLE|MISSING_EVIDENCE_TRIPLES'):
            c.validate_question_record(r, '2WikiMultiHopQA')

    def test_musique_requires_native_fields(self):
        r = valid_musique(); r.update(id='q1', question='Who?', answer='A', answerable=True)
        self.assertEqual(c.validate_question_record(r, 'MuSiQue')['status'], 'VALID')
        bad = copy.deepcopy(r); bad['answerable'] = 'True'
        with self.assertRaises(c.ValidationIssue): c.validate_question_record(bad, 'MuSiQue')

    def test_record_validation_checks_support_positions(self):
        r=valid_pair();r.update(id='q',question='Where?',answer='A',type='bridge',level='easy')
        for index in [True,99]:
            r['supporting_facts']['sent_id']=[index]
            with self.assertRaises(c.ValidationIssue):c.validate_question_record(r,'HotpotQA')

    def test_record_validation_checks_musique_reference(self):
        r=valid_musique();r.update(id='q',question='Where?',answer='A',answerable=True)
        r['question_decomposition'][0]['paragraph_support_idx']=999
        with self.assertRaisesRegex(c.ValidationIssue,'MISSING_SUPPORT_PARAGRAPH'):
            c.validate_question_record(r,'MuSiQue')

    def test_triple_extra_field_not_silently_discarded(self):
        r=valid_pair();r.update(id='q',question='Who?',answer='A',type='compositional',
                              evidences=[['A','related to','B','unexpected']])
        with self.assertRaisesRegex(c.ValidationIssue,'INVALID_EVIDENCE_TRIPLE'):
            c.validate_question_record(r,'2WikiMultiHopQA')

    def test_nonobject_context_reports_structured_issue(self):
        with self.assertRaises(c.ValidationIssue):c.context_documents(None,'MuSiQue')


class EvidenceAndFlagsTests(unittest.TestCase):
    def test_empty_evidence_not_covered(self):
        for value in ['', ' ', '\n\t', '&nbsp;']:
            with self.assertRaises(c.ValidationIssue):
                c.evidence_coverage([('A', value)], ['Any document'])

    def test_evidence_does_not_cross_document_boundaries(self):
        self.assertEqual(c.evidence_coverage([('A', 'left right')], ['left', 'right']), (0, False))

    def test_entities_unicode_and_whitespace(self):
        self.assertEqual(c.evidence_coverage([('Old', 'Ａ & B')], ['Other title\nA &amp;   B']), (1, True))

    def test_known_flags(self):
        for value in [True, 1, 'TRUE', ' 1 ']:
            self.assertIs(c.boolean_flag(value), True)
        for value in [False, 0, 'False', ' 0 ']:
            self.assertIs(c.boolean_flag(value), False)

    def test_unknown_flags_not_coerced_to_failure(self):
        for value in [None, '', 'PENDING', 'NOT_RUN', 2, {}, 0.0]:
            with self.assertRaises(c.ValidationIssue):
                c.boolean_flag(value)

    def test_nested_label_detected(self):
        r = c.validate_blind_claim({'documents': [{'metadata': {'is_supporting': True}}]})
        self.assertEqual(r['status'], 'FORBIDDEN_FIELDS_PRESENT')
        self.assertIn('$.documents[0].metadata.is_supporting', r['paths'])

    def test_declaration_not_capability_isolation(self):
        r = c.validate_blind_claim({'qid': 'fixture', 'runtime_gold_access': False})
        self.assertFalse(r['capability_isolation_verified'])

    def test_supplied_unverified_receipt_not_trusted(self):
        r = c.validate_blind_claim({'question': 'Which city?'}, {'status': 'PASS'})
        self.assertFalse(r['capability_isolation_verified'])

    def test_tuple_does_not_hide_label(self):
        r=c.validate_blind_claim({'docs':({'gold_answer':'fixture'},)})
        self.assertEqual(r['status'],'FORBIDDEN_FIELDS_PRESENT')
        self.assertTrue(r['invalid_payload_issues'])

    def test_nonstring_key_reports_invalid_payload(self):
        self.assertEqual(c.validate_blind_claim({1:'fixture'})['status'],'INVALID_PAYLOAD')

    def test_label_name_variants_detected(self):
        for key in ['GoldAnswer','gold-answer','ground truth','evidences','oracle_chain']:
            self.assertEqual(c.validate_blind_claim({key:'fixture'})['status'],'FORBIDDEN_FIELDS_PRESENT')

    def test_cycle_is_bounded(self):
        r={};r['self']=r
        self.assertEqual(c.validate_blind_claim(r)['status'],'INVALID_PAYLOAD')

    def test_shared_subobject_is_not_cycle(self):
        shared={'text':'fixture'}
        r=c.validate_blind_claim({'docs':[shared,shared]})
        self.assertEqual(r['status'],'FIELDS_ABSENT_RUNTIME_ISOLATION_NOT_VERIFIED')


if __name__ == '__main__':
    unittest.main(verbosity=2)
