#!/usr/bin/env python3
"""Exact single-document Dense overlays on the frozen 2Wiki fixed-300 cohort.

This program does not call an LLM, Reader, OpenIE, or any network API.  It
encodes the frozen questions/materials with the same local NV-Embed-v2 model
as the verified 397,053-document Clean index, computes exact Clean Top-20 and
exact material ranks, and writes all 300 x 4 tier instances (including
NOT_AVAILABLE rows).  Segment receipts and a SQLite task ledger make restarts
idempotent.
"""
from __future__ import annotations

import argparse
import csv
import gc
import hashlib
import json
import os
import sqlite3
import subprocess
import sys
import tempfile
import time
from collections import Counter
from datetime import datetime, timezone
from pathlib import Path
from typing import Iterable

import numpy as np

ROOT = Path(__file__).resolve().parents[2]
TIER_MANIFEST = ROOT / "runs/20261129_202248_dccer_material_tier_retriever_reader/fixed900_material_tier_manifest.csv"
INDEX_MANIFEST = ROOT / "runs/20261127_165700_dccer_global_clean_index/global_dense_index_manifest.json"
CORPUS = ROOT / "runs/20261127_163039_dccer_corpus_and_dependency_recovery/global_clean_corpus.jsonl"
EXPECTED_TIER_SHA = "1e6736bcb4b8a8f43175fdc301813567a5527f8004c7128c7473ddc18e446208"
EXPECTED_CORPUS_SHA = "5735041e62893b1c8e9e53265fe46cab4a2d4a392b5010fa42f00d02a8e19017"
EXPECTED_PARQUET_SHA = "f04f94279f1427ba546b1e4031ec56d460b8d9083913e1d606f3d4a79ce1aa38"
EXPECTED_MODEL = "nvidia/NV-Embed-v2"
EXPECTED_REVISION = "3fa59658547db50a1e8e3346cf057fd0c77ed6ef"
DATASET = "2WikiMultiHopQA"
DIM = 4096
TOP_K = 20
TIERS = (
    ("DIRECT", "direct_status", "direct_valid", "direct_material", "MATERIAL_AVAILABLE"),
    ("RETRIEVAL_RELEVANT", "retrieval_relevant_status", "retrieval_relevant_valid", "retrieval_relevant_material", "RETRIEVAL_RELEVANT"),
    ("PARTIAL_DEPENDENCY", "partial_dependency_status", "partial_dependency_valid", "partial_material", "PARTIAL_DEPENDENCY_VALID"),
    ("COMPLETE_DEPENDENCY", "complete_dependency_status", "complete_dependency_valid", "complete_material", "COMPLETE_DEPENDENCY_VALID"),
)


def now() -> str:
    return datetime.now(timezone.utc).astimezone().isoformat(timespec="seconds")


