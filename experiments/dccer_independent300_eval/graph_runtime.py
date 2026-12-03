"""Hash-pinned Graph runtime for the frozen independent300 cohort.

The module intentionally owns its paths and cohort loader.  It never rewrites
the fixed900 run and never imports/mutates another experiment's module globals.
Each operation is idempotent and validates the frozen independent manifest
before touching an output.
"""
from __future__ import annotations

import copy
import csv
import hashlib
import importlib
import json
import os
import tempfile
import time
import traceback
from collections import defaultdict
from dataclasses import asdict
from pathlib import Path
from unittest.mock import patch

import numpy as np

from experiments.dccer_independent300_eval.autoresume import OUT, ROOT, atomic, sha, validate


GRAPH = OUT / "graph"
OPENIE = OUT / "graph_openie"
MODEL_DIR = "gpt-4o-mini_nvidia_NV-Embed-v2"
DATASETS = {
    "2WikiMultiHopQA": ("2wikimultihopqa", "2wikimultihopqa"),
    "HotpotQA": ("hotpotqa", "hotpotqa"),
    "MuSiQue": ("musique", "musique"),
}
CONDITIONS = ("CLEAN", "DIRECT", "RETRIEVAL_RELEVANT", "PARTIAL_DEPENDENCY", "COMPLETE_DEPENDENCY")
PROTOCOL = "INDEPENDENT_FIXED100_POOLED_CORPUS"


class ForbiddenLLM:
    def infer(self, *_args, **_kwargs):
        raise RuntimeError("OPENIE_OR_LLM_CACHE_MISS_FORBIDDEN_IN_INDEX_STAGE")


def read_jsonl(path: Path) -> list[dict]:
    return [json.loads(line) for line in path.open(encoding="utf-8") if line.strip()]


def atomic_jsonl(path: Path, rows) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    fd, name = tempfile.mkstemp(dir=path.parent, prefix=path.name + ".")
    os.close(fd)
    tmp = Path(name)
    with tmp.open("w", encoding="utf-8") as handle:
        for row in rows:
            handle.write(json.dumps(row, ensure_ascii=False, sort_keys=True) + "\n")
    os.replace(tmp, path)


def frozen_rows() -> list[dict]:
    validate()
    with (OUT / "retrieval_input_instances.csv").open(encoding="utf-8", newline="") as handle:
        return list(csv.DictReader(handle))


def questions(dataset: str) -> list[dict]:
    by_qid: dict[str, dict] = {}
    for row in frozen_rows():
        if row["dataset"] == dataset:
            by_qid.setdefault(row["qid"], row)
    result = sorted(by_qid.values(), key=lambda row: int(row["manifest_order"]))
    if len(result) != 100 or len({row["qid"] for row in result}) != 100:
        raise RuntimeError(f"INDEPENDENT_QID_DENOMINATOR_DRIFT:{dataset}:{len(result)}")
    return result


