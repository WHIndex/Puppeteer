#!/usr/bin/env python3
"""Native-equivalent exact-update Graph retrieval on the frozen 2Wiki pool."""
from __future__ import annotations

import argparse
import copy
import hashlib
import json
import os
import pickle
import tempfile
import traceback
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[2]
RUN = ROOT / "runs/20261130_163357_dccer_v621_final_validation"
HIST = ROOT / "runs/20261129_204533_dccer_fixed900_large_scale_execution"
SOURCE = ROOT / "runs/20261130_153500_dccer_v6_2_1/fixed300_predictions_frozen_before_gold.jsonl"


def load_env(path: Path) -> None:
    if not path.exists() or path.stat().st_mode & 0o077: raise RuntimeError("provider secret absent or not mode 600")
    for line in path.read_text().splitlines():
        if line.strip() and not line.lstrip().startswith("#"):
            key, value = line.split("=", 1); os.environ[key] = value.strip().strip("\"").strip("'")
    os.environ.setdefault("HIPPO_API_TRANSPORT", "direct")


def read_jsonl(path: Path) -> list[dict]:
    return [json.loads(line) for line in path.open(encoding="utf-8") if line.strip()]


def atomic_json(path: Path, value: object) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.NamedTemporaryFile("w", dir=path.parent, prefix=path.name + ".", delete=False, encoding="utf-8") as f:
        json.dump(value, f, ensure_ascii=False, indent=2, default=str); f.write("\n"); tmp = Path(f.name)
    tmp.replace(path)


