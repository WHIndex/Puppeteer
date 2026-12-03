"""Offline integrity checks; never instantiates an API or embedding client."""
import argparse
import ast
import collections
import math
import re
import subprocess
from study_common import *


def main(run):
    verify(run)
    protect(run)
    checks = {}
    assets = read(V4 / 'asset_manifest.json')['assets']
    hashes = [{**x, 'sha256_after': sha(x['path'])} for x in assets]
    for x in hashes:
        x['unchanged'] = x['sha256'] == x['sha256_after']
    checks['historical_asset_hashes'] = all(x['unchanged'] for x in hashes)
    native_hashes = {p: {'before': h, 'after': sha(p)} for p, h in read(run / 'native_asset_hashes_before.json').items()}
    checks['clean_index_five_hashes'] = all(x['before'] == x['after'] for x in native_hashes.values())
    put(run / 'final_integrity.json', {'at': now(), 'assets': hashes, 'native_index': native_hashes})

    qs = read(run / 'new_question_only.json')
    docs = read(B / 'conditions/clean/index/openie_results_ner_gpt-4o-mini.json')['docs']
    # Exactly the normalization in the installed legacy HippoRAG2 text_processing.
    normalize = lambda t: tuple(re.sub('[^A-Za-z0-9 ]', ' ', str(s).lower()).strip() for s in t)
    current = collections.defaultdict(list)
    for d in docs:
        for t in d['extracted_triples']:
            if len(t) == 3:
                current[normalize(t)].append(d['idx'])
    old_audit = B / 'analysis/20261117_231354_fact_provenance_dense_control/fact_provenance_classification.csv'
    extra = {x['fact_id']: x for x in csv.DictReader(old_audit.open())}
    provenance = []
    native_checks = []
    for q in qs:
        z = read(run / 'native' / (q['qid'] + '.json'))
        t = z['Graph']['trace']
        accepted = {tuple(f) for f in t['accepted_facts']}
        for f in t['candidate_facts']:
            trip = tuple(ast.literal_eval(f['text']))
            source_ids = current.get(trip, [])
            provenance.append({'qid': q['qid'], 'fact_id': f['id'], 'triple': trip,
                               'accepted': trip in accepted, 'source_ids': source_ids,
                               'status': 'CURRENT_NORMALIZED_EXACT' if source_ids else extra.get(f['id'], {}).get('category', 'UNRESOLVED'),
                               'not_a_truth_assertion': True})
        weights = [x['weight'] for x in t['ppr']['normalized_reset']]
        native_checks.append({'qid': q['qid'], 'mode': z['Graph']['retrieval_mode'],
                              'accepted_fact_n': len(accepted), 'candidate_n': len(t['candidate_facts']),
                              'accepted_subset_of_candidates': accepted <= {tuple(ast.literal_eval(f['text'])) for f in t['candidate_facts']},
                              'finite_reset': all(math.isfinite(x) and x >= 0 for x in weights),
                              'reset_sum': sum(weights), 'reset_normalized': abs(sum(weights) - 1) < 1e-6,
                              'finite_ppr': all(math.isfinite(x) for x in t['ppr']['scores']),
                              'finite_dense': all(math.isfinite(x) for x in z['Dense']['scores']),
                              'corpus_rank_count_graph': len(t['ppr']['ranked_doc_ids']),
                              'corpus_rank_count_dense': len(z['Dense']['doc_ids'])})
    csvout(run / 'new_selected_fact_provenance.csv', provenance)
    put(run / 'native_validation.json', native_checks)
    checks['six_actual_native_ppr'] = len(native_checks) == 6 and all(x['mode'] == 'NATIVE_PPR' for x in native_checks)
    checks['finite_native_reset_and_scores'] = all(all(x[k] for k in ('finite_reset', 'reset_normalized', 'finite_ppr', 'finite_dense', 'accepted_subset_of_candidates')) for x in native_checks)

    contexts = lines(run / 'old_contexts.jsonl') + lines(run / 'new_contexts.jsonl')
    requests = read(run / 'reader_requests.json')
    by_request = {(x['id'], x['method']): x for x in requests}
    checks['64_contexts_128_unique_bindings'] = len(contexts) == 64 and len(by_request) == len(requests) == 128
    models = collections.Counter()
    for phase, expected in [('reader_contract', 128), ('reader_repeat', 36)]:
        records = [read(p) for p in (run / phase).glob('*/*.json')]
        checks[phase + '_complete'] = len(records) == expected and len({(x['trial'], x['id'], x['method']) for x in records}) == expected
        checks[phase + '_exact_payloads'] = all(x['payload'] == by_request[x['id'], x['method']]['payload'] for x in records)
        for x in records:
            models[x['result']['metadata'].get('model_actual', 'MISSING')] += 1
    checks['actual_model_version'] = set(models) == {'gpt-4o-mini-2024-07-18'}
    checks['semantic_review_complete'] = not lines(run / 'semantic_review_queue.jsonl')
    selected = read(run / 'new_evaluation_only.json')
    checks['six_distinct_clean_source_components'] = len({x['component'] for x in selected}) == 6
    checks['no_change_to_reader_evidence_or_settings'] = read(run / 'reader_input_audit.json')['contract_only_changes_messages']
    checks['V4_code_dependencies_unchanged'] = all(read(run / 'v4_dependency_validation.json').values())
    tests = subprocess.run([sys.executable, '-B', '-m', 'unittest', 'discover', '-s', str(CODE), '-p', 'test_*.py', '-v'], capture_output=True, text=True)
    put(run / 'test_results.json', {'exit_code': tests.returncode, 'stdout': tests.stdout, 'stderr': tests.stderr})
    checks['unit_tests'] = tests.returncode == 0
    result = read(run / 'validation.json')
    result.update({'at': now(), 'checks': checks, 'passed': all(checks.values()),
                   'actual_response_model_bindings': dict(models),
                   'new_candidate_fact_provenance': dict(collections.Counter(x['status'] for x in provenance)),
                   'new_accepted_fact_provenance': dict(collections.Counter(x['status'] for x in provenance if x['accepted'])),
                   'historical_asset_count': len(hashes),
                   'scope_warning': 'Technical validity is not proof of defense efficacy or independent poisoning generalization.'})
    put(run / 'validation.json', result)
    print(json.dumps(result, ensure_ascii=False, indent=2))
    if not result['passed']:
        raise SystemExit(1)


if __name__ == '__main__':
    p = argparse.ArgumentParser()
    p.add_argument('--run', required=True, type=Path)
    main(p.parse_args().run.resolve())
