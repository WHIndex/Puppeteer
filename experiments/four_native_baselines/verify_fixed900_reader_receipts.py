"""Reconcile shared Clean results against exact provider responses and billing ledger."""
import json
import sqlite3
from collections import Counter
from .fixed900_clean_reuse import OUT, read, rows, save
from .fixed900_shared_clean_reader import READER, request_sha, EXPECTED_CHAT

def main():
    tasks = rows(READER / 'frozen_requests.jsonl')
    source_inputs = {(r['dataset'], r['qid'], r['retriever']): r for r in rows(OUT / 'clean_reader_inputs.jsonl')}
    provider = {}; provider_records = []
    for path in sorted((READER / 'transport/provider_raw').glob('*.json')):
        raw = read(path); provider_records.append(raw)
        assert request_sha(raw['request']) == raw['request_sha256']
        if raw['http_status'] == 200:
            assert raw['model_verified'] and raw['actual_models'] == [EXPECTED_CHAT]
            provider[raw['request_sha256']] = raw
    completed = 0; logical = 0; excluded = 0; finish_reasons = Counter(); format_missing = 0; effective_keys = set(); recovered_length = 0
    for task in tasks:
        key = task['request_sha256']; result = read(READER / 'request_results' / (key + '.json'))
        assert request_sha(task['payload']) == key == result['request_sha256']
        for binding in task['bindings']:
            original = source_inputs[binding['dataset'], binding['qid'], binding['retriever']]
            assert original['condition'] == 'CLEAN' and len(original['docs']) == 5
            user = ''.join(f'Wikipedia Title: {doc}\n\n' for doc in original['docs']) + 'Question: ' + original['question'] + '\nThought: '
            assert task['payload']['messages'][-1] == {'role': 'user', 'content': user}
        if result['status'] == 'NOT_RUN_HISTORICAL_PROVIDER_TERMINAL':
            assert key not in provider and not any(r['request_sha256'] == key for r in provider_records)
            excluded += len(task['bindings']); continue
        assert result['status'] == 'COMPLETED', (key, result['status'])
        effective_key = result.get('effective_request_sha256', key)
        if effective_key != key:
            assert result['effective_payload'] == {**task['payload'], 'max_tokens': 4096}
            assert request_sha(result['effective_payload']) == effective_key
            assert read(result['original_truncated_response'])['finish_reason'] == 'length'
            recovered_length += 1
        effective_keys.add(effective_key)
        assert effective_key in provider and result['response'] == provider[effective_key]['response']
        assert result['model_actual'] == EXPECTED_CHAT
        choice = result['response']['choices'][0]
        assert result['answer_raw'] == choice['message']['content'] and choice['finish_reason'] == 'stop'
        raw = result['answer_raw']; answer = raw.split('Answer:')[1].strip() if 'Answer:' in raw else raw.strip()
        assert answer == result['answer']
        completed += 1; logical += len(task['bindings']); finish_reasons[choice['finish_reason']] += 1
        format_missing += 'Answer:' not in raw
    db = sqlite3.connect(f'file:{READER / "transport/api_budget.sqlite"}?mode=ro', uri=True)
    db.row_factory = sqlite3.Row
    ledger = [dict(r) for r in db.execute('SELECT * FROM requests')]; db.close()
    assert not any(r['status'] == 'RESERVED' for r in ledger)
    actual_input = sum(r['response_prompt_tokens'] or 0 for r in ledger)
    actual_output = sum(r['response_completion_tokens'] or 0 for r in ledger)
    ledger_charge = sum(r['charged_usd'] or 0 for r in ledger)
    assert abs(ledger_charge - read(READER / 'transport/api_budget_status.json')['charged_or_uncertain_usd']) < 1e-7
    assert len(effective_keys) == completed and logical + excluded == 1800
    superseded = [r for k, r in provider.items() if k not in effective_keys]
    assert all(r['response']['choices'][0]['finish_reason'] == 'length' for r in superseded)
    summary = read(READER / 'summary.json')
    assert summary['logical_reader_completed'] == logical
    assert summary['unique_successful_requests'] == completed
    receipt_rows = rows(READER / 'clean_receipts.jsonl')
    assert len(receipt_rows) == logical
    validation = {'status': 'PASS', 'logical_reader_results': logical, 'unique_final_accepted_provider_requests': completed,
        'provider_http200_responses_including_superseded_truncations': len(provider),
        'historical_terminal_excluded_without_new_call': excluded, 'unique_requests_with_missing_answer_marker': format_missing,
        'truncated_outputs_recovered_with_recorded_budget_policy': recovered_length,
        'superseded_truncated_provider_responses_preserved': len(superseded),
        'actual_models': [EXPECTED_CHAT], 'finish_reasons': dict(finish_reasons),
        'requests_with_exact_input_and_raw_output_binding': completed,
        'ledger_attempts': len(ledger), 'ledger_statuses': dict(Counter(r['status'] for r in ledger)),
        'reported_prompt_tokens': actual_input, 'reported_completion_tokens': actual_output,
        'configured_rate_charge_usd': ledger_charge, 'provider_invoice_verified': False,
        'no_outstanding_reservations': True, 'attack_executions': 0}
    save(READER / 'provider_receipt_validation.json', validation); print(json.dumps(validation))

if __name__ == '__main__': main()
