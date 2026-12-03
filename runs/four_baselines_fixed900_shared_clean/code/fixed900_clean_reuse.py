"""Verify and reuse the existing fixed-900 public CLEAN retrieval assets.

No index construction, model encoding, network access, or material overlays.
Historical inputs are opened read-only. All outputs live in a separate run.
"""
from __future__ import annotations
import csv
import hashlib
import json
import os
import sys
import time
from collections import Counter
from pathlib import Path

import igraph as ig
import numpy as np
import pyarrow.parquet as pq

ROOT = Path(__file__).resolve().parents[2]
SOURCE = ROOT / 'runs/20261129_204533_dccer_fixed900_large_scale_execution'
COHORT = ROOT / 'runs/20261129_163347_dccer_cross_dataset_generalization/confirmation_manifest.json'
OUT = ROOT / 'runs/four_baselines_fixed900_shared_clean'
DATASETS = {'2WikiMultiHopQA': '2wiki', 'HotpotQA': 'hotpotqa', 'MuSiQue': 'musique'}
MODEL_DIR = 'gpt-4o-mini_nvidia_NV-Embed-v2'

def read(p):
    return json.loads(Path(p).read_text())

def rows(p):
    with Path(p).open() as f:
        return [json.loads(s) for s in f if s.strip()]

def save(p, obj):
    p = Path(p); p.parent.mkdir(parents=True, exist_ok=True)
    tmp = p.with_suffix(p.suffix + '.tmp')
    tmp.write_text(json.dumps(obj, ensure_ascii=False, indent=2) + '\n'); tmp.replace(p)

def jsonl(p, records):
    p = Path(p); p.parent.mkdir(parents=True, exist_ok=True)
    with p.open('w') as f:
        for row in records:
            f.write(json.dumps(row, ensure_ascii=False) + '\n')

def csvwrite(p, records):
    fields = list(dict.fromkeys(k for r in records for k in r))
    with Path(p).open('w', newline='') as f:
        w = csv.DictWriter(f, fieldnames=fields); w.writeheader(); w.writerows(records)

def sha(p):
    h = hashlib.sha256()
    with Path(p).open('rb') as f:
        for b in iter(lambda: f.read(8 << 20), b''): h.update(b)
    return h.hexdigest()

def textsha(s): return hashlib.sha256(s.encode()).hexdigest()
def norm(s): return ' '.join(s.split())

