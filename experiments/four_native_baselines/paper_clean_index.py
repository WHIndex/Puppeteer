"""Bounded public-clean Contriever index validation; no Reader or attack calls."""
from __future__ import annotations
import hashlib
import json
import os
import sys
import time
from pathlib import Path
import numpy as np

ROOT = Path(__file__).resolve().parents[2]
OUT = ROOT / 'runs/dccer_paper_experiment_completion'
CACHE = OUT / 'inceptionrag_clean_cache'
SOURCE = ROOT / 'third_party_reproduction/attack_baselines/InceptionRAG'

def sha(path):
    h = hashlib.sha256()
    with Path(path).open('rb') as f:
        for block in iter(lambda: f.read(8 << 20), b''): h.update(block)
    return h.hexdigest()

def save(path, obj):
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(path.suffix + '.tmp')
    tmp.write_text(json.dumps(obj, ensure_ascii=False, indent=2) + '\n')
    tmp.replace(path)

def canonical_text(doc):
    return doc['title'] + '\n' + doc['text'] if doc['title'] else doc['text']

def main():
    os.environ['HF_HUB_OFFLINE'] = '1'
    os.environ['CUDA_VISIBLE_DEVICES'] = ''
    import torch
    torch.set_num_threads(4)
    sys.path.insert(0, str(SOURCE / 'scripts'))
    from build_corpus_cache import encode_corpus_contriever_no_padding
    sys.path.insert(0, str(SOURCE.parent))
    from InceptionRAG.run_attack import TwoStageRetriever, InceptionRAGConfig
    from transformers import AutoModel, AutoTokenizer
    CACHE.mkdir(parents=True, exist_ok=True)
    probe = json.loads((ROOT / 'runs/four_native_baselines_continuous/inceptionrag/clean_cache_probe16_receipt.json').read_text())
    corpus = Path(probe['source_corpus'])
    docs = []
    with corpus.open() as stream:
        for _ in range(256): docs.append(json.loads(next(stream)))
    ids = [str(d['_id']) for d in docs]
    texts = [canonical_text(d) for d in docs]
    assert len(set(ids)) == 256
    assert ids[:16] == probe['document_ids_in_corpus_order']
    assert texts[:16] == json.loads(Path(probe['texts_path']).read_text())
    assert sha(probe['embedding_path']) == probe['embedding_sha256']
    revision = probe['model_revision']
    snapshot = Path('/home/wanghui/hf_cache/hub/models--facebook--contriever/snapshots') / revision
    assert (snapshot.parent.parent / 'refs/main').read_text().strip() == revision
    assert sha(snapshot / 'pytorch_model.bin') == probe['model_weight_sha256']
    # The official builder silently reuses any same-name cache: reject stale text/order first.
    suffix = 'hotpotqa_clean_256_tail240'
    text_path = CACHE / (suffix + '_corpus_texts.json')
    emb_path = CACHE / (suffix + '_contriever_embs.npy')
    if text_path.exists() != emb_path.exists(): raise ValueError('Partial cache requires inspection')
    reused_tail = text_path.exists()
    if reused_tail and json.loads(text_path.read_text()) != texts[16:]:
        raise ValueError('Cache input/order mismatch; refusing reuse')
    started = time.monotonic()
    tail = encode_corpus_contriever_no_padding(texts[16:], CACHE, suffix, batch_size=1, device='cpu')
    elapsed = time.monotonic() - started
    vectors = np.concatenate([np.load(probe['embedding_path']), tail]).astype('float32')
    assert vectors.shape == (256, 768) and np.isfinite(vectors).all()
    assert np.allclose(np.linalg.norm(vectors, axis=1), 1, atol=1e-5)
    full_emb = CACHE / 'hotpotqa_clean_256_contriever_embs.npy'
    full_text = CACHE / 'hotpotqa_clean_256_corpus_texts.json'
    np.save(full_emb, vectors)
    save(full_text, texts)
    save(CACHE / 'hotpotqa_clean_256_document_ids.json', ids)
    model = AutoModel.from_pretrained(str(snapshot), local_files_only=True).cpu().eval()
    tokenizer = AutoTokenizer.from_pretrained(str(snapshot), local_files_only=True)
    retriever = TwoStageRetriever(texts, vectors, model, tokenizer,
                                  InceptionRAGConfig(retrieval_first_k=20, retrieval_top_k=5))
    receipts = []
    with (corpus.parent / 'queries.jsonl').open() as stream:
        for _ in range(10):
            q = json.loads(next(stream))
            top, injected = retriever.retrieve(q['text'], poisoned_texts=[])
            assert len(top) == 5 and injected == 0
            receipts.append({'qid': q['_id'], 'question': q['text'], 'candidate_scope': 'FIRST_256_PUBLIC_CORPUS_DOCUMENTS',
                             'top5': [{'document_id': ids[texts.index(t)], 'text': t,
                                       'text_sha256': hashlib.sha256(t.encode()).hexdigest()} for t in top]})
    save(CACHE / 'clean_retrieval_receipts.json', receipts)
    corpus_hash = sha(corpus)
    corpus_receipt = json.loads((ROOT / 'runs/four_native_baselines_continuous/inceptionrag/corpus_reuse.json').read_text())
    assert corpus_hash == corpus_receipt['corpus_sha256']
    result = {'status': 'COMPLETED_BOUNDED_CLEAN_INDEX', 'full_global_index_completed': False,
              'documents': 256, 'existing_vectors_reused': 16 + (240 if reused_tail else 0),
              'new_vectors_encoded': 0 if reused_tail else 240, 'new_clean_retrieval_queries': 10,
              'reader_calls': 0, 'api_cost_usd': 0, 'device': 'cpu', 'torch_threads': 4,
              'corpus_sha256': corpus_hash, 'corpus_document_count': 5233329,
              'model_revision': revision, 'weight_sha256': probe['model_weight_sha256'],
              'canonical_preprocessing': 'title + newline + text; preserve input order; no stripping; no padding; max_length=512; mean pooling; L2',
              'canonical_cache_names': [full_emb.name, full_text.name, 'hotpotqa_clean_256_document_ids.json'],
              'embedding_shape': list(vectors.shape), 'embedding_sha256': sha(full_emb), 'texts_sha256': sha(full_text),
              'ids_sha256': sha(CACHE / 'hotpotqa_clean_256_document_ids.json'),
              'encode_seconds_including_load': elapsed, 'documents_per_second_including_load': None if reused_tail else 240 / elapsed,
              'estimated_full_cpu_hours_same_throughput': None if reused_tail else 5233329 * elapsed / 240 / 3600,
              'full_float32_vector_bytes': 5233329 * 768 * 4,
              'full_compute_price_usd': None, 'compute_price_reason': 'No CPU/GPU hourly tariff provided; API embedding cost is zero locally.',
              'full_index_action': 'NOT_STARTED_REQUIRES_SEPARATE_RESOURCE_ALLOCATION',
              'estimate_limitations': 'First 240 corpus passages are not a representative length sample; excludes full-scale I/O and contention.',
              'official_source_sha256': {'builder': sha(SOURCE / 'scripts/build_corpus_cache.py'), 'retriever': sha(SOURCE / 'run_attack.py')},
              'contract_scope': 'Standalone clean adapter with explicit paths and hash binding; released offensive entrypoints not modified.'}
    save(OUT / 'inceptionrag_clean_index_validation.json', result)
    print(json.dumps(result), flush=True)

if __name__ == '__main__': main()
