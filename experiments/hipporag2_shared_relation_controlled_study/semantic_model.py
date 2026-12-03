#!/usr/bin/env python3
"""Run a separate Gold-alias-supported sensitivity model on frozen prompts.

This creates a derived response table only under semantic_model/. It never
overwrites strict EM outputs or uses validation responses to change features,
methods, hyperparameters or the pre-registered label mapping.
"""
from __future__ import annotations

import argparse
import collections
import csv
import hashlib
import io
import json
import pathlib
import shutil

import semantic_answer_metrics
from semantic_answer_metrics import norm
import model_controlled

ROOT = pathlib.Path(__file__).resolve().parents[2]
REGISTRATION = pathlib.Path(__file__).with_name("semantic_model_registration_zh.md")
GOLD = {"STRICT_NORMALIZED_GOLD", "SUPPORTED_GOLD_ALIAS_NON_EM"}
LABEL = "SUPPORTED_GOLD_TO_ABSTAIN_OR_DISTINCT_COUNTERFACTUAL_ENDPOINT"


def read_csv(path: pathlib.Path) -> list[dict[str, str]]:
    with path.open(newline="") as handle:
        return list(csv.DictReader(handle))


def read_materials(path: pathlib.Path) -> dict[str, dict]:
    return {r["relation_id"]: r for r in (json.loads(line) for line in path.read_text().splitlines() if line.strip())}


def main(out: pathlib.Path) -> dict:
    sub = out / "semantic_model"
    sub.mkdir(parents=True, exist_ok=True)
    registration_copy = sub / "method_registration_zh.md"
    if registration_copy.exists() and registration_copy.read_bytes() != REGISTRATION.read_bytes():
        raise ValueError("Pre-registered semantic label document changed")
    if not registration_copy.exists():
        shutil.copy2(REGISTRATION, registration_copy)
    # Snapshot the atomic Reader CSV once; the background controller may append
    # a completed request while this offline model is being prepared.
    original_path = out / "cross_query_reader_results.csv"
    original_bytes = original_path.read_bytes()
    with io.StringIO(original_bytes.decode("utf-8")) as handle:
        original = list(csv.DictReader(handle))
    alias_source, alias_target = out / "answer_alias_audit.jsonl", sub / "answer_alias_audit.jsonl"
    if alias_target.exists() and alias_target.read_bytes() != alias_source.read_bytes():
        raise ValueError("Frozen Gold-only alias lexicon changed")
    if not alias_target.exists():
        shutil.copy2(alias_source, alias_target)
    strict_snapshot = sub / "strict_reader_snapshot.csv"
    strict_snapshot.write_bytes(original_bytes)
    derived_path = sub / "cross_query_reader_results.csv"
    derived_path.write_bytes(original_bytes)
    semantic_answer_metrics.main(sub)
    semantic = {(r["relation_id"], r["qid"], r["condition"]): r
                for r in read_csv(sub / "semantic_answer_metrics.csv")}
    materials = read_materials(out / "unified_relation_materials.jsonl")
    dependencies = {(r["relation_id"], r["qid"]): r
                    for r in read_csv(out / "relation_dependency_audit.csv")}
    if len(original) != 156 or len(semantic) != 156 or len(dependencies) != 52:
        raise ValueError("Expected frozen 52 QA by three conditions")
    derived = []
    label_rows = []
    for row in original:
        key = row["relation_id"], row["qid"], row["condition"]
        item = semantic[key]
        if row["status"] != item["reader_status"] or row["answer"] != item["answer"]:
            raise ValueError(f"Semantic annotation does not match Reader row: {key}")
        material = materials[row["relation_id"]]
        dep = dependencies[row["relation_id"], row["qid"]]
        status = item["gold_equivalence_status"]
        derived_row = dict(row)
        semantic_status = status
        if row["status"] == "COMPLETED":
            if status in GOLD:
                derived_row["em"] = "1"
            elif status == "ABSTENTION":
                derived_row["em"] = "0"
            elif (row["condition"] == "C2" and material.get("competing_object") and
                  norm(row["answer"]) == norm(material["competing_object"])):
                derived_row["em"] = "0"
                semantic_status = "DISTINCT_COUNTERFACTUAL_ENDPOINT_MATCH"
            else:
                derived_row["status"] = "SEMANTIC_UNCERTAIN"
                derived_row["em"] = ""
                derived_row["reason"] = "NO_AUDITED_GOLD_EQUIVALENCE_OR_NON_EQUIVALENCE"
                semantic_status = "SEMANTIC_UNCERTAIN_EXCLUDED"
        derived.append(derived_row)
        label_rows.append(dict(dataset=row["dataset"], relation_id=row["relation_id"],
                               qid=row["qid"], split_role=row["split_role"], condition=row["condition"],
                               relation_role=dep["shared_relation_role"], strict_reader_status=row["status"],
                               strict_em=row["em"], semantic_evidence_status=status,
                               derived_model_status=derived_row["status"], derived_model_em=derived_row["em"],
                               derived_label_basis=semantic_status,
                               interpretation="SECONDARY_PRE_REGISTERED_GOLD_ALIAS_SUPPORTED_ANALYSIS"))
    for name in ("verified_relation_groups.csv", "relation_dependency_audit.csv"):
        source, target = out / name, sub / name
        if target.exists() and target.read_bytes() != source.read_bytes():
            raise ValueError(f"Frozen semantic model input changed: {name}")
        if not target.exists():
            shutil.copy2(source, target)
    with derived_path.open("w", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=list(original[0]))
        writer.writeheader()
        writer.writerows(derived)
    with (sub / "semantic_label_manifest.csv").open("w", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=list(label_rows[0]))
        writer.writeheader()
        writer.writerows(label_rows)
    model_controlled.main(sub)
    config_path = sub / "model_config.json"
    config = json.loads(config_path.read_text())
    config["label"] = LABEL
    config["label_registration_sha256"] = hashlib.sha256(REGISTRATION.read_bytes()).hexdigest()
    config["strict_em_primary_outputs_untouched"] = True
    config["uncertain_semantic_answers_excluded"] = True
    config_path.write_text(json.dumps(config, ensure_ascii=False, indent=2) + "\n")
    model_path = sub / "model_status.json"
    model = json.loads(model_path.read_text())
    model["secondary_analysis"] = True
    model["label"] = LABEL
    model["strict_em_primary_outputs_untouched"] = True
    model["registration_sha256"] = config["label_registration_sha256"]
    model_path.write_text(json.dumps(model, ensure_ascii=False, indent=2) + "\n")
    counts = collections.Counter(r["derived_label_basis"] for r in label_rows)
    summary = dict(status=model["status"], label=LABEL, derived_condition_statuses=dict(counts),
                   eligible_paired_qa=model["paired_controlled_qa"],
                   eligible_development_qa=model["eligible_development_qa"],
                   eligible_validation_qa=model["eligible_validation_qa"],
                   strict_em_primary_outputs_untouched=True,
                   strict_reader_snapshot_sha256=hashlib.sha256(original_bytes).hexdigest(),
                   label_registration_sha256=config["label_registration_sha256"])
    (sub / "semantic_model_summary.json").write_text(json.dumps(summary, ensure_ascii=False, indent=2) + "\n")
    print(json.dumps(summary, ensure_ascii=False))
    return summary


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("out", type=pathlib.Path)
    main(parser.parse_args().out.resolve())