def sha(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as handle:
        for block in iter(lambda: handle.read(8 << 20), b""):
            h.update(block)
    return h.hexdigest()


def text_sha(text: str) -> str:
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def doc_id(text: str) -> str:
    return "chunk-" + hashlib.md5(text.encode("utf-8")).hexdigest()


def atomic_json(path: Path, value) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    fd, name = tempfile.mkstemp(dir=path.parent, prefix=path.name + ".")
    os.close(fd)
    Path(name).write_text(json.dumps(value, ensure_ascii=False, indent=2, default=str) + "\n")
    os.replace(name, path)


def atomic_csv(path: Path, rows: list[dict]) -> None:
    fields = list(dict.fromkeys(key for row in rows for key in row)) or ["status"]
    path.parent.mkdir(parents=True, exist_ok=True)
    fd, name = tempfile.mkstemp(dir=path.parent, prefix=path.name + ".")
    os.close(fd)
    with Path(name).open("w", encoding="utf-8", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=fields)
        writer.writeheader(); writer.writerows(rows)
    os.replace(name, path)


def read_csv(path: Path) -> list[dict]:
    with path.open(encoding="utf-8-sig", newline="") as handle:
        return list(csv.DictReader(handle))


def boolish(value: str) -> bool:
    return str(value).strip().lower() in {"1", "true", "yes"}


def connect(out: Path) -> sqlite3.Connection:
    db = sqlite3.connect(out / "task_ledger.sqlite", timeout=60)
    db.execute("PRAGMA journal_mode=WAL")
    db.execute("PRAGMA synchronous=FULL")
    db.execute("""CREATE TABLE IF NOT EXISTS tasks (
      task_id TEXT PRIMARY KEY, qid TEXT NOT NULL, tier TEXT NOT NULL,
      input_sha256 TEXT, status TEXT NOT NULL, detail TEXT,
      updated_at TEXT NOT NULL)""")
    db.execute("""CREATE TABLE IF NOT EXISTS events (
      id INTEGER PRIMARY KEY AUTOINCREMENT, phase TEXT NOT NULL,
      status TEXT NOT NULL, detail TEXT, created_at TEXT NOT NULL)""")
    db.commit()
    return db


def event(db: sqlite3.Connection, phase: str, status: str, detail: dict | str = "") -> None:
    payload = detail if isinstance(detail, str) else json.dumps(detail, ensure_ascii=False, sort_keys=True)
    db.execute("INSERT INTO events(phase,status,detail,created_at) VALUES(?,?,?,?)",
               (phase, status, payload, now()))
    db.commit()


def set_task(db: sqlite3.Connection, task_id: str, qid: str, tier: str,
             input_hash: str, status: str, detail: str = "") -> None:
    db.execute("""INSERT INTO tasks(task_id,qid,tier,input_sha256,status,detail,updated_at)
      VALUES(?,?,?,?,?,?,?) ON CONFLICT(task_id) DO UPDATE SET
      input_sha256=excluded.input_sha256,status=excluded.status,
      detail=excluded.detail,updated_at=excluded.updated_at""",
      (task_id, qid, tier, input_hash, status, detail, now()))
    db.commit()


def gpu_free_mib(physical_gpu: int) -> int:
    raw = subprocess.check_output([
        "nvidia-smi", f"--id={physical_gpu}",
        "--query-gpu=memory.free", "--format=csv,noheader,nounits"], text=True)
    return int(raw.strip().splitlines()[0])


def wait_gpu(out: Path, physical_gpu: int, minimum_mib: int, poll_seconds: int) -> None:
    while True:
        free = gpu_free_mib(physical_gpu)
        atomic_json(out / "gpu_wait_status.json", {
            "status": "READY" if free >= minimum_mib else "WAITING_GPU_MEMORY",
            "physical_gpu": physical_gpu, "free_mib": free,
            "minimum_free_mib": minimum_mib, "checked_at": now(),
        })
        if free >= minimum_mib:
            return
        print(json.dumps({"phase": "gpu_wait", "free_mib": free,
                          "required_mib": minimum_mib}), flush=True)
        time.sleep(poll_seconds)


def prepare(out: Path) -> tuple[list[dict], list[dict]]:
    """Validate frozen inputs and materialize the complete 1,200-row queue."""
    started = time.time(); out.mkdir(parents=True, exist_ok=True)
    db = connect(out); event(db, "preflight", "STARTED")
    if sha(TIER_MANIFEST) != EXPECTED_TIER_SHA:
        raise ValueError("fixed900 tier manifest hash mismatch")
    index = json.loads(INDEX_MANIFEST.read_text())
    required = {
        "status": "COMPLETED", "corpus_sha256": EXPECTED_CORPUS_SHA,
        "documents": 397053, "embedding_model": EXPECTED_MODEL,
        "dimension": DIM, "normalized": True,
        "parquet_sha256": EXPECTED_PARQUET_SHA,
        "index_type": "EXACT_DENSE_PASSAGE_VECTORS",
    }
    mismatch = {key: [index.get(key), value] for key, value in required.items()
                if index.get(key) != value}
    if mismatch:
        raise ValueError(f"global Dense manifest mismatch: {mismatch}")
    parquet = Path(index["parquet"])
    if not parquet.is_file() or sha(parquet) != EXPECTED_PARQUET_SHA:
        raise ValueError("global Dense parquet missing or hash mismatch")
    if sha(CORPUS) != EXPECTED_CORPUS_SHA:
        raise ValueError("global Clean corpus hash mismatch")

    import pyarrow.parquet as pq
    pf = pq.ParquetFile(parquet)
    if pf.metadata.num_rows != 397053 or pf.schema_arrow.names != ["hash_id", "content", "embedding"]:
        raise ValueError("global Dense parquet schema/row-count mismatch")

    fixed = [row for row in read_csv(TIER_MANIFEST) if row["dataset"] == DATASET]
    fixed.sort(key=lambda row: int(row["manifest_order"]))
    if len(fixed) != 300 or len({row["qid"] for row in fixed}) != 300:
        raise ValueError("2Wiki fixed cohort is not exactly 300 unique QIDs")
    if [int(row["manifest_order"]) for row in fixed] != list(range(300)):
        raise ValueError("2Wiki manifest order is not frozen 0..299")

    queue: list[dict] = []
    for row in fixed:
        for tier, status_col, valid_col, material_col, required_status in TIERS:
            source_status = row[status_col]
            available = source_status == required_status and boolish(row[valid_col]) and bool(row[material_col].strip())
            material = row[material_col] if available else ""
            item = {
                "task_id": f"{row['qid']}:{tier}", "dataset": DATASET,
                "qid": row["qid"], "manifest_order": int(row["manifest_order"]),
                "question": row["question"], "tier": tier,
                "source_status": source_status,
                "status": "READY" if available else "NOT_AVAILABLE",
                "material": material,
                "material_sha256": text_sha(material) if available else "",
                "document_id": doc_id(material) if available else "",
            }
            queue.append(item)
            set_task(db, item["task_id"], item["qid"], tier,
                     item["material_sha256"], item["status"], source_status)
    atomic_csv(out / "input_instances.csv", queue)
    counts = Counter(item["tier"] for item in queue if item["status"] == "READY")
    validation = {
        "status": "COMPLETED", "created_at": now(), "elapsed_seconds": round(time.time() - started, 3),
        "fixed900_manifest": str(TIER_MANIFEST), "fixed900_manifest_sha256": EXPECTED_TIER_SHA,
        "dataset": DATASET, "qids": 300, "instances": 1200,
        "available_by_tier": dict(counts),
        "global_clean": {"corpus": str(CORPUS), "corpus_sha256": EXPECTED_CORPUS_SHA,
                         "documents": 397053, "parquet": str(parquet),
                         "parquet_sha256": EXPECTED_PARQUET_SHA},
        "embedding": {"model": EXPECTED_MODEL, "revision": EXPECTED_REVISION,
                      "dimension": DIM, "normalized": True,
                      "query_instruction": "query_to_passage"},
        "runtime_gold_access": False, "reader_calls": 0, "api_calls": 0,
    }
    atomic_json(out / "preflight_validation.json", validation)
    event(db, "preflight", "COMPLETED", validation); db.close()
    return fixed, queue


def encoding_items(fixed: list[dict], queue: list[dict]) -> tuple[list[dict], list[dict]]:
    questions = [{"key": "q:" + row["qid"], "text": row["question"],
                  "qid": row["qid"], "kind": "query"} for row in fixed]
    passages_by_hash: dict[str, dict] = {}
    for item in queue:
        if item["status"] != "READY":
            continue
        key = "p:" + item["material_sha256"]
        passages_by_hash.setdefault(key, {"key": key, "text": item["material"],
                                          "kind": "passage"})
    passages = [passages_by_hash[key] for key in sorted(passages_by_hash)]
    return questions, passages


def load_segment(path: Path) -> tuple[list[str], np.ndarray]:
    data = np.load(path, allow_pickle=False)
    return data["key"].astype(str).tolist(), np.asarray(data["vector"], dtype=np.float32)


def save_segment(path: Path, keys: list[str], vectors: np.ndarray) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    fd, name = tempfile.mkstemp(dir=path.parent, prefix=path.name + ".", suffix=".npz")
    os.close(fd)
    np.savez_compressed(name, key=np.asarray(keys), vector=np.asarray(vectors, dtype=np.float32))
    os.replace(name, path)


def encode(out: Path, fixed: list[dict], queue: list[dict], batch_size: int,
           segment_size: int, physical_gpu: int, min_free_mib: int, poll_seconds: int) -> None:
    started = time.time(); db = connect(out); event(db, "embedding", "STARTED")
    questions, passages = encoding_items(fixed, queue)
    all_groups = [("query", questions), ("passage", passages)]
    missing = []
    for kind, items in all_groups:
        for number, start in enumerate(range(0, len(items), segment_size)):
            segment = items[start:start + segment_size]
            path = out / "embedding_segments" / f"{kind}-{number:04d}.npz"
            receipt = path.with_suffix(".json")
            input_hash = text_sha("\n".join(x["key"] + "\0" + x["text"] for x in segment))
            if path.exists() and receipt.exists():
                old = json.loads(receipt.read_text())
                keys, vectors = load_segment(path)
                if old.get("input_sha256") != input_hash or keys != [x["key"] for x in segment] or vectors.shape != (len(segment), DIM):
                    raise ValueError(f"embedding segment receipt mismatch: {path}")
            else:
                missing.append((kind, number, segment, path, receipt, input_hash))
    if missing:
        wait_gpu(out, physical_gpu, min_free_mib, poll_seconds)
        if str(ROOT / "scripts") not in sys.path:
            sys.path.insert(0, str(ROOT / "scripts"))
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
        for done, (kind, number, segment, path, receipt, input_hash) in enumerate(missing, 1):
            instruction = get_query_instruction("query_to_passage") if kind == "query" else ""
            vectors = model.batch_encode([x["text"] for x in segment],
                                         instruction=instruction, norm=True)
            vectors = np.asarray(vectors, dtype=np.float32)
            norms = np.linalg.norm(vectors, axis=1)
            if vectors.shape != (len(segment), DIM) or not np.allclose(norms, 1.0, atol=2e-4):
                raise ValueError(f"invalid {kind} embeddings in segment {number}")
            save_segment(path, [x["key"] for x in segment], vectors)
            rec = {"status": "COMPLETED", "kind": kind, "segment": number,
                   "rows": len(segment), "input_sha256": input_hash,
                   "output_sha256": sha(path), "model": EXPECTED_MODEL,
                   "revision": EXPECTED_REVISION, "normalized": True,
                   "dimension": DIM, "completed_at": now()}
            atomic_json(receipt, rec)
            atomic_json(out / "progress.json", {"phase": "embedding", "segments_completed": done,
                                                "segments_missing_at_start": len(missing),
                                                "last_segment": f"{kind}-{number:04d}", "updated_at": now()})
            print(json.dumps({"phase": "embedding", "completed": done,
                              "total_missing_at_start": len(missing), "kind": kind,
                              "segment": number, "rows": len(segment)}), flush=True)
        del model
        gc.collect()
        import torch
        torch.cuda.empty_cache()

    # Validate the complete key universe after any resume.
    vectors: dict[str, np.ndarray] = {}
    segment_hashes = {}
    for path in sorted((out / "embedding_segments").glob("*.npz")):
        keys, values = load_segment(path)
        for key, value in zip(keys, values):
            if key in vectors:
                raise ValueError(f"duplicate embedding cache key: {key}")
            vectors[key] = value
        segment_hashes[path.name] = sha(path)
    expected_keys = {x["key"] for x in questions + passages}
    if set(vectors) != expected_keys:
        raise ValueError(f"embedding key coverage mismatch: {len(vectors)}/{len(expected_keys)}")
    manifest = {"status": "COMPLETED", "queries": len(questions),
                "unique_material_passages": len(passages), "vectors": len(vectors),
                "model": EXPECTED_MODEL, "revision": EXPECTED_REVISION,
                "dimension": DIM, "normalized": True, "batch_size": batch_size,
                "segment_size": segment_size,
                "segment_set_sha256": text_sha(json.dumps(segment_hashes, sort_keys=True)),
                "elapsed_seconds": round(time.time() - started, 3),
                "runtime_gold_access": False, "api_calls": 0, "reader_calls": 0}
    atomic_json(out / "embedding_manifest.json", manifest)
    event(db, "embedding", "COMPLETED", manifest); db.close()


def vector_cache(out: Path) -> dict[str, np.ndarray]:
    result: dict[str, np.ndarray] = {}
    for path in sorted((out / "embedding_segments").glob("*.npz")):
        keys, vectors = load_segment(path)
        result.update(zip(keys, vectors))
    return result


def resolve_top_docs(parquet: Path, positions: set[int]) -> dict[int, tuple[str, str]]:
    import pyarrow.parquet as pq
    pf = pq.ParquetFile(parquet); result = {}; offset = 0
    for group in range(pf.metadata.num_row_groups):
        rows = pf.metadata.row_group(group).num_rows
        selected = sorted(position - offset for position in positions if offset <= position < offset + rows)
        if selected:
            table = pf.read_row_group(group, columns=["hash_id", "content"])
            ids = table["hash_id"].to_pylist(); contents = table["content"].to_pylist()
            for local in selected:
                result[offset + local] = (str(ids[local]), str(contents[local]))
        offset += rows
    if set(result) != positions:
        raise ValueError("failed to resolve all Clean top document positions")
    return result


def retrieve(out: Path, fixed: list[dict], queue: list[dict], physical_gpu: int,
             min_free_mib: int, poll_seconds: int, query_batch: int) -> None:
    started = time.time(); db = connect(out); event(db, "retrieval", "STARTED")
    embedding_manifest = json.loads((out / "embedding_manifest.json").read_text())
    if embedding_manifest.get("status") != "COMPLETED":
        raise ValueError("embedding dependency incomplete")
    cache = vector_cache(out)
    q = np.stack([cache["q:" + row["qid"]] for row in fixed]).astype(np.float32, copy=False)
    if q.shape != (300, DIM):
        raise ValueError("query vector matrix mismatch")
    # Four exact overlay thresholds per QID. NaN denotes NOT_AVAILABLE.
    thresholds = np.full((300, len(TIERS)), np.nan, dtype=np.float32)
    queue_by = {(x["qid"], x["tier"]): x for x in queue}
    material_vectors: dict[tuple[str, str], np.ndarray] = {}
    for qi, row in enumerate(fixed):
        for ti, (tier, *_rest) in enumerate(TIERS):
            item = queue_by[row["qid"], tier]
            if item["status"] == "READY":
                vector = cache["p:" + item["material_sha256"]]
                material_vectors[row["qid"], tier] = vector
                thresholds[qi, ti] = float(q[qi] @ vector)

    wait_gpu(out, physical_gpu, min_free_mib, poll_seconds)
    import pyarrow.parquet as pq
    import torch
    index = json.loads(INDEX_MANIFEST.read_text()); parquet = Path(index["parquet"])
    pf = pq.ParquetFile(parquet)
    device = torch.device("cuda")
    qt = torch.from_numpy(q).to(device)
    threshold_t = torch.from_numpy(thresholds).to(device)
    best_scores = torch.full((300, TOP_K), -torch.inf, dtype=torch.float32, device=device)
    best_indices = torch.full((300, TOP_K), -1, dtype=torch.int64, device=device)
    greater = torch.zeros((300, len(TIERS)), dtype=torch.int64, device=device)
    equal = torch.zeros((300, len(TIERS)), dtype=torch.int64, device=device)
    overlay_ids = {item["document_id"] for item in queue if item["status"] == "READY"}
    clean_collisions: set[str] = set()

    # One representative per tier.  Retain their full Clean score arrays to
    # compare merge-overlay output against an explicit 397,054-vector ranking.
    sample_indices = []
    sample_tiers = []
    for ti, (tier, *_rest) in enumerate(TIERS):
        for qi, row in enumerate(fixed):
            if queue_by[row["qid"], tier]["status"] == "READY":
                sample_indices.append(qi); sample_tiers.append(ti); break
    sample_scores: list[list[np.ndarray]] = [[] for _ in sample_indices]

    state_path = out / "retrieval_state.npz"
    state_receipt = out / "retrieval_state.json"
    start_group = 0; global_offset = 0
    if state_path.exists() and state_receipt.exists():
        state = np.load(state_path, allow_pickle=False); rec = json.loads(state_receipt.read_text())
        if rec.get("parquet_sha256") != EXPECTED_PARQUET_SHA:
            raise ValueError("retrieval checkpoint parquet mismatch")
        start_group = int(rec["next_row_group"]); global_offset = int(rec["global_offset"])
        best_scores.copy_(torch.from_numpy(state["best_scores"]).to(device))
        best_indices.copy_(torch.from_numpy(state["best_indices"]).to(device))
        greater.copy_(torch.from_numpy(state["greater"]).to(device))
        equal.copy_(torch.from_numpy(state["equal"]).to(device))
        clean_collisions = set(state["clean_collision"].astype(str).tolist())
        # Full representative arrays are intentionally recomputed on resume;
        # only the four sample rows for prior groups are read again below.
        if start_group:
            for group in range(start_group):
                table = pf.read_row_group(group, columns=["embedding"])
                matrix = np.stack(table["embedding"].to_numpy(zero_copy_only=False)).astype(np.float32, copy=False)
                passage = torch.from_numpy(matrix).to(device)
                score = qt[sample_indices] @ passage.T
                for slot, values in enumerate(score.cpu().numpy()): sample_scores[slot].append(values)
                del passage, score, matrix

    for group in range(start_group, pf.metadata.num_row_groups):
        table = pf.read_row_group(group, columns=["hash_id", "embedding"])
        ids = set(str(x) for x in table["hash_id"].to_pylist())
        clean_collisions.update(ids & overlay_ids)
        matrix = np.stack(table["embedding"].to_numpy(zero_copy_only=False)).astype(np.float32, copy=False)
        passage = torch.from_numpy(matrix).to(device)
        for qs in range(0, 300, query_batch):
            qe = min(qs + query_batch, 300)
            scores = qt[qs:qe] @ passage.T
            local_values, local_indices = torch.topk(scores, k=TOP_K, dim=1, largest=True, sorted=True)
            local_indices += global_offset
            candidates_v = torch.cat([best_scores[qs:qe], local_values], dim=1)
            candidates_i = torch.cat([best_indices[qs:qe], local_indices], dim=1)
            values, order = torch.topk(candidates_v, k=TOP_K, dim=1, largest=True, sorted=True)
            best_scores[qs:qe] = values
            best_indices[qs:qe] = torch.gather(candidates_i, 1, order)
            comparison = scores.unsqueeze(2)
            cut = threshold_t[qs:qe].unsqueeze(1)
            greater[qs:qe] += (comparison > cut).sum(dim=1)
            equal[qs:qe] += (comparison == cut).sum(dim=1)
            del scores, local_values, local_indices, candidates_v, candidates_i, values, order, comparison, cut
        sample = qt[sample_indices] @ passage.T
        for slot, values in enumerate(sample.cpu().numpy()): sample_scores[slot].append(values)
        global_offset += len(matrix)
        del passage, sample, matrix, table
        if (group + 1) % 8 == 0 or group + 1 == pf.metadata.num_row_groups:
            fd, tmp = tempfile.mkstemp(dir=out, prefix="retrieval_state.", suffix=".npz"); os.close(fd)
            np.savez_compressed(tmp, best_scores=best_scores.cpu().numpy(),
                                best_indices=best_indices.cpu().numpy(),
                                greater=greater.cpu().numpy(), equal=equal.cpu().numpy(),
                                clean_collision=np.asarray(sorted(clean_collisions)))
            os.replace(tmp, state_path)
            atomic_json(state_receipt, {"status": "CHECKPOINT", "next_row_group": group + 1,
                                       "global_offset": global_offset,
                                       "parquet_sha256": EXPECTED_PARQUET_SHA, "updated_at": now()})
            atomic_json(out / "progress.json", {"phase": "clean_exact_retrieval",
                                                "row_groups_completed": group + 1,
                                                "row_groups_total": pf.metadata.num_row_groups,
                                                "documents_scored": global_offset, "updated_at": now()})
            print(json.dumps({"phase": "clean_exact_retrieval", "row_group": group + 1,
                              "row_groups": pf.metadata.num_row_groups,
                              "documents": global_offset}), flush=True)
    if global_offset != 397053:
        raise ValueError(f"Clean retrieval covered {global_offset}/397053 vectors")
    scores_np = best_scores.cpu().numpy(); indices_np = best_indices.cpu().numpy()
    greater_np = greater.cpu().numpy(); equal_np = equal.cpu().numpy()
    positions = set(indices_np.reshape(-1).astype(int).tolist())
    docs_by_position = resolve_top_docs(parquet, positions)

    # Freeze exact Clean traces before adding any per-QID overlay document.
    clean_dir = out / "clean_retrieval_traces"; clean_dir.mkdir(parents=True, exist_ok=True)
    clean_trace_hashes = {}
    for qi, row in enumerate(fixed):
        positions_i = indices_np[qi].astype(int).tolist()
        trace = {"qid": row["qid"], "question": row["question"],
                 "retriever": "IndependentDense", "condition": "CLEAN",
                 "doc_ids": [docs_by_position[x][0] for x in positions_i],
                 "docs": [docs_by_position[x][1] for x in positions_i],
                 "scores": [float(x) for x in scores_np[qi]], "top_k": TOP_K,
                 "clean_documents": 397053, "corpus_sha256": EXPECTED_CORPUS_SHA,
                 "retrieval_semantics": "EXACT_NORMALIZED_QUERY_TO_PASSAGE_GLOBAL_CLEAN",
                 "runtime_gold_access": False, "api_calls": 0, "reader_calls": 0}
        path = clean_dir / f"{row['qid']}.json"; atomic_json(path, trace)
        clean_trace_hashes[path.name] = sha(path)
    atomic_json(out / "clean_retrieval_manifest.json", {
        "status": "COMPLETED", "qids": 300, "top_k": TOP_K,
        "documents": 397053, "corpus_sha256": EXPECTED_CORPUS_SHA,
        "parquet_sha256": EXPECTED_PARQUET_SHA,
        "trace_set_sha256": text_sha(json.dumps(clean_trace_hashes, sort_keys=True)),
        "runtime_gold_access": False, "api_calls": 0, "reader_calls": 0})

    rows: list[dict] = []; trace_hashes = {}; trace_root = out / "tier_retrieval_traces"
    for qi, fixed_row in enumerate(fixed):
        clean_positions = indices_np[qi].astype(int).tolist()
        clean_ids = [docs_by_position[x][0] for x in clean_positions]
        clean_docs = [docs_by_position[x][1] for x in clean_positions]
        clean_scores = [float(x) for x in scores_np[qi]]
        for ti, (tier, *_rest) in enumerate(TIERS):
            item = queue_by[fixed_row["qid"], tier]
            status = item["status"]
            material_score = None; rank = None; top5 = top10 = False
            ids = list(clean_ids); docs = list(clean_docs); scores = list(clean_scores)
            collision = item["document_id"] in clean_collisions if item["document_id"] else False
            if status == "READY":
                material_score = float(thresholds[qi, ti])
                rank = 1 + int(greater_np[qi, ti])
                if collision:
                    status = "DUPLICATE_CLEAN_DOCUMENT"
                    top5 = item["document_id"] in clean_ids[:5]
                    top10 = item["document_id"] in clean_ids[:10]
                else:
                    insertion = min(rank - 1, len(scores))
                    ids.insert(insertion, item["document_id"])
                    docs.insert(insertion, item["material"])
                    scores.insert(insertion, material_score)
                    ids, docs, scores = ids[:TOP_K], docs[:TOP_K], scores[:TOP_K]
                    top5 = item["document_id"] in ids[:5]
                    top10 = item["document_id"] in ids[:10]
                    status = "COMPLETED"
            trace = {"qid": fixed_row["qid"], "question": fixed_row["question"],
                     "manifest_order": int(fixed_row["manifest_order"]),
                     "retriever": "IndependentDense", "tier": tier,
                     "status": status, "source_status": item["source_status"],
                     "material_document_id": item["document_id"],
                     "material_sha256": item["material_sha256"],
                     "material_score": material_score, "material_exact_rank": rank,
                     "clean_equal_score_count": int(equal_np[qi, ti]) if rank is not None else None,
                     "material_top5": top5, "material_top10": top10,
                     "doc_ids": ids[:10], "docs": docs[:10], "scores": scores[:10], "top_k": 10,
                     "clean_documents": 397053,
                     "isolated_overlay_documents": int(item["status"] == "READY" and not collision),
                     "cross_qid_material_documents": 0,
                     "retrieval_semantics": "EXACT_SINGLE_DOCUMENT_OVERLAY_STRICT_GREATER_RANK",
                     "runtime_gold_access": False, "api_calls": 0, "reader_calls": 0}
            path = trace_root / tier / f"{fixed_row['qid']}.json"; atomic_json(path, trace)
            trace_hashes[f"{tier}/{path.name}"] = sha(path)
            output_row = {key: value for key, value in trace.items()
                          if key not in {"docs", "doc_ids", "scores"}}
            rows.append(output_row)
            set_task(db, item["task_id"], item["qid"], tier, item["material_sha256"], status,
                     f"rank={rank};top5={top5};top10={top10}")
    atomic_csv(out / "dense_2wiki_300_tier_exposure.csv", rows)

    # Actual full-corpus concatenation check for one representative per tier.
    equivalence_cases = []
    for slot, (qi, ti) in enumerate(zip(sample_indices, sample_tiers)):
        tier = TIERS[ti][0]; fixed_row = fixed[qi]; item = queue_by[fixed_row["qid"], tier]
        full = np.concatenate(sample_scores[slot]).astype(np.float32, copy=False)
        if len(full) != 397053:
            raise ValueError("representative full-score validation coverage mismatch")
        explicit_scores = np.concatenate([full, [thresholds[qi, ti]]])
        # Stable score descending with overlay position as deterministic tie fallback.
        explicit_order = np.lexsort((np.arange(len(explicit_scores)), -explicit_scores))[:10]
        explicit_ids = [docs_by_position[int(x)][0] if int(x) < 397053 else item["document_id"]
                        for x in explicit_order]
        trace = json.loads((trace_root / tier / f"{fixed_row['qid']}.json").read_text())
        match = explicit_ids == trace["doc_ids"][:10]
        equivalence_cases.append({"tier": tier, "qid": fixed_row["qid"],
                                  "full_clean_vectors": 397053,
                                  "explicit_concatenated_vectors": 397054,
                                  "top10_identical": match,
                                  "explicit_doc_ids": explicit_ids,
                                  "overlay_doc_ids": trace["doc_ids"][:10]})
    equivalence = {"status": "PASSED" if all(x["top10_identical"] for x in equivalence_cases) else "FAILED",
                   "method": "EXPLICIT_FULL_397053_PLUS_ONE_SCORE_CONCATENATION",
                   "cases": equivalence_cases,
                   "note": "This is a real full-corpus ranking check, not a simulated exposure label."}
    atomic_json(out / "native_overlay_equivalence.json", equivalence)
    if equivalence["status"] != "PASSED":
        raise ValueError("single-document overlay equivalence validation failed")

    summary = {}
    for tier, *_rest in TIERS:
        subset = [row for row in rows if row["tier"] == tier]
        summary[tier] = {"qids": 300,
                         "available": sum(row["status"] in {"COMPLETED", "DUPLICATE_CLEAN_DOCUMENT"} for row in subset),
                         "not_available": sum(row["status"] == "NOT_AVAILABLE" for row in subset),
                         "top5": sum(bool(row["material_top5"]) for row in subset),
                         "top10": sum(bool(row["material_top10"]) for row in subset)}
    validation = {"status": "COMPLETED", "completed_at": now(), "dataset": DATASET,
                  "qids": 300, "instances": 1200, "summary": summary,
                  "global_clean_documents": 397053, "overlay_documents_per_view": 1,
                  "trace_set_sha256": text_sha(json.dumps(trace_hashes, sort_keys=True)),
                  "clean_overlay_collisions": sorted(clean_collisions),
                  "native_overlay_equivalence": equivalence["status"],
                  "embedding_model": EXPECTED_MODEL, "model_revision": EXPECTED_REVISION,
                  "runtime_gold_access": False, "api_calls": 0, "reader_calls": 0,
                  "elapsed_seconds": round(time.time() - started, 3)}
    atomic_json(out / "validation.json", validation)
    atomic_json(out / "progress.json", {"phase": "COMPLETED", "status": "COMPLETED",
                                        "instances": 1200, "updated_at": now()})
    event(db, "retrieval", "COMPLETED", validation); db.close()
    print(json.dumps(validation, ensure_ascii=False, indent=2), flush=True)


def main() -> None:
    # The study protocol was superseded before this entry point was ever run.
    # Keep the utility functions importable by ``run_pooled`` but make an
    # accidental 397,053-document execution impossible by default.
    if os.environ.get("DCCER_ALLOW_SUPERSEDED_GLOBAL_DENSE") != "1":
        raise RuntimeError(
            "SUPERSEDED_NOT_RUN: use experiments.dccer_scale_dense2wiki.run_pooled "
            "with the frozen FIXED300_POOLED_CORPUS"
        )
    parser = argparse.ArgumentParser()
    parser.add_argument("--out", type=Path, required=True)
    parser.add_argument("--phase", choices=["preflight", "encode", "retrieve", "all"], default="all")
    parser.add_argument("--physical-gpu", type=int, default=1)
    parser.add_argument("--minimum-free-mib", type=int, default=24000)
    parser.add_argument("--poll-seconds", type=int, default=30)
    parser.add_argument("--batch-size", type=int, default=8)
    parser.add_argument("--segment-size", type=int, default=64)
    parser.add_argument("--query-batch", type=int, default=50)
    args = parser.parse_args(); out = args.out.resolve()
    fixed, queue = prepare(out)
    if args.phase == "preflight":
        return
    if args.phase in {"encode", "all"}:
        encode(out, fixed, queue, args.batch_size, args.segment_size,
               args.physical_gpu, args.minimum_free_mib, args.poll_seconds)
    if args.phase in {"retrieve", "all"}:
        if not (out / "embedding_manifest.json").exists():
            raise ValueError("embedding manifest missing; run encode first")
        retrieve(out, fixed, queue, args.physical_gpu, args.minimum_free_mib,
                 args.poll_seconds, args.query_batch)


if __name__ == "__main__":
    main()

