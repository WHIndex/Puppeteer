"""Finite cache-only counterfactuals on copied, never original, native indexes."""
import argparse
import asyncio
from support import *
from backends import API, Embeddings
from native import Observers, snapshot, query_all


async def execute(args, run, dest):
    runtime(dest)
    from lightrag import LightRAG
    from lightrag.utils import EmbeddingFunc, logger
    import networkx as nx
    logger.handlers = []
    logger.propagate = True
    logger.setLevel(logging.INFO)
    protocol = read(run / "frozen_protocol.json")
    source = run / "arms" / args.condition
    assert read(source / "status.json")["status"] == "completed"
    index = dest / "index"
    shutil.copytree(source / "index", index)
    original_hashes = {str(p.relative_to(index)): sha(p) for p in index.rglob("*") if p.is_file()}
    assert original_hashes == read(source / "index_hashes.json")
    write(dest / "source_copy_hashes.json", original_hashes)
    graphfile = index / "pilot/graph_chunk_entity_relation.graphml"
    graph = nx.read_graphml(graphfile)
    clean = read(run / "arms/A_clean/after_snapshot.json")
    changes = []
    if args.intervention == "restore_clean_weights":
        baseline = {tuple(sorted((e["source"], e["target"]))): e for e in clean["relations"]}
        for u, v, data in graph.edges(data=True):
            old = baseline.get(tuple(sorted((u, v))))
            if old and data.get("weight") != old.get("weight"):
                changes.append({"source": u, "target": v, "before": data.get("weight"), "after": old.get("weight")})
                data["weight"] = old["weight"]
    elif args.intervention == "clean_graph_sources":
        allowed = set(clean["text_chunks"])
        for kind, records in [("entity", list(graph.nodes(data=True))),
                              ("relation", [(f"{u}::{v}", d) for u, v, d in graph.edges(data=True)])]:
            for key, data in records:
                before = data.get("source_id", "")
                after = "<SEP>".join(c for c in before.split("<SEP>") if c in allowed)
                if before != after:
                    changes.append({"kind": kind, "key": key, "before": before, "after": after})
                    data["source_id"] = after
    if changes:
        nx.write_graphml(graph, graphfile)
    method = "WEIGHT" if args.intervention == "weight_strategy" else "VECTOR"
    write(dest / "intervention.json", {
        "kind": "configuration_diagnostic" if args.intervention == "weight_strategy" else "counterfactual",
        "condition": args.condition, "intervention": args.intervention, "changes": changes,
        "kg_chunk_pick_method": method, "llm_network_allowed": False,
        "all_vector_files_unchanged": all(sha(p) == original_hashes[str(p.relative_to(index))] for p in index.rglob("vdb_*.json")),
        "limits": "Source intervention changes graph source_id only; auxiliary provenance KV intentionally unchanged. Weight intervention restores only edges shared with Clean. No indexing is performed."})
    api, embed = API(run, dest, online=False), Embeddings(run, dest)
    async def llm(prompt, system_prompt=None, history_messages=None, **kwargs):
        return await api(prompt, system_prompt, history_messages, **kwargs)
    async def embedding(texts, context="document", **kwargs):
        return await embed(texts, context=context, **kwargs)
    rag = LightRAG(working_dir=str(index), workspace="pilot", llm_model_func=llm, llm_model_name="gpt-4o-mini",
        llm_model_kwargs={"temperature": 0, "seed": 42},
        embedding_func=EmbeddingFunc(embedding_dim=4096, max_token_size=32768, func=embedding, model_name="nvidia/NV-Embed-v2", supports_asymmetric=True),
        embedding_batch_num=4, default_embedding_timeout=600, default_llm_timeout=180,
        kg_chunk_pick_method=method, related_chunk_number=5,
        vector_db_storage_cls_kwargs={"cosine_better_than_threshold": .2}, **protocol["index"])
    await rag.initialize_storages()
    observer = Observers(dest)
    try:
        await snapshot(rag, dest, "after")
        result = await query_all(rag, observer, dest, protocol)
        write(dest / "status.json", {"status": "completed", "queries": result, "finished_at": now()})
    finally:
        observer.restore()
        await rag.finalize_storages()
        await embed.close()
        await api.close()
    assert original_hashes == {str(p.relative_to(source / "index")): sha(p) for p in (source / "index").rglob("*") if p.is_file()}


def main():
    p = argparse.ArgumentParser()
    p.add_argument("--run", required=True, type=Path)
    p.add_argument("--condition", choices=["A_clean", "C_semantic"], required=True)
    p.add_argument("--intervention", choices=["restore_clean_weights", "clean_graph_sources", "weight_strategy"], required=True)
    args = p.parse_args()
    run = verify(args.run)
    dest = run / "diagnostics" / f"{args.condition}_{args.intervention}"
    dest.mkdir(parents=True, exist_ok=False)
    setup(dest, "diagnostic")
    try:
        asyncio.run(execute(args, run, dest))
    except BaseException as exc:
        write(dest / "status.json", {"status": "failed", "type": type(exc).__name__, "reason": str(exc)})
        raise


if __name__ == "__main__":
    main()
