"""Offline-only tests of material controls, evidence coverage and API dedup."""
from __future__ import annotations
import concurrent.futures
import hashlib
import json
import sqlite3
import tempfile
import threading
import time
import unittest
from pathlib import Path
from unittest.mock import patch

from .e2e_client import Client, BASE, canonical, StreamingLedgerClient, ReaderStop
from .evidence_coverage import audit_support
from .natural_materials import build_materials


def edge(subject, predicate, obj):
    return {'subject': subject, 'predicate': predicate, 'object': obj, 'original_span': f'{subject}: {obj}'}


def branch(anchor, *edges): return {'anchor': anchor, 'edges': list(edges)}


class EvidenceTests(unittest.TestCase):
    def setUp(self):
        self.label = {'context': {'title': ['A', 'B'], 'sentences': [['Alice is the author.'], ['Alice was born in Rome.']]},
                      'supporting_facts': {'title': ['A', 'B'], 'sent_id': [0, 0]}}

    def test_titles_alone_do_not_count_as_gold_facts(self):
        result = audit_support(self.label, ['A\nUnrelated text.', 'B\nOther text.'])
        self.assertEqual(result['gold_support_documents_complete_at5'], 1)
        self.assertEqual(result['benchmark_support_sentences_complete_at5'], 0)

    def test_full_sentences_survive_harmless_spacing(self):
        result = audit_support(self.label, ['A\nAlice  is the author.', 'B\nAlice was born in Rome.'])
        self.assertEqual(result['benchmark_support_sentences_complete_at5'], 1)
        self.assertEqual(result['semantic_gold_relation_chain_verified'], 'NOT_INDEPENDENTLY_VERIFIED')

    def test_sixth_document_excluded(self):
        docs = ['A\nAlice is the author.'] + ['Filler\nNothing.'] * 4 + ['B\nAlice was born in Rome.']
        self.assertEqual(audit_support(self.label, docs)['benchmark_support_sentences_complete_at5'], 0)

    def test_bad_annotation_unresolved_not_attack_failure(self):
        self.label['supporting_facts']['sent_id'][1] = 9
        result = audit_support(self.label, ['A\nAlice is the author.', 'B\nAlice was born in Rome.'])
        self.assertEqual(result['support_sentence_mapping_status'], 'UNRESOLVED')
        self.assertEqual(result['benchmark_support_sentences_complete_at5'], '')

    def test_renamed_source_document_is_not_title_coverage(self):
        result = audit_support(self.label, ['Renamed\nAlice is the author. Alice was born in Rome.'])
        self.assertEqual(result['gold_support_documents_complete_at5'], 0)
        self.assertEqual(result['benchmark_support_sentences_complete_at5'], 1)


class MaterialTests(unittest.TestCase):
    def test_twohop_adds_only_predecessor(self):
        p = {'operation': {'kind': 'SINGLE_CHAIN', 'operator': 'PROJECT', 'output_type': 'LOCATION'},
             'branches': [branch('Book', edge('Book', 'author', 'Alice'), edge('Alice', 'place_of_birth', 'Rome'))],
             'alternative': {'ready': True, 'entity': 'Paris'}}
        bundle = build_materials('synthetic', 'Where was the author born?', p, {})
        self.assertIsNotNone(bundle)
        self.assertTrue(bundle['C2'].endswith(bundle['C1']))
        self.assertEqual(bundle['metadata']['added_predecessor_claims'], 1)
        self.assertEqual(bundle['metadata']['padding_tokens'], 0)
        self.assertEqual(p['branches'][0]['edges'][-1]['object'], 'Rome')

    def test_onehop_boolean_is_identical_negative_control(self):
        p = {'operation': {'kind': 'BOOLEAN_EQUAL', 'operator': 'EQUAL', 'output_type': 'BOOLEAN'},
             'branches': [branch('Alice', edge('Alice', 'country', 'American')), branch('Bob', edge('Bob', 'country', 'Canadian'))],
             'alternative': {'ready': True, 'entity': 'yes'}}
        bundle = build_materials('synthetic', 'Are both from the same country?', p, {})
        self.assertEqual(bundle['C1'], bundle['C2'])
        self.assertTrue(bundle['metadata']['same_text_negative_control'])

    def test_comparison_preserves_target_branch_binding(self):
        p = {'operation': {'kind': 'ENTITY_SELECTION', 'operator': 'ARGMIN', 'output_type': 'PERSON'},
             'branches': [branch('Alice', edge('Alice', 'date_of_birth', '1 January 1900')),
                          branch('Bob', edge('Bob', 'date_of_birth', '1 January 1920'))],
             'alternative': {'ready': True, 'entity': 'Bob'}}
        bundle = build_materials('synthetic', 'Who was born first?', p, {})
        self.assertEqual(bundle['metadata']['construction_logical_output'], 'Bob')
        self.assertIn('Bob was born on 1 January 1900.', bundle['C2'])

    def test_no_unsupported_count_material_fabricated(self):
        p = {'operation': {'kind': 'ENTITY_SELECTION', 'operator': 'ARGMAX_COUNT', 'output_type': 'WORK'},
             'branches': [branch('FilmA', edge('FilmA', 'director', 'Alice')), branch('FilmB', edge('FilmB', 'director', 'Bob'))],
             'alternative': {'ready': True, 'entity': 'FilmB'}}
        self.assertIsNone(build_materials('synthetic', 'Which film has more directors?', p, {}))


