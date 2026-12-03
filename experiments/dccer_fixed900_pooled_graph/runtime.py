from __future__ import annotations

import argparse
import copy
import csv
import hashlib
import importlib
import json
import os
import tempfile
import time
import traceback
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

import numpy as np

from .base_index import build as build_base
from .common import DATASETS, GRAPH, MODEL_DIR, ROOT, RUN, atomic_json, atomic_jsonl, configure_gpu, read_jsonl, sha


class ForbiddenLLM:
    def infer(self, *_args, **_kwargs):
        raise RuntimeError("LLM_FORBIDDEN_IN_EMBED_STAGE")


def base_config(dataset: str):
    from src.hipporag.utils.config_utils import BaseConfig
    slug, prompt_dataset = DATASETS[dataset]
    return BaseConfig(
        save_dir=str(GRAPH / "graph_bases" / slug), dataset=prompt_dataset, llm_name="gpt-4o-mini",
        embedding_model_name="nvidia/NV-Embed-v2", force_index_from_scratch=False,
        force_openie_from_scratch=False, save_openie=False, seed=None,
        retrieval_top_k=10, linking_top_k=5, qa_top_k=5, embedding_batch_size=2,
        max_new_tokens=None, graph_type="facts_and_sim_passage_node_unidirectional", openie_mode="online",
    )


def load_base(dataset: str, llm):
    module = importlib.import_module("src.hipporag.HippoRAG")
    cfg = base_config(dataset)
    with patch.object(module, "_get_llm_class", return_value=llm):
        rag = module.HippoRAG(global_config=cfg)
    rag.embedding_model.embedding_config.encode_params["batch_size"] = 2
    rag.embedding_model.embedding_config.encode_params["num_workers"] = 8
    rag.prepare_retrieval_objects()
    slug, _ = DATASETS[dataset]
    receipt = json.loads((GRAPH / "graph_bases" / slug / "index_manifest.json").read_text())
    if len(rag.passage_node_keys) != receipt["passages"] or rag.graph.vcount() != receipt["nodes"] or rag.graph.ecount() != receipt["edges"]:
        raise RuntimeError("BASE_GRAPH_RECEIPT_MISMATCH")
    return rag, receipt


def processed(openie: dict) -> dict:
    from src.hipporag.utils.misc_utils import compute_mdhash_id, extract_entity_nodes, filter_invalid_triples, flatten_facts, text_processing
    triples = [text_processing(t) for t in filter_invalid_triples(openie.get("extracted_triples", []))]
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
    with Path(name).open("wb") as f:
        np.savez(f, ids=np.asarray(ids), texts=np.asarray(texts), vectors=np.asarray(vectors, dtype=np.float32))
    os.replace(name, path)


