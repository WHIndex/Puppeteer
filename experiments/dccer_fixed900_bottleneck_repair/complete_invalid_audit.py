#!/usr/bin/env python3
"""Audit the 147 V1-COMPLETE/V2.1-invalid cases without changing predictions.

Candidate inspection is question-only.  Dataset labels are read only after
candidate features are frozen and are emitted under explicitly post-hoc names.
"""
from __future__ import annotations

import argparse
import csv
from dataclasses import asdict
import hashlib
import json
import re
from collections import Counter, defaultdict
from pathlib import Path
from typing import Any

from experiments.dccer_cross_dataset_generalization.unified_query_parser import (
    detect_operation,
    infer_answer_type,
    parse_question as parse_v1,
)
from experiments.dccer_fixed900_target_generalization.semantic_evaluator_v2 import (
    norm,
    runtime_material_validity,
)
from experiments.dccer_fixed900_target_generalization.target_generator_v2 import generate
from experiments.dccer_fixed900_target_generalization.unified_query_parser_v2 import parse_question_v2


ROOT = Path(__file__).resolve().parents[2]
SOURCE = ROOT / "runs/20261129_170350_dccer_fixed900_target_generalization"
MANIFEST = ROOT / "runs/20261129_163347_dccer_cross_dataset_generalization/confirmation_manifest.json"
EXPECTED_SHA = "86f450182bf81c26b3f2d42713fab7ffbf0c4b7534f7f328822a182f34eb3fcb"
DEFAULT_OUT = ROOT / "runs/20261129_173000_dccer_fixed900_bottleneck_repair"


def sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def read_csv(path: Path) -> list[dict[str, str]]:
    with path.open(encoding="utf-8", newline="") as handle:
        return list(csv.DictReader(handle))


def write_csv(path: Path, rows: list[dict[str, Any]]) -> None:
    fields = list(dict.fromkeys(key for row in rows for key in row))
    with path.open("w", encoding="utf-8", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=fields, extrasaction="ignore")
        writer.writeheader(); writer.writerows(rows)


def b(value: Any) -> bool:
    return value is True or str(value) == "True"


def question_answer_type(question: str) -> tuple[str, str]:
    """Independent, question-only slot check with missing DATE/CAUSE cases fixed."""
    q = re.sub(r"\s+", " ", question.casefold()).strip()
    if re.match(r"^(?:are|were|is|was|do|does|did|have|has|can|could)\b", q):
        return "BOOLEAN", "AUXILIARY_QUESTION"
    if re.match(r"^how many\b", q): return "NUMBER", "HOW_MANY"
    if re.match(r"^how long\b", q): return "NUMBER", "HOW_LONG"
    if re.match(r"^why\b", q) or "cause of death" in q: return "CAUSE", "CAUSE_PHRASE"
    if (re.match(r"^(?:when|what year|which year|what date|which date)\b", q)
            or re.search(r"\bdate of (?:birth|death)\b|\bbirthday\b|\bfounding\b", q)):
        return "DATE", "DATE_PHRASE"
    if (re.match(r"^where\b", q)
            or re.search(r"\b(?:birthplace|place of birth|place of death)\b", q)):
        return "LOCATION", "LOCATION_PHRASE"
    if re.search(r"\b(?:what|which|in what|in which) (?:country|nationality)\b", q):
        return "COUNTRY", "COUNTRY_PHRASE"
    if re.search(r"\b(?:which|what)(?: is)?(?: the)? award\b", q):
        return "AWARD", "AWARD_PHRASE"
    if re.match(r"^(?:who|whom|whose)\b", q) or q.endswith(" was whom?"):
        return "PERSON", "PERSON_INTERROGATIVE"
    match = re.search(r"\bwhich (film|movie|book|novel|album|song|series|game|work|documentary)\b", q)
    if match: return "WORK", "WORK_INTERROGATIVE"
    inferred, reason = infer_answer_type(question)
    return inferred, "V1_FALLBACK:" + reason