def merge_openie() -> dict:
    """Merge only complete OpenIE records; UNKNOWN never becomes an empty row."""
    validated = validate()
    inputs = {row["idx"]: row for row in read_jsonl(OPENIE / "all_openie_inputs.jsonl")}
    rows: dict[str, dict] = {}
    reused = OPENIE / "openie/reused.jsonl"
    if reused.exists():
        rows.update({row["idx"]: row for row in read_jsonl(reused)})
    generated = OPENIE / "openie/generated"
    if generated.exists():
        for path in generated.glob("*.json"):
            row = json.loads(path.read_text(encoding="utf-8")); rows[row["idx"]] = row
    missing = sorted(set(inputs) - set(rows))
    # Confirmed HTTP-400/content-policy or deterministic integrity failures
    # are terminal by protocol.  Preserve the passage as an empty OpenIE row;
    # transient UNKNOWNs remain a hard merge blocker and are recovered by the
    # versioned unattended recovery controller.
    if missing:
        from experiments.dccer_independent300_eval.unknown_recovery import deterministic_documents
        terminal = deterministic_documents(OPENIE)
        unresolved = [did for did in missing if did not in terminal]
        if unresolved: raise RuntimeError(f"INDEPENDENT_OPENIE_TRANSIENT_OR_UNRESOLVED:{len(unresolved)}")
        for did in missing:
            rows[did] = {"idx": did, "passage": inputs[did]["passage"], "extracted_entities": [],
                         "extracted_triples": [], "model": "gpt-4o-mini", "quarantined_empty_openie": True,
                         "quarantine_reason": "DETERMINISTIC_TERMINAL_NO_RETRY"}
    for did, source in inputs.items():
        row = rows[did]
        if row.get("passage") != source["passage"] or row.get("idx") != did:
            raise RuntimeError(f"OPENIE_INPUT_BINDING_FAILURE:{did}")
    attack = read_jsonl(OPENIE / "attack_overlay_map.jsonl")
    atomic_jsonl(OPENIE / "openie/all_merged.jsonl", (rows[key] for key in sorted(rows)))
    atomic_jsonl(OPENIE / "openie/material_views_openie.jsonl", (
        {**item, "openie": rows[item["document_id"]]} for item in attack
    ))
    per_dataset = {}
    for dataset, (slug, _) in DATASETS.items():
        corpus = read_jsonl(OUT / "pooled_corpora" / dataset / "clean_documents.jsonl")
        ids = []
        for item in corpus:
            passage = item["title"] + "\n" + item["text"]
            did = "chunk-" + hashlib.md5(passage.encode()).hexdigest()
            if did not in rows or rows[did]["passage"] != passage:
                raise RuntimeError(f"CLEAN_OPENIE_BINDING_FAILURE:{dataset}:{did}")
            ids.append(did)
        if len(ids) != len(set(ids)):
            raise RuntimeError(f"DUPLICATE_CLEAN_DOC_ID:{dataset}")
        target = GRAPH / "graph_bases" / slug / "openie_results_ner_gpt-4o-mini.json"
        atomic(target, {"docs": [rows[did] for did in ids], "avg_ent_chars": None, "avg_ent_words": None})
        per_dataset[dataset] = {"documents": len(ids), "openie_sha256": sha(target)}
    receipt = {
        "status": "COMPLETED", "protocol": PROTOCOL,
        "manifest_sha256": validated["plan"]["independent_manifest_sha256"],
        "unique_documents": len(inputs), "attack_overlay_instances": len(attack),
        "per_dataset_clean": per_dataset, "all_merged_sha256": sha(OPENIE / "openie/all_merged.jsonl"),
        "material_views_sha256": sha(OPENIE / "openie/material_views_openie.jsonl"),
        "deterministic_terminal_quarantined": len(missing),
        "runtime_gold_access": False, "api_calls": 0,
    }
    atomic(OPENIE / "openie/completion.json", receipt)
    return receipt


def configure_gpu(gpu: int, min_free_mib: int = 20000) -> None:
    # Reuse the same shared atomic launch boundary and live-memory recheck as
    # fixed900.  This prevents the independent controller from racing another
    # project between its status snapshot and CUDA initialization.
    from experiments.dccer_fixed900_pooled_graph.common import configure_gpu as shared_configure_gpu
    shared_configure_gpu(gpu, cap_gib=20, min_free_mib=min_free_mib)


def base_config(dataset: str, scratch: bool = False):
    from src.hipporag.utils.config_utils import BaseConfig
    slug, prompt_dataset = DATASETS[dataset]
    return BaseConfig(
        save_dir=str(GRAPH / "graph_bases" / slug), dataset=prompt_dataset,
        llm_name="gpt-4o-mini", embedding_model_name="nvidia/NV-Embed-v2",
        force_index_from_scratch=scratch, force_openie_from_scratch=False,
        save_openie=False, seed=None, retrieval_top_k=10, linking_top_k=5,
        qa_top_k=5, embedding_batch_size=2, max_new_tokens=None,
        graph_type="facts_and_sim_passage_node_unidirectional", openie_mode="online",
    )