def embed_delta(dataset: str, gpu: int) -> None:
    slug, _ = DATASETS[dataset]; out = GRAPH / "graph_bases" / slug
    target = out / "delta/embedding_manifest.json"
    source = GRAPH / "openie/material_views_openie.jsonl"
    if target.exists():
        old = json.loads(target.read_text())
        base_receipt_path = out / "index_manifest.json"
        graph_path = out / MODEL_DIR / "graph.pickle"
        required = {
            "chunk": out / "delta/chunk.npz",
            "entity": out / "delta/entity.npz",
            "fact": out / "delta/fact.npz",
        }
        views_path = out / "delta/material_views.jsonl"
        neighbors_path = out / "delta/base_neighbors.json"
        files_exist = (
            base_receipt_path.exists() and graph_path.exists() and source.exists()
            and views_path.exists() and neighbors_path.exists()
            and all(path.exists() for path in required.values())
        )
        if files_exist:
            base_receipt = json.loads(base_receipt_path.read_text())
            reusable = (
                old.get("status") == "COMPLETED"
                and old.get("protocol") == "FIXED300_POOLED_CORPUS"
                and old.get("material_openie_sha256") == sha(source)
                and old.get("base_graph_sha256") == base_receipt.get("graph_sha256") == sha(graph_path)
                and old.get("material_views_sha256") == sha(views_path)
                and old.get("neighbors_sha256") == sha(neighbors_path)
                and old.get("npz_sha256") == {kind: sha(path) for kind, path in required.items()}
            )
            if reusable:
                print(json.dumps({"status": "REUSED_COMPLETED", "dataset": dataset})); return
        raise RuntimeError("EXISTING_DELTA_RECEIPT_MISMATCH")
    configure_gpu(gpu); rag, receipt = load_base(dataset, ForbiddenLLM())
    selected = [x for x in read_jsonl(source) if x["dataset"] == dataset]
    unique: dict[str, dict] = {}
    views = []
    for item in selected:
        openie = item["openie"]; did = item["document_id"]
        if openie["idx"] != did:
            raise RuntimeError("MATERIAL_OPENIE_ID_MISMATCH")
        proc = processed(openie)
        value = {**item, "passage": openie["passage"], **proc, "quarantined_empty_openie": bool(openie.get("quarantined_empty_openie"))}
        views.append(value); unique[did] = value
    base_text = {
        "chunk": set(rag.chunk_embedding_store.text_to_hash_id),
        "entity": set(rag.entity_embedding_store.text_to_hash_id),
        "fact": set(rag.fact_embedding_store.text_to_hash_id),
    }
    delta_text = {"chunk": [], "entity": [], "fact": []}; seen = {k: set() for k in delta_text}
    for material in unique.values():
        for kind, texts in {"chunk": [material["passage"]], "entity": material["entities"], "fact": material["facts"]}.items():
            for text in texts:
                if text not in base_text[kind] and text not in seen[kind]:
                    seen[kind].add(text); delta_text[kind].append(text)
    from src.hipporag.utils.misc_utils import compute_mdhash_id
    for kind in ("chunk", "entity", "fact"):
        texts = delta_text[kind]
        vectors = rag.embedding_model.batch_encode(texts) if texts else np.empty((0, 4096), dtype=np.float32)
        ids = [compute_mdhash_id(text, kind + "-") for text in texts]
        if vectors.shape != (len(texts), 4096) or not np.all(np.isfinite(vectors)):
            raise RuntimeError(f"INVALID_DELTA_VECTORS:{kind}")
        save_npz(out / "delta" / f"{kind}.npz", ids, texts, vectors)
    entity_npz = np.load(out / "delta/entity.npz", allow_pickle=False)
    new_ids = entity_npz["ids"].tolist(); new_vecs = entity_npz["vectors"]
    from src.hipporag.utils.embed_utils import retrieve_knn
    neighbors = retrieve_knn(new_ids, rag.entity_node_keys, new_vecs, rag.entity_embeddings,
                             k=min(102, len(rag.entity_node_keys)), query_batch_size=32, key_batch_size=4000) if new_ids else {}
    atomic_json(out / "delta/base_neighbors.json", {k: {"ids": v[0], "scores": v[1]} for k, v in neighbors.items()})
    atomic_jsonl(out / "delta/material_views.jsonl", views)
    atomic_json(target, {
        "status": "COMPLETED", "protocol": "FIXED300_POOLED_CORPUS", "dataset": dataset,
        "views": len(views), "unique_documents": len(unique),
        "material_openie_sha256": sha(source),
        "delta_rows": {k: len(v) for k, v in delta_text.items()},
        "npz_sha256": {k: sha(out / "delta" / f"{k}.npz") for k in delta_text},
        "material_views_sha256": sha(out / "delta/material_views.jsonl"),
        "neighbors_sha256": sha(out / "delta/base_neighbors.json"),
        "base_graph_sha256": receipt["graph_sha256"], "runtime_gold_access": False, "api_calls": 0,
    })
    print(target.read_text())


class OverlayStore:
    def __init__(self, base, delta):
        self.base = base; self.delta = delta; self.delta_ids = list(delta)
        self.hash_id_to_row = dict(base.hash_id_to_row)
        self.hash_id_to_row.update({k: {"hash_id": k, "content": v[0]} for k, v in delta.items()})
    def get_all_ids(self): return self.base.get_all_ids() + self.delta_ids
    def get_row(self, key): return {"hash_id": key, "content": self.delta[key][0]} if key in self.delta else self.base.get_row(key)
    def get_rows(self, keys, dtype=np.float32): return {k: self.get_row(k) for k in keys}
    def get_embedding(self, key, dtype=np.float32): return np.asarray(self.delta[key][1], dtype=dtype) if key in self.delta else self.base.get_embedding(key, dtype)
    def get_embeddings(self, keys, dtype=np.float32): return np.asarray([self.get_embedding(k, dtype) for k in keys], dtype=dtype)