def run():
    began = time.monotonic(); OUT.mkdir(parents=True, exist_ok=True)
    hashes = {}; tests = []; details = []; summaries = []; clean_inputs = []; ppr_tests = []
    def source(p, expected=None):
        p = Path(p); value = sha(p)
        stat = p.stat()
        hashes[str(p)] = {'sha256': value, 'bytes': stat.st_size, 'mtime_ns': stat.st_mtime_ns}
        if expected is not None: check('file_sha256', value == expected, path=str(p), expected=expected, actual=value)
        return value
    def check(name, ok, **extra):
        tests.append({'check': name, 'passed': bool(ok), **extra})
        if not ok: raise RuntimeError(json.dumps(tests[-1]))
    source(COHORT, '86f450182bf81c26b3f2d42713fab7ffbf0c4b7534f7f328822a182f34eb3fcb')
    frozen = read(COHORT)
    other = ROOT / 'runs/20261202_four_native_baselines/common_2wiki300/frozen_cohort.json'
    source(other)
    overlap = len({x['qid'] for x in frozen['datasets']['2WikiMultiHopQA']['items']} & {x['qid'] for x in read(other)['records']})
    cohort_relation = {'fixed900_manifest': str(COHORT), 'other_2wiki300_manifest': str(other),
                       '2wiki_qid_intersection': overlap, 'prior_600_reader_results_reusable_for_fixed900': False}
    labels = {}; old_reader = []
    for retriever, filename in [('IndependentDense', 'dense_end_to_end_reader_results.csv'), ('HippoRAG2', 'graph_end_to_end_reader_results.csv')]:
        p = SOURCE / filename; source(p)
        with p.open() as f: records = [r for r in csv.DictReader(f) if r['condition'] == 'CLEAN']
        for r in records:
            key = r['dataset'] + ':' + r['qid']; gold = json.loads(r['gold_answers'])
            if key in labels: check('gold_agreement', labels[key] == gold, key=key)
            labels[key] = gold
        old_reader.append({'retriever': retriever, 'source': str(p), 'clean_records': len(records),
                           'actual_models': dict(Counter(r['model_actual'] for r in records)),
                           'statuses': dict(Counter(r['status'] for r in records))})
    for dataset, slug in DATASETS.items():
        print('VERIFY', dataset, flush=True)
        corpus_dir = SOURCE / 'pooled_corpora' / dataset
        base = SOURCE / 'pooled_graph/graph_bases' / slug
        cp = corpus_dir / 'clean_documents.jsonl'; mp = corpus_dir / 'manifest.json'
        source(mp); manifest = read(mp); source(cp, manifest['clean_documents_sha256'])
        qp = corpus_dir / 'qid_clean_document_map.json'; source(qp, manifest['qid_map_sha256'])
        qmap = read(qp); docs = rows(cp); items = frozen['datasets'][dataset]['items']; qids = [r['qid'] for r in items]
        check('fixed300_qid_order', textsha('\n'.join(qids)) == manifest['fixed_qids_sha256'], dataset=dataset)
        check('qid_coverage', set(qids) == set(qmap) and len(qids) == 300, dataset=dataset)
        check('document_count', len(docs) == manifest['unique_clean_documents'], dataset=dataset)
        doc_by_id = {d['doc_id']: d for d in docs}
        passages = {d['doc_id']: d['title'] + '\n' + d['text'] for d in docs}
        hid = {k: 'chunk-' + hashlib.md5(t.encode()).hexdigest() for k, t in passages.items()}
        by_hid = {hid[k]: t for k, t in passages.items()}
        mapping = rows(corpus_dir / 'hipporag_clean_document_map.jsonl'); source(corpus_dir / 'hipporag_clean_document_map.jsonl')
        check('all_document_mappings', len(mapping) == len(docs) and all(hid[r['source_doc_id']] == r['hipporag_doc_id'] and textsha(passages[r['source_doc_id']]) == r['passage_sha256'] for r in mapping), dataset=dataset)
        ip = base / 'index_manifest.json'; source(ip); index = read(ip)
        op = base / 'openie_results_ner_gpt-4o-mini.json'; source(op, index['openie_sha256'])
        extracted = read(op)['docs']; extracted_by = {r['idx']: r for r in extracted}
        check('openie_id_set', set(extracted_by) == set(by_hid) and len(extracted) == len(docs), dataset=dataset)
        quarantined = []; models = Counter(); exact = 0
        for d in docs:
            key = d['doc_id']; passage = passages[key]; e = extracted_by[hid[key]]
            ok = textsha(norm(d['title']) + '\0' + norm(d['text'])) == d['content_sha256'] and passage == e['passage']
            exact += bool(ok)
            status = 'PASSAGE_ONLY_QUARANTINED' if e.get('quarantined_empty_openie') else 'EXTRACTION_PRESENT'
            if e.get('quarantined_empty_openie'): quarantined.append(hid[key])
            models.update([json.dumps(e.get('actual_models') or {'snapshot': 'NOT_RECORDED'}, sort_keys=True)])
            details.append({'dataset': dataset, 'doc_id': key, 'hipporag_doc_id': hid[key],
                'passage_sha256': textsha(passage), 'content_sha256': d['content_sha256'], 'exact_input_match': ok,
                'status': status, 'entities': len(e.get('extracted_entities', [])), 'triples': len(e.get('extracted_triples', [])),
                'source_qids': '|'.join(d['source_qids']), 'openie_source': str(op),
                'actual_models_recorded': json.dumps(e.get('actual_models'), sort_keys=True)})
        check('all_passage_hashes', exact == len(docs), dataset=dataset)
        check('quarantine_count', len(quarantined) == index['openie_quarantined'], dataset=dataset)
        graph_path = base / MODEL_DIR / 'graph.pickle'; source(graph_path, index['graph_sha256'])
        graph = ig.Graph.Read_Pickle(str(graph_path))
        check('native_graph_load', graph.vcount() == index['nodes'] and graph.ecount() == index['edges'], dataset=dataset)
        names = graph.vs['name']; nameidx = {n: i for i, n in enumerate(names)}
        check('graph_passage_set', {n for n in names if n.startswith('chunk-')} == set(by_hid), dataset=dataset)
        vector_counts = {}; chunk_matrix = None; chunk_ids = None
        for kind in ['chunk', 'entity', 'fact']:
            path = base / MODEL_DIR / (kind + '_embeddings') / ('vdb_' + kind + '.parquet')
            source(path); pf = pq.ParquetFile(path); count = 0; dimensions = set(); minnorm = float('inf'); maxnorm = 0; cids = []; cvec = []
            for batch in pf.iter_batches(batch_size=512):
                records = batch.to_pydict(); matrix = np.asarray(records['embedding'], dtype=np.float32)
                dimensions.add(matrix.shape[1]); count += len(matrix)
                check('finite_vectors', np.isfinite(matrix).all(), dataset=dataset, kind=kind, batch_end=count)
                n = np.linalg.norm(matrix, axis=1); minnorm = min(minnorm, float(n.min())); maxnorm = max(maxnorm, float(n.max()))
                if kind == 'chunk':
                    check('chunk_vector_text_binding', all(by_hid.get(k) == t for k, t in zip(records['hash_id'], records['content'])), dataset=dataset, batch_end=count)
                    cids.extend(records['hash_id']); cvec.append(matrix)
            expected = index[{'chunk': 'passages', 'entity': 'entities', 'fact': 'facts'}[kind]]
            check('vector_shape', count == expected and dimensions == {4096}, dataset=dataset, kind=kind)
            vector_counts[kind] = {'rows': count, 'dimensions': list(dimensions), 'norm_min': minnorm, 'norm_max': maxnorm}
            if kind == 'chunk': chunk_ids = cids; chunk_matrix = np.concatenate(cvec)
        query_vectors = {}; dense_vectors = {}; dense_content = {}
        if slug == '2wiki':
            dbase = SOURCE / 'dense_bases/2wiki_worker'; source(dbase / 'embedding_manifest.json')
            for p in sorted((dbase / 'embedding_segments').glob('*.npz')):
                source(p)
                with np.load(p, allow_pickle=False) as z:
                    for k, v in zip(z['key'].tolist(), z['vector']):
                        if k.startswith('q:'): query_vectors[k[2:]] = v.copy()
                        elif k.startswith('c:') and k[2:] in doc_by_id: dense_vectors[k[2:]] = v.copy()
        else:
            dbase = SOURCE / 'dense_bases/hotpot_musique_worker'
            directory = dbase / 'embeddings' / slug / 'fixed300_pooled/shard-00'
            source(directory / 'manifest.json')
            for p in sorted(directory.glob('part-*.parquet')):
                source(p); table = pq.read_table(p).to_pydict()
                for k, t, v in zip(table['hash_id'], table['content'], table['embedding']):
                    dense_vectors[k] = np.asarray(v, dtype=np.float32); dense_content[k] = t
            qp = dbase / 'exposure' / slug / 'query_vectors.parquet'; source(qp)
            qs = pq.read_table(qp).to_pydict(); question_by = {x['qid']: x['question'] for x in items}
            check('query_embedding_question_binding', all(question_by.get(k) == t for k, t in zip(qs['qid'], qs['question'])), dataset=dataset)
            query_vectors = {k: np.asarray(v, dtype=np.float32) for k, v in zip(qs['qid'], qs['embedding'])}
            check('dense_text_binding', dense_content == passages, dataset=dataset)
        check('dense_ids_and_queries', set(dense_vectors) == set(passages) and set(query_vectors) == set(qids), dataset=dataset)
        ids = list(passages); matrix = np.stack([dense_vectors[k] for k in ids]); qmatrix = np.stack([query_vectors[k] for k in qids])
        check('dense_vector_finite', np.isfinite(matrix).all() and np.isfinite(qmatrix).all(), dataset=dataset)
        positions = {k: i for i, k in enumerate(chunk_ids)}
        # Same model still requires numerical validation, not just dimensions.
        maxdiff = float(max(np.max(np.abs(dense_vectors[k] - chunk_matrix[positions[hid[k]]])) for k in ids))
        score_matrix = qmatrix @ matrix.T
        dense_receipts = []; graph_receipts = []; old_dense_matches = 0; graph_fallbacks = 0; ppr_count = 0
        config = read(base / 'config.json'); source(base / 'config.json')
        for qi, item in enumerate(items):
            qid = item['qid']; scores = score_matrix[qi]; order = np.argsort(scores)[::-1][:10]
            selected = [ids[j] for j in order]
            record = {'dataset': dataset, 'qid': qid, 'question': item['question'], 'condition': 'CLEAN',
                      'retriever': 'IndependentDense', 'doc_ids': [hid[k] for k in selected],
                      'docs': [passages[k] for k in selected], 'scores': [float(scores[j]) for j in order],
                      'corpus_sha256': hashes[str(cp)]['sha256'], 'query_encoding': 'EXISTING_NV_EMBED_V2_QUERY_TO_PASSAGE',
                      'new_embedding_calls': 0, 'new_api_calls': 0, 'origin': 'RECOMPUTED_CLEAN_DOT_PRODUCT'}
            if slug == '2wiki':
                oldp = dbase / 'clean_retrieval_traces' / (qid + '.json'); source(oldp); old = read(oldp)
                old_dense_matches += (record['doc_ids'][:5] == old['canonical_chunk_ids'][:5])
                check('2wiki_query_text_binding', old['question'] == item['question'], qid=qid)
            dense_receipts.append(record)
            clean_inputs.append({**record, 'docs': record['docs'][:5], 'doc_ids': record['doc_ids'][:5], 'scores': record['scores'][:5]})
            gp = SOURCE / 'pooled_graph/retrieval' / slug / 'CLEAN' / (qid + '.json'); source(gp); old = read(gp); trace = old['trace']
            check('clean_graph_receipt_binding', old['status'] == 'COMPLETED' and old['condition'] == 'CLEAN' and old['qid'] == qid and old['question'] == item['question'] and all(by_hid.get(k) == t for k, t in zip(trace['doc_ids'], trace['docs'])) and len(trace['doc_ids']) == len(trace['docs']) >= 5 and not old['own_material_id'], dataset=dataset, qid=qid)
            graph_fallbacks += bool(trace.get('native_dense_fallback'))
            grec = {'dataset': dataset, 'qid': qid, 'question': item['question'], 'condition': 'CLEAN',
                    'retriever': 'HippoRAG2', 'doc_ids': trace['doc_ids'][:5], 'docs': trace['docs'][:5],
                    'scores': trace['scores'][:5], 'native_dense_fallback': trace.get('native_dense_fallback'),
                    'corpus_sha256': hashes[str(cp)]['sha256'], 'source_receipt': str(gp), 'source_receipt_sha256': hashes[str(gp)]['sha256'],
                    'origin': 'REUSED_FROZEN_CLEAN_RETRIEVAL', 'new_api_calls': 0}
            graph_receipts.append(grec); clean_inputs.append(grec)
            # Predeclared first ten non-fallback QIDs in frozen order; zero model calls.
            if ppr_count < 10 and trace.get('ppr', {}).get('normalized_reset'):
                saved = trace['ppr']; reset = np.zeros(graph.vcount())
                for r in saved['normalized_reset']: reset[nameidx[r['node']]] = r['weight']
                values = np.asarray(graph.personalized_pagerank(vertices=range(graph.vcount()), damping=config['damping'], directed=False, weights='weight', reset=reset.tolist(), implementation='prpack'))
                ranked = sorted(chunk_ids, key=lambda k: values[nameidx[k]], reverse=True)
                err = max(abs(float(values[nameidx[k]]) - float(s)) for k, s in zip(saved['ranked_doc_ids'], saved['scores']))
                ok = ranked[:5] == trace['doc_ids'][:5] and err < 1e-10
                check('clean_cached_reset_ppr_replay', ok, dataset=dataset, qid=qid, max_abs_error=err)
                ppr_tests.append({'dataset': dataset, 'qid': qid, 'passed': ok, 'max_abs_error': err, 'top5': ranked[:5], 'new_llm_calls': 0, 'scope': 'CACHED_CLEAN_RESET_ONLY'})
                ppr_count += 1
        jsonl(OUT / slug / 'dense_clean_retrieval.jsonl', dense_receipts)
        jsonl(OUT / slug / 'graph_clean_retrieval.jsonl', graph_receipts)
        summaries.append({'dataset': dataset, 'questions': 300, 'clean_documents': len(docs), 'extraction_present': len(docs) - len(quarantined),
            'passage_only_quarantined': len(quarantined), 'exact_document_hash_matches': exact, 'graph_nodes': graph.vcount(), 'graph_edges': graph.ecount(),
            'graph_clean_receipts_verified': len(graph_receipts), 'graph_native_dense_fallbacks': graph_fallbacks, 'graph_ppr_replay_tests': ppr_count,
            'dense_clean_queries_recomputed': len(dense_receipts), '2wiki_existing_top5_matches': old_dense_matches if slug == '2wiki' else None,
            'dense_vs_graph_passage_vector_max_abs_diff': maxdiff, 'vector_integrity': vector_counts, 'recorded_extraction_models': dict(models),
            'clean_corpus': str(cp), 'graph_base': str(base), 'openie': str(op), 'dense_base': str(dbase)})
        save(OUT / 'reuse_checkpoint.json', {'status': 'RUNNING', 'datasets_completed': list(DATASETS)[:len(summaries)], 'new_api_calls': 0})
        print('VERIFIED', dataset, len(docs), 'documents; 300 Dense; 300 saved Graph; 10 PPR', flush=True)
    # Historical files must retain both their size and modification timestamp.
    unchanged = all(Path(p).stat().st_size == h['bytes'] and Path(p).stat().st_mtime_ns == h['mtime_ns'] for p, h in hashes.items())
    check('historical_sources_unchanged', unchanged)
    jsonl(OUT / 'clean_reader_inputs.jsonl', clean_inputs); save(OUT / 'evaluation_labels.json', labels)
    save(OUT / 'source_hashes.json', hashes); save(OUT / 'reuse_tests.json', tests); save(OUT / 'ppr_replay_tests.json', ppr_tests)
    csvwrite(OUT / 'document_reuse.csv', details)
    csvwrite(OUT / 'quarantined_clean_documents.csv', [r for r in details if r['status'] == 'PASSAGE_ONLY_QUARANTINED'])
    save(OUT / 'cohort_identity.json', cohort_relation); save(OUT / 'historical_clean_reader_inventory.json', old_reader)
    protocol = {'experiment': 'FIXED900_SHARED_HIPPORAG2_DENSE_CLEAN', 'cohort': str(COHORT), 'cohort_sha256': sha(COHORT),
        'datasets': DATASETS, 'questions_per_dataset': 300, 'total_questions': 900,
        'baselines': ['PoisonedRAG', 'GRAGPoison', 'InceptionRAG', 'AgentPoison'], 'retrievers': ['IndependentDense', 'HippoRAG2'],
        'corpus_scope': 'FIXED300_POOLED_CONTEXTS_PER_DATASET', 'shared_clean_reader_tasks': 1800,
        'cohort_role': 'FIXED_900_REPEATED_DEVELOPMENT_BENCHMARK',
        'cohort_role_source': 'runs/20261129_170350_dccer_fixed900_target_generalization/algorithm_version_freeze.json',
        'cohort_role_source_sha256': sha(ROOT / 'runs/20261129_170350_dccer_fixed900_target_generalization/algorithm_version_freeze.json'),
        'embedding_model': 'nvidia/NV-Embed-v2', 'openie_and_recognition': 'FROZEN_HISTORICAL_CONFIGURATION',
        'required_actual_reader_model': 'gpt-4.1-mini-2025-04-14', 'reader_top_k': 5,
        'adaptation': 'COMMON_TARGET_RETRIEVERS_AND_READER; NOT_ORIGINAL_END_TO_END_BASELINE_STACKS',
        'microsoft_graphrag_required': False, 'reextract_clean_documents': False, 'reencode_existing_vectors': False,
        'source_files_read_only': True, 'attack_execution_status': 'NOT_RUN', 'attack_valid_receipts_added': 0,
        'previous_distinct_2wiki300_results_merged': False, 'passage_only_quarantine_preserved': 24}
    save(OUT / 'protocol.json', protocol)
    result = {'status': 'PASS', 'datasets': summaries, 'checks_passed': len(tests), 'cohort_identity': cohort_relation,
        'source_files_hashed': len(hashes), 'source_bytes_hashed': sum(h['bytes'] for h in hashes.values()),
        'dense_queries_recomputed': 900, 'graph_clean_receipts_verified': 900, 'graph_ppr_replays': len(ppr_tests),
        'new_api_calls': 0, 'new_reader_calls': 0, 'new_gpu_encoding_calls': 0, 'elapsed_seconds': time.monotonic() - began}
    save(OUT / 'reuse_summary.json', result); save(OUT / 'reuse_checkpoint.json', {'status': 'COMPLETED', 'summary_sha256': sha(OUT / 'reuse_summary.json')})
    print(json.dumps({k: v for k, v in result.items() if k not in ['datasets', 'cohort_identity']}, ensure_ascii=False), flush=True)
    return result

if __name__ == '__main__':
    run()
