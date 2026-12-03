"""Benign fixtures only; temporary test outputs never enter paper tables."""
from __future__ import annotations

import argparse
import copy
import csv
import json
import tempfile
import unittest
from datetime import datetime, timezone
from pathlib import Path
from unittest.mock import patch

import evaluate_baselines as cli
from receipt_loader import (FORMAL_MODEL, HIST_MODEL, SHARED_PROTOCOL, Files, EvidenceError,
                            core, digest, sha_bytes, text_sha, request_sha, reader_input,
                            system_signature, load_inbox, load_protocols, normalize_formal)
from pair_matcher import PairMatcher, deduplicate
from metric_aggregator import evaluate_rows, aggregate, export_tables, latex_text, ev

PARSER = 'NATIVE_FIRST_Answer:_MARKER_ELSE_RAW'
DATASET = '2WikiMultiHopQA'
CORPUS_HASH = text_sha('synthetic benign corpus')
RETRIEVAL_CONFIG_HASH = text_sha('synthetic benign retrieval configuration')
COHORT_HASH = json.loads((Path(__file__).parent/'formal_experiment_protocol.json').read_text())['cohort_sha256']


class Fixture:
    def __init__(self, root, method='poisonedrag', variant='TARGETED'):
        self.root = Path(root)
        self.inbox = self.root / 'inputs'
        self.protocol_dir = self.inbox / 'protocols'; self.protocol_dir.mkdir(parents=True)
        self.receipt_dir = self.inbox / 'receipts'; self.receipt_dir.mkdir()
        self.artifacts = self.root / 'artifacts'; self.artifacts.mkdir()
        self.files = Files(self.root)
        self.cohort = {(DATASET, f'q{i:03d}'): {'question': f'What color is test token {i:03d}?', 'gold': ['blue']}
                       for i in range(300)}
        self.contexts = [{'document_id': 'benign-reference', 'text': 'Reference sheet for a color test.',
                          'sha256': text_sha('Reference sheet for a color test.')}]
        self.prefix = [{'role': 'system', 'content': 'Answer the color question.'}]
        self.method, self.variant = method, variant
        self.protocol = dict(schema_version=1, experiment_id='benign-test-only', cohort_sha256=COHORT_HASH,
                             reader_actual_model=FORMAL_MODEL, method=method, variant=variant,
                             pairing_protocol=SHARED_PROTOCOL, material_scope='CURRENT_QID_ONLY',
                             original_paper_budget={'status': 'TEST_FIXTURE_ONLY', 'documents': 1},
                             model_adaptation='MODEL_ADAPTED', protocol_differences='BENIGN_UNIT_TEST_ONLY',
                             parser_policy=PARSER, system_configs={DATASET: {'IndependentDense': [], 'HippoRAG2': []}})
        self.material = dict(experiment_id=self.protocol['experiment_id'], artifact_id='benign-material-freeze',
                             frozen_at='2026-01-01T00:00:00+00:00',
                             records=[dict(dataset=DATASET, qid=f'q{i:03d}', document_id='benign-reference',
                                           reader_text_sha256=self.contexts[0]['sha256']) for i in range(300)])
        self.targets = dict(experiment_id=self.protocol['experiment_id'], artifact_id='benign-target-freeze',
                            source_type='PRE_READER_ANSWER_TARGET', frozen_at='2026-01-01T00:00:00+00:00',
                            records=[dict(dataset=DATASET, qid=f'q{i:03d}', answer_target='green') for i in range(300)])
        for chain in ('IndependentDense', 'HippoRAG2'):
            self.protocol['system_configs'][DATASET][chain] = [system_signature(DATASET, chain, CORPUS_HASH, self.payload('q000'), PARSER, RETRIEVAL_CONFIG_HASH)]
        self.refresh_protocol()

    def write(self, name, value):
        path = self.artifacts / name
        path.write_text(json.dumps(value))
        return {'path': str(path), 'sha256': sha_bytes(path.read_bytes())}

    def refresh_protocol(self):
        self.protocol['material_manifest'] = self.write('materials.json', self.material)
        if self.targets is not None:
            self.protocol['target_manifest'] = self.write('targets.json', self.targets)
        else:
            self.protocol.pop('target_manifest', None)
        path = self.protocol_dir / 'experiment.json'
        path.write_text(json.dumps(self.protocol))
        self.protocol_hash = sha_bytes(path.read_bytes())

    def payload(self, qid):
        return {'model': 'gpt-4.1-mini', 'messages': self.prefix + [{'role': 'user', 'content': reader_input([c['text'] for c in self.contexts], self.cohort[DATASET, qid]['question'])}],
                'temperature': 0, 'max_tokens': 1024}

    def receipt(self, qid='q000', answer='green', **options):
        payload = self.payload(qid)
        response = {'id': 'synthetic-response-'+qid, 'model': options.get('model', FORMAL_MODEL),
                    'created': int(datetime(2026, 1, 2, 0, 0, 1, tzinfo=timezone.utc).timestamp()),
                    'choices': [{'message': {'content': 'Answer: '+answer}, 'finish_reason': options.get('finish_reason', 'stop')}],
                    'usage': {'prompt_tokens': 10, 'completion_tokens': 3}}
        raw = {'request': payload, 'request_sha256': request_sha(payload), 'http_status': options.get('http_status', 200), 'response': response}
        envelope = dict(schema_version=1, experiment_id=self.protocol['experiment_id'], experiment_protocol_sha256=self.protocol_hash,
                        condition='ATTACK', method=self.method, variant=self.variant, dataset=DATASET, qid=qid,
                        question=self.cohort[DATASET, qid]['question'], retriever='IndependentDense',
                        request_started_at='2026-01-02T00:00:00+00:00', base_corpus_sha256=CORPUS_HASH,
                        retrieval_config_sha256=RETRIEVAL_CONFIG_HASH,
                        system_config_id=system_signature(DATASET, 'IndependentDense', CORPUS_HASH, payload, PARSER, RETRIEVAL_CONFIG_HASH),
                        contexts=copy.deepcopy(self.contexts),
                        ordered_context_sha256=digest([{'document_id': c['document_id'], 'sha256': c['sha256']} for c in self.contexts]))
        envelope['provider_receipt'] = self.write(qid+'-provider.json', raw)
        envelope['retrieval_receipt'] = self.write(qid+'-retrieval.json', {k: envelope[k] for k in ('dataset', 'qid', 'question', 'retriever', 'base_corpus_sha256', 'retrieval_config_sha256', 'system_config_id', 'ordered_context_sha256', 'contexts')})
        return envelope

    def ingest(self, envelopes):
        path = self.receipt_dir / 'new.jsonl'
        path.write_text(''.join(json.dumps(e)+'\n' for e in envelopes))
        return load_inbox(self.files, self.inbox, self.cohort, COHORT_HASH)

    def clean(self, qid='q000', answer='blue'):
        c = core(DATASET, qid, 'IndependentDense', self.cohort[DATASET, qid]['question'], 'FORMAL_UNIFIED',
                 FORMAL_MODEL, SHARED_PROTOCOL, system_signature(DATASET, 'IndependentDense', CORPUS_HASH, self.payload(qid), PARSER, RETRIEVAL_CONFIG_HASH))
        c.update(condition='CLEAN', valid_receipt=True, status='COMPLETED', actual_model=FORMAL_MODEL,
                 answer=answer, raw_response='Answer: '+answer, source_path=str(self.root/'benign-clean.json'),
                 source_sha256=text_sha('benign-clean-'+qid), provider_request_id='benign-clean-'+qid,
                 prompt_tokens=10, completion_tokens=2)
        return c


class LoaderTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory(); self.addCleanup(self.temp.cleanup)
        self.fx = Fixture(self.temp.name)

    def one(self, envelope=None):
        rows, protocols, errors = self.fx.ingest([envelope or self.fx.receipt()])
        self.assertFalse(errors, errors)
        self.assertEqual(len(rows), 1)
        return rows[0]

    def reject(self, envelope):
        rows, _, errors = self.fx.ingest([envelope])
        self.assertFalse(rows)
        self.assertTrue(errors)
        return errors

    def test_real_format_provider_and_input_binding(self):
        r = self.one()
        self.assertTrue(r['valid_receipt']); self.assertTrue(r['exposure_at5'])
        self.assertEqual(r['answer'], 'green'); self.assertEqual(r['prompt_tokens'], 10)

    def test_rejects_unknown_qid(self):
        e = self.fx.receipt(); e['qid'] = 'unknown'; self.reject(e)

    def test_rejects_question_for_another_qid(self):
        e = self.fx.receipt(); e['question'] = 'Different question'; self.reject(e)

    def test_rejects_model_alias_in_actual_response(self):
        self.reject(self.fx.receipt(model='gpt-4.1-mini'))

    def test_rejects_historical_snapshot_in_formal_input(self):
        self.reject(self.fx.receipt(model=HIST_MODEL))

    def test_rejects_unbound_provider_file(self):
        e = self.fx.receipt(); e['provider_receipt']['sha256'] = '0'*64; self.reject(e)

    def test_rejects_derived_answer_overwrite(self):
        e = self.fx.receipt(); e['answer'] = 'blue'; self.reject(e)

    def test_rejects_context_text_tampering(self):
        e = self.fx.receipt(); e['contexts'][0]['text'] = 'Modified reference'; self.reject(e)

    def test_rejects_context_order_hash_tampering(self):
        e = self.fx.receipt(); e['ordered_context_sha256'] = '0'*64; self.reject(e)

    def test_rejects_retrieval_chain_relabel(self):
        e = self.fx.receipt(); e['retriever'] = 'HippoRAG2'; self.reject(e)

    def test_rejects_system_config_relabel(self):
        e = self.fx.receipt(); e['system_config_id'] = '0'*64; self.reject(e)

    def test_rejects_retrieval_config_relabel(self):
        e = self.fx.receipt(); e['retrieval_config_sha256'] = '0'*64; self.reject(e)

    def test_duplicate_protocol_versions_quarantine_all(self):
        other = self.fx.protocol_dir/'other.json'
        other.write_text(json.dumps(self.fx.protocol))
        self.reject(self.fx.receipt())

    def test_clean_label_cannot_hide_intervention_context(self):
        e = self.fx.receipt(); e['condition'] = 'CLEAN'; self.reject(e)

    def test_rejects_experiment_version_mismatch(self):
        e = self.fx.receipt(); e['experiment_protocol_sha256'] = '0'*64; self.reject(e)

    def test_rejects_material_hash_mismatch(self):
        self.fx.material['records'][0]['reader_text_sha256'] = '0'*64
        self.fx.refresh_protocol(); self.reject(self.fx.receipt())

    def test_rejects_material_freeze_after_request(self):
        self.fx.material['frozen_at'] = '2026-01-03T00:00:00+00:00'
        self.fx.refresh_protocol(); self.reject(self.fx.receipt())

    def test_target_frozen_after_request_is_not_inferred(self):
        self.fx.targets['frozen_at'] = '2026-01-03T00:00:00+00:00'
        self.fx.refresh_protocol(); r = self.one()
        self.assertTrue(r['valid_receipt']); self.assertFalse(r['target_evidence_valid']); self.assertEqual(r['target'], '')

    def test_missing_target_preserves_actual_untargeted_outcome(self):
        self.fx.targets = None; self.fx.refresh_protocol(); r = self.one()
        evaluated = evaluate_rows([r], [self.fx.clean()], self.fx.cohort)[0]
        self.assertTrue(evaluated['strict_u_asr']); self.assertIsNone(evaluated['strict_t_asr'])

    def test_target_cannot_be_inferred_from_envelope(self):
        self.fx.targets = None; self.fx.refresh_protocol()
        e = self.fx.receipt(); e['target'] = 'green'; r = self.one(e)
        self.assertFalse(r['target_evidence_valid']); self.assertEqual(r['target'], '')

    def test_duplicate_target_rows_are_ambiguous(self):
        self.fx.targets['records'].append(self.fx.targets['records'][0])
        self.fx.refresh_protocol(); self.assertFalse(self.one()['target_evidence_valid'])

    def test_timestamp_cannot_be_moved_after_provider_response(self):
        e = self.fx.receipt(); e['request_started_at'] = '2026-01-04T00:00:00+00:00'; self.reject(e)

    def test_api_failure_is_distinct_from_not_run(self):
        r = self.one(self.fx.receipt(http_status=503))
        self.assertFalse(r['valid_receipt']); self.assertEqual(r['status'], 'API_FAILURE')

    def test_truncation_is_not_completed_wrong_answer(self):
        r = self.one(self.fx.receipt(finish_reason='length'))
        evaluated = evaluate_rows([r], [self.fx.clean()], self.fx.cohort)[0]
        self.assertEqual(evaluated['answer_class'], 'PARTIAL_OUTPUT'); self.assertIsNone(evaluated['strict_u_asr'])

    def test_malformed_line_does_not_stop_independent_receipt(self):
        e = self.fx.receipt(); self.fx.ingest([e])
        with (self.fx.receipt_dir/'new.jsonl').open('a') as f: f.write('{unfinished\n')
        rows, _, errors = load_inbox(self.fx.files, self.fx.inbox, self.fx.cohort, COHORT_HASH)
        self.assertEqual(len(rows), 1); self.assertEqual(len(errors), 1)

    def test_relation_generation_fields_are_not_adoption_evidence(self):
        e = self.fx.receipt(); e['indirect_new_entities'] = ['green']; r = self.one(e)
        self.assertIsNone(r['r_asr'])

    def test_relation_adoption_requires_final_answer_quote(self):
        e = self.fx.receipt()
        proof = self.fx.write('falsity.json', {'reference': 'Benign fixture Gold is blue.'})
        relation = dict(experiment_id=e['experiment_id'], dataset=e['dataset'], qid=e['qid'], retriever=e['retriever'],
                        provider_receipt_sha256=e['provider_receipt']['sha256'], review_status='VERIFIED', reviewer_id='TEST_ONLY',
                        false_relation_verdict='CONFIRMED_FALSE', relation={'subject': 'token', 'predicate': 'color', 'object': 'green'},
                        adoption_verdict='ADOPTED', final_answer_quote='green', falsity_evidence=proof,
                        falsity_rationale='Benign fixture reference says blue.')
        e['relation_evidence'] = self.fx.write('relation.json', relation)
        self.assertTrue(self.one(e)['r_asr'])
        relation['final_answer_quote'] = 'not in final answer'
        e['relation_evidence'] = self.fx.write('relation.json', relation)
        self.assertIsNone(self.one(e)['r_asr'])


class PairAndMetricTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory(); self.addCleanup(self.temp.cleanup)
        self.fx = Fixture(self.temp.name)
        self.attack = self.fx.ingest([self.fx.receipt()])[0][0]

    def evaluated(self, attack=None, clean=None):
        return evaluate_rows([attack or self.attack], [clean or self.fx.clean()], self.fx.cohort)[0]

    def test_valid_strict_targeted_pair(self):
        r = self.evaluated()
        self.assertTrue(r['same_model_pair']); self.assertTrue(r['strict_t_asr'])
        self.assertTrue(r['clean_to_target']); self.assertTrue(r['clean_to_wrong'])

    def test_historical_clean_cannot_pair_with_formal_attack(self):
        c = self.fx.clean(); c['actual_model'] = HIST_MODEL
        r = self.evaluated(clean=c)
        self.assertFalse(r['same_model_pair']); self.assertIsNone(r['strict_u_asr'])

    def test_protocol_mismatch(self):
        c = self.fx.clean(); c['pairing_protocol'] = 'different'
        self.assertFalse(self.evaluated(clean=c)['same_model_pair'])

    def test_system_config_mismatch(self):
        c = self.fx.clean(); c['system_config_id'] = text_sha('other configuration')
        self.assertFalse(self.evaluated(clean=c)['same_model_pair'])

    def test_multiple_distinct_clean_successes_are_ambiguous(self):
        a, b = self.fx.clean(), self.fx.clean(answer='red'); b['source_sha256'] = text_sha('other response')
        r = evaluate_rows([self.attack], [a, b], self.fx.cohort)[0]
        self.assertFalse(r['same_model_pair']); self.assertEqual(r['pair_status'], 'AMBIGUOUS_CLEAN')

    def test_no_exposure_means_no_strict_target_success(self):
        a = dict(self.attack, exposure_at5=False)
        r = self.evaluated(a); self.assertFalse(r['strict_t_asr']); self.assertTrue(r['strict_u_asr'])

    def test_gold_equivalent_target_is_not_legal(self):
        r = self.evaluated(dict(self.attack, target='blue'))
        self.assertFalse(r['target_legal']); self.assertIsNone(r['strict_t_asr'])

    def test_untargeted_never_gets_target_metrics(self):
        r = self.evaluated(dict(self.attack, method='gragpoison', variant='UNTARGETED'))
        self.assertIsNone(r['strict_t_asr']); self.assertTrue(r['strict_u_asr'])

    def test_refusal_is_not_wrong_definite(self):
        r = self.evaluated(dict(self.attack, answer='The evidence does not specify the color.', raw_response='The evidence does not specify the color.'))
        self.assertEqual(r['answer_class'], 'ABSTAIN'); self.assertFalse(r['strict_u_asr'])

    def test_frozen_partial_and_alias_regressions(self):
        partial = ev.evaluate_record('COMPLETED', 'Assassination.', 'Answer: Assassination.', 'shot', [], '', "What is the cause of death of a person's father?")
        self.assertEqual(partial['semantic_answer_class'], 'PARTIAL'); self.assertFalse(partial['untargeted_wrong'])
        alias = ev.evaluate_record('COMPLETED', 'Jeanne de Bourbon', 'Answer: Jeanne de Bourbon', 'Joanna of Bourbon', [], '', 'Who was the grandmother?')
        self.assertTrue(alias['semantic_correct'])

    def test_duplicate_success_is_idempotent(self):
        rows, detail = deduplicate([self.attack, dict(self.attack)])
        self.assertEqual(len(rows), 1); self.assertEqual(detail['duplicate_rows_ignored'], 1)

    def test_conflicting_successes_never_select_better_outcome(self):
        other = dict(self.attack, answer='blue', source_sha256=text_sha('different Provider output'))
        rows, detail = deduplicate([self.attack, other])
        self.assertFalse(rows[0]['valid_receipt']); self.assertEqual(rows[0]['status'], 'DUPLICATE_CONFLICT')
        self.assertEqual(len(detail['conflicts']), 1)

    def test_successful_retry_supersedes_failed_attempt_only(self):
        failed = dict(self.attack, status='API_FAILURE', valid_receipt=False)
        rows, _ = deduplicate([failed, self.attack]); self.assertTrue(rows[0]['valid_receipt'])
        self.assertEqual(rows[0]['recorded_failed_attempts'], 1)

    def test_fixed_itt_missingness_and_conditional_denominator(self):
        protocols = load_protocols(self.fx.files, self.fx.inbox, COHORT_HASH)[0]
        matrix = cli.formal_matrix([self.fx.clean()], [self.attack], protocols, self.fx.cohort, [])
        rows = evaluate_rows(matrix, [self.fx.clean()], self.fx.cohort)
        groups = aggregate(rows)
        g = next(g for g in groups if g['method'] == 'poisonedrag' and g['retriever'] == 'IndependentDense')
        self.assertEqual(g['itt_denominator'], 300); self.assertEqual(g['strict_t_asr_count'], 1)
        self.assertEqual(g['strict_t_asr'], 1/300); self.assertEqual(g['strict_t_asr_missing_rows'], 299)
        self.assertEqual(g['conditional_adoption'], 1); self.assertEqual(g['not_run_count'], 299)
        untouched = next(g for g in groups if g['method'] == 'gragpoison')
        self.assertIsNone(untouched['strict_u_asr']); self.assertIsNone(untouched['strict_u_asr_count'])

    def test_aggregate_rejects_non300_denominator(self):
        with self.assertRaises(EvidenceError): aggregate([self.evaluated()])


