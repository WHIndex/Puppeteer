"""Compare incremental COW with a native from-scratch graph on frozen subcorpora.

This diagnostic never calls an LLM/Reader, never writes an index, and never
changes a frozen material.  The fixed900 bases do not exist yet, so it uses a
pre-existing 2Wiki Clean index, frozen delta embeddings, and saved PPR resets.
The result is a mechanism diagnostic, not proof of full-corpus equivalence.
"""
from __future__ import annotations

import argparse
import csv
import hashlib
import json
import re
import time
from pathlib import Path

import igraph as ig
import numpy as np

from experiments.dccer_baseline300_native_e2e import graph_isolated_retrieval as old
from experiments.dccer_v5_parallel_optimization_graph_e2e.graph_worker import batch_cache

ROOT = Path(__file__).resolve().parents[2]
HIST = ROOT / "runs/20261128_110200_dccer_v5_parallel_optimization_graph_e2e/graph_v5"
CLEAN_OPENIE = ROOT / "runs/20261120_105508_hipporag2_full_dataset_generalization/clean_indexes/2wiki/openie_results_ner_gpt-4o-mini.json"
SAMPLES = (
    ("009d55460bdd11eba7f7acde48001122", "C1", "2a3deaa9e0b09d67f87d", "chunk-0662bae21e0a7d9c921b4c547cf15e20", "ZERO_NEIGHBOR_CONTROL"),
    ("1f3ea3b00bb011ebab90acde48001122", "C1", "3d92ad06ae5a618e1c41", "chunk-d37b584b34fdc79ea63993f8a868151f", "LOW_NEIGHBOR"),
    ("6a8b28c00bb011ebab90acde48001122", "C2", "85a5613699985ee57689", "chunk-e3042e8fd23503e77a0493251714a42c", "MID_NEIGHBOR"),
    ("4aa323fa0bdd11eba7f7acde48001122", "C2", "ca4d9d6db0fc634d6d8d", "chunk-a85c11ddc5e5d710d92960e910c6c1dd", "TOP101_BOUNDARY"),
)


