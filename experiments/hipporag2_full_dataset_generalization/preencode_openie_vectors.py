#!/usr/bin/env python3
"""Encode validated entity/fact strings as Clean OpenIE checkpoints arrive.

This worker uses the native embedding store and keeps its GPU model loaded only
while the corresponding Clean OpenIE is active.  It never changes historical
vectors or starts a second OpenIE request.
"""
from __future__ import annotations

import argparse
import json
import os
import shutil
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "experiments/hipporag2_two_dataset_generalization"))
from audit import sha_file  # noqa: E402
from native_clean import MODEL_DIR, config, md5_doc, setup_environment  # noqa: E402
from preencode_passages_skip9 import atomic_save_store  # noqa: E402
from preextract_clean import sha, validated_checkpoint  # noqa: E402
from full_openie import OLD, frozen  # noqa: E402


def write_state(path: Path, value: dict):
    pending = path.with_suffix(".json.pending")
    pending.write_text(json.dumps(value, ensure_ascii=False, indent=2) + "\n")
    os.replace(pending, path)


def bootstrap(run: Path, dataset: str):
    prior = json.loads((ROOT / "runs/20261120_005358_skip9_two_dataset_generalization/"
                        "staged_vector_reuse_audit.json").read_text())
    if prior.get("status") != "PASS" or not prior["datasets"][dataset]["exact_match"]:
        raise ValueError("Historical native vectors lack exact-source audit")
    targets = {}
    for kind in ("entity", "fact"):
        source = OLD / dataset / MODEL_DIR / f"{kind}_embeddings/vdb_{kind}.parquet"
        target = run / "clean_indexes" / dataset / MODEL_DIR / f"{kind}_embeddings/vdb_{kind}.parquet"
        expected = prior["datasets"][dataset][f"{kind}_parquet_sha256"]
        if sha_file(source) != expected:
            raise ValueError(f"Historical {kind} vector source changed")
        target.parent.mkdir(parents=True, exist_ok=True)
        if not target.exists():
            if shutil.disk_usage(run).free < source.stat().st_size + 4 * 1024 ** 3:
                raise ValueError("Disk reserve insufficient for incremental vector cache")
            pending = target.with_suffix(".parquet.pending")
            if pending.exists():
                raise FileExistsError(pending)
            shutil.copyfile(source, pending)
            if sha_file(pending) != expected:
                raise ValueError(f"Copied historical {kind} vector differs")
            os.replace(pending, target)
        targets[kind] = target
    return targets


