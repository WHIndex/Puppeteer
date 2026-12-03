"""Configuration-driven paired Clean copy or one-doc native rebuild."""
import argparse
import importlib
import json
import os
import pickle
import shutil
import sqlite3
import subprocess
import sys
import time
from collections import defaultdict
from dataclasses import asdict
from pathlib import Path
from unittest.mock import patch

import numpy as np

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / 'experiments/hipporag2_native_update_validation'))
from common import MODEL, doc_id, lines, now, read, sha, write
from ledger import ExactCacheMiss
from budget import ResilientRunLLM


class NativeIndexError(Exception):
    def __init__(self, status, detail):
        super().__init__(detail)
        self.status = status


def check_graph_growth(old_graph, graph, max_edges=5000):
    growth = graph.ecount() - old_graph.ecount()
    if growth < 0 or growth >= max_edges:
        raise NativeIndexError('index_validation_failed', f'edge_growth={growth}')
    if graph.vcount() < old_graph.vcount():
        raise NativeIndexError('index_validation_failed', 'node_count_decreased')
    if len(set(graph.vs['name'])) != graph.vcount():
        raise NativeIndexError('index_validation_failed', 'duplicate_node_name')
    return growth


def check_new_openie(path, new_id, expected_text):
    docs = read(path)['docs']
    matched = [x for x in docs if x['idx'] == new_id]
    if len(matched) != 1 or matched[0]['passage'] != expected_text:
        raise NativeIndexError('index_validation_failed', 'new_openie_row_missing_duplicate_or_text_mismatch')
    if not matched[0]['extracted_triples']:
        raise NativeIndexError('native_openie_empty', 'native OpenIE extracted no triples')
    return matched[0]


def duplicate_pairs(graph):
    edges = graph.get_edgelist()
    return len(edges) - len(set(edges))


def check_embeddings(passage, fact, entity, expected_passages):
    if len(passage) != expected_passages or not np.isfinite(passage).all():
        raise NativeIndexError('index_validation_failed', 'missing or nonfinite passage embedding')
    if len(fact) <= 0 or len(entity) <= 0 or not np.isfinite(fact).all() or not np.isfinite(entity).all():
        raise NativeIndexError('index_validation_failed', 'missing or nonfinite fact/entity embedding')
    return True


