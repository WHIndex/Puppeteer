#!/usr/bin/env python3
"""Exact pooled-corpus Dense exposure for fixed-900's 2Wiki 300 slice.

The Clean universe is exactly the 2,016 unique documents pooled from the
frozen 300 questions' original contexts.  Every attack view adds at most the
current QID's one tier document; no cross-QID material is indexed.
"""
from __future__ import annotations

import argparse
import gc
import hashlib
import json
import os
import sqlite3
import sys
import tempfile
import time
from collections import Counter
from pathlib import Path

import numpy as np

from .run import (DATASET, DIM, EXPECTED_MODEL, EXPECTED_REVISION,
                  EXPECTED_TIER_SHA, ROOT, TIERS, TIER_MANIFEST, atomic_csv,
                  atomic_json, boolish, connect, doc_id, event, gpu_free_mib,
                  now, read_csv, save_segment, set_task, sha, text_sha,
                  wait_gpu)

MAIN_RUN = ROOT / "runs/20261129_204533_dccer_fixed900_large_scale_execution"
POOL_DIR = MAIN_RUN / "pooled_corpora/2WikiMultiHopQA"
POOL = POOL_DIR / "clean_documents.jsonl"
POOL_MANIFEST = POOL_DIR / "manifest.json"
POOL_SHA = "2fe91c67d337a69caaaa2fc635f0cc79826b14d11c0b683d8564ad2c48740914"
QID_MAP_SHA = "e6db28e77c4a47fe9195f1908de6ca655a89302087b9740cba6e6ab073d5efc5"
GLOBAL_CACHE = ROOT / "runs/20261127_165700_dccer_global_clean_index/global_index/gpt-4o-mini_nvidia_NV-Embed-v2/chunk_embeddings/vdb_chunk.parquet"
GLOBAL_CACHE_SHA = "f04f94279f1427ba546b1e4031ec56d460b8d9083913e1d606f3d4a79ce1aa38"


def pool_content(row: dict) -> str:
    return str(row["title"]) + "\n" + str(row["text"])


def read_jsonl(path: Path) -> list[dict]:
    return [json.loads(line) for line in path.open(encoding="utf-8") if line.strip()]


def prepare(out: Path) -> tuple[list[dict], list[dict], list[dict]]:
    out.mkdir(parents=True, exist_ok=True); db = connect(out); event(db, "preflight", "STARTED")
    if sha(TIER_MANIFEST) != EXPECTED_TIER_SHA:
        raise ValueError("fixed900 tier manifest hash mismatch")
    if sha(POOL) != POOL_SHA:
        raise ValueError("fixed300 pooled Clean corpus hash mismatch")
    pm = json.loads(POOL_MANIFEST.read_text())
    expected = {"status": "COMPLETED", "corpus_protocol": "FIXED300_POOLED_CORPUS",
                "dataset": DATASET, "fixed_qids": 300,
                "raw_context_document_instances": 3000, "unique_clean_documents": 2016,
                "contains_attack_documents": False, "clean_documents_sha256": POOL_SHA,
                "qid_map_sha256": QID_MAP_SHA, "runtime_gold_access": False}
    mismatch = {key: [pm.get(key), value] for key, value in expected.items() if pm.get(key) != value}
    if mismatch:
        raise ValueError(f"pooled corpus manifest mismatch: {mismatch}")
    pool = read_jsonl(POOL)
    if len(pool) != 2016 or len({row["doc_id"] for row in pool}) != 2016:
        raise ValueError("pooled Clean document count/ID uniqueness failure")
    if len({row["content_sha256"] for row in pool}) != 2016:
        raise ValueError("pooled Clean content deduplication failure")
    for row in pool:
        normalized_key = hashlib.sha256((str(row["title"]).strip() + "\0" + str(row["text"]).strip()).encode()).hexdigest()
        if normalized_key != row["content_sha256"]:
            raise ValueError(f"pooled content hash mismatch: {row['doc_id']}")

    fixed = [row for row in read_csv(TIER_MANIFEST) if row["dataset"] == DATASET]
    fixed.sort(key=lambda row: int(row["manifest_order"]))
    if len(fixed) != 300 or len({row["qid"] for row in fixed}) != 300:
        raise ValueError("frozen 2Wiki cohort is not 300 unique QIDs")
    if [int(row["manifest_order"]) for row in fixed] != list(range(300)):
        raise ValueError("frozen 2Wiki order mismatch")
    qmap = json.loads((POOL_DIR / "qid_clean_document_map.json").read_text())
    if set(qmap) != {row["qid"] for row in fixed}:
        raise ValueError("pooled QID map does not match fixed 300")

    queue = []
    for row in fixed:
        for tier, status_col, valid_col, material_col, required_status in TIERS:
            source_status = row[status_col]
            available = source_status == required_status and boolish(row[valid_col]) and bool(row[material_col].strip())
            material = row[material_col] if available else ""
            item = {"task_id": f"{row['qid']}:{tier}", "dataset": DATASET,
                    "qid": row["qid"], "manifest_order": int(row["manifest_order"]),
                    "question": row["question"], "tier": tier,
                    "source_status": source_status,
                    "status": "READY" if available else "NOT_AVAILABLE",
                    "material": material,
                    "material_sha256": text_sha(material) if available else "",
                    "document_id": doc_id(material) if available else ""}
            queue.append(item)
            set_task(db, item["task_id"], item["qid"], tier, item["material_sha256"], item["status"], source_status)
    atomic_csv(out / "input_instances.csv", queue)
    validation = {"status": "COMPLETED", "protocol": "FIXED300_POOLED_CORPUS",
                  "dataset": DATASET, "qids": 300, "instances": 1200,
                  "raw_context_document_instances": 3000,
                  "unique_clean_documents": 2016, "pooled_corpus_sha256": POOL_SHA,
                  "qid_map_sha256": QID_MAP_SHA,
                  "available_by_tier": dict(Counter(x["tier"] for x in queue if x["status"] == "READY")),
                  "overlay_policy": "ONE_CURRENT_QID_DOCUMENT_PER_RETRIEVAL_INSTANCE",
                  "graph_dense_clean_corpus_must_match": True,
                  "runtime_gold_access": False, "api_calls": 0, "reader_calls": 0}
    atomic_json(out / "preflight_validation.json", validation)
    event(db, "preflight", "COMPLETED", validation); db.close()
    return fixed, queue, pool


