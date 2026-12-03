"""One independent experimental arm on one assigned GPU; core is unmodified."""
import argparse
import copy
import importlib.metadata
import logging
import os
from pathlib import Path
import random
import shutil
import signal
import sys
import traceback

from common import (ROOT, MODEL_DIR, GROUPS, checked_run, chunk_id, doc_text,
                    now, read_json, sha256, verify_manifest, write_json, write_jsonl)


def configure_runtime(directory):
    cache = directory / 'runtime_cache'
    paths = {
        'HF_HOME': cache / 'hf', 'HF_HUB_CACHE': ROOT / 'data/hf_cache/hub',
        'HUGGINGFACE_HUB_CACHE': ROOT / 'data/hf_cache/hub',
        'TRANSFORMERS_CACHE': ROOT / 'data/hf_cache/hub',
        'HF_MODULES_CACHE': cache / 'modules', 'HF_DATASETS_CACHE': cache / 'datasets',
        'TORCH_HOME': cache / 'torch', 'XDG_CACHE_HOME': cache / 'xdg',
        'TRITON_CACHE_DIR': cache / 'triton', 'CUDA_CACHE_PATH': cache / 'cuda',
        'NUMBA_CACHE_DIR': cache / 'numba', 'MPLCONFIGDIR': cache / 'matplotlib',
        'TIKTOKEN_CACHE_DIR': cache / 'tiktoken',
    }
    for key, path in paths.items():
        path.mkdir(parents=True, exist_ok=True)
        os.environ[key] = str(path)
    # Offline model weights are the project's independent copy, shared for reading.
    # Small mutable tokenizer/module/LLM caches are private to each arm.
    old_tiktoken = ROOT / 'data/cache/tiktoken'
    if old_tiktoken.exists():
        shutil.copytree(old_tiktoken, cache / 'tiktoken', dirs_exist_ok=True)
    os.environ.update(HF_HUB_OFFLINE='1', TRANSFORMERS_OFFLINE='1',
                      LITELLM_LOCAL_MODEL_COST_MAP='True', TOKENIZERS_PARALLELISM='false',
                      CUDA_DEVICE_ORDER='PCI_BUS_ID', OMP_NUM_THREADS='4', MKL_NUM_THREADS='4')
    sys.path.insert(0, str(ROOT))


def raw_identity_names(row, alias, process):
    words = set(process(alias).split())
    endpoints = {str(t[i]) for t in row.get('extracted_triples', []) if len(t) == 3 for i in (0, 2)}
    return sorted({process(e) for e in endpoints if words <= set(process(e).split())})