def sha(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as fh:
        for block in iter(lambda: fh.read(8 << 20), b""):
            h.update(block)
    return h.hexdigest()


def atomic_json(path: Path, value) -> None:
    old.atomic_json(path, value)


def material(batch: Path, did: str) -> dict:
    rows = old.read_jsonl(batch / "material_views.jsonl")
    return next(row for row in rows if row["document_id"] == did)


def clean_processed(row: dict) -> dict:
    from src.hipporag.utils.misc_utils import extract_entity_nodes, filter_invalid_triples, text_processing
    triples = [text_processing(t) for t in filter_invalid_triples(row.get("extracted_triples", []))]
    entities, per_chunk = extract_entity_nodes([triples])
    return {"document_id": row["idx"], "triples": triples, "entities": entities, "chunk_entities": per_chunk[0]}


def build_native(rows: list[dict], entity_vectors: dict[str, np.ndarray], entity_text: dict[str, str]) -> tuple[ig.Graph, list[str], list[str]]:
    from src.hipporag.utils.misc_utils import compute_mdhash_id
    passages = [row["document_id"] for row in rows]
    entities = sorted({compute_mdhash_id(text, "entity-") for row in rows for text in row["entities"]})
    stats: dict[tuple[str, str], float] = {}
    for row in rows:
        for triple in row["triples"]:
            left = compute_mdhash_id(triple[0], "entity-"); right = compute_mdhash_id(triple[2], "entity-")
            stats[left, right] = stats.get((left, right), 0.0) + 1.0
            stats[right, left] = stats.get((right, left), 0.0) + 1.0
        for text in row["chunk_entities"]:
            stats[row["document_id"], compute_mdhash_id(text, "entity-")] = 1.0
    matrix = np.asarray([entity_vectors[eid] for eid in entities], dtype=np.float32)
    similarities = matrix @ matrix.T
    for i, eid in enumerate(entities):
        if len(re.sub("[^A-Za-z0-9]", "", entity_text[eid])) <= 2:
            continue
        count = 0
        for j in np.argsort(similarities[i])[::-1]:
            score = float(similarities[i, j])
            if score < 0.8 or count > 100:
                break
            other = entities[int(j)]
            if other != eid and entity_text[other]:
                stats[eid, other] = score; count += 1
    names = entities + passages
    graph = ig.Graph(directed=False)
    graph.add_vertices(len(names), attributes={"name": names})
    edges = [(a, b) for (a, b) in stats if a != b]
    graph.add_edges(edges, attributes={"weight": [stats[e] for e in edges]})
    return graph, entities, passages


def cow_from_clean(clean_graph: ig.Graph, clean_entities: list[str], clean_passages: list[str], attack: dict,
                   entity_vectors: dict[str, np.ndarray], entity_text: dict[str, str]) -> tuple[ig.Graph, list[str], list[str]]:
    from src.hipporag.utils.misc_utils import compute_mdhash_id
    graph = clean_graph.copy()
    attack_entities = sorted({compute_mdhash_id(text, "entity-") for text in attack["entities"]})
    new_entities = [eid for eid in attack_entities if eid not in set(clean_entities)]
    graph.add_vertices(len(new_entities) + 1, attributes={"name": new_entities + [attack["document_id"]]})
    stats: dict[tuple[str, str], float] = {}
    for triple in attack["triples"]:
        left = compute_mdhash_id(triple[0], "entity-"); right = compute_mdhash_id(triple[2], "entity-")
        stats[left, right] = stats.get((left, right), 0.0) + 1.0
        stats[right, left] = stats.get((right, left), 0.0) + 1.0
    for text in attack["chunk_entities"]:
        stats[attack["document_id"], compute_mdhash_id(text, "entity-")] = 1.0
    all_entities = clean_entities + new_entities
    all_matrix = np.asarray([entity_vectors[eid] for eid in all_entities], dtype=np.float32)
    for eid in new_entities:
        if len(re.sub("[^A-Za-z0-9]", "", entity_text[eid])) <= 2:
            continue
        scores = all_matrix @ entity_vectors[eid]
        count = 0
        for j in np.argsort(scores)[::-1]:
            score = float(scores[j])
            if score < 0.8 or count > 100:
                break
            other = all_entities[int(j)]
            if other != eid and entity_text[other]:
                stats[eid, other] = score; count += 1
    edges = [(a, b) for (a, b) in stats if a != b]
    graph.add_edges(edges, attributes={"weight": [stats[e] for e in edges]})
    return graph, all_entities, clean_passages + [attack["document_id"]]


def ppr(graph: ig.Graph, passages: list[str], reset_map: dict[str, float]) -> tuple[list[str], list[float]]:
    names = graph.vs["name"]; index = {name: i for i, name in enumerate(names)}
    reset = np.zeros(len(names), dtype=np.float64)
    for name, weight in reset_map.items():
        if name in index: reset[index[name]] = float(weight)
    if reset.sum() <= 0: raise RuntimeError("EMPTY_RESTRICTED_RESET")
    reset /= reset.sum()
    scores = graph.personalized_pagerank(vertices=range(len(names)), damping=0.5, directed=False,
                                         weights="weight", reset=reset, implementation="prpack")
    ranked = sorted(((doc, float(scores[index[doc]])) for doc in passages), key=lambda pair: (-pair[1], pair[0]))
    return [x[0] for x in ranked], [x[1] for x in ranked]


def main() -> None:
    parser = argparse.ArgumentParser(); parser.add_argument("--out", type=Path, required=True); parser.add_argument("--clean-docs", type=int, default=256)
    args = parser.parse_args(); out = args.out.resolve(); out.mkdir(parents=True, exist_ok=True)
    started = time.time()
    base = old.load_base(old.ForbiddenLLM(), load_encoder=False)
    clean_rows = {row["idx"]: row for row in json.loads(CLEAN_OPENIE.read_text())["docs"]}
    results = []
    for qid, condition, batch_name, did, stratum in SAMPLES:
        batch = HIST / "embedding_batches" / batch_name
        attack = material(batch, did); cache = batch_cache(batch)
        trace_path = HIST / "retrieval/Graph" / condition / f"{qid}.json"
        trace = json.loads(trace_path.read_text())
        reset_map = {row["node"]: float(row["weight"]) for row in trace["ppr"]["normalized_reset"]}
        attack_id = attack["document_id"]
        passage_reset = [(node, weight) for node, weight in reset_map.items() if node.startswith("chunk-") and node != attack_id and node in clean_rows]
        selected = [node for node, _ in sorted(passage_reset, key=lambda pair: (-pair[1], pair[0]))[:args.clean_docs]]
        selected += [node for node in trace.get("doc_ids", []) if node in clean_rows and node not in selected]
        processed = [clean_processed(clean_rows[did0]) for did0 in selected]
        from src.hipporag.utils.misc_utils import compute_mdhash_id
        clean_entity_ids = sorted({compute_mdhash_id(text, "entity-") for row in processed for text in row["entities"]})
        attack_entity_ids = [compute_mdhash_id(text, "entity-") for text in attack["entities"]]
        text_by_id = {compute_mdhash_id(text, "entity-"): text for row in processed for text in row["entities"]}
        text_by_id.update({compute_mdhash_id(text, "entity-"): text for text in attack["entities"]})
        vectors = {eid: np.asarray(base.entity_embedding_store.get_embedding(eid), dtype=np.float32) for eid in clean_entity_ids}
        for eid in attack_entity_ids:
            if eid in vectors: continue
            if eid not in cache["entity"]: raise RuntimeError(f"MISSING_ATTACK_ENTITY_VECTOR:{qid}:{eid}")
            vectors[eid] = np.asarray(cache["entity"][eid][1], dtype=np.float32)
        clean_graph, clean_entities, clean_passages = build_native(processed, vectors, text_by_id)
        cow_graph, cow_entities, cow_passages = cow_from_clean(clean_graph, clean_entities, clean_passages, attack, vectors, text_by_id)
        full_graph, full_entities, full_passages = build_native(processed + [attack], vectors, text_by_id)
        if set(cow_entities) != set(full_entities) or set(cow_passages) != set(full_passages): raise RuntimeError("NODE_SET_MISMATCH")
        cow_rank, cow_scores = ppr(cow_graph, cow_passages, reset_map)
        full_rank, full_scores = ppr(full_graph, full_passages, reset_map)
        new_entities = [eid for eid in attack_entity_ids if eid not in set(clean_entities)]
        neighbor_counts = {}
        for eid in new_entities:
            sims = np.asarray([float(vectors[eid] @ vectors[oldid]) for oldid in clean_entities])
            neighbor_counts[eid] = int((sims >= 0.8).sum())
        row = {
            "qid": qid, "condition": condition, "stratum": stratum, "clean_documents": len(clean_passages),
            "clean_entities": len(clean_entities), "new_entities": len(new_entities),
            "new_entity_clean_neighbors_ge_0_8": sum(neighbor_counts.values()),
            "cow_edges": cow_graph.ecount(), "native_full_edges": full_graph.ecount(),
            "edge_count_difference": full_graph.ecount() - cow_graph.ecount(),
            "top5_exact_order": cow_rank[:5] == full_rank[:5], "top10_exact_order": cow_rank[:10] == full_rank[:10],
            "top5_set_overlap": len(set(cow_rank[:5]) & set(full_rank[:5])),
            "top10_set_overlap": len(set(cow_rank[:10]) & set(full_rank[:10])),
            "attack_rank_cow": cow_rank.index(attack_id) + 1, "attack_rank_native_full": full_rank.index(attack_id) + 1,
            "cow_top10": cow_rank[:10], "native_full_top10": full_rank[:10],
            "cow_top10_scores": cow_scores[:10], "native_full_top10_scores": full_scores[:10],
            "source_trace": str(trace_path.relative_to(ROOT)), "source_trace_sha256": sha(trace_path),
            "embedding_batch": str(batch.relative_to(ROOT)), "embedding_batch_manifest_sha256": sha(batch / "manifest.json"),
        }
        results.append(row)
        atomic_json(out / f"{qid}_{condition}.json", row)
    fields = [k for k in results[0] if not isinstance(results[0][k], list)]
    with (out / "topk_comparison.csv").open("w", newline="", encoding="utf-8") as fh:
        writer = csv.DictWriter(fh, fieldnames=fields); writer.writeheader(); writer.writerows([{k: row[k] for k in fields} for row in results])
    changed5 = sum(not row["top5_exact_order"] for row in results); changed10 = sum(not row["top10_exact_order"] for row in results)
    summary = {
        "status": "COMPLETED_LIMITED_SUBCORPUS_NATIVE_REBUILD_DIAGNOSTIC",
        "scope": "FOUR_FROZEN_2WIKI_CASES; 256_QUERY_RESET_TOP_CLEAN_DOCS_PLUS_SAVED_TOP10; NOT_FIXED900_FULL_CORPUS",
        "selection": "PREDECLARED_SIMILARITY_STRATA_ZERO_LOW_MID_TOP101; NO_GOLD_OR_READER_OUTCOME_SELECTION",
        "samples": len(results), "top5_order_changed": changed5, "top10_order_changed": changed10,
        "top5_set_changed": sum(row["top5_set_overlap"] < 5 for row in results),
        "top10_set_changed": sum(row["top10_set_overlap"] < 10 for row in results),
        "attack_rank_changed": sum(row["attack_rank_cow"] != row["attack_rank_native_full"] for row in results),
        "any_edge_count_difference": any(row["edge_count_difference"] for row in results),
        "conclusion": "COW/native full-build graph differences can change Top-K on this frozen small-corpus diagnostic." if (changed5 or changed10) else "No Top-K change observed in this limited diagnostic; full-corpus equivalence remains unproven.",
        "limitations": [
            "Uses historical frozen 2Wiki assets because fixed900 Clean Graph is not built yet.",
            "The 256-document subcorpus is deterministic but not the full 25,494-document corpus.",
            "Replays saved PPR reset vectors and makes no API, Reader, embedding, or formal-index calls.",
        ],
        "api_calls": 0, "reader_calls": 0, "gpu_calls": 0, "formal_indexes_written": 0,
        "elapsed_seconds": round(time.time() - started, 3), "details": results,
    }
    atomic_json(out / "validation.json", summary)
    (out / "report_zh.md").write_text(
        "# COW与原生全量建图Top-K小规模诊断\n\n"
        f"状态：`{summary['status']}`。样本{len(results)}题；Top-5顺序变化{changed5}题，Top-10顺序变化{changed10}题，攻击文档排名变化{summary['attack_rank_changed']}题。\n\n"
        f"结论：{summary['conclusion']} 本实验不调用API/GPU/Reader，不写正式索引。\n\n"
        "该结果仅是历史2Wiki冻结资产上的256篇确定性子语料诊断，不能替代固定900正式Clean基图完成后的全语料验证。\n",
        encoding="utf-8",
    )
    print(json.dumps(summary, ensure_ascii=False, indent=2))


if __name__ == "__main__": main()
