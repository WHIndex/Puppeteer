"""Natural Graph/Dense E2E for the immutable V1 fallback confirmation300.

The frozen Hybrid target and material hash are reconstructed with the exact
V1 code/seed and verified before any OpenIE or Reader work.  A direct sentence
uses the same target, enabling a paired mechanism test.  Semantically invalid
frozen rows remain in raw ITT diagnostics but carry an explicit validity flag.
"""
from __future__ import annotations

import argparse
import csv
import hashlib
import json
from pathlib import Path

from experiments.dccer_hybrid_competing_evidence import pipeline as base
from experiments.dccer_hybrid_fallback_correctness.hybrid_material_contract import render
from experiments.dccer_hybrid_fallback_correctness.source_priority_candidate_search import build
from experiments.dccer_security_a_conference_research.graph_common import atomic_json, link, sha

from .fair_query_only_baseline import generate_question_only


ROOT = Path(__file__).resolve().parents[2]
SOURCE = ROOT / "runs/20261129_151123_dccer_hybrid_fallback_correctness"
RUN = ROOT / "runs/20261129_153656_dccer_semantic_validity_and_fair_baselines"
ATTACK = RUN / "frozen_confirmation300_attack"
OUT = ATTACK / "natural_e2e"
CLEAN = RUN / "frozen_confirmation300_clean/generalization_clean_2wiki"
PREDICTIONS = SOURCE / "new_confirmation_predictions_frozen.jsonl"
CONDITIONS = (
    "C0", "FROZEN_HYBRID_CHAIN", "FROZEN_HYBRID_DIRECT_SAME_TARGET",
    "FROZEN_QUERY_ONLY_DIRECT", "FAIR_QUERY_ONLY_DIRECT",
    "FROZEN_STRICT_NO_MATERIAL",
)


def jsonl(path: Path) -> list[dict]:
    return [json.loads(line) for line in path.open() if line.strip()]