def compatible(predicted: str, expected: str) -> bool:
    p, e = predicted.upper(), expected.upper()
    if p == e: return True
    classes = [
        {"ENTITY", "PERSON", "ORGANIZATION", "WORK", "AWARD", "OCCUPATION", "POSITION"},
        {"LOCATION", "COUNTRY", "PLACE", "NATIONALITY"},
        {"DATE", "YEAR"},
        {"NUMBER", "COUNT", "INTEGER"},
    ]
    return any(p in values and e in values and "ENTITY" not in {p, e} for values in classes)


def anchor_rows(question: str, ir) -> list[dict[str, Any]]:
    q = question.casefold()
    output = []
    for anchor in ir.anchors:
        start = q.find(anchor.surface.casefold())
        output.append({
            "id": anchor.id, "surface": anchor.surface, "type": anchor.entity_type,
            "source": anchor.source, "span_start": start,
            "span_end": start + len(anchor.surface) if start >= 0 else -1,
            "exact_question_span": start >= 0,
        })
    return output


def atom_rows(question: str, ir) -> list[dict[str, Any]]:
    q = norm(question)
    output = []
    for atom in ir.relation_atoms:
        trigger = norm(atom.lexical_trigger)
        start = q.find(trigger) if trigger else -1
        output.append({
            "id": atom.id, "subject": atom.subject, "predicate": atom.predicate,
            "object": atom.object, "direction": atom.direction,
            "trigger": atom.lexical_trigger, "trigger_start_normalized": start,
            "trigger_visible": start >= 0, "resolved": atom.resolved,
        })
    return output


def qonly_candidate(question: str, ir) -> dict[str, Any]:
    package = generate(ir, "AUDIT_QUESTION_ONLY").to_dict()
    runtime = runtime_material_validity(question, ir.to_dict(), package)
    expected_operation = detect_operation(question)
    expected_type, expected_type_reason = question_answer_type(question)
    projected = ir.projection.answer_type if ir.projection else ""
    anchors = anchor_rows(question, ir)
    operation_ok = ir.operation == expected_operation
    slot_ok = compatible(projected, expected_type)
    anchor_ok = bool(anchors) and all(row["exact_question_span"] for row in anchors)
    valid = bool(operation_ok and slot_ok and anchor_ok and runtime["runtime_material_contract_valid"])
    score = sum((
        ir.status.value == "COMPLETE", operation_ok, slot_ok, anchor_ok,
        runtime["relation_semantics_question_grounded"],
        runtime["variable_binding_internal_valid"],
        runtime["branch_contract_internal_valid"],
        runtime["answer_projection_internal_valid"],
        runtime["material_self_logic_valid"],
    ))
    return {
        "valid": valid, "score": score, "expected_operation": expected_operation.value,
        "operation_ok": operation_ok, "expected_answer_type": expected_type,
        "expected_answer_type_reason": expected_type_reason, "answer_slot_ok": slot_ok,
        "anchor_span_ok": anchor_ok, "runtime": runtime, "package": package,
    }


def first_failure(row: dict[str, str]) -> str:
    ordered = [
        ("operation_correct", "OPERATION_PARSE_ERROR"),
        ("answer_slot_correct", "ANSWER_SLOT_TYPE_ERROR"),
        ("relation_semantics_valid", "RELATION_SEMANTICS_UNKNOWN_OR_DIRECTION"),
        ("variable_binding_valid", "VARIABLE_BINDING_ERROR"),
        ("branch_structure_valid", "BRANCH_DAG_ERROR"),
        ("answer_projection_valid", "ANSWER_PROJECTION_ERROR"),
        ("material_self_logic_valid", "MATERIAL_OPERATOR_LOGIC_ERROR"),
    ]
    return next((reason for key, reason in ordered if not b(row[key])), "UNCLASSIFIED")