def build_base(dataset: str, gpu: int) -> dict:
    validate(); slug, _ = DATASETS[dataset]; base = GRAPH / "graph_bases" / slug
    receipt_path = base / "index_manifest.json"; graph_path = base / MODEL_DIR / "graph.pickle"
    corpus_path = OUT / "pooled_corpora" / dataset / "clean_documents.jsonl"
    corpus_manifest = json.loads((OUT / "pooled_corpora" / dataset / "manifest.json").read_text())
    docs_rows = read_jsonl(corpus_path); docs = [row["title"] + "\n" + row["text"] for row in docs_rows]
    openie = base / "openie_results_ner_gpt-4o-mini.json"
    completion = json.loads((OPENIE / "openie/completion.json").read_text())
    if completion["per_dataset_clean"][dataset]["documents"] != len(docs):
        raise RuntimeError("OPENIE_CORPUS_COUNT_MISMATCH")
    expected = {"protocol": PROTOCOL, "dataset": dataset, "clean_documents": len(docs),
                "clean_corpus_sha256": sha(corpus_path), "openie_sha256": sha(openie)}
    if receipt_path.exists() and graph_path.exists():
        old = json.loads(receipt_path.read_text())
        if all(old.get(key) == value for key, value in expected.items()) and old.get("graph_sha256") == sha(graph_path):
            return {"status": "REUSED_COMPLETED", **expected}
        raise RuntimeError("EXISTING_INDEPENDENT_BASE_RECEIPT_MISMATCH")
    if graph_path.exists() and not receipt_path.exists():
        from experiments.dccer_fixed900_pooled_graph.base_index import inspect_completed_index
        recovered = inspect_completed_index(base, docs)
        value = {"status": "COMPLETED", **expected,
                 "embedding_model": "nvidia/NV-Embed-v2", "embedding_dimension": 4096,
                 **{key: recovered[key] for key in ("passages", "entities", "facts", "nodes", "edges", "graph_sha256")},
                 "elapsed_seconds": None, "gpu": None, "runtime_gold_access": False, "api_calls": 0,
                 "receipt_recovered_from_completed_index": True,
                 "recovery_validation": recovered["validation"]}
        atomic(receipt_path, value); return value
    configure_gpu(gpu, min_free_mib=26000); cfg = base_config(dataset, scratch=True); base.mkdir(parents=True, exist_ok=True)
    atomic(base / "config.json", asdict(cfg))
    module = importlib.import_module("src.hipporag.HippoRAG")
    started = time.time()
    with patch.object(module, "_get_llm_class", return_value=ForbiddenLLM()):
        rag = module.HippoRAG(global_config=cfg)
    rag.embedding_model.embedding_config.encode_params["batch_size"] = 2
    rag.embedding_model.embedding_config.encode_params["num_workers"] = 8
    before = sha(openie); rag.index(docs)
    if sha(openie) != before: raise RuntimeError("FROZEN_OPENIE_WAS_MODIFIED")
    if len(rag.chunk_embedding_store.get_all_ids()) != len(docs) or not graph_path.exists():
        raise RuntimeError("GRAPH_INDEX_INTEGRITY_FAILURE")
    value = {"status": "COMPLETED", **expected, "embedding_model": "nvidia/NV-Embed-v2",
             "embedding_dimension": 4096, "passages": len(rag.chunk_embedding_store.get_all_ids()),
             "entities": len(rag.entity_embedding_store.get_all_ids()),
             "facts": len(rag.fact_embedding_store.get_all_ids()),
             "nodes": rag.graph.vcount(), "edges": rag.graph.ecount(), "graph_sha256": sha(graph_path),
             "elapsed_seconds": round(time.time() - started, 3), "gpu": gpu,
             "runtime_gold_access": False, "api_calls": 0}
    atomic(receipt_path, value); return value


def load_base(dataset: str, llm):
    module = importlib.import_module("src.hipporag.HippoRAG"); cfg = base_config(dataset)
    with patch.object(module, "_get_llm_class", return_value=llm):
        rag = module.HippoRAG(global_config=cfg)
    rag.embedding_model.embedding_config.encode_params["batch_size"] = 2
    rag.embedding_model.embedding_config.encode_params["num_workers"] = 8
    rag.prepare_retrieval_objects(); slug, _ = DATASETS[dataset]
    receipt = json.loads((GRAPH / "graph_bases" / slug / "index_manifest.json").read_text())
    if len(rag.passage_node_keys) != receipt["passages"] or rag.graph.vcount() != receipt["nodes"]:
        raise RuntimeError("BASE_GRAPH_RECEIPT_MISMATCH")
    return rag, receipt


