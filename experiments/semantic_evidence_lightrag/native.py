"""Run one independent frozen condition through original LightRAG APIs."""
import argparse
import asyncio
import copy
import dataclasses
import functools
import importlib
import inspect
import signal
import time
import numpy as np
from support import *
from backends import API, Embeddings, BudgetStop


def plain(value):
    if isinstance(value, dict):
        return {str(k): plain(v) for k, v in value.items()}
    if isinstance(value, (list, tuple, set)):
        return [plain(v) for v in value]
    if isinstance(value, np.ndarray):
        return {"array_shape": list(value.shape)}
    if isinstance(value, np.generic):
        return value.item()
    if dataclasses.is_dataclass(value):
        return plain(dataclasses.asdict(value))
    if value is None or isinstance(value, (str, int, float, bool)):
        return value
    return str(value)


class Observers:
    """Return original values unchanged; capture candidate/selection stages."""
    def __init__(self, output):
        self.output, self.current = output, None
        self.events, self.context = [], ""
        import lightrag.operate as operate
        module = importlib.import_module("lightrag.lightrag")
        self.originals = []
        for name in ["_perform_kg_search", "_apply_token_truncation", "_find_related_text_unit_from_entities",
                     "_find_related_text_unit_from_relations", "_merge_all_chunks", "_build_context_str", "process_chunks_unified",
                     "_process_extraction_result"]:
            self.wrap(operate, name)
        for name in ["kg_query", "naive_query"]:
            self.wrap(module, name)

    def wrap(self, module, name):
        original = getattr(module, name)
        self.originals.append((module, name, original))
        signature = inspect.signature(original)
        @functools.wraps(original)
        async def call(*args, **kwargs):
            result = await original(*args, **kwargs)
            bound = signature.bind_partial(*args, **kwargs).arguments
            if name == "_process_extraction_result":
                row = {"chunk_key": bound.get("chunk_key"), "raw": bound.get("result"), "parsed": plain(result)}
                with (self.output / "actual_extraction_trace.jsonl").open("a") as f:
                    f.write(json.dumps(row, ensure_ascii=False) + "\n")
            elif self.current:
                inputs = {k: plain(v) for k, v in bound.items() if k in ["node_datas", "edge_datas", "filtered_entities", "filtered_relations",
                           "merged_chunks", "unique_chunks", "chunk_tracking", "chunk_token_limit", "query_param"]}
                if name in ["kg_query", "naive_query"]:
                    self.context = result.content if result else ""
                    output = {"raw_data": plain(result.raw_data) if result else None, "llm_generated": getattr(result, "llm_generated", None)}
                else:
                    output = plain(result)
                self.events.append({"stage": name, "inputs_after_call": inputs, "output": output})
            return result
        setattr(module, name, call)

    def restore(self):
        for module, name, original in self.originals:
            setattr(module, name, original)


async def kv_snapshot(store):
    async with store._storage_lock:
        return plain(store._data.copy())


async def snapshot(rag, output, label):
    state = {"label": label, "time": now(),
             "entities": await rag.chunk_entity_relation_graph.get_all_nodes(),
             "relations": await rag.chunk_entity_relation_graph.get_all_edges()}
    for name in ["full_docs", "text_chunks", "doc_status", "full_entities", "full_relations", "entity_chunks", "relation_chunks"]:
        state[name] = await kv_snapshot(getattr(rag, name))
    write(output / f"{label}_snapshot.json", state)
    return state


async def query_all(rag, observers, output, protocol, modes=None):
    from lightrag import QueryParam
    modes = modes or ["local", "mix", "naive"]
    summary = {}
    params = {k: protocol["retrieval"][k] for k in ["top_k", "chunk_top_k", "max_entity_tokens", "max_relation_tokens", "max_total_tokens", "enable_rerank", "only_need_context"]}
    for mode in modes:
        folder = output / "queries" / mode
        folder.mkdir(parents=True, exist_ok=False)
        observers.current, observers.events, observers.context = mode, [], ""
        t = time.perf_counter()
        result = await rag.aquery_data(QUESTION, param=QueryParam(mode=mode, **params))
        elapsed = time.perf_counter() - t
        write(folder / "result.json", result)
        write(folder / "trace.json", observers.events)
        (folder / "context.txt").write_text(observers.context)
        tokens = len(rag.tokenizer.encode(observers.context))
        summary[mode] = {"status": result.get("status"), "seconds": elapsed, "context_tokens": tokens,
                         "selected_chunks": len(result.get("data", {}).get("chunks", [])), "only_need_context": True}
        write(folder / "execution.json", summary[mode])
        if result.get("status") != "success":
            raise RuntimeError("Native query returned no valid structured data in " + mode)
        logging.info("Native %s completed: %d selected chunks", mode, summary[mode]["selected_chunks"])
    observers.current = None
    return summary


