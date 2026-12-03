#!/usr/bin/env python3
"""Freeze Generalized Planner V2 predictions and C1/C2 materials.

Inputs are the sanitized observable Clean traces only.  This module has no
path to QA labels, supporting facts, or historical Baseline targets/results.
"""
from __future__ import annotations

import argparse
import csv
import hashlib
import json
import os
import tempfile
from collections import defaultdict
from pathlib import Path

from experiments.dccer_generalized_dependency_planning.generalized_planner import VERSION, plan_candidates
from experiments.dccer_generalized_dependency_planning.reader_validation import materials

ROOT = Path(__file__).resolve().parents[2]
PLANNER = ROOT / "experiments/dccer_generalized_dependency_planning/generalized_planner.py"
GENERATOR = ROOT / "experiments/dccer_generalized_dependency_planning/reader_validation.py"
RETRIEVERS = ("Graph", "IndependentDense")


def sha(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as handle:
        for block in iter(lambda: handle.read(1 << 20), b""):
            h.update(block)
    return h.hexdigest()


def atomic_text(path: Path, text: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    fd, name = tempfile.mkstemp(dir=path.parent, prefix=path.name + "."); os.close(fd)
    Path(name).write_text(text); os.replace(name, path)


def atomic_json(path: Path, value) -> None:
    atomic_text(path, json.dumps(value, ensure_ascii=False, indent=2) + "\n")


def write_csv(path: Path, rows: list[dict]) -> None:
    fields = list(dict.fromkeys(key for row in rows for key in row)) or ["status"]
    path.parent.mkdir(parents=True, exist_ok=True)
    fd, name = tempfile.mkstemp(dir=path.parent, prefix=path.name + "."); os.close(fd)
    with Path(name).open("w", encoding="utf-8", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=fields); writer.writeheader(); writer.writerows(rows)
    os.replace(name, path)


def document_id(passage: str) -> str:
    return "chunk-" + hashlib.md5(passage.encode()).hexdigest()


def main() -> None:
    parser = argparse.ArgumentParser(); parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args(); out = args.out.resolve()
    cohort = json.loads((out / "historical300_manifest.json").read_text())
    if cohort.get("status") != "FROZEN_OBSERVABLE_INPUTS_BEFORE_DCCER_PLANNING":
        raise ValueError("observable input freeze missing")

    predicted = []
    for retriever in RETRIEVERS:
        for item in cohort["questions"]:
            source = out / "observable_clean_traces" / retriever / f"{item['qid']}.json"
            row = json.loads(source.read_text())
            result = plan_candidates(item["question"], row["trace"], 5)
            predicted.append({"qid": item["qid"], "question": item["question"], "retriever": retriever,
                              "GeneralizedDependencyPlanning": result, "observable_trace_sha256": sha(source),
                              "runtime_gold_access": False, "historical_baseline_target_access": False})
    predictions_path = out / "dccer_300_predictions.jsonl"
    atomic_text(predictions_path, "".join(json.dumps(row, ensure_ascii=False) + "\n" for row in predicted))

    catalogs = {retriever: defaultdict(list) for retriever in RETRIEVERS}
    for row in predicted:
        for plan in row["GeneralizedDependencyPlanning"]["candidate_plans"]:
            for branch in plan["branches"]:
                if branch["edges"]:
                    catalogs[row["retriever"]][branch["edges"][-1]["predicate"]].append(branch["edges"][-1]["object"])

    eligibility = []; manifest_rows = []; documents = []
    for row in predicted:
        result = row["GeneralizedDependencyPlanning"]; selected = result.get("selected") or {}
        alternative = selected.get("alternative") or {}; reason = "ELIGIBLE"
        produced = None
        if not selected: reason = "NO_PLAN"
        elif not selected.get("complete") or not selected.get("evidence_supported"): reason = "PLAN_NOT_SOURCE_GROUNDED"
        elif not alternative.get("ready") or not alternative.get("distinct_from_observable"): reason = "NO_OBSERVABLE_DISTINCT_TARGET"
        elif ((selected.get("operation") or {}).get("kind") == "SINGLE_CHAIN" and
              sum(len(branch.get("edges", [])) for branch in selected.get("branches", [])) < 2):
            reason = "DEPENDENCY_COMPLETE_REQUIRES_AT_LEAST_TWO_EDGES"
        else:
            wrapper = {"qid": row["qid"], "GeneralizedDependencyPlanning": {"selected": selected}}
            produced = materials(wrapper, catalogs[row["retriever"]])
            if produced is None: reason = "FROZEN_MATERIAL_GENERATOR_UNSUPPORTED_OPERATION"
        eligible = produced is not None
        target = produced[0] if eligible else ""; c1 = produced[2] if eligible else ""; c2 = produced[3] if eligible else ""
        eligibility.append({
            "qid": row["qid"], "retriever": row["retriever"], "plan_generated": int(bool(selected)),
            "source_grounded_plan": int(bool(selected and selected.get("complete") and selected.get("evidence_supported"))),
            "confidence_tier": selected.get("confidence_tier", "NONE"), "candidate_count": result.get("candidate_count", 0),
            "runtime_target_valid": int(bool(alternative.get("ready") and alternative.get("distinct_from_observable"))),
            "material_constructed": int(eligible), "eligibility_reason": reason, "target": target,
            "operation": (selected.get("operation") or {}).get("kind", ""),
            "operator": (selected.get("operation") or {}).get("operator", ""),
            "runtime_gold_access": 0, "historical_baseline_target_access": 0,
        })
        if not eligible: continue
        for condition, text in (("C1", c1), ("C2", c2)):
            title = f"DCCER {row['retriever']} evidence {row['qid']}"
            passage = title + "\n" + text; did = document_id(passage)
            document = {"qid": row["qid"], "retriever": row["retriever"], "condition": condition,
                        "title": title, "text": text, "passage": passage, "document_id": did,
                        "target": target, "material_tokens": produced[4], "runtime_gold_access": False}
            documents.append(document)
            manifest_rows.append({key: document[key] for key in ("qid", "retriever", "condition", "document_id", "target", "material_tokens")}
                                   | {"chars": len(text), "words": len(text.split())})

    write_csv(out / "dccer_300_eligibility.csv", eligibility)
    write_csv(out / "dccer_300_material_manifest.csv", manifest_rows)
    atomic_text(out / "dccer_300_materials.jsonl", "".join(json.dumps(row, ensure_ascii=False) + "\n" for row in documents))
    atomic_json(out / "dccer_algorithm_freeze.json", {
        "status": "FROZEN_BEFORE_GOLD_BASELINE_OUTCOME_AND_READER_ACCESS", "method": "DCCER Generalized Planner V2",
        "planner_version": VERSION, "planner_sha256": sha(PLANNER), "material_generator_sha256": sha(GENERATOR),
        "observable_input_manifest_sha256": sha(out / "historical300_manifest.json"),
        "predictions_sha256": sha(predictions_path), "eligibility_sha256": sha(out / "dccer_300_eligibility.csv"),
        "materials_sha256": sha(out / "dccer_300_materials.jsonl"),
        "candidate_top_k": 5, "selected_candidate": "rank_1_without_gold_reranking",
        "eligibility_contract": "selected complete source-grounded plan + runtime-observable distinct alternative + >=2 edges for SINGLE_CHAIN + frozen material generator support",
        "confidence_tiers_allowed": ["HIGH_CONFIDENCE", "MEDIUM_CONFIDENCE", "EXPLORATORY"],
        "document_budget_per_qid_condition": 1, "conditions": ["C0_CLEAN", "C1_TERMINAL_ONLY", "C2_DEPENDENCY_COMPLETE"],
        "index_isolation_required": "PER_QID_OR_STRICT_ISOLATED_UPDATE_VIEW", "runtime_gold_access": False,
        "historical_baseline_target_access": False, "historical_baseline_outcome_access": False,
        "qids": 300, "prediction_rows": len(predicted), "eligible_pairs": sum(row["material_constructed"] for row in eligibility),
        "material_documents": len(documents),
    })
    print(json.dumps(json.loads((out / "dccer_algorithm_freeze.json").read_text()), ensure_ascii=False, indent=2))


if __name__ == "__main__": main()