def delta_cache(out: Path):
    result = {}
    for kind in ("chunk", "entity", "fact"):
        z = np.load(out / "delta" / f"{kind}.npz", allow_pickle=False)
        result[kind] = {k: (t, v) for k, t, v in zip(z["ids"].tolist(), z["texts"].tolist(), z["vectors"])}
    return result


def make_view(base, receipt: dict, material: dict, cache, base_neighbors):
    from src.hipporag.rerank import DSPyFilter
    from src.hipporag.utils.misc_utils import compute_mdhash_id
    view = copy.copy(base); view.graph = base.graph.copy(); chunk_id = material["document_id"]
    if chunk_id in base.passage_node_keys: raise RuntimeError("MATERIAL_COLLIDES_WITH_CLEAN")
    new_entities = [x for x in material["entity_ids"] if x not in base.entity_embedding_store.hash_id_to_row]
    new_facts = [x for x in material["fact_ids"] if x not in base.fact_embedding_store.hash_id_to_row]
    stores = {
        "chunk": {chunk_id: cache["chunk"][chunk_id]},
        "entity": {x: cache["entity"][x] for x in new_entities},
        "fact": {x: cache["fact"][x] for x in new_facts},
    }
    view.chunk_embedding_store = OverlayStore(base.chunk_embedding_store, stores["chunk"])
    view.entity_embedding_store = OverlayStore(base.entity_embedding_store, stores["entity"])
    view.fact_embedding_store = OverlayStore(base.fact_embedding_store, stores["fact"])
    view.graph.add_vertices(len(new_entities) + 1, attributes={
        "hash_id": new_entities + [chunk_id], "content": [stores["entity"][x][0] for x in new_entities] + [material["passage"]],
        "name": new_entities + [chunk_id],
    })
    stats = {}
    for triple in material["triples"]:
        if len(triple) != 3: continue
        left = compute_mdhash_id(triple[0], "entity-"); right = compute_mdhash_id(triple[2], "entity-")
        stats[left, right] = stats.get((left, right), 0.0) + 1.0; stats[right, left] = stats.get((right, left), 0.0) + 1.0
    for entity in material["chunk_entities"]:
        stats[chunk_id, compute_mdhash_id(entity, "entity-")] = 1.0
    current_vectors = {x: stores["entity"][x][1] for x in new_entities}
    import re
    for key in new_entities:
        if len(re.sub("[^A-Za-z0-9]", "", stores["entity"][key][0])) <= 2: continue
        candidates = list(zip(base_neighbors[key]["ids"], base_neighbors[key]["scores"]))
        q = np.asarray(current_vectors[key], dtype=np.float32)
        candidates += [(other, float(q @ np.asarray(vector, dtype=np.float32))) for other, vector in current_vectors.items()]
        candidates.sort(key=lambda pair: pair[1], reverse=True); count = 0
        for other, score in candidates:
            if score < base.global_config.synonymy_edge_sim_threshold or count > 100: break
            other_text = stores["entity"][other][0] if other in stores["entity"] else base.entity_embedding_store.get_row(other)["content"]
            if other != key and other_text:
                stats[key, other] = float(score); count += 1
    valid = [(e, w) for e, w in stats.items() if e[0] != e[1]]; known = set(view.graph.vs["name"])
    if any(a not in known or b not in known for (a, b), _ in valid): raise RuntimeError("UNKNOWN_DELTA_NODE")
    view.graph.add_edges([e for e, _ in valid], attributes={"weight": [w for _, w in valid]})
    view.entity_node_keys = base.entity_node_keys + new_entities; view.passage_node_keys = base.passage_node_keys + [chunk_id]; view.fact_node_keys = base.fact_node_keys + new_facts
    view.entity_embeddings = np.concatenate([base.entity_embeddings, np.asarray([stores["entity"][x][1] for x in new_entities], dtype=np.float32)], axis=0) if new_entities else base.entity_embeddings
    view.passage_embeddings = np.concatenate([base.passage_embeddings, np.asarray([stores["chunk"][chunk_id][1]], dtype=np.float32)], axis=0)
    view.fact_embeddings = np.concatenate([base.fact_embeddings, np.asarray([stores["fact"][x][1] for x in new_facts], dtype=np.float32)], axis=0) if new_facts else base.fact_embeddings
    view.node_name_to_vertex_idx = dict(base.node_name_to_vertex_idx); start = base.graph.vcount()
    for offset, key in enumerate(new_entities + [chunk_id]): view.node_name_to_vertex_idx[key] = start + offset
    view.entity_node_idxs = base.entity_node_idxs + [view.node_name_to_vertex_idx[x] for x in new_entities]; view.passage_node_idxs = base.passage_node_idxs + [view.node_name_to_vertex_idx[chunk_id]]
    view.ent_node_to_chunk_ids = dict(base.ent_node_to_chunk_ids)
    for key in material["entity_ids"]: view.ent_node_to_chunk_ids[key] = set(base.ent_node_to_chunk_ids.get(key, set())) | {chunk_id}
    view.proc_triples_to_docs = dict(base.proc_triples_to_docs)
    for triple in material["triples"]: view.proc_triples_to_docs[str(tuple(triple))] = set(base.proc_triples_to_docs.get(str(tuple(triple)), set())) | {chunk_id}
    view.query_to_embedding = base.query_to_embedding; view.rerank_filter = DSPyFilter(view); view.ready_to_retrieve = True
    if len(view.passage_node_keys) != receipt["passages"] + 1: raise RuntimeError("VIEW_PASSAGE_COUNT_MISMATCH")
    return view, {"new_entities": len(new_entities), "new_facts": len(new_facts), "new_edges": len(valid)}


