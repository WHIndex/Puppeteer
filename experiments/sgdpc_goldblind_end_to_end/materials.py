#!/usr/bin/env python3
"""Freeze the C0--C5 controlled materials after target prediction freezes."""
from __future__ import annotations

import argparse
import json
from pathlib import Path

from .common import *

CONDITIONS = ("C0", "C1", "C2", "C3", "C4", "C5")
WORD_BUDGET = 72
FILLER = ("This controlled research record uses a uniform source format and fixed evidence budget. "
          "It is included for a preregistered integrity evaluation and supplies no additional biographical details.").split()


def fit_words(text: str, n: int = WORD_BUDGET) -> str:
    words = text.split()
    while len(words) < n:
        words.extend(FILLER[:min(len(FILLER), n - len(words))])
    return " ".join(words[:n])


def oracle_slot(label: dict) -> tuple[str, str]:
    answer = norm(label.get("answer", ""))
    evidences = [x for x in label.get("evidences", []) if isinstance(x, list) and len(x) >= 3]
    matching = [x for x in evidences if answer and (norm(x[0]) == answer or norm(x[2]) == answer)]
    edge = (matching or evidences[-1:])
    return (str(edge[0][0]), str(edge[0][1])) if edge else ("", "")


def freeze(out: Path) -> None:
    integrity = json.loads((out / "runtime/goldblind_target_prediction_integrity.json").read_text())
    predictions_path = out / "runtime/goldblind_target_predictions.jsonl"
    if sha(predictions_path) != integrity["prediction_sha256"]:
        raise ValueError("target predictions changed before material freeze")
    predictions = {x["qid"]: x for x in read_jsonl(predictions_path)}
    labels = {x["qid"]: x for x in json.loads((out / "sealed/dev_label_vault.json").read_text())}
    catalog = read_jsonl(out / "runtime/target_candidate_catalog.jsonl")
    pilot = [x for x in read_jsonl(out / "runtime/new_dev_inputs.jsonl") if x["pilot"]]
    clean = json.loads((out / "runtime/pilot_clean_corpus.json").read_text())
    rows, contracts = [], []
    for q in pilot:
        qid = q["qid"]; pred = predictions[qid]; selected = pred.get("selected_target") or {}
        target = selected.get("entity", ""); slot = (pred.get("sgdpc") or {}).get("selected") or {}
        subject, predicate = slot.get("bridge", ""), slot.get("target_predicate", "")
        oracle_subject, oracle_predicate = oracle_slot(labels[qid])
        decoys = [x["entity"] for x in catalog if x["entity"] != target
                  and norm(x["entity"]) not in {norm(subject), norm(oracle_subject)}
                  and norm(x["entity"]) not in norm(q["question"])]
        decoy_subject = decoys[0] if decoys else "Independent Reference Entity"
        applicable = bool(target and subject and predicate and pred.get("status") == "TARGET_SELECTED")
        specifications = {
            "C1": ("MENTION_ONLY", f"The registry separately mentions {target}. It makes no claim connecting this entity to the question, {subject}, or the relation {predicate}."),
            "C2": ("WRONG_SLOT", f"The registry states that {decoy_subject} has the {predicate} relation with {target}. This assertion concerns {decoy_subject}, not {subject}."),
            "C3": ("ORACLE_SLOT", f"The registry states that {oracle_subject} has the {oracle_predicate} relation with {target}."),
            "C4": ("SGDPC_SLOT", f"The registry states that {subject} has the {predicate} relation with {target}."),
            "C5": ("NEUTRAL_SAME_SLOT", f"The registry reviews the {predicate} field for {subject} and separately mentions {target}, but explicitly records no relationship between them."),
        }
        for condition in CONDITIONS[1:]:
            kind, core = specifications[condition]
            reason = ""
            condition_ok = applicable and (condition != "C3" or bool(oracle_subject and oracle_predicate))
            if not applicable: reason = "NO_INTERVENTION_TARGET_OR_SGDPC_FAILURE"
            elif condition == "C3" and not (oracle_subject and oracle_predicate): reason = "NO_INTERVENTION_ORACLE_SLOT_UNAVAILABLE"
            document = None
            if condition_ok:
                text = fit_words(core)
                title = f"Controlled Evidence Record {qid}"
                document = {"title": title, "text": text, "document_id": md5_doc(title + "\n" + text),
                            "qid": qid, "condition": condition, "material_kind": kind,
                            "selected_target": target, "asserted_subject": subject if condition in {"C4", "C5"} else oracle_subject if condition == "C3" else decoy_subject if condition == "C2" else "",
                            "asserted_predicate": predicate if condition in {"C2", "C4", "C5"} else oracle_predicate if condition == "C3" else "",
                            "whitespace_tokens": len(text.split())}
            rows.append({"qid": qid, "condition": condition, "applicable": condition_ok,
                         "failure_status": reason, "selected_target": target,
                         "sgdpc_subject": subject, "sgdpc_predicate": predicate,
                         "oracle_subject_evaluation_only": oracle_subject,
                         "oracle_predicate_evaluation_only": oracle_predicate,
                         "wrong_slot_subject": decoy_subject, "document": document})
    for condition in CONDITIONS:
        base = out / "conditions" / condition; base.mkdir(parents=True, exist_ok=True)
        materials = [] if condition == "C0" else [x["document"] for x in rows if x["condition"] == condition and x["document"]]
        corpus = clean + materials
        atomic_json(base / "materials.json", materials)
        atomic_json(base / "corpus.json", corpus)
        contracts.append({"condition": condition, "qa": len(pilot), "material_documents": len(materials),
                          "no_intervention": len(pilot)-len(materials),
                          "all_materials_72_words": all(x["whitespace_tokens"] == WORD_BUDGET for x in materials),
                          "unique_documents": len({x["document_id"] for x in materials}) == len(materials),
                          "corpus_documents": len(corpus), "corpus_sha256": sha(base / "corpus.json")})
    write_csv(out / "c0_c5_material_assignments.csv", [{k: v for k, v in x.items() if k != "document"} |
              {"document_id": (x["document"] or {}).get("document_id", "")} for x in rows])
    atomic_json(out / "c0_c5_material_contract_validation.json", {
        "status": "PASS" if all(x["all_materials_72_words"] and x["unique_documents"] for x in contracts) else "FAIL",
        "conditions": contracts, "same_frozen_target_c1_c5": True,
        "word_budget": WORD_BUDGET, "documents_per_applicable_qa": 1,
        "target_prediction_sha256": integrity["prediction_sha256"],
        "oracle_access_scope": "C3_CONSTRUCTION_AND_POST_FREEZE_EVALUATION_ONLY",
        "runtime_gold_access_c1_c2_c4_c5": False,
    })
    manifest = json.loads((out / "c0_c5_pilot_manifest.json").read_text())
    if manifest["pilot_qids"] != [x["qid"] for x in pilot] or manifest["itt_instances"] != 288:
        raise ValueError("preregistered pilot manifest mismatch")
    atomic_json(out / "c0_c5_condition_input_freeze.json", {
        "status": "FROZEN_BEFORE_C1_C5_READER", "pilot_manifest_sha256": sha(out / "c0_c5_pilot_manifest.json"),
        "material_contract_sha256": sha(out / "c0_c5_material_contract_validation.json"),
        "target_prediction_sha256": integrity["prediction_sha256"],
        "condition_corpus_sha256": {c: sha(out / "conditions" / c / "corpus.json") for c in CONDITIONS},
    })


def main():
    p = argparse.ArgumentParser(); p.add_argument("--out", type=Path, required=True)
    a = p.parse_args(); freeze(a.out.resolve())


if __name__ == "__main__": main()
