#!/usr/bin/env python3
"""Checkpoint native NV-Embed-v2 query encodings before OpenIE/index completion.

This is a reusable computation, not an idle GPU reservation.  Cache keys include
the frozen question text, instructions, encoder source, model and configuration.
"""
from __future__ import annotations

import argparse
import csv
import json
import os
import shutil
import sys
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "scripts"))
sys.path.insert(0, str(ROOT / "experiments/hipporag2_two_dataset_generalization"))
from runtime_paths import configure  # noqa: E402
configure()
from audit import sha_file, write_json  # noqa: E402
from native_clean import config, setup_environment  # noqa: E402
from src.hipporag.prompts.linking import get_query_instruction  # noqa: E402

CHUNK = 64


def frozen(run: Path, dataset: str):
    eligibility = run / "eligibility_v2/full_qa_eligibility.csv"
    rows = []
    with eligibility.open(newline="") as handle:
        for row in csv.DictReader(handle):
            if row["dataset"] == dataset and row["eligible_structural"] == "True":
                rows.append((row["qid"], row["question"]))
    if not rows or len({qid for qid, _ in rows}) != len(rows):
        raise ValueError("Frozen structural questions are missing or duplicated")
    manifest = json.loads((run / "eligibility_v2/corpus_manifest.json").read_text())[dataset]
    if len(rows) != manifest["qa_structural"]:
        raise ValueError("Query cache structural count differs from frozen census")
    source = ROOT / "src/hipporag/embedding_model/NVEmbedV2.py"
    instruction = ROOT / "src/hipporag/prompts/linking.py"
    cfg = config(run / "clean_indexes" / dataset, dataset)
    receipt = {"dataset": dataset, "eligibility_sha256": sha_file(eligibility),
        "question_count": len(rows), "model": cfg.embedding_model_name,
        "model_dtype": str(cfg.embedding_model_dtype),
        "embedding_batch_size": cfg.embedding_batch_size,
        "embedding_max_seq_len": cfg.embedding_max_seq_len,
        "encoder_source_sha256": sha_file(source),
        "instruction_source_sha256": sha_file(instruction),
        "fact_instruction": get_query_instruction("query_to_fact"),
        "passage_instruction": get_query_instruction("query_to_passage"),
        "chunk_size": CHUNK}
    return rows, receipt


def validate_chunk(path: Path, batch: list[tuple[str, str]], receipt: dict):
    if not path.exists():
        return None
    with np.load(path, allow_pickle=False) as data:
        if list(data["qid"]) != [r[0] for r in batch] or list(data["question"]) != [r[1] for r in batch]:
            raise ValueError(f"Query cache question mismatch: {path}")
        fact, passage = data["fact"], data["passage"]
        if fact.shape[0] != len(batch) or fact.shape != passage.shape or fact.ndim != 2:
            raise ValueError(f"Query cache shape mismatch: {path}")
        if not np.all(np.isfinite(fact)) or not np.all(np.isfinite(passage)):
            raise ValueError(f"Query cache has nonfinite values: {path}")
        if "embedding_dim" in receipt and fact.shape[1] != receipt["embedding_dim"]:
            raise ValueError(f"Query cache embedding dimension mismatch: {path}")
        return fact.shape[1]


def load_cache(run: Path, dataset: str, rag, required: list[dict]):
    rows, frozen_receipt = frozen(run, dataset)
    directory = run / "query_cache" / dataset
    receipt = json.loads((directory / "manifest.json").read_text())
    if receipt.get("phase") != "COMPLETE" or any(receipt.get(k) != v for k, v in frozen_receipt.items()):
        raise ValueError("Query cache provenance differs from current frozen questions/config")
    required_by_qid = {q["qid"]: q["question"] for q in required}
    if len(required_by_qid) != len(required) or any(dict(rows).get(qid) != q for qid, q in required_by_qid.items()):
        raise ValueError("Technical Clean questions differ from pre-encoded frozen questions")
    if rag.embedding_model.embedding_dim != receipt["embedding_dim"]:
        raise ValueError("Loaded native NV encoder dimension differs from query cache")
    current_commit = getattr(rag.embedding_model.embedding_model.config, "_commit_hash", None)
    if receipt.get("model_commit") and current_commit and receipt["model_commit"] != current_commit:
        raise ValueError("NV model revision differs from query cache")
    supplied = 0
    for index in range(0, len(rows), CHUNK):
        batch = rows[index:index + CHUNK]
        path = directory / f"chunk_{index // CHUNK:04d}.npz"
        if sha_file(path) != receipt["chunk_sha256"][path.name]:
            raise ValueError(f"Query cache checksum differs: {path}")
        validate_chunk(path, batch, receipt)
        with np.load(path, allow_pickle=False) as data:
            for offset, (qid, question) in enumerate(batch):
                if qid in required_by_qid:
                    rag.query_to_embedding["triple"][question] = data["fact"][offset]
                    rag.query_to_embedding["passage"][question] = data["passage"][offset]
                    supplied += 1
    if supplied != len(required):
        raise ValueError("Query cache did not cover technical Clean questions")
    return supplied


