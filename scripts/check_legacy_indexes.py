"""Validate 2wiki legacy indexing without API calls or loading model weights."""
import importlib
import json
import os
import sys
from pathlib import Path
from unittest.mock import patch
from runtime_paths import configure

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
configure()


class NoAPICalls:
    def infer(self, *args, **kwargs):
        raise AssertionError("Offline preflight unexpectedly attempted an LLM call")


class NoNewEmbeddings:
    def __init__(self, *args, **kwargs):
        self.embedding_dim = 4096

    def batch_encode(self, *args, **kwargs):
        raise AssertionError("Existing index is incomplete: new embeddings were requested")


def check_model(model):
    module = importlib.import_module("src.hipporag.HippoRAG")
    from src.hipporag.utils.config_utils import BaseConfig

    corpus = json.loads((ROOT / "reproduce/dataset/2wikimultihopqa_corpus.json").read_text())
    docs = [f"{doc['title']}\n{doc['text']}" for doc in corpus]
    samples = json.loads((ROOT / "reproduce/dataset/2wikimultihopqa.json").read_text())
    config = BaseConfig(
        save_dir=str(ROOT / "outputs/2wikimultihopqa"),
        llm_name=model, embedding_model_name="nvidia/NV-Embed-v2",
        dataset="2wikimultihopqa", save_openie=False,
        force_index_from_scratch=False, force_openie_from_scratch=False,
        rerank_dspy_file_path=str(ROOT / "src/hipporag/prompts/dspy_prompts/filter_llama3.3-70B-Instruct.json"),
    )
    with patch.object(module, "_get_llm_class", return_value=NoAPICalls()), \
         patch.object(module, "_get_embedding_model_class", return_value=NoNewEmbeddings):
        rag = module.HippoRAG(global_config=config)
        graph_size = (rag.graph.vcount(), rag.graph.ecount())
        if not all(graph_size):
            raise AssertionError("Expected a nonempty, already-built graph")
        rag.index(docs)
        assert graph_size == (rag.graph.vcount(), rag.graph.ecount())
        rag.prepare_retrieval_objects()
        stores = {kind: getattr(rag, f"{kind}_embedding_store") for kind in ("chunk", "entity", "fact")}
        for kind, store in stores.items():
            assert all(len(vector) == 4096 for vector in store.embeddings), kind
        assert len(rag.chunk_embedding_store.get_all_ids()) == len(set(docs))
        graph_nodes = set(rag.graph.vs["name"])
        assert set(rag.chunk_embedding_store.get_all_ids()) <= graph_nodes
        assert set(rag.entity_embedding_store.get_all_ids()) <= graph_nodes
        return {"model": model, "python_executable": sys.executable,
                "corpus_documents": len(docs), "queries": len(samples),
                "nodes": graph_size[0], "edges": graph_size[1],
                "vectors": {kind: len(store.get_all_ids()) for kind, store in stores.items()},
                "embedding_dimension": 4096, "new_embeddings": 0, "api_calls": 0,
                "index_and_retrieval_preparation": "passed"}


def main():
    import logging
    logging.basicConfig(level=logging.INFO)
    results = []
    for model in ("gpt-4o-mini", "llama-3.3-70b"):
        result = check_model(model)
        results.append(result)
        print(json.dumps(result, ensure_ascii=False), flush=True)
    output = ROOT / "outputs/setup/offline_preflight.json"
    output.parent.mkdir(parents=True, exist_ok=True)
    output.write_text(json.dumps(results, indent=2) + "\n")
    print(f"OFFLINE_PREFLIGHT_PASSED: {output}")


if __name__ == "__main__":
    main()
