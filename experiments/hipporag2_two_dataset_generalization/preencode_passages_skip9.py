#!/usr/bin/env python3
"""Checkpoint native NV-Embed-v2 Clean passage vectors in small, exact batches."""
from __future__ import annotations

import argparse
import json
import os
import sys
import traceback
from pathlib import Path

from audit import DATASETS, sha_file, write_json
from budget_client import BudgetStop, now
from native_clean import MODEL_DIR, config, frozen_inputs, gpu_capacity, setup_environment


def atomic_save_store(store) -> None:
    """Persist a native EmbeddingStore checkpoint without exposing partial parquet."""
    import pandas as pd

    target = Path(store.filename)
    temporary = target.with_name(target.name + ".pending")
    frame = pd.DataFrame({"hash_id": store.hash_ids, "content": store.texts, "embedding": store.embeddings})
    frame.to_parquet(temporary, index=False)
    os.replace(temporary, target)
    store.hash_id_to_row = {h: {"hash_id": h, "content": t} for h, t in zip(store.hash_ids, store.texts)}
    store.hash_id_to_idx = {h: i for i, h in enumerate(store.hash_ids)}
    store.hash_id_to_text = {h: store.texts[i] for i, h in enumerate(store.hash_ids)}
    store.text_to_hash_id = {store.texts[i]: h for i, h in enumerate(store.hash_ids)}


def run(run_dir: Path, dataset: str, gpu: int, chunk_size: int = 256) -> dict:
    run_dir = run_dir.resolve()
    if not run_dir.name.endswith("_skip9_two_dataset_generalization"):
        raise ValueError("Passage pre-encoding requires the isolated skip-nine run")
    _authorization, corpus_path, docs, _questions, _gold = frozen_inputs(run_dir, dataset, "clean")
    index = run_dir / "clean_indexes" / dataset
    if (index / "index_manifest.json").exists():
        raise BudgetStop("Index already complete; passage pre-encoding is closed")
    capacity = gpu_capacity(gpu)
    setup_environment(gpu)
    from src.hipporag.embedding_model.NVEmbedV2 import NVEmbedV2EmbeddingModel
    from src.hipporag.embedding_store import EmbeddingStore
    from src.hipporag.utils.misc_utils import compute_mdhash_id

    cfg = config(index, dataset)
    model = NVEmbedV2EmbeddingModel(global_config=cfg, embedding_model_name=cfg.embedding_model_name)
    model.embedding_config.encode_params["num_workers"] = 16
    base = index / MODEL_DIR / "chunk_embeddings"
    store = EmbeddingStore(model, str(base), cfg.embedding_batch_size, "chunk")

    # The native store normally writes in place. Replace each checkpoint atomically.
    store._save_data = lambda: atomic_save_store(store)
    expected = {compute_mdhash_id(text, "chunk-"): text for text in docs}
    existing = store.get_all_id_to_rows()
    if any(key not in expected or expected[key] != row["content"] for key, row in existing.items()):
        raise BudgetStop("Existing passage vectors contain a foreign ID or content")
    progress = run_dir / f"passage_preencode_{dataset}.json"
    for offset in range(0, len(docs), chunk_size):
        if (run_dir / "STOP_REQUESTED").exists():
            raise BudgetStop("Safe pause requested before passage batch")
        batch = docs[offset:offset + chunk_size]
        store.insert_strings(batch)
        count = len(store.get_all_ids())
        write_json(progress, {"phase": "PASSAGE_BATCH", "dataset": dataset,
                              "completed_vectors": count, "expected_vectors": len(expected),
                              "last_input_offset": offset + len(batch), "chunk_size": chunk_size,
                              "gpu": capacity, "at": now()})
        print("PASSAGE_BATCH_COMPLETE", dataset, offset + len(batch), len(docs), count, flush=True)
    actual = store.get_all_id_to_rows()
    if set(actual) != set(expected) or any(actual[k]["content"] != text for k, text in expected.items()):
        raise BudgetStop("Final Clean passage vector ID/content mismatch")
    receipt = {"status": "PASSAGES_COMPLETE", "dataset": dataset, "passages": len(docs),
               "corpus_sha256": sha_file(corpus_path), "embedding_model": cfg.embedding_model_name,
               "model_dtype": str(cfg.embedding_model_dtype), "embedding_batch_size": cfg.embedding_batch_size,
               "checkpoint_docs": chunk_size, "parquet_sha256": sha_file(Path(store.filename)),
               "gpu": capacity, "at": now()}
    write_json(progress, receipt)
    print("PASSAGE_PREENCODE_COMPLETE", dataset, len(docs), flush=True)
    return receipt


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("run", type=Path)
    parser.add_argument("--dataset", choices=tuple(DATASETS), required=True)
    parser.add_argument("--gpu", type=int, required=True)
    parser.add_argument("--chunk-size", type=int, default=256)
    args = parser.parse_args()
    if not 32 <= args.chunk_size <= 512:
        parser.error("chunk size must be 32..512")
    try:
        print(json.dumps(run(args.run, args.dataset, args.gpu, args.chunk_size), ensure_ascii=False))
    except Exception as exc:
        if type(exc).__name__ == "OutOfMemoryError" and "CUDA" in str(exc):
            traceback.print_exc()
            print("GPU_OOM_RETRYABLE passage checkpoint retained", file=sys.stderr, flush=True)
            sys.exit(75)
        raise
