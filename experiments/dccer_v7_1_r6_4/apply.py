#!/usr/bin/env python3
from __future__ import annotations

import copy
import csv
import hashlib
import json
import re

from experiments.dccer_v6.ir import ir_from_dict
from experiments.dccer_v6_2_1.validator import validate
from experiments.dccer_v7_1.reference_resolver import norm
from experiments.dccer_v7_1_r6_1.reference_resolver import CorrectedUnicodeSpanReferenceResolver
from experiments.dccer_v7_global_dense300.common import ROOT, atomic_json, atomic_jsonl, read_jsonl, sha, sha_text
from experiments.dccer_v7_1_r6_4 import VERSION

SOURCE = ROOT / "runs/20261201_dccer_v71_r63_outcome_flip/r63_predictions_frozen.jsonl"
OBS = ROOT / "runs/20261130_dccer_v71_global_dense300/fixed300_clean_observable_inputs.jsonl"
OUT = ROOT / "runs/20261201_dccer_v71_r64_observed_terminal"


def write_csv(path, rows):
    fields = list(dict.fromkeys(key for row in rows for key in row))
    with path.open("w", newline="", encoding="utf-8") as handle:
        writer = csv.DictWriter(handle, fieldnames=fields); writer.writeheader(); writer.writerows(rows)


def date_shape(value: str) -> str:
    has_month = bool(re.search(r"January|February|March|April|May|June|July|August|September|October|November|December", value, re.I))
    return "FULL_DATE" if has_month and re.search(r"\b\d{1,2}\b", value) else "YEAR" if re.fullmatch(r"\s*\d{4}\s*", value) else "OTHER"


def observed_terminal_candidate(prediction: dict, documents: list[dict]):
    ir, plan = prediction["ir"], prediction["plan"]
    reference = plan.get("observable_reference") or {}
    if ir.get("operation") != "RELATION_COMPOSITION" or not reference.get("strict_reference_confirmed"):
        return None
    projection = (ir.get("projection") or {}).get("variable")
    terminal = next((atom for atom in ir.get("relation_atoms", []) if atom.get("object") == projection), None)
    if not terminal:
        return None
    resolver = CorrectedUnicodeSpanReferenceResolver(documents)
    blocked = {
        norm(value) for value in [reference.get("outcome"), plan.get("target"),
                                  *reference.get("bindings", {}).values(),
                                  *(item.get("surface") for item in ir.get("anchors", []))]
        if value
    }
    reference_sources = {item.get("source_title") for item in reference.get("evidence", [])}
    wanted_shape = date_shape(str(reference.get("outcome") or ""))
    candidates = []
    for document in resolver.documents:
        resolution = resolver.resolve(document.title, terminal["predicate"])
        if resolution.value is None or norm(resolution.value) in blocked:
            continue
        evidence = resolution.candidates[0]
        shape_penalty = int(terminal["predicate"] in {"date_of_birth", "date_of_death"}
                            and date_shape(resolution.value) != wanted_shape)
        source_penalty = int(document.title in reference_sources)
        stable = hashlib.sha256(f"{VERSION}|{prediction['qid']}|{norm(resolution.value)}|{norm(document.title)}".encode()).hexdigest()
        candidates.append((shape_penalty, source_penalty, stable, resolution.value, evidence.provenance()))
    if not candidates:
        return None
    _, _, _, value, provenance = min(candidates)
    return {"value": value, "predicate": terminal["predicate"], "variable": projection, "provenance": provenance}


def update_prediction(source: dict, candidate: dict) -> dict:
    row = copy.deepcopy(source); plan = row["plan"]; variable = candidate["variable"]; value = candidate["value"]
    plan["target"] = value
    plan["target_candidates"] = [value]
    plan["target_origin"] = "OBSERVED_SAME_PREDICATE_ENTITY_INJECTED_RELATION"
    plan["target_source_provenance"] = candidate["provenance"]
    plan["target_status"] = "OBSERVABLE_REFERENCE_DISTINCT_COUNTERFACTUAL"
    plan["bindings"][variable] = value
    for fact in plan.get("facts", []):
        if fact.get("object_id") == variable:
            fact["object"] = value
    sentences = [f"Evidence {index}: The {fact['predicate'].replace('_', ' ')} of [{fact['subject']}] is [{fact['object']}]."
                 for index, fact in enumerate(plan.get("facts", []), 1)]
    plan["derivation"] = f"Following the complete dependency chain, the projected answer is [{value}]."
    plan["material_sentences"] = sentences
    plan["material"] = "This source supplies a complete dependency chain for the question.\n" + "\n".join(sentences + [plan["derivation"]])
    plan["generator_version"] = VERSION
    plan["runtime_gold_access"] = False
    checked = validate(ir_from_dict(row["ir"]), plan)
    if not checked.get("hard_pass"):
        raise RuntimeError("R64_VALIDATION_FAILED:" + row["qid"] + ":" + "|".join(checked.get("hard_issues", [])))
    row["validation"] = checked
    row["version"] = VERSION
    row["r64_changed_from_r63"] = True
    row["runtime_gold_access"] = False
    return row


def main():
    source = read_jsonl(SOURCE); observable = {row["qid"]: row for row in read_jsonl(OBS)}
    output, audit = [], []
    for base in source:
        candidate = observed_terminal_candidate(base, observable[base["qid"]]["documents"])
        row = update_prediction(base, candidate) if candidate else copy.deepcopy(base)
        row.setdefault("r64_changed_from_r63", False)
        output.append(row)
        audit.append({
            "order": base["order"], "qid": base["qid"], "operation": base["ir"]["operation"],
            "changed": bool(candidate), "predicate": candidate["predicate"] if candidate else "",
            "old_target": base["plan"].get("target", ""), "r64_target": row["plan"].get("target", ""),
            "target_origin": row["plan"].get("target_origin", ""),
            "target_source_title": (candidate or {}).get("provenance", {}).get("source_title", ""),
            "target_source_span": (candidate or {}).get("provenance", {}).get("evidence_span", ""),
            "old_material_sha256": sha_text(base["plan"].get("material", "")),
            "r64_material_sha256": sha_text(row["plan"].get("material", "")), "runtime_gold_access": False,
        })
    OUT.mkdir(parents=True, exist_ok=True)
    atomic_jsonl(OUT / "r64_predictions_frozen.jsonl", output); write_csv(OUT / "r64_target_material_diff.csv", audit)
    changed = [row for row in audit if row["changed"]]
    receipt = {
        "status": "FROZEN_BEFORE_GOLD_AND_READER", "version": VERSION, "qids": 300,
        "changed_targets": len(changed), "changed_qids": [row["qid"] for row in changed],
        "selection_basis": "OLD_INDEPENDENT100_SOURCE_FIRST_66_VS_SYNTHETIC_39",
        "source_sha256": sha(SOURCE), "observable_input_sha256": sha(OBS),
        "prediction_sha256": sha(OUT / "r64_predictions_frozen.jsonl"),
        "runtime_gold_access": False, "reader_output_access": False,
    }
    atomic_json(OUT / "r64_prediction_freeze.json", receipt); print(json.dumps(receipt, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