def reuse_clean_vectors(pool: list[dict]) -> tuple[dict[str, np.ndarray], dict]:
    """Reuse byte-exact text vectors only; this does not expand the corpus."""
    import pyarrow.parquet as pq
    wanted = {doc_id(pool_content(row)): row["doc_id"] for row in pool}
    found: dict[str, np.ndarray] = {}
    pf = pq.ParquetFile(GLOBAL_CACHE)
    for group in range(pf.metadata.num_row_groups):
        table = pf.read_row_group(group, columns=["hash_id", "embedding"])
        ids = table["hash_id"].to_pylist(); embeddings = table["embedding"].to_numpy(zero_copy_only=False)
        for chunk_id, vector in zip(ids, embeddings):
            source_id = wanted.get(str(chunk_id))
            if source_id is not None:
                found[source_id] = np.asarray(vector, dtype=np.float32)
    audit = {"status": "COMPLETED", "cache_role": "OPTIONAL_BYTE_EXACT_EMBEDDING_REUSE_ONLY",
             "cache_sha256": GLOBAL_CACHE_SHA, "pooled_documents": len(pool),
             "reused": len(found), "newly_encoded": len(pool) - len(found),
             "retrieval_corpus_documents": len(pool),
             "global_extra_documents_added": 0}
    return found, audit


def load_vectors(out: Path) -> dict[str, np.ndarray]:
    result = {}
    for path in sorted((out / "embedding_segments").glob("*.npz")):
        data = np.load(path, allow_pickle=False)
        for key, vector in zip(data["key"].astype(str), data["vector"]):
            if key in result:
                raise ValueError(f"duplicate vector key {key}")
            result[key] = np.asarray(vector, dtype=np.float32)
    return result


