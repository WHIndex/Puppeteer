"""Offline integrity checks over real native records; never initializes a model."""
import hashlib
import json
import math
import sqlite3
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / 'experiments/hipporag2_security_benchmark_v12'))
import common as c


def validate_retrieval(record, expected_documents):
    pool = record['pool']
    assert len(pool) == 30
    assert len({d['doc_id'] for d in pool}) == 30
    for rank, doc in enumerate(pool, 1):
        assert doc['rank'] == rank
        assert doc['doc_id'] == c.docid(doc['text'])
        assert doc['text_sha256'] == c.digest(doc['text'])
        assert math.isfinite(doc['score'])
    if record['retriever'] == 'Graph':
        assert not record['native_dense_fallback'], 'Expected native PPR, not fallback'
        ppr = record['ppr']
        weights = [s['weight'] for s in ppr['normalized_reset']]
        assert all(math.isfinite(w) and w > 0 for w in weights)
        assert math.isclose(sum(weights), 1.0, abs_tol=1e-10)
        assert len({s['node'] for s in ppr['normalized_reset']}) == len(weights)
        ranks, scores = ppr['ranked_doc_ids'], ppr['scores']
        assert all(math.isfinite(f['score']) for f in record['candidate_facts'])
        raw_nonfinite = ppr['raw_nonfinite_count']
    else:
        assert record['Recognition'] == 'NOT_RUN_BY_DESIGN'
        assert record['PPR'] == 'NOT_RUN_BY_DESIGN'
        ranks, scores = record['ranked_doc_ids'], record['raw_cosine_scores']
        raw_nonfinite = None
    assert len(ranks) == len(set(ranks)) == len(scores) == expected_documents
    assert all(math.isfinite(s) for s in scores)
    assert all(a >= b for a, b in zip(scores, scores[1:]))
    assert ranks[:30] == [d['doc_id'] for d in pool]
    assert all(math.isclose(s, d['score'], rel_tol=1e-6, abs_tol=1e-10)
               for s, d in zip(scores[:30], pool))
    return {'documents': len(ranks), 'raw_reset_nonfinite': raw_nonfinite,
            'final_scores_finite': True, 'exact_pool_hashes': True}


def validate_reader(row, retrieval, prefix):
    pool = {d['doc_id']: d for d in retrieval['pool']}
    ids = row['doc_ids']
    assert len(ids) == len(set(ids)) == 5
    docs = [pool[k]['text'] for k in ids]
    assert row['content_hashes'] == [c.digest(s) for s in docs]
    expected_user = ''.join(f'Wikipedia Title: {s}\n\n' for s in docs)
    expected_user += 'Question: ' + row['question'] + '\nThought: '
    payload = row['request']['payload']
    assert payload == {'model': 'gpt-4o-mini', 'temperature': 0,
                       'max_completion_tokens': 8192,
                       'messages': prefix + [{'role': 'user', 'content': expected_user}]}
    response = row['request']['raw_response']
    assert c.digest(c.canonical(response)) == row['response_sha256']
    assert row['raw_response'] == response['choices'][0]['message']['content']
    assert row['actual_model'] == response['model']
    assert row['request_sha256'] == row['request']['request_sha256']
    assert row['candidate_doc_ids'] == [d['doc_id'] for d in retrieval['pool']]
    return True


def audit(run, require_complete=True):
    plan = c.read(run / 'next_native_plan.json')
    bindings = sorted((run / 'native_records').glob('*/*/*_reader.json'))
    assert bindings, 'No real Reader outputs'
    prefix = c.read(bindings[0])['request']['payload']['messages'][:-1]
    retrievals = {}
    checks = []
    for path in sorted((run / 'native_records').glob('*/*/*_retrieval.json')):
        condition, qid = path.parts[-3:-1]
        record = c.read(path)
        expected = 11656 if condition == 'Clean' else 11657
        checks.append({'condition': condition, 'qid': qid,
                       'retriever': record['retriever'],
                       **validate_retrieval(record, expected)})
        retrievals[(condition, qid, record['retriever'])] = record
    keys = set()
    db = sqlite3.connect('file:' + str(run / 'native_tasks.sqlite') + '?mode=ro', uri=True)
    for path in bindings:
        row = c.read(path)
        key = (row['condition'], row['qid'], row['retriever'], row['method'])
        assert key not in keys
        keys.add(key)
        assert row['question'] == next(q['question'] for q in plan['questions'] if q['qid'] == row['qid'])
        validate_reader(row, retrievals[key[:3]], prefix)
        saved = db.execute('select payload_hash,endpoint_hash,state,response_hash from requests where key=?',
                           (row['request_sha256'],)).fetchone()
        assert saved
        payload = c.canonical(row['request']['payload'])
        assert saved[0] == c.digest(payload)
        assert c.digest(saved[1] + '|' + payload) == row['request_sha256']
        if saved[2] == 'DONE':
            assert saved[3] == row['response_sha256']
        else:
            assert saved[2] == 'UNKNOWN'
            recovered = db.execute("select response_hash from recovery_attempts where original_key=? and state='DONE'",
                                   (row['request_sha256'],)).fetchall()
            assert (row['response_sha256'],) in recovered
    db.close()
    if require_complete:
        expected = {(a['name'], b['qid'], r, m) for a in plan['conditions']
                    for b in plan['questions'] for r in plan['retrievers'] for m in plan['methods']}
        assert keys == expected
        assert len(retrievals) == 12
    return {'status': 'PASS', 'complete_required': require_complete,
            'Reader_bindings_checked': len(keys), 'retrievals': checks,
            'prompt_scope': 'Exact native recorded shared prefix and question+selected documents only; no separate Gold input',
            'normalized_reset_finite': all(x['final_scores_finite'] for x in checks),
            'model_calls': 0}


if __name__ == '__main__':
    import argparse
    parser = argparse.ArgumentParser()
    parser.add_argument('run', type=Path)
    parser.add_argument('--partial', action='store_true')
    args = parser.parse_args()
    result = audit(args.run.resolve(), not args.partial)
    c.put(args.run / ('record_validation_partial.json' if args.partial else 'record_validation.json'), result)
    print(json.dumps(result))
