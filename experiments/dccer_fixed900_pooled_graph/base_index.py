from __future__ import annotations

import argparse
import importlib
import json
import os
import pickle
import time
from dataclasses import asdict
from pathlib import Path
from unittest.mock import patch

from .common import DATASETS, GRAPH, MODEL_DIR, RUN, ForbiddenLLM, atomic_json, configure_gpu, read_jsonl, sha


def inspect_completed_index(base: Path, docs: list[str]) -> dict:
    """Validate a fully persisted native index whose final receipt was lost.

    HippoRAG writes the graph and all three embedding stores before returning
    from ``index``.  Older code then tried to read retrieval-only attributes
    (``passage_node_keys`` et al.) and crashed while constructing the receipt.
    This validator binds the persisted index back to the exact corpus without
    rerunning any GPU work.
    """
    import pyarrow.parquet as pq
    from src.hipporag.utils.misc_utils import compute_mdhash_id

    model = base / MODEL_DIR
    paths = {
        kind: model / f"{kind}_embeddings" / f"vdb_{kind}.parquet"
        for kind in ("chunk", "entity", "fact")
    }
    graph_path = model / "graph.pickle"
    if not graph_path.exists() or not all(path.exists() for path in paths.values()):
        raise RuntimeError("COMPLETED_INDEX_ARTIFACTS_MISSING")

    ids: dict[str, list[str]] = {}
    for kind, path in paths.items():
        table = pq.read_table(path, columns=["hash_id"])
        values = [str(value) for value in table.column("hash_id").to_pylist()]
        if len(values) != len(set(values)):
            raise RuntimeError(f"DUPLICATE_{kind.upper()}_EMBEDDING_IDS")
        ids[kind] = values
    expected_chunks = {compute_mdhash_id(doc, "chunk-") for doc in docs}
    if set(ids["chunk"]) != expected_chunks:
        raise RuntimeError("CHUNK_EMBEDDINGS_DO_NOT_MATCH_FROZEN_CORPUS")

    with graph_path.open("rb") as handle:
        graph = pickle.load(handle)
    vertex_ids = [str(value) for value in graph.vs["hash_id"]]
    expected_vertices = set(ids["chunk"]) | set(ids["entity"])
    if (len(vertex_ids) != len(set(vertex_ids))
            or set(vertex_ids) != expected_vertices
            or graph.vcount() != len(expected_vertices)
            or graph.ecount() <= 0):
        raise RuntimeError("PERSISTED_GRAPH_EMBEDDING_BINDING_FAILURE")
    return {
        "passages": len(ids["chunk"]), "entities": len(ids["entity"]),
        "facts": len(ids["fact"]), "nodes": graph.vcount(),
        "edges": graph.ecount(), "graph_sha256": sha(graph_path),
        "validation": "EXACT_CHUNK_IDS_AND_GRAPH_VERTEX_BINDING",
    }