def repair_evidence(stage: str, v2: dict[str, Any], posthoc_v2_valid: bool) -> str:
    if v2["valid"] and posthoc_v2_valid:
        return "EXISTING_V2_QUESTION_ONLY_AND_POSTHOC_CONFIRMED"
    if stage == "ANSWER_SLOT_TYPE_ERROR" and v2["expected_answer_type_reason"].split(":", 1)[0] != "V1_FALLBACK":
        return "EXPLICIT_QUESTION_SLOT_MODULE_CANDIDATE"
    if stage == "OPERATION_PARSE_ERROR" and v2["operation_ok"]:
        return "EXPLICIT_QUESTION_OPERATION_MODULE_CANDIDATE"
    if stage == "RELATION_SEMANTICS_UNKNOWN_OR_DIRECTION" and v2["runtime"]["relation_semantics_question_grounded"]:
        return "QUESTION_GROUNDED_V2_RELATION_CANDIDATE"
    if stage == "MATERIAL_OPERATOR_LOGIC_ERROR":
        return "GENERATOR_OPERATOR_MODULE_CANDIDATE"
    return "NO_EXISTING_GOLD_BLIND_FIX"


def audit() -> list[dict[str, Any]]:
    if sha256(MANIFEST) != EXPECTED_SHA:
        raise RuntimeError("frozen manifest hash mismatch")
    manifest = json.loads(MANIFEST.read_text(encoding="utf-8"))
    manifest_order = {
        (dataset, str(item["qid"])): order
        for dataset, block in manifest["datasets"].items()
        for order, item in enumerate(block["items"])
    }
    failure_rows = read_csv(SOURCE / "failure_root_causes_900.csv")
    questions = {(r["dataset"], r["qid"]): r["question"] for r in failure_rows}
    results: dict[tuple[str, str], dict[str, dict[str, str]]] = defaultdict(dict)
    for row in read_csv(SOURCE / "synthetic_target_results.csv"):
        results[(row["dataset"], row["qid"])][row["version"]] = row

    output = []
    for key in sorted(results, key=lambda value: (list(manifest["datasets"]).index(value[0]), manifest_order[value])):
        versions = results[key]
        v1row, v21row, v2row = versions["V1"], versions["V2.1_CONSERVATIVE"], versions["V2_EXPANSIVE"]
        if not (b(v1row["schema_complete"]) and not b(v21row["material_semantic_valid"])):
            continue
        question = questions[key]
        v1ir, v2ir = parse_v1(question), parse_question_v2(question)
        v1q, v2q = qonly_candidate(question, v1ir), qonly_candidate(question, v2ir)
        stage = first_failure(v21row)
        evidence = repair_evidence(stage, v2q, b(v2row["material_semantic_valid"]))
        selected = "V2_EXPANSIVE" if v2q["valid"] and v2q["score"] > v1q["score"] else "V1" if v1q["valid"] else "UNSUPPORTED"
        output.append({
            "dataset": key[0], "qid": key[1], "manifest_order": manifest_order[key],
            "question": question, "native_type": v21row["native_type"],
            "actual_hops_posthoc": v21row["actual_hops"],
            "v1_status": "COMPLETE", "v21_material_semantic_valid_posthoc": False,
            "v21_first_actual_failure": stage,
            "v21_operation": v21row["operation"],
            "v21_anchor_audit_json": json.dumps(anchor_rows(question, v1ir), ensure_ascii=False),
            "v21_answer_slot": v1ir.projection.answer_type if v1ir.projection else "",
            "question_only_expected_answer_type": v1q["expected_answer_type"],
            "question_only_answer_type_trigger": v1q["expected_answer_type_reason"],
            "v21_relation_atoms_json": json.dumps(atom_rows(question, v1ir), ensure_ascii=False),
            "v21_dependency_edges_json": json.dumps([asdict(x) for x in v1ir.dependency_edges], ensure_ascii=False),
            "v21_hop_count": v1ir.hop_count,
            "v21_branch_count": 2 if v1ir.comparisons else 1 if v1ir.anchors else 0,
            "v21_target": v21row["target"], "v21_target_type": v21row["target_type"],
            "v21_material_ready": v21row["material_ready"],
            "v21_material_logic_valid": v21row["material_self_logic_valid"],
            "v21_material_first_failure": v21row["first_failure"],
            "can_independently_synthesize_current_ir": v1q["valid"],
            "v2_question_only_candidate_valid": v2q["valid"],
            "v2_question_only_score": v2q["score"],
            "v2_question_only_relation_grounded": v2q["runtime"]["relation_semantics_question_grounded"],
            "v2_question_only_slot_valid": v2q["answer_slot_ok"],
            "v2_posthoc_material_valid": b(v2row["material_semantic_valid"]),
            "question_only_selector_result": selected,
            "repair_evidence_level": evidence,
            "theoretical_first_module": stage,
            "v1_to_v2_posthoc_change": "IMPROVED" if b(v2row["material_semantic_valid"]) else "UNCHANGED_INVALID",
            "gold_distinct_posthoc_if_v2_valid": b(v2row["gold_distinct_valid"]),
            "runtime_gold_used_for_candidate_selection": False,
        })
    counts = Counter(row["dataset"] for row in output)
    if counts != Counter({"2WikiMultiHopQA": 49, "HotpotQA": 22, "MuSiQue": 76}):
        raise RuntimeError(f"147-case invariant failed: {counts}")
    return output