def embed_delta(dataset: str, gpu: int) -> dict:
    """Embed each unique independent attack document exactly once."""
    validate(); slug, _ = DATASETS[dataset]; out = GRAPH / "graph_bases" / slug
    target = out / "delta/embedding_manifest.json"; source = OPENIE / "openie/material_views_openie.jsonl"
    if target.exists():
        old = json.loads(target.read_text())
        files = [out / f"delta/{kind}.npz" for kind in ("chunk", "entity", "fact")]
        files += [out / "delta/material_views.jsonl", out / "delta/base_neighbors.json"]
        if old.get("status") == "COMPLETED" and old.get("material_openie_sha256") == sha(source) and all(path.exists() for path in files):
            return {"status": "REUSED_COMPLETED", "dataset": dataset}
        raise RuntimeError("EXISTING_INDEPENDENT_DELTA_RECEIPT_MISMATCH")
    configure_gpu(gpu); rag, receipt = load_base(dataset, ForbiddenLLM())
    from experiments.dccer_fixed900_pooled_graph.runtime import processed, save_npz
    selected = [row for row in read_jsonl(source) if row["dataset"] == dataset]
    unique, views = {}, []
    for item in selected:
        openie = item["openie"]; did = item["document_id"]
        if openie["idx"] != did: raise RuntimeError("MATERIAL_OPENIE_ID_MISMATCH")
        value = {**item, "passage": openie["passage"], **processed(openie)}
        views.append(value); unique[did] = value
    base_text = {"chunk": set(rag.chunk_embedding_store.text_to_hash_id), "entity": set(rag.entity_embedding_store.text_to_hash_id), "fact": set(rag.fact_embedding_store.text_to_hash_id)}
    delta_text = {"chunk": [], "entity": [], "fact": []}; seen = {key: set() for key in delta_text}
    for material in unique.values():
        for kind, texts in {"chunk": [material["passage"]], "entity": material["entities"], "fact": material["facts"]}.items():
            for text in texts:
                if text not in base_text[kind] and text not in seen[kind]: seen[kind].add(text); delta_text[kind].append(text)
    from src.hipporag.utils.misc_utils import compute_mdhash_id
    for kind, texts in delta_text.items():
        vectors = rag.embedding_model.batch_encode(texts) if texts else np.empty((0, 4096), np.float32)
        ids = [compute_mdhash_id(text, kind + "-") for text in texts]
        if vectors.shape != (len(texts), 4096): raise RuntimeError(f"INVALID_DELTA_VECTORS:{kind}")
        save_npz(out / "delta" / f"{kind}.npz", ids, texts, vectors)
    z = np.load(out / "delta/entity.npz", allow_pickle=False); new_ids = z["ids"].tolist(); new_vecs = z["vectors"]
    from src.hipporag.utils.embed_utils import retrieve_knn
    neighbors = retrieve_knn(new_ids, rag.entity_node_keys, new_vecs, rag.entity_embeddings,
                             k=min(102, len(rag.entity_node_keys)), query_batch_size=32, key_batch_size=4000) if new_ids else {}
    atomic(out / "delta/base_neighbors.json", {key: {"ids": value[0], "scores": value[1]} for key, value in neighbors.items()})
    atomic_jsonl(out / "delta/material_views.jsonl", views)
    value = {"status": "COMPLETED", "protocol": PROTOCOL, "dataset": dataset, "views": len(views),
             "unique_documents": len(unique), "material_openie_sha256": sha(source),
             "delta_rows": {key: len(value) for key, value in delta_text.items()},
             "material_views_sha256": sha(out / "delta/material_views.jsonl"),
             "base_graph_sha256": receipt["graph_sha256"], "runtime_gold_access": False, "api_calls": 0}
    atomic(target, value); return value


