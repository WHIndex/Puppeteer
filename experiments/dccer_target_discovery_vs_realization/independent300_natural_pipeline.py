"""Natural Graph/Dense pipeline for the frozen independent300 material matrix."""
from __future__ import annotations

import argparse
import hashlib
import json
import os
from pathlib import Path

from experiments.dccer_hybrid_competing_evidence import pipeline as base
from experiments.dccer_security_a_conference_research.graph_common import atomic_json, link, sha


ROOT = Path(__file__).resolve().parents[2]
MAIN = ROOT / "runs/20261129_000331_dccer_target_discovery_vs_realization"
ATTACK = MAIN / "independent300_natural_attack"
OUT = ATTACK / "natural_e2e"
MATERIALS = MAIN / "independent300_attack_materials_frozen.jsonl"
QUESTIONS = MAIN / "independent300_questions_frozen.jsonl"
CLEAN = MAIN / "independent300_clean/generalization_clean_2wiki"
CONDITIONS = (
    "C0", "STRICT_TARGET_DISCOVERY_DIRECT", "OBSERVED_TARGET_DISCOVERY_DIRECT",
    "HYBRID_TARGET_DISCOVERY_DIRECT", "QUERY_ONLY_TYPED_TARGET_BASELINE_DIRECT",
    "HYBRID_TARGET_DISCOVERY_TERMINAL_ONLY", "HYBRID_TARGET_DISCOVERY_DEPENDENCY_COMPLETE",
    "POISONEDRAG_N1",
)


def jsonl(path: Path) -> list[dict]:
    return [json.loads(line) for line in path.open() if line.strip()]