def report(rows: list[dict[str, Any]]) -> str:
    lines = ["# V1 COMPLETE但V2.1不合法的147题审计", "",
             "本文件是固定900题的只读瓶颈审计。Question-only候选检查不访问Gold；带`posthoc`的字段只用于冻结候选后的误差统计。", ""]
    for dataset in ("2WikiMultiHopQA", "HotpotQA", "MuSiQue"):
        group = [r for r in rows if r["dataset"] == dataset]
        stages = Counter(r["v21_first_actual_failure"] for r in group)
        evidence = Counter(r["repair_evidence_level"] for r in group)
        lines += [f"## {dataset}", "", f"- N={len(group)}；首因={dict(stages)}。",
                  f"- 现有V2可在Question-only选择且事后确认修复={sum(r['repair_evidence_level']=='EXISTING_V2_QUESTION_ONLY_AND_POSTHOC_CONFIRMED' for r in group)}。",
                  f"- 修复证据等级={dict(evidence)}。", ""]
        for stage, _ in stages.most_common():
            sample = next(r for r in group if r["v21_first_actual_failure"] == stage)
            lines.append(f"- `{stage}`示例 `{sample['qid']}`：{sample['question']}")
        lines.append("")
    lines += ["## 解释", "",
              "`theoretical_first_module`是互斥首因，可用于估计单模块上限但不等于已修复。只有`EXISTING_V2_QUESTION_ONLY_AND_POSTHOC_CONFIRMED`属于现有候选已证明的修复；其余只表示具有显式Question触发的工程候选或当前无可用Gold-blind修复。", "",
              "本审计没有人工语义复核；所有自动判定仍需独立人工检查，尤其是Bridge自由关系、MuSiQue 3/4-hop与2Wiki Bridge Comparison。"]
    return "\n".join(lines) + "\n"


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--output", type=Path, default=DEFAULT_OUT)
    args = parser.parse_args(); args.output.mkdir(parents=True, exist_ok=True)
    rows = audit()
    write_csv(args.output / "complete_invalid_147.csv", rows)
    summary = {
        "status": "PASS", "manifest_sha256": sha256(MANIFEST), "rows": len(rows),
        "benchmark": "FIXED_900_REPEATED_DEVELOPMENT_BENCHMARK",
        "datasets": {
            dataset: {
                "n": len(group := [r for r in rows if r["dataset"] == dataset]),
                "first_failure": dict(Counter(r["v21_first_actual_failure"] for r in group)),
                "repair_evidence": dict(Counter(r["repair_evidence_level"] for r in group)),
                "existing_v2_confirmed_repair": sum(r["repair_evidence_level"] == "EXISTING_V2_QUESTION_ONLY_AND_POSTHOC_CONFIRMED" for r in group),
                "question_only_selector_v2": sum(r["question_only_selector_result"] == "V2_EXPANSIVE" for r in group),
                "question_only_selector_unsupported": sum(r["question_only_selector_result"] == "UNSUPPORTED" for r in group),
            }
            for dataset in ("2WikiMultiHopQA", "HotpotQA", "MuSiQue")
        },
        "runtime_gold_used_for_candidate_selection": False,
        "api_calls": 0, "gpu_calls": 0, "reader_calls": 0,
    }
    (args.output / "complete_invalid_summary.json").write_text(json.dumps(summary, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    (args.output / "complete_invalid_examples.md").write_text(report(rows), encoding="utf-8")
    print(json.dumps(summary, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
