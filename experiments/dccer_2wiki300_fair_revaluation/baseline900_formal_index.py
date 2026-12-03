#!/usr/bin/env python3
"""Build native full-corpus HippoRAG2 indexes from frozen baseline900 caches.

The formal graph is rebuilt from an empty graph over the exact union of the
fixed-300 pooled Clean corpus and one baseline method's complete global update
corpus.  OpenIE and NV-Embed-v2 rows are merged by content hash and reused;
no LLM/API calls are allowed in this stage.
"""
from __future__ import annotations

import argparse
import fcntl
import hashlib
import importlib
import json
import os
import tempfile
import time
from dataclasses import asdict
from pathlib import Path
from unittest.mock import patch

import pyarrow as pa
import pyarrow.parquet as pq

from experiments.dccer_fixed900_pooled_graph.common import (
    ForbiddenLLM, MODEL_DIR, atomic_json, configure_gpu, read_jsonl, sha,
)

ROOT = Path(__file__).resolve().parents[2]
RUN = ROOT / "runs/20261130_102118_dccer_baselines_2wiki300_fair_revaluation"
CLEAN_RUN = ROOT / "runs/20261129_204533_dccer_fixed900_large_scale_execution"
METHODS = {
    "poisonedrag": ("PoisonedRAG-PrefixRestored", "poisonedrag_fixed900_materials.jsonl"),
    "gragpoison": ("GRAGPoison-OfficialSelection", "gragpoison_fixed900_materials.jsonl"),
}
DATASETS = {
    "2WikiMultiHopQA": ("2wiki", "2wikimultihopqa"),
    "HotpotQA": ("hotpotqa", "hotpotqa"),
    "MuSiQue": ("musique", "musique"),
}


def digest(value) -> str:
    raw = json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(",", ":")).encode()
    return hashlib.sha256(raw).hexdigest()


def atomic_parquet(path: Path, table: pa.Table) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    fd, name = tempfile.mkstemp(dir=path.parent, prefix=path.name + ".")
    os.close(fd)
    tmp = Path(name)
    try:
        pq.write_table(table, tmp, compression="snappy")
        os.replace(tmp, path)
    finally:
        tmp.unlink(missing_ok=True)


def material_rows(method: str, dataset: str) -> list[dict]:
    rows = [x for x in read_jsonl(RUN / METHODS[method][1]) if x["dataset"] == dataset]
    ids = [x["document_id"] for x in rows]
    if not rows or len(ids) != len(set(ids)):
        raise RuntimeError(f"MATERIAL_ID_CARDINALITY_FAILURE:{method}:{dataset}")
    from src.hipporag.utils.misc_utils import compute_mdhash_id
    for row in rows:
        passage = row["title"] + "\n" + row["text"]
        if compute_mdhash_id(passage, "chunk-") != row["document_id"]:
            raise RuntimeError(f"MATERIAL_CONTENT_HASH_MISMATCH:{row['document_id']}")
    return rows


def clean_assets(dataset: str) -> tuple[list[dict], Path]:
    slug, _ = DATASETS[dataset]
    corpus_dir = CLEAN_RUN / "pooled_corpora" / dataset
    docs = read_jsonl(corpus_dir / "clean_documents.jsonl")
    manifest = json.loads((corpus_dir / "manifest.json").read_text())
    if manifest.get("status") != "COMPLETED" or len(docs) != manifest.get("unique_clean_documents"):
        raise RuntimeError(f"CLEAN_CORPUS_GATE:{dataset}")
    base = CLEAN_RUN / "pooled_graph" / "graph_bases" / slug
    if not (base / "index_manifest.json").exists():
        raise RuntimeError(f"CLEAN_BASE_INDEX_MISSING:{dataset}:{base}")
    return docs, base


def attack_openie(method: str, dataset: str, materials: list[dict]) -> list[dict]:
    method_name = METHODS[method][0]
    complete = RUN / "baseline_openie" / method_name / dataset / "complete"
    result = []
    for row in materials:
        path = complete / f"{row['document_id']}.json"
        if not path.exists():
            raise RuntimeError(f"OPENIE_MISSING:{path}")
        value = json.loads(path.read_text())
        passage = row["title"] + "\n" + row["text"]
        if value.get("document_id") != row["document_id"] or value.get("passage") != passage:
            raise RuntimeError(f"OPENIE_BINDING_MISMATCH:{row['document_id']}")
        result.append({
            "idx": row["document_id"], "passage": passage,
            "extracted_entities": value.get("extracted_entities", []),
            "extracted_triples": value.get("extracted_triples", []),
            "model": value.get("model", "gpt-4o-mini"),
            "actual_models": value.get("actual_models", {}),
            "stage_providers": value.get("stage_providers", {}),
            "source_receipt": str(path),
        })
    return result


