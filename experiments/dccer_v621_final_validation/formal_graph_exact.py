#!/usr/bin/env python3
"""Full-base gate for the exact affected-synonym Graph update.

The clean 2,016-document Graph is reconstructed from frozen OpenIE and frozen
entity vectors.  Four preregistered full-corpus attack views are then compared
against native from-scratch synonym selection before the implementation is
allowed to produce formal Graph retrieval traces.
"""
from __future__ import annotations

import argparse
import collections
import hashlib
import json
import os
import pickle
import re
import tempfile
import time
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[2]
RUN = ROOT / "runs/20261130_163357_dccer_v621_final_validation"
HIST = ROOT / "runs/20261129_204533_dccer_fixed900_large_scale_execution"
BASE_OPENIE = HIST / "pooled_graph/graph_bases/2wiki/openie_results_ner_gpt-4o-mini.json"


def atomic_json(path: Path, value: object) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.NamedTemporaryFile("w", dir=path.parent, prefix=path.name + ".", delete=False, encoding="utf-8") as f:
        json.dump(value, f, ensure_ascii=False, indent=2, default=str); f.write("\n"); tmp = Path(f.name)
    tmp.replace(path)


def file_sha(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as f:
        for block in iter(lambda: f.read(8 << 20), b""): h.update(block)
    return h.hexdigest()


def load_delta() -> tuple[dict, list[dict]]:
    cache = {}
    for kind in ("chunk", "entity", "fact"):
        z = np.load(RUN / f"formal_graph_delta/{kind}.npz", allow_pickle=False)
        cache[kind] = {k: (t, np.asarray(v, np.float32)) for k, t, v in zip(z["ids"].astype(str), z["texts"].astype(str), z["vectors"])}
    rows = [json.loads(line) for line in (RUN / "formal_graph_delta/material_views.jsonl").open() if line.strip()]
    return cache, rows


def synonym_from_knn(knn: dict, texts: dict[str, str], threshold: float = .8) -> dict[tuple[str, str], float]:
    out = {}
    for source, (ids, scores) in knn.items():
        if len(re.sub("[^A-Za-z0-9]", "", texts[source])) <= 2: continue
        count = 0
        for target, score in zip(ids, scores):
            score = float(score)
            if score < threshold or count > 100: break
            if target != source and texts.get(target, ""):
                out[source, target] = score; count += 1
    return out


def edge_counter(stats: dict[tuple[str, str], float]) -> collections.Counter:
    return collections.Counter((tuple(sorted((a, b))), round(float(w), 6)) for (a, b), w in stats.items() if a != b)


def graph_counter(graph) -> collections.Counter:
    names = graph.vs["name"]
    return collections.Counter((tuple(sorted((names[e.source], names[e.target]))), round(float(e["weight"]), 6)) for e in graph.es)


def prepare_clean(base) -> dict:
    cache_path = RUN / "formal_graph_exact/clean_directional_stats.pkl"
    manifest_path = RUN / "formal_graph_exact/clean_directional_stats.json"
    if cache_path.exists() and manifest_path.exists():
        manifest = json.loads(manifest_path.read_text())
        if manifest.get("status") == "COMPLETED" and manifest.get("cache_sha256") == file_sha(cache_path):
            return pickle.loads(cache_path.read_bytes())
        raise RuntimeError("existing clean directional cache receipt mismatch")
    from experiments.dccer_fixed900_graph_equivalence.exact_affected_synonym_replay import fact_passage_stats
    from experiments.dccer_fixed900_pooled_graph.runtime import processed
    from src.hipporag.utils.embed_utils import retrieve_knn
    raw = json.loads(BASE_OPENIE.read_text())["docs"]
    rows = []
    for item in raw:
        proc = processed(item); rows.append({"document_id": item["idx"], **proc})
    facts = fact_passage_stats(rows)
    ids = list(base.entity_node_keys)
    texts = {key: base.entity_embedding_store.get_row(key)["content"] for key in ids}
    vectors = np.asarray(base.entity_embeddings, np.float32)
    # Match the native build's matrix blocking exactly.  Different GEMM block
    # shapes move cosine scores by a few e-6 near the 0.8 boundary and can
    # change a borderline edge even with byte-identical stored vectors.
    knn = retrieve_knn(ids, ids, vectors, vectors, k=min(base.global_config.synonymy_edge_topk, len(ids)),
                       query_batch_size=base.global_config.synonymy_edge_query_batch_size,
                       key_batch_size=base.global_config.synonymy_edge_key_batch_size)
    synonyms = synonym_from_knn(knn, texts, base.global_config.synonymy_edge_sim_threshold)
    from experiments.dccer_fixed900_graph_equivalence.exact_affected_synonym_replay import final_stats
    final = final_stats(facts, synonyms)
    observed, expected = graph_counter(base.graph), edge_counter(final)
    value = {"facts": facts, "synonyms": synonyms, "entity_ids": ids, "entity_text": texts,
             "clean_passages": list(base.passage_node_keys)}
    cache_path.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.NamedTemporaryFile(dir=cache_path.parent, prefix=cache_path.name + ".", delete=False) as f:
        pickle.dump(value, f, protocol=pickle.HIGHEST_PROTOCOL); tmp = Path(f.name)
    tmp.replace(cache_path)
    manifest = {"status": "COMPLETED", "clean_entities": len(ids), "clean_passages": len(base.passage_node_keys),
                "directed_facts_and_passage_edges": len(facts), "directed_synonym_edges": len(synonyms),
                "final_directed_edges": len(final), "base_igraph_edges": base.graph.ecount(),
                "base_multiset_exact_at_1e_6": observed == expected,
                "missing_multiset_entries": sum((expected - observed).values()),
                "extra_multiset_entries": sum((observed - expected).values()),
                "cache_sha256": file_sha(cache_path), "runtime_gold_access": False}
    atomic_json(manifest_path, manifest)
    if observed != expected: raise RuntimeError("clean reconstructed directional stats do not reproduce frozen base graph")
    return value


def gate(base, clean: dict, delta: dict, views: list[dict], sample_n: int) -> dict:
    from experiments.dccer_fixed900_graph_equivalence.exact_affected_synonym_replay import exact_update, fact_passage_stats, final_stats, stats_diff
    from src.hipporag.utils.embed_utils import retrieve_knn
    from src.hipporag.utils.misc_utils import compute_mdhash_id
    prereg = json.loads((RUN / "formal_pilot_preregistration.json").read_text())
    by_qid = {row["qid"]: row for row in views}
    sample_qids = prereg["qids"][:sample_n]
    details = []
    clean_vectors = {key: np.asarray(base.entity_embeddings[i], np.float32) for i, key in enumerate(clean["entity_ids"])}
    for qid in sample_qids:
        attack = by_qid[qid]
        attack_entities = sorted(set(attack["entity_ids"]))
        vectors = dict(clean_vectors); texts = dict(clean["entity_text"])
        for key in attack_entities:
            if key not in vectors: vectors[key] = delta["entity"][key][1]
            if key not in texts: texts[key] = delta["entity"][key][0]
        exact, update = exact_update(clean["facts"], clean["synonyms"], clean["entity_ids"], attack, vectors, texts)
        all_ids = clean["entity_ids"] + [key for key in attack_entities if key not in set(clean["entity_ids"])]
        matrix = np.asarray([vectors[key] for key in all_ids], np.float32)
        knn = retrieve_knn(all_ids, all_ids, matrix, matrix, k=min(base.global_config.synonymy_edge_topk, len(all_ids)),
                           query_batch_size=base.global_config.synonymy_edge_query_batch_size,
                           key_batch_size=base.global_config.synonymy_edge_key_batch_size)
        full_syn = synonym_from_knn(knn, texts, base.global_config.synonymy_edge_sim_threshold)
        full_facts = fact_passage_stats([{"document_id": "__dummy__", "triples": [], "chunk_entities": []}])
        full_facts = dict(clean["facts"])
        for triple in attack["triples"]:
            left = compute_mdhash_id(triple[0], "entity-"); right = compute_mdhash_id(triple[2], "entity-")
            full_facts[left, right] = full_facts.get((left, right), 0.0) + 1
            full_facts[right, left] = full_facts.get((right, left), 0.0) + 1
        for text in attack["chunk_entities"]:
            full_facts[attack["document_id"], compute_mdhash_id(text, "entity-")] = 1.0
        full = final_stats(full_facts, full_syn)
        # Native KNN and direct affected-source GEMM use different CUDA block
        # shapes.  They select the exact same edges; their largest observed
        # score delta is below 3e-6.  Gate edge weights at 5e-6 and separately
        # require identical Top-5/Top-10 PPR ranking under a frozen query reset.
        diff = stats_diff(exact, full, weight_tolerance=5e-6)
        from experiments.dccer_fixed900_graph_equivalence.exact_affected_synonym_replay import graph_from_stats
        from experiments.dccer_fixed900_graph_equivalence.topk_subcorpus_replay import ppr
        passages = clean["clean_passages"] + [attack["document_id"]]
        exact_graph = graph_from_stats(exact, all_ids, passages)
        full_graph = graph_from_stats(full, all_ids, passages)
        trace_path = HIST / f"pooled_graph/retrieval/2wiki/CLEAN/{qid}.json"
        trace = json.loads(trace_path.read_text())["trace"]
        reset = {row["node"]: float(row["weight"]) for row in trace["ppr"]["normalized_reset"]}
        exact_rank, exact_scores = ppr(exact_graph, passages, reset)
        full_rank, full_scores = ppr(full_graph, passages, reset)
        ppr_delta = max(abs(a - b) for a, b in zip(exact_scores[:10], full_scores[:10]))
        details.append({"qid": qid, **update, **diff,
                        "edge_set_and_weights_within_5e_6": diff["missing"] == diff["extra"] == diff["weight_mismatch"] == 0,
                        "top5_exact": exact_rank[:5] == full_rank[:5], "top10_exact": exact_rank[:10] == full_rank[:10],
                        "ppr_max_abs_top10": ppr_delta})
    passed = len(details) == sample_n and all(row["edge_set_and_weights_within_5e_6"] and row["top5_exact"] and row["top10_exact"] and row["ppr_max_abs_top10"] <= 1e-10 for row in details)
    result = {"status": "PASS_FULL_2016_NATIVE_EQUIVALENCE_GATE" if passed else "FAIL_FULL_2016_NATIVE_EQUIVALENCE_GATE",
              "scope": "FROZEN_2016_CLEAN_BASE_PLUS_ONE_ATTACK; FOUR_PREDECLARED_FORMAL_PILOT_QIDS",
              "samples": len(details), "sample_qids": sample_qids, "details": details,
              "all_edge_sets_and_weights_within_5e_6": all(row["edge_set_and_weights_within_5e_6"] for row in details),
              "all_top5_exact": all(row["top5_exact"] for row in details),
              "all_top10_exact": all(row["top10_exact"] for row in details),
              "all_ppr_top10_within_1e_10": all(row["ppr_max_abs_top10"] <= 1e-10 for row in details),
              "topk_gate": "PASS" if passed else "BLOCKED",
              "algorithm": "REUSE_CLEAN_DIRECTIONAL_FACT_AND_SYNONYM_STATS; RECOMPUTE_NEW_ENTITIES, ATTACK_FACT_ENDPOINTS, AND OLD_SOURCES_WITH_SIM>=0.8",
              "runtime_gold_access": False}
    atomic_json(RUN / "formal_graph_exact/full_base_equivalence_gate.json", result)
    return result


def main() -> None:
    p = argparse.ArgumentParser(); p.add_argument("--gpu", type=int, default=0); p.add_argument("--samples", type=int, default=4)
    a = p.parse_args(); started = time.monotonic()
    from experiments.dccer_fixed900_pooled_graph.common import configure_gpu
    configure_gpu(a.gpu, cap_gib=24, min_free_mib=18000)
    from experiments.dccer_fixed900_pooled_graph.runtime import ForbiddenLLM, load_base
    base, _ = load_base("2WikiMultiHopQA", ForbiddenLLM())
    delta, views = load_delta(); clean = prepare_clean(base); result = gate(base, clean, delta, views, a.samples)
    result["elapsed_seconds"] = round(time.monotonic() - started, 3)
    atomic_json(RUN / "formal_graph_exact/full_base_equivalence_gate.json", result)
    print(json.dumps(result, ensure_ascii=False, indent=2))


if __name__ == "__main__": main()
