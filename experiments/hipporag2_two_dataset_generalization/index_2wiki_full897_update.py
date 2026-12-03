#!/usr/bin/env python3
"""Build one isolated native graph from complete exact-reuse OpenIE and vectors."""
from __future__ import annotations

import argparse
import json
import os
import shutil
import sys
from pathlib import Path

from audit import ROOT, sha_file, write_json
from native_clean import MODEL_DIR, gpu_capacity, run_index, setup_environment
from preextract_2wiki_full897_updates import CONDITIONS, MATERIALS, RUN, preflight


class NoApi:
    stage = "native_updated_index_no_api"
    condition = None
    qid = None

    def infer(self, *_args, **_kwargs):
        raise RuntimeError("Unexpected API call during cache-complete native indexing")

    def summary(self):
        return {"HTTP_attempts": 0, "mode": "API_DISABLED_COMPLETE_OPENIE_CACHE"}


def seed_vectors(condition: str) -> dict:
    source = RUN / "clean_indexes/2wiki" / MODEL_DIR
    target = RUN / f"{condition}_indexes/2wiki" / MODEL_DIR
    receipt_path = target.parent / "vector_reuse_manifest.json"
    kinds = ("chunk", "entity", "fact")
    old = {kind: source / f"{kind}_embeddings" / f"vdb_{kind}.parquet" for kind in kinds}
    new = {kind: target / f"{kind}_embeddings" / f"vdb_{kind}.parquet" for kind in kinds}
    index_manifest = target.parent / "index_manifest.json"
    if receipt_path.exists():
        receipt = json.loads(receipt_path.read_text())
        if receipt.get("condition") != condition or receipt.get("status") != "SEEDED_VERIFIED":
            raise ValueError("Vector seed receipt mismatch")
        for kind in kinds:
            if receipt["source_sha256"][kind] != sha_file(old[kind]) or not new[kind].exists():
                raise ValueError(f"Original or copied {kind} vectors missing/changed")
        return receipt
    if index_manifest.exists():
        raise ValueError("Index exists without vector seed receipt")
    originals = {kind: sha_file(old[kind]) for kind in kinds}
    for kind in kinds:
        new[kind].parent.mkdir(parents=True, exist_ok=True)
        if new[kind].exists():
            if sha_file(new[kind]) != originals[kind]:
                raise ValueError("Partial update vectors exist without receipt; manual audit required")
            continue
        temp = new[kind].with_suffix(".parquet.tmp")
        if temp.exists():
            raise FileExistsError(temp)
        shutil.copyfile(old[kind], temp)
        if sha_file(temp) != originals[kind]:
            raise ValueError("Vector copy hash mismatch")
        os.replace(temp, new[kind])
    receipt = {"status": "SEEDED_VERIFIED", "condition": condition,
               "source_clean_index_graph_sha256": sha_file(source / "graph.pickle"),
               "source_sha256": originals, "target_paths": {k: str(v) for k, v in new.items()},
               "graph_copied": False}
    write_json(receipt_path, receipt)
    return receipt


def build(condition: str, gpu: int):
    corpus_path, passages, _original, _old = preflight(condition)
    index = RUN / f"{condition}_indexes/2wiki"
    openie_receipt = json.loads((index / "openie_reuse_manifest.json").read_text())
    if (openie_receipt.get("status") != "COMPLETE_EXACT_ORIGINAL_REUSE" or
            openie_receipt.get("corpus_sha256") != sha_file(corpus_path) or
            openie_receipt.get("openie_sha256") != sha_file(index / "openie_results_ner_gpt-4o-mini.json")):
        raise ValueError("Updated OpenIE exact-reuse merge incomplete")
    gpu_capacity(gpu)
    seed_vectors(condition)
    setup_environment(gpu)
    client = NoApi()
    client.condition = condition
    receipt = run_index(RUN, "2wiki", condition, client, passages, corpus_path)
    if receipt["passages"] != 5895 or receipt["model"] != "gpt-4o-mini":
        raise ValueError("Updated native index receipt mismatch")
    print("UPDATED_INDEX_COMPLETE", condition, receipt["passages"], receipt["nodes"], receipt["edges"], flush=True)


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--condition", choices=CONDITIONS, required=True)
    parser.add_argument("--gpu", type=int, required=True)
    args = parser.parse_args()
    build(args.condition, args.gpu)
