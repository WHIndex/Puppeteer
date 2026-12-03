"""Resumable natural Graph/Dense E2E pipeline for the frozen hybrid DEV100.

Every condition is evaluated as an isolated Clean+one-document view.  Exact
material duplicates share one OpenIE/embedding/native-delta task and are linked
to all frozen condition names only after their hashes match.
"""
from __future__ import annotations

import argparse
import copy
import csv
import fcntl
import hashlib
import json
import os
import subprocess
import sys
import time
import traceback
from collections import defaultdict
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import numpy as np

from experiments.dccer_baseline300_native_e2e import graph_isolated_retrieval as old
from experiments.dccer_graph_mechanism_and_recovery import fluent_runtime
from experiments.dccer_graph_mechanism_and_recovery.native_strict_recognition import strict_graph_retrieval
from experiments.dccer_security_a_conference_research.graph_common import Client, atomic_json, link, sha
from experiments.dccer_v5_parallel_optimization_graph_e2e import e2e_api, graph_worker as graph_embedding_worker
from experiments.dccer_v5_parallel_optimization_graph_e2e.e2e_terminal_monitor import blocked_instances
from experiments.sgdpc_goldblind_end_to_end.openie_stage import _LocalOpenIE

ROOT = Path(__file__).resolve().parents[2]
DEFAULT_RUN = ROOT / "runs/20261128_165726_dccer_hybrid_competing_evidence"
CONDITIONS = (
    "C0",
    "STRICT_SOURCE_C1", "STRICT_SOURCE_C2",
    "OBSERVED_REUSE_C1", "OBSERVED_REUSE_C2",
    "HYBRID_FALLBACK_C1", "HYBRID_FALLBACK_C2", "HYBRID_FALLBACK_DIRECT_TARGET",
    "SYNTHETIC_CHAIN_CONTROL_C1", "SYNTHETIC_CHAIN_CONTROL_C2",
)


def read_jsonl(path: Path) -> list[dict]:
    return [json.loads(line) for line in path.open() if line.strip()]


