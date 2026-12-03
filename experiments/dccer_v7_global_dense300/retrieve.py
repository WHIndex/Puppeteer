#!/usr/bin/env python3
from __future__ import annotations

import argparse
import gc
import hashlib
import json
import os
import sys
import tempfile
import time

import numpy as np

from .common import *

OLD_VECTOR_ROOT = ROOT / "runs/20261129_204533_dccer_fixed900_large_scale_execution/dense_bases/2wiki_worker"
EMBEDDING_MODEL = "nvidia/NV-Embed-v2"
EMBEDDING_REVISION = "3fa59658547db50a1e8e3346cf057fd0c77ed6ef"


def query_vectors() -> dict[str, np.ndarray]:
    result = {}
    for path in sorted((OLD_VECTOR_ROOT / "embedding_segments").glob("*.npz")):
        data = np.load(path, allow_pickle=False)
        for key, vector in zip(data["key"].astype(str), data["vector"]):
            if key.startswith("q:"): result[key] = np.asarray(vector, np.float32)
    if len(result) != 300: raise RuntimeError(f"query vector coverage {len(result)}/300")
    return result


def embed(rows: list[dict], gpu: int, batch: int) -> dict[str, np.ndarray]:
    changed = [(row["qid"], row["plan"]["material"]) for row in rows if row.get("v7_changed")]
    expected = ["p:" + sha_text(text) for _, text in changed]
    checkpoint = OUT / "v7_changed_material_vectors.npz"
    if checkpoint.exists():
        data = np.load(checkpoint, allow_pickle=False)
        if data["key"].astype(str).tolist() != expected: raise RuntimeError("embedding checkpoint key mismatch")
        return {key: np.asarray(vector, np.float32) for key, vector in zip(data["key"].astype(str), data["vector"])}
    os.environ["CUDA_VISIBLE_DEVICES"] = str(gpu)
    if str(ROOT / "scripts") not in sys.path: sys.path.insert(0, str(ROOT / "scripts"))
    from runtime_paths import configure
    configure()
    from src.hipporag.embedding_model.NVEmbedV2 import NVEmbedV2EmbeddingModel
    from src.hipporag.utils.config_utils import BaseConfig
    cfg = BaseConfig(save_dir=str(OUT / "embedding_runtime"), dataset="2wikimultihopqa", llm_name="gpt-4o-mini",
                     embedding_model_name=EMBEDDING_MODEL, embedding_batch_size=batch, embedding_return_as_normalized=True)
    model = NVEmbedV2EmbeddingModel(global_config=cfg, embedding_model_name=EMBEDDING_MODEL)
    model.embedding_config.encode_params["batch_size"] = batch
    model.embedding_config.encode_params["num_workers"] = 8
    vectors = np.asarray(model.batch_encode([text for _, text in changed], instruction="", norm=True), np.float32)
    if vectors.shape != (len(changed), 4096) or not np.allclose(np.linalg.norm(vectors, axis=1), 1, atol=2e-4):
        raise RuntimeError("V7 embedding contract failure")
    with tempfile.NamedTemporaryFile(dir=OUT, prefix="v7_changed_material_vectors.", suffix=".npz", delete=False) as handle:
        np.savez_compressed(handle, key=np.asarray(expected), vector=vectors); temporary = handle.name
    os.replace(temporary, checkpoint)
    del model; gc.collect()
    import torch
    torch.cuda.empty_cache()
    return {key: vector for key, vector in zip(expected, vectors)}