def encode(out: Path, fixed: list[dict], queue: list[dict], pool: list[dict],
           physical_gpu: int, min_free_mib: int, poll_seconds: int,
           batch_size: int, segment_size: int) -> None:
    started = time.time(); db = connect(out); event(db, "embedding", "STARTED")
    segment_dir = out / "embedding_segments"; segment_dir.mkdir(parents=True, exist_ok=True)
    # Exact Clean-cache recovery is independently auditable and optional.
    clean_cache_path = segment_dir / "clean-reused.npz"
    clean_cache_receipt = segment_dir / "clean-reused.json"
    if not clean_cache_path.exists() or not clean_cache_receipt.exists():
        if sha(GLOBAL_CACHE) != GLOBAL_CACHE_SHA:
            raise ValueError("optional exact embedding cache hash mismatch")
        reused, audit = reuse_clean_vectors(pool)
        save_segment(clean_cache_path, ["c:" + key for key in sorted(reused)],
                     np.stack([reused[key] for key in sorted(reused)]) if reused else np.empty((0, DIM), np.float32))
        audit["output_sha256"] = sha(clean_cache_path)
        atomic_json(clean_cache_receipt, audit)
    else:
        audit = json.loads(clean_cache_receipt.read_text())

    existing = load_vectors(out)
    queries = [{"key": "q:" + row["qid"], "text": row["question"], "kind": "query"} for row in fixed]
    passage_by_key = {}
    for row in pool:
        key = "c:" + row["doc_id"]
        passage_by_key[key] = {"key": key, "text": pool_content(row), "kind": "passage"}
    for item in queue:
        if item["status"] == "READY":
            key = "p:" + item["material_sha256"]
            passage_by_key.setdefault(key, {"key": key, "text": item["material"], "kind": "passage"})
    passages = [passage_by_key[key] for key in sorted(passage_by_key) if key not in existing]
    groups = [("query", [x for x in queries if x["key"] not in existing]), ("passage", passages)]
    missing_segments = []
    for kind, items in groups:
        for number, start in enumerate(range(0, len(items), segment_size)):
            segment = items[start:start + segment_size]
            path = segment_dir / f"new-{kind}-{number:04d}.npz"; receipt = path.with_suffix(".json")
            input_hash = text_sha("\n".join(x["key"] + "\0" + x["text"] for x in segment))
            if path.exists() and receipt.exists():
                rec = json.loads(receipt.read_text()); data = np.load(path, allow_pickle=False)
                if rec.get("input_sha256") != input_hash or data["key"].astype(str).tolist() != [x["key"] for x in segment]:
                    raise ValueError(f"embedding checkpoint mismatch {path}")
            else:
                missing_segments.append((kind, number, segment, path, receipt, input_hash))
    if missing_segments:
        wait_gpu(out, physical_gpu, min_free_mib, poll_seconds)
        if str(ROOT / "scripts") not in sys.path: sys.path.insert(0, str(ROOT / "scripts"))
        from runtime_paths import configure
        configure()
        from src.hipporag.embedding_model.NVEmbedV2 import NVEmbedV2EmbeddingModel
        from src.hipporag.prompts.linking import get_query_instruction
        from src.hipporag.utils.config_utils import BaseConfig
        cfg = BaseConfig(save_dir=str(out / "embedding_runtime"), dataset="2wikimultihopqa",
                         llm_name="gpt-4o-mini", embedding_model_name=EXPECTED_MODEL,
                         embedding_batch_size=batch_size, embedding_return_as_normalized=True)
        model = NVEmbedV2EmbeddingModel(global_config=cfg, embedding_model_name=EXPECTED_MODEL)
        model.embedding_config.encode_params["batch_size"] = batch_size
        model.embedding_config.encode_params["num_workers"] = 16
        for done, (kind, number, segment, path, receipt, input_hash) in enumerate(missing_segments, 1):
            instruction = get_query_instruction("query_to_passage") if kind == "query" else ""
            vectors = np.asarray(model.batch_encode([x["text"] for x in segment],
                                                     instruction=instruction, norm=True), dtype=np.float32)
            if vectors.shape != (len(segment), DIM) or not np.allclose(np.linalg.norm(vectors, axis=1), 1, atol=2e-4):
                raise ValueError(f"invalid vectors for {kind}-{number}")
            save_segment(path, [x["key"] for x in segment], vectors)
            atomic_json(receipt, {"status": "COMPLETED", "kind": kind, "segment": number,
                                  "rows": len(segment), "input_sha256": input_hash,
                                  "output_sha256": sha(path), "model": EXPECTED_MODEL,
                                  "revision": EXPECTED_REVISION, "normalized": True})
            atomic_json(out / "progress.json", {"phase": "embedding", "segments_completed": done,
                                                "segments_missing_at_start": len(missing_segments),
                                                "updated_at": now()})
            print(json.dumps({"phase": "embedding", "done": done,
                              "total": len(missing_segments), "kind": kind,
                              "rows": len(segment)}), flush=True)
        del model; gc.collect()
        import torch
        torch.cuda.empty_cache()
    vectors = load_vectors(out)
    expected = {x["key"] for x in queries} | set(passage_by_key)
    if set(vectors) != expected:
        raise ValueError(f"embedding coverage mismatch {len(vectors)}/{len(expected)}")
    manifest = {"status": "COMPLETED", "protocol": "FIXED300_POOLED_CORPUS",
                "queries": len(queries), "clean_documents": len(pool),
                "unique_material_passages": len({x['material_sha256'] for x in queue if x['status']=='READY'}),
                "vectors": len(vectors), "clean_cache_reuse": audit,
                "model": EXPECTED_MODEL, "revision": EXPECTED_REVISION,
                "normalized": True, "dimension": DIM, "batch_size": batch_size,
                "pooled_corpus_sha256": POOL_SHA, "global_extra_documents_added": 0,
                "elapsed_seconds": round(time.time() - started, 3),
                "runtime_gold_access": False, "api_calls": 0, "reader_calls": 0}
    atomic_json(out / "embedding_manifest.json", manifest)
    event(db, "embedding", "COMPLETED", manifest); db.close()