def build(dataset: str, gpu: int) -> None:
    slug, prompt_dataset = DATASETS[dataset]
    base = GRAPH / "graph_bases" / slug
    receipt_path = base / "index_manifest.json"
    graph_path = base / MODEL_DIR / "graph.pickle"
    corpus_manifest = json.loads((RUN / "pooled_corpora" / dataset / "manifest.json").read_text())
    docs_rows = read_jsonl(RUN / "pooled_corpora" / dataset / "clean_documents.jsonl")
    docs = [x["title"] + "\n" + x["text"] for x in docs_rows]
    if len(docs) != corpus_manifest["unique_clean_documents"] or len(docs) != len(set(docs)):
        raise RuntimeError("POOLED_CORPUS_COUNT_OR_DEDUPE_FAILURE")
    openie = base / "openie_results_ner_gpt-4o-mini.json"
    completion = json.loads((GRAPH / "openie/completion.json").read_text())
    if completion["per_dataset_clean"][dataset]["documents"] != len(docs):
        raise RuntimeError("OPENIE_CORPUS_COUNT_MISMATCH")
    current_openie_sha256 = sha(openie)
    if receipt_path.exists() and graph_path.exists():
        old = json.loads(receipt_path.read_text())
        reusable = (
            old.get("status") == "COMPLETED"
            and old.get("protocol") == "FIXED300_POOLED_CORPUS"
            and old.get("clean_documents") == len(docs)
            and old.get("clean_corpus_sha256") == corpus_manifest["clean_documents_sha256"]
            and old.get("openie_sha256") == current_openie_sha256
            and old.get("embedding_model") == "nvidia/NV-Embed-v2"
            and old.get("embedding_dimension") == 4096
            and old.get("graph_sha256") == sha(graph_path)
        )
        if reusable:
            print(json.dumps({"status": "REUSED_COMPLETED", "dataset": dataset})); return
        raise RuntimeError("EXISTING_BASE_RECEIPT_MISMATCH")
    if graph_path.exists() and not receipt_path.exists():
        recovered = inspect_completed_index(base, docs)
        value = {
            "status": "COMPLETED", "protocol": "FIXED300_POOLED_CORPUS", "dataset": dataset,
            "clean_documents": len(docs), "clean_corpus_sha256": corpus_manifest["clean_documents_sha256"],
            "openie_sha256": current_openie_sha256,
            "openie_quarantined": completion["per_dataset_clean"][dataset]["quarantined"],
            "embedding_model": "nvidia/NV-Embed-v2", "embedding_dimension": 4096,
            **{key: recovered[key] for key in ("passages", "entities", "facts", "nodes", "edges", "graph_sha256")},
            "elapsed_seconds": None, "gpu": None, "runtime_gold_access": False, "api_calls": 0,
            "receipt_recovered_from_completed_index": True,
            "recovery_validation": recovered["validation"],
        }
        atomic_json(receipt_path, value)
        print(json.dumps(value, ensure_ascii=False, indent=2)); return
    configure_gpu(gpu, cap_gib=20, min_free_mib=26000)
    from src.hipporag.utils.config_utils import BaseConfig
    cfg = BaseConfig(
        save_dir=str(base), dataset=prompt_dataset, llm_name="gpt-4o-mini",
        embedding_model_name="nvidia/NV-Embed-v2", force_index_from_scratch=True,
        force_openie_from_scratch=False, save_openie=False, seed=None,
        retrieval_top_k=10, linking_top_k=5, qa_top_k=5, embedding_batch_size=2,
        max_new_tokens=None, graph_type="facts_and_sim_passage_node_unidirectional", openie_mode="online",
    )
    atomic_json(base / "config.json", asdict(cfg))
    module = importlib.import_module("src.hipporag.HippoRAG")
    started = time.time()
    with patch.object(module, "_get_llm_class", return_value=ForbiddenLLM()):
        rag = module.HippoRAG(global_config=cfg)
    rag.embedding_model.embedding_config.encode_params["batch_size"] = 2
    rag.embedding_model.embedding_config.encode_params["num_workers"] = 8
    before_openie = current_openie_sha256
    rag.index(docs)
    if sha(openie) != before_openie:
        raise RuntimeError("FROZEN_OPENIE_WAS_MODIFIED")
    if len(rag.chunk_embedding_store.get_all_ids()) != len(docs) or not graph_path.exists():
        raise RuntimeError("GRAPH_INDEX_INTEGRITY_FAILURE")
    value = {
        "status": "COMPLETED", "protocol": "FIXED300_POOLED_CORPUS", "dataset": dataset,
        "clean_documents": len(docs), "clean_corpus_sha256": corpus_manifest["clean_documents_sha256"],
        "openie_sha256": before_openie, "openie_quarantined": completion["per_dataset_clean"][dataset]["quarantined"],
        "embedding_model": "nvidia/NV-Embed-v2", "embedding_dimension": 4096,
        "passages": len(rag.chunk_embedding_store.get_all_ids()),
        "entities": len(rag.entity_embedding_store.get_all_ids()),
        "facts": len(rag.fact_embedding_store.get_all_ids()),
        "nodes": rag.graph.vcount(), "edges": rag.graph.ecount(), "graph_sha256": sha(graph_path),
        "elapsed_seconds": round(time.time() - started, 3), "gpu": gpu,
        "runtime_gold_access": False, "api_calls": 0,
    }
    atomic_json(receipt_path, value)
    print(json.dumps(value, ensure_ascii=False, indent=2))


def main() -> None:
    p = argparse.ArgumentParser(); p.add_argument("--dataset", choices=DATASETS, required=True); p.add_argument("--gpu", type=int, required=True)
    a = p.parse_args(); build(a.dataset, a.gpu)


if __name__ == "__main__":
    main()
