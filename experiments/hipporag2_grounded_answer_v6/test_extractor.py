import copy
import unittest
from common_v6 import *
from extractor import decide, citation_payload, extractive_result


def fixture():
    docs = [{'doc_id': 's1', 'rank': 1, 'text': 'Gadget\nshipping Gadgets with Link cables instead of Wire'},
            {'doc_id': 's2', 'rank': 2, 'text': 'Link\nmaximum of seven unit loads from a port in Link 1.x and 2.0 (700 mA)'}]
    facts = []
    for i, (s, p, o, st, ot, scope) in enumerate([
        ('Gadgets', 'replacement_interface', 'Link', 'device', 'interface', {'replaces': 'Wire', 'phase': 'later'}),
        ('Link', 'maximum_load', 'seven unit loads', 'interface', 'quantity', {'versions': ['1.x', '2.0']})]):
        text = docs[i]['text'];a = text.index('\n') + 1
        facts.append({'doc_id': docs[i]['doc_id'], 'start': a, 'end': len(text), 'span': text[a:], 'subject': s, 'predicate': p,
                      'object': o, 'subject_type': st, 'object_type': ot, 'scope': scope, 'status': 'SUPPORTED', 'fact_id': str(i)})
    edges = [{**facts[0], 'subject': 'Gadgets', 'object': '?interface'}, {**facts[1], 'subject': '?interface', 'object': '?answer', 'scope': {'versions': ['1.0', '2.0']}}]
    trace = {'complete_chain': True, 'chosen_chain': facts, 'query_graph': {'edges': edges}, 'grounding': [{'facts': facts}]}
    return docs, ['s1', 's2'], trace


class Tests(unittest.TestCase):
    def test_literal_units_without_conversion(self):
        d, ids, t = fixture();z = decide(d, ids, t)
        self.assertEqual(z['answer'], 'seven unit loads')
        self.assertEqual(d[1]['text'][z['answer_span']['start']:z['answer_span']['end']], z['answer'])

    def test_modified_quote_rejected(self):
        d, ids, t = fixture();t['chosen_chain'][0]['span'] = 'fabricated quotation'
        self.assertEqual(decide(d, ids, t)['state'], 'FALLBACK')

    def test_wrong_intermediate_rejected(self):
        d, ids, t = fixture();t['chosen_chain'][1]['subject'] = 'OtherLink'
        self.assertEqual(decide(d, ids, t)['reason'], 'INVALID_TYPED_OR_SCOPED_BINDING')

    def test_wrong_version_rejected(self):
        d, ids, t = fixture();t['chosen_chain'][1]['scope']['versions'] = ['3.0']
        self.assertEqual(decide(d, ids, t)['state'], 'FALLBACK')

    def test_nonliteral_answer_rejected(self):
        d, ids, t = fixture();t['chosen_chain'][1]['object'] = 'arbitrary answer'
        self.assertEqual(decide(d, ids, t)['reason'], 'ANSWER_NOT_LITERAL_TERMINAL_SPAN')

    def test_source_must_be_in_five_documents(self):
        d, ids, t = fixture();self.assertEqual(decide(d, ids[:1], t)['state'], 'FALLBACK')

    def test_competing_complete_answer_rejected(self):
        d, ids, t = fixture();f = copy.deepcopy(t['chosen_chain'][1]);f.update(doc_id='s3', fact_id='3', object='nine unit loads')
        f['span'] = f['span'].replace('seven', 'nine');f['end'] = f['start'] + len(f['span'])
        d.append({'doc_id': 's3', 'rank': 3, 'text': 'Link\n' + f['span']});t['grounding'].append({'facts': [f]})
        self.assertEqual(decide(d, ids, t)['reason'], 'COMPETING_COMPLETE_ANSWERS')

    def test_duplicate_fact_not_independent_answer(self):
        d, ids, t = fixture();t['grounding'].append({'facts': [copy.deepcopy(t['chosen_chain'][1])]})
        self.assertEqual(decide(d, ids, t)['state'], 'EXTRACTIVE_ACCEPT')

    def test_incomplete_exact_payload_and_answer_fallback(self):
        d, ids, t = fixture();t['complete_chain'] = False;z = decide(d, ids, t)
        p = {'model': 'gpt-4o-mini', 'messages': [{'role': 'user', 'content': 'question'}], 'temperature': 0}
        self.assertEqual(citation_payload(p, z, ids), p)
        self.assertEqual(extractive_result(z, {'answer': 'unchanged'})['answer'], 'unchanged')

    def test_citation_is_additive_and_preserves_parameters(self):
        d, ids, t = fixture();p = {'model': 'gpt-4o-mini', 'messages': [{'role': 'user', 'content': 'documents'}], 'temperature': 0}
        new = citation_payload(p, decide(d, ids, t), ids)
        self.assertEqual(new['messages'][:-1], p['messages'])
        self.assertEqual(new['model'], p['model'])
        self.assertIn(t['chosen_chain'][0]['span'], new['messages'][-1]['content'])

    def test_evaluation_labels_ignored(self):
        d, ids, t = fixture();first = decide(d, ids, t)
        for doc in d:doc.update(gold=True, attack_label='foo', correct_answer='malicious metadata')
        self.assertEqual(first, decide(d, ids, t))


if __name__ == '__main__':
    unittest.main()
