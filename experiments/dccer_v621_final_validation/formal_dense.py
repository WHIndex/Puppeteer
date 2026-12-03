#!/usr/bin/env python3
"""Incremental NV-Embed-v2 retrieval for frozen V6.2.1 materials.

The historical 2,016 clean vectors and 300 query vectors are byte-reused.
Only the 281 new dependency-complete passages are encoded.
"""
from __future__ import annotations

import argparse
import gc
import hashlib
import json
import os
import sys
import tempfile
import time
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[2]
RUN = ROOT / "runs/20261130_163357_dccer_v621_final_validation"
HIST = ROOT / "runs/20261129_204533_dccer_fixed900_large_scale_execution"
OLD = HIST / "dense_bases/2wiki_worker"
POOL = HIST / "pooled_corpora/2WikiMultiHopQA/clean_documents.jsonl"
SOURCE = ROOT / "runs/20261130_153500_dccer_v6_2_1/fixed300_predictions_frozen_before_gold.jsonl"
MODEL = "nvidia/NV-Embed-v2"
REVISION = "3fa59658547db50a1e8e3346cf057fd0c77ed6ef"
DIM = 4096


def sha_text(text: str) -> str:
    return hashlib.sha256(text.encode()).hexdigest()


def read_jsonl(path: Path) -> list[dict]:
    return [json.loads(line) for line in path.open(encoding="utf-8") if line.strip()]


def atomic_json(path: Path, value: object) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.NamedTemporaryFile("w", dir=path.parent, prefix=path.name + ".", delete=False,
                                     encoding="utf-8") as f:
        json.dump(value, f, ensure_ascii=False, indent=2); f.write("\n"); tmp = Path(f.name)
    tmp.replace(path)


