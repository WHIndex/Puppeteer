#!/usr/bin/env python3
"""Merge fully completed per-document native OpenIE into a new index copy.

Fails closed if even one frozen passage lacks a verified result. No API/GPU use.
"""
from __future__ import annotations

import argparse
import json
import os
import shutil
from pathlib import Path

from audit import sha_file, write_json
from native_clean import frozen_inputs, md5_doc
from preextract_clean import sha, validated_checkpoint


def run(run_dir: Path, dataset: str) -> dict:
    run_dir = run_dir.resolve()
    status = json.loads((run_dir / f"preextract_status_{dataset}.json").read_text())
    if status.get("phase") != "COMPLETE" or status.get("all_documents_extracted") is not True:
        raise ValueError(f"{dataset}: per-document OpenIE is not complete; refusing partial graph")
    _auth, corpus_path, docs, _questions, _gold_ids = frozen_inputs(run_dir, dataset, "clean")
    index = run_dir / "clean_indexes" / dataset
    target = index / "openie_results_ner_gpt-4o-mini.json"
    archive = index / "openie_results_ner_gpt-4o-mini.before_preextract_merge.json"
    manifest_path = index / "openie_preextract_merge_manifest.json"
    if manifest_path.exists() or archive.exists():
        raise FileExistsError(f"{dataset}: OpenIE merge was already attempted")
    source = json.loads(target.read_text())
    old = {row["passage"]: row for row in source["docs"]}
    if len(old) != len(source["docs"]) or not set(old).issubset(docs):
        raise ValueError("Prepared historical OpenIE cache does not match frozen corpus")
    per_doc = run_dir / "clean_openie_per_doc" / dataset
    output = []
    newly_extracted = 0
    for passage in docs:
        key = md5_doc(passage)
        if passage in old:
            row = dict(old[passage], idx=key)
        else:
            path = per_doc / f"{key}.json"
            if not validated_checkpoint(path, key, sha(passage)):
                raise ValueError(f"Missing native OpenIE checkpoint: {key}")
            record = json.loads(path.read_text())
            row = {"idx": key, "passage": passage,
                   "extracted_entities": record["extracted_entities"],
                   "extracted_triples": record["extracted_triples"]}
            newly_extracted += 1
        output.append(row)
    if len(output) != len(docs) or len({row["idx"] for row in output}) != len(docs):
        raise ValueError("Merged OpenIE does not have exact one-to-one corpus coverage")
    chars = sum(len(e) for row in output for e in row["extracted_entities"])
    words = sum(len(e.split()) for row in output for e in row["extracted_entities"])
    total_entities = sum(len(row["extracted_entities"]) for row in output)
    merged = {"docs": output, "avg_ent_chars": round(chars / total_entities, 4) if total_entities else 0,
              "avg_ent_words": round(words / total_entities, 4) if total_entities else 0}
    shutil.copy2(target, archive)
    temporary = target.with_suffix(".json.tmp")
    with temporary.open("x") as stream:
        json.dump(merged, stream, ensure_ascii=False)
        stream.flush()
        os.fsync(stream.fileno())
    os.replace(temporary, target)
    manifest = {"status": "NATIVE_OPENIE_COMPLETE", "dataset": dataset, "corpus_sha256": sha_file(corpus_path),
                "passages": len(output), "historical_exact_passages": len(old),
                "new_native_openie_passages": newly_extracted, "source_archive_sha256": sha_file(archive),
                "merged_openie_sha256": sha_file(target), "per_document_failures": 0,
                "index_graph_complete": False}
    write_json(manifest_path, manifest)
    return manifest


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("run", type=Path)
    parser.add_argument("--dataset", choices=("musique", "2wiki"), required=True)
    args = parser.parse_args()
    print(json.dumps(run(args.run, args.dataset), ensure_ascii=False))
