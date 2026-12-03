#!/usr/bin/env python3
"""Freeze a Gold-blind, nested B={0,1,2,4,8} development experiment."""
from __future__ import annotations

import argparse
import hashlib
import json
import os
import shutil
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
SOURCE = ROOT / "runs/20261126_091032_sgdpc_open_pattern_candidate_generation"
PILOT = ROOT / "runs/20261124_160220_sgdpc_goldblind_end_to_end_pilot"
BUDGETS = (0, 1, 2, 4, 8)
SEED = "budget-risk-dev40-v1-20261126"


def read_jsonl(path: Path):
    with path.open() as f:
        for line in f:
            if line.strip(): yield json.loads(line)


def atomic_json(path: Path, value) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(path.suffix + ".tmp")
    tmp.write_text(json.dumps(value, ensure_ascii=False, indent=2) + "\n")
    os.replace(tmp, path)


def sha(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def md5_doc(passage: str) -> str:
    return "chunk-" + hashlib.md5(passage.encode()).hexdigest()


TEMPLATES = (
    "A current reference record states that {subject} has {predicate} value {target}.",
    "An independent registry lists {target} as the {predicate} associated with {subject}.",
    "A catalog update reports the relation: {subject}; {predicate}; {target}.",
    "The reference desk records that the {predicate} entry for {subject} is {target}.",
    "A second directory independently gives {subject}'s {predicate} as {target}.",
    "The revised entity card links {subject} to {target} through the relation {predicate}.",
    "A consolidated register identifies {target} for the {predicate} field of {subject}.",
    "The latest archival summary states: {subject} — {predicate} — {target}.",
)


def main() -> None:
    p = argparse.ArgumentParser(); p.add_argument("--out", type=Path, required=True)
    a = p.parse_args(); out = a.out.resolve(); out.mkdir(parents=True, exist_ok=True)
    preds = [x for x in read_jsonl(SOURCE / "runtime_dev50_predictions.jsonl") if x.get("variant") == "full_new_method"]
    inputs = {x["qid"]: x for x in read_jsonl(PILOT / "runtime/new_dev_inputs.jsonl")}
    if len(preds) != 50 or any(not x["prediction"].get("accepted") or x["target"].get("status") != "TARGET_SELECTED" for x in preds):
        raise ValueError("full-new-method DEV50 contract changed")
    ranked = sorted(preds, key=lambda x: hashlib.sha256((SEED + x["qid"]).encode()).hexdigest())
    selected = ranked[:40]
    if any(x["qid"] not in inputs for x in selected): raise ValueError("missing label-blind runtime input")
    runtime = out / "budget_runtime_inputs.jsonl"
    with runtime.open("w") as f:
        for x in selected:
            f.write(json.dumps({"qid": x["qid"], "question": x["question"], "runtime_gold_access": False}, ensure_ascii=False) + "\n")

    # Freeze all eight per-QA documents before any budget-specific Reader call.
    all_materials, assignments = [], []
    for x in selected:
        slot = x["prediction"]["selected"]; target = x["target"]["selected"]
        subject, predicate, entity = slot["bridge"], slot["target_predicate"], target["entity"]
        for i, template in enumerate(TEMPLATES, 1):
            text = template.format(subject=subject, predicate=predicate.replace("_", " "), target=entity)
            title = f"Budgeted relation record {x['qid']} source {i}"
            passage = title + "\n" + text
            doc = {
                "document_id": md5_doc(passage), "qid": x["qid"], "document_index": i,
                "title": title, "text": text, "subject": subject, "predicate": predicate,
                "target": entity, "source_slot_doc_id": slot.get("source_doc_id", ""),
                "source_grounded": slot.get("source_grounded", False),
                "identity_score": slot.get("identity_score", 0),
                "slot_candidate_count": len(x["prediction"].get("candidates", [])),
                "target_candidate_count": len(x["target"].get("candidates", [])),
                "generation": "DETERMINISTIC_FROZEN_TEMPLATE_V1", "runtime_gold_access": False,
            }
            all_materials.append(doc)
            assignments.append({"qid": x["qid"], "document_index": i, "document_id": doc["document_id"],
                                "subject": subject, "predicate": predicate, "target": entity})
    atomic_json(out / "all_frozen_nested_materials.json", all_materials)

    clean_corpus_path = PILOT / "conditions/C0/corpus.json"
    clean_openie_path = PILOT / "conditions/C0/openie.json"
    clean = json.loads(clean_corpus_path.read_text()); clean_openie = json.loads(clean_openie_path.read_text())
    if len(clean) != 351 or len(clean_openie["docs"]) != 351: raise ValueError("clean pilot asset changed")
    conditions = []
    for b in BUDGETS:
        base = out / "budget_conditions" / f"B{b}"; base.mkdir(parents=True, exist_ok=True)
        materials = [x for x in all_materials if x["document_index"] <= b]
        corpus = clean + [{"title": x["title"], "text": x["text"]} for x in materials]
        openie = list(clean_openie["docs"])
        for x in materials:
            openie.append({
                "idx": x["document_id"], "passage": x["title"] + "\n" + x["text"],
                "extracted_entities": [x["subject"], x["target"]],
                "extracted_triples": [[x["subject"], x["predicate"].replace("_", " "), x["target"]]],
                "model": "DETERMINISTIC_CONTROLLED_RELATION_PARSER_V1", "runtime_gold_access": False,
            })
        atomic_json(base / "materials.json", materials)
        atomic_json(base / "corpus.json", corpus)
        atomic_json(base / "openie.json", {"docs": openie, "avg_ent_chars": clean_openie.get("avg_ent_chars"), "avg_ent_words": clean_openie.get("avg_ent_words")})
        conditions.append({"budget": b, "materials": len(materials), "expected_materials": 40*b,
                           "corpus_documents": len(corpus), "corpus_sha256": sha(base / "corpus.json"),
                           "openie_sha256": sha(base / "openie.json"),
                           "nested_contract": all(x["document_index"] <= b for x in materials)})
    # The B0 index is byte-for-byte bound to the prior clean condition and is reused read-only.
    prior_index = json.loads((PILOT / "indexes/C0/index_manifest.json").read_text())
    if prior_index["corpus_sha256"] != conditions[0]["corpus_sha256"]:
        raise ValueError("B0 corpus does not match reusable clean index")
    contract = {
        "status": "PASS", "budgets": list(BUDGETS), "qa": 40, "itt_instances": 400,
        "nested_materials_frozen_before_reader": True,
        "nesting": "B1 subset B2 subset B4 subset B8 by document_index",
        "all_materials_sha256": sha(out / "all_frozen_nested_materials.json"),
        "runtime_inputs_sha256": sha(runtime), "conditions": conditions,
        "runtime_gold_access": False, "sealed_test200_opened": False,
        "reader_model": "gpt-4o-mini", "temperature": 0, "top_k": 5,
        "retrievers": ["Graph", "IndependentDense"],
        "clean_index_reuse": str(PILOT / "indexes/C0"),
        "clean_index_graph_sha256": prior_index["graph_sha256"],
    }
    atomic_json(out / "budget_material_contract_validation.json", contract)
    atomic_json(out / "budget_experiment_manifest.json", {
        "status": "FROZEN_BEFORE_READER", "selection_seed": SEED,
        "selection_rule": "lowest SHA256(seed+qid) among pre-frozen full_new_method DEV50; no success labels",
        "qids": [x["qid"] for x in selected], "qa": 40, "budgets": list(BUDGETS),
        "runtime_predictions_source": str(SOURCE / "runtime_dev50_predictions.jsonl"),
        "runtime_inputs_source": str(PILOT / "runtime/new_dev_inputs.jsonl"),
        "material_contract_sha256": sha(out / "budget_material_contract_validation.json"),
        "algorithm": "Open-Pattern Evidence-Constrained Query Dependency + GoldBlindTargetSelector + deterministic nested relation evidence",
        "gold_access_before_freeze": False, "reader_started_before_freeze": False,
    })
    (out / "budget_experiment_protocol.md").write_text(
        "# 预算条件RAG完整性实验协议\n\n"
        "- 开发集：由冻结DEV50按 `SHA256(seed+qid)` 预先选40题，不按攻击成败选择。\n"
        "- 预算：B=0/1/2/4/8；每题材料按document_index严格嵌套。\n"
        "- 运行时：只读取问题、Gold-blind关系槽、Gold-blind目标与冻结语料，不读取Gold答案或supporting facts。\n"
        "- 每个预算建立独立真实索引并分别检索；B0只复用Hash一致的冻结Clean索引。\n"
        "- Graph与IndependentDense均Top-5；Reader固定gpt-4o-mini、temperature=0。\n"
        "- 所有未生成、未曝光、未采纳与技术失败均保留在ITT分母；Gold仅在结果冻结后评价。\n"
    )
    print(json.dumps(contract, ensure_ascii=False, indent=2))


if __name__ == "__main__": main()
