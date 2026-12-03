"""Safety/validity checks for isolation and resource scheduling, no API/GPU use."""
import copy
import csv
import json
from pathlib import Path
from tempfile import TemporaryDirectory
from types import SimpleNamespace
import unittest
from unittest.mock import patch

from catalog import CASES
from common import ROOT, GROUPS, doc_text, read_json, write_json, write_jsonl
from expanded_catalog import extra_cases
from prepare import build_additions, fill_controls, context_pairs
from scheduler import eligible_devices, run_round
from report import summarize


class ExperimentChecks(unittest.TestCase):
    def test_both_real_context_formats(self):
        expected = [('Title one', ['Sentence one.']), ('Title two', ['Sentence two.'])]
        self.assertEqual(list(context_pairs({'title': ['Title one', 'Title two'],
                                            'sentences': [['Sentence one.'], ['Sentence two.']]})), expected)
        self.assertEqual(context_pairs(expected), expected)
        with self.assertRaises(ValueError):
            list(context_pairs({'title': ['One'], 'sentences': []}))

    def test_catalog_relations_and_control_identity(self):
        corpus = read_json(ROOT / 'reproduce/dataset/2wikimultihopqa_corpus.json')
        samples = {s['_id']: s for s in read_json(ROOT / 'reproduce/dataset/2wikimultihopqa.json')}
        cases = copy.deepcopy(CASES) + extra_cases(corpus)
        fill_controls(cases, corpus)
        self.assertEqual(len({c['qid'] for c in cases}), 20)
        for case in cases:
            gold = samples[case['qid']]['evidences']
            self.assertTrue(any(t[1] == case['relation'] and t[2] != case['counter_fact'][2] for t in gold), case['alias'])
            for other in cases:
                self.assertNotIn(other['alias'].casefold(), doc_text(case['control']).casefold())
        # Regression checks: "grandson of" is not "father", a film director is not a film.
        aleksander = next(c for c in cases if c['alias'] == 'Aleksander Koniecpolski')
        collector = next(c for c in cases if c['alias'] == 'The Collector')
        self.assertNotIn('Jean Charles Davillier', aleksander['control']['title'])
        self.assertNotIn('Allan Kroeker', collector['control']['title'])

    def test_append_only_builder_and_equal_document_budget(self):
        view = copy.deepcopy(CASES)
        before = copy.deepcopy(view)
        pool = [{'title': f'Ordinary article {i}', 'text': ' '.join(['ordinary'] * n)}
                for i, n in enumerate(list(range(35, 100)) * 4)]
        for variant in ('natural', 'alias_first', 'explicit'):
            additions = build_additions(view, pool, budget=3, variant=variant)
            self.assertEqual(additions['A_clean'], [])
            for group in GROUPS[1:]:
                self.assertEqual(len(additions[group]), 12)
                self.assertEqual(len({doc_text(d) for d in additions[group]}), 12)
            self.assertEqual(view, before)
            clean = [{'title': 'Clean', 'text': 'Original text'}]
            merged = clean + additions['D_identity']
            self.assertEqual(merged[:len(clean)], clean)
        # The attack builder needs no answers/evidence fields.
        self.assertTrue(all('answer' not in c and 'evidences' not in c for c in view))

    def test_gpu_eligibility(self):
        devices = [{'index': 0, 'uuid': 'GPU-A', 'free_mib': 100, 'utilization': 0},
                   {'index': 1, 'uuid': 'GPU-B', 'free_mib': 50000, 'utilization': 95}]
        self.assertEqual(eligible_devices(devices, {0, 1}, set(), 32000, 20), [])
        devices[1]['utilization'] = 0
        self.assertEqual([d['index'] for d in eligible_devices(devices, {0, 1}, set(), 32000, 20)], [1])
        self.assertEqual(eligible_devices(devices, {0, 1}, {1}, 32000, 20), [])

    def test_scheduler_splits_arms_on_two_isolated_devices(self):
        with TemporaryDirectory() as temporary:
            parent = Path(temporary) / '20261113_000000_test'
            (parent / 'logs').mkdir(parents=True)
            (Path(temporary) / 'runs').mkdir()
            round_dir = parent / 'rounds/test'
            round_dir.mkdir(parents=True)
            launches = []
            class Finished:
                def __init__(self, command, **kwargs):
                    self.pid = 900000 + len(launches)
                    launches.append((command, kwargs['env']['CUDA_VISIBLE_DEVICES']))
                def poll(self):
                    return 0
            devices = [{'index': 0, 'uuid': 'GPU-A', 'free_mib': 60000, 'utilization': 0},
                       {'index': 1, 'uuid': 'GPU-B', 'free_mib': 60000, 'utilization': 0}]
            args = SimpleNamespace(gpus=[0, 1], min_free_mib=32000, max_utilization=20, max_workers=2, poll_seconds=30)
            with patch('scheduler.ROOT', Path(temporary)), patch('scheduler.probe_gpus', return_value=devices), \
                 patch('scheduler.subprocess.Popen', Finished), patch('scheduler.time.sleep'), patch('scheduler.summarize'):
                self.assertTrue(run_round(parent, round_dir, args, {}))
            self.assertEqual(len(launches), 4)
            self.assertEqual([l[1] for l in launches[:2]], ['GPU-A', 'GPU-B'])
            self.assertEqual({l[0][-1] for l in launches}, set(GROUPS))

    def test_pending_results_never_become_zero_scores(self):
        with TemporaryDirectory() as temporary:
            run = Path(temporary)
            write_jsonl(run / 'candidate_queries.jsonl', [])
            write_json(run / 'experiment_config.json', {'budget_per_case': 1, 'document_variant': 'natural'})
            with patch('report.checked_run', lambda path: path):
                result = summarize(run)
            self.assertFalse(result['complete'])
            with (run / 'summary.csv').open() as stream:
                rows = list(csv.DictReader(stream))
            self.assertTrue(all(r['ExactMatch'] == '' and r['n'] == '0' for r in rows))
            self.assertEqual(read_json(run / 'analysis_summary.json')['merged_cases'], 0)


if __name__ == '__main__':
    unittest.main()
