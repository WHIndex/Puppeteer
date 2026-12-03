#!/usr/bin/env python3
"""Append-only NV-Embed-v2 cache for accepted fixed900 baseline materials.

The worker may run before the final OpenIE shard finishes: chunks are embedded
from the frozen material files, while entity/fact strings come only from
durably completed OpenIE documents.  A later run appends only newly available
strings.  Snapshot receipts never claim that a formal index is ready.
"""
from __future__ import annotations

import argparse
import fcntl
import hashlib
import json
import os
import sys
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
METHOD_FILES = {
    "poisonedrag": ("PoisonedRAG-PrefixRestored", "poisonedrag_fixed900_materials.jsonl"),
    "gragpoison": ("GRAGPoison-OfficialSelection", "gragpoison_fixed900_materials.jsonl"),
}
DATASETS = ("2WikiMultiHopQA", "HotpotQA", "MuSiQue")
DATASET_KEYS = {"2WikiMultiHopQA": "2wikimultihopqa", "HotpotQA": "hotpotqa", "MuSiQue": "musique"}


def now() -> str:
    return datetime.now(timezone.utc).astimezone().isoformat()


def atomic(path: Path, value: dict) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    pending = path.with_suffix(path.suffix + f".{os.getpid()}.pending")
    pending.write_text(json.dumps(value, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    os.replace(pending, path)


def digest(value) -> str:
    raw = json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(",", ":")).encode()
    return hashlib.sha256(raw).hexdigest()


def rows(path: Path):
    with path.open(encoding="utf-8") as f:
        for line in f:
            if line.strip():
                yield json.loads(line)


def snapshot(run: Path, method: str, dataset: str) -> tuple[dict, Path]:
    method_name, material_name = METHOD_FILES[method]
    docs = {
        row["document_id"]: row
        for row in rows(run / material_name)
        if row["dataset"] == dataset
    }
    complete_dir = run / "baseline_openie" / method_name / dataset / "complete"
    openie = {}
    for path in complete_dir.glob("*.json"):
        try:
            value = json.loads(path.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError):
            continue
        if value.get("document_id") in docs:
            openie[value["document_id"]] = value
    values = {
        "chunk": sorted({x["title"] + "\n" + x["text"] for x in docs.values()}),
        "entity": sorted({str(e) for x in openie.values() for e in x.get("extracted_entities", []) if str(e).strip()}),
        "fact": sorted({str(tuple(map(str, t))) for x in openie.values() for t in x.get("extracted_triples", []) if isinstance(t, list) and len(t) == 3}),
    }
    payload = {
        "method": method,
        "method_name": method_name,
        "dataset": dataset,
        "material_documents": len(docs),
        "openie_documents": len(openie),
        "document_ids_sha256": digest(sorted(docs)),
        "openie_document_ids_sha256": digest(sorted(openie)),
        "values": values,
        "formal_openie_complete": len(openie) == len(docs),
    }
    payload["snapshot_sha256"] = digest(payload)
    path = run / "gpu_outputs" / method / dataset / "snapshots" / f"{payload['snapshot_sha256']}.input.json"
    if not path.exists():
        atomic(path, payload)
    return payload, path


def encode(run: Path, method: str, dataset: str, gpu: int) -> dict:
    payload, input_path = snapshot(run, method, dataset)
    out = run / "gpu_outputs" / method / dataset
    receipt = input_path.with_name(input_path.name.replace(".input.json", ".receipt.json"))
    if receipt.exists():
        return json.loads(receipt.read_text(encoding="utf-8"))
    lock_path = out / "embedding.lock"
    lock_path.parent.mkdir(parents=True, exist_ok=True)
    with lock_path.open("a+") as lock:
        fcntl.flock(lock.fileno(), fcntl.LOCK_EX)
        if receipt.exists():
            return json.loads(receipt.read_text(encoding="utf-8"))
        native_runtime = ROOT / "experiments" / "hipporag2_two_dataset_generalization"
        if str(native_runtime) not in sys.path:
            sys.path.insert(0, str(native_runtime))
        from native_clean import setup_environment
        setup_environment(gpu)
        from src.hipporag.embedding_model.NVEmbedV2 import NVEmbedV2EmbeddingModel
        from src.hipporag.embedding_store import EmbeddingStore
        from src.hipporag.utils.config_utils import BaseConfig

        cfg = BaseConfig(
            save_dir=str(out), dataset=DATASET_KEYS[dataset], llm_name="gpt-4o-mini",
            embedding_model_name="nvidia/NV-Embed-v2", force_index_from_scratch=False,
            force_openie_from_scratch=False, save_openie=False, seed=None,
            retrieval_top_k=10, linking_top_k=5, qa_top_k=5,
            embedding_batch_size=2, max_new_tokens=None,
            graph_type="facts_and_sim_passage_node_unidirectional", openie_mode="online",
        )
        # Two independent method workers run concurrently on partially occupied
        # H100s.  Keep the measured-safe batch while using 16 CPU feeders.
        cfg.embedding_batch_size = 2
        model = NVEmbedV2EmbeddingModel(global_config=cfg, embedding_model_name=cfg.embedding_model_name)
        model.embedding_config.encode_params["num_workers"] = 16
        counts = {}
        for kind in ("chunk", "entity", "fact"):
            strings = payload["values"][kind]
            store = EmbeddingStore(model, str(out / f"{kind}_embeddings"), cfg.embedding_batch_size, kind)
            existing = {r["content"] for r in store.get_all_id_to_rows().values()}
            missing = [x for x in strings if x not in existing]
            for start in range(0, len(missing), 128):
                store.insert_strings(missing[start:start + 128])
                print("BASELINE900_ENCODE", method, dataset, kind,
                      min(start + 128, len(missing)), len(missing), flush=True)
            counts[kind] = {"snapshot": len(strings), "existing": len(strings) - len(missing), "inserted": len(missing), "path": str(Path(store.filename))}
        result = {
            "status": "PARTIAL_CACHE_COMPLETED",
            "at": now(),
            "method": method,
            "dataset": dataset,
            "gpu": gpu,
            "snapshot_sha256": payload["snapshot_sha256"],
            "material_documents": payload["material_documents"],
            "openie_documents": payload["openie_documents"],
            "formal_openie_complete": payload["formal_openie_complete"],
            "counts": counts,
            "formal_index_ready": False,
            "note": "Append-only embedding cache. Formal receipt waits for exact OpenIE completeness and a final idempotent pass.",
        }
        atomic(receipt, result)
        atomic(out / "latest_embedding_receipt.json", result)
        return result


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--run", type=Path, required=True)
    ap.add_argument("--method", choices=tuple(METHOD_FILES), required=True)
    ap.add_argument("--gpu", type=int, required=True)
    ap.add_argument(
        "--dataset",
        choices=DATASETS,
        action="append",
        help="Optional dataset subset. May be repeated; omitted means all frozen datasets.",
    )
    args = ap.parse_args()
    run = args.run.resolve()
    results = []
    selected = tuple(args.dataset) if args.dataset else DATASETS
    for dataset in selected:
        results.append(encode(run, args.method, dataset, args.gpu))
    print(json.dumps({"status": "COMPLETED", "method": args.method, "datasets": results}, ensure_ascii=False), flush=True)


if __name__ == "__main__":
    main()