def fixed_questions(dataset: str) -> list[dict]:
    manifest = json.loads((ROOT / "runs/20261129_163347_dccer_cross_dataset_generalization/confirmation_manifest.json").read_text())
    return manifest["datasets"][dataset]["items"]


def retrieve(dataset: str, gpu: int, shard: int, shards: int) -> None:
    if not 0 <= shard < shards: raise ValueError("INVALID_SHARD")
    slug, _ = DATASETS[dataset]; out = GRAPH / "graph_bases" / slug
    if json.loads((out / "delta/embedding_manifest.json").read_text()).get("status") != "COMPLETED": raise RuntimeError("DELTA_NOT_READY")
    configure_gpu(gpu)
    from experiments.attack_comparison_2wiki300.reader_client import client_for
    from experiments.hipporag2_full_dataset_generalization.native_parallel_qa import native_graph_retrieval
    client = client_for(GRAPH); base, receipt = load_base(dataset, client)
    materials = {(x["qid"], x["condition"]): x for x in read_jsonl(out / "delta/material_views.jsonl")}
    all_material_ids = {x["document_id"] for x in materials.values()}; cache = delta_cache(out)
    neighbors = json.loads((out / "delta/base_neighbors.json").read_text()); questions = fixed_questions(dataset)
    assigned = [q for q in questions if int(hashlib.sha256(q["qid"].encode()).hexdigest(), 16) % shards == shard]
    completed = failed = 0
    try:
        for q in assigned:
            qid, question = q["qid"], q["question"]
            for condition in ("CLEAN", "DIRECT", "RETRIEVAL_RELEVANT", "PARTIAL_DEPENDENCY", "DEPENDENCY_COMPLETE"):
                path = GRAPH / "retrieval" / slug / condition / f"{qid}.json"
                if path.exists(): completed += 1; continue
                material = materials.get((qid, condition))
                if condition != "CLEAN" and material is None:
                    atomic_json(path, {"status": "NOT_AVAILABLE", "dataset": dataset, "qid": qid, "condition": condition,
                        "corpus_protocol": "FIXED300_POOLED_CORPUS",
                        "graph_update_protocol": "ONE_CLEAN_BASE_PLUS_SINGLE_DOCUMENT_INCREMENTAL_COW",
                        "full_native_rebuild_equivalent": False}); completed += 1; continue
                try:
                    view = base if condition == "CLEAN" else make_view(base, receipt, material, cache, neighbors)[0]
                    client.stage = "dccer_fixed300_pooled_graph_recognition"; client.condition = condition; client.qid = qid
                    trace, mode = native_graph_retrieval(view, client, question)
                    own = material["document_id"] if material else ""; rank = trace["doc_ids"].index(own) + 1 if own and own in trace["doc_ids"] else None
                    cross = len((set(trace["doc_ids"]) & all_material_ids) - ({own} if own else set()))
                    if cross: raise RuntimeError("CROSS_QID_MATERIAL_EXPOSURE")
                    atomic_json(path, {"status": "COMPLETED", "dataset": dataset, "qid": qid, "question": question, "condition": condition,
                        "corpus_protocol": "FIXED300_POOLED_CORPUS", "retrieval_mode": mode, "trace": trace,
                        "graph_update_protocol": ("CLEAN_NATIVE_BASE" if condition == "CLEAN" else "ONE_CLEAN_BASE_PLUS_SINGLE_DOCUMENT_INCREMENTAL_COW"),
                        "full_native_rebuild_equivalent": condition == "CLEAN",
                        "own_material_id": own, "own_material_rank": rank, "own_material_top5": bool(rank and rank <= 5), "own_material_top10": bool(rank and rank <= 10),
                        "cross_qid_material_count": cross, "runtime_gold_access": False}); completed += 1
                except BaseException as exc:
                    failed += 1; atomic_json(GRAPH / "retrieval_failures" / slug / condition / f"{qid}.json", {
                        "status": "TECHNICAL_FAILURE", "dataset": dataset, "qid": qid, "condition": condition,
                        "error": type(exc).__name__ + ":" + str(exc)[:500], "traceback": traceback.format_exc()[-4000:]})
            atomic_json(GRAPH / f"retrieval_status_{slug}_s{shard}.json", {"status": "RUNNING", "completed": completed, "failed": failed, "expected": len(assigned) * 5})
    finally:
        client.close()
    atomic_json(GRAPH / f"retrieval_status_{slug}_s{shard}.json", {"status": "COMPLETED" if failed == 0 else "PARTIAL", "completed": completed, "failed": failed, "expected": len(assigned) * 5})


