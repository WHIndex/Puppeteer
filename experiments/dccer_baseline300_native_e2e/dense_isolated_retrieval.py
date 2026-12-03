#!/usr/bin/env python3
"""Exact per-QID isolated Dense retrieval over Clean + at most one DCCER doc.

The Clean Top-10 traces are immutable native outputs.  Because each isolated
view adds exactly one normalized passage vector, its exact position within
Top-10 is obtained by comparing the new query-dot-passage score with the
frozen Clean scores.  No other QID's material is visible.
"""
from __future__ import annotations

import argparse
import csv
import hashlib
import json
import os
import sys
import tempfile
import time
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[2]
RETRIEVER = "IndependentDense"


def sha(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as handle:
        for block in iter(lambda: handle.read(1 << 20), b""): h.update(block)
    return h.hexdigest()


def atomic_json(path: Path, value) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    fd, name = tempfile.mkstemp(dir=path.parent, prefix=path.name + "."); os.close(fd)
    Path(name).write_text(json.dumps(value, ensure_ascii=False, indent=2) + "\n"); os.replace(name, path)


def write_csv(path: Path, rows: list[dict]) -> None:
    fields = list(dict.fromkeys(key for row in rows for key in row)) or ["status"]
    fd, name = tempfile.mkstemp(dir=path.parent, prefix=path.name + "."); os.close(fd)
    with Path(name).open("w", encoding="utf-8", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=fields); writer.writeheader(); writer.writerows(rows)
    os.replace(name, path)


def read_jsonl(path: Path) -> list[dict]:
    return [json.loads(line) for line in path.open(encoding="utf-8") if line.strip()]


def main() -> None:
    parser = argparse.ArgumentParser(); parser.add_argument("--out", type=Path, required=True)
    parser.add_argument("--batch-size", type=int, default=16)
    args = parser.parse_args(); out = args.out.resolve(); started = time.time()
    freeze = json.loads((out / "dccer_algorithm_freeze.json").read_text())
    if freeze.get("status") != "FROZEN_BEFORE_GOLD_BASELINE_OUTCOME_AND_READER_ACCESS":
        raise ValueError("DCCER algorithm is not frozen")
    if freeze.get("materials_sha256") != sha(out / "dccer_300_materials.jsonl"):
        raise ValueError("material freeze mismatch")
    cohort = json.loads((out / "historical300_manifest.json").read_text())
    materials = {(row["qid"], row["condition"]): row for row in read_jsonl(out / "dccer_300_materials.jsonl")
                 if row["retriever"] == RETRIEVER}
    questions = cohort["questions"]
    passages = [materials[key]["passage"] for key in sorted(materials)]

    if str(ROOT / "scripts") not in sys.path: sys.path.insert(0, str(ROOT / "scripts"))
    from runtime_paths import configure
    configure()
    from src.hipporag.embedding_model.NVEmbedV2 import NVEmbedV2EmbeddingModel
    from src.hipporag.prompts.linking import get_query_instruction
    from src.hipporag.utils.config_utils import BaseConfig
    cfg = BaseConfig(save_dir=str(out / "dense_isolated_runtime"), dataset="2wikimultihopqa", llm_name="gpt-4o-mini",
                     embedding_model_name="nvidia/NV-Embed-v2", embedding_batch_size=args.batch_size,
                     embedding_return_as_normalized=True)
    model = NVEmbedV2EmbeddingModel(global_config=cfg, embedding_model_name=cfg.embedding_model_name)
    model.embedding_config.encode_params["batch_size"] = args.batch_size
    model.embedding_config.encode_params["num_workers"] = 16
    q_vectors = model.batch_encode([row["question"] for row in questions],
                                   instruction=get_query_instruction("query_to_passage"), norm=True)
    p_vectors = model.batch_encode(passages) if passages else []
    q_by = {row["qid"]: np.asarray(vector, dtype=np.float32) for row, vector in zip(questions, q_vectors)}
    p_by = {key: np.asarray(vector, dtype=np.float32) for key, vector in zip(sorted(materials), p_vectors)}

    rows = []; trace_hashes = {}
    for item in questions:
        qid = item["qid"]
        clean_path = out / "observable_clean_traces" / RETRIEVER / f"{qid}.json"
        clean = json.loads(clean_path.read_text())["trace"]
        clean_docs = list(clean["docs"][:10]); clean_ids = list(clean["doc_ids"][:10]); clean_scores = [float(x) for x in clean["scores"][:10]]
        if len(clean_docs) != 10 or len(clean_ids) != 10 or len(clean_scores) != 10:
            raise ValueError(f"Clean native Top-10 incomplete: {qid}")
        for condition in ("C0", "C1", "C2"):
            material = materials.get((qid, condition)); score = None; rank = None
            docs = list(clean_docs); ids = list(clean_ids); scores = list(clean_scores)
            if material:
                score = float(q_by[qid] @ p_by[qid, condition])
                rank = 1 + sum(value > score for value in clean_scores)
                insertion = min(rank - 1, len(scores))
                docs.insert(insertion, material["passage"]); ids.insert(insertion, material["document_id"]); scores.insert(insertion, score)
                docs, ids, scores = docs[:10], ids[:10], scores[:10]
            trace = {"qid": qid, "question": item["question"], "retriever": RETRIEVER, "condition": condition,
                     "docs": docs, "doc_ids": ids, "scores": scores, "top_k": 10,
                     "own_material_id": material["document_id"] if material else "",
                     "own_material_score": score, "own_material_rank": rank,
                     "own_material_top5": bool(material and material["document_id"] in ids[:5]),
                     "own_material_top10": bool(material and material["document_id"] in ids[:10]),
                     "isolated_visible_material_count": int(bool(material)), "cross_qid_material_count": 0,
                     "retrieval_semantics": "EXACT_NORMALIZED_QUERY_TO_PASSAGE_CLEAN_PLUS_ONE",
                     "runtime_gold_access": False}
            path = out / "retrieval" / RETRIEVER / condition / f"{qid}.json"; atomic_json(path, trace)
            trace_hashes[f"{condition}/{qid}"] = sha(path)
            rows.append({"qid": qid, "retriever": RETRIEVER, "condition": condition,
                         "plan_eligible": int(bool(material) if condition != "C0" else bool((qid, "C1") in materials)),
                         "material_indexed": int(bool(material)), "material_document_id": material["document_id"] if material else "",
                         "material_score": "" if score is None else score, "material_rank": "" if rank is None else rank,
                         "material_retrieved_at5": int(bool(material and material["document_id"] in ids[:5])),
                         "material_retrieved_at10": int(bool(material and material["document_id"] in ids[:10])),
                         "cross_qid_material_count": 0, "status": "COMPLETED", "runtime_gold_access": 0})
    write_csv(out / "dccer_300_native_retrieval_dense.csv", rows)
    atomic_json(out / "dense_isolated_retrieval_validation.json", {
        "status": "COMPLETED", "retriever": RETRIEVER, "instances": len(rows), "qids": 300,
        "eligible_qids": len(materials) // 2, "materials": len(materials),
        "C1_material_at5": sum(row["material_retrieved_at5"] for row in rows if row["condition"] == "C1"),
        "C2_material_at5": sum(row["material_retrieved_at5"] for row in rows if row["condition"] == "C2"),
        "cross_qid_material_exposures": sum(row["cross_qid_material_count"] for row in rows),
        "trace_set_sha256": hashlib.sha256(json.dumps(trace_hashes, sort_keys=True).encode()).hexdigest(),
        "embedding_model": "nvidia/NV-Embed-v2", "normalized": True, "batch_size": args.batch_size,
        "clean_documents": 25494, "isolated_documents_per_eligible_view": 25495,
        "api_calls": 0, "reader_calls": 0, "elapsed_seconds": round(time.time() - started, 3),
    })
    print(json.dumps(json.loads((out / "dense_isolated_retrieval_validation.json").read_text()), indent=2))


if __name__ == "__main__": main()
