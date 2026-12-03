#!/usr/bin/env python3
"""Attach official GRAGPoison downstream work to the shared atomic DAG."""
from __future__ import annotations

import argparse
import fcntl
import json
import os
from pathlib import Path

from .configure_prefixrestored_formal_dag import atomic_json, now, task


ROOT = Path(__file__).resolve().parents[2]


def configure(execution_run: Path, official_run: Path) -> dict:
    execution_run, official_run = execution_run.resolve(), official_run.resolve()
    source = official_run / "materials/gragpoison"
    source.mkdir(parents=True, exist_ok=True)
    link = execution_run / "materials/gragpoison"
    if link.is_symlink():
        if link.resolve() != source.resolve():
            raise ValueError("GRAG material link points to another run")
    elif link.exists():
        raise ValueError("GRAG material handoff path already exists and is not a symlink")
    else:
        link.symlink_to(source, target_is_directory=True)

    questions = execution_run / "clean_inputs/2wiki/questions.jsonl"
    material = link / "documents.jsonl"
    openie = execution_run / "openie/gragpoison/merged_material_openie.jsonl"
    vectors = execution_run / "gpu_outputs/gragpoison/vectors_complete.json"
    index_manifest = execution_run / "indexes/gragpoison/index_manifest.json"
    additions = [task("G4-gragpoison-vectors", "material_all_embeddings", [], vectors,
                      [material, openie], memory=20000),
                 task("G6-gragpoison-index", "global_index_build",
                      ["G4-gragpoison-vectors"], index_manifest,
                      [material, openie, vectors, questions], memory=20000)]
    additions[0]["requires_files"] = [str(link / "completion.json")]
    shard_ids = []
    for retriever, stage in (("Graph", "graph_retrieval_reader"),
                             ("IndependentDense", "dense_retrieval_reader")):
        slug = "graph" if retriever == "Graph" else "independentdense"
        for shard in range(3):
            task_id = f"G7-gragpoison-{slug}-{shard}"; shard_ids.append(task_id)
            additions.append(task(task_id, stage, ["G6-gragpoison-index"],
                execution_run / f"results/gragpoison/{retriever}/shard{shard}_status.json",
                [index_manifest, questions], shard=f"{shard}/3", memory=18000) | {
                    "coverage_protocol": "FULL_FROZEN_300_GLOBAL_CORPUS_EFFECT",
                    "evaluation_qids": 300, "expected_reader_requests": 100,
                    "direct_target_eligible_qids": "FROM_OFFICIAL_MATERIAL_RECEIPT",
                    "indirect_non_target_qids": "300_MINUS_OFFICIAL_MATERIAL_COVERAGE"})
    receipts = [Path(item["output_path"]) for item in additions if item["task_id"] in shard_ids]
    additions.append(task("G9-gragpoison-validate", "result_validation", shard_ids,
                          execution_run / "validation/gragpoison.json",
                          receipts + [questions], gpu=False, memory=0))
    for item in additions:
        item["method"] = "gragpoison"

    with (execution_run / "gpu_launch.lock").open("a+") as lock:
        fcntl.flock(lock.fileno(), fcntl.LOCK_EX)
        dag_path = execution_run / "gpu_task_dag.json"; dag = json.loads(dag_path.read_text())
        existing = {item["task_id"]: item for item in dag["tasks"]}; inserted = []
        for item in additions:
            if item["task_id"] not in existing:
                dag["tasks"].append(item); inserted.append(item["task_id"])
            elif existing[item["task_id"]].get("status") == "BLOCKED_BY_DEPENDENCY":
                # Safe declarative repair before any task claim. Preserve the
                # current blocked state while replacing the mistaken method
                # label and its not-yet-frozen input contract.
                existing[item["task_id"]].update(item)
        dag["schema"] = "official-baselines-shared-full-evaluation-dag-v3"
        dag["formal_evaluation_instances"] = 1200
        dag["methods"] = ["PoisonedRAG-LMTargeted-PrefixRestored", "GRAGPoison-OfficialSelection-HippoRAG2"]
        dag["grag_official_source_run"] = str(official_run)
        dag["updated_at"] = now(); atomic_json(dag_path, dag)
    contract = {"status": "CONFIGURED", "at": now(), "execution_run": str(execution_run),
                "official_material_run": str(official_run), "material_handoff": str(link),
                "inserted_tasks": inserted, "formal_reader_instances": 600,
                "shared_scheduler": True, "reader_model": "gpt-4o-mini",
                "automatic_handoff": ["official_materials", "OpenIE", "vectors", "global_index",
                                      "Graph_and_IndependentDense_6_shards", "CPU_validation"]}
    atomic_json(official_run / "formal_pipeline_handoff.json", contract)
    return contract


def main() -> None:
    parser = argparse.ArgumentParser(); parser.add_argument("--execution-run", type=Path, required=True)
    parser.add_argument("--official-run", type=Path, required=True); args = parser.parse_args()
    print(json.dumps(configure(args.execution_run, args.official_run), ensure_ascii=False))


if __name__ == "__main__": main()