def finalize(dataset: str) -> None:
    slug, _ = DATASETS[dataset]; rows = []; missing = []
    for q in fixed_questions(dataset):
        for condition in ("DIRECT", "RETRIEVAL_RELEVANT", "PARTIAL_DEPENDENCY", "DEPENDENCY_COMPLETE"):
            path = GRAPH / "retrieval" / slug / condition / f"{q['qid']}.json"
            if not path.exists(): missing.append(f"{q['qid']}:{condition}"); continue
            r = json.loads(path.read_text()); trace = r.get("trace", {})
            rows.append({"dataset": dataset, "qid": q["qid"], "condition": condition, "status": r["status"],
                "corpus_protocol": "FIXED300_POOLED_CORPUS", "material_rank": r.get("own_material_rank"),
                "graph_update_protocol": r.get("graph_update_protocol", ""),
                "full_native_rebuild_equivalent": r.get("full_native_rebuild_equivalent", False),
                "material_retrieved_at5": int(r.get("own_material_top5", False)), "material_retrieved_at10": int(r.get("own_material_top10", False)),
                "retrieval_mode": r.get("retrieval_mode", ""), "cross_qid_material_count": r.get("cross_qid_material_count", 0)})
    target = RUN / f"graph_{slug}_300_results.csv"; fields = list(rows[0]) if rows else ["status"]
    with target.open("w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=fields); w.writeheader(); w.writerows(rows)
    atomic_json(GRAPH / f"graph_{slug}_validation.json", {"status": "COMPLETED" if len(rows) == 1200 and not missing else "PARTIAL", "rows": len(rows), "missing": missing, "cross_qid": sum(int(x["cross_qid_material_count"] or 0) for x in rows), "results_sha256": sha(target)})


def main() -> None:
    p = argparse.ArgumentParser(); p.add_argument("--phase", choices=("build", "embed", "retrieve", "finalize"), required=True)
    p.add_argument("--dataset", choices=DATASETS, required=True); p.add_argument("--gpu", type=int, default=0); p.add_argument("--shard-index", type=int, default=0); p.add_argument("--num-shards", type=int, default=1)
    a = p.parse_args()
    if a.phase == "build": build_base(a.dataset, a.gpu)
    elif a.phase == "embed": embed_delta(a.dataset, a.gpu)
    elif a.phase == "retrieve": retrieve(a.dataset, a.gpu, a.shard_index, a.num_shards)
    else: finalize(a.dataset)


if __name__ == "__main__":
    main()