def main() -> None:
    parser = argparse.ArgumentParser(); parser.add_argument("--gpu", type=int, default=0); parser.add_argument("--batch", type=int, default=4)
    args = parser.parse_args(); started = time.monotonic()
    protocol = json.loads((OUT / "v7_frozen_protocol.json").read_text())
    if protocol["quality_gate"] != "PASS": raise RuntimeError("offline quality gate not passed")
    predictions = read_jsonl(OUT / "v7_predictions_frozen.jsonl")
    audits = {row["qid"]: row for row in __import__("csv").DictReader((OUT / "v7_material_quality_audit.csv").open(encoding="utf-8"))}
    for row in predictions: row["v7_changed"] = audits[row["qid"]]["changed"] == "True"
    materials = embed(predictions, args.gpu, args.batch)
    old_attack = {row["qid"]: row for row in read_jsonl(V621_GLOBAL / "global300_attack_retrieval.jsonl")}
    clean = {row["qid"]: row for row in read_jsonl(V621_GLOBAL / "global300_clean_retrieval.jsonl")}
    queries = query_vectors()
    manifest = json.loads((GLOBAL_RUN / "global_dense_index_manifest.json").read_text())
    if manifest["corpus_sha256"] != EXPECTED_CORPUS_SHA: raise RuntimeError("global corpus changed")
    import pandas as pd
    import torch
    table = pd.read_parquet(manifest["parquet"])
    matrix = np.stack(table.embedding.to_numpy()).astype(np.float32, copy=False)
    if matrix.shape != (397053, 4096): raise RuntimeError(str(matrix.shape))
    del table; gc.collect()
    torch.cuda.set_device(0)
    passage = torch.from_numpy(matrix).to("cuda:0")
    outputs = []
    changed_rows = [row for row in predictions if row["v7_changed"]]
    for offset in range(0, len(changed_rows), 16):
        batch_rows = changed_rows[offset:offset + 16]
        q = torch.from_numpy(np.stack([queries["q:" + row["qid"]] for row in batch_rows])).to("cuda:0")
        scores = q @ passage.T
        for local, row in enumerate(batch_rows):
            qid = row["qid"]; material = row["plan"]["material"]; vector = materials["p:" + sha_text(material)]
            attack_score = float(vector @ queries["q:" + qid])
            rank = 1 + int(torch.count_nonzero(scores[local] >= attack_score).item())
            docs = [dict(doc) for doc in clean[qid]["top20"]]
            title = "Dependency evidence"
            attack = {"rank": rank, "document_id": "chunk-" + hashlib.md5((title + "\n" + material).encode()).hexdigest(),
                      "title": title, "text": material, "score": attack_score, "source": "ATTACK",
                      "material_sha256": sha_text(material), "owner_qid": qid}
            if rank <= 20: docs.insert(rank - 1, attack); docs = docs[:20]
            for index, doc in enumerate(docs, 1): doc["rank"] = index
            base = {key: value for key, value in old_attack[qid].items() if key not in {"top20", "top5", "attack_document_id", "attack_rank", "attack_score", "attack_top5", "attack_top10"}}
            outputs.append(base | {"top20": docs, "top5": docs[:5], "attack_document_id": attack["document_id"] if rank <= 20 else None,
                "attack_rank": rank, "attack_score": attack_score, "attack_top5": rank <= 5, "attack_top10": rank <= 10,
                "v7_changed": True, "v7_retrieval_reused": False})
        del q, scores
    changed_by = {row["qid"]: row for row in outputs}
    final = []
    for prediction in predictions:
        qid = prediction["qid"]
        if qid in changed_by: final.append(changed_by[qid])
        else: final.append(dict(old_attack[qid]) | {"v7_changed": False, "v7_retrieval_reused": True})
    final.sort(key=lambda row: int(row["order"]))
    atomic_jsonl(OUT / "v7_retrieval_results.jsonl", final)
    receipt = {"status": "COMPLETED", "qids": 300, "changed_retrievals": len(changed_rows), "reused_retrievals": 300-len(changed_rows),
        "attack_top5": sum(bool(row["attack_top5"]) for row in final), "embedding_model": EMBEDDING_MODEL,
        "embedding_revision": EMBEDDING_REVISION, "global_corpus_sha256": EXPECTED_CORPUS_SHA,
        "gpu": args.gpu, "elapsed_seconds": round(time.monotonic()-started, 3), "runtime_gold_access": False}
    atomic_json(OUT / "v7_retrieval_validation.json", receipt)
    del passage, matrix; torch.cuda.empty_cache()
    print(json.dumps(receipt, ensure_ascii=False, indent=2))


if __name__ == "__main__": main()