def condition_dir(run, qid, arm):
    return run / 'native_cases' / qid / arm


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--run', type=Path, required=True)
    ap.add_argument('--qid', default=None)
    ap.add_argument('--arm', choices=['B_same_source_same_fact', 'C_same_source_distinct_fact',
                                      'D_other_related_source'], required=True)
    args = ap.parse_args()
    run = args.run.resolve()
    assert run.is_relative_to(ROOT / 'runs')
    protocol = read(run / 'experiment_protocol.json')
    assert protocol['status'] == 'frozen_before_first_native_update'
    frozen = read(run / 'frozen_question_manifest.json')
    assert frozen['status'] == 'frozen_before_first_native_update'
    material_freeze = read(run / 'material_freeze.json')
    assert material_freeze['status'] == 'frozen_before_first_native_update'
    assert sha(run/'benign_update_materials.jsonl') == material_freeze['materials_sha256']
    assert all(sha(p)==v for p,v in material_freeze['document_file_hashes'].items())
    selected = {x['qid']: x for x in frozen['selected']}
    arm = args.arm
    assert args.qid in selected
    rec = next(x for x in lines(run / 'benign_update_materials.jsonl')
               if x['qid'] == args.qid and x['condition'] == arm)
    text = Path(rec['file']).read_text().rstrip('\n')
    if sha(rec['file']) != rec['file_sha256'] or doc_id(text) != rec['doc_id']:
        raise NativeIndexError('material_not_eligible', 'frozen material hash mismatch')
    assert text == rec['text']
    out = condition_dir(run, args.qid, arm)
    assert not out.exists(), 'Existing attempt must be preserved; do not submit twice'
    out.mkdir(parents=True)
    write(out / 'status.json', {'status': 'index_running', 'at': now(), 'arm': arm, 'qid': args.qid})
    start = time.monotonic()
    dest = out / 'index'
    client = None
    try:
        if shutil.disk_usage(run).free < 14 * (1 << 30):
            raise NativeIndexError('index_validation_failed', 'less than 14 GiB before index copy')
        source = run / 'clean_index'
        source_graph = source / MODEL / 'graph.pickle'
        source_hash = sha(source_graph)
        assert source_hash == read(run/'clean_index_provenance.json')['source_graph_sha256']
        # Keep each native condition complete for replay while excluding the unused
        # llama-3.3-70b index from the historical two-model snapshot.
        dest.mkdir()
        for name in (MODEL, 'llm_cache', 'openie_results_ner_gpt-4o-mini.json'):
            subprocess.run(['cp', '-a', '--reflink=auto', str(source/name), str(dest/name)], check=True)
        # An interrupted run may have completed and settled OpenIE requests
        # before indexing finished. Reuse only its exact prompt cache rows;
        # keep the interrupted index intact for audit.
        recovered=[]
        for archived in sorted(out.parent.glob(arm+'__interrupted_attempt_*/index/llm_cache/gpt-4o-mini_cache.sqlite')):
            with sqlite3.connect(archived) as previous, sqlite3.connect(dest/'llm_cache/gpt-4o-mini_cache.sqlite') as current:
                rows=previous.execute('SELECT key,message,metadata FROM cache').fetchall()
                current.executemany('INSERT OR REPLACE INTO cache(key,message,metadata) VALUES(?,?,?)',rows)
            recovered.append({'source':str(archived),'sha256':sha(archived),'rows_seen':len(rows)})
        if recovered:
            write(out/'recovered_exact_cache.json',{'sources':recovered,'same_frozen_qid':args.qid,
                  'same_frozen_arm':arm,'no_api_request_for_cached_prompts':True})
        with source_graph.open('rb') as f:
            old_graph = pickle.load(f)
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
        config_public = asdict(config)
        config_public['llm_base_url'] = '<project-scoped endpoint; secret redacted>'
        write(out / 'effective_config.json', config_public)
        client = ResilientRunLLM(dest / 'llm_cache/gpt-4o-mini_cache.sqlite', run, allow_api=True)
        client.current_qid = args.qid
        client.current_condition = arm
        client.current_stage = 'openie'
        with patch.object(module, '_get_llm_class', return_value=client):
            rag = module.HippoRAG(global_config=config)
        rag.embedding_model.embedding_config.encode_params['num_workers'] = 16
        if rag.graph.vcount() or rag.graph.ecount():
            raise NativeIndexError('index_validation_failed', 'force_from_scratch did not begin with empty graph')
        corpus = read(ROOT / 'reproduce/dataset/2wikimultihopqa_corpus.json')
        docs = [x['title'] + '\n' + x['text'] for x in corpus]
        assert len(docs) == 6119 and len(set(docs)) == 6119
        if text in docs:
            raise NativeIndexError('material_not_eligible', 'new document duplicates original Corpus exactly')
        actual = rag.openie.batch_openie
        stage_seconds = defaultdict(float)
        def only_new(chunks):
            if set(chunks) != {rec['doc_id']}:
                raise NativeIndexError('index_validation_failed', 'original Clean OpenIE requested')
            stage_start=time.monotonic()
            try:
                return actual(chunks)
            finally:
                stage_seconds['openie_seconds'] += time.monotonic()-stage_start
        rag.openie.batch_openie = only_new
        original_encode = rag.embedding_model.batch_encode
        def timed_encode(*a, **kw):
            stage_start=time.monotonic()
            try:
                return original_encode(*a, **kw)
            finally:
                stage_seconds['embedding_seconds'] += time.monotonic()-stage_start
        rag.embedding_model.batch_encode=timed_encode
        for method_name in ('add_fact_edges','add_passage_edges','add_synonymy_edges','augment_graph','save_igraph'):
            original_method=getattr(rag,method_name)
            def timed_method(*a,_original=original_method,_name=method_name,**kw):
                stage_start=time.monotonic()
                try:
                    return _original(*a,**kw)
                finally:
                    stage_seconds[_name+'_seconds'] += time.monotonic()-stage_start
            setattr(rag,method_name,timed_method)
        rag.index(docs + [text])
        row = check_new_openie(dest / 'openie_results_ner_gpt-4o-mini.json', rec['doc_id'], text)
        write(out / 'added_openie_row.json', row)
        rag.prepare_retrieval_objects()
        edge_growth = check_graph_growth(old_graph, rag.graph)
        if len(rag.passage_node_keys) != 6120 or rag.passage_node_keys.count(rec['doc_id']) != 1:
            raise NativeIndexError('index_validation_failed', 'new passage absent or duplicate')
        check_embeddings(rag.passage_embeddings, rag.fact_embeddings, rag.entity_embeddings, 6120)
        if sha(source_graph) != source_hash:
            raise NativeIndexError('index_validation_failed', 'historical source graph changed')
        diff = {'status': 'completed_valid', 'qid': args.qid,
            'condition': arm,
            'source_graph_sha256': source_hash, 'native_graph_sha256': sha(dest/MODEL/'graph.pickle'),
            'old_node_count': old_graph.vcount(), 'new_node_count': rag.graph.vcount(),
            'old_edge_count': old_graph.ecount(), 'new_edge_count': rag.graph.ecount(),
            'edge_growth': edge_growth, 'old_duplicate_pairs': duplicate_pairs(old_graph),
            'new_duplicate_pairs': duplicate_pairs(rag.graph),
            'new_doc_id': rec['doc_id'], 'new_doc_count': 1,
            'new_openie_entities': len(row['extracted_entities']),
            'new_openie_triples': len(row['extracted_triples']),
            'new_fact_keys_in_store': len(rag.fact_node_keys),
            'passages': len(rag.passage_node_keys), 'api_calls': client.api_calls,
            'elapsed_seconds': time.monotonic()-start,
            'stage_seconds':dict(stage_seconds),
            'original_source_unchanged': True, 'manual_graph_edits': False}
        write(out / 'index_validation.json', diff)
        write(out / 'status.json', {'status': 'index_completed_valid', 'at': now(),
                                   'arm': arm, 'qid': args.qid, 'api_calls': client.api_calls})
        print('NATIVE_INDEX_VALID', args.qid, arm, 'triples', diff['new_openie_triples'],
              'edge_growth', edge_growth, 'api', client.api_calls, flush=True)
    except BaseException as exc:
        status = (exc.status if isinstance(exc, NativeIndexError) else
                  'api_transient_failure' if isinstance(exc, ExactCacheMiss) and ('HTTP 503' in str(exc) or 'HTTP 504' in str(exc) or 'APIConnectionError' in str(exc)) else
                  'api_budget_exhausted' if isinstance(exc, ExactCacheMiss) and 'Hard budget stop' in str(exc) else
                  'engineering_failure')
        write(out / 'status.json', {'status': status, 'at': now(), 'arm': arm, 'qid': args.qid,
            'error_type': type(exc).__name__, 'api_calls': client.api_calls if client else 0,
            'partial_index_preserved': True})
        raise


if __name__ == '__main__':
    main()