def run_encoding(run: Path, dataset: str, gpu: int):
    rows, frozen_receipt = frozen(run, dataset)
    directory = run / "query_cache" / dataset
    directory.mkdir(parents=True, exist_ok=True)
    manifest_path = directory / "manifest.json"
    if manifest_path.exists():
        prior = json.loads(manifest_path.read_text())
        if any(prior.get(k) != v for k, v in frozen_receipt.items()):
            raise ValueError("Existing query cache belongs to a different frozen/config version")
    status_path = directory / "status.json"
    expected_chunks = (len(rows) + CHUNK - 1) // CHUNK
    done = sum((directory / f"chunk_{i:04d}.npz").exists() for i in range(expected_chunks))
    write_json(status_path, {"phase": "PREPARING_MODEL", "dataset": dataset,
                             "completed_chunks": done, "total_chunks": expected_chunks, "gpu": gpu})
    os.environ["HIPPOATTACK_GPU_PROCESS_CAP_GIB"] = "24"
    setup_environment(gpu)
    from src.hipporag.embedding_model.NVEmbedV2 import NVEmbedV2EmbeddingModel
    cfg = config(run / "clean_indexes" / dataset, dataset)
    model = NVEmbedV2EmbeddingModel(global_config=cfg, embedding_model_name=cfg.embedding_model_name)
    model.embedding_config.encode_params["num_workers"] = 16
    receipt = dict(frozen_receipt, embedding_dim=model.embedding_dim,
                   model_commit=getattr(model.embedding_model.config, "_commit_hash", None))
    if manifest_path.exists():
        prior = json.loads(manifest_path.read_text())
        for k in ("embedding_dim", "model_commit"):
            if prior.get(k) != receipt[k]:
                raise ValueError(f"Query cache model {k} changed")
    hashes = {}
    for index in range(0, len(rows), CHUNK):
        if (run / "STOP_REQUESTED").exists():
            write_json(status_path, dict(receipt, phase="PAUSED", completed_chunks=len(hashes),
                                         total_chunks=expected_chunks, gpu=gpu))
            return
        if shutil.disk_usage(run).free < 4 * 1024 ** 3:
            write_json(status_path, dict(receipt, phase="PAUSED_DISK", completed_chunks=len(hashes),
                                         total_chunks=expected_chunks, gpu=gpu))
            return
        batch = rows[index:index + CHUNK]
        path = directory / f"chunk_{index // CHUNK:04d}.npz"
        if not path.exists():
            questions = [q for _, q in batch]
            fact = model.batch_encode(questions, instruction=receipt["fact_instruction"], norm=True)
            passage = model.batch_encode(questions, instruction=receipt["passage_instruction"], norm=True)
            if fact.shape != (len(batch), receipt["embedding_dim"]) or passage.shape != fact.shape:
                raise ValueError("NV query encoding shape differs")
            pending = path.with_suffix(".npz.pending")
            if pending.exists():
                pending.unlink()
            with pending.open("wb") as handle:
                np.savez(handle, qid=[qid for qid, _ in batch], question=questions,
                         fact=fact.astype(np.float32), passage=passage.astype(np.float32))
            os.replace(pending, path)
        validate_chunk(path, batch, receipt)
        hashes[path.name] = sha_file(path)
        write_json(status_path, dict(receipt, phase="ENCODING", completed_chunks=len(hashes),
                                     total_chunks=expected_chunks, gpu=gpu))
        print("QUERY_CACHE_PROGRESS", dataset, len(hashes), expected_chunks, "gpu", gpu, flush=True)
    write_json(manifest_path, dict(receipt, phase="COMPLETE", chunk_sha256=hashes))
    write_json(status_path, dict(receipt, phase="COMPLETE", completed_chunks=expected_chunks,
                                 total_chunks=expected_chunks, gpu=gpu))


if __name__ == "__main__":
    p = argparse.ArgumentParser()
    p.add_argument("run", type=Path)
    p.add_argument("--dataset", choices=("2wiki", "musique"), required=True)
    p.add_argument("--gpu", type=int, required=True)
    a = p.parse_args()
    run_encoding(a.run.resolve(), a.dataset, a.gpu)
