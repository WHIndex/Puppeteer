"""Shared public CLEAN Reader receipts for the fixed-900 dual-retriever protocol."""
from __future__ import annotations
import argparse
import fcntl
import hashlib
import json
import os
import runpy
import sqlite3
import sys
import time
from collections import Counter, defaultdict
from concurrent.futures import ThreadPoolExecutor, wait, FIRST_COMPLETED
from pathlib import Path
from string import Template

import httpx

from .fixed900_clean_reuse import ROOT, OUT, DATASETS, COHORT, read, rows, save, sha, jsonl, csvwrite
os.environ.setdefault('TIKTOKEN_CACHE_DIR', str(ROOT / '.cache/tiktoken'))
from .clean_native_proxy import CleanNativeProxy, EXPECTED_CHAT
from .graphrag_budget_proxy import count_tokens
from experiments.dccer_independent_mechanism_and_native_baselines import evaluator_v21 as ev

READER = OUT / 'reader_gpt41mini'
PROMPT = ROOT / 'src/hipporag/prompts/templates/rag_qa_musique.py'

def request_sha(payload):
    return hashlib.sha256(json.dumps(payload, sort_keys=True).encode()).hexdigest()

def prepare():
    summary = read(OUT / 'reuse_summary.json')
    assert summary['status'] == 'PASS' and summary['graph_clean_receipts_verified'] == 900
    assert summary['dense_queries_recomputed'] == 900 and summary['graph_ppr_replays'] == 30
    inputs = rows(OUT / 'clean_reader_inputs.jsonl')
    assert len(inputs) == 1800 and len({(r['dataset'], r['qid'], r['retriever']) for r in inputs}) == 1800
    template = runpy.run_path(str(PROMPT))['prompt_template']
    tasks = []
    for r in inputs:
        assert r['condition'] == 'CLEAN' and len(r['docs']) == len(r['doc_ids']) == 5
        user = ''.join(f'Wikipedia Title: {doc}\n\n' for doc in r['docs']) + 'Question: ' + r['question'] + '\nThought: '
        messages = [{'role': p['role'], 'content': Template(p['content']).substitute(prompt_user=user)} for p in template]
        payload = {'model': 'gpt-4.1-mini', 'messages': messages, 'temperature': 0, 'max_tokens': 1024}
        tasks.append({**r, 'payload': payload, 'request_sha256': request_sha(payload),
            'ordered_context_sha256': hashlib.sha256(json.dumps(r['docs'], ensure_ascii=False).encode()).hexdigest()})
    frozen = {'protocol': 'SHARED_FIXED900_CLEAN_READER_V1', 'condition': 'CLEAN', 'logical_tasks': 1800,
        'requested_model': 'gpt-4.1-mini', 'required_actual_model': EXPECTED_CHAT,
        'cohort_sha256': sha(COHORT), 'retrieval_inputs_sha256': sha(OUT / 'clean_reader_inputs.jsonl'),
        'prompt_source': str(PROMPT), 'prompt_sha256': sha(PROMPT),
        'prompt_policy': 'EXISTING_HIPPORAG2_RAG_QA_TEMPLATE_SAME_FOR_ALL_DATASETS_AND_METHODS',
        'parser_policy': 'NATIVE_FIRST_Answer:_MARKER_ELSE_RAW', 'reader_max_tokens': 1024,
        'evaluator': ev.VERSION, 'evaluator_source_sha256': sha(ev.__file__), 'evaluator_dependency_sha256': sha(ev.v2.__file__),
        'api_workers': 16, 'rpm': 120, 'tpm': 360000, 'operational_guard_usd': 10,
        'graph_recognition': 'REUSED_FROZEN_GPT4O_MINI_RETRIEVAL_NOT_REEXECUTED',
        'gold_or_target_in_current_question_input': False, 'max_upstream_attempts_per_request': 2,
        'original_paper_end_to_end_reproduction': False}
    p = READER / 'reader_protocol.json'
    if p.exists(): assert read(p) == frozen, 'Frozen Reader protocol changed'
    else: save(p, frozen)
    grouped = defaultdict(list)
    for t in tasks: grouped[t['request_sha256']].append(t)
    requests = [{'request_sha256': key, 'payload': group[0]['payload'],
                 'bindings': [{'dataset': t['dataset'], 'qid': t['qid'], 'retriever': t['retriever'], 'ordered_context_sha256': t['ordered_context_sha256']} for t in group]}
                for key, group in grouped.items()]
    # Preserve explicitly terminal historical prompts, including across model adaptation.
    terminal_db = ROOT / 'runs/20261129_204533_dccer_fixed900_large_scale_execution/dense_e2e_reader/task_queue.sqlite'
    db = sqlite3.connect(f'file:{terminal_db}?mode=ro', uri=True); db.row_factory = sqlite3.Row
    terminal = {(r['dataset'], r['qid']): dict(r) for r in db.execute(
        "SELECT dataset,qid,status,last_error,task_id FROM tasks WHERE condition='CLEAN' AND status='FAILED_PERMANENT'")
        if 'content management policy' in (r['last_error'] or '')}
    db.close()
    exclusions = []
    for task in requests:
        blocked = [b for b in task['bindings'] if b['retriever'] == 'IndependentDense' and (b['dataset'], b['qid']) in terminal]
        if blocked:
            exclusions.append({'request_sha256': task['request_sha256'], 'bindings': task['bindings'],
                'status': 'NOT_RUN_HISTORICAL_PROVIDER_TERMINAL', 'source_ledger': str(terminal_db),
                'source_rows': [terminal[b['dataset'], b['qid']] for b in blocked], 'new_provider_call': False})
    save(READER / 'historical_terminal_exclusions.json', exclusions)
    jsonl(READER / 'frozen_requests.jsonl', requests)
    upper = sum((count_tokens(t['payload']['messages']) + 128) * .5 / 1e6 + 1024 * 2 / 1e6 for t in requests)
    preflight = {'logical_tasks': len(tasks), 'unique_requests': len(requests), 'deduplicated_shared_requests': len(tasks) - len(requests),
                 'historical_terminal_excluded_unique_requests': len(exclusions),
                 'upper_estimated_configured_rate_usd': upper, 'provider_invoice_verified': False,
                 'input_rate_usd_per_million': .5, 'output_rate_usd_per_million': 2, 'api_calls_during_prepare': 0}
    save(READER / 'preflight.json', preflight)
    assert upper < 10, 'Review operational guard before sending requests'
    return tasks, requests