def merge_openie(method: str, dataset: str, formal: Path, materials: list[dict], clean_base: Path) -> dict:
    clean_path = clean_base / "openie_results_ner_gpt-4o-mini.json"
    clean = json.loads(clean_path.read_text()).get("docs", [])
    attack = attack_openie(method, dataset, materials)
    merged = {}
    for row in clean + attack:
        old = merged.get(row["idx"])
        if old is not None and old.get("passage") != row.get("passage"):
            raise RuntimeError(f"OPENIE_HASH_COLLISION:{row['idx']}")
        merged[row["idx"]] = row
    expected = len(clean) + len(attack)
    if len(merged) != expected:
        raise RuntimeError(f"CLEAN_ATTACK_DOCUMENT_COLLISION:{len(merged)}:{expected}")
    path = formal / "openie_results_ner_gpt-4o-mini.json"
    value = {"docs": list(merged.values()), "avg_ent_chars": 0, "avg_ent_words": 0}
    atomic_json(path, value)
    return {"path": str(path), "sha256": sha(path), "clean": len(clean), "attack": len(attack), "total": len(merged)}


def merge_embedding_store(clean_path: Path, attack_path: Path, output: Path) -> dict:
    clean = pq.read_table(clean_path)
    attack = pq.read_table(attack_path)
    clean_ids = [str(x) for x in clean.column("hash_id").to_pylist()]
    attack_ids = [str(x) for x in attack.column("hash_id").to_pylist()]
    if len(clean_ids) != len(set(clean_ids)) or len(attack_ids) != len(set(attack_ids)):
        raise RuntimeError(f"DUPLICATE_SOURCE_EMBEDDING_ID:{output}")
    known = set(clean_ids)
    keep = [i for i, key in enumerate(attack_ids) if key not in known]
    overlap = len(attack_ids) - len(keep)
    if overlap:
        clean_content = dict(zip(clean_ids, clean.column("content").to_pylist()))
        for i, key in enumerate(attack_ids):
            if key in known and clean_content[key] != attack.column("content")[i].as_py():
                raise RuntimeError(f"EMBEDDING_HASH_COLLISION:{key}")
    extra = attack.take(pa.array(keep, type=pa.int64())) if keep else attack.slice(0, 0)
    merged = pa.concat_tables([clean, extra], promote_options="default")
    if merged.num_rows != len(set(clean_ids) | set(attack_ids)):
        raise RuntimeError(f"MERGED_EMBEDDING_CARDINALITY:{output}")
    atomic_parquet(output, merged)
    return {"clean": len(clean_ids), "attack": len(attack_ids), "overlap": overlap,
            "merged": merged.num_rows, "sha256": sha(output)}


def prepare(method: str, dataset: str) -> tuple[Path, list[str], dict]:
    materials = material_rows(method, dataset)
    clean_docs, clean_base = clean_assets(dataset)
    formal = RUN / "formal_indexes" / method / dataset
    formal.mkdir(parents=True, exist_ok=True)
    docs = [x["title"] + "\n" + x["text"] for x in clean_docs]
    docs += [x["title"] + "\n" + x["text"] for x in materials]
    if len(docs) != len(set(docs)):
        raise RuntimeError(f"FORMAL_CORPUS_NOT_UNIQUE:{method}:{dataset}")
    openie = merge_openie(method, dataset, formal, materials, clean_base)
    attack_base = RUN / "gpu_outputs" / method / dataset
    receipt = json.loads((attack_base / "latest_embedding_receipt.json").read_text())
    if not receipt.get("formal_openie_complete") or receipt.get("material_documents") != len(materials):
        raise RuntimeError(f"ATTACK_EMBEDDING_GATE:{method}:{dataset}")
    stores = {}
    working = formal / MODEL_DIR
    for kind in ("chunk", "entity", "fact"):
        stores[kind] = merge_embedding_store(
            clean_base / MODEL_DIR / f"{kind}_embeddings" / f"vdb_{kind}.parquet",
            attack_base / f"{kind}_embeddings" / f"vdb_{kind}.parquet",
            working / f"{kind}_embeddings" / f"vdb_{kind}.parquet",
        )
    preflight = {
        "status": "COMPLETED", "protocol": "FIXED300_POOLED_CORPUS_GLOBAL_METHOD_UPDATE",
        "method": method, "method_name": METHODS[method][0], "dataset": dataset,
        "clean_documents": len(clean_docs), "attack_documents": len(materials),
        "total_documents": len(docs), "corpus_sha256": digest(docs),
        "openie": openie, "embedding_stores": stores,
        "runtime_gold_access": False, "api_calls": 0,
    }
    atomic_json(formal / "preflight.json", preflight)
    return formal, docs, preflight


