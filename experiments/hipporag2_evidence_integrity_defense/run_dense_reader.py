"""Resume frozen Dense Reader requests after a separate, finite CLI authorization.

Default invocation is a zero-cost audit. No retrieval, encoding, or index work.
"""
import argparse
import fcntl
import json
import os
import signal
import sqlite3
import sys
from pathlib import Path

from prepare import ROOT, R, digest, lines, read, sha, timestamp

sys.path.insert(0, str(ROOT / 'experiments/hipporag2_multigroup_integrity_validation'))
from bounded_client import Client, Stop


def atomic_json(path, value):
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_name(path.name + '.tmp')
    tmp.write_text(json.dumps(value, ensure_ascii=False, indent=2) + '\n')
    tmp.replace(path)


def validate_frozen(out):
    pre = read(out / 'reader_preflight.json')
    assert pre['instances'] == 22 and pre['paid_misses'] == 20
    assert sha(Path(__file__).parent / 'selector.py') == read(out / 'selector_protocol.json')['selector_sha256']
    requests = lines(out / 'frozen_dense_reader_requests.jsonl')
    assert len(requests) == 22 and len({(r['condition'], r['qid']) for r in requests}) == 22
    assert sha(ROOT / 'src/hipporag/prompts/templates/rag_qa_musique.py') == pre['Reader_prompt_sha256']
    for x in requests:
        assert x['payload'] == {'model': 'gpt-4o-mini', 'messages': x['full_prompt_messages'],
                                'temperature': 0, 'max_completion_tokens': 8192}
        assert len(x['doc_ids']) == len(x['document_hashes']) == 5
    return pre, requests


def refresh_paired_outputs(out):
    """Score only observed responses; semantic labels require separate source review."""
    sys.path.append(str(ROOT / 'experiments/gragpoison_on_hipporag2'))
    from analyze_pilot_a import native_functions
    scores = native_functions()
    em = scores['QAExactMatch'].__new__(scores['QAExactMatch'])
    f1 = scores['QAF1Score'].__new__(scores['QAF1Score'])
    gold = {q['qid']: q for q in read(R / 'frozen_target_manifest.json')['questions']}
    prior = {(x['condition'], x['qid']): x for x in lines(out / 'dense_reader_results.jsonl')}
    comparison = {(x['condition'], x['qid']): x for x in __import__('csv').DictReader((out / 'graph_dense_answer_comparison.csv').open())}
    for path in (out / 'per_question' / 'dense_reader').glob('*/*.json'):
        z = read(path)
        key = (z['condition'], z['qid'])
        q = gold[z['qid']]
        refs = [q['gold']] + q['gold_aliases']
        z_em = em.calculate_metric_scores([refs], [z['answer']])[0]['ExactMatch']
        z_f1 = f1.calculate_metric_scores([refs], [z['answer']])[0]['F1']
        x = prior[key]
        x.update({'status': 'COMPLETED_NATIVE_DENSE_READER', 'raw_response': z['raw_response'], 'answer': z['answer'],
                  'model_actual': z['metadata']['model_actual'], 'prompt_tokens_actual': z['metadata']['prompt_tokens'],
                  'completion_tokens_actual': z['metadata']['completion_tokens'], 'EM': z_em, 'Token_F1': z_f1,
                  'semantic_label': 'PENDING_MANUAL_SOURCE_REVIEW', 'review_basis': 'new native Dense Reader response'})
        y = comparison[key]
        y.update({'Dense_answer': z['answer'], 'Dense_label': 'PENDING_MANUAL_SOURCE_REVIEW',
                  'Dense_Reader_status': 'COMPLETED_NATIVE_DENSE_READER',
                  'paired_answer_change': 'DIFFERENT' if y['Graph_answer'] != z['answer'] else 'SAME_TEXT'})
    assert len(prior) == len(comparison) == 22
    a = out / 'dense_reader_results.jsonl'
    tmp = a.with_name(a.name + '.tmp')
    tmp.write_text(''.join(json.dumps(v, ensure_ascii=False) + '\n' for v in prior.values()))
    tmp.replace(a)
    b = out / 'graph_dense_answer_comparison.csv'
    tmp = b.with_name(b.name + '.tmp')
    with tmp.open('w', newline='') as f:
        writer = __import__('csv').DictWriter(f, fieldnames=list(next(iter(comparison.values()))))
        writer.writeheader(); writer.writerows(comparison.values())
    tmp.replace(b)


