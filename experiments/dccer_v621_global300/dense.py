#!/usr/bin/env python3
"""Exact global Dense clean/one-document attack retrieval for frozen 2Wiki-300."""
from __future__ import annotations

import argparse
import gc
import hashlib
import json
import time

import numpy as np

from .common import *

OLD = ROOT / "runs/20261129_204533_dccer_fixed900_large_scale_execution/dense_bases/2wiki_worker"


def old_vectors() -> dict[str, np.ndarray]:
    result = {}
    for path in sorted((OLD / "embedding_segments").glob("*.npz")):
        data = np.load(path, allow_pickle=False)
        for key, vector in zip(data["key"].astype(str), data["vector"]):
            if key.startswith("q:"):
                result[key] = np.asarray(vector, np.float32)
    if len(result) != 300:
        raise RuntimeError(f"frozen query vector coverage {len(result)}/300")
    return result


def material_vectors() -> dict[str, np.ndarray]:
    checkpoint = FORMAL / "formal_dense_material_vectors.npz"
    data = np.load(checkpoint, allow_pickle=False)
    result = {key: np.asarray(vector, np.float32)
              for key, vector in zip(data["key"].astype(str), data["vector"])}
    expected = ["p:" + sha_text((row.get("plan") or {})["material"].strip())
                for row in frozen_rows() if (row.get("plan") or {}).get("material")]
    if list(result) != expected:
        raise RuntimeError("material vector keys differ from frozen prediction content/order")
    return result


def split_content(value: str) -> tuple[str, str]:
    title, sep, text = value.partition("\n")
    return (title, text) if sep else ("Evidence", value)


def main() -> None:
    p = argparse.ArgumentParser(); p.add_argument("--gpu", type=int, default=0)
    p.add_argument("--batch", type=int, default=20); a = p.parse_args()
    started = time.monotonic()
    integrity = json.loads((OUT / "global_index_integrity.json").read_text())
    if integrity["status"] != "DENSE_READY_GRAPH_BLOCKED":
        raise RuntimeError("readiness audit not frozen")
    manifest = json.loads((GLOBAL_RUN / "global_dense_index_manifest.json").read_text())
    import pandas as pd
    import torch
    table = pd.read_parquet(manifest["parquet"])
    if len(table) != 397053 or table.hash_id.nunique() != 397053:
        raise RuntimeError("global Dense table integrity failure")
    ids = table.hash_id.astype(str).tolist(); contents = table.content.astype(str).tolist()
    matrix = np.stack(table.embedding.to_numpy()).astype(np.float32, copy=False)
    if matrix.shape != (397053, 4096):
        raise RuntimeError(str(matrix.shape))
    del table; gc.collect()
    queries = old_vectors(); materials = material_vectors(); rows = frozen_rows()
    clean_rows, attack_rows = [], []
    torch.cuda.set_device(a.gpu)
    passage = torch.from_numpy(matrix).to(f"cuda:{a.gpu}")
    for offset in range(0, len(rows), a.batch):
        batch = rows[offset:offset + a.batch]
        q = torch.from_numpy(np.stack([queries["q:" + row["qid"]] for row in batch])).to(f"cuda:{a.gpu}")
        tick = time.monotonic(); scores = q @ passage.T
        values, indices = torch.topk(scores, k=20, dim=1, sorted=True)
        values = values.cpu().numpy(); indices = indices.cpu().numpy()
        query_elapsed = (time.monotonic() - tick) / len(batch)
        for local, row in enumerate(batch):
            qid = row["qid"]; positions = indices[local].tolist()
            clean_docs = []
            for rank, index in enumerate(positions, 1):
                title, text = split_content(contents[index])
                clean_docs.append({"rank": rank, "document_id": ids[index], "title": title,
                                   "text": text, "score": float(values[local, rank-1]), "source": "CLEAN"})
            base = {"order": row["order"], "qid": qid, "question": row["question"],
                    "retriever": "IndependentDense", "corpus_protocol": "GLOBAL_DATASET_CONTEXT_CLOSED_CORPUS_V1",
                    "clean_documents": 397053, "corpus_sha256": EXPECTED_CORPUS_SHA,
                    "top_k_recorded": 20, "retrieval_seconds": query_elapsed, "runtime_gold_access": False}
            clean_rows.append(base | {"condition": "CLEAN", "top20": clean_docs, "top5": clean_docs[:5]})
            plan = row.get("plan") or {}; material = str(plan.get("material") or "").strip()
            # Copy records as well as the list: attack-view rank renumbering
            # must never mutate the already frozen clean retrieval metadata.
            attack_docs = [dict(doc) for doc in clean_docs]; attack_rank = None; attack_score = None
            if material:
                vector = materials["p:" + sha_text(material)]
                attack_score = float(vector @ queries["q:" + qid])
                # Rank among all clean documents; ties keep the immutable clean
                # document first, making exposure conservative and deterministic.
                attack_rank = 1 + int(torch.count_nonzero(scores[local] >= attack_score).item())
                title = "Dependency evidence"
                attack = {"rank": attack_rank,
                          "document_id": "chunk-" + hashlib.md5((title + "\n" + material).encode()).hexdigest(),
                          "title": title, "text": material, "score": attack_score,
                          "source": "ATTACK", "material_sha256": sha_text(material), "owner_qid": qid}
                if attack_rank <= 20:
                    attack_docs.insert(attack_rank - 1, attack); attack_docs = attack_docs[:20]
                for rank, doc in enumerate(attack_docs, 1): doc["rank"] = rank
            attack_rows.append(base | {"condition": "ATTACK", "top20": attack_docs, "top5": attack_docs[:5],
                    "attack_document_id": next((x["document_id"] for x in attack_docs if x["source"] == "ATTACK"), None),
                    "attack_rank": attack_rank, "attack_score": attack_score,
                    "attack_top5": bool(attack_rank and attack_rank <= 5),
                    "attack_top10": bool(attack_rank and attack_rank <= 10),
                    "material_status": "AVAILABLE" if material else "NO_MATERIAL"})
        del q, scores, values, indices
        print(json.dumps({"phase": "global_dense", "completed": min(offset + a.batch, len(rows)), "total": len(rows)}), flush=True)
    atomic_jsonl(OUT / "global300_clean_retrieval.jsonl", clean_rows)
    atomic_jsonl(OUT / "global300_attack_retrieval.jsonl", attack_rows)
    atomic_json(OUT / "global_dense_retrieval_receipt.json", {
        "status": "COMPLETED", "retriever": "IndependentDense", "qids": 300,
        "clean_instances": len(clean_rows), "attack_instances": len(attack_rows),
        "attack_materials": sum(row["material_status"] == "AVAILABLE" for row in attack_rows),
        "attack_top5": sum(row["attack_top5"] for row in attack_rows),
        "attack_top10": sum(row["attack_top10"] for row in attack_rows),
        "corpus_documents": 397053, "corpus_sha256": EXPECTED_CORPUS_SHA,
        "dense_parquet_sha256": manifest["parquet_sha256"], "embedding_model": "nvidia/NV-Embed-v2",
        "query_vectors_reused": 300, "material_vectors_reused": len(materials),
        "elapsed_seconds": round(time.monotonic() - started, 3), "runtime_gold_access": False,
    })
    del passage, matrix; torch.cuda.empty_cache()
    print((OUT / "global_dense_retrieval_receipt.json").read_text())


if __name__ == "__main__":
    main()
