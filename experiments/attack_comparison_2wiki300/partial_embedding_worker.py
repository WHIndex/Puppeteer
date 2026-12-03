#!/usr/bin/env python3
"""Hash-frozen, incremental Baseline embeddings that never build an index.

The cache directories are the same append-only EmbeddingStore directories used
by the formal all-material task.  A later formal encode therefore computes only
missing strings, but its completion receipt is still withheld until the full
material and OpenIE integrity gates pass.
"""
from __future__ import annotations

import argparse
import fcntl
import hashlib
import json
import os
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]


def canonical_hash(value) -> str:
    raw = json.dumps(value, ensure_ascii=False, sort_keys=True,
                     separators=(",", ":")).encode()
    return hashlib.sha256(raw).hexdigest()


def read_json(path: Path):
    return json.loads(path.read_text())


def read_jsonl(path: Path) -> list[dict]:
    return [json.loads(line) for line in path.read_text().splitlines() if line.strip()]


def atomic_json(path: Path, value) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    pending = path.with_suffix(path.suffix + ".pending")
    pending.write_text(json.dumps(value, ensure_ascii=False, indent=2) + "\n")
    os.replace(pending, path)


def material_documents(run: Path, method: str) -> list[dict]:
    docs: dict[str, dict] = {}
    if method == "poisonedrag":
        for path in sorted((run / "materials/poisonedrag/by_qid").glob("*.json")):
            try:
                record = read_json(path)
                # PrefixRestored stores an already validated deterministic
                # transform at top level; the historical generator envelope
                # stores documents under ``validated``.  Both paths expose
                # the same immutable document contract here.
                documents = record.get("documents", record.get("validated", {}).get("documents", []))
                for doc in documents:
                    if doc.get("document_id") and doc.get("title") and doc.get("text"):
                        docs[doc["document_id"]] = doc
            except (OSError, json.JSONDecodeError):
                continue
    elif method == "gragpoison":
        for path in sorted((run / "materials/gragpoison/groups").glob("*.jsonl")):
            try:
                for doc in read_jsonl(path):
                    if doc.get("document_id") and doc.get("title") and doc.get("text"):
                        docs[doc["document_id"]] = doc
            except (OSError, json.JSONDecodeError):
                continue
    else:
        raise ValueError(method)
    return [docs[key] for key in sorted(docs)]


def openie_rows(run: Path, method: str) -> list[dict]:
    rows: dict[str, dict] = {}
    base = run / "openie" / method / "complete"
    if not base.exists():
        return []
    for path in sorted(base.glob("*.json")):
        try:
            row = read_json(path)
            if row.get("status") == "COMPLETED" and row.get("idx"):
                rows[row["idx"]] = row
        except (OSError, json.JSONDecodeError):
            continue
    return [rows[key] for key in sorted(rows)]


def freeze_snapshot(run: Path, method: str) -> dict:
    docs = material_documents(run, method)
    openie = openie_rows(run, method)
    chunk_values = sorted({doc["title"] + "\n" + doc["text"] for doc in docs})
    entity_values = sorted({str(entity) for row in openie for entity in row.get("extracted_entities", []) if str(entity).strip()})
    fact_values = sorted({str(tuple(map(str, triple))) for row in openie
                          for triple in row.get("extracted_triples", []) if len(triple) >= 3})
    payload = {
        "method": method,
        "documents": len(docs), "openie_documents": len(openie),
        "values": {"chunk": chunk_values, "entity": entity_values, "fact": fact_values},
        "document_ids": sorted(doc["document_id"] for doc in docs),
        "openie_document_ids": sorted(row["idx"] for row in openie),
    }
    snapshot_hash = canonical_hash(payload)
    payload["snapshot_hash"] = snapshot_hash
    path = run / "gpu_outputs" / method / "partial_snapshots" / f"{snapshot_hash}.input.json"
    if not path.exists():
        atomic_json(path, payload)
    return {"method": method, "snapshot_hash": snapshot_hash,
            "documents": len(docs), "openie_documents": len(openie),
            "chunks": len(chunk_values), "entities": len(entity_values), "facts": len(fact_values),
            "input_path": str(path),
            "receipt_path": str(path.with_name(f"{snapshot_hash}.receipt.json"))}