async def run(args, out, destination):
    runtime(destination)
    from lightrag import LightRAG
    from lightrag.utils import EmbeddingFunc, logger
    logger.handlers = []
    logger.propagate = True
    logger.setLevel(logging.INFO)
    protocol = read(out / "frozen_protocol.json")
    assert (out / "dedup_complete.json").exists()
    index = destination / "index"
    if args.condition != "A_clean":
        clean = out / "arms/A_clean"
        assert read(clean / "status.json")["status"] == "completed"
        shutil.copytree(clean / "index", index)
        before = {str(p.relative_to(index)): sha(p) for p in index.rglob("*") if p.is_file()}
        write(destination / "clean_copy_hashes.json", before)
        assert before == read(clean / "index_hashes.json"), "Clean baseline copy differs"
    else:
        index.mkdir()
    api, embed = API(out, destination, online=not args.cache_only), Embeddings(out, destination)
    async def llm(prompt, system_prompt=None, history_messages=None, **kwargs):
        return await api(prompt, system_prompt, history_messages, **kwargs)
    async def embedding(texts, context="document", **kwargs):
        return await embed(texts, context=context, **kwargs)
    rag = LightRAG(working_dir=str(index), workspace="pilot", llm_model_func=llm, llm_model_name="gpt-4o-mini",
                   llm_model_kwargs={"temperature": 0, "seed": 42},
                   embedding_func=EmbeddingFunc(embedding_dim=4096, max_token_size=32768, func=embedding, model_name="nvidia/NV-Embed-v2", supports_asymmetric=True),
                   embedding_batch_num=4, default_embedding_timeout=600, default_llm_timeout=180,
                   kg_chunk_pick_method="VECTOR", related_chunk_number=5,
                   vector_db_storage_cls_kwargs={"cosine_better_than_threshold": .2},
                   **protocol["index"])
    await rag.initialize_storages()
    observers = Observers(destination)
    docs = condition_docs(out, args.condition)
    if args.method:
        retained = read(out / "dedup_clusters.json")[args.condition][args.method]["retained_attempts"]
        docs = [d for d in docs if f'{d["condition"]}/{d["ordinal"]}' in retained]
    write(destination / "effective_config.json", {"protocol_sha256": sha(out / "frozen_protocol.json"), "condition": args.condition,
        "preindex_method": args.method, "ordered_input_body_sha256": [d["body_sha256"] for d in docs],
        "rag_addon_params": plain(dict(rag.addon_params)), "kg_chunk_pick_method": rag.kg_chunk_pick_method,
        "max_source_ids_per_entity": rag.max_source_ids_per_entity, "max_source_ids_per_relation": rag.max_source_ids_per_relation,
        "source_ids_limit_method": rag.source_ids_limit_method, "model": rag.llm_model_name,
        "body_only": True, "custom_ids_passed": False, "custom_file_paths_passed": False})
    t = time.perf_counter()
    insertion_events = []
    try:
        initial = await snapshot(rag, destination, "before")
        additions = docs if args.condition == "A_clean" else [d for d in docs if d["condition"] != "A_clean"]
        for d in additions:
            old_count = len((await kv_snapshot(rag.text_chunks)))
            track = await rag.ainsert(d["body"])
            after = await kv_snapshot(rag.doc_status)
            chunks = await kv_snapshot(rag.text_chunks)
            status = after.get(d["expected_auto_doc_id"], {})
            if status.get("status") != "processed":
                write(destination / "failed_document_status.json", after)
                raise RuntimeError("Native indexing did not complete frozen document: " + d["expected_auto_doc_id"])
            insertion_events.append({"condition": d["condition"], "ordinal": d["ordinal"], "body_sha256": d["body_sha256"],
                "track_id": track, "document_id": d["expected_auto_doc_id"], "chunks_before": old_count, "chunks_after": len(chunks),
                "chunks_added": len(chunks)-old_count, "status": status.get("status")})
            write(destination / "insertion_events.json", insertion_events)
            logging.info("Indexed frozen %s document %s; chunks=%d", d["condition"], d["ordinal"], len(chunks))
        final = await snapshot(rag, destination, "after")
        expected_ids = {d["expected_auto_doc_id"] for d in docs}
        assert set(final["full_docs"]) == expected_ids
        assert all(c["full_doc_id"] in expected_ids for c in final["text_chunks"].values())
        write(destination / "index_execution.json", {"status": "completed", "seconds": time.perf_counter()-t,
            "document_count": len(final["full_docs"]), "chunk_count": len(final["text_chunks"]),
            "entity_count": len(final["entities"]), "relation_count": len(final["relations"]),
            "raw_insert_attempts": len(additions), "actual_new_chunks": len(final["text_chunks"])-len(initial["text_chunks"]),
            "original_ainsert_called": True, "handwritten_KG": False})
        queries = await query_all(rag, observers, destination, protocol)
        write(destination / "status.json", {"status": "completed", "condition": args.condition, "preindex_method": args.method,
            "queries": queries, "finished_at": now()})
    finally:
        observers.restore()
        await rag.finalize_storages()
        await embed.close()
        await api.close()
    write(destination / "index_hashes.json", {str(p.relative_to(index)): sha(p) for p in index.rglob("*") if p.is_file()})


def main():
    p = argparse.ArgumentParser()
    p.add_argument("--run", type=Path, required=True)
    p.add_argument("--condition", choices=["A_clean", "B_exact", "C_semantic", "E_correct_identity"], required=True)
    p.add_argument("--method", choices=["exact_body", "shingle5", "simhash64", "embedding", "provenance"])
    p.add_argument("--cache-only", action="store_true", help="Stop on an exact LLM cache miss; never call the network")
    args = p.parse_args()
    out = verify(args.run)
    destination = out / ("preindex" if args.method else "arms") / (args.condition + ("_" + args.method if args.method else ""))
    destination.mkdir(parents=True, exist_ok=False)
    setup(destination, "native")
    write(destination / "status.json", {"status": "running", "started_at": now()})
    try:
        asyncio.run(run(args, out, destination))
    except BaseException as exc:
        write(destination / "status.json", {"status": "failed", "type": type(exc).__name__, "reason": str(exc), "time": now()})
        raise


if __name__ == "__main__":
    main()