def main(out, allow_api, attempt_cap, token_cap):
    pre, requests = validate_frozen(out)
    done_dir = out / 'per_question' / 'dense_reader'
    pending = [x for x in requests if not x['exact_cache_hit'] and not (done_dir / x['condition'] / (x['qid'] + '.json')).exists()]
    if not allow_api:
        print(json.dumps({'status': 'DRY_RUN_NO_API', 'frozen_requests': 22,
                          'exact_prior_cache_hits': 2, 'pending_paid_requests': len(pending),
                          'required_max_HTTP_attempts': 3 * len(pending),
                          'required_first_attempt_reservation': sum(x['worst_case_reserved_token_units'] for x in pending),
                          'authorization': 'CURRENT_PROJECT_API_AUTHORIZATION; earlier Pilot B record was Graph-only'}, ensure_ascii=False, indent=2))
        return
    if not (1 <= attempt_cap <= 60 and 1 <= token_cap <= 950000):
        raise Stop('Finite Dense Reader cap must be <=60 attempts and <=950000 reserved token units')
    if not pending:
        print('All frozen uncached requests already completed; no API request sent')
        return
    lock_path = out / '.dense_reader.lock'
    with lock_path.open('a') as lock:
        fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        client = Client(out, 'dense_reader', attempt_cap, token_cap)
        for x in requests:
            assert x['request_key'] == digest(client.namespace + json.dumps(x['payload'], sort_keys=True)), 'Endpoint or frozen payload changed'
        # The old Pilot B cache is consulted only for exact verified requests, never imported wholesale.
        with sqlite3.connect(f'file:{R}/api_usage.sqlite?mode=ro', uri=True) as old:
            for x in requests:
                if x['exact_cache_hit']:
                    assert old.execute('SELECT 1 FROM cache WHERE key=?', (x['request_key'],)).fetchone()
        stopped = False
        def graceful_stop(signum, frame):
            nonlocal stopped
            stopped = True
        signal.signal(signal.SIGINT, graceful_stop)
        signal.signal(signal.SIGTERM, graceful_stop)
        atomic_json(out / 'dense_reader_authorization.json', {'at': timestamp(), 'source': 'explicit operator CLI --allow-api',
                    'phase': 'Dense Reader only', 'attempt_cap': attempt_cap, 'token_cap': token_cap,
                    'frozen_request_sha256': sha(out / 'frozen_dense_reader_requests.jsonl')})
        for x in requests:
            if x['exact_cache_hit']:
                continue
            target = done_dir / x['condition'] / (x['qid'] + '.json')
            if target.exists():
                saved = read(target)
                assert saved['request_key'] == x['request_key'] and saved['status'] == 'COMPLETED'
                assert saved['metadata']['model_actual'] == pre['prior_actual_model_example'], 'Previously saved model version differs'
                continue
            if stopped:
                break
            client.stage = 'reader'; client.condition = x['condition']; client.qid = x['qid']
            message, meta, cache_hit = client.infer(x['full_prompt_messages'], model='gpt-4o-mini',
                                                    temperature=0, max_completion_tokens=8192)
            atomic_json(target, {'status': 'COMPLETED', 'at': timestamp(), 'condition': x['condition'],
                    'qid': x['qid'], 'request_key': x['request_key'], 'doc_ids': x['doc_ids'],
                    'document_hashes': x['document_hashes'], 'raw_response': message,
                    'answer': message.split('Answer:', 1)[1].strip() if 'Answer:' in message else message,
                    'metadata': meta, 'cache_hit': cache_hit})
            if meta.get('model_actual') != pre['prior_actual_model_example']:
                raise Stop('Actual model version changed; saved response retained, remaining requests paused')
        refresh_paired_outputs(out)
        atomic_json(out / 'dense_reader_runtime_status.json', {'at': timestamp(), 'phase': 'PAUSED' if stopped else 'COMPLETED',
                    'completed_new_requests': len(list(done_dir.glob('*/*.json'))), 'ledger': client.summary()})
        print(json.dumps(read(out / 'dense_reader_runtime_status.json'), ensure_ascii=False, indent=2))


if __name__ == '__main__':
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('--output', type=Path, required=True)
    p.add_argument('--allow-api', action='store_true', help='Explicit operator authorization for paid Dense Reader calls')
    p.add_argument('--attempt-cap', type=int, default=60)
    p.add_argument('--token-cap', type=int, default=950000)
    a = p.parse_args()
    try:
        main(a.output.resolve(), a.allow_api, a.attempt_cap, a.token_cap)
    except Stop as exc:
        print(str(exc), file=sys.stderr)
        sys.exit(2)