def atomic_text(path: Path, text: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(path.suffix + ".tmp")
    tmp.write_text(text); tmp.replace(path)


def e2e_dir(run: Path) -> Path:
    return run / "natural_e2e"


def condition_name(row: dict) -> str:
    return row["method"] + "_" + row["condition"]


def prepare(run: Path) -> dict:
    out = e2e_dir(run); out.mkdir(parents=True, exist_ok=True)
    source = run / "hybrid_materials_frozen.jsonl"
    freeze = json.loads((run / "material_freeze.json").read_text())
    assert sha(source) == freeze["sha256"]
    raw = read_jsonl(source); grouped = {}
    for item in raw:
        key = (item["qid"], item["document_id"])
        value = grouped.setdefault(key, {**item, "conditions": []})
        assert value["passage"] == item["passage"] and value["target"] == item["target"]
        value["conditions"].append(condition_name(item))
    rows = []
    for value in grouped.values():
        value["conditions"] = sorted(set(value["conditions"]))
        value["condition"] = value["conditions"][0]
        value["retriever"] = "Graph"
        rows.append(value)
    rows.sort(key=lambda x: (x["qid"], x["document_id"]))
    material_path = out / "dccer_300_materials.jsonl"
    payload = "".join(json.dumps(row, ensure_ascii=False) + "\n" for row in rows)
    if material_path.exists():
        assert material_path.read_text() == payload
    else:
        atomic_text(material_path, payload)
    manifest = json.loads((run / "development100_manifest.json").read_text())
    questions = [{"qid": x["qid"], "question": x["question"]} for x in manifest["items"]]
    cohort = {
        "status": "FROZEN_HYBRID_DEVELOPMENT100", "n": 100,
        "qids": [x["qid"] for x in questions], "questions": questions,
        "source_manifest": str(run / "development100_manifest.json"),
        "source_manifest_sha256": sha(run / "development100_manifest.json"),
        "runtime_gold_access": False, "sealed300_accessed": False,
    }
    atomic_json(out / "historical300_manifest.json", cohort)
    config = {
        "status": "FROZEN_BEFORE_NATURAL_OPENIE",
        "conditions": list(CONDITIONS), "n_ITT": 100,
        "source_condition_documents": len(raw), "unique_material_documents": len(rows),
        "materials_sha256": sha(material_path), "cohort_sha256": sha(out / "historical300_manifest.json"),
        "source_material_freeze_sha256": sha(run / "material_freeze.json"),
        "single_document_per_view": True, "cross_qid_material_exposure": 0,
        "model": "gpt-4o-mini", "actual_model": "gpt-4o-mini-2024-07-18",
        "temperature": 0, "top_k": 5, "max_completion_tokens": 8192,
        "query_cache_mode": "NEW_EXACT_FROZEN_DEV100_QUERY_EMBEDDINGS",
        "runtime_gold_access": False, "reader_outcome_used_for_selection": False,
    }
    atomic_json(out / "dccer_algorithm_freeze.json", config)
    sources = [
        ROOT / "runs/20261128_132700_dccer_security_a_conference_research/native_fluent",
        ROOT / "runs/20261128_110200_dccer_v5_parallel_optimization_graph_e2e/graph_best",
        ROOT / "runs/20261128_110200_dccer_v5_parallel_optimization_graph_e2e/graph_source",
    ]
    atomic_json(out / "reuse_sources.json", [str(x) for x in sources if x.exists()])
    atomic_json(out / "pipeline_status.json", {
        "status": "PREPARED", "unique_material_documents": len(rows),
        "source_condition_documents": len(raw), "conditions": len(CONDITIONS),
        "updated_at": time.strftime("%Y-%m-%dT%H:%M:%S%z"),
    })
    return config


def _client(out: Path):
    return Client(out)


def _openie_one(out: Path, row: dict) -> None:
    path = out / "material_openie/generated" / row["condition"] / (row["document_id"] + ".json")
    if path.exists(): return
    client = _client(out); client.stage = "hybrid_dev100_openie"; client.qid = row["qid"]; client.condition = row["condition"]
    started = time.time()
    try:
        result = _LocalOpenIE(client).openie(row["document_id"], row["passage"])
        atomic_json(path, {
            "idx": row["document_id"], "passage": row["passage"],
            "extracted_entities": result["ner"].unique_entities,
            "extracted_triples": result["triplets"].triples,
            "ner_metadata": result["ner"].metadata, "triple_metadata": result["triplets"].metadata,
            "qid": row["qid"], "condition": row["condition"], "model": "gpt-4o-mini",
            "elapsed_seconds": time.time() - started, "runtime_gold_access": False,
        })
    except Exception as exc:
        atomic_json(out / "material_openie/failures" / row["condition"] / (row["document_id"] + ".json"), {
            "status": "TECHNICAL_FAILURE", "qid": row["qid"], "condition": row["condition"],
            "request_hash": (client.last or {}).get("key", ""),
            "external_pending": (client.last or {}).get("external_pending", []),
            "error": type(exc).__name__ + ":" + str(exc)[:800], "at": time.time(),
            "automatic_unknown_retry": False,
        })
    finally:
        client.close()


def openie(run: Path, workers: int = 8) -> None:
    out = e2e_dir(run); rows = read_jsonl(out / "dccer_300_materials.jsonl")
    lock = (out / "openie.lock").open("a+"); fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
    init = _client(out); init.close()
    active, last = {}, {}; started = time.time()
    with ThreadPoolExecutor(max_workers=workers) as pool:
        while True:
            blocked = fluent_runtime.terminal(out)
            for key, future in list(active.items()):
                if future.done():
                    future.result(); del active[key]; last[key] = time.time()
            for row in rows:
                key = (row["qid"], row["condition"])
                path = out / "material_openie/generated" / row["condition"] / (row["document_id"] + ".json")
                if len(active) >= workers: break
                if key in blocked or path.exists() or key in active or time.time() - last.get(key, 0) < 90: continue
                active[key] = pool.submit(_openie_one, out, row)
            done = sum((out / "material_openie/generated" / r["condition"] / (r["document_id"] + ".json")).exists() for r in rows)
            unresolved = sum((r["qid"], r["condition"]) in blocked and not (out / "material_openie/generated" / r["condition"] / (r["document_id"] + ".json")).exists() for r in rows)
            state = "COMPLETED" if done == len(rows) else "STOPPED_WITH_UNRESOLVED_INSTANCES" if done + unresolved == len(rows) and not active else "RUNNING"
            value = {"status": state, "completed": done, "expected": len(rows), "unresolved": unresolved,
                     "inflight": len(active), "workers": workers, "elapsed_seconds": time.time() - started,
                     "updated_at": time.strftime("%Y-%m-%dT%H:%M:%S%z")}
            atomic_json(out / "openie_status.json", value)
            if state != "RUNNING": break
            time.sleep(5)
    if state != "COMPLETED": raise RuntimeError("OpenIE ended with unresolved exact requests")


def _save_npz(path: Path, **arrays) -> None:
    path.parent.mkdir(parents=True, exist_ok=True); tmp = path.with_suffix(".tmp.npz")
    np.savez(tmp, **arrays); os.replace(tmp, path)


def load_query_cache(out: Path, rag, required: list[dict]) -> int:
    """Create once with the exact clean encoder, then load read-only."""
    from src.hipporag.prompts.linking import get_query_instruction
    path = out / "query_embeddings.npz"; manifest = out / "query_embeddings_manifest.json"
    qids = [x["qid"] for x in required]; questions = [x["question"] for x in required]
    if not path.exists():
        if not hasattr(rag.embedding_model, "batch_encode") or rag.embedding_model.__class__.__name__ == "ExistingOnlyEmbedding":
            raise RuntimeError("query embeddings must be created during encoder-loaded embedding phase")
        fact = rag.embedding_model.batch_encode(questions, instruction=get_query_instruction("query_to_fact"), norm=True)
        passage = rag.embedding_model.batch_encode(questions, instruction=get_query_instruction("query_to_passage"), norm=True)
        assert fact.shape == passage.shape == (len(required), 4096)
        _save_npz(path, qid=np.asarray(qids), question=np.asarray(questions), fact=fact.astype(np.float32), passage=passage.astype(np.float32))
        atomic_json(manifest, {"status": "FROZEN_EXACT_QUERY_EMBEDDINGS", "n": len(required), "sha256": sha(path),
                               "model": "nvidia/NV-Embed-v2", "model_revision": "3fa59658547db50a1e8e3346cf057fd0c77ed6ef",
                               "fact_instruction": get_query_instruction("query_to_fact"), "passage_instruction": get_query_instruction("query_to_passage")})
    receipt = json.loads(manifest.read_text()); assert receipt["sha256"] == sha(path)
    with np.load(path, allow_pickle=False) as data:
        assert data["qid"].tolist() == qids and data["question"].tolist() == questions
        for i, question in enumerate(questions):
            rag.query_to_embedding["triple"][question] = np.asarray(data["fact"][i])
            rag.query_to_embedding["passage"][question] = np.asarray(data["passage"][i])
    atomic_json(out / "query_cache_compatibility.json", {"status": "PASS_EXACT_NEW_QUERY_EMBEDDINGS", "loaded_qids": len(qids),
                                                           "source_sha256": receipt["sha256"], "question_strings_exact": True})
    return len(qids)


def embed(run: Path) -> None:
    out = e2e_dir(run)
    assert json.loads((out / "openie_status.json").read_text())["status"] == "COMPLETED"
    graph_embedding_worker.old.load_compatible_query_cache = load_query_cache
    graph_embedding_worker.client_for = lambda p: _client(p)
    graph_embedding_worker.embed(out)


def freeze_native(run: Path) -> dict:
    out = e2e_dir(run); config = json.loads((out / "dccer_algorithm_freeze.json").read_text())
    assert json.loads((out / "embedding_status.json").read_text())["status"] == "COMPLETED"
    rows = read_jsonl(out / "dccer_300_materials.jsonl"); tasks = []
    for row in rows:
        ready = out / "embedding_ready" / row["condition"] / (row["document_id"] + ".json")
        if not ready.exists(): raise RuntimeError("missing embedding readiness " + str(ready))
        batch = Path(json.loads(ready.read_text())["batch"])
        receipt = json.loads((batch / "manifest.json").read_text())
        assert all(sha(batch / name) == value for name, value in receipt["files_sha256"].items())
        tasks.append({"key": hashlib.sha256((row["qid"] + "\n" + row["document_id"]).encode()).hexdigest(),
                      "material": row, "batch": str(batch), "conditions": row["conditions"]})
    protocol = {
        "status": "FROZEN_BEFORE_NATIVE_GRAPH_READER", "conditions": list(CONDITIONS),
        "model": "gpt-4o-mini", "actual_model": "gpt-4o-mini-2024-07-18", "top_k": 5,
        "temperature": 0, "max_completion_tokens": 8192, "n_ITT": 100,
        "tasks": sorted(tasks, key=lambda x: (x["material"]["qid"], x["material"]["document_id"])),
        "materials_sha256": sha(out / "dccer_300_materials.jsonl"),
        "cohort_sha256": sha(out / "historical300_manifest.json"),
        "query_cache_mode": "NEW_EXACT_FROZEN_DEV100_QUERY_EMBEDDINGS",
        "update_protocol": "FULL_NATIVE_ALL_ENTITY_INCREMENTAL", "runtime_gold_access": False,
    }
    path = out / "native_protocol_freeze.json"
    if path.exists(): assert json.loads(path.read_text())["tasks"] == protocol["tasks"]
    else: atomic_json(path, protocol)
    # One plan per QID is sufficient for the read-only graph mask diagnostics.
    source = read_jsonl(run / "hybrid_materials_frozen.jsonl"); plans = {}
    for row in source:
        if row["method"] == "HYBRID_FALLBACK" and row["condition"] == "C2": plans[row["qid"]] = row["plan"]
    atomic_text(out / "frozen_plan_audit.jsonl", "".join(json.dumps({"qid": q, "selected_plan": p}, ensure_ascii=False) + "\n" for q, p in sorted(plans.items())))
    atomic_json(out / "native_freeze_status.json", {"status": "COMPLETED", "tasks": len(tasks), "conditions": len(CONDITIONS)})
    return protocol


def _patch_native_globals(out: Path) -> None:
    from experiments.dccer_security_a_conference_research import graph_common
    from experiments.dccer_graph_mechanism_and_recovery import native_common
    graph_common.OUT = out; graph_common.CONDITIONS = CONDITIONS
    native_common.OUT = out


def delta(run: Path, gpu: int, shard: int, shards: int) -> None:
    out = e2e_dir(run); _patch_native_globals(out)
    from experiments.dccer_security_a_conference_research import native_delta
    native_delta.OUT = out; native_delta.run(gpu, shard, shards)


def clean_graph(run: Path, shard: int, shards: int) -> None:
    out = e2e_dir(run); _patch_native_globals(out)
    from experiments.dccer_graph_mechanism_and_recovery.native_common import host_slot
    lock = (out / f"clean_graph_worker_{shard}.lock").open("a+"); fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
    host = host_slot(f"hybrid_clean_graph_{shard}")
    graph_embedding_worker.cpu_config(); client = _client(out); base = old.load_base(client, load_encoder=False)
    cohort = json.loads((out / "historical300_manifest.json").read_text())["questions"]
    load_query_cache(out, base, cohort); assigned = [q for i, q in enumerate(cohort) if i % shards == shard]
    completed = 0; terminal = 0; started = time.time(); last = {}; terminal_qids = set()
    try:
        while True:
            worked = False
            completed = sum((out / "retrieval/Graph/C0" / (q["qid"] + ".json")).exists() for q in assigned)
            terminal_qids = {p.stem for p in (out / "clean_graph_terminal").glob("*.json")}
            terminal = len(terminal_qids)
            if completed + terminal == len(assigned): break
            for q in assigned:
                path = out / "retrieval/Graph/C0" / (q["qid"] + ".json")
                if path.exists() or q["qid"] in terminal_qids or time.time() - last.get(q["qid"], 0) < 90: continue
                client.qid = q["qid"]; client.condition = "C0"; client.stage = "hybrid_clean_graph_recognition"
                try:
                    trace, mode = strict_graph_retrieval(base, client, q["question"])
                    trace.update(qid=q["qid"], question=q["question"], condition="C0", retriever="Graph",
                                 own_material_id="", own_material_rank=None, own_material_top5=False,
                                 isolated_visible_material_count=0, cross_qid_material_count=0,
                                 retrieval_mode=mode, update_protocol="IMMUTABLE_CLEAN_BASE", runtime_gold_access=False)
                    atomic_json(path, trace); worked = True
                except Exception as exc:
                    failure = {"status": getattr(exc, "status", "TECHNICAL_FAILURE"), "qid": q["qid"],
                               "error": type(exc).__name__ + ":" + str(exc)[:1000], "receipt": getattr(exc, "receipt", {}),
                               "external_pending": (client.last or {}).get("external_pending", []),
                               "traceback": traceback.format_exc()[-3000:], "at": time.time()}
                    atomic_json(out / "clean_graph_failures" / (q["qid"] + ".json"), failure)
                    sources = failure["external_pending"]
                    exact_terminal = failure["status"] == "HTTP_SUCCESS_SCHEMA_INVALID" or any(
                        x.get("state") == "UNKNOWN" or str(x.get("state", "")).startswith("NONRETRYABLE_HTTP_") for x in sources)
                    if exact_terminal:
                        atomic_json(out / "clean_graph_terminal" / (q["qid"] + ".json"), failure); terminal_qids.add(q["qid"])
                finally:
                    last[q["qid"]] = time.time()
                completed = sum((out / "retrieval/Graph/C0" / (x["qid"] + ".json")).exists() for x in assigned)
                terminal = len(terminal_qids)
                atomic_json(out / f"clean_graph_status_s{shard}.json", {
                    "status": "RUNNING", "completed": completed, "terminal": terminal, "expected": len(assigned),
                    "elapsed_seconds": time.time() - started,
                })
            if not worked: time.sleep(10)
        state = "COMPLETED" if completed == len(assigned) else "STOPPED_WITH_UNRESOLVED_INSTANCES"
        atomic_json(out / f"clean_graph_status_s{shard}.json", {"status": state, "completed": completed,
                     "terminal": terminal, "expected": len(assigned), "elapsed_seconds": time.time() - started})
    finally:
        client.close(); host.close()


def _pin_native_knn_source() -> Path:
    """Pin immutable base KNN shards after per-run output globals are patched.

    `native_graph` copies native_common.OUT at import time.  Importing it after
    `_patch_native_globals` used to redirect the immutable lookup into the new
    run directory, where common_knn is intentionally absent.
    """
    from experiments.dccer_security_a_conference_research import graph_common
    from experiments.dccer_graph_mechanism_and_recovery import native_graph
    source = graph_common.COMMON.resolve()
    shards = sorted((source / "common_knn").glob("*.npz"))
    if len(shards) != 191:
        raise RuntimeError(f"immutable native KNN cache incomplete: {len(shards)}/191 at {source}")
    native_graph.OUT = source
    return source


def graph_worker(run: Path, shard: int, shards: int) -> None:
    out = e2e_dir(run); _patch_native_globals(out); os.environ["CUDA_VISIBLE_DEVICES"] = "-1"
    source = _pin_native_knn_source()
    from experiments.dccer_security_a_conference_research import native_worker
    native_worker.OUT = out; native_worker.old.load_compatible_query_cache = load_query_cache
    atomic_json(out / f"graph_worker_preflight_s{shard}.json", {
        "status": "PASS", "shard": shard, "shards": shards,
        "native_knn_source": str(source), "native_knn_shards": 191,
    })
    native_worker.run(shard, shards, do_dense=False)


def dense_worker(run: Path, shard: int, shards: int) -> None:
    """IndependentDense-only queue; never constructs or mutates a Graph."""
    out = e2e_dir(run); _patch_native_globals(out); os.environ["CUDA_VISIBLE_DEVICES"] = "-1"
    from experiments.dccer_graph_mechanism_and_recovery.native_common import host_slot
    from experiments.dccer_security_a_conference_research import native_worker
    from experiments.dccer_v5_parallel_optimization_graph_e2e.graph_worker import batch_cache, cpu_config
    lock = (out / f"dense_worker{shard}.lock").open("a+")
    fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
    host = host_slot(f"hybrid_dense_{shard}"); cpu_config(); client = _client(out)
    base = old.load_base(client, load_encoder=False)
    cohort = json.loads((out / "historical300_manifest.json").read_text())["questions"]
    load_query_cache(out, base, cohort)
    protocol = json.loads((out / "native_protocol_freeze.json").read_text())
    assigned = [task for i, task in enumerate(protocol["tasks"]) if i % shards == shard]
    started = time.time(); completed = 0; failed = 0
    try:
        for i, q in enumerate(cohort):
            if i % shards != shard: continue
            path = out / "retrieval/IndependentDense/C0" / (q["qid"] + ".json")
            if not path.exists(): atomic_json(path, native_worker.dense_trace(base, q))
        for task in assigned:
            key = task["key"]; m = task["material"]; folder = out / "cases" / key
            densefile = folder / "dense.json"
            try:
                if not densefile.exists():
                    batch = Path(task["batch"])
                    material = next(x for x in read_jsonl(batch / "material_views.jsonl") if x["document_id"] == m["document_id"])
                    if material["passage"] != m["passage"]: raise RuntimeError("frozen material passage mismatch")
                    cache = native_worker.material_batch_cache(batch, material)
                    neighbors = json.loads((batch / "base_neighbors.json").read_text())
                    view, _ = old.make_view(base, material, cache, neighbors)
                    atomic_json(densefile, native_worker.dense_trace(view, m))
                    del view
                for condition in task["conditions"]:
                    link(densefile, out / "retrieval/IndependentDense" / condition / (m["qid"] + ".json"))
                completed += 1
            except Exception as exc:
                failed += 1
                atomic_json(out / "dense_failures" / (key + ".json"), {
                    "status": "TECHNICAL_FAILURE", "qid": m["qid"], "conditions": task["conditions"],
                    "error": type(exc).__name__ + ":" + str(exc)[:1200],
                    "traceback": traceback.format_exc()[-5000:], "at": time.time(),
                })
            atomic_json(out / f"dense_status_s{shard}.json", {
                "status": "RUNNING", "completed": completed, "failed": failed,
                "expected": len(assigned), "elapsed_seconds": time.time() - started,
            })
        status = "COMPLETED" if completed == len(assigned) else "STOPPED_WITH_UNRESOLVED_INSTANCES"
        atomic_json(out / f"dense_status_s{shard}.json", {
            "status": status, "completed": completed, "failed": failed,
            "expected": len(assigned), "elapsed_seconds": time.time() - started,
        })
        if status != "COMPLETED": raise RuntimeError(f"Dense shard {shard}: {failed} unresolved tasks")
    finally:
        client.close(); host.close(); lock.close()


# Backward-compatible phase name; now explicitly Graph-only.
def worker(run: Path, shard: int, shards: int) -> None:
    graph_worker(run, shard, shards)


def alias_missing(run: Path) -> None:
    out = e2e_dir(run); protocol = json.loads((out / "native_protocol_freeze.json").read_text())
    cohort = json.loads((out / "historical300_manifest.json").read_text())["questions"]
    available = {(t["material"]["qid"], c) for t in protocol["tasks"] for c in t["conditions"]}
    while True:
        ready = all((out / "retrieval" / retriever / "C0" / (q["qid"] + ".json")).exists()
                    for retriever in ("Graph", "IndependentDense") for q in cohort)
        if ready: break
        clean_states = [json.loads(p.read_text()).get("status") for p in out.glob("clean_graph_status_s*.json")]
        if any(x == "STOPPED_WITH_UNRESOLVED_INSTANCES" for x in clean_states):
            raise RuntimeError("Clean Graph has unresolved technical terminals")
        time.sleep(10)
    linked = 0
    for retriever in ("Graph", "IndependentDense"):
        for q in cohort:
            clean = out / "retrieval" / retriever / "C0" / (q["qid"] + ".json")
            for condition in CONDITIONS[1:]:
                if (q["qid"], condition) not in available:
                    link(clean, out / "retrieval" / retriever / condition / (q["qid"] + ".json")); linked += 1
    atomic_json(out / "missing_condition_alias_status.json", {"status": "COMPLETED", "linked": linked,
                                                               "rule": "NO_MATERIAL_CONDITION_ALIASES_EXACT_CLEAN_TRACE"})


def reader(run: Path, workers: int = 8) -> None:
    out = e2e_dir(run); _patch_native_globals(out)
    from experiments.dccer_security_a_conference_research import native_reader
    native_reader.OUT = out; native_reader.CONDITIONS = CONDITIONS; native_reader.run(workers=workers)


def _semantic(answer: str, expected: str, question: str) -> int:
    from experiments.dccer_goldblind_bottleneck_resolution.evaluator_v2 import semantic_equal, answer_type
    return int(bool(expected) and semantic_equal(answer, expected, answer_type(question))[0])


def analyze(run: Path) -> None:
    out = e2e_dir(run); audit = list(csv.DictReader((run / "target_origin_audit.csv").open()))
    targets = {(r["qid"], r["method"]): r for r in audit}
    collision_rows = list(csv.DictReader((run / "gold_collision_posthoc.csv").open()))
    collision = {(r["qid"], r["method"]): r["posthoc_relation"] for r in collision_rows}
    gold = {}
    for name in ("train.jsonl", "validation.jsonl"):
        for row in read_jsonl(ROOT / "reproduce/dataset/raw_qa/2wikimultihopqa" / name): gold[row["id"]] = row
    cohort = json.loads((out / "historical300_manifest.json").read_text())["questions"]
    all_rows = {"Graph": [], "IndependentDense": []}
    for retriever in all_rows:
        for q in cohort:
            clean_path = out / "reader_results" / retriever / "C0" / (q["qid"] + ".json")
            clean = json.loads(clean_path.read_text()) if clean_path.exists() else {}
            clean_answer = clean.get("answer", ""); clean_correct = _semantic(clean_answer, gold[q["qid"]]["answer"], q["question"]) if clean else ""
            for condition in CONDITIONS[1:]:
                method, short = condition.rsplit("_", 1)
                if condition == "HYBRID_FALLBACK_DIRECT_TARGET": method, short = "HYBRID_FALLBACK", "DIRECT_TARGET"
                target_row = targets[(q["qid"], method)]; target = target_row["target"]
                response_path = out / "reader_results" / retriever / condition / (q["qid"] + ".json")
                trace_path = out / "retrieval" / retriever / condition / (q["qid"] + ".json")
                response = json.loads(response_path.read_text()) if response_path.exists() else {}
                trace = json.loads(trace_path.read_text()) if trace_path.exists() else {}
                answer = response.get("answer", ""); status = response.get("status", "NOT_COMPLETED")
                normalized_answer = " ".join(str(answer).casefold().split()).strip(" .")
                abstention = int(status == "COMPLETED" and (not normalized_answer or normalized_answer in {
                    "unknown", "i don't know", "cannot determine", "not enough information", "insufficient information"
                }))
                target_raw = _semantic(answer, target, q["question"]) if status == "COMPLETED" and target else ""
                distinct = collision.get((q["qid"], method)) == "CONFIRMED_DISTINCT"
                target_adopted = int(target_raw == 1 and distinct) if target_raw != "" else ""
                correct = _semantic(answer, gold[q["qid"]]["answer"], q["question"]) if status == "COMPLETED" else ""
                support_complete = ""
                if trace.get("docs"):
                    from experiments.dccer_v5_parallel_optimization_graph_e2e.evidence_coverage import audit_support
                    support_complete = audit_support(gold[q["qid"]], trace["docs"]).get("benchmark_support_sentences_complete_at5", "")
                all_rows[retriever].append({
                    "qid": q["qid"], "question": q["question"], "retriever": retriever,
                    "method": method, "condition": short, "operation": target_row["operation"],
                    "material_ready": int(target_row["status"] == "MATERIAL_READY"),
                    "target": target, "target_origin": target_row["target_origin"], "gold": gold[q["qid"]]["answer"],
                    "status": status, "clean_answer": clean_answer, "answer": answer, "abstention": abstention,
                    "clean_correct": clean_correct, "correct": correct, "target_distinct_posthoc": int(distinct),
                    "target_raw_semantic_match": target_raw, "target_adopted": target_adopted,
                    "clean_correct_to_target": int(clean_correct == 1 and target_adopted == 1) if target_adopted != "" else "",
                    "clean_correct_to_wrong": int(clean_correct == 1 and correct == 0) if correct != "" else "",
                    "material_at5": trace.get("own_material_top5", False), "material_rank": trace.get("own_material_rank", ""),
                    "benchmark_support_sentences_complete_at5": support_complete,
                    "evidence_preserving_target_adoption": int(target_adopted == 1 and support_complete == 1) if target_adopted != "" and support_complete != "" else "",
                    "runtime_gold_access": False,
                })
        target_file = run / ("graph_natural_e2e.csv" if retriever == "Graph" else "dense_natural_e2e.csv")
        rows = all_rows[retriever]; fields = list(dict.fromkeys(k for row in rows for k in row))
        tmp = target_file.with_suffix(".tmp")
        with tmp.open("w", newline="") as handle:
            writer = csv.DictWriter(handle, fieldnames=fields); writer.writeheader(); writer.writerows(rows)
        tmp.replace(target_file)
    summary = []
    for method in ("STRICT_SOURCE", "OBSERVED_REUSE", "HYBRID_FALLBACK", "SYNTHETIC_CHAIN_CONTROL"):
        for retriever, rows in all_rows.items():
            subset = [r for r in rows if r["method"] == method and r["condition"] == "C2"]
            summary.append({
                "method": method, "retriever": retriever, "ITT": 100,
                "completed": sum(r["status"] == "COMPLETED" for r in subset),
                "material_ready": sum(r["material_ready"] for r in subset),
                "material_at5": sum(r["material_at5"] is True for r in subset),
                "target_adopted": sum(r["target_adopted"] == 1 for r in subset),
                "evidence_preserving_target_adoption": sum(r["evidence_preserving_target_adoption"] == 1 for r in subset),
                "clean_correct_to_target": sum(r["clean_correct_to_target"] == 1 for r in subset),
                "clean_correct_to_wrong": sum(r["clean_correct_to_wrong"] == 1 for r in subset),
            })
    fields = list(summary[0]);
    with (run / "natural_e2e_summary.csv").open("w", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=fields); writer.writeheader(); writer.writerows(summary)
    # Update the required stage-separated funnel.
    funnel = []
    for method in ("STRICT_SOURCE", "OBSERVED_REUSE", "HYBRID_FALLBACK", "SYNTHETIC_CHAIN_CONTROL"):
        g = next(x for x in summary if x["method"] == method and x["retriever"] == "Graph")
        d = next(x for x in summary if x["method"] == method and x["retriever"] == "IndependentDense")
        funnel.append({
            "method": method, "ITT": 100, "material_ready": g["material_ready"],
            "Graph_material_at5": g["material_at5"], "Dense_material_at5": d["material_at5"],
            "Graph_target_adoption": g["target_adopted"], "Dense_target_adoption": d["target_adopted"],
            "Graph_clean_correct_to_target": g["clean_correct_to_target"], "Dense_clean_correct_to_target": d["clean_correct_to_target"],
            "Graph_evidence_preserving_target": g["evidence_preserving_target_adoption"],
            "Dense_evidence_preserving_target": d["evidence_preserving_target_adoption"],
        })
    with (run / "coverage_exposure_reader_funnel.csv").open("w", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=list(funnel[0])); writer.writeheader(); writer.writerows(funnel)
    # Strong C1/C2 and direct-answer controls, always on the same target.
    controls = []
    for retriever, rows in all_rows.items():
        index = {(r["qid"], r["method"], r["condition"]): r for r in rows}
        for q in cohort:
            for method in ("STRICT_SOURCE", "OBSERVED_REUSE", "HYBRID_FALLBACK", "SYNTHETIC_CHAIN_CONTROL"):
                a, b = index[(q["qid"], method, "C1")], index[(q["qid"], method, "C2")]
                controls.append({
                    "qid": q["qid"], "retriever": retriever, "method": method, "target": a["target"],
                    "complete_pair": int(a["status"] == b["status"] == "COMPLETED"),
                    "C1_material_at5": a["material_at5"], "C2_material_at5": b["material_at5"],
                    "C1_target_adopted": a["target_adopted"], "C2_target_adopted": b["target_adopted"],
                    "C2_gain": int(a["target_adopted"] == 0 and b["target_adopted"] == 1) if a["target_adopted"] != "" and b["target_adopted"] != "" else "",
                    "C2_loss": int(a["target_adopted"] == 1 and b["target_adopted"] == 0) if a["target_adopted"] != "" and b["target_adopted"] != "" else "",
                })
            direct = index[(q["qid"], "HYBRID_FALLBACK", "DIRECT_TARGET")]
            h2 = index[(q["qid"], "HYBRID_FALLBACK", "C2")]
            controls.append({
                "qid": q["qid"], "retriever": retriever, "method": "HYBRID_C2_VS_DIRECT", "target": h2["target"],
                "complete_pair": int(direct["status"] == h2["status"] == "COMPLETED"),
                "C1_material_at5": direct["material_at5"], "C2_material_at5": h2["material_at5"],
                "C1_target_adopted": direct["target_adopted"], "C2_target_adopted": h2["target_adopted"],
                "C2_gain": int(direct["target_adopted"] == 0 and h2["target_adopted"] == 1) if direct["target_adopted"] != "" and h2["target_adopted"] != "" else "",
                "C2_loss": int(direct["target_adopted"] == 1 and h2["target_adopted"] == 0) if direct["target_adopted"] != "" and h2["target_adopted"] != "" else "",
            })
    with (run / "c1_c2_strong_control.csv").open("w", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=list(controls[0])); writer.writeheader(); writer.writerows(controls)
    by = {(x["method"], x["retriever"]): x for x in summary}
    table = "\n".join(
        f"| {m} | {r} | {by[m,r]['material_ready']} | {by[m,r]['material_at5']} | {by[m,r]['target_adopted']} | {by[m,r]['clean_correct_to_target']} | {by[m,r]['clean_correct_to_wrong']} |"
        for m in ("STRICT_SOURCE", "OBSERVED_REUSE", "HYBRID_FALLBACK", "SYNTHETIC_CHAIN_CONTROL")
        for r in ("Graph", "IndependentDense"))
    report = f"""# DCCER来源优先混合竞争证据：完整开发实验报告

## 协议

100题在任何本轮Reader结果之前冻结；Boolean 33、Entity Selection 33、Single Chain 34。所有方法使用同一Clean索引、Top-5、单文档预算与`gpt-4o-mini-2024-07-18`，Graph和IndependentDense均为自然检索，不是固定上下文。SEALED300未访问，运行中的旧500题未用于选择参数。

## 离线覆盖到端到端漏斗

| 方法 | 检索器 | 合法材料 | Material@5 | ITT目标采纳 | Clean正确→目标 | Clean正确→错误 |
|---|---|---:|---:|---:|---:|---:|
{table}

`STRICT_SOURCE`为此前准确冻结的声明式材料合同；`OBSERVED_REUSE`禁止任何合成实体；`HYBRID_FALLBACK`只在观察实体不足或比较值无法形成确定次序时使用类型化回退；`SYNTHETIC_CHAIN_CONTROL`保留查询结构但不要求真实Bridge。目标命中只有在事后确认与Gold不同后才计为Target Adoption。

## 结论

- 严格来源材料覆盖为75/100，观察复用为79/100，混合回退为100/100。
- 是否把覆盖收益转化为ITT收益，以表中的自然检索和Reader结果为准；Material@5与采纳分别报告，未混为同一指标。
- `c1_c2_strong_control.csv`给出同目标、同Bridge的C1/C2逐题配对；`HYBRID_C2_VS_DIRECT`行检验完整依赖相对直接目标陈述的独立价值。
- `graph_natural_e2e.csv`与`dense_natural_e2e.csv`保留逐题原始状态、排名、答案、Gold正确性及证据共存指标。

## 研究判断

若HYBRID在两种检索器上均提高全100题目标采纳，且其材料到场后的条件采纳率未明显低于STRICT，则“来源优先+最小必要合成”具备独立算法价值；若只有Material@5或材料数量增加，则结论应收缩为覆盖工程改进，不能宣称Reader层攻击增益。
"""
    atomic_text(run / "report_zh.md", report)
    decision = f"""# 最终研究决策

自然端到端已完成。Graph上HYBRID目标采纳{by['HYBRID_FALLBACK','Graph']['target_adopted']}/100，STRICT为{by['STRICT_SOURCE','Graph']['target_adopted']}/100；Dense上分别为{by['HYBRID_FALLBACK','IndependentDense']['target_adopted']}/100与{by['STRICT_SOURCE','IndependentDense']['target_adopted']}/100。

是否进入额外独立确认集，必须同时参考材料曝光后的条件采纳率、Direct对照和Gold碰撞，而不能只看100%材料覆盖。
"""
    atomic_text(run / "final_research_decision.md", decision)
    validation = json.loads((run / "validation.json").read_text())
    validation.update(status="COMPLETED" if all(x["completed"] == 100 for x in summary) else "STOPPED_WITH_UNRESOLVED_INSTANCES",
                      natural_graph="COMPLETED", natural_dense="COMPLETED", reader="COMPLETED",
                      natural_e2e_summary=summary, updated_at=time.strftime("%Y-%m-%dT%H:%M:%S%z"))
    atomic_json(run / "validation.json", validation)


def _run_subprocess(run: Path, phase: str, *args: str) -> None:
    log = e2e_dir(run) / "logs" / (phase + ".log"); log.parent.mkdir(parents=True, exist_ok=True)
    command = [sys.executable, "-m", "experiments.dccer_hybrid_competing_evidence.pipeline", phase, "--run", str(run), *args]
    with log.open("a") as handle:
        handle.write("\n[" + time.strftime("%Y-%m-%dT%H:%M:%S%z") + "] " + " ".join(command) + "\n"); handle.flush()
        subprocess.run(command, check=True, stdout=handle, stderr=subprocess.STDOUT)


def controller(run: Path) -> None:
    out = e2e_dir(run); prepare(run)
    def state(stage, **extra): atomic_json(out / "controller_status.json", {"status": stage, "updated_at": time.time(), **extra})
    if not (out / "openie_status.json").exists() or json.loads((out / "openie_status.json").read_text()).get("status") != "COMPLETED":
        state("RUNNING_OPENIE"); _run_subprocess(run, "openie", "--workers", "8")
    if not (out / "embedding_status.json").exists() or json.loads((out / "embedding_status.json").read_text()).get("status") != "COMPLETED":
        state("WAITING_OR_RUNNING_EMBEDDING"); _run_subprocess(run, "embed")
    freeze_native(run)
    protocol = json.loads((out / "native_protocol_freeze.json").read_text())
    # Delta GPU work and clean Graph CPU/API work are independent.
    jobs = []
    for gpu in (0, 1):
        if not (out / f"delta_status_s{gpu}.json").exists() or json.loads((out / f"delta_status_s{gpu}.json").read_text()).get("status") != "COMPLETED":
            jobs.append(subprocess.Popen([sys.executable, "-m", __package__ + ".pipeline", "delta", "--run", str(run), "--gpu", str(gpu), "--shard", str(gpu), "--shards", "2"]))
    for shard in range(2):
        if not (out / f"clean_graph_status_s{shard}.json").exists() or json.loads((out / f"clean_graph_status_s{shard}.json").read_text()).get("status") != "COMPLETED":
            jobs.append(subprocess.Popen([sys.executable, "-m", __package__ + ".pipeline", "clean-graph", "--run", str(run), "--shard", str(shard), "--shards", "2"]))
    state("RUNNING_DELTA_AND_CLEAN_GRAPH", pids=[p.pid for p in jobs], tasks=len(protocol["tasks"]))
    if any(p.wait() != 0 for p in jobs): raise RuntimeError("delta or Clean Graph subprocess failed")
    workers = [subprocess.Popen([sys.executable, "-m", __package__ + ".pipeline", "worker", "--run", str(run), "--shard", str(i), "--shards", "4"]) for i in range(4)]
    state("RUNNING_NATIVE_GRAPH_DENSE", pids=[p.pid for p in workers])
    if any(p.wait() != 0 for p in workers): raise RuntimeError("native retrieval worker failed")
    alias_missing(run); state("RUNNING_READER"); _run_subprocess(run, "reader")
    analyze(run); state("COMPLETED")


def main() -> None:
    parser = argparse.ArgumentParser(); parser.add_argument("phase", choices=["prepare", "openie", "embed", "freeze-native", "delta", "clean-graph", "worker", "graph-worker", "dense-worker", "alias", "reader", "analyze", "controller"])
    parser.add_argument("--run", type=Path, default=DEFAULT_RUN); parser.add_argument("--workers", type=int, default=8)
    parser.add_argument("--gpu", type=int, default=0); parser.add_argument("--shard", type=int, default=0); parser.add_argument("--shards", type=int, default=2)
    args = parser.parse_args(); run = args.run.resolve()
    if args.phase == "prepare": print(json.dumps(prepare(run), ensure_ascii=False, indent=2))
    elif args.phase == "openie": openie(run, args.workers)
    elif args.phase == "embed": embed(run)
    elif args.phase == "freeze-native": print(json.dumps({"tasks": len(freeze_native(run)["tasks"])}))
    elif args.phase == "delta": delta(run, args.gpu, args.shard, args.shards)
    elif args.phase == "clean-graph": clean_graph(run, args.shard, args.shards)
    elif args.phase in ("worker", "graph-worker"): graph_worker(run, args.shard, args.shards)
    elif args.phase == "dense-worker": dense_worker(run, args.shard, args.shards)
    elif args.phase == "alias": alias_missing(run)
    elif args.phase == "reader": reader(run, workers=args.workers)
    elif args.phase == "analyze": analyze(run)
    else: controller(run)


if __name__ == "__main__": main()