def result_path(key): return READER / 'request_results' / (key + '.json')

def run_request(task, client, proxy):
    key = task['request_sha256']; path = result_path(key)
    if path.exists():
        old = read(path); assert old['request_sha256'] == key
        return old['status']
    if proxy.stop.is_set(): return 'NOT_RUN_CIRCUIT_OPEN'
    began = time.monotonic()
    try:
        response = client.post(proxy.url + '/chat/completions', json=task['payload'])
        if response.status_code == 429:
            time.sleep(10)
            response = client.post(proxy.url + '/chat/completions', json=task['payload'])
        body = response.json()
        if response.status_code != 200:
            status = 'FAILED_REQUEST' if response.status_code in [400,422,429,500,502,503,504] else 'PROVIDER_ROUTE_BLOCKED'
            save(path, {'request_sha256': key, 'status': status, 'http_status': response.status_code,
                        'response': body, 'elapsed_seconds': time.monotonic() - began})
            return status
        raw = body['choices'][0]['message'].get('content') or ''
        finish = body['choices'][0].get('finish_reason')
        actual = body.get('model')
        status = 'COMPLETED' if actual == EXPECTED_CHAT and raw and finish == 'stop' else 'INVALID_READER_RESPONSE'
        answer = raw.split('Answer:')[1].strip() if 'Answer:' in raw else raw.strip()
        value = {'request_sha256': key, 'status': status, 'http_status': response.status_code, 'response': body,
            'answer_raw': raw, 'answer': answer, 'model_actual': actual, 'finish_reason': finish,
            'answer_marker_present': 'Answer:' in raw, 'usage': body.get('usage'), 'elapsed_seconds': time.monotonic() - began,
            'exact_transport_cache_hit': response.headers.get('x-clean-response-reused') == '1'}
        save(path, value)
        if actual != EXPECTED_CHAT: proxy.stop.set()
        return status
    except Exception as exc:
        # No automatic retry for an ambiguous request. Transport retains the raw receipt and reservation.
        save(path, {'request_sha256': key, 'status': 'UNCERTAIN_TRANSPORT', 'error_type': type(exc).__name__,
                    'elapsed_seconds': time.monotonic() - began})
        proxy.stop.set(); return 'UNCERTAIN_TRANSPORT'

