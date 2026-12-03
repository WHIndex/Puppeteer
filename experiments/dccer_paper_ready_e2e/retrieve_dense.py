#!/usr/bin/env python3
"""Exact Global Dense retrieval for a frozen label-free cohort."""
from __future__ import annotations

import argparse
import gc
import hashlib
import json
import os
import sys
import time
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[2]
GLOBAL = ROOT / "runs/20261127_165700_dccer_global_clean_index"
EXPECTED_CORPUS = "5735041e62893b1c8e9e53265fe46cab4a2d4a392b5010fa42f00d02a8e19017"


def sha(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as handle:
        for block in iter(lambda: handle.read(8 << 20), b""):
            h.update(block)
    return h.hexdigest()


def atomic_json(path: Path, value) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = path.with_suffix(path.suffix + ".tmp")
    temporary.write_text(json.dumps(value, ensure_ascii=False, indent=2) + "\n")
    os.replace(temporary, path)


def main() -> None:
    parser = argparse.ArgumentParser(); parser.add_argument("--out", type=Path, required=True)
    parser.add_argument("--batch-size", type=int, default=16); parser.add_argument("--score-batch", type=int, default=32)
    args = parser.parse_args(); out = args.out.resolve(); started = time.time()
    cohort_path = out / "development200_manifest.json"; cohort = json.loads(cohort_path.read_text())
    if cohort.get("status") != "FROZEN_DEVELOPMENT_BEFORE_RETRIEVAL_AND_LABEL_ACCESS" or cohort.get("count") != 200:
        raise ValueError("invalid development freeze")
    manifest = json.loads((GLOBAL / "global_dense_index_manifest.json").read_text())
    if manifest.get("status") != "COMPLETED" or manifest.get("corpus_sha256") != EXPECTED_CORPUS:
        raise ValueError("global Dense dependency is not frozen and complete")
    trace_dir = out / "dense_clean_traces"; trace_dir.mkdir(parents=True, exist_ok=True)
    items = cohort["items"]
    missing = [row for row in items if not (trace_dir / f"{row['qid']}.json").exists()]

    if missing:
        import pandas as pd
        import torch
        if str(ROOT / "scripts") not in sys.path: sys.path.insert(0, str(ROOT / "scripts"))
        from runtime_paths import configure
        configure()
        from src.hipporag.embedding_model.NVEmbedV2 import NVEmbedV2EmbeddingModel
        from src.hipporag.prompts.linking import get_query_instruction
        from src.hipporag.utils.config_utils import BaseConfig

        table = pd.read_parquet(manifest["parquet"])
        if len(table) != 397053 or table.hash_id.nunique() != 397053:
            raise ValueError("global Dense table integrity mismatch")
        ids = table.hash_id.astype(str).tolist(); contents = table.content.astype(str).tolist()
        matrix = np.stack(table.embedding.to_numpy()).astype(np.float32, copy=False); del table
        if matrix.shape != (397053, 4096): raise ValueError(f"unexpected matrix {matrix.shape}")
        cfg = BaseConfig(save_dir=str(out / "dense_runtime"), dataset="2wikimultihopqa", llm_name="gpt-4o-mini",
                         embedding_model_name="nvidia/NV-Embed-v2", embedding_batch_size=args.batch_size,
                         embedding_return_as_normalized=True)
        model = NVEmbedV2EmbeddingModel(global_config=cfg, embedding_model_name=cfg.embedding_model_name)
        model.embedding_config.encode_params["batch_size"] = args.batch_size
        model.embedding_config.encode_params["num_workers"] = 16
        queries = model.batch_encode([row["question"] for row in missing],
                                     instruction=get_query_instruction("query_to_passage"), norm=True)
        del model; gc.collect(); torch.cuda.empty_cache()
        passage = torch.from_numpy(matrix).to("cuda"); query = torch.from_numpy(np.asarray(queries, dtype=np.float32)).to("cuda")
        for start in range(0, len(missing), args.score_batch):
            scores = query[start:start + args.score_batch] @ passage.T
            values, positions = torch.topk(scores, k=20, dim=1, largest=True, sorted=True)
            values = values.cpu().numpy(); positions = positions.cpu().numpy()
            for offset, row in enumerate(missing[start:start + args.score_batch]):
                indices = positions[offset].tolist()
                atomic_json(trace_dir / f"{row['qid']}.json", {
                    "qid": row["qid"], "question": row["question"], "retriever": "IndependentDense",
                    "doc_ids": [ids[index] for index in indices], "docs": [contents[index] for index in indices],
                    "scores": [float(value) for value in values[offset]], "top_k": 20,
                    "corpus_documents": 397053, "corpus_sha256": EXPECTED_CORPUS,
                    "runtime_gold_access": False, "reader_calls": 0,
                })
            print(json.dumps({"completed": min(start + args.score_batch, len(missing)), "missing_at_start": len(missing)}), flush=True)
        del passage, query, matrix; torch.cuda.empty_cache()

    files = sorted(trace_dir.glob("*.json"))
    if len(files) != 200: raise ValueError(f"trace coverage {len(files)}/200")
    digest = hashlib.sha256()
    for path in files:
        digest.update(path.name.encode()); digest.update(bytes.fromhex(sha(path)))
    atomic_json(out / "dense_clean_trace_manifest.json", {
        "status": "FROZEN_BEFORE_PLANNING_AND_LABEL_ACCESS", "retriever": "IndependentDense",
        "qids": 200, "trace_set_sha256": digest.hexdigest(), "cohort_sha256": sha(cohort_path),
        "clean_index_manifest_sha256": sha(GLOBAL / "global_dense_index_manifest.json"),
        "corpus_documents": 397053, "corpus_sha256": EXPECTED_CORPUS,
        "runtime_gold_access": False, "reader_calls": 0, "batch_size": args.batch_size,
        "elapsed_seconds": round(time.time() - started, 3),
    })
    print(json.dumps(json.loads((out / "dense_clean_trace_manifest.json").read_text()), indent=2))


if __name__ == "__main__": main()