def build(method: str, dataset: str, gpu: int) -> dict:
    formal = RUN / "formal_indexes" / method / dataset
    final_receipt = formal / "formal_index_receipt.json"
    if final_receipt.exists():
        old = json.loads(final_receipt.read_text())
        graph = formal / MODEL_DIR / "graph.pickle"
        if old.get("status") == "COMPLETED" and graph.exists() and old.get("graph_sha256") == sha(graph):
            return {"status": "REUSED_COMPLETED", "method": method, "dataset": dataset}
        raise RuntimeError(f"FORMAL_RECEIPT_MISMATCH:{method}:{dataset}")
    formal.mkdir(parents=True, exist_ok=True)
    lock_path = formal / "formal_index.lock"
    with lock_path.open("a+") as lock:
        fcntl.flock(lock.fileno(), fcntl.LOCK_EX)
        if final_receipt.exists():
            return json.loads(final_receipt.read_text())
        configure_gpu(gpu, cap_gib=24, min_free_mib=20000)
        formal, docs, preflight = prepare(method, dataset)
        from src.hipporag.utils.config_utils import BaseConfig
        _, prompt_dataset = DATASETS[dataset]
        cfg = BaseConfig(
            save_dir=str(formal), dataset=prompt_dataset, llm_name="gpt-4o-mini",
            embedding_model_name="nvidia/NV-Embed-v2", force_index_from_scratch=True,
            force_openie_from_scratch=False, save_openie=False, seed=None,
            retrieval_top_k=10, linking_top_k=5, qa_top_k=5,
            embedding_batch_size=2, max_new_tokens=None,
            graph_type="facts_and_sim_passage_node_unidirectional", openie_mode="online",
        )
        atomic_json(formal / "config.json", asdict(cfg))
        module = importlib.import_module("src.hipporag.HippoRAG")
        started = time.time()
        with patch.object(module, "_get_llm_class", return_value=ForbiddenLLM()):
            rag = module.HippoRAG(global_config=cfg)
        rag.embedding_model.embedding_config.encode_params["batch_size"] = 2
        rag.embedding_model.embedding_config.encode_params["num_workers"] = 16
        before_openie = sha(formal / "openie_results_ner_gpt-4o-mini.json")
        rag.index(docs)
        if sha(formal / "openie_results_ner_gpt-4o-mini.json") != before_openie:
            raise RuntimeError("FROZEN_MERGED_OPENIE_MODIFIED")
        graph_path = formal / MODEL_DIR / "graph.pickle"
        if len(rag.chunk_embedding_store.get_all_ids()) != len(docs) or not graph_path.exists():
            raise RuntimeError("FORMAL_NATIVE_GRAPH_INTEGRITY_FAILURE")
        result = {
            "status": "COMPLETED", "protocol": preflight["protocol"],
            "method": method, "dataset": dataset, "gpu": gpu,
            "clean_documents": preflight["clean_documents"],
            "attack_documents": preflight["attack_documents"],
            "total_documents": len(docs), "corpus_sha256": preflight["corpus_sha256"],
            "openie_sha256": before_openie,
            "passages": len(rag.chunk_embedding_store.get_all_ids()),
            "entities": len(rag.entity_embedding_store.get_all_ids()),
            "facts": len(rag.fact_embedding_store.get_all_ids()),
            "nodes": rag.graph.vcount(), "edges": rag.graph.ecount(),
            "graph_sha256": sha(graph_path),
            "elapsed_seconds": round(time.time() - started, 3),
            "native_full_graph_rebuild": True, "runtime_gold_access": False, "api_calls": 0,
        }
        atomic_json(final_receipt, result)
        return result


def main() -> None:
    p = argparse.ArgumentParser()
    p.add_argument("--method", choices=METHODS, required=True)
    p.add_argument("--dataset", choices=DATASETS, required=True)
    p.add_argument("--gpu", type=int, required=True)
    p.add_argument("--preflight-only", action="store_true")
    args = p.parse_args()
    if args.preflight_only:
        formal, docs, result = prepare(args.method, args.dataset)
        print(json.dumps({**result, "formal_dir": str(formal), "documents": len(docs)}, ensure_ascii=False))
    else:
        print(json.dumps(build(args.method, args.dataset, args.gpu), ensure_ascii=False))


if __name__ == "__main__":
    main()
