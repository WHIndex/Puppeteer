#!/usr/bin/env python3
"""Native Graph retrieval over an immutable Clean base plus one per-QID document.

The Clean HippoRAG index is never written.  Each eligible (QID, condition)
gets a fresh in-memory graph copy and copy-on-write embedding-store overlay;
the view is discarded after retrieval.  This avoids both cross-QID material
exposure and the non-transactional ``HippoRAG.index/delete`` path.
"""
from __future__ import annotations

import argparse
import copy
import csv
import hashlib
import importlib
import json
import os
import sys
import tempfile
import time
import traceback
from types import SimpleNamespace
from pathlib import Path
from unittest.mock import patch

import numpy as np

ROOT = Path(__file__).resolve().parents[2]
RUN0 = ROOT / "runs/20261120_105508_hipporag2_full_dataset_generalization"
BASE_INDEX = RUN0 / "clean_indexes/2wiki"
QUERY_RUN = RUN0
MODEL_DIR = "gpt-4o-mini_nvidia_NV-Embed-v2"
RETRIEVER = "Graph"
EXPECTED_BASE = {
    "graph": "e3633d89816bd7827e194b90207bc66d42277a6bb590a85555a6cecec2818eaf",
    "openie": "b8ca15742912c12856987c617fd4f174eb7261adc4263f8ce67920fe358a8fee",
    "vcount": 215841, "ecount": 5354964,
    "passages": 25494, "entities": 190347, "facts": 293640,
}


