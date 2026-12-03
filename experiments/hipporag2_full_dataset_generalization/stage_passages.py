#!/usr/bin/env python3
"""Stage full Clean NV-Embed-v2 passage vectors on a selected local GPU.

Historical vectors are copied only after exact ID/content/config checks.  New
vectors are persisted in small atomic native EmbeddingStore checkpoints.
"""
from __future__ import annotations

import argparse
import json
import os
import shutil
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
CODE = ROOT / "experiments/hipporag2_two_dataset_generalization"
sys.path.insert(0, str(CODE))
sys.path.insert(0, str(ROOT))
from audit import sha_file, write_json  # noqa: E402
from native_clean import MODEL_DIR, config, md5_doc, setup_environment  # noqa: E402
from preencode_passages_skip9 import atomic_save_store  # noqa: E402
from full_openie import OLD, frozen  # noqa: E402


def preflight(run: Path, dataset: str):
    manifest, passages = frozen(run, dataset)
    source_cfg = json.loads((OLD / dataset / "config.json").read_text())
    for field, expected in (("embedding_model_name", "nvidia/NV-Embed-v2"),
                            ("embedding_batch_size", 4)):
        if source_cfg.get(field) != expected:
            raise ValueError(f"Historical embedding config mismatch: {field}")
    source = OLD / dataset / MODEL_DIR / "chunk_embeddings/vdb_chunk.parquet"
    import pandas as pd
    frame = pd.read_parquet(source, columns=["hash_id", "content"])
    expected = {md5_doc(passage): passage for passage in passages}
    if len(frame) != len(set(frame["hash_id"])):
        raise ValueError("Historical passage vector IDs duplicate")
    for row in frame.itertuples(index=False):
        if row.hash_id != md5_doc(row.content) or expected.get(row.hash_id) != row.content:
            raise ValueError("Historical passage vector has foreign or changed text")
    return manifest, passages, source, {"dataset": dataset, "corpus_sha256": manifest["corpus_sha256"],
        "source_vector_sha256": sha_file(source), "source_config_sha256": sha_file(OLD / dataset / "config.json"),
        "embedding_model": "nvidia/NV-Embed-v2", "historical_exact_vectors": len(frame),
        "new_vectors": len(passages) - len(frame), "planned_vectors": len(passages)}


def run(run_dir: Path, dataset: str, gpu: int, batch: int):
    manifest, passages, source, audit = preflight(run_dir, dataset)
    if (run_dir / "STOP_REQUESTED").exists():
        raise ValueError("Safe stop marker present")
    target = run_dir / "clean_indexes" / dataset / MODEL_DIR / "chunk_embeddings/vdb_chunk.parquet"
    target.parent.mkdir(parents=True, exist_ok=True)
    if not target.exists():
        staging = target.with_suffix(".parquet.pending")
        if staging.exists():
            raise FileExistsError(staging)
        shutil.copyfile(source, staging)
        if sha_file(staging) != audit["source_vector_sha256"]:
            raise ValueError("Copied historical passage vector checksum differs")
        os.replace(staging, target)
    status_path = run_dir / f"passage_status_{dataset}.json"
    write_json(status_path, dict(audit, phase="LOADING_MODEL", gpu=gpu))
    os.environ["HIPPOATTACK_GPU_PROCESS_CAP_GIB"] = "24"
    setup_environment(gpu)
    import torch
    from src.hipporag.embedding_model.NVEmbedV2 import NVEmbedV2EmbeddingModel
    from src.hipporag.embedding_store import EmbeddingStore
    cfg = config(run_dir / "clean_indexes" / dataset, dataset)
    model = NVEmbedV2EmbeddingModel(global_config=cfg, embedding_model_name=cfg.embedding_model_name)
    model.embedding_config.encode_params["num_workers"] = 16
    store = EmbeddingStore(model, str(target.parent), cfg.embedding_batch_size, "chunk")
    store._save_data = lambda: atomic_save_store(store)
    expected = {md5_doc(passage): passage for passage in passages}
    current = store.get_all_id_to_rows()
    if any(expected.get(key) != row["content"] for key, row in current.items()):
        raise ValueError("New vector checkpoint contains foreign ID or text")
    missing = [passage for passage in passages if md5_doc(passage) not in current]
    cursor = 0
    write_json(status_path, dict(audit, phase="ENCODING", gpu=gpu,
                                 completed_vectors=len(current), remaining_vectors=len(missing), batch=batch))
    while cursor < len(missing):
        if (run_dir / "STOP_REQUESTED").exists():
            write_json(status_path, dict(audit, phase="PAUSED", gpu=gpu,
                                         completed_vectors=len(store.get_all_ids()), remaining_vectors=len(missing)-cursor))
            return
        if shutil.disk_usage(run_dir).free < 4 * 1024 ** 3:
            write_json(status_path, dict(audit, phase="PAUSED_DISK", gpu=gpu,
                                         completed_vectors=len(store.get_all_ids()), remaining_vectors=len(missing)-cursor))
            return
        part = missing[cursor:cursor + batch]
        try:
            store.insert_strings(part)
        except torch.cuda.OutOfMemoryError:
            torch.cuda.empty_cache()
            if batch <= 16:
                raise
            batch = max(16, batch // 2)
            print("PASSAGE_OOM_REDUCE_BATCH", dataset, batch, flush=True)
            continue
        cursor += len(part)
        write_json(status_path, dict(audit, phase="ENCODING", gpu=gpu,
                                     completed_vectors=len(store.get_all_ids()),
                                     remaining_vectors=len(missing)-cursor, batch=batch))
        print("PASSAGE_PROGRESS", dataset, len(store.get_all_ids()), len(passages), "gpu", gpu, flush=True)
    rows = store.get_all_id_to_rows()
    if len(rows) != len(expected) or any(rows.get(key, {}).get("content") != value for key, value in expected.items()):
        raise ValueError("Final passage vector coverage mismatch")
    write_json(status_path, dict(audit, phase="COMPLETE", gpu=gpu,
                                 completed_vectors=len(rows), remaining_vectors=0,
                                 final_vector_sha256=sha_file(target)))


if __name__ == "__main__":
    p = argparse.ArgumentParser()
    p.add_argument("run", type=Path)
    p.add_argument("--dataset", choices=("2wiki", "musique"), required=True)
    p.add_argument("--gpu", type=int, required=True)
    p.add_argument("--batch", type=int, default=128)
    p.add_argument("--preflight", action="store_true")
    a = p.parse_args()
    result = preflight(a.run.resolve(), a.dataset)[3] if a.preflight else run(a.run.resolve(), a.dataset, a.gpu, a.batch)
    print(json.dumps(result, ensure_ascii=False))