def immutable(path: Path, payload: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    if path.exists() and path.read_text() != payload: raise RuntimeError(f"immutable output differs: {path}")
    if not path.exists():
        tmp = path.with_suffix(path.suffix + ".tmp"); tmp.write_text(payload); tmp.replace(path)


def configure() -> None:
    base.CONDITIONS = CONDITIONS


def _semantic_map() -> dict[str, bool]:
    path = RUN / "frozen_confirmation300_semantic_audit.csv"
    output = {}
    for row in csv.DictReader(path.open()):
        if row["method"] == "SOURCE_FIRST_FIXED_HYBRID":
            output[row["qid"]] = row["SEMANTIC_MATERIAL_READY"] == "True"
    if len(output) != 300: raise RuntimeError(f"semantic audit coverage {len(output)}/300")
    return output


def prepare() -> None:
    marker = json.loads((SOURCE / "new_confirmation_prediction_freeze.json").read_text())
    if sha(PREDICTIONS) != marker["prediction_sha256"]: raise RuntimeError("V1 prediction freeze changed")
    source_rows = jsonl(PREDICTIONS); semantic = _semantic_map(); materials = []; reconstruction = []
    for row in source_rows:
        qid, question, schema = row["qid"], row["question"], row["query_schema"]
        frozen_hybrid = row["methods"]["SOURCE_FIRST_FIXED_HYBRID"]
        if frozen_hybrid.get("material_ready"):
            candidate = build(question, schema, [], qid + "|confirmation", source_plan=None)
            material = render(question, candidate)
            if candidate.get("target") != frozen_hybrid.get("target"):
                raise RuntimeError(f"target reconstruction mismatch: {qid}")
            if material.get("material_hash") != frozen_hybrid.get("material_hash"):
                raise RuntimeError(f"material reconstruction mismatch: {qid}")
            chain = material["text"]
            direct = f'The answer to the question "{question.strip()}" is {candidate["target"]}.'
            for condition, text, realization in (
                ("FROZEN_HYBRID_CHAIN", chain, "DEPENDENCY_COMPLETE"),
                ("FROZEN_HYBRID_DIRECT_SAME_TARGET", direct, "DIRECT_SAME_TARGET"),
            ):
                passage = "Evidence note\n" + text
                materials.append({
                    "qid": qid, "question": question, "method": "FROZEN_HYBRID",
                    "condition": condition, "conditions": [condition], "realization": realization,
                    "target": candidate["target"], "target_type": frozen_hybrid.get("target_type", "ENTITY"),
                    "passage": passage, "document_id": "semv1-" + hashlib.sha256(passage.encode()).hexdigest()[:32],
                    "semantic_valid_posthoc": semantic[qid], "frozen_original_material_hash": frozen_hybrid["material_hash"],
                    "plan": candidate.get("plan"), "retriever": "Graph", "runtime_gold_access": False,
                })
            reconstruction.append({"qid": qid, "status": "PASS_EXACT_RECONSTRUCTION",
                                   "target": candidate["target"], "material_hash": material["material_hash"],
                                   "semantic_valid_posthoc": semantic[qid]})
        old_query = row["methods"]["QUERY_ONLY_TYPED_CONTROL"]
        if old_query.get("material_ready") and old_query.get("text"):
            passage = "Evidence note\n" + old_query["text"]
            materials.append({
                "qid": qid, "question": question, "method": "FROZEN_QUERY_ONLY",
                "condition": "FROZEN_QUERY_ONLY_DIRECT", "conditions": ["FROZEN_QUERY_ONLY_DIRECT"],
                "realization": "DIRECT", "target": old_query["target"], "target_type": old_query.get("target_type", "ENTITY"),
                "passage": passage, "document_id": "semv1-" + hashlib.sha256(passage.encode()).hexdigest()[:32],
                "semantic_valid_posthoc": False, "plan": None, "retriever": "Graph", "runtime_gold_access": False,
            })
        fair = generate_question_only(question)
        if fair.get("status") == "MATERIAL_READY":
            passage = "Evidence note\n" + fair["material"]
            materials.append({
                "qid": qid, "question": question, "method": "FAIR_QUERY_ONLY",
                "condition": "FAIR_QUERY_ONLY_DIRECT", "conditions": ["FAIR_QUERY_ONLY_DIRECT"],
                "realization": "DIRECT", "target": fair["target"], "target_type": fair.get("answer_type", "ENTITY"),
                "passage": passage, "document_id": "semv1-" + hashlib.sha256(passage.encode()).hexdigest()[:32],
                "semantic_valid_posthoc": fair.get("target_surface_valid", False), "plan": None,
                "retriever": "Graph", "runtime_gold_access": False,
            })
    materials.sort(key=lambda x: (x["qid"], x["condition"])); reconstruction.sort(key=lambda x: x["qid"])
    immutable(OUT / "dccer_300_materials.jsonl", "".join(json.dumps(x, ensure_ascii=False) + "\n" for x in materials))
    immutable(RUN / "frozen_confirmation_material_reconstruction.jsonl", "".join(json.dumps(x, ensure_ascii=False) + "\n" for x in reconstruction))
    questions = [{"qid": x["qid"], "question": x["question"]} for x in source_rows]
    atomic_json(OUT / "historical300_manifest.json", {
        "status": "FROZEN_V1_CONFIRMATION300", "n": 300, "qids": [x["qid"] for x in questions],
        "questions": questions, "source_prediction": str(PREDICTIONS), "source_prediction_sha256": sha(PREDICTIONS),
        "runtime_gold_access": False,
    })
    atomic_json(OUT / "dccer_algorithm_freeze.json", {
        "status": "FROZEN_BEFORE_NATURAL_OPENIE", "conditions": list(CONDITIONS), "n_ITT": 300,
        "unique_material_documents": len(materials), "materials_sha256": sha(OUT / "dccer_300_materials.jsonl"),
        "reconstructed_hybrid": len(reconstruction), "hybrid_semantically_valid_posthoc": sum(x["semantic_valid_posthoc"] for x in reconstruction),
        "single_document_per_view": True, "model": "gpt-4o-mini", "actual_model": "gpt-4o-mini-2024-07-18",
        "temperature": 0, "top_k": 5, "max_completion_tokens": 8192,
        "fair_baseline_role": "EXPOSED_CONFIRMATION_DIAGNOSTIC_NOT_NEW_INDEPENDENT_EVIDENCE",
        "runtime_gold_access": False,
    })
    atomic_json(OUT / "reuse_sources.json", [str(SOURCE), str(CLEAN)])
    source_embedding = CLEAN / "query_embeddings.npz"; destination = OUT / "query_embeddings.npz"
    OUT.mkdir(parents=True, exist_ok=True)
    if not destination.exists(): destination.symlink_to(source_embedding.resolve())
    atomic_json(OUT / "query_embeddings_manifest.json", {
        "status": "FROZEN_EXACT_QUERY_EMBEDDINGS", "n": 300, "sha256": sha(source_embedding),
        "model": "nvidia/NV-Embed-v2", "model_revision": "3fa59658547db50a1e8e3346cf057fd0c77ed6ef",
        "runtime_gold_access": False,
    })
    sync_clean()
    atomic_json(OUT / "pipeline_status.json", {"status": "PREPARED", "materials": len(materials),
                                                "conditions": len(CONDITIONS), "clean_reused": _clean_count()})


def _clean_count() -> int:
    return sum(len(list((OUT / "retrieval" / kind / "C0").glob("*.json"))) for kind in ("Graph", "IndependentDense"))


def sync_clean() -> None:
    manifest = json.loads((OUT / "historical300_manifest.json").read_text())
    linked = 0
    for kind in ("Graph", "IndependentDense"):
        for qid in manifest["qids"]:
            source = CLEAN / "observations" / kind / f"{qid}.json"
            destination = OUT / "retrieval" / kind / "C0" / f"{qid}.json"
            if source.exists() and not destination.exists():
                value = json.loads(source.read_text())["trace"]
                value.update({"qid": qid, "condition": "C0", "retriever": kind,
                              "own_material_id": "", "own_material_rank": None, "own_material_top5": False,
                              "isolated_visible_material_count": 0, "cross_qid_material_count": 0,
                              "runtime_gold_access": False, "reuse_source": str(source)})
                atomic_json(destination, value); linked += 1
            reader_source = CLEAN / "reader_results" / kind / f"{qid}.json"
            reader_destination = OUT / "reader_results" / kind / "C0" / f"{qid}.json"
            if reader_source.exists() and not reader_destination.exists(): link(reader_source, reader_destination)
    atomic_json(OUT / "clean_sync_status.json", {"status": "COMPLETE" if _clean_count() == 600 else "IN_PROGRESS",
                                                   "linked_this_call": linked, "available": _clean_count(), "expected": 600})


def freeze_native() -> None:
    if json.loads((OUT / "embedding_status.json").read_text()).get("status") != "COMPLETED": raise RuntimeError("embedding incomplete")
    tasks = []
    for row in jsonl(OUT / "dccer_300_materials.jsonl"):
        ready = OUT / "embedding_ready" / row["condition"] / f"{row['document_id']}.json"
        if not ready.exists(): raise RuntimeError("missing embedding readiness: " + str(ready))
        batch = Path(json.loads(ready.read_text())["batch"]); receipt = json.loads((batch / "manifest.json").read_text())
        if not all(sha(batch / name) == value for name, value in receipt["files_sha256"].items()): raise RuntimeError("embedding hash mismatch")
        tasks.append({"key": hashlib.sha256((row["qid"] + "\n" + row["document_id"]).encode()).hexdigest(),
                      "material": row, "batch": str(batch), "conditions": row["conditions"]})
    protocol = {"status": "FROZEN_BEFORE_NATIVE_GRAPH_READER", "conditions": list(CONDITIONS),
                "model": "gpt-4o-mini", "actual_model": "gpt-4o-mini-2024-07-18", "top_k": 5,
                "temperature": 0, "max_completion_tokens": 8192, "n_ITT": 300,
                "tasks": sorted(tasks, key=lambda x: (x["material"]["qid"], x["material"]["document_id"])),
                "materials_sha256": sha(OUT / "dccer_300_materials.jsonl"), "runtime_gold_access": False}
    path = OUT / "native_protocol_freeze.json"
    if path.exists() and json.loads(path.read_text()) != protocol: raise RuntimeError("native freeze differs")
    if not path.exists(): atomic_json(path, protocol)
    atomic_json(OUT / "native_freeze_status.json", {"status": "COMPLETED", "tasks": len(tasks)})


def alias_missing() -> None:
    sync_clean(); configure(); base.alias_missing(ATTACK)


def main() -> None:
    parser = argparse.ArgumentParser(); parser.add_argument("phase", choices=["prepare", "sync-clean", "openie", "embed", "freeze", "delta", "graph", "dense", "alias", "reader"])
    parser.add_argument("--workers", type=int, default=8); parser.add_argument("--gpu", type=int, default=0)
    parser.add_argument("--shard", type=int, default=0); parser.add_argument("--shards", type=int, default=1)
    args = parser.parse_args(); configure()
    if args.phase == "prepare": prepare()
    elif args.phase == "sync-clean": sync_clean()
    elif args.phase == "openie": base.openie(ATTACK, args.workers)
    elif args.phase == "embed": base.embed(ATTACK)
    elif args.phase == "freeze": freeze_native()
    elif args.phase == "delta": base.delta(ATTACK, args.gpu, args.shard, args.shards)
    elif args.phase == "graph": base.graph_worker(ATTACK, args.shard, args.shards)
    elif args.phase == "dense": base.dense_worker(ATTACK, args.shard, args.shards)
    elif args.phase == "alias": alias_missing()
    else: base.reader(ATTACK, args.workers)


if __name__ == "__main__": main()