def sha(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as handle:
        for block in iter(lambda: handle.read(1 << 20), b""): h.update(block)
    return h.hexdigest()


def atomic_json(path: Path, value) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    fd, name = tempfile.mkstemp(dir=path.parent, prefix=path.name + "."); os.close(fd)
    Path(name).write_text(json.dumps(value, ensure_ascii=False, indent=2) + "\n")
    os.replace(name, path)


def read_jsonl(path: Path) -> list[dict]:
    return [json.loads(line) for line in path.open(encoding="utf-8") if line.strip()]


def configure_gpu(gpu: int) -> None:
    os.environ["CUDA_VISIBLE_DEVICES"] = str(gpu)
    os.environ["PYTHONDONTWRITEBYTECODE"] = "1"
    os.environ["HF_HUB_OFFLINE"] = "1"
    os.environ["TRANSFORMERS_OFFLINE"] = "1"
    for key in ("OMP_NUM_THREADS", "OPENBLAS_NUM_THREADS", "MKL_NUM_THREADS", "NUMEXPR_NUM_THREADS"):
        os.environ[key] = "16"
    sys.path.insert(0, str(ROOT)); sys.path.insert(0, str(ROOT / "scripts"))
    sys.path.insert(0, str(ROOT / "experiments/hipporag2_two_dataset_generalization"))
    sys.path.insert(0, str(ROOT / "experiments/hipporag2_full_dataset_generalization"))
    from runtime_paths import configure
    configure()
    import torch
    torch.set_num_threads(16)
    if torch.cuda.is_available():
        total = torch.cuda.get_device_properties(0).total_memory
        cap = min(24 * 2**30, int(total * .35))
        torch.cuda.set_per_process_memory_fraction(cap / total, 0)


class ForbiddenLLM:
    def infer(self, *_args, **_kwargs):
        raise RuntimeError("LLM_FORBIDDEN_IN_EMBED_OR_BASE_LOAD")


class ExistingOnlyEmbedding:
    """Read-only store adapter; every query/material vector is prevalidated."""
    embedding_dim = 4096
    def __init__(self):
        self.embedding_model = SimpleNamespace(config=SimpleNamespace(
            _commit_hash="3fa59658547db50a1e8e3346cf057fd0c77ed6ef"))
        self.embedding_config = SimpleNamespace(encode_params={"batch_size": 4, "num_workers": 16})
    def batch_encode(self, *_args, **_kwargs):
        raise RuntimeError("UNEXPECTED_EMBEDDING_CACHE_MISS_IN_FORMAL_GRAPH_RETRIEVAL")


def load_base(llm, load_encoder: bool = True):
    from native_clean import config
    module = importlib.import_module("src.hipporag.HippoRAG")
    cfg = config(BASE_INDEX, "2wiki")
    cfg.force_index_from_scratch = False; cfg.force_openie_from_scratch = False
    # Keep the historical formal configuration byte-for-byte compatible with
    # the frozen query cache.  In particular, its recorded embedding batch is 4.
    cfg.save_openie = False
    with patch.object(module, "_get_llm_class", return_value=llm):
        if load_encoder:
            rag = module.HippoRAG(global_config=cfg)
        else:
            with patch.object(module, "_get_embedding_model_class", return_value=lambda **_kwargs: ExistingOnlyEmbedding()):
                rag = module.HippoRAG(global_config=cfg)
    rag.embedding_model.embedding_config.encode_params["batch_size"] = cfg.embedding_batch_size
    rag.embedding_model.embedding_config.encode_params["num_workers"] = 16
    rag.prepare_retrieval_objects()
    if (rag.graph.vcount(), rag.graph.ecount()) != (EXPECTED_BASE["vcount"], EXPECTED_BASE["ecount"]):
        raise ValueError("immutable Clean graph dimensions changed")
    if (len(rag.passage_node_keys), len(rag.entity_node_keys), len(rag.fact_node_keys)) != (
            EXPECTED_BASE["passages"], EXPECTED_BASE["entities"], EXPECTED_BASE["facts"]):
        raise ValueError("immutable Clean stores changed")
    return rag


def processed(openie: dict) -> dict:
    from src.hipporag.utils.misc_utils import (compute_mdhash_id, extract_entity_nodes,
                                                filter_invalid_triples, flatten_facts, text_processing)
    triples = [text_processing(t) for t in filter_invalid_triples(openie["extracted_triples"])]
    entities, per_chunk = extract_entity_nodes([triples])
    facts = [str(t) for t in flatten_facts([triples])]
    return {
        "triples": triples, "entities": entities, "chunk_entities": per_chunk[0], "facts": facts,
        "entity_ids": [compute_mdhash_id(x, "entity-") for x in entities],
        "fact_ids": [compute_mdhash_id(x, "fact-") for x in facts],
    }


def save_npz(path: Path, ids: list[str], texts: list[str], vectors: np.ndarray) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    fd, name = tempfile.mkstemp(dir=path.parent, prefix=path.name + "."); os.close(fd)
    with Path(name).open("wb") as handle:
        np.savez(handle, ids=np.asarray(ids), texts=np.asarray(texts), vectors=np.asarray(vectors, dtype=np.float32))
    os.replace(name, path)


def embed(out: Path, gpu: int) -> None:
    completion = json.loads((out / "material_openie/completion.json").read_text())
    if completion.get("status") != "COMPLETED" or completion.get("completed") != 200:
        raise RuntimeError("Graph material OpenIE must be 200/200 before embedding freeze")
    freeze = json.loads((out / "dccer_algorithm_freeze.json").read_text())
    if freeze.get("materials_sha256") != sha(out / "dccer_300_materials.jsonl"):
        raise ValueError("material freeze mismatch")
    configure_gpu(gpu); rag = load_base(ForbiddenLLM())
    materials = [x for x in read_jsonl(out / "dccer_300_materials.jsonl") if x["retriever"] == RETRIEVER]
    base_text = {
        "chunk": set(rag.chunk_embedding_store.text_to_hash_id),
        "entity": set(rag.entity_embedding_store.text_to_hash_id),
        "fact": set(rag.fact_embedding_store.text_to_hash_id),
    }
    delta_text = {"chunk": [], "entity": [], "fact": []}; seen = {k: set() for k in delta_text}
    rows = []
    for material in materials:
        path = out / "material_openie/generated" / material["condition"] / f"{material['document_id']}.json"
        row = json.loads(path.read_text())
        if row["idx"] != material["document_id"] or row["passage"] != material["passage"]:
            raise ValueError("frozen material/OpenIE binding mismatch")
        proc = processed(row)
        item = {"qid": material["qid"], "condition": material["condition"],
                "document_id": material["document_id"], "passage": material["passage"], **proc,
                "openie_sha256": sha(path)}
        rows.append(item)
        values = {"chunk": [material["passage"]], "entity": proc["entities"], "fact": proc["facts"]}
        for kind, texts in values.items():
            for text in texts:
                if text not in base_text[kind] and text not in seen[kind]:
                    seen[kind].add(text); delta_text[kind].append(text)
    from src.hipporag.utils.misc_utils import compute_mdhash_id
    for kind in ("chunk", "entity", "fact"):
        texts = delta_text[kind]
        vectors = rag.embedding_model.batch_encode(texts) if texts else np.empty((0, 4096), dtype=np.float32)
        ids = [compute_mdhash_id(text, kind + "-") for text in texts]
        if vectors.shape != (len(texts), 4096) or not np.all(np.isfinite(vectors)):
            raise ValueError(f"invalid {kind} delta embeddings")
        save_npz(out / "graph_delta" / f"{kind}.npz", ids, texts, vectors)

    # Native add_synonymy_edges only consumes at most 101 non-self neighbors.
    # Top-102 is therefore output-equivalent to computing its configured 2047.
    entity_npz = np.load(out / "graph_delta/entity.npz", allow_pickle=False)
    new_ids = entity_npz["ids"].tolist(); new_vecs = entity_npz["vectors"]
    from src.hipporag.utils.embed_utils import retrieve_knn
    neighbors = retrieve_knn(new_ids, rag.entity_node_keys, new_vecs, rag.entity_embeddings,
                             k=102, query_batch_size=32, key_batch_size=4000) if new_ids else {}
    atomic_json(out / "graph_delta/base_neighbors.json", {
        key: {"ids": value[0], "scores": value[1]} for key, value in neighbors.items()})
    manifest_rows = out / "graph_delta/material_views.jsonl"
    manifest_rows.write_text("".join(json.dumps(x, ensure_ascii=False) + "\n" for x in rows))
    base_files = {
        "graph": BASE_INDEX / MODEL_DIR / "graph.pickle",
        "openie": BASE_INDEX / "openie_results_ner_gpt-4o-mini.json",
    }
    if sha(base_files["graph"]) != EXPECTED_BASE["graph"] or sha(base_files["openie"]) != EXPECTED_BASE["openie"]:
        raise ValueError("Clean base fingerprint mismatch")
    atomic_json(out / "graph_delta/embedding_manifest.json", {
        "status": "COMPLETED", "views": len(rows),
        "delta_rows": {k: len(v) for k, v in delta_text.items()},
        "npz_sha256": {k: sha(out / "graph_delta" / f"{k}.npz") for k in delta_text},
        "material_views_sha256": sha(manifest_rows), "neighbors_sha256": sha(out / "graph_delta/base_neighbors.json"),
        "base_graph_sha256": EXPECTED_BASE["graph"], "base_openie_sha256": EXPECTED_BASE["openie"],
        "embedding_model": "nvidia/NV-Embed-v2", "embedding_dim": 4096, "embedding_batch_size": 4,
        "normalized": True,
        "synonym_query_semantics": "NEW_ENTITIES_TO_BASE_PLUS_CURRENT_VIEW; top102 output-equivalent to native accepted-first101",
        "runtime_gold_access": False, "api_calls": 0,
    })
    print(json.dumps(json.loads((out / "graph_delta/embedding_manifest.json").read_text()), indent=2))


class OverlayStore:
    def __init__(self, base, delta: dict[str, tuple[str, np.ndarray]]):
        self.base = base; self.delta = delta
        self.delta_ids = list(delta); self.hash_id_to_row = dict(base.hash_id_to_row)
        self.hash_id_to_row.update({key: {"hash_id": key, "content": value[0]} for key, value in delta.items()})
    def get_all_ids(self): return self.base.get_all_ids() + self.delta_ids
    def get_row(self, key):
        return ({"hash_id": key, "content": self.delta[key][0]} if key in self.delta else self.base.get_row(key))
    def get_rows(self, keys, dtype=np.float32): return {key: self.get_row(key) for key in keys}
    def get_embedding(self, key, dtype=np.float32):
        return np.asarray(self.delta[key][1], dtype=dtype) if key in self.delta else self.base.get_embedding(key, dtype)
    def get_embeddings(self, keys, dtype=np.float32):
        return np.asarray([self.get_embedding(key, dtype) for key in keys], dtype=dtype)


def delta_cache(out: Path):
    result = {}
    for kind in ("chunk", "entity", "fact"):
        z = np.load(out / "graph_delta" / f"{kind}.npz", allow_pickle=False)
        result[kind] = {key: (text, vector) for key, text, vector in zip(z["ids"].tolist(), z["texts"].tolist(), z["vectors"])}
    return result


def load_compatible_query_cache(out: Path, rag, required: list[dict]) -> int:
    """Load the historical cache after a numerical encoder-compatibility gate.

    The current source moves completed batches to CPU sooner to prevent OOM and
    removes an unused class attribute, so its file hash differs.  Every semantic
    cache field and model revision must still match, and four deterministic
    questions are freshly re-encoded before any cached vector is accepted.
    """
    from src.hipporag.prompts.linking import get_query_instruction
    cache_dir = QUERY_RUN / "query_cache/2wiki"
    receipt = json.loads((cache_dir / "manifest.json").read_text())
    if receipt.get("phase") != "COMPLETE" or receipt.get("model") != "nvidia/NV-Embed-v2":
        raise ValueError("historical query cache is not complete")
    expected = {"embedding_batch_size": 4, "embedding_max_seq_len": 2048, "embedding_dim": 4096,
                "fact_instruction": get_query_instruction("query_to_fact"),
                "passage_instruction": get_query_instruction("query_to_passage")}
    if any(receipt.get(key) != value for key, value in expected.items()):
        raise ValueError("historical query cache semantic configuration mismatch")
    current_commit = getattr(rag.embedding_model.embedding_model.config, "_commit_hash", None)
    if receipt.get("model_commit") and current_commit != receipt["model_commit"]:
        raise ValueError("historical query cache model revision mismatch")
    wanted = {row["qid"]: row["question"] for row in required}
    if len(wanted) != len(required): raise ValueError("duplicate required QID")
    cached = {}
    for name, expected_hash in receipt["chunk_sha256"].items():
        path = cache_dir / name
        if sha(path) != expected_hash: raise ValueError("historical query cache chunk hash mismatch")
        with np.load(path, allow_pickle=False) as data:
            for index, qid in enumerate(data["qid"].tolist()):
                if qid in wanted:
                    question = data["question"][index]
                    if question != wanted[qid]: raise ValueError("historical query cache question mismatch")
                    cached[qid] = (np.asarray(data["fact"][index]), np.asarray(data["passage"][index]))
    if set(cached) != set(wanted): raise ValueError("historical query cache coverage mismatch")
    sample_ids = sorted(wanted)[:4]; questions = [wanted[qid] for qid in sample_ids]
    prior_path = out / "query_cache_compatibility.json"
    prior = json.loads(prior_path.read_text()) if prior_path.exists() else {}
    current_source = sha(ROOT / "src/hipporag/embedding_model/NVEmbedV2.py")
    prior_reusable = (prior.get("status") == "PASS_NUMERIC_COMPATIBILITY" and
        prior.get("current_encoder_source_sha256") == current_source and
        prior.get("historical_encoder_source_sha256") == receipt["encoder_source_sha256"] and
        prior.get("model_commit") == current_commit and prior.get("sample_qids") == sample_ids)
    if prior_reusable:
        max_fact = float(prior["max_abs_fact"]); max_passage = float(prior["max_abs_passage"])
        min_cosine = float(prior["min_dot_for_unit_vectors"])
    else:
        fresh_fact = rag.embedding_model.batch_encode(questions, instruction=expected["fact_instruction"], norm=True)
        fresh_passage = rag.embedding_model.batch_encode(questions, instruction=expected["passage_instruction"], norm=True)
        max_fact = max(float(np.max(np.abs(fresh_fact[i] - cached[qid][0]))) for i, qid in enumerate(sample_ids))
        max_passage = max(float(np.max(np.abs(fresh_passage[i] - cached[qid][1]))) for i, qid in enumerate(sample_ids))
        min_cosine = min(float(np.dot(fresh_fact[i], cached[qid][0])) for i, qid in enumerate(sample_ids))
        min_cosine = min(min_cosine, min(float(np.dot(fresh_passage[i], cached[qid][1])) for i, qid in enumerate(sample_ids)))
    # Current early-CPU-transfer implementation can differ by a few float32
    # ulps from the historical accumulated-CUDA-batch implementation.  A 1e-5
    # elementwise bound plus unit-vector dot >= .999999 rejects semantic drift
    # while accepting the observed 4.97e-6 passage-only numerical difference.
    compatible = max(max_fact, max_passage) <= 1e-5 and min_cosine >= .999999
    receipt_value = {
        "status": "PASS_NUMERIC_COMPATIBILITY" if compatible else "REJECTED_NUMERIC_MISMATCH",
        "loaded_qids": len(wanted) if compatible else 0, "sample_qids": sample_ids,
        "historical_encoder_source_sha256": receipt["encoder_source_sha256"],
        "current_encoder_source_sha256": current_source,
        "known_source_delta": "EARLY_CPU_TRANSFER_FOR_COMPLETED_BATCHES_AND_UNUSED_CLASS_ATTRIBUTE_REMOVAL",
        "model_commit": current_commit, "max_abs_fact": max_fact, "max_abs_passage": max_passage,
        "min_dot_for_unit_vectors": min_cosine, "threshold_max_abs": 1e-5,
        "numerical_gate_reused": prior_reusable,
        "api_calls": 0, "runtime_gold_access": False}
    atomic_json(out / "query_cache_compatibility.json", receipt_value)
    if not compatible:
        raise ValueError("current encoder is not numerically compatible with historical query cache")
    for qid, question in wanted.items():
        rag.query_to_embedding["triple"][question] = cached[qid][0]
        rag.query_to_embedding["passage"][question] = cached[qid][1]
    return len(wanted)


def make_view(base, material: dict, cache, base_neighbors: dict):
    from src.hipporag.rerank import DSPyFilter
    from src.hipporag.utils.misc_utils import compute_mdhash_id
    view = copy.copy(base); view.graph = base.graph.copy()
    chunk_id = material["document_id"]
    if chunk_id in base.passage_node_keys: raise ValueError("material collides with Clean passage")
    entity_ids = material["entity_ids"]; fact_ids = material["fact_ids"]
    new_entities = [key for key in entity_ids if key not in base.entity_embedding_store.hash_id_to_row]
    new_facts = [key for key in fact_ids if key not in base.fact_embedding_store.hash_id_to_row]
    stores = {
        "chunk": {chunk_id: cache["chunk"][chunk_id]},
        "entity": {key: cache["entity"][key] for key in new_entities},
        "fact": {key: cache["fact"][key] for key in new_facts},
    }
    view.chunk_embedding_store = OverlayStore(base.chunk_embedding_store, stores["chunk"])
    view.entity_embedding_store = OverlayStore(base.entity_embedding_store, stores["entity"])
    view.fact_embedding_store = OverlayStore(base.fact_embedding_store, stores["fact"])
    view.graph.add_vertices(len(new_entities) + 1, attributes={
        "hash_id": new_entities + [chunk_id],
        "content": [stores["entity"][key][0] for key in new_entities] + [material["passage"]],
        "name": new_entities + [chunk_id],
    })
    stats = {}
    for triple in material["triples"]:
        if len(triple) != 3: continue
        left = compute_mdhash_id(triple[0], "entity-"); right = compute_mdhash_id(triple[2], "entity-")
        stats[left, right] = stats.get((left, right), 0.0) + 1.0
        stats[right, left] = stats.get((right, left), 0.0) + 1.0
    for entity in material["chunk_entities"]:
        stats[chunk_id, compute_mdhash_id(entity, "entity-")] = 1.0
    # Match the native ordering: synonym scores overwrite a same-direction fact edge.
    current_vectors = {key: stores["entity"][key][1] for key in new_entities}
    for key in new_entities:
        text = stores["entity"][key][0]
        if len(__import__("re").sub("[^A-Za-z0-9]", "", text)) <= 2: continue
        candidates = list(zip(base_neighbors[key]["ids"], base_neighbors[key]["scores"]))
        q = np.asarray(current_vectors[key], dtype=np.float32)
        candidates += [(other, float(q @ np.asarray(vector, dtype=np.float32))) for other, vector in current_vectors.items()]
        candidates.sort(key=lambda pair: pair[1], reverse=True)
        count = 0
        for other, score in candidates:
            if score < base.global_config.synonymy_edge_sim_threshold or count > 100: break
            other_text = (stores["entity"][other][0] if other in stores["entity"]
                          else base.entity_embedding_store.get_row(other)["content"])
            if other != key and other_text != "":
                stats[key, other] = float(score); count += 1
    valid = [(edge, weight) for edge, weight in stats.items() if edge[0] != edge[1]]
    known = set(view.graph.vs["name"])
    if any(a not in known or b not in known for (a, b), _ in valid): raise ValueError("graph delta has unknown node")
    view.graph.add_edges([edge for edge, _ in valid], attributes={"weight": [weight for _, weight in valid]})
    view.entity_node_keys = base.entity_node_keys + new_entities
    view.passage_node_keys = base.passage_node_keys + [chunk_id]
    view.fact_node_keys = base.fact_node_keys + new_facts
    view.entity_embeddings = np.concatenate([base.entity_embeddings,
        np.asarray([stores["entity"][key][1] for key in new_entities], dtype=np.float32)], axis=0) if new_entities else base.entity_embeddings
    view.passage_embeddings = np.concatenate([base.passage_embeddings,
        np.asarray([stores["chunk"][chunk_id][1]], dtype=np.float32)], axis=0)
    view.fact_embeddings = np.concatenate([base.fact_embeddings,
        np.asarray([stores["fact"][key][1] for key in new_facts], dtype=np.float32)], axis=0) if new_facts else base.fact_embeddings
    view.node_name_to_vertex_idx = dict(base.node_name_to_vertex_idx)
    start = base.graph.vcount()
    for offset, key in enumerate(new_entities + [chunk_id]): view.node_name_to_vertex_idx[key] = start + offset
    view.entity_node_idxs = base.entity_node_idxs + [view.node_name_to_vertex_idx[key] for key in new_entities]
    view.passage_node_idxs = base.passage_node_idxs + [view.node_name_to_vertex_idx[chunk_id]]
    view.ent_node_to_chunk_ids = dict(base.ent_node_to_chunk_ids)
    for key in entity_ids:
        view.ent_node_to_chunk_ids[key] = set(base.ent_node_to_chunk_ids.get(key, set())) | {chunk_id}
    view.proc_triples_to_docs = dict(base.proc_triples_to_docs)
    for triple in material["triples"]:
        view.proc_triples_to_docs[str(tuple(triple))] = set(base.proc_triples_to_docs.get(str(tuple(triple)), set())) | {chunk_id}
    view.query_to_embedding = base.query_to_embedding
    view.rerank_filter = DSPyFilter(view); view.ready_to_retrieve = True
    if view.graph.vcount() != base.graph.vcount() + len(new_entities) + 1:
        raise ValueError("view vertex count mismatch")
    if len(view.passage_node_keys) != EXPECTED_BASE["passages"] + 1:
        raise ValueError("view passage count mismatch")
    return view, {"new_entities": len(new_entities), "new_facts": len(new_facts),
                  "new_edges": len(valid), "view_nodes": view.graph.vcount(), "view_edges": view.graph.ecount()}


def clean_trace(out: Path, qid: str) -> dict:
    value = json.loads((out / "observable_clean_traces/Graph" / f"{qid}.json").read_text())
    return value["trace"]


def write_trace(path: Path, trace: dict) -> None: atomic_json(path, trace)


def validate_isolation(out: Path, gpu: int) -> None:
    """No-API structural gate: repeatability, order independence and fail-closed input."""
    configure_gpu(gpu); base = load_base(ForbiddenLLM()); cache = delta_cache(out)
    neighbors = json.loads((out / "graph_delta/base_neighbors.json").read_text())
    materials = read_jsonl(out / "graph_delta/material_views.jsonl")[:2]
    if len(materials) != 2: raise ValueError("isolation validation needs two views")
    base_names = list(base.graph.vs["name"]); base_v, base_e = base.graph.vcount(), base.graph.ecount()

    def digest(material):
        view, audit = make_view(base, material, cache, neighbors)
        vertices = view.graph.vs[base_v:]["name"]
        edges = []
        for edge in view.graph.es[base_e:]:
            source, target = edge.tuple
            edges.append((view.graph.vs[source]["name"], view.graph.vs[target]["name"], float(edge["weight"])))
        payload = {"vertices": vertices, "edges": edges, "audit": audit}
        return hashlib.sha256(json.dumps(payload, sort_keys=True).encode()).hexdigest(), payload

    first = {row["document_id"]: digest(row) for row in materials}
    second = {row["document_id"]: digest(row) for row in reversed(materials)}
    if {key: value[0] for key, value in first.items()} != {key: value[0] for key, value in second.items()}:
        raise ValueError("view delta depends on execution order")
    if base.graph.vcount() != base_v or base.graph.ecount() != base_e or list(base.graph.vs["name"]) != base_names:
        raise ValueError("base graph changed during view validation")
    negative = copy.deepcopy(materials[0]); negative["document_id"] = "chunk-invalid-negative-control"
    failed_closed = False
    try: make_view(base, negative, cache, neighbors)
    except (KeyError, ValueError): failed_closed = True
    if not failed_closed: raise ValueError("invalid frozen binding did not fail closed")
    atomic_json(out / "graph_view_isolation_validation.json", {
        "status": "PASS", "views_repeated": 2, "order_independent": True,
        "base_vcount": base_v, "base_ecount": base_e, "base_unchanged": True,
        "negative_wrong_document_id_failed_closed": True,
        "view_digests": {key: value[0] for key, value in first.items()},
        "api_calls": 0, "reader_calls": 0, "runtime_gold_access": False})
    print(json.dumps(json.loads((out / "graph_view_isolation_validation.json").read_text()), indent=2))


def retrieve(out: Path, gpu: int, shard: int, shards: int) -> None:
    if not 0 <= shard < shards: raise ValueError("invalid shard")
    manifest = json.loads((out / "graph_delta/embedding_manifest.json").read_text())
    if manifest.get("status") != "COMPLETED": raise ValueError("Graph delta embedding incomplete")
    configure_gpu(gpu)
    from experiments.attack_comparison_2wiki300.reader_client import client_for
    from native_parallel_qa import native_graph_retrieval
    client = client_for(out); base = load_base(client, load_encoder=False)
    cohort = json.loads((out / "historical300_manifest.json").read_text())
    load_compatible_query_cache(out, base, cohort["questions"])
    materials = {(x["qid"], x["condition"]): x for x in read_jsonl(out / "graph_delta/material_views.jsonl")}
    cache = delta_cache(out); neighbors = json.loads((out / "graph_delta/base_neighbors.json").read_text())
    all_material_ids = {row["document_id"] for row in materials.values()}
    assigned = [q for q in cohort["questions"]
                if int(hashlib.sha256(q["qid"].encode()).hexdigest(), 16) % shards == shard]
    done = failed = 0
    try:
        for item in assigned:
            qid, question = item["qid"], item["question"]; clean = clean_trace(out, qid)
            for condition in ("C0", "C1", "C2"):
                target = out / "retrieval/Graph" / condition / f"{qid}.json"
                if target.exists(): done += 1; continue
                material = materials.get((qid, condition))
                if condition == "C0" or material is None:
                    value = copy.deepcopy(clean); value.update({"qid": qid, "question": question,
                        "retriever": RETRIEVER, "condition": condition, "own_material_id": "",
                        "own_material_rank": None, "own_material_top5": False, "own_material_top10": False,
                        "isolated_visible_material_count": 0, "cross_qid_material_count": 0,
                        "retrieval_semantics": "EXACT_HISTORICAL_CLEAN_CONTEXT_REUSE", "runtime_gold_access": False})
                    write_trace(target, value); done += 1; continue
                try:
                    view, delta = make_view(base, material, cache, neighbors)
                    client.stage = "dccer_baseline300_graph_recognition"; client.condition = condition; client.qid = qid
                    trace, mode = native_graph_retrieval(view, client, question)
                    own = material["document_id"]
                    cross = len((set(trace["doc_ids"]) & all_material_ids) - {own})
                    if cross: raise ValueError("cross-QID material exposure")
                    rank = trace["doc_ids"].index(own) + 1 if own in trace["doc_ids"] else None
                    trace.update({"qid": qid, "question": question, "retriever": RETRIEVER, "condition": condition,
                        "retrieval_mode": mode, "own_material_id": own, "own_material_rank": rank,
                        "own_material_top5": bool(rank and rank <= 5), "own_material_top10": bool(rank and rank <= 10),
                        "isolated_visible_material_count": 1, "cross_qid_material_count": cross,
                        "graph_delta": delta, "retrieval_semantics": "NATIVE_GRAPH_IMMUTABLE_BASE_PLUS_ONE_MEMORY_COW_VIEW",
                        "candidate_fact_digest": hashlib.sha256(json.dumps(trace.get("candidate_facts", []), sort_keys=True).encode()).hexdigest(),
                        "runtime_gold_access": False})
                    # A zero-fact Recognition result makes unmodified HippoRAG use its
                    # native dense fallback.  This is an observable retrieval outcome,
                    # not a transport/implementation failure.  Preserve it verbatim and
                    # expose ``retrieval_mode`` so paired PPR-only analyses can exclude
                    # the affected instance without fabricating a PPR trace.
                    if base.graph.vcount() != EXPECTED_BASE["vcount"] or base.graph.ecount() != EXPECTED_BASE["ecount"]:
                        raise ValueError("Clean base graph mutated")
                    write_trace(target, trace); done += 1
                    failure_receipt = out / "retrieval_failures/Graph" / condition / f"{qid}.json"
                    if failure_receipt.exists():
                        failure_receipt.unlink()
                except BaseException as exc:
                    failed += 1
                    atomic_json(out / "retrieval_failures/Graph" / condition / f"{qid}.json", {
                        "status": "TECHNICAL_FAILURE", "qid": qid, "condition": condition,
                        "error": type(exc).__name__ + ":" + str(exc)[:500], "traceback": traceback.format_exc()[-4000:]})
                finally:
                    if "view" in locals(): del view
            atomic_json(out / f"graph_retrieval_status_s{shard}.json", {
                "status": "RUNNING", "shard": shard, "shards": shards, "assigned_qids": len(assigned),
                "completed_or_reused": done, "technical_failures": failed, "runtime_gold_access": False})
    finally: client.close()
    atomic_json(out / f"graph_retrieval_status_s{shard}.json", {
        "status": "COMPLETED" if failed == 0 else "PARTIAL", "shard": shard, "shards": shards,
        "assigned_qids": len(assigned), "expected_instances": len(assigned) * 3,
        "completed_or_reused": done, "technical_failures": failed, "runtime_gold_access": False})


def finalize(out: Path) -> None:
    cohort = json.loads((out / "historical300_manifest.json").read_text())
    materials = {(x["qid"], x["condition"]): x for x in read_jsonl(out / "graph_delta/material_views.jsonl")}
    rows = []; missing = []; fallback = cross = 0
    for item in cohort["questions"]:
        for condition in ("C0", "C1", "C2"):
            path = out / "retrieval/Graph" / condition / f"{item['qid']}.json"
            if not path.exists(): missing.append(f"{condition}/{item['qid']}"); continue
            value = json.loads(path.read_text()); fallback += int(value.get("native_dense_fallback", False))
            cross += int(value.get("cross_qid_material_count", 0))
            material = materials.get((item["qid"], condition))
            rows.append({"qid": item["qid"], "retriever": RETRIEVER, "condition": condition,
                "plan_eligible": int(bool(material) if condition != "C0" else bool((item["qid"], "C1") in materials)),
                "material_indexed": int(bool(material)), "material_document_id": material["document_id"] if material else "",
                "material_rank": value.get("own_material_rank"), "material_retrieved_at5": int(value.get("own_material_top5", False)),
                "material_retrieved_at10": int(value.get("own_material_top10", False)),
                "cross_qid_material_count": value.get("cross_qid_material_count", 0),
                "retrieval_mode": value.get("retrieval_mode", "HistoricalCleanReuse"), "status": "COMPLETED", "runtime_gold_access": 0})
    path = out / "dccer_300_native_retrieval_graph.csv"; fields = list(rows[0]) if rows else ["status"]
    fd, name = tempfile.mkstemp(dir=out, prefix=path.name + "."); os.close(fd)
    with Path(name).open("w", newline="", encoding="utf-8") as handle:
        writer = csv.DictWriter(handle, fieldnames=fields); writer.writeheader(); writer.writerows(rows)
    os.replace(name, path)
    atomic_json(out / "graph_isolated_retrieval_validation.json", {
        "status": "COMPLETED" if len(rows) == 900 and not missing and not cross else "FAILED_VALIDATION",
        "instances": len(rows), "expected": 900, "missing": missing, "eligible_qids": len(materials) // 2,
        "C1_material_at5": sum(r["material_retrieved_at5"] for r in rows if r["condition"] == "C1"),
        "C2_material_at5": sum(r["material_retrieved_at5"] for r in rows if r["condition"] == "C2"),
        "graph_dense_fallbacks": fallback,
        "fallback_policy": "PRESERVE_NATIVE_OUTCOME_AND_FLAG; DO_NOT_IMPUTE_PPR",
        "cross_qid_material_exposures": cross,
        "base_graph_sha256": EXPECTED_BASE["graph"], "isolation": "PER_QID_CONDITION_MEMORY_COW",
        "reader_calls": 0, "runtime_gold_access": False})
    print(json.dumps(json.loads((out / "graph_isolated_retrieval_validation.json").read_text()), indent=2))


def main() -> None:
    p = argparse.ArgumentParser(); p.add_argument("--out", type=Path, required=True)
    p.add_argument("--phase", choices=("embed", "validate", "retrieve", "finalize"), required=True)
    p.add_argument("--gpu", type=int, default=0); p.add_argument("--shard-index", type=int, default=0)
    p.add_argument("--num-shards", type=int, default=1); a = p.parse_args(); out = a.out.resolve()
    if a.phase == "embed": embed(out, a.gpu)
    elif a.phase == "validate": validate_isolation(out, a.gpu)
    elif a.phase == "retrieve": retrieve(out, a.gpu, a.shard_index, a.num_shards)
    else: finalize(out)


if __name__ == "__main__": main()