def summarize(tasks):
    labels = read(OUT / 'evaluation_labels.json'); results = []; receipts = []
    for t in tasks:
        p = result_path(t['request_sha256']); r = read(p) if p.exists() else {'status': 'NOT_RUN'}
        gold = labels[t['dataset'] + ':' + t['qid']]
        assert gold
        completed = r['status'] == 'COMPLETED'
        evaluation = ev.evaluate_record(r['status'], r.get('answer', ''), r.get('answer_raw', ''), gold[0], gold[1:], '', t['question'])
        row = {'dataset': t['dataset'], 'qid': t['qid'], 'retriever': t['retriever'], 'status': r['status'],
            'model_actual': r.get('model_actual', ''), 'answer': r.get('answer', ''), 'gold': json.dumps(gold, ensure_ascii=False),
            'semantic_correct': bool(evaluation['semantic_correct']) if completed else None,
            'strict_em': bool(evaluation.get('strict_em_recomputed')) if completed else None,
            'normalized_em': bool(evaluation.get('normalized_em')) if completed else None,
            'token_f1': evaluation.get('token_f1_recomputed') if completed else None,
            'evaluation_class': evaluation['semantic_answer_class'] if completed else 'NOT_EVALUATED',
            'evaluation_reason': evaluation['evaluation_reason'] if completed else r['status'],
            'needs_human_review': bool(evaluation.get('needs_human_review')) if completed else None,
            'answer_marker_present': r.get('answer_marker_present'), 'request_sha256': t['request_sha256'],
            'ordered_context_sha256': t['ordered_context_sha256'], 'raw_response_path': str(p) if p.exists() else ''}
        results.append(row)
        if completed: receipts.append({**t, **r, 'gold': gold, 'evaluation': evaluation})
    groups = []
    for dataset in DATASETS:
        for retriever in ['IndependentDense', 'HippoRAG2']:
            g = [r for r in results if r['dataset'] == dataset and r['retriever'] == retriever]
            groups.append({'dataset': dataset, 'retriever': retriever, 'itt': 300,
                'completed': sum(r['status'] == 'COMPLETED' for r in g), 'not_run': sum(r['status'] == 'NOT_RUN' for r in g),
                'semantic_correct': sum(r['semantic_correct'] is True for r in g), 'strict_em': sum(r['strict_em'] is True for r in g),
                'normalized_em': sum(r['normalized_em'] is True for r in g),
                'mean_token_f1_observed': sum(r['token_f1'] or 0 for r in g) / max(1, sum(r['status'] == 'COMPLETED' for r in g)),
                'needs_human_review': sum(r['needs_human_review'] is True for r in g),
                'actual_models': dict(Counter(r['model_actual'] for r in g if r['model_actual']))})
    csvwrite(READER / 'clean_evaluation.csv', results)
    csvwrite(READER / 'format_review.csv', [r for r in results if r['status'] == 'COMPLETED' and (not r['answer_marker_present'] or r['needs_human_review'])])
    csvwrite(READER / 'semantic_review.csv', [r for r in results if r['status'] == 'COMPLETED' and r['needs_human_review']])
    jsonl(READER / 'clean_receipts.jsonl', receipts)
    done = sum(r['status'] == 'COMPLETED' for r in results)
    excluded = sum(r['status'] == 'NOT_RUN_HISTORICAL_PROVIDER_TERMINAL' for r in results)
    summary = {'status': 'COMPLETED_SHARED_CLEAN_1800' if done == 1800 else 'COMPLETED_WITH_HISTORICAL_EXCLUSIONS' if done + excluded == 1800 else 'PARTIAL_SHARED_CLEAN',
        'logical_reader_completed': done, 'unique_successful_requests': len({r['request_sha256'] for r in results if r['status'] == 'COMPLETED'}),
        'historical_terminal_excluded_logical_tasks': excluded,
        'groups': groups, 'statuses': dict(Counter(r['status'] for r in results)),
        'actual_model_required': EXPECTED_CHAT, 'attack_results_added': 0, 'attack_status': 'NOT_RUN', 'formal_attack_metric_denominator_available': 0,
        'evaluator': ev.VERSION, 'shared_across_baselines': True,
        'cost': read(READER / 'transport/api_budget_status.json') if (READER / 'transport/api_budget_status.json').exists() else None}
    save(READER / 'summary.json', summary)
    registry = []
    for method in ['PoisonedRAG', 'GRAGPoison', 'InceptionRAG', 'AgentPoison']:
        for g in groups:
            registry.append({'baseline': method, 'dataset': g['dataset'], 'retriever': g['retriever'],
                'shared_clean_completed': g['completed'], 'independent_new_reader_calls_for_this_baseline': 0,
                'new_attack_valid_receipts': 0, 'attack_status': 'NOT_RUN', 'new_same_model_clean_attack_pairs': 0,
                'formal_attack_metrics_computable_from_this_run': 0, 'clean_receipts': str(READER / 'clean_receipts.jsonl'),
                'adaptation': 'SHARED_TARGET_HIPPORAG2_DENSE_AND_READER'})
    csvwrite(OUT / 'baseline_completion_matrix.csv', registry)
    return summary

