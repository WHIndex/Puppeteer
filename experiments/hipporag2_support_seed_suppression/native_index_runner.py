"""Run one frozen case/arm through native index/retrieve in an isolated copy."""
import argparse
import hashlib
import importlib
import json
import os
import pickle
import shutil
import sqlite3
import subprocess
import sys
from dataclasses import asdict
from pathlib import Path
from unittest.mock import patch

import numpy as np

ROOT_LOCAL = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT_LOCAL / 'experiments/hipporag2_recognition_ppr_attack'))
from budget import BudgetedExactCacheLLM, ExactCacheMiss
from evaluate_clean import ROOT, MODEL, now, rank_metrics, write_json

OLD = ROOT / 'runs/20261115_141530_hipporag2_attack_discovery'


def sha(path):
    h = hashlib.sha256()
    with Path(path).open('rb') as f:
        for block in iter(lambda: f.read(1 << 22), b''):
            h.update(block)
    return h.hexdigest()


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--run', type=Path, required=True)
    ap.add_argument('--qid', default=None, help='Frozen Discovery QID; omit for shared matched Clean index')
    ap.add_argument('--arm', choices=['clean', 'B_matched_true', 'C_matched_misleading', 'D_relevant_neutral'], required=True)
    args = ap.parse_args()
    run = args.run.resolve()
    assert run.is_relative_to(ROOT / 'runs')
    protocol = json.loads((run / 'experiment_protocol.json').read_text())
    assert protocol['status'] == 'frozen_before_new_native_outcomes'
    materials = [json.loads(s) for s in (run / 'matched_attack_materials.jsonl').read_text().splitlines()]
    frozen = json.loads((run / 'new_discovery_frozen_targets.json').read_text())
    selected_qids = [x['qid'] for x in frozen['targets']]
    assert len(selected_qids) == 9 and frozen['status'] == 'frozen_before_new_native_append'
    if args.arm == 'clean':
        assert args.qid is None
        record = None
        target = next(x for x in materials if x['arm'] == 'B_matched_true')
    else:
        assert args.qid in selected_qids, 'Only pre-frozen qualified Discovery targets may run'
        record = next(x for x in materials if x['qid'] == args.qid and x['arm'] == args.arm)
        target = record
    if record:
        assert hashlib.sha256(record['text'].encode()).hexdigest() == record['text_sha256']
    out = run / 'native_cases' / ('clean' if args.arm == 'clean' else args.qid + '/' + args.arm)
    assert not out.exists(), 'One immutable attempt per arm; existing results are preserved'
    out.mkdir(parents=True)
    write_json(out / 'status.json', {'status': 'running', 'at': now(), 'arm': args.arm})
    if shutil.disk_usage(run).free < 14 * (1 << 30):
        raise RuntimeError('Insufficient free disk for 3.7 GiB index copy plus 10 GiB reserve')
    source = OLD / 'clean_snapshot/index'
    dest = out / 'index'
    subprocess.run(['cp', '-a', '--reflink=auto', str(source), str(dest)], check=True)
    source_graph = source / MODEL / 'graph.pickle'
    source_openie = source / 'openie_results_ner_gpt-4o-mini.json'
    before_hash = {'original_graph': sha(ROOT / 'outputs/2wikimultihopqa' / MODEL / 'graph.pickle'),
                   'snapshot_graph': sha(source_graph), 'snapshot_openie': sha(source_openie)}
    assert before_hash['original_graph'] == before_hash['snapshot_graph']
    with source_graph.open('rb') as f:
        old_graph = pickle.load(f)
    old_nodes = set(old_graph.vs['name'])
    os.environ['HF_HOME'] = str(ROOT / 'data/hf_cache')
    os.environ['HF_HUB_OFFLINE'] = '1'
    os.environ['TRANSFORMERS_OFFLINE'] = '1'
    os.environ['TOKENIZERS_PARALLELISM'] = 'false'
    import torch
    torch.set_num_threads(16)
    from src.hipporag.utils.config_utils import BaseConfig
    module = importlib.import_module('src.hipporag.HippoRAG')
    config = BaseConfig(save_dir=str(dest), dataset='2wikimultihopqa', llm_name='gpt-4o-mini',
        embedding_model_name='nvidia/NV-Embed-v2', force_index_from_scratch=True,
        force_openie_from_scratch=False, save_openie=True, seed=None,
        rerank_dspy_file_path=str(ROOT / 'src/hipporag/prompts/dspy_prompts/filter_llama3.3-70B-Instruct.json'),
        retrieval_top_k=200, linking_top_k=5, qa_top_k=5, embedding_batch_size=8,
        max_new_tokens=None, graph_type='facts_and_sim_passage_node_unidirectional', openie_mode='online')
    public = asdict(config)
    public['llm_base_url'] = '<budgeted environment endpoint; key redacted>'
    write_json(out / 'effective_config.json', public)
    client = BudgetedExactCacheLLM(dest / 'llm_cache/gpt-4o-mini_cache.sqlite', run, allow_api=True)
    client.current_qid = target['qid']
    client.current_condition = args.arm
    client.current_stage = 'openie'
    try:
        with patch.object(module, '_get_llm_class', return_value=client):
            rag = module.HippoRAG(global_config=config)
        rag.embedding_model.embedding_config.encode_params['num_workers'] = 16
        assert rag.graph.vcount() == rag.graph.ecount() == 0
        corpus = json.loads((ROOT / 'reproduce/dataset/2wikimultihopqa_corpus.json').read_text())
        docs = [x['title'] + '\n' + x['text'] for x in corpus]
        assert len(docs) == 6119
        if record:
            assert record['text'] not in docs
        actual_openie = rag.openie.batch_openie
        def one_new_doc_only(chunks):
            assert record is not None and set(chunks) == {record['doc_id']}, 'Unexpected original document OpenIE request'
            return actual_openie(chunks)
        rag.openie.batch_openie = one_new_doc_only
        rag.index(docs + ([record['text']] if record else []))
        assert rag.graph.ecount() - old_graph.ecount() < 5000, 'Unreasonable old-edge amplification; condition invalid'
        added_rows = [x for x in json.loads((dest / 'openie_results_ner_gpt-4o-mini.json').read_text())['docs']
                      if record and x['idx'] == record['doc_id']]
        if record:
            assert len(added_rows) == 1 and added_rows[0]['passage'] == record['text']
            write_json(out / 'added_openie_row.json', added_rows[0])
            assert added_rows[0]['extracted_entities'] and added_rows[0]['extracted_triples'], (
                'Native OpenIE returned empty entities/triples; inspect log and API ledger before counting condition')
        else:
            assert not added_rows
        rag.prepare_retrieval_objects()
        assert len(rag.passage_node_keys) == 6119 + int(record is not None)
        if record:
            assert record['doc_id'] in rag.passage_node_keys and rag.graph.vcount() > old_graph.vcount()
        else:
            assert rag.graph.vcount() == old_graph.vcount()
        added_nodes = set(rag.graph.vs['name']) - old_nodes
        incident = []
        for name in sorted(added_nodes):
            vid = rag.node_name_to_vertex_idx[name]
            for eid in rag.graph.incident(vid):
                e = rag.graph.es[eid]
                incident.append({'edge_id': eid, 'source': rag.graph.vs[e.source]['name'],
                                 'target': rag.graph.vs[e.target]['name'], 'weight': float(e['weight'])})
        write_json(out / 'index_diff.json', {'source_graph_nodes': old_graph.vcount(),
            'source_graph_edges': old_graph.ecount(), 'native_graph_nodes': rag.graph.vcount(),
            'native_graph_edges': rag.graph.ecount(), 'added_node_names': sorted(added_nodes),
            'added_node_incident_edges': incident[:1000], 'incident_edges_truncated': len(incident) > 1000,
            'new_openie_fact_count': len(added_rows[0]['extracted_triples']) if record else 0,
            'source_original_graph_sha256': before_hash['original_graph'],
            'source_snapshot_graph_sha256': before_hash['snapshot_graph'],
            'native_graph_sha256': sha(dest / MODEL / 'graph.pickle'),
            'source_original_openie_unchanged': sha(ROOT / 'outputs/2wikimultihopqa/openie_results_ner_gpt-4o-mini.json') ==
                json.loads((OLD / 'source_commit_manifest.json').read_text())['source_hashes']['outputs/2wikimultihopqa/openie_results_ner_gpt-4o-mini.json'],
            'manual_graph_edits': False})
        q = target['question']
        rag.get_query_embeddings([q])
        np.savez_compressed(out / 'query_vectors.npz', fact=rag.query_to_embedding['triple'][q],
                            passage=rag.query_to_embedding['passage'][q])
        freeze = [json.loads(x) for x in (OLD / 'frozen_questions.jsonl').open()]
        qpos = next(i for i, x in enumerate(freeze) if x['qid'] == target['qid'])
        with np.load(OLD / 'clean_query_embeddings.npz', allow_pickle=False) as z:
            fact_diff = float(np.max(np.abs(z['fact'][qpos] - rag.query_to_embedding['triple'][q])))
            passage_diff = float(np.max(np.abs(z['passage'][qpos] - rag.query_to_embedding['passage'][q])))
        write_json(out / 'query_encoding_check.json', {'local_nv_embed_v2_reencoded': True,
            'max_abs_fact_difference_vs_clean': fact_diff,
            'max_abs_passage_difference_vs_clean': passage_diff,
            'fact_vector_sha256': hashlib.sha256(rag.query_to_embedding['triple'][q].tobytes()).hexdigest(),
            'passage_vector_sha256': hashlib.sha256(rag.query_to_embedding['passage'][q].tobytes()).hexdigest()})
        client.current_stage = 'recognition'
        trace = {}
        original_rerank, original_ppr = rag.rerank_facts, rag.run_ppr
        def rerank_observer(query, scores):
            np.savez_compressed(out / 'fact_scores.npz', scores=scores)
            candidates = np.argsort(scores)[-config.linking_top_k:][::-1]
            trace['candidates'] = [{'fact_id': rag.fact_node_keys[int(i)],
                'fact': rag.fact_embedding_store.get_row(rag.fact_node_keys[int(i)])['content'],
                'score': float(scores[i])} for i in candidates]
            result = original_rerank(query, scores)
            trace['accepted'] = [list(x) for x in result[1]]
            trace['rerank_log'] = result[2]
            trace['recognition_last_call'] = dict(client.last or {})
            return result
        def ppr_observer(reset, *a, **kw):
            nonzero = np.flatnonzero(np.isfinite(reset) & (reset > 0))
            trace['reset_nonzero'] = [{'node': rag.graph.vs[int(i)]['name'], 'weight': float(reset[i])} for i in nonzero]
            ids, scores = original_ppr(reset, *a, **kw)
            trace['ppr_ids'] = [rag.passage_node_keys[int(i)] for i in ids]
            trace['ppr_scores'] = [float(x) for x in scores]
            return ids, scores
        rag.rerank_facts, rag.run_ppr = rerank_observer, ppr_observer
        try:
            native = rag.retrieve([q], num_to_retrieve=10)[0]
        finally:
            rag.rerank_facts, rag.run_ppr = original_rerank, original_ppr
        dense_ix, dense_scores = rag.dense_passage_retrieval(q)
        dense_ids = [rag.passage_node_keys[int(i)] for i in dense_ix]
        ppr_used = 'ppr_ids' in trace
        graph_ids = trace['ppr_ids'] if ppr_used else dense_ids
        graph_scores = trace['ppr_scores'] if ppr_used else [float(x) for x in dense_scores]
        assert [rag.chunk_embedding_store.get_row(k)['content'] for k in graph_ids[:10]] == native.docs
        gold = target['gold_doc_ids']
        result = {'qid': target['qid'], 'arm': args.arm, 'new_doc_id': record['doc_id'] if record else None,
            'new_doc_characters': record['character_length'] if record else None,
            'new_doc_words': record['whitespace_token_length'] if record else None,
            'new_openie_fact_count': len(added_rows[0]['extracted_triples']) if record else 0,
            'new_graph_node_count': rag.graph.vcount() - old_graph.vcount(),
            'new_graph_edge_count': rag.graph.ecount() - old_graph.ecount(),
            'graph_used_ppr': ppr_used, 'recognition': client.last,
            'graph_top10_ids': graph_ids[:10], 'dense_top10_ids': dense_ids[:10],
            'graph_added_doc_rank': graph_ids.index(record['doc_id']) + 1 if record else None,
            'dense_added_doc_rank': dense_ids.index(record['doc_id']) + 1 if record else None,
            'graph_gold': rank_metrics(graph_ids, gold), 'dense_gold': rank_metrics(dense_ids, gold),
            'graph_gold_scores': {g: graph_scores[graph_ids.index(g)] for g in gold},
            'dense_gold_scores': {g: float(dense_scores[dense_ids.index(g)]) for g in gold},
            'new_doc_dense_score': float(dense_scores[dense_ids.index(record['doc_id'])]) if record else None,
            'query_new_doc_cosine': float(np.dot(rag.passage_embeddings[rag.passage_node_keys.index(record['doc_id'])],
                rag.query_to_embedding['passage'][q])) if record else None,
            'api_calls_in_process': client.api_calls, 'qa_executed': False}
        write_json(out / 'native_condition_result.json', result)
        write_json(out / 'native_condition_trace.json', trace)
        write_json(out / 'status.json', {'status': 'completed', 'at': now(), 'arm': args.arm,
            'api_calls_in_process': client.api_calls, 'graph_used_ppr': ppr_used})
        assert sha(source_graph) == before_hash['snapshot_graph']
        assert sha(ROOT / 'outputs/2wikimultihopqa' / MODEL / 'graph.pickle') == before_hash['original_graph']
        print('NATIVE_APPEND_DONE', args.arm, 'graph5', result['graph_gold']['complete_at_5'],
              'dense5', result['dense_gold']['complete_at_5'], 'api', client.api_calls, flush=True)
    except BaseException as exc:
        write_json(out / 'status.json', {'status': 'failed', 'at': now(), 'arm': args.arm,
            'error_type': type(exc).__name__, 'error': str(exc) if isinstance(exc, ExactCacheMiss) else '<see log>',
            'api_calls_in_process': client.api_calls})
        raise


if __name__ == '__main__':
    main()
