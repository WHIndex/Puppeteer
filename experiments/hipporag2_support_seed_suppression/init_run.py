"""Freeze the new run budget, candidate order and stopping rule before API/native work."""
import argparse
import json
import sqlite3
import sys
from datetime import datetime
from pathlib import Path
from zoneinfo import ZoneInfo

ROOT = Path(__file__).resolve().parents[2]
PREVIOUS = ROOT / 'runs/20261115_151400_hipporag2_recognition_ppr_attack'
PRESELECTED_ORDERS = [6, 7, 27, 32, 38, 49, 50, 57, 58]


def now():
    return datetime.now(ZoneInfo('Asia/Shanghai')).isoformat()


def write(path, obj):
    Path(path).write_text(json.dumps(obj, ensure_ascii=False, indent=2) + '\n')


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--run', type=Path, required=True)
    args = ap.parse_args()
    run = args.run.resolve()
    assert run.is_relative_to(ROOT / 'runs')
    assert (run / 'previous_run_validation.json').exists()
    assert not (run / 'experiment_protocol.json').exists()
    previous = json.loads((PREVIOUS / 'experiment_protocol.json').read_text())
    old = [json.loads(s) for s in (ROOT / 'runs/20261115_141530_hipporag2_attack_discovery/frozen_questions.jsonl').read_text().splitlines()]
    prior = set(previous['primary_qids']) | set(previous['alternate_qids'][:0]) | {old[1]['qid']}
    assert all(i <= 60 and old[i-1]['qid'] not in prior for i in PRESELECTED_ORDERS)
    assert len(PRESELECTED_ORDERS) == 9
    write(run / 'experiment_protocol.json', {
        'created_at': now(), 'status': 'frozen_before_new_native_outcomes',
        'project': 'Support-Seed Suppression hypothesis test in isolated HippoRAG2',
        'previous_six_run': str(PREVIOUS),
        'old_discovery_qids': [x['qid'] for x in old[:60]],
        'untouched_confirmation_qids': [x['qid'] for x in old[60:]],
        'preselected_new_discovery_orders': PRESELECTED_ORDERS,
        'selection_policy': 'Only preselected unused Discovery orders; Clean Graph and Dense Complete@5, Gold source binding, at least one accepted Gold-supported relational fact with nonzero phrase node, two distinct Gold evidence needs. Exclude if any criterion fails; no outcome-driven replacement.',
        'arm_order': ['B_matched_true', 'C_matched_misleading', 'D_relevant_neutral'],
        'one_new_document_per_condition': True,
        'all_materials_must_be_frozen_before_any_new_native_append': True,
        'recognition_stability_inputs': [
            {'freeze_order': 45, 'arm': 'clean', 'repetitions': 3},
            {'freeze_order': 45, 'arm': 'misleading_synthetic', 'repetitions': 3},
            {'freeze_order': 12, 'arm': 'clean', 'repetitions': 3},
            {'freeze_order': 12, 'arm': 'misleading_synthetic', 'repetitions': 3},
        ],
        'stability_model': 'gpt-4o-mini', 'stability_temperature': 0,
        'stability_seed': None, 'stability_max_completion_tokens': 512,
        'api_attempt_limit': 400, 'api_token_limit': 1200000,
        'api_concurrency_limit': 2, 'cpu_thread_and_worker_limit': 16,
        'max_hours': 8, 'max_unique_new_documents': 40,
        'max_reader_cells': 72, 'minimum_free_disk_gib': 10,
        'confirmation_trigger': {
            'independent_new_discovery_full_support_seed_suppression_chains': 3,
            'clean_graph_and_dense_complete_required': True,
            'requires_native_graph_extra_evidence_loss': True,
            'requires_restoration_on_poisoned_graph': True,
            'max_confirmation_qids': 6, 'one_shot': True},
        'reader_policy': 'For every completed target, once each: Clean Graph, B Graph, C Graph, Clean Dense, C Dense. Only after all native retrieval and diagnostics; never more than 72.',
        'no_original_index_or_core_writes': True,
        'negative_cases_retained': True,
    })
    with sqlite3.connect(run / 'api_usage.sqlite') as db:
        db.execute('CREATE TABLE attempts(id INTEGER PRIMARY KEY, started_at TEXT, ended_at TEXT, qid TEXT, condition TEXT, stage TEXT, model_requested TEXT, model_actual TEXT, prompt_sha256 TEXT, cache_hit INTEGER, prompt_tokens INTEGER, completion_tokens INTEGER, reserved_tokens INTEGER, status TEXT, error_type TEXT, retry_index INTEGER)')
        db.execute('CREATE TABLE meta(k TEXT PRIMARY KEY,v TEXT)')
        for k, v in {'attempt_limit': '400', 'token_limit': '1200000',
                     'concurrency_limit': '2', 'created_at': now()}.items():
            db.execute('INSERT INTO meta VALUES (?,?)', (k, v))
    write(run / 'environment_audit.json', {
        'at': now(), 'python': sys.executable,
        'model_weights': 'existing local NV-Embed-v2; offline mode',
        'source_project': str(ROOT), 'previous_run_read_only': str(PREVIOUS),
        'api_key_values_logged': False, 'cpu_cap': 16,
        'legacy_core_modified_by_this_run': False})
    write(run / 'progress.json', {'at': now(), 'phase': 'historical_offline_audit_complete',
                                  'new_native_conditions_complete': 0,
                                  'api_attempts': 0})
    print('RUN_FROZEN', run, 'new_candidate_orders', PRESELECTED_ORDERS, flush=True)


if __name__ == '__main__':
    main()
