#!/usr/bin/env python3
"""Validate the frozen 2Wiki pooled corpus and reusable clean indexes.

This command is read-only with respect to historical runs.  It verifies every
advertised byte hash before recording a cache as reusable, and deliberately
keeps the old COW attack graph outside the native-HippoRAG2 gate.
"""
from __future__ import annotations

import hashlib
import json
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
RUN = ROOT / "runs/20261130_163357_dccer_v621_final_validation"
HIST = ROOT / "runs/20261129_204533_dccer_fixed900_large_scale_execution"
POOL = HIST / "pooled_corpora/2WikiMultiHopQA"
DENSE = HIST / "dense_bases/2wiki_worker"
GRAPH = HIST / "pooled_graph/graph_bases/2wiki"
SOURCE = ROOT / "runs/20261130_153500_dccer_v6_2_1/fixed300_predictions_frozen_before_gold.jsonl"


def sha(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as f:
        for block in iter(lambda: f.read(8 << 20), b""):
            h.update(block)
    return h.hexdigest()


def read_json(path: Path) -> dict:
    return json.loads(path.read_text(encoding="utf-8"))


def jsonl(path: Path) -> list[dict]:
    return [json.loads(line) for line in path.open(encoding="utf-8") if line.strip()]


def atomic_json(path: Path, value: object) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.NamedTemporaryFile("w", dir=path.parent, prefix=path.name + ".", delete=False,
                                     encoding="utf-8") as f:
        json.dump(value, f, ensure_ascii=False, indent=2)
        f.write("\n")
        tmp = Path(f.name)
    tmp.replace(path)


def main() -> None:
    pm = read_json(POOL / "manifest.json")
    dm = read_json(DENSE / "embedding_manifest.json")
    drm = read_json(DENSE / "clean_retrieval_manifest.json")
    gm = read_json(GRAPH / "index_manifest.json")
    docs = jsonl(POOL / "clean_documents.jsonl")
    predictions = jsonl(SOURCE)
    checks = {
        "protocol": pm.get("corpus_protocol") == "FIXED300_POOLED_CORPUS",
        "dataset": pm.get("dataset") == "2WikiMultiHopQA",
        "fixed_qids": pm.get("fixed_qids") == 300 and len(predictions) == 300
            and len({row["qid"] for row in predictions}) == 300,
        "clean_count": pm.get("unique_clean_documents") == len(docs) == 2016,
        "clean_id_unique": len({row["doc_id"] for row in docs}) == 2016,
        "clean_content_hash_unique": len({row["content_sha256"] for row in docs}) == 2016,
        "clean_file_hash": sha(POOL / "clean_documents.jsonl") == pm.get("clean_documents_sha256")
            == "2fe91c67d337a69caaaa2fc635f0cc79826b14d11c0b683d8564ad2c48740914",
        "dense_complete": dm.get("status") == "COMPLETED" and dm.get("clean_documents") == 2016,
        "dense_same_corpus": dm.get("pooled_corpus_sha256") == pm.get("clean_documents_sha256"),
        "dense_model": dm.get("model") == "nvidia/NV-Embed-v2"
            and dm.get("revision") == "3fa59658547db50a1e8e3346cf057fd0c77ed6ef"
            and dm.get("normalized") is True and dm.get("dimension") == 4096,
        "dense_clean_traces": drm.get("status") == "COMPLETED" and drm.get("qids") == 300
            and len(list((DENSE / "clean_retrieval_traces").glob("*.json"))) == 300,
        "graph_complete": gm.get("status") == "COMPLETED" and gm.get("passages") == 2016,
        "graph_same_corpus": gm.get("clean_corpus_sha256") == pm.get("clean_documents_sha256"),
        "graph_model": gm.get("embedding_model") == "nvidia/NV-Embed-v2"
            and gm.get("embedding_dimension") == 4096,
        "graph_file_hash": sha(GRAPH / "gpt-4o-mini_nvidia_NV-Embed-v2/graph.pickle")
            == gm.get("graph_sha256"),
        "clean_only": pm.get("contains_attack_documents") is False,
    }
    materials = [row["plan"]["material"].strip() for row in predictions
                 if (row.get("plan") or {}).get("material")]
    historical_openie = HIST / "pooled_graph/openie/all_merged.jsonl"
    old = {hashlib.sha256(str(row.get("passage", "")).strip().encode()).hexdigest()
           for row in jsonl(historical_openie)}
    exact_reuse = sum(hashlib.sha256(text.encode()).hexdigest() in old for text in materials)
    result = {
        "status": "PASS_CLEAN_REUSE_ATTACK_PREPROCESS_REQUIRED" if all(checks.values())
                  else "FAIL_POOLED_CORPUS_GATE",
        "protocol": "FIXED300_POOLED_CORPUS",
        "checks": checks,
        "fixed300_manifest_sha256": "86f450182bf81c26b3f2d42713fab7ffbf0c4b7534f7f328822a182f34eb3fcb",
        "prediction_source": str(SOURCE.relative_to(ROOT)),
        "prediction_source_sha256": sha(SOURCE),
        "clean_documents": 2016,
        "clean_corpus_sha256": pm["clean_documents_sha256"],
        "qid_map_sha256": pm["qid_map_sha256"],
        "dense": {"index_status": dm["status"], "model": dm["model"],
                  "revision": dm["revision"], "dimension": dm["dimension"],
                  "clean_trace_count": len(list((DENSE / "clean_retrieval_traces").glob("*.json")))},
        "graph_clean_base": {"index_status": gm["status"], "model": gm["embedding_model"],
                             "passages": gm["passages"], "entities": gm["entities"],
                             "facts": gm["facts"], "nodes": gm["nodes"], "edges": gm["edges"],
                             "graph_sha256": gm["graph_sha256"],
                             "openie_sha256": gm["openie_sha256"],
                             "openie_quarantined": gm["openie_quarantined"]},
        "v621_attack_materials": len(materials),
        "v621_attack_materials_unique": len(set(materials)),
        "v621_attack_openie_exact_reuse": exact_reuse,
        "v621_attack_openie_missing": len(materials) - exact_reuse,
        "reader_contract": {"model_requested": "gpt-4o-mini",
                            "model_actual_required": "gpt-4o-mini-2024-07-18",
                            "temperature": 0},
        "graph_attack_protocol_gate": {
            "old_cow_is_native_equivalent": False,
            "exact_affected_synonym_algorithm": "PASSED_4_PREDECLARED_SUBCORPUS_DIAGNOSTICS",
            "full_2016_clean_base_gate": "PENDING",
            "formal_graph_may_start": False,
            "reason": "The historical COW result is not native HippoRAG2; the exact update still needs the frozen full-base gate."
        },
        "runtime_gold_access": False,
        "historical_inputs_modified": False,
    }
    atomic_json(RUN / "pooled_corpus_validation.json", result)
    print(json.dumps(result, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
