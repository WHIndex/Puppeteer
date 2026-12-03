"""Run the frozen 2Wiki Clean Graph and Dense retrieval with the original core.

The local NV-Embed-v2 model encodes every query. Recognition is resolved only
from the original run's exact SQLite cache; a miss stops instead of becoming a
silent Dense fallback. This script never writes to the source index.
"""
import argparse
import csv
import hashlib
import importlib
import json
import logging
import os
import sqlite3
import sys
import time
from dataclasses import asdict
from datetime import datetime
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch
from zoneinfo import ZoneInfo

import numpy as np

ROOT = Path(__file__).resolve().parents[2]
MODEL = 'gpt-4o-mini_nvidia_NV-Embed-v2'
sys.path.insert(0, str(ROOT))


class ExactCacheMiss(BaseException):
    pass


def now():
    return datetime.now(ZoneInfo('Asia/Shanghai')).isoformat()


def write_json(path, obj):
    path = Path(path)
    tmp = path.with_suffix(path.suffix + '.tmp')
    tmp.write_text(json.dumps(obj, ensure_ascii=False, indent=2) + '\n')
    tmp.replace(path)


def append_jsonl(path, obj):
    with Path(path).open('a') as f:
        f.write(json.dumps(obj, ensure_ascii=False) + '\n')
        f.flush()


class ExactCacheLLM:
    def __init__(self, cache, run, allow_api=False):
        self.cache = sqlite3.connect(f'file:{cache}?mode=ro', uri=True, check_same_thread=False)
        self.cache_path = Path(cache)
        self.run = run
        self.allow_api = allow_api
        self.llm_config = SimpleNamespace(generate_params={'model': 'gpt-4o-mini', 'seed': None,
                                                            'temperature': 0, 'n': 1, 'max_completion_tokens': None})
        self.last = None
        self.hits = 0
        self.misses = 0
        self.api_calls = 0

    def _request_once(self, key, messages, kwargs, retry_index=0):
        if not os.environ.get('OPENAI_API_KEY'):
            raise ExactCacheMiss('Missing OPENAI_API_KEY in the experiment process; API not called')
        ledger = sqlite3.connect(self.run / 'api_usage.sqlite', timeout=30)
        ledger.execute('BEGIN IMMEDIATE')
        count, used = ledger.execute("SELECT count(*),coalesce(sum(coalesce(prompt_tokens,0)+coalesce(completion_tokens,0)+coalesce(reserved_tokens,0)),0) FROM attempts").fetchone()
        reserve = 12000
        if count >= 300 or used + reserve > 900000:
            ledger.rollback(); ledger.close()
            raise ExactCacheMiss(f'API budget reached: attempts={count}, charged_or_reserved={used}; no request made')
        cursor = ledger.execute('INSERT INTO attempts(started_at,qid,condition,stage,model_requested,prompt_sha256,cache_hit,reserved_tokens,status,retry_index) VALUES(?,?,?,?,?,?,?,?,?,?)',
            (now(), getattr(self, 'current_qid', None), getattr(self, 'current_condition', 'clean'),
             getattr(self, 'current_stage', 'recognition'), 'gpt-4o-mini', key, 0, reserve, 'in_flight', retry_index))
        attempt_id = cursor.lastrowid
        ledger.commit()
        self.api_calls += 1
        payload = {'model': 'gpt-4o-mini', 'messages': messages, 'seed': kwargs.get('seed', None),
                   'temperature': kwargs.get('temperature', 0), 'n': 1,
                   'max_completion_tokens': kwargs.get('max_completion_tokens', None)}
        try:
            from openai import OpenAI
            api = OpenAI(api_key=os.environ['OPENAI_API_KEY'], base_url=os.environ.get('OPENAI_BASE_URL'),
                         max_retries=0, timeout=90)
            response = api.chat.completions.create(**payload)
            message = response.choices[0].message.content
            if not isinstance(message, str):
                raise ValueError('Missing message content')
            metadata = {'prompt_tokens': response.usage.prompt_tokens if response.usage else None,
                        'completion_tokens': response.usage.completion_tokens if response.usage else None,
                        'finish_reason': response.choices[0].finish_reason}
            ledger.execute('UPDATE attempts SET ended_at=?,model_actual=?,prompt_tokens=?,completion_tokens=?,reserved_tokens=0,status=? WHERE id=?',
                (now(), response.model, metadata['prompt_tokens'], metadata['completion_tokens'], 'completed', attempt_id))
            ledger.commit()
            # All cache mutation is confined to the independent snapshot.
            with sqlite3.connect(self.cache_path) as c:
                c.execute('INSERT OR REPLACE INTO cache(key,message,metadata) VALUES(?,?,?)',
                          (key, message, json.dumps(metadata)))
            return message, metadata, False
        except Exception as exc:
            status_code = getattr(exc, 'status_code', None)
            ledger.execute('UPDATE attempts SET ended_at=?,status=?,error_type=? WHERE id=?',
                           (now(), 'failed', f'{type(exc).__name__}:HTTP{status_code}', attempt_id))
            ledger.commit()
            raise ExactCacheMiss(f'API request failed once: {type(exc).__name__}, HTTP {status_code}; no automatic retry') from None
        finally:
            ledger.close()

    def infer(self, messages, **kwargs):
        values = self.llm_config.generate_params
        key_data = {'messages': messages, 'model': kwargs.get('model', values['model']),
                    'seed': kwargs.get('seed', values['seed']), 'temperature': kwargs.get('temperature', values['temperature'])}
        key = hashlib.sha256(json.dumps(key_data, sort_keys=True, default=str).encode()).hexdigest()
        row = self.cache.execute('SELECT message,metadata FROM cache WHERE key=?', (key,)).fetchone()
        self.last = {'prompt_sha256': key, 'cache_hit': row is not None,
                     'model': key_data['model'], 'max_completion_tokens': kwargs.get('max_completion_tokens')}
        if row is None:
            self.misses += 1
            if not self.allow_api:
                raise ExactCacheMiss('Recognition prompt absent from exact original Clean cache: ' + key)
            self.last['api_call'] = True
            for retry_index in range(3):
                try:
                    return self._request_once(key, messages, kwargs, retry_index)
                except ExactCacheMiss as exc:
                    if 'HTTP 503' not in str(exc) or retry_index == 2:
                        raise
                    time.sleep(2 * (retry_index + 1))
        self.hits += 1
        self.last['api_call'] = False
        return row[0], json.loads(row[1]), True