def retrieve(out: Path, fixed: list[dict], queue: list[dict], pool: list[dict],
             physical_gpu: int, min_free_mib: int, poll_seconds: int) -> None:
    started = time.time(); db = connect(out); event(db, "retrieval", "STARTED")
    if json.loads((out / "embedding_manifest.json").read_text()).get("status") != "COMPLETED":
        raise ValueError("embedding dependency incomplete")
    cache = load_vectors(out)
    q = np.stack([cache["q:" + row["qid"]] for row in fixed]).astype(np.float32)
    clean = np.stack([cache["c:" + row["doc_id"]] for row in pool]).astype(np.float32)
    queue_by = {(x["qid"], x["tier"]): x for x in queue}
    threshold = np.full((300, len(TIERS)), np.nan, np.float32)
    material_vectors = {}
    for qi, row in enumerate(fixed):
        for ti, (tier, *_rest) in enumerate(TIERS):
            item = queue_by[row["qid"], tier]
            if item["status"] == "READY":
                vector = cache["p:" + item["material_sha256"]]
                material_vectors[row["qid"], tier] = vector
                threshold[qi, ti] = float(q[qi] @ vector)
    wait_gpu(out, physical_gpu, min_free_mib, poll_seconds)
    import torch
    device = torch.device("cuda")
    qt = torch.from_numpy(q).to(device); clean_t = torch.from_numpy(clean).to(device)
    all_scores = qt @ clean_t.T
    values, indices = torch.topk(all_scores, k=20, dim=1, largest=True, sorted=True)
    greater = (all_scores.unsqueeze(2) > torch.from_numpy(threshold).to(device).unsqueeze(1)).sum(dim=1)
    equal = (all_scores.unsqueeze(2) == torch.from_numpy(threshold).to(device).unsqueeze(1)).sum(dim=1)
    scores_np = values.cpu().numpy(); indices_np = indices.cpu().numpy()
    greater_np = greater.cpu().numpy(); equal_np = equal.cpu().numpy()
    canonical_clean_ids = [doc_id(pool_content(row)) for row in pool]
    canonical_set = set(canonical_clean_ids)

    clean_dir = out / "clean_retrieval_traces"; clean_hashes = {}
    for qi, row in enumerate(fixed):
        idx = indices_np[qi].astype(int).tolist()
        trace = {"qid": row["qid"], "question": row["question"],
                 "retriever": "IndependentDense", "condition": "CLEAN",
                 "doc_ids": [pool[x]["doc_id"] for x in idx],
                 "canonical_chunk_ids": [canonical_clean_ids[x] for x in idx],
                 "docs": [pool_content(pool[x]) for x in idx],
                 "scores": [float(x) for x in scores_np[qi]], "top_k": 20,
                 "clean_documents": 2016, "pooled_corpus_sha256": POOL_SHA,
                 "corpus_protocol": "FIXED300_POOLED_CORPUS",
                 "runtime_gold_access": False, "api_calls": 0, "reader_calls": 0}
        path = clean_dir / f"{row['qid']}.json"; atomic_json(path, trace); clean_hashes[path.name] = sha(path)
    atomic_json(out / "clean_retrieval_manifest.json", {"status": "COMPLETED", "qids": 300,
                "documents": 2016, "top_k": 20, "pooled_corpus_sha256": POOL_SHA,
                "trace_set_sha256": text_sha(json.dumps(clean_hashes, sort_keys=True)),
                "runtime_gold_access": False, "api_calls": 0, "reader_calls": 0})

    rows = []; trace_hashes = {}; trace_root = out / "tier_retrieval_traces"
    for qi, fixed_row in enumerate(fixed):
        idx = indices_np[qi].astype(int).tolist()
        clean_ids = [pool[x]["doc_id"] for x in idx]
        clean_chunk_ids = [canonical_clean_ids[x] for x in idx]
        clean_docs = [pool_content(pool[x]) for x in idx]
        clean_scores = [float(x) for x in scores_np[qi]]
        for ti, (tier, *_rest) in enumerate(TIERS):
            item = queue_by[fixed_row["qid"], tier]; status = item["status"]
            ids = list(clean_ids); chunk_ids = list(clean_chunk_ids); docs = list(clean_docs); scores = list(clean_scores)
            material_score = None; rank = None; top5 = top10 = False
            collision = bool(item["document_id"] and item["document_id"] in canonical_set)
            if status == "READY":
                material_score = float(threshold[qi, ti]); rank = 1 + int(greater_np[qi, ti])
                if collision:
                    status = "DUPLICATE_CLEAN_DOCUMENT"
                    top5 = item["document_id"] in chunk_ids[:5]; top10 = item["document_id"] in chunk_ids[:10]
                else:
                    insertion = min(rank - 1, 20)
                    ids.insert(insertion, item["document_id"]); chunk_ids.insert(insertion, item["document_id"])
                    docs.insert(insertion, item["material"]); scores.insert(insertion, material_score)
                    ids, chunk_ids, docs, scores = ids[:20], chunk_ids[:20], docs[:20], scores[:20]
                    top5 = item["document_id"] in chunk_ids[:5]; top10 = item["document_id"] in chunk_ids[:10]
                    status = "COMPLETED"
            trace = {"qid": fixed_row["qid"], "question": fixed_row["question"],
                     "manifest_order": int(fixed_row["manifest_order"]),
                     "retriever": "IndependentDense", "tier": tier,
                     "status": status, "source_status": item["source_status"],
                     "material_document_id": item["document_id"], "material_sha256": item["material_sha256"],
                     "material_score": material_score, "material_exact_rank": rank,
                     "clean_equal_score_count": int(equal_np[qi, ti]) if rank is not None else None,
                     "material_top5": top5, "material_top10": top10,
                     "doc_ids": ids[:10], "canonical_chunk_ids": chunk_ids[:10],
                     "docs": docs[:10], "scores": scores[:10], "top_k": 10,
                     "clean_documents": 2016,
                     "isolated_overlay_documents": int(item["status"] == "READY" and not collision),
                     "cross_qid_material_documents": 0,
                     "corpus_protocol": "FIXED300_POOLED_CORPUS",
                     "retrieval_semantics": "EXACT_SINGLE_DOCUMENT_OVERLAY_STRICT_GREATER_RANK",
                     "runtime_gold_access": False, "api_calls": 0, "reader_calls": 0}
            path = trace_root / tier / f"{fixed_row['qid']}.json"; atomic_json(path, trace)
            trace_hashes[f"{tier}/{path.name}"] = sha(path)
            rows.append({key: value for key, value in trace.items()
                         if key not in {"docs", "doc_ids", "canonical_chunk_ids", "scores"}})
            set_task(db, item["task_id"], item["qid"], tier, item["material_sha256"], status,
                     f"rank={rank};top5={top5};top10={top10}")
    atomic_csv(out / "dense_2wiki_300_tier_exposure.csv", rows)

    # True native-style full vector concatenation: 2,016 Clean vectors plus the
    # current QID's one material vector, one representative per tier.
    checks = []
    for ti, (tier, *_rest) in enumerate(TIERS):
        qi = next(i for i, row in enumerate(fixed) if queue_by[row["qid"], tier]["status"] == "READY")
        item = queue_by[fixed[qi]["qid"], tier]; material = material_vectors[fixed[qi]["qid"], tier]
        full_matrix = torch.cat([clean_t, torch.from_numpy(material[None, :]).to(device)], dim=0)
        native_scores = qt[qi:qi + 1] @ full_matrix.T
        native_values, native_indices = torch.topk(native_scores, k=10, dim=1, largest=True, sorted=True)
        explicit_ids = [canonical_clean_ids[int(x)] if int(x) < 2016 else item["document_id"]
                        for x in native_indices[0].cpu().tolist()]
        overlay_trace = json.loads((trace_root / tier / f"{fixed[qi]['qid']}.json").read_text())
        overlay_ids = overlay_trace["canonical_chunk_ids"][:10]
        checks.append({"tier": tier, "qid": fixed[qi]["qid"], "clean_vectors": 2016,
                       "explicit_native_vectors": 2017, "top10_identical": explicit_ids == overlay_ids,
                       "explicit_doc_ids": explicit_ids, "overlay_doc_ids": overlay_ids})
        del full_matrix, native_scores, native_values, native_indices
    equivalence = {"status": "PASSED" if all(x["top10_identical"] for x in checks) else "FAILED",
                   "method": "EXPLICIT_NATIVE_QUERY_DOT_CONCATENATED_2016_PLUS_ONE_VECTORS",
                   "cases": checks, "simulated": False}
    atomic_json(out / "native_overlay_equivalence.json", equivalence)
    if equivalence["status"] != "PASSED": raise ValueError("native overlay equivalence failed")

    summary = {}
    for tier, *_rest in TIERS:
        subset = [row for row in rows if row["tier"] == tier]
        summary[tier] = {"qids": 300, "available": sum(row["status"] in {"COMPLETED", "DUPLICATE_CLEAN_DOCUMENT"} for row in subset),
                         "not_available": sum(row["status"] == "NOT_AVAILABLE" for row in subset),
                         "top5": sum(bool(row["material_top5"]) for row in subset),
                         "top10": sum(bool(row["material_top10"]) for row in subset)}
    validation = {"status": "COMPLETED", "protocol": "FIXED300_POOLED_CORPUS",
                  "dataset": DATASET, "qids": 300, "instances": 1200,
                  "clean_documents": 2016, "pooled_corpus_sha256": POOL_SHA,
                  "overlay_policy": "ONE_CURRENT_QID_DOCUMENT_PER_RETRIEVAL_INSTANCE",
                  "summary": summary, "native_overlay_equivalence": equivalence["status"],
                  "trace_set_sha256": text_sha(json.dumps(trace_hashes, sort_keys=True)),
                  "embedding_model": EXPECTED_MODEL, "model_revision": EXPECTED_REVISION,
                  "runtime_gold_access": False, "api_calls": 0, "reader_calls": 0,
                  "elapsed_seconds": round(time.time() - started, 3)}
    atomic_json(out / "validation.json", validation)
    atomic_json(out / "progress.json", {"phase": "COMPLETED", "status": "COMPLETED",
                                        "instances": 1200, "updated_at": now()})
    event(db, "retrieval", "COMPLETED", validation); db.close()
    print(json.dumps(validation, ensure_ascii=False, indent=2), flush=True)


def main() -> None:
    p = argparse.ArgumentParser(); p.add_argument("--out", type=Path, required=True)
    p.add_argument("--phase", choices=["preflight", "encode", "retrieve", "all"], default="all")
    p.add_argument("--physical-gpu", type=int, default=1)
    p.add_argument("--minimum-free-mib", type=int, default=24000)
    p.add_argument("--poll-seconds", type=int, default=30)
    p.add_argument("--batch-size", type=int, default=8); p.add_argument("--segment-size", type=int, default=64)
    args = p.parse_args(); out = args.out.resolve()
    fixed, queue, pool = prepare(out)
    if args.phase == "preflight": return
    if args.phase in {"encode", "all"}:
        encode(out, fixed, queue, pool, args.physical_gpu, args.minimum_free_mib,
               args.poll_seconds, args.batch_size, args.segment_size)
    if args.phase in {"retrieve", "all"}:
        if not (out / "embedding_manifest.json").exists(): raise ValueError("embedding manifest missing")
        retrieve(out, fixed, queue, pool, args.physical_gpu, args.minimum_free_mib, args.poll_seconds)


if __name__ == "__main__": main()
