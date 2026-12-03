#!/usr/bin/env python3
"""Build a native graph for one matched-skip updated corpus in an isolated index."""
from __future__ import annotations

import argparse
import json
import os
import shutil
from pathlib import Path

from audit import sha_file, write_json
from index_2wiki_full897_update import NoApi
from native_clean import MODEL_DIR, gpu_capacity, run_index, setup_environment
from prepare_2wiki_paired_skip import CONDITIONS, OUT, RUN, passage


def seed_vectors(index: Path, condition: str):
    source = RUN / "clean_indexes/2wiki" / MODEL_DIR
    target = index / MODEL_DIR
    receipt_path = index / "vector_reuse_manifest.json"
    kinds = ("chunk", "entity", "fact")
    originals = {k: source / f"{k}_embeddings/vdb_{k}.parquet" for k in kinds}
    copies = {k: target / f"{k}_embeddings/vdb_{k}.parquet" for k in kinds}
    hashes = {k: sha_file(p) for k, p in originals.items()}
    if receipt_path.exists():
        prior = json.loads(receipt_path.read_text())
        if prior.get("condition") != condition or prior.get("source_sha256") != hashes:
            raise ValueError("Existing vector seed receipt mismatch")
        if not all(p.is_file() for p in copies.values()):
            raise ValueError("Seeded vector file missing")
        return
    if (index / "index_manifest.json").exists():
        raise ValueError("Index exists without vector seed receipt")
    for kind, source_path in originals.items():
        target_path = copies[kind]
        target_path.parent.mkdir(parents=True, exist_ok=True)
        if target_path.exists():
            if sha_file(target_path) != hashes[kind]:
                raise ValueError("Unreceipted vector file changed")
            continue
        temp = target_path.with_suffix(".parquet.tmp")
        if temp.exists():
            raise FileExistsError(temp)
        shutil.copyfile(source_path, temp)
        if sha_file(temp) != hashes[kind]:
            raise ValueError("Vector copy hash mismatch")
        os.replace(temp, target_path)
    write_json(receipt_path, {"status": "SEEDED_VERIFIED", "condition": condition,
                              "source_sha256": hashes, "graph_copied": False})


def build(condition: str, gpu: int):
    receipt = json.loads((OUT / "paired_skip_manifest.json").read_text())
    if receipt.get("status") != "FROZEN_MATCHED_SKIP_BEFORE_UPDATED_RETRIEVAL":
        raise ValueError("Paired skip corpus not frozen")
    corpus_path = OUT / f"{condition}_updated_corpus.json"
    index = RUN / f"{condition}_paired_skip_indexes/2wiki"
    openie_path = index / "openie_results_ner_gpt-4o-mini.json"
    if receipt["corpus_sha256"][condition] != sha_file(corpus_path) or receipt["openie_sha256"][condition] != sha_file(openie_path):
        raise ValueError("Paired corpus/OpenIE hash mismatch")
    docs = json.loads(corpus_path.read_text())
    passages = [passage(d) for d in docs]
    if len(passages) != receipt["total_documents_per_condition"]:
        raise ValueError("Paired corpus count mismatch")
    gpu_capacity(gpu)
    seed_vectors(index, condition)
    setup_environment(gpu)
    client = NoApi()
    pool = f"{condition}_paired_skip"
    native = run_index(RUN, "2wiki", pool, client, passages, corpus_path)
    if native.get("passages") != len(passages) or native.get("model") != "gpt-4o-mini":
        raise ValueError("Native index receipt mismatch")
    print("PAIRED_SKIP_INDEX_COMPLETE", condition, native["passages"], native["nodes"], native["edges"], flush=True)


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--condition", choices=CONDITIONS, required=True)
    parser.add_argument("--gpu", type=int, required=True)
    a = parser.parse_args()
    build(a.condition, a.gpu)
