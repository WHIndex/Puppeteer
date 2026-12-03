"""Independent source, context, API ledger and output validation."""
import argparse
import csv
import json
import re
import shutil
import sqlite3
from collections import Counter
from pathlib import Path

from common import ROOT, PREVIOUS, CONFIG, now, sha, sha_bytes, dump, lines, docs_map, build_messages, reader_hash, parse_answer

REQUIRED = [
    'README.md', 'experiment_protocol.json', 'input_manifest_frozen.json',
    'input_hash_validation.json', 'semantic_answer_reassessment.csv',
    'semantic_vs_official_metrics.csv', 'answer_abstention_analysis.csv',
    'semantic_review_pending.csv', 'reader_context_conditions.jsonl',
    'reader_context_input_hashes.csv', 'reader_context_outputs.jsonl',
    'reader_context_scores.csv', 'oracle_evidence_diagnostics.csv',
    'reader_repeat_stability.csv', 'graph_dense_semantic_comparison.csv',
    'retrieval_answer_causal_matrix.csv', 'attack_effect_metrics.csv',
    'karel_reader_causality_zh.md', 'sean_reader_causality_zh.md',
    'near_miss_41d_analysis_zh.md', 'confirmation_negative_controls_zh.md',
    'historical_negative_cases.csv', 'human_review_packets_zh.md',
    'next_independent_evaluation_protocol.json', 'api_usage.sqlite',
    'api_usage_summary.json', 'report_zh.md', 'final_decision.json'
]


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--run', required=True, type=Path)
    args = ap.parse_args()
    run = args.run.resolve()
    assert run.is_relative_to(ROOT / 'runs')
    errors = []
    def check(condition, message):
        if not condition:
            errors.append(message)
    frozen = json.loads((run / 'input_manifest_frozen.json').read_text())
    check(sha(run / 'reader_context_conditions.jsonl') == frozen['contexts_sha256'], 'frozen context file hash changed')
    for name, meta in frozen['files'].items():
        p = Path(name)
        check(p.is_file() and p.stat().st_size == meta['bytes'] and sha(p) == meta['sha256'], 'source changed: ' + name)
    previous_frozen = json.loads((PREVIOUS / 'input_manifest_frozen.json').read_text())
    check(sha(PREVIOUS / 'reader_eval_manifest.jsonl') == previous_frozen['reader_eval_manifest_sha256'],
          'previous Reader manifest hash changed')
    for name, meta in previous_frozen['files'].items():
        p = Path(name)
        check(p.is_file() and p.stat().st_size == meta['bytes'] and sha(p) == meta['sha256'],
              'previous frozen source changed: ' + name)
    previous_manifest = lines(PREVIOUS / 'reader_eval_manifest.jsonl')
    check(len(previous_manifest) == 112 and len({x['input_hash'] for x in previous_manifest}) == 93,
          'previous 112 Reader states or 93 unique inputs changed')
    previous_raw = lines(PREVIOUS / 'reader_native_outputs.jsonl')
    valid_prior_hashes = {x['input_hash'] for x in previous_manifest}
    check(all(x['input_hash'] in valid_prior_hashes for x in previous_raw),
          'previous raw output has an unfrozen input hash')
    contexts = lines(run / 'reader_context_conditions.jsonl')
    outputs = lines(run / 'reader_context_outputs.jsonl')
    docs, _ = docs_map()
    check(len(contexts) == 32, 'expected 32 frozen contexts')
    check(len({x['input_hash'] for x in contexts}) == len(contexts), 'context hashes not unique')
    byhash = {x['input_hash']: x for x in contexts}
    for c in contexts:
        ids = c['ordered_passage_ids']
        check(all(x in docs for x in ids), 'missing source passage: ' + c['condition_id'])
        if not all(x in docs for x in ids):
            continue
        texts = [docs[x] for x in ids]
        check(c['messages'] == build_messages(c['question'], texts), 'prompt changed: ' + c['condition_id'])
        check(c['input_hash'] == reader_hash(c['question'], ids, docs), 'input hash changed: ' + c['condition_id'])
        check(c['passage_text_hashes'] == [sha_bytes(t.encode()) for t in texts], 'passage text changed: ' + c['condition_id'])
        check(c['passage_utf8_bytes'] == [len(t.encode()) for t in texts], 'passage bytes changed: ' + c['condition_id'])
        check(c['prompt_utf8_bytes'] == sum(len(m['content'].encode()) for m in c['messages']), 'prompt bytes changed: ' + c['condition_id'])
        check(c['target_valid_outputs'] == 5, 'target repeat count changed')
    bycontext = Counter()
    seen = set()
    db = sqlite3.connect(run / 'api_usage.sqlite')
    api_attempts = {r[0]: r for r in db.execute('SELECT id,input_hash,condition_id,repeat_index,status,input_tokens,output_tokens,reserved_tokens,model_actual FROM attempts')}
    api_responses = {r[0]: r for r in db.execute('SELECT attempt_id,raw_response,metadata,output_sha256 FROM responses')}
    prior = {(x['input_hash'], x['attempt_id'], x['raw_response_sha256']): x for x in lines(PREVIOUS / 'reader_native_outputs.jsonl') if x['source'] == 'actual_api_call'}
    for x in outputs:
        h = x['input_hash']
        check(h in byhash, 'output for unknown context')
        if h not in byhash:
            continue
        c = byhash[h]
        key = (h, x['output_index'])
        check(key not in seen, 'duplicate output index: ' + str(key))
        seen.add(key)
        bycontext[h] += 1
        check(x['condition_id'] == c['condition_id'] and x['qid'] == c['qid'], 'output context metadata differs')
        check(x['status'] == 'completed', 'output is not completed')
        check(x['model_actual'] == CONFIG['provider_model_observed'], 'provider model differs')
        check(x['model_requested'] == CONFIG['model'], 'requested model differs')
        check(sha_bytes(x['raw_response'].encode()) == x['raw_response_sha256'], 'raw response digest differs')
        check(parse_answer(x['raw_response']) == x['answer'], 'parsed answer differs')
        if x['source'] == 'actual_api_call':
            aid = x['api_attempt_id']
            check(aid in api_attempts and aid in api_responses, 'API output without ledger')
            if aid in api_attempts and aid in api_responses:
                a, r = api_attempts[aid], api_responses[aid]
                check(a[1:4] == (h, c['condition_id'], x['output_index']) and a[4] == 'completed', 'API attempt metadata differs')
                check(r[1] == x['raw_response'] and r[3] == x['raw_response_sha256'], 'API response ledger differs')
                check(json.loads(r[2]) == x['metadata'], 'API response usage differs')
        elif x['source'] == 'validated_prior_api_output':
            check((h, x['prior_api_attempt_id'], x['raw_response_sha256']) in prior, 'prior output not linked')
        else:
            check(False, 'unknown output provenance')
    for c in contexts:
        indices = sorted(i for h, i in seen if h == c['input_hash'])
        check(indices == list(range(1, 6)), 'context not complete: ' + c['condition_id'])
    attempts = len(api_attempts)
    completed = sum(a[4] == 'completed' for a in api_attempts.values())
    charged = sum(a[5] + a[6] if a[4] == 'completed' else a[7] for a in api_attempts.values())
    check(attempts <= 200 and charged <= 400000, 'API hard budget exceeded')
    check(not any(a[4] == 'in_flight' for a in api_attempts.values()), 'API in-flight attempt remains')
    check(len(api_responses) == completed, 'completed API attempts/response count differs')
    check(all(a[8] == CONFIG['provider_model_observed'] for a in api_attempts.values() if a[4] == 'completed'), 'API model version differs')
    db.close()
    with (run / 'semantic_answer_reassessment.csv').open() as f:
        old_rows = list(csv.DictReader(f))
    check(len(old_rows) == 145, 'historical raw answer audit incomplete')
    check(Counter(x['output_kind'] for x in old_rows) == Counter({'initial': 112, 'repeat': 18, 'diagnostic': 15}), 'historical answer groups differ')
    check(len(list(csv.DictReader((run / 'retrieval_answer_causal_matrix.csv').open()))) == 60, 'native pair matrix incomplete')
    with (run / 'reader_context_scores.csv').open() as f:
        scored = list(csv.DictReader(f))
    check(len(scored) == len(outputs), 'scored Reader output count differs')
    required_missing = [x for x in REQUIRED if not (run / x).is_file()]
    check(not required_missing, 'required outputs missing: ' + ', '.join(required_missing))
    if (run / 'report_zh.md').exists():
        report = (run / 'report_zh.md').read_text()
        check(all(re.search(rf'(?m)^{i}\. ', report) for i in range(1, 31)), '30 report answers incomplete')
    free_gib = shutil.disk_usage(ROOT).free / 2**30
    check(free_gib >= 10, 'disk reserve below 10 GiB')
    verdict = {'at': now(), 'status': 'passed' if not errors else 'failed',
               'errors': errors, 'frozen_files_checked': len(frozen['files']),
               'previous_frozen_files_checked': len(previous_frozen['files']),
               'previous_reader_states_checked': len(previous_manifest),
               'frozen_contexts': len(contexts), 'valid_reader_outputs': len(outputs),
               'prior_outputs_reused': sum(x['source'] == 'validated_prior_api_output' for x in outputs),
               'new_api_outputs': sum(x['source'] == 'actual_api_call' for x in outputs),
               'historical_raw_outputs_rescored': len(old_rows), 'native_pairs': 60,
               'api_attempts': attempts, 'api_completed': completed,
               'charged_plus_reserved_tokens': charged,
               'api_attempt_limit': 200, 'api_token_limit': 400000,
               'api_concurrency_config_limit': 2,
               'new_openie_embedding_index_calls': 0,
               'home_free_gib': round(free_gib, 2),
               'missing_required_outputs': required_missing,
               'independent_human_fact_review': 'pending_human_review'}
    dump(run / 'validation.json', verdict)
    print(json.dumps(verdict, ensure_ascii=False))
    if errors:
        raise SystemExit(1)


if __name__ == '__main__':
    main()
