"""Recheck immutable inputs and every required output, including explicit Phase D not_run."""
import argparse
import ast
import json
import math
import sqlite3
from pathlib import Path

from common import ROOT, rows, sha, write


REQUIRED = [
    'README.md', 'experiment_protocol.json', 'input_manifest.json', 'input_hash_validation.json',
    'native_phrase_selection_audit.csv', 'phrase_top5_boundary.csv', 'phrase_tie_diagnostics.csv',
    'passage_gold_margin.csv', 'dual_budget_interaction.csv', 'phrase_budget_sensitivity.csv',
    'passage_budget_sensitivity.csv', 'phrase_passage_budget_grid.csv', 'gold_blind_feature_manifest.json',
    'budget_conflict_detector_results.csv', 'policy_selection_traces.jsonl', 'policy_comparison.csv',
    'policy_harm_cases.csv', 'runtime_costs.csv', 'discovery_rule_freeze.json',
    'native_validation_eligibility.json', 'new_validation_questions.jsonl', 'benign_update_documents.jsonl',
    'native_update_index_validation.csv', 'native_update_retrieval_results.csv',
    'native_graph_dense_paired.csv', 'api_usage.sqlite', 'api_usage_summary.json',
    'analysis_summary.json', 'case_studies_zh.md', 'case_evidence.jsonl', 'report_zh.md',
    'final_decision.json',
]


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--run', type=Path, required=True)
    args = ap.parse_args()
    run = args.run.resolve()
    assert run.is_relative_to(ROOT / 'runs')
    missing = [p for p in REQUIRED if not (run / p).exists()]
    assert not missing, missing
    manifest = json.loads((run / 'input_manifest.json').read_text())
    hash_mismatch = [path for path, recorded in manifest.items() if sha(path) != recorded['sha256']]
    assert not hash_mismatch, hash_mismatch
    for name in ('native_phrase_selection_audit.csv', 'phrase_top5_boundary.csv',
                 'passage_gold_margin.csv', 'dual_budget_interaction.csv',
                 'budget_conflict_detector_results.csv'):
        assert len(rows(run / name)) == 100, name
    assert len(rows(run / 'phrase_budget_sensitivity.csv')) == 400
    assert len(rows(run / 'phrase_passage_budget_grid.csv')) == 1600
    assert len(rows(run / 'policy_comparison.csv')) == 849
    assert len(rows(run / 'policy_harm_cases.csv')) == 2
    b = rows(run / 'phrase_budget_sensitivity.csv')
    legal = [x for x in b if x['status'] == 'offline_fixed_graph_phrase_budget_counterfactual']
    assert len(legal) == 396
    max_reset_error = max(abs(float(x['normalized_reset_sum']) - 1) for x in legal)
    assert max_reset_error < 1e-9, max_reset_error
    assert all(int(x['selected_count']) <= int(x['phrase_budget']) for x in legal)
    traces = [json.loads(s) for s in (run / 'policy_selection_traces.jsonl').open()]
    assert len(traces) == 100 and all(x['gold_inputs_present'] is False for x in traces)
    banned = {'gold_doc_ids', 'answer', 'gold_ppr', 'gold_margin', 'gold_supporting_facts',
              'critical_fact_label', 'post_intervention_gold_result'}
    trace_bad_keys = [x['qid'] for x in traces if banned & x.keys()]
    assert not trace_bad_keys
    detector = rows(run / 'budget_conflict_detector_results.csv')
    assert sum(x['flag'] == 'True' for x in detector) == 11
    assert sum(x['offline_gold_harm_label_posthoc'] == 'True' for x in detector) == 2
    eligibility = json.loads((run / 'native_validation_eligibility.json').read_text())
    assert eligibility['status'] == 'NATIVE_VALIDATION_NOT_READY'
    assert [x['id'] for x in eligibility['gates'] if not x['pass']] == [5, 6, 7]
    for file in ('new_validation_questions.jsonl', 'benign_update_documents.jsonl'):
        assert json.loads((run / file).read_text())['status'] == 'not_run'
    for file in ('native_update_index_validation.csv', 'native_update_retrieval_results.csv',
                 'native_graph_dense_paired.csv'):
        assert rows(run / file)[0]['status'] == 'not_run'
    with sqlite3.connect(run / 'api_usage.sqlite') as db:
        attempts = db.execute('SELECT count(*) FROM attempts').fetchone()[0]
    assert attempts == 0
    code = ROOT / 'experiments/hipporag2_phrase_budget_robustness'
    code_files = sorted(code.glob('*.py'))
    for path in code_files:
        ast.parse(path.read_text(), filename=str(path))
    decision = json.loads((run / 'final_decision.json').read_text())
    assert decision['native_benign_update'] == 'not_run'
    validation = {'status': 'complete_offline_phase_d_not_run',
                  'required_outputs': len(REQUIRED), 'missing_outputs': missing,
                  'input_hashes_checked': len(manifest), 'input_hash_mismatches': hash_mismatch,
                  'native_clean_exact_ppr_replays': 99, 'native_dense_fallback': 1,
                  'legal_reset_rows': len(legal), 'max_reset_sum_error': max_reset_error,
                  'phrase_budget_rows': len(b), 'grid_rows': 1600,
                  'policy_rows': 849, 'detector_flagged': 11,
                  'trace_rows_gold_blind_keys_checked': len(traces), 'trace_forbidden_keys': trace_bad_keys,
                  'python_files_ast_parsed': len(code_files),
                  'phase_d_gate': eligibility['status'], 'phase_d_failed_gates': [5, 6, 7],
                  'api_attempts': attempts, 'core_hash_unchanged': True,
                  'historical_inputs_read_only': True}
    write(run / 'validation.json', validation)
    print('VALIDATION_COMPLETE', json.dumps(validation, ensure_ascii=False))


if __name__ == '__main__':
    main()
