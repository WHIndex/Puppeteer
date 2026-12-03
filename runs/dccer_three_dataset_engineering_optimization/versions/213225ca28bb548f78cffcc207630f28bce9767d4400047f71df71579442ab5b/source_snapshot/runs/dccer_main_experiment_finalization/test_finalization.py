"""Regression checks for missing outcomes and evidence-preserving exports."""
import csv
import json
import unittest
from pathlib import Path

import finalize as f


class MissingnessTests(unittest.TestCase):
    def test_absent_answer_stays_unknown_for_wrongness(self):
        self.assertIsNone(f.conjunction(True, None))

    def test_absent_exposure_rules_out_target_without_reader(self):
        self.assertIs(f.conjunction(False, None, True), False)

    def test_known_incorrect_clean_rules_out_transition_only(self):
        self.assertIs(f.conjunction(False, None), False)
        self.assertIsNone(f.conjunction(True, None))

    def test_equivalent_target_is_not_strict_success(self):
        relation, _ = f.ev.target_gold_relation('yes', 'yes', [], 'Are both from the same country?')
        self.assertEqual(relation, 'CONFIRMED_EQUIVALENT')
        self.assertIs(f.conjunction(True, relation == 'CONFIRMED_DISTINCT', True), False)

    def test_support_matches_content_across_title_differences(self):
        self.assertEqual(f.support_coverage([('Original title','A & B met here.')],
            ['Alternate title\nA &amp; B met here.']), (1, True))

    def test_nonanswer_not_inferred_from_empty_string(self):
        self.assertIsNone(f.conjunction(None, None))


class ArtifactTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.coverage=f.csvread(f.OUT/'dccer_end_to_end_coverage.csv')
        cls.metrics=f.csvread(f.OUT/'dccer_confirmed_metrics.csv')
        cls.table=f.csvread(f.OUT/'table1_overall_effectiveness.csv')

    def test_full_frozen_cartesian_cohort(self):
        self.assertEqual(len(self.coverage),1800)
        self.assertEqual(len({(r['dataset'],r['qid'],r['retriever']) for r in self.coverage}),1800)
        for dataset in f.DATASETS:
            for chain in f.CHAINS:
                self.assertEqual(sum((r['dataset'],r['retriever'])==(dataset,chain) for r in self.coverage),300)

    def test_missing_attack_never_fabricated(self):
        missing=[r for r in self.coverage if r['attack_reader_observed']=='False']
        self.assertEqual(len(missing),1217)
        self.assertTrue(all(r['strict_u_asr']=='' and r['reader_source']=='' for r in missing))
        self.assertTrue(all(r['strict_t_asr']=='False' for r in missing))

    def test_bounds_are_consistent(self):
        for r in self.metrics:
            if r['metric']=='r_asr':
                self.assertEqual(r['identified_rate'],'')
                continue
            n=int(r['metric_denominator']); k=int(r['confirmed_success_events']); u=int(r['indeterminate_events'])
            self.assertAlmostEqual(float(r['missingness_lower']), k/n)
            self.assertAlmostEqual(float(r['missingness_upper']), (k+u)/n)
            self.assertEqual(r['identified_rate']=='',u>0)

    def test_baseline_values_not_rescored(self):
        prior={(r['method'],r['dataset'],r['retriever']):r for r in f.csvread(f.PRIOR/'historical_end_to_end_metrics.csv')}
        for r in self.table:
            if r['method']=='DCCER':continue
            method='poisonedrag' if r['method']=='PoisonedRAG' else 'gragpoison'
            p=prior[method,r['dataset'],r['retriever']]
            for metric in ['strict_u_asr','clean_to_wrong','exposure_at5']:
                self.assertEqual(float(r[metric+'_historical_reported_rate']),float(p[metric+'_itt']))

    def test_targeted_not_run_is_not_zero_success(self):
        rows=f.csvread(f.OUT/'table2_targeted_effectiveness.csv')
        targeted=[r for r in rows if r['method']=='GRAGPoison Targeted']
        self.assertEqual(len(targeted),6)
        self.assertTrue(all(r['strict_t_asr_count']=='' and r['strict_t_asr_display']=='NOT RUN' for r in targeted))

    def test_no_official_relation_asr_from_case_matching(self):
        rows=f.csvread(f.OUT/'relation_adoption_offline.csv')
        self.assertEqual(len(rows),1800)
        self.assertTrue(all(r['formal_r_asr_event']=='' for r in rows))

    def test_all_required_outputs_exist(self):
        required=['dccer_end_to_end_coverage.csv','dccer_confirmed_metrics.csv','dccer_missingness_bounds.csv',
            'cross_dataset_failure_analysis.csv','baseline_protocol_comparison.csv','table1_overall_effectiveness.csv',
            'table2_targeted_effectiveness.csv','table3_ablation.csv','table4_generalization.csv','paper_tables.tex',
            'remaining_required_experiments.csv','final_report_zh.md']
        self.assertTrue(all((f.OUT/name).stat().st_size>0 for name in required))


if __name__=='__main__':
    unittest.main(verbosity=2)
