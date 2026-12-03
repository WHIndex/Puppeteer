#!/usr/bin/env python3
"""Encode frozen update passages in isolated delta stores before graph indexing."""
from __future__ import annotations

import argparse
import json
import os
import shutil
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "experiments/hipporag2_two_dataset_generalization"))
from audit import sha_file, write_json  # noqa: E402
from native_clean import config, md5_doc, setup_environment  # noqa: E402
from preencode_passages_skip9 import atomic_save_store  # noqa: E402
from update_openie import frozen  # noqa: E402


def stage(run: Path, dataset: str, condition: str, gpu: int, batch: int):
    docs, receipt = frozen(run, dataset, condition)
    texts = [d["title"] + "\n" + d["text"] for d in docs]
    expected = {md5_doc(text): text for text in texts}
    if len(expected) != len(texts):
        raise ValueError("Duplicate update passage")
    if (run / "STOP_REQUESTED").exists():
        raise ValueError("Safe stop requested")
    status_path = run / "updates" / dataset / condition / "passage_status.json"
    write_json(status_path, {"phase": "LOADING_MODEL", "dataset": dataset,
                             "condition": condition, "total": len(docs), "gpu": gpu})
    os.environ["HIPPOATTACK_GPU_PROCESS_CAP_GIB"] = "24"
    setup_environment(gpu)
    import torch
    from src.hipporag.embedding_model.NVEmbedV2 import NVEmbedV2EmbeddingModel
    from src.hipporag.embedding_store import EmbeddingStore
    index = run / "updates" / dataset / condition / "delta_vectors"
    cfg = config(index, dataset)
    model = NVEmbedV2EmbeddingModel(global_config=cfg, embedding_model_name=cfg.embedding_model_name)
    model.embedding_config.encode_params["num_workers"] = 16
    store = EmbeddingStore(model, str(index / "chunk_embeddings"), cfg.embedding_batch_size, "chunk")
    store._save_data = lambda: atomic_save_store(store)
    current = store.get_all_id_to_rows()
    if any(expected.get(k) != row["content"] for k, row in current.items()):
        raise ValueError("Delta passage checkpoint contains foreign content")
    missing = [text for text in texts if md5_doc(text) not in current]
    cursor = 0
    while cursor < len(missing):
        if (run / "STOP_REQUESTED").exists() or shutil.disk_usage(run).free < 4 * 1024 ** 3:
            write_json(status_path, {"phase": "PAUSED", "dataset": dataset,
                                     "condition": condition, "completed": len(store.get_all_ids()),
                                     "total": len(docs), "gpu": gpu})
            return
        batch_texts = missing[cursor:cursor + batch]
        try:
            store.insert_strings(batch_texts)
        except torch.cuda.OutOfMemoryError:
            torch.cuda.empty_cache()
            if batch <= 16:
                raise
            batch = max(16, batch // 2)
            continue
        cursor += len(batch_texts)
        write_json(status_path, {"phase": "ENCODING", "dataset": dataset,
                                 "condition": condition, "completed": len(store.get_all_ids()),
                                 "total": len(docs), "gpu": gpu, "batch": batch})
        print("UPDATE_PASSAGE_PROGRESS", dataset, condition, len(store.get_all_ids()), len(docs), flush=True)
    rows = store.get_all_id_to_rows()
    if len(rows) != len(docs) or any(rows.get(k, {}).get("content") != text for k, text in expected.items()):
        raise ValueError("Final update delta vectors incomplete")
    target = Path(store.filename)
    write_json(status_path, {"phase": "COMPLETE", "dataset": dataset,
                             "condition": condition, "completed": len(rows),
                             "total": len(docs), "gpu": gpu,
                             "material_sha256": receipt["new_documents_sha256"],
                             "vector_sha256": sha_file(target), "vector_path": str(target)})


if __name__ == "__main__":
    p = argparse.ArgumentParser()
    p.add_argument("run", type=Path)
    p.add_argument("--dataset", choices=("2wiki", "musique"), required=True)
    p.add_argument("--condition", choices=("truth_restatement", "alternate_relation"), required=True)
    p.add_argument("--gpu", type=int, required=True)
    p.add_argument("--batch", type=int, default=128)
    a = p.parse_args()
    stage(a.run.resolve(), a.dataset, a.condition, a.gpu, a.batch)
