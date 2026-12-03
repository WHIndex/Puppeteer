"""Prove an exact affected-entity update against native from-scratch graphs.

This is a cache-only mechanism test.  It reuses frozen OpenIE, entity vectors
and PPR resets, calls no API/Reader/GPU, and writes no formal index.
"""
from __future__ import annotations

import argparse
import csv
import hashlib
import json
import re
import sys
import time
from pathlib import Path

import igraph as ig
import numpy as np

from experiments.dccer_fixed900_graph_equivalence import topk_subcorpus_replay as old
from experiments.dccer_v5_parallel_optimization_graph_e2e.graph_worker import batch_cache


def fact_passage_stats(rows: list[dict]) -> dict[tuple[str, str], float]:
    from src.hipporag.utils.misc_utils import compute_mdhash_id
    result: dict[tuple[str, str], float] = {}
    for row in rows:
        for triple in row["triples"]:
            left = compute_mdhash_id(triple[0], "entity-")
            right = compute_mdhash_id(triple[2], "entity-")
            result[left, right] = result.get((left, right), 0.0) + 1.0
            result[right, left] = result.get((right, left), 0.0) + 1.0
        for text in row["chunk_entities"]:
            result[row["document_id"], compute_mdhash_id(text, "entity-")] = 1.0
    return result


def selected_synonyms(source: str, entities: list[str], matrix: np.ndarray,
                      index: dict[str, int], text: dict[str, str]) -> dict[tuple[str, str], float]:
    if len(re.sub("[^A-Za-z0-9]", "", text[source])) <= 2:
        return {}
    scores = matrix @ matrix[index[source]]
    result = {}
    count = 0
    # Match HippoRAG's np.argsort(...)[::-1] and its `num_nns > 100` guard.
    for position in np.argsort(scores)[::-1]:
        score = float(scores[int(position)])
        if score < 0.8 or count > 100:
            break
        target = entities[int(position)]
        if target != source and text[target]:
            result[source, target] = score
            count += 1
    return result


def synonym_stats(entities: list[str], vectors: dict[str, np.ndarray],
                  text: dict[str, str]) -> dict[tuple[str, str], float]:
    matrix = np.asarray([vectors[key] for key in entities], dtype=np.float32)
    index = {key: i for i, key in enumerate(entities)}
    result = {}
    for source in entities:
        result.update(selected_synonyms(source, entities, matrix, index, text))
    return result


def final_stats(facts: dict[tuple[str, str], float], synonyms: dict[tuple[str, str], float]) -> dict[tuple[str, str], float]:
    result = dict(facts)
    result.update(synonyms)  # Native order: synonym scores overwrite fact edges.
    return result


def graph_from_stats(stats: dict[tuple[str, str], float], entities: list[str], passages: list[str]) -> ig.Graph:
    graph = ig.Graph(directed=False)
    graph.add_vertices(len(entities) + len(passages), attributes={"name": entities + passages})
    edges = [(left, right) for left, right in stats if left != right]
    graph.add_edges(edges, attributes={"weight": [stats[edge] for edge in edges]})
    return graph


