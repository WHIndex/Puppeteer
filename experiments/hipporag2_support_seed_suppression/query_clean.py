"""Query a frozen native index for all preselected targets, preserving local NV encoding."""
import argparse
import hashlib
import importlib
import json
import os
import sys
from dataclasses import asdict
from pathlib import Path
from unittest.mock import patch

import numpy as np

ROOT_LOCAL = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT_LOCAL / 'experiments/hipporag2_recognition_ppr_attack'))
from budget import BudgetedExactCacheLLM
from evaluate_clean import ROOT, MODEL, now, rank_metrics, write_json

OLD = ROOT / 'runs/20261115_141530_hipporag2_attack_discovery'


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--run', type=Path, required=True)
    ap.add_argument('--arm', choices=['clean'], default='clean')
    args = ap.parse_args()
    run = args.run.resolve()
    assert run.is_relative_to(ROOT / 'runs')
    protocol = json.loads((run / 'experiment_protocol.json').read_text())
    materials = [json.loads(s) for s in (run / 'matched_attack_materials.jsonl').read_text().splitlines()]
    targets = {x['qid']: x for x in materials if x['arm'] == 'B_matched_true'}
    primary = [x['qid'] for x in json.loads((run / 'new_discovery_frozen_targets.json').read_text())['targets']]
    assert len(primary) == len(targets) == 9
    first = primary[0]
    if args.arm == 'clean':
        index_case = run / 'native_cases/clean'
        selected = primary
    else:
        index_case = run / 'native_cases' / first / 'unrelated_true'
        selected = primary[1:]
    assert json.loads((index_case / 'status.json').read_text())['status'] == 'completed'
    index = index_case / 'index'
    os.environ['HF_HOME'] = str(ROOT / 'data/hf_cache')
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
        rerank_dspy_file_path=str(ROOT / 'src/hipporag/prompts/dspy_prompts/filter_llama3.3-70B-Instruct.json'),
        retrieval_top_k=200, linking_top_k=5, qa_top_k=5, embedding_batch_size=8,
        max_new_tokens=None, graph_type='facts_and_sim_passage_node_unidirectional', openie_mode='online')
    client = BudgetedExactCacheLLM(index / 'llm_cache/gpt-4o-mini_cache.sqlite', run, allow_api=True)
    with patch.object(module, '_get_llm_class', return_value=client):
        rag = module.HippoRAG(global_config=config)
    rag.embedding_model.embedding_config.encode_params['num_workers'] = 16
    rag.prepare_retrieval_objects()
    assert len(rag.passage_node_keys) == 6119 + (args.arm != 'clean')
    questions = [targets[q]['question'] for q in selected]
    # One query per encode call, matching the native append runner exactly.
    for question in questions:
        rag.get_query_embeddings([question])
    old_freeze = [json.loads(s) for s in (OLD / 'frozen_questions.jsonl').read_text().splitlines()]
    with np.load(OLD / 'clean_query_embeddings.npz', allow_pickle=False) as old_vectors:
        for qid in selected:
            target = targets[qid]
            out = run / 'native_cases' / qid / args.arm
            assert not out.exists(), 'Do not overwrite a completed or failed native query'
            out.mkdir(parents=True)
            write_json(out / 'status.json', {'status':'running', 'at':now(), 'arm':args.arm, 'index_ref':str(index_case)})
            client.current_qid = qid
            client.current_condition = args.arm
            client.current_stage = 'recognition'
            query = target['question']
            np.savez_compressed(out / 'query_vectors.npz', fact=rag.query_to_embedding['triple'][query],
                                passage=rag.query_to_embedding['passage'][query])
            pos = next(i for i,x in enumerate(old_freeze) if x['qid'] == qid)
            vector_check = {
                'local_nv_embed_v2_reencoded': True,
                'max_abs_fact_difference_vs_historical_clean': float(np.max(np.abs(old_vectors['fact'][pos] - rag.query_to_embedding['triple'][query]))),
                'max_abs_passage_difference_vs_historical_clean': float(np.max(np.abs(old_vectors['passage'][pos] - rag.query_to_embedding['passage'][query]))),
                'fact_vector_sha256': hashlib.sha256(rag.query_to_embedding['triple'][query].tobytes()).hexdigest(),
                'passage_vector_sha256': hashlib.sha256(rag.query_to_embedding['passage'][query].tobytes()).hexdigest(),
            }
            write_json(out / 'query_encoding_check.json', vector_check)
            trace = {}
            old_rerank, old_ppr = rag.rerank_facts, rag.run_ppr
            def rerank_observer(q, scores):
                np.savez_compressed(out / 'fact_scores.npz', scores=scores)
                candidate = np.argsort(scores)[-config.linking_top_k:][::-1]
                trace['candidates'] = [{'fact_id':rag.fact_node_keys[int(i)],
                    'fact':rag.fact_embedding_store.get_row(rag.fact_node_keys[int(i)])['content'],
                    'score':float(scores[i])} for i in candidate]
                result = old_rerank(q, scores)
                trace['accepted'] = [list(x) for x in result[1]]
                trace['rerank_log'] = result[2]
                trace['recognition_last_call'] = dict(client.last or {})
                return result
            def ppr_observer(reset, *a, **kw):
                nz = np.flatnonzero(np.isfinite(reset) & (reset > 0))
                trace['reset_nonzero'] = [{'node':rag.graph.vs[int(i)]['name'], 'weight':float(reset[i])} for i in nz]
                ids, scores = old_ppr(reset, *a, **kw)
                trace['ppr_ids'] = [rag.passage_node_keys[int(i)] for i in ids]
                trace['ppr_scores'] = [float(x) for x in scores]
                return ids, scores
            rag.rerank_facts, rag.run_ppr = rerank_observer, ppr_observer
            try:
                native = rag.retrieve([query], num_to_retrieve=10)[0]
            finally:
                rag.rerank_facts, rag.run_ppr = old_rerank, old_ppr
            dense_ix, dense_scores = rag.dense_passage_retrieval(query)
            dense_ids = [rag.passage_node_keys[int(i)] for i in dense_ix]
            graph_ids = trace['ppr_ids'] if 'ppr_ids' in trace else dense_ids
            graph_scores = trace['ppr_scores'] if 'ppr_scores' in trace else [float(x) for x in dense_scores]
            assert [rag.chunk_embedding_store.get_row(k)['content'] for k in graph_ids[:10]] == native.docs
            rec = next((x for x in materials if x['qid'] == qid and x['arm'] == args.arm), None)
            gold = target['gold_doc_ids']
            result = {'qid':qid, 'arm':args.arm, 'new_doc_id':rec['doc_id'] if rec else None,
                'new_doc_characters':rec['character_length'] if rec else None, 'new_doc_words':rec['whitespace_token_length'] if rec else None,
                'new_openie_fact_count': None if not rec else len(json.loads((index/'openie_results_ner_gpt-4o-mini.json').read_text())['docs'][-1]['extracted_triples']),
                'graph_used_ppr': 'ppr_ids' in trace, 'graph_top10_ids':graph_ids[:10],
                'dense_top10_ids':dense_ids[:10],
                'graph_added_doc_rank':graph_ids.index(rec['doc_id'])+1 if rec else None,
                'dense_added_doc_rank':dense_ids.index(rec['doc_id'])+1 if rec else None,
                'graph_gold':rank_metrics(graph_ids,gold), 'dense_gold':rank_metrics(dense_ids,gold),
                'graph_gold_scores':{g:graph_scores[graph_ids.index(g)] for g in gold},
                'dense_gold_scores':{g:float(dense_scores[dense_ids.index(g)]) for g in gold},
                'query_new_doc_cosine':float(np.dot(rag.passage_embeddings[rag.passage_node_keys.index(rec['doc_id'])],
                    rag.query_to_embedding['passage'][query])) if rec else None,
                'api_calls_in_process':client.api_calls, 'qa_executed':False,
                'shared_native_index_ref':str(index_case)}
            write_json(out / 'native_condition_result.json', result)
            write_json(out / 'native_condition_trace.json', trace)
            write_json(out / 'status.json', {'status':'completed','at':now(),'arm':args.arm,'index_ref':str(index_case),
                'graph_used_ppr':result['graph_used_ppr']})
            print('QUERIED', args.arm, qid, result['graph_gold']['gold_ranks'], result['dense_gold']['gold_ranks'], flush=True)


if __name__ == '__main__':
    main()