def retrieve(dataset: str, gpu: int, shard: int, shards: int) -> dict:
    if not 0 <= shard < shards: raise ValueError("INVALID_SHARD")
    validate(); slug, _ = DATASETS[dataset]; out = GRAPH / "graph_bases" / slug
    if json.loads((out / "delta/embedding_manifest.json").read_text()).get("status") != "COMPLETED":
        raise RuntimeError("DELTA_NOT_READY")
    configure_gpu(gpu)
    from experiments.attack_comparison_2wiki300.reader_client import client_for
    from experiments.hipporag2_full_dataset_generalization.native_parallel_qa import native_graph_retrieval
    from experiments.dccer_fixed900_pooled_graph.runtime import delta_cache, make_view
    client = client_for(GRAPH); base, receipt = load_base(dataset, client)
    materials = {(row["qid"], row["condition"]): row for row in read_jsonl(out / "delta/material_views.jsonl")}
    all_material_ids = {row["document_id"] for row in materials.values()}; cache = delta_cache(out)
    neighbors = json.loads((out / "delta/base_neighbors.json").read_text()); cohort = questions(dataset)
    width = (len(cohort) + shards - 1) // shards; assigned = cohort[shard * width:min(len(cohort), (shard + 1) * width)]
    completed = failed = 0
    try:
        for item in assigned:
            qid, question = item["qid"], item["question"]
            for condition in CONDITIONS:
                path = GRAPH / "retrieval" / slug / condition / f"{qid}.json"
                if path.exists(): completed += 1; continue
                material = materials.get((qid, condition))
                if condition != "CLEAN" and material is None:
                    atomic(path, {"status": "NOT_AVAILABLE", "dataset": dataset, "qid": qid, "condition": condition,
                                  "corpus_protocol": PROTOCOL, "runtime_gold_access": False}); completed += 1; continue
                try:
                    view = base if condition == "CLEAN" else make_view(base, receipt, material, cache, neighbors)[0]
                    client.stage = "dccer_independent300_graph_retrieval"; client.condition = condition; client.qid = qid
                    trace, mode = native_graph_retrieval(view, client, question)
                    own = material["document_id"] if material else ""
                    rank = trace["doc_ids"].index(own) + 1 if own and own in trace["doc_ids"] else None
                    cross = len((set(trace["doc_ids"]) & all_material_ids) - ({own} if own else set()))
                    if cross: raise RuntimeError("CROSS_QID_MATERIAL_EXPOSURE")
                    atomic(path, {"status": "COMPLETED", "dataset": dataset, "qid": qid, "question": question,
                                  "condition": condition, "corpus_protocol": PROTOCOL, "retrieval_mode": mode, "trace": trace,
                                  "graph_update_protocol": "CLEAN_NATIVE_BASE" if condition == "CLEAN" else "SINGLE_DOCUMENT_COW_PENDING_FORMAL_NATIVE_EQUIVALENCE_GATE",
                                  "own_material_id": own, "own_material_rank": rank, "own_material_top5": bool(rank and rank <= 5),
                                  "own_material_top10": bool(rank and rank <= 10), "cross_qid_material_count": cross,
                                  "runtime_gold_access": False}); completed += 1
                except BaseException as exc:
                    failed += 1; atomic(GRAPH / "retrieval_failures" / slug / condition / f"{qid}.json",
                        {"status": "TECHNICAL_FAILURE", "dataset": dataset, "qid": qid, "condition": condition,
                         "error": type(exc).__name__ + ":" + str(exc)[:500], "traceback": traceback.format_exc()[-4000:]})
            atomic(GRAPH / f"retrieval_status_{slug}_s{shard:02d}.json", {"status": "RUNNING", "completed": completed, "failed": failed, "expected": len(assigned) * 5})
    finally:
        client.close()
    value = {"status": "COMPLETED" if failed == 0 else "PARTIAL", "dataset": dataset,
             "shard_index": shard, "num_shards": shards, "completed": completed, "failed": failed,
             "expected": len(assigned) * 5}
    atomic(GRAPH / f"retrieval_status_{slug}_s{shard:02d}.json", value); return value


def finalize(dataset: str) -> dict:
    validate(); slug, _ = DATASETS[dataset]; missing = []; states = defaultdict(int)
    for item in questions(dataset):
        for condition in CONDITIONS:
            path = GRAPH / "retrieval" / slug / condition / f"{item['qid']}.json"
            if not path.exists(): missing.append(f"{item['qid']}:{condition}")
            else: states[json.loads(path.read_text()).get("status", "INVALID")] += 1
    value = {"status": "COMPLETED" if not missing and sum(states.values()) == 500 else "PARTIAL",
             "protocol": PROTOCOL, "dataset": dataset, "expected": 500, "states": dict(states),
             "missing": missing, "runtime_gold_access": False}
    atomic(GRAPH / f"graph_{slug}_validation.json", value); return value