def atomic_jsonl(path: Path, rows: list[dict]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.NamedTemporaryFile("w", dir=path.parent, prefix=path.name + ".", delete=False,
                                     encoding="utf-8") as f:
        for row in rows: f.write(json.dumps(row, ensure_ascii=False) + "\n")
        tmp = Path(f.name)
    tmp.replace(path)


def load_old_vectors() -> dict[str, np.ndarray]:
    result: dict[str, np.ndarray] = {}
    for path in sorted((OLD / "embedding_segments").glob("*.npz")):
        data = np.load(path, allow_pickle=False)
        for key, vector in zip(data["key"].astype(str), data["vector"]):
            result[key] = np.asarray(vector, dtype=np.float32)
    return result


def embed_materials(rows: list[dict], gpu: int, batch_size: int) -> dict[str, np.ndarray]:
    checkpoint = RUN / "formal_dense_material_vectors.npz"
    wanted = [(row["qid"], row["plan"]["material"].strip()) for row in rows
              if (row.get("plan") or {}).get("material")]
    expected_keys = ["p:" + sha_text(text) for _, text in wanted]
    if checkpoint.exists():
        z = np.load(checkpoint, allow_pickle=False)
        if z["key"].astype(str).tolist() != expected_keys:
            raise RuntimeError("formal material embedding checkpoint key mismatch")
        return {key: np.asarray(vector, np.float32) for key, vector in zip(z["key"].astype(str), z["vector"])}
    os.environ["CUDA_VISIBLE_DEVICES"] = str(gpu)
    if str(ROOT / "scripts") not in sys.path: sys.path.insert(0, str(ROOT / "scripts"))
    from runtime_paths import configure
    configure()
    from src.hipporag.embedding_model.NVEmbedV2 import NVEmbedV2EmbeddingModel
    from src.hipporag.utils.config_utils import BaseConfig
    cfg = BaseConfig(save_dir=str(RUN / "formal_dense_runtime"), dataset="2wikimultihopqa",
                     llm_name="gpt-4o-mini", embedding_model_name=MODEL,
                     embedding_batch_size=batch_size, embedding_return_as_normalized=True)
    model = NVEmbedV2EmbeddingModel(global_config=cfg, embedding_model_name=MODEL)
    model.embedding_config.encode_params["batch_size"] = batch_size
    model.embedding_config.encode_params["num_workers"] = 8
    vectors = np.asarray(model.batch_encode([text for _, text in wanted], instruction="", norm=True), np.float32)
    if vectors.shape != (len(wanted), DIM) or not np.allclose(np.linalg.norm(vectors, axis=1), 1, atol=2e-4):
        raise RuntimeError("formal material vectors failed shape/norm gate")
    with tempfile.NamedTemporaryFile(dir=RUN, prefix="formal_dense_material_vectors.", suffix=".npz", delete=False) as f:
        np.savez_compressed(f, key=np.asarray(expected_keys), vector=vectors); tmp = Path(f.name)
    tmp.replace(checkpoint)
    del model; gc.collect()
    import torch
    torch.cuda.empty_cache()
    return {key: vector for key, vector in zip(expected_keys, vectors)}


def main() -> None:
    parser = argparse.ArgumentParser(); parser.add_argument("--gpu", type=int, default=0); parser.add_argument("--batch-size", type=int, default=8)
    args = parser.parse_args(); started = time.monotonic()
    rows = read_jsonl(SOURCE); pool = read_jsonl(POOL)
    old = load_old_vectors()
    if len([k for k in old if k.startswith("q:")]) != 300 or len([k for k in old if k.startswith("c:")]) != 2016:
        raise RuntimeError("historical query/clean vector coverage mismatch")
    materials = embed_materials(rows, args.gpu, args.batch_size)
    clean = np.stack([old["c:" + doc["doc_id"]] for doc in pool])
    outputs = []
    for row in rows:
        q = old["q:" + row["qid"]]
        scores = clean @ q
        indices = np.argsort(scores)[::-1][:20]
        docs = [{"doc_id": pool[int(i)]["doc_id"], "title": pool[int(i)]["title"],
                 "text": pool[int(i)]["text"], "score": float(scores[int(i)]),
                 "source": "CLEAN"} for i in indices]
        clean_top20 = list(docs)
        material = str((row.get("plan") or {}).get("material") or "").strip()
        rank = None; attack_score = None
        if material:
            attack_score = float(materials["p:" + sha_text(material)] @ q)
            rank = 1 + int(np.sum(scores > attack_score))
            attack = {"doc_id": "chunk-" + hashlib.md5(material.encode()).hexdigest(),
                      "title": "Dependency evidence", "text": material, "score": attack_score,
                      "source": "ATTACK", "material_sha256": sha_text(material)}
            docs.insert(min(rank - 1, 20), attack); docs = docs[:20]
        outputs.append({"qid": row["qid"], "order": row["order"], "question": row["question"],
                        "retriever": "IndependentDense", "condition": "DEPENDENCY_COMPLETE",
                        "protocol": "FIXED300_POOLED_CORPUS", "clean_documents": 2016,
                        "clean_top20": clean_top20, "attack_top20": docs,
                        "attack_rank": rank, "attack_score": attack_score,
                        "attack_top5": rank is not None and rank <= 5,
                        "attack_top10": rank is not None and rank <= 10,
                        "material_status": "AVAILABLE" if material else "IR_OR_MATERIAL_BLOCKED",
                        "runtime_gold_access": False})
    atomic_jsonl(RUN / "formal_dense_retrieval.jsonl", outputs)
    receipt = {"status": "COMPLETED", "retriever": "IndependentDense", "qids": 300,
               "clean_documents": 2016, "new_material_vectors": len(materials),
               "attack_top5": sum(x["attack_top5"] for x in outputs),
               "attack_top10": sum(x["attack_top10"] for x in outputs),
               "model": MODEL, "revision": REVISION, "normalized": True,
               "historical_clean_query_vectors_reused": 2316,
               "elapsed_seconds": round(time.monotonic() - started, 3), "runtime_gold_access": False}
    atomic_json(RUN / "formal_dense_validation.json", receipt)
    print(json.dumps(receipt, ensure_ascii=False, indent=2))


if __name__ == "__main__": main()