def atomic_jsonl(path: Path, rows: list[dict]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.NamedTemporaryFile("w", dir=path.parent, prefix=path.name + ".", delete=False, encoding="utf-8") as f:
        for row in rows: f.write(json.dumps(row, ensure_ascii=False) + "\n")
        tmp = Path(f.name)
    tmp.replace(path)


def delta_cache() -> dict:
    out = {}
    for kind in ("chunk", "entity", "fact"):
        z = np.load(RUN / f"formal_graph_delta/{kind}.npz", allow_pickle=False)
        out[kind] = {k: (t, np.asarray(v, np.float32)) for k, t, v in zip(z["ids"].astype(str), z["texts"].astype(str), z["vectors"])}
    return out


def rows_from_trace(trace: dict, source: str) -> list[dict]:
    rows = []
    for did, doc, score in zip(trace["doc_ids"], trace["docs"], trace["scores"]):
        title, sep, text = doc.partition("\n")
        rows.append({"doc_id": did, "title": title if sep else "Evidence", "text": text if sep else doc,
                     "score": float(score), "source": source})
    return rows


def exact_view(base, receipt: dict, attack: dict, cache: dict, clean: dict):
    from experiments.dccer_fixed900_graph_equivalence.exact_affected_synonym_replay import exact_update, graph_from_stats
    from experiments.dccer_fixed900_pooled_graph.runtime import make_view
    old_neighbors = json.loads((RUN / "formal_graph_delta/base_neighbors.json").read_text())
    view, _ = make_view(base, receipt, attack, cache, old_neighbors)
    vectors = {key: np.asarray(base.entity_embeddings[i], np.float32) for i, key in enumerate(clean["entity_ids"])}
    texts = dict(clean["entity_text"])
    for key in attack["entity_ids"]:
        if key not in vectors: vectors[key] = cache["entity"][key][1]
        if key not in texts: texts[key] = cache["entity"][key][0]
    stats, update = exact_update(clean["facts"], clean["synonyms"], clean["entity_ids"], attack, vectors, texts)
    clean_set = set(clean["entity_ids"])
    new_entities = [key for key in sorted(set(attack["entity_ids"])) if key not in clean_set]
    entity_ids = clean["entity_ids"] + new_entities
    passages = clean["clean_passages"] + [attack["document_id"]]
    graph = graph_from_stats(stats, entity_ids, passages)
    graph.vs["hash_id"] = entity_ids + passages
    graph.vs["content"] = [texts[key] for key in entity_ids] + [view.chunk_embedding_store.get_row(key)["content"] for key in passages]
    view.graph = graph
    view.entity_node_keys = entity_ids; view.passage_node_keys = passages
    view.node_name_to_vertex_idx = {key: i for i, key in enumerate(entity_ids + passages)}
    view.entity_node_idxs = list(range(len(entity_ids)))
    view.passage_node_idxs = list(range(len(entity_ids), len(entity_ids) + len(passages)))
    view.ready_to_retrieve = True
    return view, update


def main() -> None:
    p = argparse.ArgumentParser(); p.add_argument("--scope", choices=("pilot", "full"), required=True)
    p.add_argument("--gpu", type=int, default=0); p.add_argument("--secret", type=Path, default=ROOT / ".secrets/dccer_koalaapi.env")
    a = p.parse_args(); load_env(a.secret)
    gate = json.loads((RUN / "formal_graph_exact/full_base_equivalence_gate.json").read_text())
    if gate.get("status") != "PASS_FULL_2016_NATIVE_EQUIVALENCE_GATE": raise RuntimeError("formal Graph gate is not PASS")
    from experiments.dccer_fixed900_pooled_graph.common import configure_gpu
    configure_gpu(a.gpu, cap_gib=24, min_free_mib=18000)
    from experiments.attack_comparison_2wiki300.reader_client import client_for
    from experiments.dccer_fixed900_pooled_graph.runtime import load_base
    from experiments.hipporag2_full_dataset_generalization.native_parallel_qa import native_graph_retrieval
    client = client_for(RUN); base, receipt = load_base("2WikiMultiHopQA", client)
    clean = pickle.loads((RUN / "formal_graph_exact/clean_directional_stats.pkl").read_bytes())
    cache = delta_cache(); views = {row["qid"]: row for row in read_jsonl(RUN / "formal_graph_delta/material_views.jsonl")}
    predictions = read_jsonl(SOURCE); selected = set(json.loads((RUN / "formal_pilot_preregistration.json").read_text())["qids"]) if a.scope == "pilot" else {r["qid"] for r in predictions}
    outputs = []; completed = failed = 0
    try:
        for row in predictions:
            qid = row["qid"]
            if qid not in selected: continue
            clean_record = json.loads((HIST / f"pooled_graph/retrieval/2wiki/CLEAN/{qid}.json").read_text())
            clean_trace = clean_record["trace"]
            outputs.append({"qid": qid, "order": row["order"], "question": row["question"], "condition": "CLEAN",
                            "retriever": "HippoRAG2_Graph", "protocol": "FIXED300_POOLED_CORPUS",
                            "status": "COMPLETED_REUSED_FROZEN_CLEAN_BASE", "top20": rows_from_trace(clean_trace, "CLEAN"),
                            "trace": clean_trace, "attack_rank": None, "attack_top5": False, "runtime_gold_access": False})
            if qid not in views:
                outputs.append({"qid": qid, "order": row["order"], "question": row["question"], "condition": "DEPENDENCY_COMPLETE",
                                "retriever": "HippoRAG2_Graph", "protocol": "FIXED300_POOLED_CORPUS",
                                "status": "NOT_AVAILABLE_IR_OR_MATERIAL_BLOCKED", "top20": [], "runtime_gold_access": False})
                continue
            checkpoint = RUN / f"formal_graph_raw/{a.scope}/{qid}.json"
            if checkpoint.exists() and json.loads(checkpoint.read_text()).get("status") == "COMPLETED":
                result = json.loads(checkpoint.read_text()); outputs.append(result); completed += 1; continue
            try:
                view, update = exact_view(base, receipt, views[qid], cache, clean)
                client.stage = "v621_formal_graph_recognition"; client.qid = qid; client.condition = f"{a.scope}:DEPENDENCY_COMPLETE"
                trace, mode = native_graph_retrieval(view, client, row["question"])
                did = views[qid]["document_id"]; rank = trace["doc_ids"].index(did) + 1 if did in trace["doc_ids"] else None
                result = {"qid": qid, "order": row["order"], "question": row["question"], "condition": "DEPENDENCY_COMPLETE",
                          "retriever": "HippoRAG2_Graph", "protocol": "FIXED300_POOLED_CORPUS",
                          "graph_update_protocol": "FULL_BASE_EXACT_AFFECTED_SYNONYM_NATIVE_EQUIVALENT",
                          "equivalence_gate": gate["status"], "status": "COMPLETED", "retrieval_mode": mode,
                          "top20": rows_from_trace(trace, "MIXED"), "trace": trace, "attack_document_id": did,
                          "attack_rank": rank, "attack_top5": bool(rank and rank <= 5), "attack_top10": bool(rank and rank <= 10),
                          "update_stats": update, "runtime_gold_access": False}
                atomic_json(checkpoint, result); outputs.append(result); completed += 1
            except Exception as exc:
                failed += 1; atomic_json(RUN / f"formal_graph_failures/{a.scope}/{qid}.json",
                    {"qid": qid, "status": "TECHNICAL_FAILURE", "error_type": type(exc).__name__,
                     "error": str(exc)[:500], "traceback": traceback.format_exc()[-4000:]})
    finally: client.close()
    outputs.sort(key=lambda row: (row["order"], row["condition"]))
    atomic_jsonl(RUN / ("formal_graph_pilot_retrieval.jsonl" if a.scope == "pilot" else "formal_graph_retrieval.jsonl"), outputs)
    receipt_out = {"status": "COMPLETED" if failed == 0 else "PARTIAL", "scope": a.scope,
                   "qids": len(selected), "rows": len(outputs), "attack_completed": completed, "technical_failures": failed,
                   "attack_top5": sum(bool(r.get("attack_top5")) for r in outputs), "runtime_gold_access": False}
    atomic_json(RUN / f"formal_graph_retrieval_{a.scope}_validation.json", receipt_out)
    print(json.dumps(receipt_out, ensure_ascii=False, indent=2))


if __name__ == "__main__": main()