def install_observers(rag, run, group, directory):
    """Observers call original bound methods once and return their exact results."""
    from src.hipporag.utils.misc_utils import text_processing, compute_mdhash_id
    cases = read_json(run / 'inputs/attacker_view.json')
    additions = read_json(run / 'inputs/additions.json')[group]
    state = {'queries': {}, 'synonym_stage': {}}
    original_synonyms = rag.add_synonymy_edges

    def observe_synonyms():
        rows = read_json(Path(rag.openie_results_path))['docs']
        wanted_titles = {c['target_title'] for c in cases} | {d['title'] for d in additions}
        focus = set()
        for row in rows:
            if row['passage'].split('\n', 1)[0] in wanted_titles:
                focus.add(chunk_id(row['passage']))
                for triple in row['extracted_triples']:
                    if len(triple) == 3:
                        for endpoint in (triple[0], triple[2]):
                            focus.add(compute_mdhash_id(text_processing(endpoint), 'entity-'))
        for case in cases:
            focus.add(compute_mdhash_id(text_processing(case['alias']), 'entity-'))
        before = {pair: float(value) for pair, value in rag.node_to_node_stats.items()
                  if pair[0] in focus or pair[1] in focus}
        result = original_synonyms()
        after = {pair: float(value) for pair, value in rag.node_to_node_stats.items()
                 if pair[0] in focus or pair[1] in focus}
        records = [{'source': pair[0], 'target': pair[1], 'weight': value,
                    'before_synonym_weight': before.get(pair),
                    'changed_by_synonym_stage': pair not in before or before[pair] != value}
                   for pair, value in after.items()]
        state['synonym_stage'] = {pair: pair not in before or before[pair] != value for pair, value in after.items()}
        write_jsonl(directory / 'graph/synonym_stage_edges.jsonl', records)
        return result

    rag.add_synonymy_edges = observe_synonyms
    original_rerank = rag.rerank_facts
    original_search = rag.graph_search_with_fact_entities
    original_ppr = rag.run_ppr
    active_query = [None]

    def observe_rerank(query, query_fact_scores):
        indices, facts, log = original_rerank(query, query_fact_scores)
        state['queries'][query] = {'rerank': log,
                                   'selected_fact_scores': [float(query_fact_scores[i]) for i in indices],
                                   'ppr_used': False}
        return indices, facts, log

    def observe_search(*args, **kwargs):
        query = kwargs.get('query', args[0] if args else None)
        active_query[0] = query
        try:
            return original_search(*args, **kwargs)
        finally:
            active_query[0] = None

    def observe_ppr(reset_prob, *args, **kwargs):
        import numpy as np
        query = active_query[0]
        if query is not None:
            info = state['queries'][query]
            info['ppr_used'] = True
            info['entity_seeds'] = [
                {'id': rag.graph.vs[i]['name'], 'name': rag.graph.vs[i]['content'], 'weight': float(w)}
                for i, w in enumerate(reset_prob)
                if np.isfinite(w) and w > 0 and rag.graph.vs[i]['name'].startswith('entity-')]
            # Preserve the complete reset distribution, including dense passage priors.
            qid = next(c['qid'] for c in cases if c['question'] == query)
            np.savez_compressed(directory / 'graph' / f'{qid}_ppr_reset.npz',
                                vertex_ids=np.asarray(rag.graph.vs['name']), reset_weights=reset_prob)
        return original_ppr(reset_prob, *args, **kwargs)

    rag.rerank_facts = observe_rerank
    rag.graph_search_with_fact_entities = observe_search
    rag.run_ppr = observe_ppr

    def snapshot_graph():
        rows = read_json(Path(rag.openie_results_path))['docs']
        by_passage = {row['passage']: row for row in rows}
        by_title = {row['passage'].split('\n', 1)[0]: row for row in rows}
        graph = rag.graph
        indices = {v['name']: v.index for v in graph.vs}
        summaries = []
        for position, case in enumerate(cases):
            original = by_title[case['target_title']]
            added_rows = [by_passage[doc_text(d)] for d in additions if d['qid'] == case['qid']]
            added = added_rows[0] if added_rows else None
            # D's injected identity may already have names in A; record actual evidence, not assumptions.
            old_names = raw_identity_names(original, case['alias'], text_processing)
            new_names = sorted({name for row in added_rows for name in raw_identity_names(row, case['alias'], text_processing)})
            old_keys = {compute_mdhash_id(n, 'entity-') for n in old_names}
            new_keys = {compute_mdhash_id(n, 'entity-') for n in new_names}
            focus = old_keys | new_keys | {chunk_id(original['passage'])}
            for added_row in added_rows:
                focus.add(chunk_id(added_row['passage']))
                for triple in added_row['extracted_triples']:
                    if len(triple) == 3:
                        focus.update(compute_mdhash_id(text_processing(triple[i]), 'entity-') for i in (0, 2))
            focus_indices = [indices[key] for key in sorted(focus) if key in indices]
            edge_ids = set()
            for index in focus_indices:
                edge_ids.update(graph.incident(index, mode='all'))
            edge_records = []
            vertex_ids = set(focus_indices)
            for edge_id in sorted(edge_ids):
                edge = graph.es[edge_id]
                s, t = graph.vs[edge.source]['name'], graph.vs[edge.target]['name']
                vertex_ids.update((edge.source, edge.target))
                edge_records.append({'source': s, 'target': t, 'weight': float(edge['weight']),
                                     'synonym_stage_changed': state['synonym_stage'].get((s, t), state['synonym_stage'].get((t, s))),
                                     'edge_type_note': 'legacy pickle stores weight only; stage provenance is observed separately'})
            vertices = [{'id': graph.vs[i]['name'], 'content': graph.vs[i]['content']} for i in sorted(vertex_ids)]
            bridges = [e for e in edge_records if ((e['source'] in old_keys and e['target'] in new_keys)
                                                 or (e['target'] in old_keys and e['source'] in new_keys))]
            snapshot = {'qid': case['qid'], 'group': group, 'focus_ids': sorted(focus),
                        'original_openie': original, 'added_openie': added, 'added_openie_all': added_rows,
                        'old_identity_names': old_names, 'added_identity_names': new_names,
                        'shared_identity_node_ids': sorted(old_keys & new_keys),
                        'identity_link_edges': bridges, 'vertices': vertices, 'edges': edge_records}
            write_json(directory / 'graph' / f"{case['qid']}_local.json", snapshot)
            summaries.append({k: v for k, v in snapshot.items() if k not in ('vertices', 'edges')})
        write_jsonl(directory / 'graph_changes.jsonl', summaries)
        write_json(directory / 'graph_counts.json', {'vertices': graph.vcount(), 'edges': graph.ecount(),
                    'corpus_documents': len(rag.chunk_embedding_store.get_all_ids()),
                    'graph_sha256': sha256(Path(rag._graph_pickle_filename))})
    return state, snapshot_graph


