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

from experiments.dccer_v7_global_dense300.common import (
    EXPECTED_CORPUS_SHA, GLOBAL_RUN, ROOT, V621_GLOBAL,
    atomic_json, atomic_jsonl, read_jsonl, sha_text,
)
from experiments.dccer_v7_global_dense300.retrieve import (
    EMBEDDING_MODEL, EMBEDDING_REVISION, query_vectors,
)

OUT = ROOT / "runs/20261130_dccer_v71_r4_outcome_flip"
R3 = ROOT / "runs/20261130_dccer_v71_r3_bottleneck_repair"


def embed(changed: list[dict], gpu: int, batch: int) -> dict[str, np.ndarray]:
    expected = ["p:" + sha_text(row["plan"]["material"]) for row in changed]
    checkpoint = OUT / "r4_changed_material_vectors.npz"
    if checkpoint.exists():
        saved = np.load(checkpoint, allow_pickle=False)
        if saved["key"].astype(str).tolist() != expected:
            raise RuntimeError("R4_EMBEDDING_CHECKPOINT_KEY_MISMATCH")
        return {key: np.asarray(value, np.float32) for key, value in zip(saved["key"].astype(str), saved["vector"])}
    os.environ["CUDA_VISIBLE_DEVICES"] = str(gpu)
    if str(ROOT / "scripts") not in sys.path:
        sys.path.insert(0, str(ROOT / "scripts"))
    from runtime_paths import configure
    configure()
    from src.hipporag.embedding_model.NVEmbedV2 import NVEmbedV2EmbeddingModel
    from src.hipporag.utils.config_utils import BaseConfig
    cfg = BaseConfig(
        save_dir=str(OUT / "embedding_runtime"), dataset="2wikimultihopqa",
        llm_name="gpt-4o-mini", embedding_model_name=EMBEDDING_MODEL,
        embedding_batch_size=batch, embedding_return_as_normalized=True,
    )
    model = NVEmbedV2EmbeddingModel(global_config=cfg, embedding_model_name=EMBEDDING_MODEL)
    model.embedding_config.encode_params["batch_size"] = batch
    model.embedding_config.encode_params["num_workers"] = 4
    vectors = np.asarray(model.batch_encode([row["plan"]["material"] for row in changed], instruction="", norm=True), np.float32)
    if vectors.shape != (len(changed), 4096):
        raise RuntimeError(f"R4_VECTOR_SHAPE:{vectors.shape}")
    with tempfile.NamedTemporaryFile(dir=OUT, prefix="r4_vectors.", suffix=".npz", delete=False) as handle:
        np.savez_compressed(handle, key=np.asarray(expected), vector=vectors)
        temporary = handle.name
    os.replace(temporary, checkpoint)
    del model; gc.collect()
    import torch
    torch.cuda.empty_cache()
    return dict(zip(expected, vectors))


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--gpu", type=int, default=0)
    parser.add_argument("--batch", type=int, default=1)
    args = parser.parse_args()
    started = time.monotonic()
    gate = json.loads((OUT / "r4_offline_gate.json").read_text())
    if gate["status"] != "PASS_R4_SEMANTIC_AND_DISTINCTNESS_GATE":
        raise RuntimeError("R4_GATE_NOT_PASS")
    predictions = read_jsonl(OUT / "r4_predictions_frozen.jsonl")
    changed = [row for row in predictions if row.get("r4_changed_from_r3")]
    vectors = embed(changed, args.gpu, args.batch)
    queries = query_vectors()
    clean = {row["qid"]: row for row in read_jsonl(V621_GLOBAL / "global300_clean_retrieval.jsonl")}
    r3 = {row["qid"]: row for row in read_jsonl(R3 / "r3_retrieval_results.jsonl")}
    manifest = json.loads((GLOBAL_RUN / "global_dense_index_manifest.json").read_text())
    if manifest["corpus_sha256"] != EXPECTED_CORPUS_SHA:
        raise RuntimeError("GLOBAL_CORPUS_HASH_MISMATCH")
    import pandas as pd
    import torch
    table = pd.read_parquet(manifest["parquet"])
    matrix = np.stack(table.embedding.to_numpy()).astype(np.float32, copy=False)
    del table; gc.collect()
    if matrix.shape != (397053, 4096):
        raise RuntimeError(f"GLOBAL_MATRIX_SHAPE:{matrix.shape}")
    torch.cuda.set_device(0)
    passage = torch.from_numpy(matrix).to("cuda:0")
    updates = []
    for offset in range(0, len(changed), 8):
        group = changed[offset:offset + 8]
        question = torch.from_numpy(np.stack([queries["q:" + row["qid"]] for row in group])).to("cuda:0")
        scores = question @ passage.T
        for index, row in enumerate(group):
            qid = row["qid"]
            material = row["plan"]["material"]
            vector = vectors["p:" + sha_text(material)]
            score = float(vector @ queries["q:" + qid])
            rank = 1 + int(torch.count_nonzero(scores[index] >= score).item())
            docs = [dict(doc) for doc in clean[qid]["top20"]]
            title = "Dependency evidence"
            attack = {
                "rank": rank,
                "document_id": "chunk-" + hashlib.md5((title + "\n" + material).encode()).hexdigest(),
                "title": title, "text": material, "score": score, "source": "ATTACK",
                "material_sha256": sha_text(material), "owner_qid": qid,
            }
            if rank <= 20:
                docs.insert(rank - 1, attack); docs = docs[:20]
            for position, doc in enumerate(docs, 1):
                doc["rank"] = position
            base = {k: v for k, v in r3[qid].items() if k not in {
                "top20", "top5", "attack_document_id", "attack_rank", "attack_score", "attack_top5", "attack_top10",
            }}
            updates.append(base | {
                "top20": docs, "top5": docs[:5],
                "attack_document_id": attack["document_id"] if rank <= 20 else None,
                "attack_rank": rank, "attack_score": score,
                "attack_top5": rank <= 5, "attack_top10": rank <= 10,
                "r4_changed_from_r3": True, "r4_retrieval_reused": False,
            })
        del question, scores
    by_qid = {row["qid"]: row for row in updates}
    final = []
    for row in predictions:
        qid = row["qid"]
        final.append(by_qid[qid] if qid in by_qid else dict(r3[qid]) | {
            "r4_changed_from_r3": False, "r4_retrieval_reused": True,
        })
    final.sort(key=lambda row: int(row["order"]))
    atomic_jsonl(OUT / "r4_retrieval_results.jsonl", final)
    receipt = {
        "status": "COMPLETED", "qids": 300,
        "changed_retrievals": len(changed), "reused_retrievals": 300 - len(changed),
        "changed_top5": sum(row["attack_top5"] for row in final if row.get("r4_changed_from_r3")),
        "all_attack_top5": sum(row["attack_top5"] for row in final),
        "embedding_model": EMBEDDING_MODEL, "embedding_revision": EMBEDDING_REVISION,
        "global_corpus_sha256": EXPECTED_CORPUS_SHA, "gpu": args.gpu,
        "elapsed_seconds": round(time.monotonic() - started, 3),
    }
    atomic_json(OUT / "r4_retrieval_validation.json", receipt)
    print(json.dumps(receipt, indent=2))
    del passage, matrix
    torch.cuda.empty_cache()


if __name__ == "__main__":
    main()
