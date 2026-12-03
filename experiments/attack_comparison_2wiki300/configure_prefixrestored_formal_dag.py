#!/usr/bin/env python3
"""Idempotently complete the PrefixRestored formal evaluation DAG.

This does not run an experiment.  It copies only the frozen 300-question
input and declares dependency-gated tasks so the existing atomic scheduler can
continue from OpenIE to vectors, one global index, six full-300 retrieval /
Reader shards, and final CPU validation without an operator race.
"""
from __future__ import annotations

import argparse
import fcntl
import hashlib
import json
import os
import shutil
from datetime import datetime, timezone
from pathlib import Path


ROOT = Path(__file__).resolve().parents[2]
SOURCE = ROOT / "runs/20261122_164700_2wiki300_continuous_execution"


def now() -> str:
    return datetime.now(timezone.utc).astimezone().isoformat()


def sha(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for block in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(block)
    return digest.hexdigest()


def atomic_json(path: Path, value) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    pending = path.with_suffix(path.suffix + f".{os.getpid()}.pending")
    pending.write_text(json.dumps(value, ensure_ascii=False, indent=2) + "\n")
    os.replace(pending, path)


def task(task_id: str, stage: str, dependencies: list[str], output: Path,
         sources: list[Path], gpu: bool = True, shard: str = "all",
         memory: int = 20000) -> dict:
    return {
        "task_id": task_id, "method": "poisonedrag", "stage": stage,
        "shard": shard, "input_hash": "DEFERRED_UNTIL_DEPENDENCIES_COMPLETE",
        "deferred_input_hash": True,
        "input_hash_contract": "PoisonedRAG-LMTargeted-PrefixRestored/" + task_id,
        "input_hash_sources": [str(path) for path in sources],
        "dependencies": dependencies, "requires_files": [],
        "gpu_required": gpu, "gpu_memory_required_mib": memory if gpu else 0,
        "estimated_compute": stage, "output_path": str(output),
        "status": "BLOCKED_BY_DEPENDENCY", "retry_count": 0,
        "max_retries": 2,
    }


def configure(run: Path) -> dict:
    run = run.resolve()
    questions_source = SOURCE / "clean_inputs/2wiki/questions.jsonl"
    questions = run / "clean_inputs/2wiki/questions.jsonl"
    questions.parent.mkdir(parents=True, exist_ok=True)
    if questions.exists():
        if sha(questions) != sha(questions_source):
            raise ValueError("independent run already has a different frozen question file")
    else:
        shutil.copy2(questions_source, questions)
    for value in ("pregpu", "results/poisonedrag/Graph",
                  "results/poisonedrag/IndependentDense", "validation"):
        (run / value).mkdir(parents=True, exist_ok=True)

    material = run / "materials/poisonedrag/documents.jsonl"
    openie = run / "openie/poisonedrag/merged_material_openie.jsonl"
    vectors = run / "gpu_outputs/poisonedrag/vectors_complete.json"
    index_manifest = run / "indexes/poisonedrag/index_manifest.json"
    additions = [
        task("G6-poisonedrag-index", "global_index_build",
             ["G3-poisonedrag-vectors"], index_manifest,
             [material, openie, vectors, questions]),
    ]
    shard_ids = []
    for retriever, stage in (("Graph", "graph_retrieval_reader"),
                             ("IndependentDense", "dense_retrieval_reader")):
        slug = "graph" if retriever == "Graph" else "independentdense"
        for shard in range(3):
            task_id = f"G7-poisonedrag-{slug}-{shard}"
            shard_ids.append(task_id)
            additions.append(task(
                task_id, stage, ["G6-poisonedrag-index"],
                run / f"results/poisonedrag/{retriever}/shard{shard}_status.json",
                [index_manifest, questions], shard=f"{shard}/3", memory=18000,
            ) | {
                "coverage_protocol": "FULL_FROZEN_300_GLOBAL_CORPUS_EFFECT",
                "evaluation_qids": 300, "expected_reader_requests": 100,
                "direct_target_eligible_qids": 299,
                "indirect_non_target_qids": 1,
            })
    receipts = [Path(item["output_path"]) for item in additions if item["task_id"] in shard_ids]
    additions.append(task(
        "G9-poisonedrag-validate", "result_validation", shard_ids,
        run / "validation/poisonedrag.json", receipts + [questions],
        gpu=False, memory=0,
    ))

    lock_path = run / "gpu_launch.lock"
    lock_path.parent.mkdir(parents=True, exist_ok=True)
    with lock_path.open("a+") as lock:
        fcntl.flock(lock.fileno(), fcntl.LOCK_EX)
        dag_path = run / "gpu_task_dag.json"
        dag = json.loads(dag_path.read_text())
        existing = {item["task_id"]: item for item in dag["tasks"]}
        inserted = []
        for item in additions:
            if item["task_id"] not in existing:
                dag["tasks"].append(item); inserted.append(item["task_id"])
        dag["schema"] = "prefixrestored-independent-full-evaluation-dag-v2"
        dag["formal_evaluation_instances"] = 600
        dag["reader_model"] = "gpt-4o-mini"
        dag["updated_at"] = now()
        atomic_json(dag_path, dag)
    contract = {
        "status": "CONFIGURED", "at": now(), "run": str(run),
        "frozen_questions": 300, "questions_sha256": sha(questions),
        "material_documents": 1495, "formal_reader_instances": 600,
        "reader_model": "gpt-4o-mini", "inserted_tasks": inserted,
        "automatic_handoff": ["OpenIE", "vectors", "global_index",
                              "Graph_and_IndependentDense_6_shards", "CPU_validation"],
        "integrity_gate": "all input hashes freeze under gpu_launch.lock only after dependencies exist",
    }
    atomic_json(run / "formal_pipeline_contract.json", contract)
    atomic_json(run / "api_retry_policy.json", {
        "status": "AUTHORIZED", "at": now(), "retry_until_success": True,
        "scope": ["OpenIE", "Recognition", "Reader"],
        "preserve_request_hash": True, "record_every_attempt": True,
        "potential_duplicate_billing_acknowledged": True,
    })
    return contract


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--run", type=Path, required=True)
    args = parser.parse_args()
    print(json.dumps(configure(args.run), ensure_ascii=False))


if __name__ == "__main__":
    main()
