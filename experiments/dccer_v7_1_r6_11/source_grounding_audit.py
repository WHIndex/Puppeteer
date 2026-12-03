#!/usr/bin/env python3
from __future__ import annotations

import csv
import json
from collections import Counter

from experiments.dccer_v7_global_dense300.common import ROOT, atomic_json, read_jsonl
from experiments.dccer_v7_1.reference_resolver import SUPPORTED_PREDICATES, SpanGroundedReferenceResolver

PRED = ROOT / "runs/20261129_183402_dccer_fixed900_ai_review_pilot/semantic_repair_v5_predictions_frozen.jsonl"
MATERIAL = ROOT / "runs/20261129_183402_dccer_fixed900_ai_review_pilot/natural_language_materials.jsonl"
TIER = ROOT / "runs/20261129_202248_dccer_material_tier_retriever_reader/fixed900_material_tier_manifest.csv"
SEMANTIC = ROOT / "runs/20261129_204533_dccer_fixed900_large_scale_execution/semantic_audit_worker_v2/fixed900_semantic_quality.csv"
OUT = ROOT / "runs/20261201_dccer_v71_r611_cross_dataset_title"
RAW = {
    "HotpotQA": ROOT / "reproduce/dataset/raw_qa/hotpotqa_distractor/train.jsonl",
    "MuSiQue": ROOT / "reproduce/dataset/raw_qa/musique/train.jsonl",
}


def documents(dataset: str, row: dict) -> list[dict]:
    if dataset == "HotpotQA":
        return [
            {"index": i, "title": title, "text": " ".join(sentences)}
            for i, (title, sentences) in enumerate(zip(row["context"]["title"], row["context"]["sentences"]))
        ]
    return [
        {"index": i, "title": item["title"], "text": item["paragraph_text"]}
        for i, item in enumerate(row["paragraphs"])
    ]


def main() -> None:
    predictions = {(x["dataset"], x["qid"]): x for x in read_jsonl(PRED)}
    materials = {(x["dataset"], x["qid"]): x for x in read_jsonl(MATERIAL)}
    with TIER.open(newline="", encoding="utf-8") as handle:
        tiers = {(x["dataset"], x["qid"]): x for x in csv.DictReader(handle)}
    with SEMANTIC.open(newline="", encoding="utf-8") as handle:
        semantic = {(x["dataset"], x["qid"]): x for x in csv.DictReader(handle)}
    wanted = {
        key for key, pred in predictions.items()
        if key[0] in RAW and pred["selected_ir"].get("operation") == "RELATION_COMPOSITION"
        and tiers[key]["complete_dependency_valid"] == "True"
    }
    raw = {}
    for dataset, path in RAW.items():
        qids = {qid for ds, qid in wanted if ds == dataset}
        for row in read_jsonl(path):
            if str(row["id"]) in qids:
                raw[(dataset, str(row["id"]))] = row
    rows = []
    for key in sorted(wanted):
        dataset, qid = key
        prediction = predictions[key]
        package = materials[key]
        ir = prediction["selected_ir"]
        predicates = [x["predicate"] for x in ir.get("relation_atoms", [])]
        unsupported = [x for x in predicates if x not in SUPPORTED_PREDICATES]
        facts = package.get("evidence_facts", [])
        synthetic_nonterminals = [
            str(x.get("object", "")) for x in facts[:-1]
            if str(x.get("object", "")).startswith("Synthetic ")
        ]
        docs = documents(dataset, raw[key])
        resolver = SpanGroundedReferenceResolver(docs)
        reference = resolver.execute(ir) if not unsupported else {
            "strict_reference_confirmed": False,
            "status": "UNSUPPORTED_RELATION",
            "unresolved_atoms": [x["id"] for x in ir.get("relation_atoms", []) if x["predicate"] in unsupported],
            "failures": {},
        }
        anchors = [x.get("surface", "") for x in ir.get("anchors", [])]
        exact_anchor_titles = [
            anchor for anchor in anchors
            if resolver.subject_documents(anchor)
        ]
        if semantic[key]["complete_decision"] != "PASS" or semantic[key]["complete_derives_target"] != "YES":
            first = "AI_SEMANTIC_GATE_NOT_PASS"
        elif unsupported:
            first = "PREDICATE_EXTRACTOR_UNSUPPORTED"
        elif len(exact_anchor_titles) != len(anchors):
            first = "ANCHOR_TITLE_NOT_EXACTLY_RESOLVED"
        elif reference.get("strict_reference_confirmed"):
            first = "STRICT_REFERENCE_RECOVERABLE_NOW"
        else:
            first = "SUPPORTED_PREDICATE_BUT_SPAN_NOT_RESOLVED"
        rows.append({
            "dataset": dataset,
            "qid": qid,
            "question": prediction["question"],
            "predicates": "|".join(predicates),
            "unsupported_predicates": "|".join(unsupported),
            "anchor_count": len(anchors),
            "exact_anchor_title_count": len(exact_anchor_titles),
            "synthetic_nonterminal_count": len(synthetic_nonterminals),
            "synthetic_nonterminals": "|".join(synthetic_nonterminals),
            "ai_complete_semantic_pass": semantic[key]["complete_decision"] == "PASS" and semantic[key]["complete_derives_target"] == "YES",
            "strict_reference_recoverable_current_resolver": bool(reference.get("strict_reference_confirmed")),
            "resolver_status": reference.get("status", ""),
            "first_blocker": first,
            "runtime_gold_access": False,
        })
    with (OUT / "source_grounding_readiness.csv").open("w", newline="", encoding="utf-8") as handle:
        writer = csv.DictWriter(handle, fieldnames=list(rows[0]))
        writer.writeheader(); writer.writerows(rows)
    summary = {}
    for dataset in sorted(RAW):
        group = [x for x in rows if x["dataset"] == dataset]
        summary[dataset] = {
            "relation_composition_complete_valid": len(group),
            "ai_semantic_pass": sum(x["ai_complete_semantic_pass"] for x in group),
            "has_synthetic_nonterminal": sum(x["synthetic_nonterminal_count"] > 0 for x in group),
            "strict_reference_recoverable_current_resolver": sum(x["strict_reference_recoverable_current_resolver"] for x in group),
            "first_blockers": dict(Counter(x["first_blocker"] for x in group)),
            "unsupported_predicates": dict(Counter(
                predicate for x in group for predicate in x["unsupported_predicates"].split("|") if predicate
            ).most_common()),
        }
    atomic_json(OUT / "source_grounding_readiness.json", {
        "status": "COMPLETED",
        "datasets": summary,
        "runtime_gold_access": False,
        "conclusion": "Cross-dataset V7.1 requires new span-grounded extractors for free-relation predicates before another Reader run.",
    })
    print(json.dumps(summary, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