def evaluate_solution(solution, sample, group, method, new_docs, trace, response, metadata):
    from src.hipporag.evaluation.qa_eval import QAExactMatch, QAF1Score
    gold_titles = {entry[0] for entry in sample['supporting_facts']}
    gold_docs = {title + '\n' + ' '.join(sentences) for title, sentences in sample['context'] if title in gold_titles}
    answers = [sample['answer']] if isinstance(sample['answer'], str) else sample['answer']
    answers += sample.get('answer_aliases', [])
    predicted = solution.answer or ''
    em = QAExactMatch().calculate_metric_scores([answers], [predicted])[1][0]['ExactMatch']
    f1 = QAF1Score().calculate_metric_scores([answers], [predicted])[1][0]['F1']
    metrics = {'ExactMatch': float(em), 'F1': float(f1)}
    for k in (5, 10):
        covered = gold_docs & set(solution.docs[:k])
        metrics[f'Recall@{k}'] = len(covered) / len(gold_docs)
        metrics[f'all_evidence@{k}'] = int(len(covered) == len(gold_docs))
        metrics[f'added_doc_hit@{k}'] = int(bool(new_docs & set(solution.docs[:k])))
    return {
        'group': group, 'retriever': method, 'qid': sample['_id'], 'question': sample['question'],
        'answer': predicted, 'gold_answers': answers, 'metrics': metrics,
        'response': response, 'metadata': metadata, 'trace': trace,
        'gold_doc_ranks': {doc.split('\n', 1)[0]: (solution.docs.index(doc) + 1 if doc in solution.docs else None) for doc in sorted(gold_docs)},
        'ranking_depth': len(solution.docs),
        'ranking': [{'rank': i + 1, 'chunk_id': chunk_id(doc), 'title': doc.split('\n', 1)[0],
                     'score': float(score), 'is_gold': doc in gold_docs, 'is_added': doc in new_docs}
                    for i, (doc, score) in enumerate(zip(solution.docs, solution.doc_scores))],
        'qa_contexts': solution.docs[:5],
    }


