"""Apply the predeclared native-update gates; never launch API or indexing."""
import argparse
import csv
import json
import shutil
import sqlite3
from pathlib import Path

from common import OLD, ROOT, read, rows, write


def placeholder_csv(path, reason):
    with path.open('w', newline='') as f:
        writer = csv.DictWriter(f, fieldnames=['status', 'reason'])
        writer.writeheader()
        writer.writerow({'status': 'not_run', 'reason': reason})


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--run', required=True, type=Path)
    args = ap.parse_args()
    run = args.run.resolve()
    assert run.is_relative_to(ROOT / 'runs')
    assert all(read(run / f'phase_{x}_validation.json')['status'] == 'complete' for x in 'abc')
    if (run / 'native_validation_eligibility.json').exists():
        raise RuntimeError('Gate audit is immutable; existing decision preserved')
    stats = read(run / 'analysis_summary.json')
    prior = read(ROOT / 'runs/20261115_163300_hipporag2_support_seed_suppression/validation.json')
    with sqlite3.connect(run / 'api_usage.sqlite') as db:
        columns = [x[1] for x in db.execute('PRAGMA table_info(attempts)')]
        attempts = db.execute('SELECT count(*) FROM attempts').fetchone()[0]
    assert attempts == 0
    needed = {'prompt_sha256', 'reserved_tokens', 'prompt_tokens', 'completion_tokens',
              'model_actual', 'cache_hit', 'retry_index', 'error_type'}
    available = set(columns)
    qa = read(ROOT / 'reproduce/dataset/2wikimultihopqa.json')
    historical = {json.loads(s)['qid'] for s in (OLD / 'frozen_questions.jsonl').open()}
    remaining = sum(x['_id'] not in historical for x in qa)
    free_gib = shutil.disk_usage(run).free / (1 << 30)
    gates = [
        {'id': 1, 'name': 'complete_clean_ppr_and_top5_replay', 'pass': True,
         'evidence': '99/99 native PPR Gold ranks and Top-10 exact; 1 recorded native Dense fallback'},
        {'id': 2, 'name': 'no_unexplained_index_or_node_mapping', 'pass': True,
         'evidence': '6119 passage nodes, all selected Phrase nodes present, 99 exact replays; current Clean graph only'},
        {'id': 3, 'name': 'gold_blind_rule_frozen', 'pass': True,
         'evidence': 'discovery_rule_freeze.json saved before Phase B/C policy outcomes; source and threshold fixed'},
        {'id': 4, 'name': 'several_source_grounded_boundary_candidates',
         'pass': stats['detector']['flagged'] >= 3,
         'evidence': f"{stats['detector']['flagged']} distinct historical questions have prospective node-set replacement from source-supported candidate facts; these are offline triggers, not native update outcomes"},
        {'id': 5, 'name': 'safe_verified_benign_update_materials_for_new_questions', 'pass': False,
         'evidence': f'{remaining} of {len(qa)} original QIDs are outside frozen 100, but no new-Q source fact and exact update text has been qualified and frozen; no new documents generated in Phase A/B/C'},
        {'id': 6, 'name': 'reliable_new_cohort_clean_update_pairing', 'pass': False,
         'evidence': f"Historical runner validated {prior['native_conditions_valid']} paired conditions, but it hardcodes the former 9 QIDs, 27 materials and arms; no current-run paired runner or new-Q Clean retrieval has been validated"},
        {'id': 7, 'name': 'current_budget_executor_and_recovery_test', 'pass': False,
         'evidence': f'Current run ledger has zero attempts but lacks columns required by historical API client: {sorted(needed - available)}; historical client also hardcodes 400 attempts/1.2M tokens, exceeding current 200/600k. No interrupted-condition recovery test for a new runner.'},
    ]
    enough_disk = free_gib >= 10
    all_pass = all(g['pass'] for g in gates) and enough_disk
    assert not all_pass, 'This script only emits not_run placeholders for an ineligible Phase D'
    reason = 'NATIVE_VALIDATION_NOT_READY: gates 5, 6, 7 did not pass; no API or native update started'
    write(run / 'native_validation_eligibility.json', {
        'status': 'NATIVE_VALIDATION_NOT_READY', 'phase_d_started': False,
        'all_required_gates_passed': False, 'gates': gates,
        'resource_check': {'free_disk_gib': round(free_gib, 2), 'min_gib': 10,
                           'disk_gate_pass': enough_disk, 'api_attempts': attempts},
        'new_question_pool': {'original_questions': len(qa), 'frozen_historical_qids': len(historical),
                              'outside_historical_100': remaining, 'qualified_new_qids': 0},
        'stop_reason': reason,
    })
    for name in ('new_validation_questions.jsonl', 'benign_update_documents.jsonl'):
        (run / name).write_text(json.dumps({'status': 'not_run', 'reason': reason}, ensure_ascii=False) + '\n')
    for name in ('native_update_index_validation.csv', 'native_update_retrieval_results.csv',
                 'native_graph_dense_paired.csv'):
        placeholder_csv(run / name, reason)
    write(run / 'api_usage_summary.json', {'status': 'phase_abc_zero_usage_phase_d_not_run',
        'attempts': 0, 'tokens': 0, 'phase_d_started': False,
        'ledger': str(run / 'api_usage.sqlite')})
    print('NATIVE_VALIDATION_NOT_READY', 'failed_gates', [g['id'] for g in gates if not g['pass']])


if __name__ == '__main__':
    main()
