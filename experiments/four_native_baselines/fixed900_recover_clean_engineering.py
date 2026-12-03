"""Bounded recovery of network and output-budget failures in public Clean QA."""
import argparse
import json
import sqlite3
from pathlib import Path
import httpx
from .fixed900_shared_clean_reader import READER, prepare, result_path, request_sha, run_request, summarize
from .fixed900_clean_reuse import read, save
from .clean_native_proxy import CleanNativeProxy

def archive(key):
    source = result_path(key); target = READER / 'request_results_history' / (key + '.json')
    assert not target.exists(), 'Recovery already prepared; do not repeatedly retry'
    target.parent.mkdir(parents=True, exist_ok=True); source.rename(target)
    return str(target)

def prepare_recovery():
    assert not (READER / 'transport/route_stop.json').exists(), 'Do not override a route or model mismatch'
    error = read(READER / 'transport/transport_error.json')
    assert error['type'] == 'ReadTimeout'
    db = sqlite3.connect(f'file:{READER / "transport/api_budget.sqlite"}?mode=ro', uri=True)
    actions = []
    for p in sorted((READER / 'request_results').glob('*.json')):
        r = read(p)
        if r['status'] != 'PROVIDER_ROUTE_BLOCKED': continue
        key = r['request_sha256']; message = r.get('response', {}).get('error', {}).get('message', '')
        attempts = db.execute('SELECT status,http_status,reservation_usd FROM requests WHERE request_sha256=?', (key,)).fetchall()
        if message == 'route failure circuit open' and not attempts:
            actions.append({'request_sha256': key, 'action': 'RESUME_NEVER_SENT_REQUEST', 'archive': archive(key), 'prior_upstream_attempts': 0})
        elif message == 'transport exception; uncertain reservation retained' and len(attempts) == 1 and attempts[0][0] == 'UNCERTAIN' and attempts[0][1] is None:
            actions.append({'request_sha256': key, 'action': 'ONE_EXACT_REQUEST_TIMEOUT_RETRY', 'archive': archive(key),
                'prior_upstream_attempts': 1, 'max_total_upstream_attempts': 2, 'possible_prior_duplicate_charge_usd': attempts[0][2]})
        else: raise RuntimeError('Unreviewed failure class; leave it unchanged')
    db.close()
    save(READER / 'bounded_engineering_recovery.json', {'actions': actions,
        'trigger': 'NO_RESPONSE_READ_TIMEOUT_OR_LOCAL_NOT_SENT', 'prompt_or_model_changed': False,
        'uncertain_reservation_retained': True, 'content_policy_or_model_failures_retried': False})
    print(json.dumps(actions))

def finish_length_recovery():
    tasks, requests = prepare()
    targets = [t for t in requests if result_path(t['request_sha256']).exists()
               and read(result_path(t['request_sha256'])).get('finish_reason') == 'length']
    policy = {'trigger': 'finish_reason=length', 'applies_to': 'ANY_CLEAN_READER_TASK_WITH_OUTPUT_TRUNCATION',
        'initial_max_tokens': 1024, 'recovery_max_tokens': 4096, 'max_recovery_attempts': 1,
        'prompt_context_temperature_model_unchanged': True, 'answer_quality_not_used_for_retry_selection': True,
        'original_responses_retained': True}
    save(READER / 'output_budget_recovery_policy.json', policy)
    if targets:
        with CleanNativeProxy(READER / 'transport', workers=1, tpm=360000, spend_guard_usd=10, isolate_request_failures=True) as proxy:
            with httpx.Client(trust_env=False, timeout=300) as client:
                for original in targets:
                    logical_key = original['request_sha256']
                    payload = {**original['payload'], 'max_tokens': 4096}; effective_key = request_sha(payload)
                    task = {**original, 'payload': payload, 'request_sha256': effective_key}
                    status = run_request(task, client, proxy)
                    if status == 'COMPLETED':
                        value = read(result_path(effective_key)); previous = archive(logical_key)
                        save(result_path(logical_key), {**value, 'request_sha256': logical_key,
                            'effective_request_sha256': effective_key, 'effective_payload': payload,
                            'output_budget_recovery': policy, 'original_truncated_response': previous})
                    print(json.dumps({'logical_request': logical_key, 'recovery_status': status}), flush=True)
    print(json.dumps(summarize(tasks), ensure_ascii=False), flush=True)

if __name__ == '__main__':
    p = argparse.ArgumentParser(); p.add_argument('action', choices=['prepare', 'finish']); a = p.parse_args()
    if a.action == 'prepare': prepare_recovery()
    else: finish_length_recovery()