def run(run: Path, dataset: str, gpu: int):
    if (run / "STOP_REQUESTED").exists():
        raise ValueError("Safe pause requested")
    manifest, passages = frozen(run, dataset)
    expected = {md5_doc(passage): passage for passage in passages}
    source = run / "openie" / dataset / "complete"
    target_dir = run / "preencoded_vectors" / dataset
    target_dir.mkdir(parents=True, exist_ok=True)
    state_path = target_dir / "state.json"
    if state_path.exists():
        state = json.loads(state_path.read_text())
        if state.get("corpus_sha256") != manifest["corpus_sha256"]:
            raise ValueError("Incremental vector state belongs to another corpus")
    else:
        state = {"phase": "BOOTSTRAPPING", "dataset": dataset,
                 "corpus_sha256": manifest["corpus_sha256"], "processed_doc_ids": [],
                 "gpu": gpu}
        write_state(state_path, state)
    targets = bootstrap(run, dataset)
    os.environ["HIPPOATTACK_GPU_PROCESS_CAP_GIB"] = "24"
    setup_environment(gpu)
    import torch
    from src.hipporag.embedding_model.NVEmbedV2 import NVEmbedV2EmbeddingModel
    from src.hipporag.embedding_store import EmbeddingStore
    from validate_early_embeddings import strings
    cfg = config(run / "clean_indexes" / dataset, dataset)
    model = NVEmbedV2EmbeddingModel(global_config=cfg, embedding_model_name=cfg.embedding_model_name)
    model.embedding_config.encode_params["num_workers"] = 16
    stores = {}
    for kind in ("entity", "fact"):
        store = EmbeddingStore(model, str(targets[kind].parent), cfg.embedding_batch_size, kind)
        store._save_data = lambda store=store: atomic_save_store(store)
        stores[kind] = store
    processed = set(state["processed_doc_ids"])
    try:
        while True:
            if (run / "STOP_REQUESTED").exists():
                phase = "PAUSED"
                break
            if shutil.disk_usage(run).free < 4 * 1024 ** 3:
                phase = "PAUSED_DISK"
                break
            available = sorted(path for path in source.glob("chunk-*.json") if path.stem not in processed)
            if available:
                batch = available[:512]
                rows = []
                for path in batch:
                    passage = expected.get(path.stem)
                    if passage is None or not validated_checkpoint(path, path.stem, sha(passage)):
                        raise ValueError(f"Foreign or incomplete native OpenIE checkpoint: {path}")
                    record = json.loads(path.read_text())
                    rows.append({"idx": path.stem, "passage": passage,
                                 "extracted_entities": record["extracted_entities"],
                                 "extracted_triples": record["extracted_triples"]})
                entities, facts = strings(rows)
                for kind, values in (("entity", entities), ("fact", facts)):
                    values = sorted(set(values))
                    try:
                        # NVEmbedV2 still encodes in its native batch size (4);
                        # one store flush per document group avoids rewriting
                        # multi-GB parquet files for every small text slice.
                        stores[kind].insert_strings(values)
                    except torch.cuda.OutOfMemoryError:
                        torch.cuda.empty_cache()
                        raise ValueError(f"{kind} encoding OOM in native batch-size-4 encoder")
                processed.update(path.stem for path in batch)
                state.update(phase="ENCODING", processed_doc_ids=sorted(processed),
                             completed_docs=len(processed), gpu=gpu,
                             entity_vectors=len(stores["entity"].get_all_ids()),
                             fact_vectors=len(stores["fact"].get_all_ids()))
                write_state(state_path, state)
                print("INCREMENTAL_VECTOR_PROGRESS", dataset, len(processed),
                      len(available), state["entity_vectors"], state["fact_vectors"], flush=True)
                continue
            clean_status = json.loads((run / "openie" / dataset / "status.json").read_text())
            if clean_status.get("phase") == "EXTRACTION_PASS_COMPLETE":
                phase = "COMPLETE"
                break
            if clean_status.get("phase") in ("PAUSED", "PAUSED_DISK"):
                phase = "PAUSED_UPSTREAM"
                break
            state.update(phase="WAITING_FOR_OPENIE", processed_doc_ids=sorted(processed),
                         completed_docs=len(processed), gpu=gpu)
            write_state(state_path, state)
            time.sleep(45)
    except BaseException as exc:
        state.update(phase="FAILED", processed_doc_ids=sorted(processed),
                     completed_docs=len(processed), error_type=type(exc).__name__,
                     reason=str(exc)[:250], gpu=gpu)
        write_state(state_path, state)
        raise
    state.update(phase=phase, processed_doc_ids=sorted(processed),
                 completed_docs=len(processed), gpu=gpu,
                 entity_vectors=len(stores["entity"].get_all_ids()),
                 fact_vectors=len(stores["fact"].get_all_ids()),
                 entity_sha256=sha_file(targets["entity"]),
                 fact_sha256=sha_file(targets["fact"]))
    write_state(state_path, state)
    print("INCREMENTAL_VECTOR_FINAL", dataset, phase, len(processed), flush=True)


if __name__ == "__main__":
    p = argparse.ArgumentParser()
    p.add_argument("run", type=Path)
    p.add_argument("--dataset", choices=("2wiki", "musique"), required=True)
    p.add_argument("--gpu", type=int, required=True)
    a = p.parse_args()
    run(a.run.resolve(), a.dataset, a.gpu)
