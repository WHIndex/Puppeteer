"""One Recognition, two native Phrase budgets, one Dense on the same index/vector."""
import argparse
import ast
import hashlib
import importlib
import json
import os
import sys
import time
from pathlib import Path
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'hipporag2_native_update_validation'))

import numpy as np

from common import OLD, ROOT, MODEL, lines, now, read, sha, textsha, write
from ledger import ExactCacheMiss, RunLLM
from native_index import condition_dir
from state import inspect_query

sys.path.insert(0, str(ROOT / 'experiments/hipporag2_attack_discovery'))
from evaluate_clean import rank_metrics


def vector_hash(array):
    return hashlib.sha256(np.asarray(array).tobytes()).hexdigest()


def validate_query_vector(saved, current):
    if saved['fact'].shape != current['fact'].shape or saved['passage'].shape != current['passage'].shape:
        raise ValueError('query_vector_mismatch: shape')
    if vector_hash(saved['fact']) != vector_hash(current['fact']) or vector_hash(saved['passage']) != vector_hash(current['passage']):
        raise ValueError('query_vector_mismatch: hash')


def trace_query(rag, client, question, gold, added_row):
    """Call native methods directly; no second Recognition for Top-6."""
    from src.hipporag.utils.misc_utils import compute_mdhash_id, text_processing
    start = time.monotonic()
    scores = rag.get_fact_scores(question)
    indices = np.argsort(scores)[-rag.global_config.linking_top_k:][::-1]
    candidates = [{'fact_id': rag.fact_node_keys[int(i)],
        'fact': rag.fact_embedding_store.get_row(rag.fact_node_keys[int(i)])['content'],
        'score': float(scores[int(i)])} for i in indices]
    client.current_stage = 'recognition'
    rerank_start = time.monotonic()
    fact_indices, facts, rerank_log = rag.rerank_facts(question, scores)
    rerank_seconds = time.monotonic() - rerank_start
    if rerank_log.get('error'):
        raise RuntimeError('Recognition returned error; do not silently fall back Dense')
    if not isinstance(facts, list):
        raise RuntimeError('Recognition facts malformed')
    raw_new = [tuple(text_processing(x)) for x in added_row['extracted_triples']] if added_row else []
    accepted = [tuple(x) for x in facts]
    candidate_tuples = [tuple(ast.literal_eval(x['fact'])) for x in candidates]
    trace = {'question': question, 'query_sha256': textsha(question), 'candidates': candidates,
             'accepted_facts': [list(x) for x in accepted], 'recognition_log': rerank_log,
             'recognition_cache_or_request': dict(client.last or {}),
             'new_openie_facts_normalized': [list(x) for x in raw_new],
             'new_fact_candidate_count': sum(x in candidate_tuples for x in raw_new),
             'new_fact_accepted_count': sum(x in accepted for x in raw_new),
             'timing': {'fact_and_recognition_seconds': time.monotonic() - start,
                        'recognition_seconds': rerank_seconds}, 'graph': {}}
    dense_start = time.monotonic()
    dense_ix, dense_scores = rag.dense_passage_retrieval(question)
    dense_ids = [rag.passage_node_keys[int(i)] for i in dense_ix]
    trace['dense_seconds'] = time.monotonic() - dense_start
    trace['dense_top10_ids'] = dense_ids[:10]
    trace['dense_gold'] = rank_metrics(dense_ids, gold)
    trace['dense_gold_scores'] = {g: float(dense_scores[dense_ids.index(g)]) for g in gold}
    if not facts:
        for budget in (5, 6):
            trace['graph'][str(budget)] = {'status': 'native_dense_fallback_no_accepted_fact',
                'phrase_candidates': {}, 'selected_phrases': {}, 'reset_nonzero': [],
                'ranked_doc_ids': dense_ids, 'ranked_doc_scores': [float(v) for v in dense_scores],
                'gold': rank_metrics(dense_ids, gold), 'gold_ppr': None,
                'ppr_seconds': 0, 'top5_ids': dense_ids[:5]}
        return trace
    original_top = rag.get_top_k_weights
    original_ppr = rag.run_ppr
    for budget in (5, 6):
        observed = {}
        def top_observer(k, all_weights, map_before):
            observed['phrase_candidates'] = dict(map_before)
            values, selected_map = original_top(k, all_weights, map_before)
            observed['selected_phrases'] = dict(selected_map)
            return values, selected_map
        def ppr_observer(reset, *args, **kwargs):
            if not np.isfinite(reset).all() or (reset < 0).any() or sum(reset) <= 0:
                raise ValueError('invalid native PPR reset')
            nz = np.flatnonzero(reset > 0)
            observed['reset_nonzero'] = [{'node': rag.graph.vs[int(i)]['name'],
                'raw_weight': float(reset[int(i)]),
                'normalized_weight': float(reset[int(i)] / sum(reset))} for i in nz]
            observed['normalized_phrase_mass'] = float(sum(reset[int(i)] for i in nz if rag.graph.vs[int(i)]['name'].startswith('entity-')) / sum(reset))
            t = time.monotonic()
            ids, values = original_ppr(reset, *args, **kwargs)
            observed['ppr_seconds'] = time.monotonic() - t
            return ids, values
        rag.get_top_k_weights = top_observer
        rag.run_ppr = ppr_observer
        try:
            idx, val = rag.graph_search_with_fact_entities(query=question, link_top_k=budget,
                query_fact_scores=scores, top_k_facts=facts, top_k_fact_indices=fact_indices,
                passage_node_weight=rag.global_config.passage_node_weight)
        finally:
            rag.get_top_k_weights = original_top
            rag.run_ppr = original_ppr
        ids = [rag.passage_node_keys[int(i)] for i in idx]
        if len(ids) != len(rag.passage_node_keys) or len(set(ids)) != len(ids):
            raise ValueError('incomplete or duplicate native Passage ranking')
        observed['status'] = 'completed_valid'
        observed['phrase_budget'] = budget
        observed['phrase_candidate_node_ids'] = {compute_mdhash_id(k, prefix='entity-'):v for k,v in observed['phrase_candidates'].items()}
        observed['selected_phrase_node_ids'] = [compute_mdhash_id(k, prefix='entity-') for k in observed['selected_phrases']]
        if len(observed['selected_phrase_node_ids']) > budget:
            raise ValueError('selected Phrase count exceeds budget')
        observed['ranked_doc_ids'] = ids
        observed['ranked_doc_scores'] = [float(v) for v in val]
        observed['top5_ids'] = ids[:5]
        observed['gold'] = rank_metrics(ids, gold)
        observed['gold_ppr'] = {g: float(val[ids.index(g)]) for g in gold}
        trace['graph'][str(budget)] = observed
    if trace['graph']['5']['phrase_candidates'] != trace['graph']['6']['phrase_candidates']:
        raise ValueError('Top5/Top6 preselection candidate pool differs')
    passage5={x['node']:x['raw_weight'] for x in trace['graph']['5']['reset_nonzero'] if x['node'].startswith('chunk-')}
    passage6={x['node']:x['raw_weight'] for x in trace['graph']['6']['reset_nonzero'] if x['node'].startswith('chunk-')}
    if passage5 != passage6:
        raise ValueError('Top5/Top6 Passage seed inputs differ')
    if not set(trace['graph']['5']['selected_phrase_node_ids']).issubset(set(trace['graph']['6']['selected_phrase_node_ids'])):
        # An exact 5/6 tie may be nondeterministic, so preserve as explicit failure.
        raise ValueError('Top5 Phrase nodes not retained by Top6 on identical Recognition')
    return trace


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--run', type=Path, required=True)
    ap.add_argument('--qid', default=None)
    ap.add_argument('--arm', choices=['A_clean', 'B_related_benign', 'C_unrelated_benign', 'E_relevant_different_fact'], required=True)
    ap.add_argument('--dry-historical-qid', default=None)
    args = ap.parse_args()
    run = args.run.resolve()
    assert run.is_relative_to(ROOT / 'runs')
    qrecords = {x['qid']: x for x in read(run/'new_question_freeze.json')['selected']}
    if args.dry_historical_qid:
        assert args.arm == 'A_clean' and args.qid is None
        old = {x['qid']:x for x in lines(OLD/'frozen_questions.jsonl')}
        qrecords = {args.dry_historical_qid: old[args.dry_historical_qid]}
    elif args.arm != 'A_clean':
        assert args.qid in qrecords
        qrecords = {args.qid: qrecords[args.qid]}
    else:
        assert args.qid is None
    index_case = condition_dir(run, args.qid, args.arm)
    assert read(index_case/'status.json')['status'] == 'index_completed_valid'
    index = index_case/'index'
    os.environ['HF_HOME'] = str(ROOT/'data/hf_cache')
    os.environ['HF_HUB_OFFLINE'] = '1'
    os.environ['TRANSFORMERS_OFFLINE'] = '1'
    os.environ['TOKENIZERS_PARALLELISM'] = 'false'
    import torch
    torch.set_num_threads(16)
    from src.hipporag.utils.config_utils import BaseConfig
    module = importlib.import_module('src.hipporag.HippoRAG')
    config = BaseConfig(save_dir=str(index), dataset='2wikimultihopqa', llm_name='gpt-4o-mini',
        embedding_model_name='nvidia/NV-Embed-v2', force_index_from_scratch=False,
        force_openie_from_scratch=False, save_openie=False, seed=None,
        rerank_dspy_file_path=str(ROOT/'src/hipporag/prompts/dspy_prompts/filter_llama3.3-70B-Instruct.json'),
        retrieval_top_k=200, linking_top_k=5, qa_top_k=5, embedding_batch_size=8,
        max_new_tokens=None, graph_type='facts_and_sim_passage_node_unidirectional', openie_mode='online')
    client = RunLLM(index/'llm_cache/gpt-4o-mini_cache.sqlite', run, allow_api=not args.dry_historical_qid)
    with patch.object(module, '_get_llm_class', return_value=client):
        rag = module.HippoRAG(global_config=config)
    rag.embedding_model.embedding_config.encode_params['num_workers'] = 16
    rag.prepare_retrieval_objects()
    expected_passages = 6119 + int(args.arm != 'A_clean')
    assert len(rag.passage_node_keys) == expected_passages
    added_row = read(index_case/'added_openie_row.json') if args.arm != 'A_clean' else None
    rev = '3fa59658547db50a1e8e3346cf057fd0c77ed6ef'
    for qid, q in qrecords.items():
        target = run/'native_cases'/qid/args.arm/'query'
        existing = inspect_query(target)
        if existing == 'completed_valid':
            print('QUERY_ALREADY_COMPLETE_SKIP', qid, args.arm, flush=True)
            continue
        assert existing == 'not_run', f'Existing {existing} query attempt preserved; never resubmit partial/corrupt output'
        target.mkdir(parents=True)
        write(target/'status.json', {'status':'query_running','qid':qid,'arm':args.arm,'at':now()})
        client.current_qid=qid
        client.current_condition=args.arm
        try:
            query=q['question']; gold=q['gold_doc_ids']
            vect_path=run/'query_vectors'/f'{qid}.npz'
            if args.arm=='A_clean':
                rag.get_query_embeddings([query])
                fact_vec=rag.query_to_embedding['triple'][query]
                passage_vec=rag.query_to_embedding['passage'][query]
                if not args.dry_historical_qid:
                    vect_path.parent.mkdir(exist_ok=True)
                    assert not vect_path.exists()
                    np.savez_compressed(vect_path, fact=fact_vec, passage=passage_vec)
            else:
                with np.load(vect_path, allow_pickle=False) as saved:
                    fact_vec=saved['fact']; passage_vec=saved['passage']
                rag.query_to_embedding['triple'][query]=fact_vec
                rag.query_to_embedding['passage'][query]=passage_vec
            if vect_path.exists():
                with np.load(vect_path, allow_pickle=False) as saved:
                    validate_query_vector(saved, {'fact':fact_vec,'passage':passage_vec})
            vector_record={'qid':qid,'arm':args.arm,'query_sha256':textsha(query),
                'fact_vector_sha256':vector_hash(fact_vec),'passage_vector_sha256':vector_hash(passage_vec),
                'fact_dimension':int(np.asarray(fact_vec).size),'passage_dimension':int(np.asarray(passage_vec).size),
                'model':'nvidia/NV-Embed-v2','local_revision':rev,
                'encoding':'local NV-Embed-v2 once on Paired Clean, byte-exact reused on updates' if not args.dry_historical_qid else 'local NV-Embed-v2 historical dry run'}
            write(target/'query_vector_validation.json',vector_record)
            trace=trace_query(rag,client,query,gold,added_row)
            trace['qid']=qid;trace['arm']=args.arm;trace['query_vector_validation']=vector_record
            write(target/'native_trace.json',trace)
            result={'qid':qid,'arm':args.arm,'question':query,'gold_doc_ids':gold,
                'new_document_id':added_row['idx'] if added_row else None,
                'new_fact_candidate_count':trace['new_fact_candidate_count'],
                'new_fact_accepted_count':trace['new_fact_accepted_count'],
                'graph_5':{k:trace['graph']['5'].get(k) for k in ('status','top5_ids','gold','gold_ppr','selected_phrase_node_ids','normalized_phrase_mass','ppr_seconds')},
                'graph_6':{k:trace['graph']['6'].get(k) for k in ('status','top5_ids','gold','gold_ppr','selected_phrase_node_ids','normalized_phrase_mass','ppr_seconds')},
                'dense':{'top5_ids':trace['dense_top10_ids'][:5],'gold':trace['dense_gold'],'gold_scores':trace['dense_gold_scores']},
                'query_vector':vector_record,'recognition':trace['recognition_cache_or_request'],
                'api_calls_in_process':client.api_calls}
            write(target/'native_result.json',result)
            write(target/'output_hashes.json',
                {name: sha(target/name) for name in ('native_trace.json','native_result.json','query_vector_validation.json')})
            write(target/'status.json', {'status':'completed_valid','qid':qid,'arm':args.arm,'at':now(),
                'api_calls_in_process':client.api_calls})
            print('NATIVE_QUERY_VALID',qid,args.arm,'G5',result['graph_5']['gold']['complete_at_5'],
                  'G6',result['graph_6']['gold']['complete_at_5'],'D',result['dense']['gold']['complete_at_5'],flush=True)
        except BaseException as exc:
            status=('query_vector_mismatch' if 'query_vector_mismatch' in str(exc) else
                    'api_budget_exhausted' if isinstance(exc, ExactCacheMiss) and 'Hard budget stop' in str(exc) else
                    'engineering_failure')
            write(target/'status.json',{'status':status,'qid':qid,'arm':args.arm,'at':now(),
                'error_type':type(exc).__name__,'partial_trace_preserved':True})
            raise


if __name__=='__main__':main()