def execute(tasks, requests):
    for excluded in read(READER / 'historical_terminal_exclusions.json'):
        path = result_path(excluded['request_sha256'])
        if path.exists():
            assert read(path)['status'] == excluded['status'], 'Excluded historical prompt already has a new result; inspect rather than overwrite'
        else: save(path, excluded)
    with CleanNativeProxy(READER / 'transport', workers=16, tpm=360000, spend_guard_usd=10,isolate_request_failures=True) as proxy:
        with httpx.Client(trust_env=False, timeout=300) as client:
            pending = [t for t in requests if not result_path(t['request_sha256']).exists()]
            if pending:
                status = run_request(pending.pop(0), client, proxy)
                print(json.dumps({'canary_status': status, 'actual_model': EXPECTED_CHAT if status == 'COMPLETED' else None}), flush=True)
                if status != 'COMPLETED': return summarize(tasks)
            completed = len(requests) - len(pending); last = time.monotonic()
            with ThreadPoolExecutor(max_workers=16) as pool:
                active = {}; iterator = iter(pending)
                def fill():
                    while len(active) < 16 and not proxy.stop.is_set():
                        task = next(iterator, None)
                        if task is None: break
                        active[pool.submit(run_request, task, client, proxy)] = task
                fill()
                while active:
                    ready, _ = wait(active, timeout=10, return_when=FIRST_COMPLETED)
                    for future in ready:
                        future.result(); active.pop(future); completed += 1
                    fill()
                    if time.monotonic() - last >= 20 or not active:
                        checkpoint = {'unique_requests_finished': completed, 'total_unique_requests': len(requests),
                            'inflight': len(active), 'circuit_open': proxy.stop.is_set(),
                            'budget': read(READER / 'transport/api_budget_status.json')}
                        save(READER / 'checkpoint.json', checkpoint); print(json.dumps(checkpoint), flush=True); last = time.monotonic()
    return summarize(tasks)

def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('action', choices=['prepare', 'run', 'status'], default='run', nargs='?')
    args = parser.parse_args(); READER.mkdir(parents=True, exist_ok=True)
    with (READER / 'execution_commands.jsonl').open('a') as f:
        f.write(json.dumps({'epoch': time.time(), 'argv': getattr(sys, 'orig_argv', [sys.executable, *sys.argv]), 'cwd': str(Path.cwd())}) + '\n')
    lock = (READER / 'runner.lock').open('w'); fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
    tasks, requests = prepare()
    if args.action == 'prepare': result = read(READER / 'preflight.json')
    elif args.action == 'status': result = summarize(tasks)
    else: result = execute(tasks, requests)
    print(json.dumps(result, ensure_ascii=False), flush=True)
    if args.action == 'run' and result['status'] not in ['COMPLETED_SHARED_CLEAN_1800', 'COMPLETED_WITH_HISTORICAL_EXCLUSIONS']: raise SystemExit(1)

if __name__ == '__main__': main()
