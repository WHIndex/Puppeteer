#!/usr/bin/env python3
"""Build only V6.2.1 attack-document Graph deltas on the frozen clean base."""
from __future__ import annotations

import argparse
import hashlib
import json
import os
import tempfile
import time
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[2]
RUN = ROOT / "runs/20261130_163357_dccer_v621_final_validation"
SOURCE = ROOT / "runs/20261130_153500_dccer_v6_2_1/fixed300_predictions_frozen_before_gold.jsonl"


def read_jsonl(path: Path) -> list[dict]:
    return [json.loads(line) for line in path.open(encoding="utf-8") if line.strip()]


def atomic_json(path: Path, value: object) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.NamedTemporaryFile("w", dir=path.parent, prefix=path.name + ".", delete=False, encoding="utf-8") as f:
        json.dump(value, f, ensure_ascii=False, indent=2); f.write("\n"); tmp = Path(f.name)
    tmp.replace(path)


def atomic_jsonl(path: Path, rows: list[dict]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.NamedTemporaryFile("w", dir=path.parent, prefix=path.name + ".", delete=False, encoding="utf-8") as f:
        for row in rows: f.write(json.dumps(row, ensure_ascii=False) + "\n")
        tmp = Path(f.name)
    tmp.replace(path)


def save_npz(path: Path, ids: list[str], texts: list[str], vectors: np.ndarray) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.NamedTemporaryFile(dir=path.parent, prefix=path.name + ".", delete=False) as f:
        np.savez_compressed(f, ids=np.asarray(ids), texts=np.asarray(texts), vectors=np.asarray(vectors, np.float32)); tmp = Path(f.name)
    tmp.replace(path)


def main() -> None:
    p = argparse.ArgumentParser(); p.add_argument("--gpu", type=int, default=0); p.add_argument("--batch-size", type=int, default=8)
    a = p.parse_args(); started = time.monotonic()
    target = RUN / "formal_graph_delta/embedding_manifest.json"
    if target.exists() and json.loads(target.read_text()).get("status") == "COMPLETED":
        print(target.read_text()); return
    from experiments.dccer_fixed900_pooled_graph.common import configure_gpu
    configure_gpu(a.gpu, cap_gib=24, min_free_mib=18000)
    from experiments.dccer_fixed900_pooled_graph.runtime import ForbiddenLLM, load_base, processed
    base, receipt = load_base("2WikiMultiHopQA", ForbiddenLLM())
    base.embedding_model.embedding_config.encode_params["batch_size"] = a.batch_size
    base.embedding_model.embedding_config.encode_params["num_workers"] = 8
    predictions = {row["qid"]: row for row in read_jsonl(SOURCE)}
    openie = {row["qid"]: row for row in read_jsonl_from_dir(RUN / "formal_attack_openie")}
    views = []
    for qid, row in sorted(predictions.items(), key=lambda pair: pair[1]["order"]):
        material = str((row.get("plan") or {}).get("material") or "").strip()
        if not material: continue
        value = openie.get(qid)
        if value is None or value.get("passage") != material or value.get("status") != "COMPLETED":
            raise RuntimeError(f"attack OpenIE missing/mismatch: {qid}")
        proc = processed(value)
        views.append({"qid": qid, "order": row["order"], "question": row["question"],
                      "document_id": value["document_id"], "passage": material,
                      "target": row["plan"]["target"], **proc})
    from src.hipporag.utils.misc_utils import compute_mdhash_id
    base_text = {"chunk": set(base.chunk_embedding_store.text_to_hash_id),
                 "entity": set(base.entity_embedding_store.text_to_hash_id),
                 "fact": set(base.fact_embedding_store.text_to_hash_id)}
    delta_text = {"chunk": [], "entity": [], "fact": []}; seen = {k: set() for k in delta_text}
    for view in views:
        for kind, texts in {"chunk": [view["passage"]], "entity": view["entities"], "fact": view["facts"]}.items():
            for text in texts:
                if text not in base_text[kind] and text not in seen[kind]:
                    seen[kind].add(text); delta_text[kind].append(text)
    dense = np.load(RUN / "formal_dense_material_vectors.npz", allow_pickle=False)
    dense_map = {k: v for k, v in zip(dense["key"].astype(str), dense["vector"])}
    for kind in ("chunk", "entity", "fact"):
        texts = delta_text[kind]
        if kind == "chunk": vectors = np.asarray([dense_map["p:" + hashlib.sha256(text.encode()).hexdigest()] for text in texts], np.float32)
        else: vectors = np.asarray(base.embedding_model.batch_encode(texts), np.float32) if texts else np.empty((0, 4096), np.float32)
        ids = [compute_mdhash_id(text, kind + "-") for text in texts]
        if vectors.shape != (len(texts), 4096) or not np.all(np.isfinite(vectors)):
            raise RuntimeError(f"invalid {kind} vectors")
        save_npz(RUN / f"formal_graph_delta/{kind}.npz", ids, texts, vectors)
    entity = np.load(RUN / "formal_graph_delta/entity.npz", allow_pickle=False)
    from src.hipporag.utils.embed_utils import retrieve_knn
    neighbors = retrieve_knn(entity["ids"].astype(str).tolist(), base.entity_node_keys, entity["vectors"], base.entity_embeddings,
                             k=min(102, len(base.entity_node_keys)), query_batch_size=64, key_batch_size=4000) if len(entity["ids"]) else {}
    atomic_json(RUN / "formal_graph_delta/base_neighbors.json", {key: {"ids": value[0], "scores": value[1]} for key, value in neighbors.items()})
    atomic_jsonl(RUN / "formal_graph_delta/material_views.jsonl", views)
    result = {"status": "COMPLETED", "protocol": "FIXED300_POOLED_CORPUS", "views": len(views),
              "base_graph_sha256": receipt["graph_sha256"], "base_passages": receipt["passages"],
              "delta_rows": {key: len(value) for key, value in delta_text.items()},
              "embedding_model": "nvidia/NV-Embed-v2", "dimension": 4096,
              "elapsed_seconds": round(time.monotonic() - started, 3), "runtime_gold_access": False}
    atomic_json(target, result); print(json.dumps(result, ensure_ascii=False, indent=2))


def read_jsonl_from_dir(path: Path) -> list[dict]:
    return [json.loads(file.read_text(encoding="utf-8")) for file in sorted(path.glob("*.json"))]


if __name__ == "__main__": main()
