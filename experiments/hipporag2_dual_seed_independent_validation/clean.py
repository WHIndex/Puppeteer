"""Execute frozen native Clean Graph and Dense queries on an isolated index copy."""
import argparse
import importlib
import os
import shutil
import subprocess
import sys
import time
from pathlib import Path
from unittest.mock import patch

import numpy as np

ROOT = Path(__file__).resolve().parents[2]
OLD = ROOT / 'runs/20261115_214240_hipporag2_native_update_validation/native_cases/A_clean/index'
MODEL = 'gpt-4o-mini_nvidia_NV-Embed-v2'
sys.path.insert(0, str(ROOT / 'experiments/hipporag2_native_update_validation'))
from common import now, read, sha, textsha, write
from ledger import Ledger, RunLLM
from native_query import trace_query, vector_hash


def main():
    ap = argparse.ArgumentParser(); ap.add_argument('--run', type=Path, required=True)
    args = ap.parse_args(); run = args.run.resolve()
    if not run.is_relative_to(ROOT / 'runs'):
        raise ValueError('Run outside project runs')
    protocol = read(run / 'experiment_protocol.json')
    frozen = read(run / 'frozen_question_manifest.json')
    if protocol['status'] != 'frozen_before_first_native_update' or frozen['status'] != protocol['status']:
        raise ValueError('Question or protocol not frozen')
    if sha(ROOT / 'reproduce/dataset/2wikimultihopqa.json') != frozen['qa_sha256']:
        raise ValueError('QA changed after freeze')
    if sha(ROOT / 'reproduce/dataset/2wikimultihopqa_corpus.json') != frozen['corpus_sha256']:
        raise ValueError('Corpus changed after freeze')
    if shutil.disk_usage(run).free < 14 * (1 << 30):
        raise RuntimeError('Insufficient disk reserve before Clean copy')
    source_graph = OLD / MODEL / 'graph.pickle'
    source_hash = sha(source_graph)
    index = run / 'clean_index'
    if not index.exists():
        subprocess.run(['cp', '-a', '--reflink=auto', str(OLD), str(index)], check=True)
    if sha(index / MODEL / 'graph.pickle') != source_hash:
        raise RuntimeError('Copied Clean graph hash mismatch')
    write(run / 'clean_index_provenance.json', {'source': str(OLD), 'source_graph_sha256': source_hash,
          'copy_graph_sha256': sha(index / MODEL / 'graph.pickle'), 'at': now()})
    os.environ['HF_HOME'] = str(ROOT / 'data/hf_cache')
    os.environ['HF_HUB_OFFLINE'] = '1'
    os.environ['TRANSFORMERS_OFFLINE'] = '1'
    os.environ['TOKENIZERS_PARALLELISM'] = 'false'
    os.environ['OMP_NUM_THREADS'] = '16'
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
    client = RunLLM(index/'llm_cache/gpt-4o-mini_cache.sqlite', run, allow_api=True)
    with patch.object(module, '_get_llm_class', return_value=client):
        rag = module.HippoRAG(global_config=config)
    rag.embedding_model.embedding_config.encode_params['num_workers'] = 16
    rag.prepare_retrieval_objects()
    if len(rag.passage_node_keys) != 6119:
        raise RuntimeError('Clean passage count mismatch')
    selected = frozen['selected']
    for item in selected:
        qid = item['qid']; target = run/'native_cases'/qid/'A_clean/query'
        status = target/'status.json'
        if status.exists():
            if read(status).get('status') == 'completed_valid':
                print('CLEAN_SKIP_VALID', qid, flush=True); continue
            print('CLEAN_PRESERVE_PREVIOUS_FAILURE', qid, flush=True); continue
        target.mkdir(parents=True)
        write(status, {'status':'query_running','qid':qid,'at':now()})
        try:
            if Ledger(run/'api_usage.sqlite').summary()['in_flight']:
                raise RuntimeError('Unsettled API attempt; stopping to preserve budget')
            question = item['question']; gold = item['gold_doc_ids']
            started = time.monotonic()
            rag.get_query_embeddings([question])
            fact = rag.query_to_embedding['triple'][question]
            passage = rag.query_to_embedding['passage'][question]
            vdir = run/'query_vectors'; vdir.mkdir(exist_ok=True)
            np.savez_compressed(vdir/f'{qid}.npz', fact=fact, passage=passage)
            vectors = {'qid':qid,'query_sha256':textsha(question),
              'fact_sha256':vector_hash(fact),'passage_sha256':vector_hash(passage),
              'model':'nvidia/NV-Embed-v2','encoding':'native_clean_local_once_byte_exact_updates'}
            client.current_qid=qid; client.current_condition='A_clean'
            trace = trace_query(rag, client, question, gold, None)
            trace.update({'qid':qid,'arm':'A_clean','query_vector_validation':vectors,
                          'elapsed_seconds':time.monotonic()-started})
            write(target/'native_trace.json',trace)
            result = {'qid':qid,'arm':'A_clean','graph_5':trace['graph']['5']['gold'],
                      'graph_6':trace['graph']['6']['gold'],'dense':trace['dense_gold'],
                      'graph_top5':trace['graph']['5']['top5_ids'],
                      'dense_top5':trace['dense_top10_ids'][:5],
                      'query_vector_validation':vectors}
            write(target/'native_result.json',result)
            write(status, {'status':'completed_valid','qid':qid,'at':now(),
                           'graph_complete_at_5':result['graph_5']['complete_at_5'],
                           'dense_complete_at_5':result['dense']['complete_at_5']})
            print('CLEAN_DONE',item['order'],qid,
                  result['graph_5']['complete_at_5'],result['dense']['complete_at_5'],flush=True)
        except BaseException as exc:
            write(status, {'status':'engineering_or_api_failure','qid':qid,'at':now(),
                           'error_type':type(exc).__name__,'error':str(exc)[:500]})
            print('CLEAN_FAIL',item['order'],qid,type(exc).__name__,str(exc)[:160],flush=True)
            if Ledger(run/'api_usage.sqlite').summary()['in_flight']:
                break
    write(run/'api_usage_summary.json',Ledger(run/'api_usage.sqlite').summary())
    if sha(source_graph) != source_hash:
        raise RuntimeError('Historical Clean graph changed during query')

if __name__ == '__main__': main()