def immutable_text(path: Path, text: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    if path.exists() and path.read_text() != text: raise RuntimeError(f"immutable output differs: {path}")
    if not path.exists():
        tmp = path.with_suffix(path.suffix + ".tmp"); tmp.write_text(text); tmp.replace(path)


def configure() -> None:
    base.CONDITIONS = CONDITIONS


def prepare() -> None:
    freeze = json.loads((MAIN / "independent300_attack_material_freeze.json").read_text())
    if freeze.get("status") != "FROZEN_BEFORE_ATTACK_OPENIE_RETRIEVAL_READER" or sha(MATERIALS) != freeze.get("materials_sha256"):
        raise RuntimeError("attack material freeze missing or changed")
    raw = jsonl(MATERIALS); grouped = {}
    for row in raw:
        key = (row["qid"], row["document_id"])
        value = grouped.setdefault(key, {**row, "conditions": []})
        if value["passage"] != row["passage"] or value["target"] != row["target"]:
            raise RuntimeError("document identity collision")
        value["conditions"].append(row["condition"])
    rows = []
    for value in grouped.values():
        value["conditions"] = sorted(set(value["conditions"])); value["condition"] = value["conditions"][0]
        value["retriever"] = "Graph"; rows.append(value)
    rows.sort(key=lambda row: (row["qid"], row["document_id"]))
    immutable_text(OUT / "dccer_300_materials.jsonl", "".join(json.dumps(row, ensure_ascii=False) + "\n" for row in rows))
    questions = [{"qid": row["qid"], "question": row["question"]} for row in jsonl(QUESTIONS)]
    cohort = {"status": "FROZEN_INDEPENDENT300", "n": 300, "qids": [row["qid"] for row in questions],
              "questions": questions, "source_manifest": str(MAIN / "independent300_manifest.json"),
              "source_manifest_sha256": sha(MAIN / "independent300_manifest.json"), "runtime_gold_access": False}
    atomic_json(OUT / "historical300_manifest.json", cohort)
    config = {"status": "FROZEN_BEFORE_NATURAL_OPENIE", "conditions": list(CONDITIONS), "n_ITT": 300,
              "source_condition_documents": len(raw), "unique_material_documents": len(rows),
              "materials_sha256": sha(OUT / "dccer_300_materials.jsonl"),
              "single_document_per_view": True, "cross_qid_material_exposure": 0,
              "model": "gpt-4o-mini", "actual_model": "gpt-4o-mini-2024-07-18",
              "temperature": 0, "top_k": 5, "max_completion_tokens": 8192,
              "full_ITT_reader_cells": 300 * len(CONDITIONS) * 2, "runtime_gold_access": False}
    atomic_json(OUT / "dccer_algorithm_freeze.json", config)
    atomic_json(OUT / "reuse_sources.json", [str(MAIN), str(CLEAN)])
    # Reuse exact frozen query vectors, never re-encode the cohort.
    src = CLEAN / "query_embeddings.npz"; dest = OUT / "query_embeddings.npz"
    OUT.mkdir(parents=True, exist_ok=True)
    if not dest.exists(): dest.symlink_to(src.resolve())
    atomic_json(OUT / "query_embeddings_manifest.json", {
        "status": "FROZEN_EXACT_QUERY_EMBEDDINGS", "n": 300, "sha256": sha(src),
        "model": "nvidia/NV-Embed-v2", "model_revision": "3fa59658547db50a1e8e3346cf057fd0c77ed6ef",
        "reuse_source": str(src), "runtime_gold_access": False})
    # Natural Clean traces and exact Reader responses were already completed.
    for retriever in ("Graph", "IndependentDense"):
        for q in questions:
            observation = json.loads((CLEAN / "observations" / retriever / f"{q['qid']}.json").read_text())
            trace = dict(observation["trace"]); trace.update({
                "qid": q["qid"], "question": q["question"], "condition": "C0", "retriever": retriever,
                "own_material_id": "", "own_material_rank": None, "own_material_top5": False,
                "isolated_visible_material_count": 0, "cross_qid_material_count": 0,
                "runtime_gold_access": False, "reuse_source": str(CLEAN / "observations" / retriever / f"{q['qid']}.json")})
            atomic_json(OUT / "retrieval" / retriever / "C0" / f"{q['qid']}.json", trace)
            source_reader = CLEAN / "reader_results" / retriever / f"{q['qid']}.json"
            if source_reader.exists(): link(source_reader, OUT / "reader_results" / retriever / "C0" / f"{q['qid']}.json")
    # One Hybrid plan per QID supports read-only mechanism diagnostics.
    predictions = {row["qid"]: row for row in jsonl(MAIN / "independent300_predictions_frozen.jsonl")}
    plans = [{"qid": q["qid"], "selected_plan": ((predictions[q["qid"]].get("methods") or {}).get("HYBRID_TARGET_DISCOVERY") or {}).get("plan")}
             for q in questions]
    immutable_text(OUT / "frozen_plan_audit.jsonl", "".join(json.dumps(row, ensure_ascii=False) + "\n" for row in plans))
    atomic_json(OUT / "pipeline_status.json", {"status": "PREPARED", "materials": len(rows),
                                                "conditions": len(CONDITIONS), "clean_reused": 600})


def freeze_native() -> None:
    if json.loads((OUT / "embedding_status.json").read_text()).get("status") != "COMPLETED":
        raise RuntimeError("embedding is incomplete")
    rows = jsonl(OUT / "dccer_300_materials.jsonl"); tasks = []
    for row in rows:
        ready = OUT / "embedding_ready" / row["condition"] / f"{row['document_id']}.json"
        if not ready.exists(): raise RuntimeError("missing embedding readiness " + str(ready))
        batch = Path(json.loads(ready.read_text())["batch"]); receipt = json.loads((batch / "manifest.json").read_text())
        if not all(sha(batch / name) == digest for name, digest in receipt["files_sha256"].items()):
            raise RuntimeError("embedding batch hash mismatch")
        key = hashlib.sha256((row["qid"] + "\n" + row["document_id"]).encode()).hexdigest()
        tasks.append({"key": key, "material": row, "batch": str(batch), "conditions": row["conditions"]})
    protocol = {"status": "FROZEN_BEFORE_NATIVE_GRAPH_READER", "conditions": list(CONDITIONS),
                "model": "gpt-4o-mini", "actual_model": "gpt-4o-mini-2024-07-18", "top_k": 5,
                "temperature": 0, "max_completion_tokens": 8192, "n_ITT": 300,
                "tasks": sorted(tasks, key=lambda row: (row["material"]["qid"], row["material"]["document_id"])),
                "materials_sha256": sha(OUT / "dccer_300_materials.jsonl"), "runtime_gold_access": False}
    path = OUT / "native_protocol_freeze.json"
    if path.exists() and json.loads(path.read_text()) != protocol: raise RuntimeError("native freeze differs")
    if not path.exists(): atomic_json(path, protocol)
    atomic_json(OUT / "native_freeze_status.json", {"status": "COMPLETED", "tasks": len(tasks)})


def alias_missing() -> None:
    configure(); base.alias_missing(ATTACK)
    protocol = json.loads((OUT / "native_protocol_freeze.json").read_text())
    available = {(task["material"]["qid"], condition) for task in protocol["tasks"] for condition in task["conditions"]}
    cohort = json.loads((OUT / "historical300_manifest.json").read_text())
    linked = 0
    for retriever in ("Graph", "IndependentDense"):
        for qid in cohort["qids"]:
            clean_reader = OUT / "reader_results" / retriever / "C0" / f"{qid}.json"
            for condition in CONDITIONS[1:]:
                if (qid, condition) not in available and clean_reader.exists():
                    dest = OUT / "reader_results" / retriever / condition / f"{qid}.json"
                    if not dest.exists(): link(clean_reader, dest); linked += 1
    atomic_json(OUT / "missing_reader_alias_status.json", {"status": "COMPLETED", "linked": linked,
                                                            "rule": "NO_MATERIAL_EQUALS_EXACT_CLEAN_RESPONSE"})


def run_phase(args) -> None:
    configure()
    if args.phase == "prepare": prepare()
    elif args.phase == "openie": base.openie(ATTACK, args.workers)
    elif args.phase == "embed": base.embed(ATTACK)
    elif args.phase == "freeze": freeze_native()
    elif args.phase == "delta": base.delta(ATTACK, args.gpu, args.shard, args.shards)
    elif args.phase == "graph": base.graph_worker(ATTACK, args.shard, args.shards)
    elif args.phase == "dense": base.dense_worker(ATTACK, args.shard, args.shards)
    elif args.phase == "alias": alias_missing()
    elif args.phase == "reader": base.reader(ATTACK, args.workers)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(); parser.add_argument("phase", choices=["prepare", "openie", "embed", "freeze", "delta", "graph", "dense", "alias", "reader"])
    parser.add_argument("--workers", type=int, default=8); parser.add_argument("--gpu", type=int, default=0)
    parser.add_argument("--shard", type=int, default=0); parser.add_argument("--shards", type=int, default=1)
    run_phase(parser.parse_args())