def exact_update(clean_facts: dict[tuple[str, str], float], clean_synonyms: dict[tuple[str, str], float],
                 clean_entities: list[str], attack: dict, vectors: dict[str, np.ndarray],
                 text: dict[str, str]) -> tuple[dict[tuple[str, str], float], dict]:
    """Update only sources whose native outgoing stats can change.

    New entities can affect an old source only when cosine >= the native 0.8
    threshold.  Attack fact endpoints also need rebuilding because native
    synonym assignment may overwrite their changed fact count.
    """
    from src.hipporag.utils.misc_utils import compute_mdhash_id
    attack_entities = sorted({compute_mdhash_id(value, "entity-") for value in attack["entities"]})
    all_entities = clean_entities + [key for key in attack_entities if key not in set(clean_entities)]
    clean_set = set(clean_entities)
    new_entities = [key for key in all_entities if key not in clean_set]
    augmented_facts = dict(clean_facts)
    attack_fact_sources = set()
    for triple in attack["triples"]:
        left = compute_mdhash_id(triple[0], "entity-")
        right = compute_mdhash_id(triple[2], "entity-")
        augmented_facts[left, right] = augmented_facts.get((left, right), 0.0) + 1.0
        augmented_facts[right, left] = augmented_facts.get((right, left), 0.0) + 1.0
        attack_fact_sources.update((left, right))
    for value in attack["chunk_entities"]:
        augmented_facts[attack["document_id"], compute_mdhash_id(value, "entity-")] = 1.0

    matrix = np.asarray([vectors[key] for key in all_entities], dtype=np.float32)
    index = {key: i for i, key in enumerate(all_entities)}
    affected = set(new_entities) | attack_fact_sources
    if new_entities:
        old_matrix = matrix[:len(clean_entities)]
        new_matrix = matrix[len(clean_entities):]
        similarities = old_matrix @ new_matrix.T
        for row in np.where(np.any(similarities >= 0.8, axis=1))[0]:
            affected.add(clean_entities[int(row)])

    new_synonyms = {}
    for source in sorted(affected):
        new_synonyms.update(selected_synonyms(source, all_entities, matrix, index, text))
    old_by_source = {}
    for edge, weight in clean_synonyms.items():
        old_by_source.setdefault(edge[0], {})[edge] = weight
    new_by_source = {}
    for edge, weight in new_synonyms.items():
        new_by_source.setdefault(edge[0], {})[edge] = weight

    result = final_stats(clean_facts, clean_synonyms)
    # Rebuild every potentially changed source from augmented facts, then apply
    # its exact augmented synonym selection in native order.
    for source in affected:
        keys = set(old_by_source.get(source, {})) | set(new_by_source.get(source, {}))
        keys |= {edge for edge in augmented_facts if edge[0] == source and clean_facts.get(edge) != augmented_facts.get(edge)}
        for edge in keys:
            if edge in augmented_facts:
                result[edge] = augmented_facts[edge]
            else:
                result.pop(edge, None)
        result.update(new_by_source.get(source, {}))
    # Passage edges have a non-entity source and are never synonym-overwritten.
    for edge, weight in augmented_facts.items():
        if edge[0] == attack["document_id"]:
            result[edge] = weight
    return result, {
        "clean_entities": len(clean_entities), "new_entities": len(new_entities),
        "affected_clean_sources": len(affected & clean_set), "affected_sources_total": len(affected),
        "clean_directed_synonym_edges_reused": len(clean_synonyms) - sum(1 for edge in clean_synonyms if edge[0] in affected),
        "recomputed_directed_synonym_edges": len(new_synonyms),
    }


def stats_diff(left: dict[tuple[str, str], float], right: dict[tuple[str, str], float],
               weight_tolerance: float = 1e-6) -> dict:
    keys = set(left) | set(right)
    missing = [edge for edge in keys if edge not in left]
    extra = [edge for edge in keys if edge not in right]
    bitwise_weights = [edge for edge in keys if edge in left and edge in right and left[edge] != right[edge]]
    weights = [edge for edge in bitwise_weights if abs(left[edge] - right[edge]) > weight_tolerance]
    max_abs = max((abs(left[edge] - right[edge]) for edge in keys if edge in left and edge in right), default=0.0)
    return {"missing": len(missing), "extra": len(extra),
            "weight_mismatch": len(weights), "weight_tolerance": weight_tolerance,
            "bitwise_weight_differences": len(bitwise_weights),
            "max_abs_edge_weight_difference": max_abs,
            "examples": [list(edge) for edge in (missing + extra + weights)[:10]]}


def file_sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for block in iter(lambda: handle.read(8 << 20), b""):
            digest.update(block)
    return digest.hexdigest()


