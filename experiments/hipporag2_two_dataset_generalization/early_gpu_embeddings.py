#!/usr/bin/env python3
"""Encode verified partial native OpenIE facts/entities on one local GPU.

Writes only to a separate staging directory. The live index is untouched.
"""
from __future__ import annotations

import argparse
import json
import os
import subprocess
from datetime import datetime
from pathlib import Path
from zoneinfo import ZoneInfo

from audit import sha_file, write_json
from native_clean import config, frozen_inputs, md5_doc, setup_environment
from preextract_clean import sha, validated_checkpoint


def early_gpu_capacity(gpu: int, min_free_mib: int) -> dict:
    output = subprocess.check_output(["nvidia-smi", "--query-gpu=index,memory.free,utilization.gpu",
                                      "--format=csv,noheader,nounits"], text=True)
    for line in output.splitlines():
        index, free, utilization = (int(x.strip()) for x in line.split(","))
        if index == gpu:
            if free < min_free_mib:
                raise RuntimeError(f"GPU {gpu} has {free} MiB free; requires {min_free_mib}")
            return {"index": index, "free_mib_at_start": free, "utilization_percent": utilization}
    raise RuntimeError(f"GPU {gpu} unavailable")


def run(run_dir: Path, dataset: str, gpu: int, min_free_mib: int, memory_cap_gib: int) -> dict:
    if min_free_mib < memory_cap_gib * 1024 + 8192:
        raise ValueError("GPU free-memory margin must be at least 8 GiB")
    run_dir = run_dir.resolve()
    _auth, corpus_path, docs, _questions, _gold_ids = frozen_inputs(run_dir, dataset, "clean")
    index = run_dir / "clean_indexes" / dataset
    old_path = index / "openie_results_ner_gpt-4o-mini.json"
    old_rows = json.loads(old_path.read_text())["docs"]
    if {x["passage"] for x in old_rows} - set(docs):
        raise ValueError("Prepared OpenIE contains foreign passage")
    by_text = {x["passage"]: x for x in old_rows}
    per_doc = run_dir / "clean_openie_per_doc" / dataset
    rows = []
    skipped_incomplete = 0
    for passage in docs:
        if passage in by_text:
            rows.append(dict(by_text[passage], idx=md5_doc(passage)))
            continue
        key = md5_doc(passage)
        path = per_doc / f"{key}.json"
        try:
            ready = validated_checkpoint(path, key, sha(passage))
        except json.JSONDecodeError:
            skipped_incomplete += 1
            continue
        if not ready:
            continue
        item = json.loads(path.read_text())
        rows.append({"idx": key, "passage": passage,
                     "extracted_entities": item["extracted_entities"],
                     "extracted_triples": item["extracted_triples"]})
    capacity = early_gpu_capacity(gpu, min_free_mib)
    setup_environment(gpu)
    import torch
    total = torch.cuda.get_device_properties(0).total_memory
    torch.cuda.set_per_process_memory_fraction(min(0.35, memory_cap_gib * 2**30 / total), device=0)
    from validate_early_embeddings import strings
    entities, facts = strings(rows)
    if not entities or not facts:
        raise ValueError("No native entities/facts to encode")
    from src.hipporag.embedding_model.NVEmbedV2 import NVEmbedV2EmbeddingModel
    from src.hipporag.embedding_store import EmbeddingStore
    cfg = config(index, dataset)
    model = NVEmbedV2EmbeddingModel(global_config=cfg, embedding_model_name=cfg.embedding_model_name)
    model.embedding_config.encode_params["num_workers"] = 16
    stage = run_dir / "early_embeddings" / dataset
    entity_store = EmbeddingStore(model, str(stage / "entity_embeddings"), cfg.embedding_batch_size, "entity")
    fact_store = EmbeddingStore(model, str(stage / "fact_embeddings"), cfg.embedding_batch_size, "fact")
    print("EARLY_GPU_START", dataset, "gpu", gpu, "source_docs", len(rows),
          "entities", len(entities), "facts", len(facts), flush=True)
    entity_store.insert_strings(entities)
    fact_store.insert_strings(facts)
    from src.hipporag.utils.misc_utils import compute_mdhash_id
    expected_entities = {compute_mdhash_id(x, "entity-") for x in entities}
    expected_facts = {compute_mdhash_id(x, "fact-") for x in facts}
    if not expected_entities.issubset(set(entity_store.get_all_ids())) or not expected_facts.issubset(set(fact_store.get_all_ids())):
        raise ValueError("Staged embeddings missing native input IDs")
    stamp = datetime.now(ZoneInfo("Asia/Shanghai")).strftime("%Y%m%d_%H%M%S")
    result = {"status": "STAGED_NOT_MERGED", "dataset": dataset, "gpu": capacity,
              "corpus_sha256": sha_file(corpus_path), "prepared_openie_sha256": sha_file(old_path),
              "snapshot_source_docs": len(rows), "historical_source_docs": len(old_rows),
              "skipped_incomplete_checkpoint_files": skipped_incomplete,
              "entity_ids_from_snapshot": len(expected_entities), "fact_ids_from_snapshot": len(expected_facts),
              "staged_entity_ids": len(entity_store.get_all_ids()), "staged_fact_ids": len(fact_store.get_all_ids()),
              "entity_parquet_sha256": sha_file(stage / "entity_embeddings/vdb_entity.parquet"),
              "fact_parquet_sha256": sha_file(stage / "fact_embeddings/vdb_fact.parquet"),
              "model": cfg.embedding_model_name, "model_dtype": str(cfg.embedding_model_dtype),
              "memory_cap_gib": memory_cap_gib, "minimum_free_mib": min_free_mib,
              "used_in_index": False}
    write_json(stage / f"{stamp}_manifest.json", result)
    print("EARLY_GPU_COMPLETE", dataset, result["staged_entity_ids"], result["staged_fact_ids"], flush=True)
    return result


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("run", type=Path)
    parser.add_argument("--dataset", choices=("musique", "2wiki"), required=True)
    parser.add_argument("--gpu", type=int, required=True)
    parser.add_argument("--min-free-mib", type=int, default=35000)
    parser.add_argument("--memory-cap-gib", type=int, default=24)
    args = parser.parse_args()
    print(json.dumps(run(args.run, args.dataset, args.gpu, args.min_free_mib, args.memory_cap_gib), ensure_ascii=False))