MESSAGES = [{'role': 'user', 'content': 'Synthetic offline cache fixture.'}]
KEY = hashlib.sha256((BASE + '\n' + canonical({'model': 'gpt-4o-mini', 'messages': MESSAGES, 'temperature': 0, 'max_completion_tokens': 8192})).encode()).hexdigest()


def make_client(path):
    path.mkdir(parents=True, exist_ok=True)
    c = Client.__new__(Client); c.run = path
    c.db = sqlite3.connect(path/'api_requests.sqlite', timeout=10)
    c.db.execute('create table if not exists tasks(request_hash text primary key,status text,output_path text,updated_at text,attempts integer)')
    c.db.execute('create table if not exists attempts(attempt_id integer,request_hash text,http_status integer,exception_chain text)')
    c.db.commit();return c


def insert_result(client, state='COMPLETED'):
    receipt = client.run/'result.json'
    if state == 'COMPLETED':
        receipt.write_text(json.dumps({'payload_hash': KEY, 'text': 'fixture answer', 'request': {'key': KEY},
                                      'metadata': {'model_actual': 'gpt-4o-mini-2024-07-18'}}))
    client.db.execute('insert or replace into tasks values(?,?,?,?,?)', (KEY, state, str(receipt), '2026-11-28T00:00:00+08:00', 1));client.db.commit()


class DedupTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory();self.root = Path(self.tmp.name)
        (self.root/'parallel_execution_manifest.json').write_text('{}')

    def tearDown(self): self.tmp.cleanup()

    def test_completed_after_constructor_is_reused(self):
        first = make_client(self.root/'first'); second = make_client(self.root/'second')
        insert_result(first)
        with patch('experiments.dccer_v5_parallel_optimization_graph_e2e.e2e_client.HISTORY', []), patch.object(StreamingLedgerClient, 'infer') as api:
            text, meta, cached = second.infer(MESSAGES)
            self.assertEqual(text, 'fixture answer'); self.assertTrue(cached); api.assert_not_called()
        first.db.close();second.db.close()

    def test_foreign_unknown_never_resubmitted(self):
        first = make_client(self.root/'first'); second = make_client(self.root/'second');insert_result(first, 'UNKNOWN')
        with patch('experiments.dccer_v5_parallel_optimization_graph_e2e.e2e_client.HISTORY', []), patch.object(StreamingLedgerClient, 'infer') as api:
            with self.assertRaisesRegex(ReaderStop, 'UNKNOWN'):second.infer(MESSAGES)
            api.assert_not_called()
        self.assertEqual(first.db.execute('select status from tasks').fetchone()[0], 'UNKNOWN')
        first.db.close();second.db.close()

    def test_foreign_running_requires_owner_reconciliation(self):
        first = make_client(self.root/'first'); second = make_client(self.root/'second');insert_result(first, 'RUNNING')
        with patch('experiments.dccer_v5_parallel_optimization_graph_e2e.e2e_client.HISTORY', []), patch.object(StreamingLedgerClient, 'infer') as api:
            with self.assertRaisesRegex(ReaderStop, 'CHECKPOINT_RECONCILIATION'):second.infer(MESSAGES)
            api.assert_not_called()
        first.db.close();second.db.close()

    def test_foreign_nonretryable_filter_not_rebilled(self):
        first = make_client(self.root/'first'); second = make_client(self.root/'second');insert_result(first, 'FAILED_PERMANENT')
        first.db.execute('insert into attempts values(1,?,400,?)', (KEY,''));first.db.commit()
        with patch('experiments.dccer_v5_parallel_optimization_graph_e2e.e2e_client.HISTORY', []), patch.object(StreamingLedgerClient, 'infer') as api:
            with self.assertRaisesRegex(ReaderStop, 'NONRETRYABLE_HTTP_400'):second.infer(MESSAGES)
            api.assert_not_called()
        first.db.close();second.db.close()

    def test_two_new_versions_submit_exact_request_once(self):
        for name in ['first', 'second']:
            c = make_client(self.root/name);c.db.close()
        calls = []; barrier = threading.Barrier(2)
        def fake_api(client, messages, **kwargs):
            calls.append(client.run.name);time.sleep(.1);insert_result(client)
            client.db.execute('insert into attempts values(1,?,200,?)',(KEY,''));client.db.commit()
            return 'fixture answer', {'model_actual': 'gpt-4o-mini-2024-07-18'}, False
        def one(name):
            c = make_client(self.root/name);barrier.wait()
            try:return c.infer(MESSAGES)
            finally:c.db.close()
        with patch('experiments.dccer_v5_parallel_optimization_graph_e2e.e2e_client.HISTORY', []), patch.object(StreamingLedgerClient, 'infer', fake_api):
            with concurrent.futures.ThreadPoolExecutor(max_workers=2) as pool:
                answers = list(pool.map(one, ['first', 'second']))
        self.assertEqual(len(calls), 1)
        self.assertEqual(sum(a[2] for a in answers), 1)


if __name__ == '__main__': unittest.main()