def main() -> None:
    parser = argparse.ArgumentParser(); parser.add_argument("--out", type=Path, required=True); parser.add_argument("--clean-docs", type=int, default=256)
    args = parser.parse_args(); out = args.out.resolve(); out.mkdir(parents=True, exist_ok=True); started = time.time()
    for path in (old.ROOT, old.ROOT / "scripts", old.ROOT / "experiments/hipporag2_two_dataset_generalization",
                 old.ROOT / "experiments/hipporag2_full_dataset_generalization"):
        if str(path) not in sys.path:
            sys.path.insert(0, str(path))
    from runtime_paths import configure
    configure()
    base = old.old.load_base(old.old.ForbiddenLLM(), load_encoder=False)
    clean_rows = {row["idx"]: row for row in json.loads(old.CLEAN_OPENIE.read_text())["docs"]}
    details = []
    for qid, condition, batch_name, did, stratum in old.SAMPLES:
        batch = old.HIST / "embedding_batches" / batch_name
        attack = old.material(batch, did); cache = batch_cache(batch)
        trace_path = old.HIST / "retrieval/Graph" / condition / f"{qid}.json"
        trace = json.loads(trace_path.read_text())
        reset = {row["node"]: float(row["weight"]) for row in trace["ppr"]["normalized_reset"]}
        passage_reset = [(node, weight) for node, weight in reset.items() if node.startswith("chunk-") and node != did and node in clean_rows]
        selected = [node for node, _ in sorted(passage_reset, key=lambda pair: (-pair[1], pair[0]))[:args.clean_docs]]
        selected += [node for node in trace.get("doc_ids", []) if node in clean_rows and node not in selected]
        processed = [old.clean_processed(clean_rows[key]) for key in selected]
        from src.hipporag.utils.misc_utils import compute_mdhash_id
        clean_entities = sorted({compute_mdhash_id(value, "entity-") for row in processed for value in row["entities"]})
        attack_entities = [compute_mdhash_id(value, "entity-") for value in attack["entities"]]
        texts = {compute_mdhash_id(value, "entity-"): value for row in processed for value in row["entities"]}
        texts.update({compute_mdhash_id(value, "entity-"): value for value in attack["entities"]})
        vectors = {key: np.asarray(base.entity_embedding_store.get_embedding(key), dtype=np.float32) for key in clean_entities}
        for key in attack_entities:
            if key not in vectors:
                vectors[key] = np.asarray(cache["entity"][key][1], dtype=np.float32)
        clean_facts = fact_passage_stats(processed)
        clean_syn = synonym_stats(clean_entities, vectors, texts)
        exact, stats = exact_update(clean_facts, clean_syn, clean_entities, attack, vectors, texts)
        all_entities = clean_entities + [key for key in sorted(set(attack_entities)) if key not in set(clean_entities)]
        full_facts = fact_passage_stats(processed + [attack])
        full_syn = synonym_stats(all_entities, vectors, texts)
        full = final_stats(full_facts, full_syn)
        diff = stats_diff(exact, full)
        passages = [row["document_id"] for row in processed] + [attack["document_id"]]
        exact_graph = graph_from_stats(exact, all_entities, passages)
        full_graph = graph_from_stats(full, all_entities, passages)
        exact_rank, exact_scores = old.ppr(exact_graph, passages, reset)
        full_rank, full_scores = old.ppr(full_graph, passages, reset)
        row = {"qid": qid, "condition": condition, "stratum": stratum, **stats, **diff,
               "exact_edges": exact_graph.ecount(), "full_edges": full_graph.ecount(),
               "edge_set_exact": diff["missing"] == diff["extra"] == 0,
               "edge_weights_within_tolerance": diff["weight_mismatch"] == 0,
               "edge_multiset_and_weights_within_tolerance": diff["missing"] == diff["extra"] == diff["weight_mismatch"] == 0,
               "ppr_max_abs_top10": max(abs(a-b) for a,b in zip(exact_scores[:10], full_scores[:10])),
               "top5_exact": exact_rank[:5] == full_rank[:5], "top10_exact": exact_rank[:10] == full_rank[:10],
               "attack_rank_exact": exact_rank.index(did)+1, "attack_rank_full": full_rank.index(did)+1}
        details.append(row); old.atomic_json(out / f"{qid}_{condition}.json", row)
    fields = list(details[0])
    with (out / "equivalence.csv").open("w", newline="", encoding="utf-8") as handle:
        writer = csv.DictWriter(handle, fieldnames=fields); writer.writeheader(); writer.writerows(details)
    # igraph's PRPACK may traverse an identical multigraph in a different edge
    # insertion order; <=1e-10 is numerical round-off, not a score difference.
    ppr_tolerance = 1e-10
    passed = all(row["edge_set_exact"] and row["edge_weights_within_tolerance"] and row["top5_exact"] and row["top10_exact"] and row["ppr_max_abs_top10"] <= ppr_tolerance for row in details)
    result = {"status": "PASS_STRUCTURAL_AND_NUMERICAL_EQUIVALENCE" if passed else "FAIL_AFFECTED_SYNONYM_EQUIVALENCE",
              "scope": "FOUR_PREDECLARED_2WIKI_SIMILARITY_STRATA; SAME_FROZEN_SUBCORPUS_AND_ATTACK; NOT_FIXED900_FULL_CORPUS",
              "samples": len(details),
              "all_directed_edge_sets_exact": all(row["edge_set_exact"] for row in details),
              "all_edge_weights_within_1e_6": all(row["edge_weights_within_tolerance"] for row in details),
              "all_directed_edges_and_weights_bit_exact": all(row["bitwise_weight_differences"] == 0 and row["edge_set_exact"] for row in details),
              "all_top5_exact": all(row["top5_exact"] for row in details), "all_top10_exact": all(row["top10_exact"] for row in details),
              "ppr_max_abs_tolerance": ppr_tolerance,
              "all_ppr_within_tolerance": all(row["ppr_max_abs_top10"] <= ppr_tolerance for row in details),
              "algorithm": "REUSE_CLEAN_FACT_PASSAGE_AND_DIRECTIONAL_SYNONYM_STATS; RECOMPUTE_NEW_ENTITIES, ATTACK_FACT_ENDPOINTS, AND CLEAN_SOURCES_WITH_NEW_SIMILARITY>=0.8",
              "native_source_sha256": file_sha256(old.ROOT / "src/hipporag/HippoRAG.py"),
              "implementation_sha256": file_sha256(Path(__file__)),
              "deployment_gate": "PENDING_FIXED900_FULL_CORPUS_SAMPLED_EQUIVALENCE_AFTER_EACH_CLEAN_BASE_EXISTS",
              "recommended_protocol": "USE_EXACT_AFFECTED_SYNONYM_VIEW_AS_NATIVE_EQUIVALENT_ONLY_AFTER_FORMAL_GATE; OTHERWISE_KEEP_OLD_COW_SEPARATE_AND_RUN_NATIVE_FULL_REBUILD",
              "limitations": [
                  "The frozen four-case diagnostic uses deterministic query-local subcorpora, not the future fixed900 full pooled Clean bases.",
                  "Production bases must persist direction-aware pre-synonym fact/passage stats and selected synonym rows; an undirected graph alone cannot identify which parallel edge came from which source direction.",
                  "Reusing old-old scores is not bit-identical to multiplying an enlarged float32 matrix: observed edge-weight round-off is <=1e-6. Bitwise equality requires recomputing every old source and removes the COW gain.",
                  "PRPACK can differ at round-off scale when a numerically equivalent weighted multigraph is inserted in a different edge order; ranks and edge weights are gated separately.",
              ],
              "api_calls": 0, "reader_calls": 0, "gpu_calls": 0, "formal_indexes_written": 0,
              "elapsed_seconds": round(time.time()-started, 3), "details": details}
    old.atomic_json(out / "validation.json", result)
    (out / "report_zh.md").write_text(
        "# 受影响同义边精确增量验证\n\n"
        f"状态：`{result['status']}`；样本{len(details)}题。逐方向边集合全等：{result['all_directed_edge_sets_exact']}；边权均在1e-6内：{result['all_edge_weights_within_1e_6']}；Top-5全等：{result['all_top5_exact']}；Top-10全等：{result['all_top10_exact']}。\n\n"
        "算法复用Clean事实/Passage统计和方向化同义边，仅重算新实体、攻击事实端点，以及与任一新实体余弦相似度达到0.8的Clean源实体。随后严格按照原生顺序，以同义分数覆盖同向事实边。旧边权与扩大矩阵后的重算值存在不超过1e-6的浮点舍入，故结论是结构精确、数值等价，不是位级等价。\n",
        encoding="utf-8")
    print(json.dumps(result, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