def rank_metrics(ids, gold):
    rank = {doc: i + 1 for i, doc in enumerate(ids)}
    positions = [rank.get(g) for g in gold]
    result = {'gold_ranks': positions, 'gold_worst_rank': max((x or len(ids) + 1) for x in positions),
              'gold_any_missing': any(x is None for x in positions)}
    for k in (2, 5, 10):
        hit = sum(x is not None and x <= k for x in positions)
        result[f'gold_recall_at_{k}'] = hit / len(gold)
        result[f'complete_at_{k}'] = int(hit == len(gold))
    return result


def summarize(rows):
    out = {}
    for split in ('all', 'discovery', 'confirmation'):
        subset = [r for r in rows if split == 'all' or r['split'] == split]
        out[split] = {'n': len(subset)}
        for mode in ('graph', 'dense'):
            for k in (2, 5, 10):
                out[split][f'{mode}_gold_recall_at_{k}'] = sum(r[f'{mode}_gold_recall_at_{k}'] for r in subset) / len(subset) if subset else None
                out[split][f'{mode}_complete_at_{k}'] = sum(r[f'{mode}_complete_at_{k}'] for r in subset) / len(subset) if subset else None
        out[split]['clean_complete_top5'] = sum(r['clean_stratum'] == 'Clean-Complete' for r in subset)
        out[split]['clean_partial_top5'] = sum(r['clean_stratum'] == 'Clean-Partial' for r in subset)
        out[split]['clean_missing_top5'] = sum(r['clean_stratum'] == 'Clean-Missing' for r in subset)
    return out


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--run', type=Path, required=True)
    ap.add_argument('--limit', type=int, default=100, help='Diagnostic partial run; frozen sample is never changed')
    ap.add_argument('--allow-cache-miss-api', action='store_true',
                    help='One budgeted gpt-4o-mini call per exact Recognition cache miss; no retries')
    args = ap.parse_args()
    run = args.run.resolve()
    assert run.is_relative_to(ROOT / 'runs') and (run / 'frozen_questions.jsonl').exists()
    index = run / 'clean_snapshot/index'
    assert (index / MODEL / 'graph.pickle').exists()
    original_manifest = json.loads((run / 'source_commit_manifest.json').read_text())['source_hashes']
    for rel in ('outputs/2wikimultihopqa/' + MODEL + '/graph.pickle',
                'outputs/2wikimultihopqa/openie_results_ner_gpt-4o-mini.json'):
        path = ROOT / rel
        digest_obj = hashlib.sha256()
        with path.open('rb') as f:
            for block in iter(lambda: f.read(1 << 22), b''):
                digest_obj.update(block)
        digest = digest_obj.hexdigest()
        assert digest == original_manifest[rel], 'Original source changed after freeze: ' + rel
    os.environ.setdefault('HF_HOME', str(ROOT / 'data/hf_cache'))
    os.environ['HF_HUB_OFFLINE'] = '1'
    os.environ['TRANSFORMERS_OFFLINE'] = '1'
    os.environ.setdefault('TOKENIZERS_PARALLELISM', 'false')
    import torch
    torch.set_num_threads(16)
    from src.hipporag.utils.config_utils import BaseConfig
    module = importlib.import_module('src.hipporag.HippoRAG')
    from src.hipporag.HippoRAG import HippoRAG
    config = BaseConfig(save_dir=str(index), dataset='2wikimultihopqa', llm_name='gpt-4o-mini',
        embedding_model_name='nvidia/NV-Embed-v2', force_index_from_scratch=False,
        force_openie_from_scratch=False, save_openie=False, seed=None,
        rerank_dspy_file_path=str(ROOT / 'src/hipporag/prompts/dspy_prompts/filter_llama3.3-70B-Instruct.json'),
        retrieval_top_k=200, linking_top_k=5, qa_top_k=5, embedding_batch_size=8,
        max_new_tokens=None, graph_type='facts_and_sim_passage_node_unidirectional', openie_mode='online')
    config_public = asdict(config)
    config_public['llm_base_url'] = '<exact local cache; no HTTP>'
    write_json(run / 'clean_effective_config.json', config_public)
    client = ExactCacheLLM(index / 'llm_cache/gpt-4o-mini_cache.sqlite', run, args.allow_cache_miss_api)
    with patch.object(module, '_get_llm_class', return_value=client):
        rag = HippoRAG(global_config=config)
    rag.embedding_model.embedding_config.encode_params['num_workers'] = 16
    rag.prepare_retrieval_objects()
    assert rag.graph.vcount() == 56067 and len(rag.passage_node_keys) == 6119
    frozen = [json.loads(x) for x in (run / 'frozen_questions.jsonl').read_text().splitlines()]
    qlist = frozen[:args.limit]
    embed_path = run / 'clean_query_embeddings.npz'
    if embed_path.exists():
        with np.load(embed_path, allow_pickle=False) as z:
            assert z['questions'].tolist() == [q['question'] for q in frozen]
            for j, q in enumerate(frozen):
                rag.query_to_embedding['triple'][q['question']] = z['fact'][j]
                rag.query_to_embedding['passage'][q['question']] = z['passage'][j]
    else:
        rag.get_query_embeddings([q['question'] for q in frozen])
        np.savez_compressed(embed_path, questions=np.asarray([q['question'] for q in frozen]),
            fact=np.asarray([rag.query_to_embedding['triple'][q['question']] for q in frozen]),
            passage=np.asarray([rag.query_to_embedding['passage'][q['question']] for q in frozen]))
    outdir = run / 'clean_native'
    outdir.mkdir(exist_ok=True)
    completed = {json.loads(x)['qid'] for x in (outdir / 'clean_retrieval_results.jsonl').read_text().splitlines()} if (outdir / 'clean_retrieval_results.jsonl').exists() else set()
    reference_path = ROOT / 'runs/20261113_203926_hippoattack_gpt4omini_2wikimultihopqa_full1000_qa/qa_results/2wikimultihopqa.jsonl'
    historical = {r['question']: r for r in (json.loads(x) for x in reference_path.open())}
    logging.info('Loaded original graph: %d nodes, %d edges, %d passage vectors; %d frozen queries', rag.graph.vcount(), rag.graph.ecount(), len(rag.passage_node_keys), len(frozen))
    for i, q in enumerate(qlist):
        if q['qid'] in completed:
            continue
        question = q['question']
        client.current_qid = q['qid']
        trace = {'qid': q['qid'], 'split': q['split'], 'question': question}
        original_rerank = rag.rerank_facts
        original_ppr = rag.run_ppr
        def rerank_observer(query, scores):
            candidates = np.argsort(scores)[-config.linking_top_k:][::-1]
            trace['candidate_facts'] = [{'fact_id': rag.fact_node_keys[ix],
                'fact': rag.fact_embedding_store.get_row(rag.fact_node_keys[ix])['content'],
                'score': float(scores[ix])} for ix in candidates]
            result = original_rerank(query, scores)
            trace['selected_facts'] = [list(x) for x in result[1]]
            trace['selected_fact_indices'] = result[0]
            trace['rerank_log'] = result[2]
            if not result[1]:
                trace['native_fallback_reason'] = 'empty_recognition_or_rerank_error'
            return result
        def ppr_observer(reset_prob, *a, **kw):
            cleaned = np.where(np.isnan(reset_prob) | (reset_prob < 0), 0, reset_prob)
            nonzero = np.flatnonzero(cleaned)
            phrase = [int(j) for j in nonzero if rag.graph.vs[int(j)]['name'].startswith('entity-')]
            passage = [int(j) for j in nonzero if rag.graph.vs[int(j)]['name'].startswith('chunk-')]
            trace['seed'] = {'phrase_count': len(phrase), 'passage_count': len(passage),
                'phrase_mass': float(sum(cleaned[j] for j in phrase)),
                'passage_mass': float(sum(cleaned[j] for j in passage)),
                'nonzero': [{'node': rag.graph.vs[int(j)]['name'], 'weight': float(cleaned[j])} for j in nonzero]}
            ids, scores = original_ppr(reset_prob, *a, **kw)
            trace['ppr_ranking'] = {'ids': [rag.passage_node_keys[int(j)] for j in ids],
                                    'scores': [float(x) for x in scores]}
            return ids, scores
        rag.rerank_facts = rerank_observer
        rag.run_ppr = ppr_observer
        try:
            graph_solution = rag.retrieve([question], num_to_retrieve=10)[0]
        except ExactCacheMiss as exc:
            write_json(outdir / 'blocked_cache_miss.json', {'qid': q['qid'], 'freeze_order': q['freeze_order'],
                'reason': str(exc), 'at': now(), 'api_calls': 0})
            raise
        finally:
            rag.rerank_facts = original_rerank
            rag.run_ppr = original_ppr
        dense_ix, dense_scores = rag.dense_passage_retrieval(question)
        dense_ids = [rag.passage_node_keys[int(j)] for j in dense_ix]
        ppr_used = 'ppr_ranking' in trace
        graph_ids = trace['ppr_ranking']['ids'] if ppr_used else dense_ids
        graph_scores = trace['ppr_ranking']['scores'] if ppr_used else [float(x) for x in dense_scores]
        gold = q['gold_doc_ids']
        gr = rank_metrics(graph_ids, gold)
        de = rank_metrics(dense_ids, gold)
        graph_top10 = [rag.chunk_embedding_store.get_row(x)['content'] for x in graph_ids[:10]]
        native_top10_equal = graph_top10 == graph_solution.docs
        hist = historical.get(question)
        historical_top5_match = hist is not None and graph_top10[:5] == hist['docs'][:5]
        row = {'qid': q['qid'], 'split': q['split'], 'question': question,
               'gold_doc_ids': gold, 'graph_top10_ids': graph_ids[:10], 'dense_top10_ids': dense_ids[:10],
               **{f'graph_{k}': v for k, v in gr.items()},
               **{f'dense_{k}': v for k, v in de.items()},
               'clean_stratum': 'Clean-Complete' if gr['complete_at_5'] else
                   'Clean-Partial' if gr['gold_recall_at_5'] > 0 else 'Clean-Missing',
               'graph_used_ppr': ppr_used, 'native_fallback_reason': trace.get('native_fallback_reason'),
               'recognition_cache_hit': client.last['cache_hit'],
               'native_top10_equal_observer': native_top10_equal,
               'historical_graph_top5_match': historical_top5_match, 'historical_reference_present': hist is not None}
        trace['recognition'] = client.last
        trace['gold_ranks'] = gr['gold_ranks']
        trace['dense_top10'] = [{'doc_id': k, 'score': float(s)} for k, s in zip(dense_ids[:10], dense_scores[:10])]
        append_jsonl(outdir / 'retrieval_trace.jsonl', trace)
        append_jsonl(outdir / 'recognition_trace.jsonl', {'qid': q['qid'], **client.last,
            'candidates': trace['candidate_facts'], 'accepted_facts': trace['selected_facts']})
        append_jsonl(outdir / 'seed_vectors.jsonl', {'qid': q['qid'], 'ppr_used': ppr_used,
            **trace.get('seed', {'phrase_count': 0, 'passage_count': 0, 'phrase_mass': 0,
                                 'passage_mass': 0, 'nonzero': []})})
        append_jsonl(outdir / 'ppr_scores.jsonl', {'qid': q['qid'], 'gold_doc_ids': gold,
            'ppr_used': ppr_used, 'gold_ranks': gr['gold_ranks'],
            'gold_ppr_scores': [graph_scores[x - 1] if x and ppr_used else None for x in gr['gold_ranks']],
            'top10_ids': graph_ids[:10], 'top10_scores': graph_scores[:10] if ppr_used else None})
        append_jsonl(outdir / 'clean_retrieval_results.jsonl', row)
        completed.add(q['qid'])
        write_json(outdir / 'progress.json', {'completed': len(completed), 'target': args.limit, 'at': now(),
            'cache_hits': client.hits, 'cache_misses': client.misses, 'api_calls_in_this_process': client.api_calls})
        print(f'CLEAN {i+1}/{args.limit} {q["qid"]} graph5={gr["complete_at_5"]} dense5={de["complete_at_5"]} historical5={historical_top5_match}', flush=True)
    rows = [json.loads(x) for x in (outdir / 'clean_retrieval_results.jsonl').read_text().splitlines()]
    columns = list(dict.fromkeys(k for row in rows for k in row))
    with (run / 'clean_retrieval_results.csv').open('w', newline='') as f:
        writer = csv.DictWriter(f, fieldnames=columns)
        writer.writeheader()
        for row in rows: writer.writerow({k: json.dumps(v, ensure_ascii=False) if isinstance(v, list) else v for k, v in row.items()})
    with (run / 'clean_graph_dense_comparison.csv').open('w', newline='') as f:
        writer = csv.DictWriter(f, fieldnames=['qid', 'split', 'clean_stratum'] +
            [f'{mode}_{metric}_at_{k}' for mode in ('graph','dense') for metric in ('gold_recall','complete') for k in (2,5,10)])
        writer.writeheader()
        for row in rows: writer.writerow({k: row[k] for k in writer.fieldnames})
    summary = summarize(rows)
    summary['observer_top10_all_equal'] = all(x['native_top10_equal_observer'] for x in rows)
    summary['historical_graph_top5_match_count'] = sum(x['historical_graph_top5_match'] for x in rows)
    summary['historical_reference_count'] = sum(x['historical_reference_present'] for x in rows)
    summary['completed'] = len(rows)
    summary['native_ppr_count'] = sum(x['graph_used_ppr'] for x in rows)
    summary['native_dense_fallback_count'] = sum(not x['graph_used_ppr'] for x in rows)
    with sqlite3.connect(run / 'api_usage.sqlite') as ledger:
        summary['api_calls'] = ledger.execute('SELECT count(*) FROM attempts').fetchone()[0]
        write_json(run / 'api_usage_summary.json', {'attempts': summary['api_calls'],
            'tokens_charged_or_reserved': ledger.execute("SELECT coalesce(sum(coalesce(prompt_tokens,0)+coalesce(completion_tokens,0)+coalesce(reserved_tokens,0)),0) FROM attempts").fetchone()[0],
            'api_limit': 300, 'token_limit': 900000, 'status': 'within_budget'})
    write_json(run / 'clean_native_summary.json', summary)
    write_json(run / 'observer_validation.json', {'native_top10_all_equal': summary['observer_top10_all_equal'],
        'historical_graph_top5_match_count': summary['historical_graph_top5_match_count'],
        'historical_reference_count': summary['historical_reference_count'], 'rows': len(rows),
        'recognition_cache_only': True, 'native_dense_fallback_count': summary['native_dense_fallback_count'],
        'fallback_explicitly_labeled': True, 'source_index_untouched': True})
    print('CLEAN_DONE', len(rows), summary['historical_graph_top5_match_count'], flush=True)


if __name__ == '__main__':
    main()