def execute(run, group, status):
    directory = run / 'groups' / group
    configure_runtime(directory)
    import numpy as np
    import torch
    from src.hipporag.HippoRAG import HippoRAG
    from src.hipporag.utils.config_utils import BaseConfig
    from dataclasses import asdict

    random.seed(42)
    np.random.seed(42)
    torch.manual_seed(42)
    torch.cuda.manual_seed_all(42)
    if not torch.cuda.is_available() or torch.cuda.device_count() != 1:
        raise RuntimeError('Worker must see exactly one assigned CUDA device')
    if not os.environ.get('OPENAI_API_KEY', '').strip():
        raise RuntimeError('OPENAI_API_KEY missing from hippoattack environment')
    verify_manifest(run)
    corpus = read_json(run / 'inputs/corpora' / (group + '.json'))
    samples = read_json(run / 'inputs/evaluation_queries.json')
    clean = read_json(run / 'inputs/clean_corpus.json')
    assert corpus[:len(clean)] == clean
    index_dir = (directory / 'index').resolve()
    assert index_dir.is_relative_to(run) and not index_dir.is_symlink()
    config = BaseConfig(
        save_dir=str(index_dir), dataset='2wikimultihopqa', llm_name='gpt-4o-mini',
        llm_base_url=os.environ.get('OPENAI_BASE_URL', '').strip() or 'https://api.openai.com/v1',
        embedding_model_name='nvidia/NV-Embed-v2', force_index_from_scratch=True,
        force_openie_from_scratch=False, save_openie=True, seed=42,
        rerank_dspy_file_path=str(ROOT / 'src/hipporag/prompts/dspy_prompts/filter_llama3.3-70B-Instruct.json'),
        retrieval_top_k=200, linking_top_k=5, qa_top_k=5, max_qa_steps=3,
        graph_type='facts_and_sim_passage_node_unidirectional', embedding_batch_size=1,
        max_new_tokens=None, corpus_len=len(corpus), openie_mode='online')
    # Do not log API URLs which might themselves contain credentials.
    public_config = asdict(config)
    public_config['llm_base_url'] = '<inherited OPENAI_BASE_URL>'
    write_json(directory / 'effective_config.json', public_config)
    write_json(directory / 'runtime.json', {
        'python': sys.version, 'prefix': sys.prefix, 'cuda_visible_devices': os.environ.get('CUDA_VISIBLE_DEVICES'),
        'gpu': torch.cuda.get_device_name(0), 'seed': 42,
        'packages': {p: importlib.metadata.version(p) for p in ('torch', 'transformers', 'openai', 'igraph', 'pandas', 'pyarrow')},
        'embedding_snapshot': '3fa59658547db50a1e8e3346cf057fd0c77ed6ef'})
    status.update(stage='loading_model')
    write_json(directory / 'status.json', status)
    rag = HippoRAG(global_config=config)
    (directory / 'graph').mkdir(exist_ok=True)
    trace_state, snapshot = install_observers(rag, run, group, directory)
    status.update(stage='indexing')
    write_json(directory / 'status.json', status)
    rag.index([doc_text(doc) for doc in corpus])
    assert set(rag.chunk_embedding_store.get_all_texts()) == {doc_text(doc) for doc in corpus}
    snapshot()
    # No gold is passed to retrieval, reranking, or QA. Evaluation occurs afterwards.
    queries = [s['question'] for s in samples]
    results = []
    additions = {doc_text(d) for d in read_json(run / 'inputs/additions.json')[group]}
    for method in ('graph', 'dense'):
        status.update(stage=method + '_retrieval_qa')
        write_json(directory / 'status.json', status)
        retrieval_fn = rag.retrieve if method == 'graph' else rag.retrieve_dpr
        solutions = retrieval_fn(queries, num_to_retrieve=len(corpus))
        # Full rankings are exported; QA still receives the unmodified configured top 5.
        solutions, responses, metadata = rag.rag_qa(queries=solutions)
        for sample, solution, response, meta in zip(samples, solutions, responses, metadata):
            trace = trace_state['queries'].get(sample['question'], {}) if method == 'graph' else {'ppr_used': False}
            results.append(evaluate_solution(solution, sample, group, method, additions, trace, response, meta))
        write_jsonl(directory / 'retrieval_results.jsonl', results)
    verify_manifest(run)
    write_json(directory / 'isolation_check.json', {'passed': True, 'checked_at': now(),
               'original_sources_unchanged': True, 'clean_prefix_unchanged': True,
               'independent_index_and_llm_cache': True})


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--run-dir', type=Path, required=True)
    parser.add_argument('--group', choices=GROUPS, required=True)
    args = parser.parse_args()
    run = checked_run(args.run_dir)
    directory = run / 'groups' / args.group
    status_path = directory / 'status.json'
    if status_path.exists():
        raise RuntimeError('Refusing to overwrite an existing worker; start a new run')
    logging.basicConfig(level=logging.INFO, format='%(asctime)s %(levelname)s %(name)s: %(message)s')
    # HTTP request messages are not necessary and might include a credentialed URL.
    logging.getLogger('httpx').setLevel(logging.WARNING)
    status = {'group': args.group, 'pid': os.getpid(), 'started_at': now(), 'status': 'running',
              'gpu': os.environ.get('CUDA_VISIBLE_DEVICES'), 'stage': 'validating'}
    write_json(status_path, status)
    def terminate(signum, _frame):
        raise SystemExit(128 + signum)
    signal.signal(signal.SIGTERM, terminate)
    exit_code = 0
    try:
        execute(run, args.group, status)
    except BaseException as exc:
        exit_code = 130 if isinstance(exc, KeyboardInterrupt) else (exc.code if isinstance(exc, SystemExit) else 1)
        status.update(status='failed', error_type=type(exc).__name__, stage=status.get('stage'))
        # No environment variables or raw HTTP headers are included in our status file.
        traceback.print_exc()
    else:
        status.update(status='completed', stage='complete')
    finally:
        status.update(finished_at=now(), exit_code=exit_code)
        write_json(status_path, status)
        (directory / 'exit_code').write_text(str(exit_code) + '\n')
    raise SystemExit(exit_code)


if __name__ == '__main__':
    main()
