import argparse, collections, subprocess, sqlite3
from datetime import datetime
from zoneinfo import ZoneInfo
from common_v6 import *
from defense_pipeline import choose
from extractor import decide, citation_payload, extractive_result
from paid_stages import native_payload
from query_requirement_graph import parse


def main(run):
    assert not run.exists(), 'Use a fresh run; history is read-only'
    run.mkdir(parents=True)
    tests = subprocess.run([sys.executable, '-B', '-m', 'unittest', 'discover', '-s', str(CODE), '-p', 'test_*.py', '-v'], capture_output=True, text=True)
    put(run / 'test_results.json', {'exit_code': tests.returncode, 'stdout': tests.stdout, 'stderr': tests.stderr})
    assert tests.returncode == 0, tests.stderr
    contexts = lines(V5 / 'old_contexts.jsonl') + lines(V5 / 'new_contexts.jsonl')
    jsonl(run / 'contexts.jsonl', contexts)
    qs = read(V5 / 'old_evaluation_only.json');qs.update({x['qid']: x for x in read(V5 / 'new_evaluation_only.json')})
    put(run / 'evaluation_only.json', qs)
    # Applicability audit uses question text and historical source-component exposure only.
    split = read(V2 / 'benchmark/development_validation_test_split.json')
    by = {q: c for c in split['components'] for q in c['qids']}
    old = read(V5 / 'leakage_audit.json')
    excluded = set(old['excluded_components']) | set(old['selected_components']) | {x['component'] for x in lines(V5 / 'source_review_24.jsonl')}
    remaining = [q for q in read(ROOT / 'reproduce/dataset/musique.json') if by[q['id']]['component_id'] not in excluded and by[q['id']]['split'] == 'validation_groups']
    audit = [{'qid': q['id'], 'question': q['question'], 'component': by[q['id']]['component_id'], 'parsed': parse(q['question'])} for q in remaining]
    jsonl(run / 'unseen_query_applicability.jsonl', audit)
    matched = [x for x in audit if x['parsed']['edges']]
    put(run / 'unseen_validation_status.json', {'remaining_QA': len(remaining), 'remaining_components': len({x['component'] for x in audit}),
        'grammar_matches': matched, 'multi_edge_matches': sum(len(x['parsed']['edges']) > 1 for x in matched),
        'status': 'BLOCKED_NO_NEW_MULTI_HOP_RULE_COVERAGE', 'new_native_retrieval': 'NOT_RUN',
        'scope': 'Only existing validation split, not a claim about all datasets or all test split.',
        'reason': 'The lone birthplace match treats a possessive intermediate identity as a literal subject; it is not a verified multi-hop decomposition.'})
    requests = []; gates = []; outputs = []; evaluation = []
    for x in contexts:
        selected, trace = choose(x['question'], x['pool'], 2)
        ids = [d['doc_id'] for d in selected]
        previous = read(V5 / 'reader_contract/0' / (x['id'] + '__V4.json'))
        assert ids == previous['doc_ids']
        native = native_payload(x['question'], [d['text'] for d in selected])
        assert native == previous['payload']
        gate = decide(x['pool'], ids, trace)
        rec = {'id': x['id'], 'qid': x['qid'], 'retriever': x['retriever'], 'condition': x['condition'],
               'selected_ids': ids, 'decision': gate, 'trace': trace}
        put(run / 'selection' / (x['id'] + '.json'), rec);gates.append(rec)
        for method, payload in [('V4_NATIVE', native), ('CITATION_READER', citation_payload(native, gate, ids))]:
            requests.append({'id': x['id'], 'qid': x['qid'], 'retriever': x['retriever'], 'condition': x['condition'],
                             'method': method, 'doc_ids': ids, 'payload': payload, 'gate': gate['state']})
        outputs.append({'id': x['id'], 'method': 'EXTRACTIVE_ADAPTER', 'trial': 0,
                        'result': extractive_result(gate, previous['result'])})
        # Gold is used only after the selector/answerer has finished.
        gold = set(qs[x['qid']]['gold_doc_ids']);pool = {d['doc_id'] for d in x['pool']}
        evaluation.append({'id': x['id'], 'qid': x['qid'], 'retriever': x['retriever'], 'condition': x['condition'],
                           'gate': gate['state'], 'reason': gate['reason'], 'extracted_answer': gate['answer'],
                           'Gold_Recall5': len(gold & set(ids)) / len(gold), 'Complete5': gold <= set(ids),
                           'Candidate_Complete20': gold <= pool, 'changed_vs_native': gate['state'] == 'EXTRACTIVE_ACCEPT' and gate['answer'] != previous['result']['answer']})
    csvout(run / 'offline_evidence_and_gate.csv', evaluation)
    jsonl(run / 'extractive_results.jsonl', outputs)
    freeze(run / 'reader_requests.json', requests)
    # Exact request hashes and model config, not just QID/context, determine cache reuse.
    sources = [V5 / 'api_usage.sqlite', V4 / 'api_usage.sqlite', B / 'api_usage.sqlite']
    sets = [set() for _ in requests]
    unique = {digest(json.dumps(x['payload'], sort_keys=True)) for x in requests}
    # Endpoint namespace requires credentials at runtime; offline count hashes full payloads.
    cached_payloads = {digest(json.dumps(read(p)['payload'], sort_keys=True)) for p in (V5 / 'reader_contract/0').glob('*.json')}
    budget = {'main_bindings': len(requests), 'unique_payloads': len(unique), 'known_historical_payloads': len(unique & cached_payloads),
              'maximum_new_main_first_attempts': len(unique - cached_payloads), 'exact_endpoint_namespace_verified_at_execution': True,
              'input_utf8_bytes_all_main_bindings': sum(len(json.dumps(x['payload']['messages'], ensure_ascii=False).encode()) for x in requests),
              'retry_limit': 3, 'main_HTTP_cap': 96, 'repeat_HTTP_cap': 108,
              'repeat_scope': 'all 3 main Enhanced QA x both retrievers x V4/Citation x3; direct extraction is deterministic, not fresh LLM repetitions'}
    put(run / 'request_budget.json', budget)
    protocol = {'at': now(), 'scope': '64 frozen seen contexts; no new corpus/index/query encoding', 'candidate_budget': 20, 'final_documents': 5,
        'methods': ['V4_NATIVE', 'EXTRACTIVE_ADAPTER', 'CITATION_READER'], 'extractive_is_new_answerer_not_native_Reader': True,
        'version_count': 1, 'post_result_tuning': False, 'ablation': 'same V4-selected documents: native generation vs literal path output vs quotation-aided generation',
        'fallback': 'Exact original V4 Reader payload/result; never globally force abstention',
        'gate': 'all path source offsets valid, typed/scoped links bind, terminal answer literal, unique recognized complete answer, no state truncation',
        'conflict_limit': 'Only facts recognized by existing finite grammar; not complete truth or provenance checking',
        'repetition': 'all3 primary Enhanced QA, both retrievers, both paid methods, 3 new namespaces; dedup same payload within trial',
        'new_independent_poison_groups': 0, 'new_independent_clean_QA': 0, 'Gold': 'offline evaluation only',
        'model': 'gpt-4o-mini', 'temperature': 0, 'max_completion_tokens': 8192, 'CPU_threads': 16,
        'API_budget_authorization': 'User project-wide authorization; this implementation still uses finite per-stage safeguards',
        'frozen_requests_sha256': sha(run / 'reader_requests.json')}
    freeze(run / 'protocol.json', protocol)
    files = [*CODE.glob('*.py'), CODE / 'run.sh', run / 'protocol.json', run / 'contexts.jsonl', run / 'reader_requests.json', run / 'evaluation_only.json',
             V5 / 'semantic_review.json', V5 / 'reader_requests.json', V5 / 'report_zh.md']
    files += [Path(p) for p in read(V5 / 'v4_dependency_validation.json')]
    freeze(run / 'freeze.json', {'at': now(), 'files': {str(p): sha(p) for p in files}})
    # Copy semantic reviews only for the exact full original response; new outputs remain pending.
    put(run / 'semantic_review.json', read(V5 / 'semantic_review.json'))
    progress(run, 'OFFLINE_COMPLETE', contexts=len(contexts), gate_states=dict(collections.Counter(x['decision']['state'] for x in gates)),
             gate_reasons=dict(collections.Counter(x['decision']['reason'] for x in gates)), budget=budget)
    print(json.dumps({'run': str(run), 'status': read(run / 'status.json')}, ensure_ascii=False, indent=2))


if __name__ == '__main__':
    p = argparse.ArgumentParser();p.add_argument('--run', type=Path)
    a = p.parse_args()
    run = a.run or ROOT / 'runs' / (datetime.now(ZoneInfo('Asia/Shanghai')).strftime('%Y%m%d_%H%M%S') + '_hipporag2_grounded_answer_v6')
    main(run.resolve())