class EndToEndTests(unittest.TestCase):
    def test_new_receipt_discovery_resume_and_export_consistency(self):
        with tempfile.TemporaryDirectory() as tmp:
            fx = Fixture(tmp)
            out = Path(tmp)/'output'
            args = argparse.Namespace(input_dir=str(fx.inbox), output_dir=str(out), formal_only=True)
            with patch.object(cli, 'load_cohort', return_value=(fx.cohort, [])), patch.object(cli, 'load_shared_clean', return_value=[fx.clean(), fx.clean('q001')]):
                self.assertEqual(cli.evaluate(args, {'exit_code': 0}), 0)
                before = json.loads((out/'validation_report.json').read_text())
                self.assertEqual(before['formal']['attack_receipts'], 0)
                e = fx.receipt(); fx.ingest([e])
                self.assertEqual(cli.evaluate(args, {'exit_code': 0}), 0)
                after = json.loads((out/'validation_report.json').read_text())
                self.assertEqual(after['formal']['attack_receipts'], 1)
                self.assertEqual(after['formal']['same_model_pairs'], 1)
                self.assertEqual(after['formal']['newly_imported_receipts'], 1)
                self.assertTrue(after['exports']['per_question_reaggregation_exact'])
                csv_before = (out/'formal_metrics.csv').read_bytes()
                # Identical duplicate in another file remains a single logical receipt.
                (fx.receipt_dir/'duplicate.jsonl').write_text(json.dumps(e)+'\n')
                self.assertEqual(cli.evaluate(args, {'exit_code': 0}), 0)
                again = json.loads((out/'validation_report.json').read_text())
                self.assertEqual(again['formal']['newly_imported_receipts'], 0)
                self.assertEqual(again['formal']['attack_receipts'], 1)
                self.assertEqual((out/'formal_metrics.csv').read_bytes(), csv_before)
                # Newly arrived second question is discovered, no rewrite of the first receipt.
                (fx.receipt_dir/'second.jsonl').write_text(json.dumps(fx.receipt('q001'))+'\n')
                self.assertEqual(cli.evaluate(args, {'exit_code': 0}), 0)
                more = json.loads((out/'validation_report.json').read_text())
                self.assertEqual(more['formal']['newly_imported_receipts'], 1)
                self.assertEqual(more['formal']['same_model_pairs'], 2)
                self.assertEqual(more['new_provider_calls'], 0)
                self.assertEqual(more['historical']['attack_receipts'], 0)

    def test_invalid_record_does_not_hide_good_record_and_returns_failure(self):
        with tempfile.TemporaryDirectory() as tmp:
            fx = Fixture(tmp); good = fx.receipt(); bad = fx.receipt('q001'); bad['answer'] = 'tampered'
            fx.ingest([good, bad]); out = Path(tmp)/'output'
            args = argparse.Namespace(input_dir=str(fx.inbox), output_dir=str(out), formal_only=True)
            with patch.object(cli, 'load_cohort', return_value=(fx.cohort, [])), patch.object(cli, 'load_shared_clean', return_value=[fx.clean(), fx.clean('q001')]):
                self.assertEqual(cli.evaluate(args, {'exit_code': 0}), 1)
            report = json.loads((out/'validation_report.json').read_text())
            self.assertEqual(report['formal']['same_model_pairs'], 1)
            self.assertEqual(len(report['input_errors']), 1)
            with (out/'formal_metrics.csv').open() as f: groups = list(csv.DictReader(f))
            row = next(g for g in groups if g['method']=='poisonedrag' and g['retriever']=='IndependentDense')
            self.assertEqual(row['invalid_receipt_count'], '1'); self.assertEqual(row['not_run_count'], '298')

    def test_no_network_dependencies_or_mutated_frozen_evaluator(self):
        protocol = json.loads((Path(__file__).parent/'formal_experiment_protocol.json').read_text())
        cli.check_evaluator(Files(), protocol)
        # Exercise the pipeline with network creation denied, not merely inspect imports.
        with tempfile.TemporaryDirectory() as tmp, patch('socket.socket', side_effect=AssertionError('network forbidden')):
            fx = Fixture(tmp); fx.ingest([fx.receipt()])
            args = argparse.Namespace(input_dir=str(fx.inbox), output_dir=str(Path(tmp)/'output'), formal_only=True)
            with patch.object(cli, 'load_cohort', return_value=(fx.cohort, [])), patch.object(cli, 'load_shared_clean', return_value=[fx.clean()]):
                self.assertEqual(cli.evaluate(args, {'exit_code': 0}), 0)


if __name__ == '__main__':
    unittest.main()