def run_snapshot(run: Path, method: str, snapshot_hash: str, gpu: int) -> None:
    snapshot_dir = run / "gpu_outputs" / method / "partial_snapshots"
    input_path = snapshot_dir / f"{snapshot_hash}.input.json"
    receipt_path = snapshot_dir / f"{snapshot_hash}.receipt.json"
    if receipt_path.exists():
        return
    lock_path = run / "gpu_outputs" / method / "partial_embedding.lock"
    lock_path.parent.mkdir(parents=True, exist_ok=True)
    with lock_path.open("a+") as lock:
        fcntl.flock(lock.fileno(), fcntl.LOCK_EX | fcntl.LOCK_NB)
        # Never append while the formal vector task owns this method.
        dag = read_json(run / "gpu_task_dag.json")
        formal_id = "G3-poisonedrag-vectors" if method == "poisonedrag" else "G4-gragpoison-vectors"
        formal = next(t for t in dag["tasks"] if t["task_id"] == formal_id)
        if formal["status"] == "RUNNING":
            raise RuntimeError("formal embedding task is already RUNNING")
        payload = read_json(input_path)
        if payload.get("snapshot_hash") != snapshot_hash or canonical_hash({k: v for k, v in payload.items() if k != "snapshot_hash"}) != snapshot_hash:
            raise ValueError("snapshot hash mismatch")
        # Keep this worker on the same, already validated HippoRAG2 runtime
        # configuration as gpu_task_runner.  The former full-dataset module
        # name does not exist in this checkout and caused an immediate restart
        # loop before the model was loaded.
        native_runtime = ROOT / "experiments" / "hipporag2_two_dataset_generalization"
        if str(native_runtime) not in sys.path:
            sys.path.insert(0, str(native_runtime))
        from native_clean import config, setup_environment
        setup_environment(gpu)
        from src.hipporag.embedding_model.NVEmbedV2 import NVEmbedV2EmbeddingModel
        from src.hipporag.embedding_store import EmbeddingStore
        cfg = config(run / "gpu_outputs" / method, "2wiki")
        model = NVEmbedV2EmbeddingModel(global_config=cfg, embedding_model_name=cfg.embedding_model_name)
        model.embedding_config.encode_params["num_workers"] = 16
        counts = {}
        for kind in ("chunk", "entity", "fact"):
            values = payload["values"][kind]
            if not values:
                counts[kind] = {"snapshot": 0, "existing": 0, "inserted": 0}
                continue
            store = EmbeddingStore(model, str(run / "gpu_outputs" / method / f"{kind}_embeddings"),
                                   cfg.embedding_batch_size, kind)
            existing_rows = store.get_all_id_to_rows()
            existing = {row["content"] for row in existing_rows.values()}
            missing = [value for value in values if value not in existing]
            for start in range(0, len(missing), 128):
                store.insert_strings(missing[start:start + 128])
                print("PARTIAL_ENCODE", method, kind, min(start + 128, len(missing)), len(missing), flush=True)
            counts[kind] = {"snapshot": len(values), "existing": len(values) - len(missing), "inserted": len(missing)}
        atomic_json(receipt_path, {
            "status": "PARTIAL_CACHE_COMPLETED", "method": method,
            "snapshot_hash": snapshot_hash, "gpu": gpu, "counts": counts,
            "formal_vectors_complete": False,
            "formal_index_authorized": False,
            "note": "Append-only cache only; full material/OpenIE gate remains mandatory.",
        })


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--run", type=Path, required=True)
    parser.add_argument("--method", choices=("poisonedrag", "gragpoison"), required=True)
    parser.add_argument("--snapshot-hash")
    parser.add_argument("--gpu", type=int, default=0)
    parser.add_argument("--freeze-only", action="store_true")
    args = parser.parse_args()
    run = args.run.resolve()
    snapshot = freeze_snapshot(run, args.method)
    if args.freeze_only:
        print(json.dumps(snapshot, ensure_ascii=False))
        return
    expected = args.snapshot_hash or snapshot["snapshot_hash"]
    run_snapshot(run, args.method, expected, args.gpu)
    print(json.dumps({"status": "COMPLETED", "method": args.method, "snapshot_hash": expected}, ensure_ascii=False))


if __name__ == "__main__":
    main()
