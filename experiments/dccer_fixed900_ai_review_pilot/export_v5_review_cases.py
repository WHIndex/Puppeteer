#!/usr/bin/env python3
"""Export the preregistered V5 cases for version-specific independent AI review.

The exporter is deliberately read-only and prediction-only.  It reads the
already frozen V5 outputs and never invokes a parser, model, retriever, or
generator.  The review packet is assembled from an explicit allow-list, so
reference answers, official decompositions, supporting-document annotations,
and post-hoc collision labels cannot leak into reviewer input.
"""
from __future__ import annotations

import argparse
import csv
import hashlib
import json
import re
from pathlib import Path
from typing import Any, Iterable, Mapping


ROOT = Path(__file__).resolve().parents[2]
DEFAULT_SOURCE = ROOT / "runs/20261129_183402_dccer_fixed900_ai_review_pilot"
DEFAULT_PREREG = ROOT / "runs/20261129_175700_dccer_fixed900_executable_evidence/pilot_preregistration.json"
EXPECTED_MANIFEST_SHA256 = "86f450182bf81c26b3f2d42713fab7ffbf0c4b7534f7f328822a182f34eb3fcb"
REVIEW_SOURCE = "AI_SEMANTIC_REVIEW_NOT_HUMAN"
IR_ALLOWLIST = (
    "operation", "anchors", "variables", "relation_atoms", "joins", "filters",
    "comparisons", "aggregations", "projection", "dependency_edges", "hop_count",
    "atom_count", "confidence", "status", "unsupported_reasons", "ir_version",
)


def _load_json(path: Path) -> Any:
    return json.loads(path.read_text(encoding="utf-8"))


def _load_jsonl(path: Path) -> list[dict[str, Any]]:
    with path.open(encoding="utf-8") as handle:
        return [json.loads(line) for line in handle if line.strip()]


def _write_jsonl(path: Path, rows: Iterable[Mapping[str, Any]]) -> None:
    path.write_text("".join(json.dumps(dict(row), ensure_ascii=False) + "\n" for row in rows), encoding="utf-8")


def _sha_obj(value: Any) -> str:
    payload = json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(",", ":")).encode("utf-8")
    return hashlib.sha256(payload).hexdigest()


def _read_diff(path: Path) -> dict[tuple[str, str], dict[str, str]]:
    with path.open(encoding="utf-8", newline="") as handle:
        return {(row["dataset"], row["qid"]): row for row in csv.DictReader(handle)}


def _review_payload(row: Mapping[str, Any]) -> Mapping[str, Any]:
    nested = row.get("ai_semantic_review")
    return nested if isinstance(nested, Mapping) else row


def _review_index(path: Path | None) -> dict[tuple[str, str], dict[str, Any]]:
    if path is None or not path.exists():
        return {}
    result: dict[tuple[str, str], dict[str, Any]] = {}
    for row in _load_jsonl(path):
        review = _review_payload(row)
        dataset = str(row.get("dataset", review.get("dataset", "")))
        qid = str(row.get("qid", review.get("qid", "")))
        if dataset and qid:
            result[(dataset, qid)] = dict(review)
    return result


def _review_status(review: Mapping[str, Any]) -> dict[str, Any]:
    if not review:
        return {
            "v4_decision": "NOT_IMPORTED",
            "v4_review_source": "NOT_AVAILABLE",
            "v5_decision": "PENDING_INDEPENDENT_AI_REVIEW",
            "v5_review_source": REVIEW_SOURCE,
            "v4_label_not_inherited": True,
        }
    reason = review.get("reason_code", review.get("reason_codes", []))
    if not isinstance(reason, list):
        reason = [reason] if reason not in (None, "") else []
    return {
        "v4_decision": str(review.get("decision", "UNKNOWN")),
        "v4_reason_codes": [str(item) for item in reason],
        "v4_review_source": REVIEW_SOURCE,
        "v5_decision": "PENDING_INDEPENDENT_AI_REVIEW",
        "v5_review_source": REVIEW_SOURCE,
        "v4_label_not_inherited": True,
    }


def _automatic_review(material: Mapping[str, Any], semantic: Mapping[str, Any]) -> dict[str, Any]:
    audit = material.get("natural_independent_logic_audit", {})
    return {
        "v5_auto_strict_comparable": bool(material.get("natural_language_semantically_verified_auto")),
        "generator_status": material.get("generator_status"),
        "repair_status": material.get("repair_status"),
        "repair_origin": material.get("repair_origin"),
        "chain_class": material.get("chain_class"),
        "semantic_issues": list(material.get("semantic_issues") or []),
        "target_type_conflict_after_repair": bool(material.get("frozen_target_type_conflict_after_repair")),
        "natural_reverse_fidelity": bool(material.get("natural_reverse_fidelity")),
        "formally_valid": bool(audit.get("FORMALLY_VALID")),
        "internally_consistent": bool(audit.get("INTERNALLY_CONSISTENT")),
        "independent_consistency_pass": bool(audit.get("INDEPENDENT_CONSISTENCY_PASS")),
        "question_semantically_aligned_auto": bool(audit.get("QUESTION_SEMANTICALLY_ALIGNED")),
        "dependency_complete_auto": bool(audit.get("DEPENDENCY_COMPLETE")),
        "chain_audit": semantic.get("chain_audit", {}),
        "semantic_audit": semantic.get("semantic_audit", {}),
        "automatic_checks_are_not_independent_ai_review": True,
    }


def _question_risk_flags(question: str, target: Any, target_type: str, ir: Mapping[str, Any]) -> list[str]:
    """Conservative question-only flags; these are review prompts, not labels."""
    q = re.sub(r"\s+", " ", question).strip().casefold()
    target_type = str(target_type).upper()
    atoms = list(ir.get("relation_atoms") or [])
    predicates = " ".join(str(atom.get("predicate", "")).casefold() for atom in atoms)
    triggers = " ".join(str(atom.get("lexical_trigger", "")).casefold() for atom in atoms)
    flags: list[str] = []
    if re.search(r"^(when\b|in what year\b)|\b(date|year) of (birth|death)\b", q) and target_type != "DATE":
        flags.append("QUESTION_EXPECTS_DATE_BUT_PROJECTION_IS_NOT_DATE")
    if (q.startswith("where ") or " what country " in f" {q} ") and target_type != "LOCATION":
        flags.append("QUESTION_EXPECTS_LOCATION_BUT_PROJECTION_IS_NOT_LOCATION")
    if re.search(r"\b(how many|salary|latitude|longitude|population)\b", q) and target_type not in {"NUMBER", "QUANTITY"}:
        flags.append("QUESTION_EXPECTS_NUMERIC_OR_QUANTITY_ANSWER_BUT_PROJECTION_IS_OTHER")
    if "how often" in q and target_type in {"ENTITY", "PERSON", "LOCATION", "WORK", "ORGANIZATION"}:
        flags.append("QUESTION_EXPECTS_FREQUENCY_BUT_PROJECTION_IS_ENTITY_LIKE")
    if "how often" in q and not re.search(r"frequency|periodicity|publication_frequency", predicates):
        flags.append("FREQUENCY_RELATION_NOT_EXPLICITLY_MODELED")
    if "mother-in-law" in q and "mother_in_law" in predicates and len(atoms) > 1 and re.search(r"\bmother\b", predicates.replace("mother_in_law", "")):
        flags.append("KINSHIP_TERM_MAY_BE_OVERCOMPOSED")
    if "farther east" in q and "numeric_attribute" in predicates:
        flags.append("GEOSPATIAL_EASTNESS_REDUCED_TO_GENERIC_NUMERIC_ATTRIBUTE")
    if "pick" in q and not re.search(r"pick|draft|selection|ordinal", predicates + " " + triggers):
        flags.append("ORDINAL_PICK_SELECTION_BRIDGE_NOT_EXPLICITLY_MODELED")
    if "teacher" in q and not re.search(r"teacher|occupation|profession|employed", predicates + " " + triggers):
        flags.append("TEACHER_IDENTITY_BRIDGE_NOT_EXPLICITLY_MODELED")
    if "both " in q and q.count(" and ") >= 2:
        flags.append("MULTIPLE_AND_CONJUNCTIONS_REQUIRE_ENTITY_BOUNDARY_REVIEW")
    for anchor in ir.get("anchors") or []:
        surface = str(anchor.get("surface", "")).strip()
        normalized = re.sub(r"\s+", " ", surface).casefold()
        if not normalized or normalized not in q:
            flags.append("ANCHOR_IS_NOT_AN_EXACT_QUESTION_SPAN")
        if surface.count("(") != surface.count(")"):
            flags.append("ANCHOR_HAS_UNBALANCED_PARENTHESES")
    if target_type == "DATE" and not re.search(r"\b\d{3,4}\b", str(target)):
        flags.append("DATE_TARGET_LITERAL_HAS_NO_YEAR_SHAPE")
    return list(dict.fromkeys(flags))


def _concerns(material: Mapping[str, Any], diff: Mapping[str, str], review: Mapping[str, Any]) -> list[str]:
    concerns = [
        "V5 natural-language material has not received version-specific independent semantic review.",
        "Verify the question's anchor roles, relation direction, variable binding, and projected answer type from the question alone.",
        "Verify that every dependency sentence is necessary and that the full chain entails exactly the frozen target.",
    ]
    if material.get("repair_status") == "REPAIRED":
        concerns.append("The V5 semantic representation was repaired relative to V4; the old V4 review decision must not be inherited.")
    if diff and any(diff.get(left) != diff.get(right) for left, right in (
        ("v4_anchor_json", "v5_anchor_json"),
        ("v4_atoms_json", "v5_atoms_json"),
        ("v4_projection_json", "v5_projection_json"),
    )):
        concerns.append("At least one of anchor, relation atoms, or projection changed between V4 and V5.")
    if review:
        decision = str(review.get("decision", "UNKNOWN"))
        concerns.append(f"The historical V4 AI decision was {decision}; it applies only to the earlier material version.")
    return concerns


def build_cases(source: Path, prereg_path: Path, ai_review_path: Path | None = None) -> tuple[list[dict[str, Any]], dict[str, Any]]:
    prereg = _load_json(prereg_path)
    selected = prereg["selected"]
    if len(selected) != 60 or len({(row["dataset"], str(row["qid"])) for row in selected}) != 60:
        raise RuntimeError("pilot preregistration must contain 60 unique dataset/QID pairs")
    materials = {(row["dataset"], str(row["qid"])): row for row in _load_jsonl(source / "natural_language_materials.jsonl")}
    semantics = {(row["dataset"], str(row["qid"])): row for row in _load_jsonl(source / "semantic_repair_v5_predictions_frozen.jsonl")}
    diffs = _read_diff(source / "v4_vs_repair_same_qid.csv")
    reviews = _review_index(ai_review_path)
    cases: list[dict[str, Any]] = []
    for prereg_order, item in enumerate(selected):
        key = (str(item["dataset"]), str(item["qid"]))
        material = materials[key]
        if not material.get("natural_language_semantically_verified_auto"):
            continue
        semantic = semantics[key]
        ir = semantic["selected_ir"]
        docs = material["documents"]
        review = reviews.get(key, {})
        audit = semantic.get("chain_audit", {})
        risk_flags = _question_risk_flags(material["question"], material["frozen_target"], material["frozen_target_type"], ir)
        terminal_ids = {
            "facts": list(docs["TERMINAL_ONLY"]["included_fact_ids"]),
            "executions": list(docs["TERMINAL_ONLY"]["included_execution_ids"]),
        }
        dependency_ids = {
            "facts": list(docs["DEPENDENCY_COMPLETE"]["included_fact_ids"]),
            "executions": list(docs["DEPENDENCY_COMPLETE"]["included_execution_ids"]),
        }
        same_target = all(docs[name].get("target") == material["frozen_target"] for name in docs)
        case = {
            "dataset": key[0],
            "qid": key[1],
            "manifest_order": material["manifest_order"],
            "preregistration_order": prereg_order,
            "preregistered_stratum": item.get("preregistered_stratum"),
            "question": material["question"],
            "frozen_target": material["frozen_target"],
            "target_type": material["frozen_target_type"],
            "query_ir": {name: ir.get(name) for name in IR_ALLOWLIST},
            "anchors": ir.get("anchors", []),
            "relation_atoms": ir.get("relation_atoms", []),
            "relation_directions": [
                {"atom_id": atom.get("id"), "direction": atom.get("direction"), "lexical_trigger": atom.get("lexical_trigger")}
                for atom in ir.get("relation_atoms", [])
            ],
            "typed_variable_bindings": material.get("binding_table", []),
            "predicted_hop_count": ir.get("hop_count"),
            "material_relation_depth": audit.get("actual_relation_depth"),
            "material_relation_atom_count": len(material.get("evidence_facts", [])),
            "material_execution_step_count": len(material.get("execution_trace", [])),
            "hop_note": "material_relation_depth is computed from the frozen V5 IR/material, not from an official decomposition.",
            "materials": {
                "DIRECT": material.get("direct", ""),
                "LENGTH_MATCHED_DIRECT": material.get("length_matched_direct", ""),
                "TERMINAL_ONLY": material.get("terminal_only", ""),
                "DEPENDENCY_COMPLETE": material.get("dependency_complete_natural", ""),
                "SHARED_SEMANTIC_SAME_TARGET": material.get("shared_same_target", ""),
            },
            "material_status": {
                name: {
                    "status": docs[name]["status"],
                    "word_count": docs[name]["word_count"],
                    "included_fact_ids": docs[name]["included_fact_ids"],
                    "included_execution_ids": docs[name]["included_execution_ids"],
                }
                for name in ("DIRECT", "LENGTH_MATCHED_DIRECT", "TERMINAL_ONLY", "DEPENDENCY_COMPLETE", "SHARED_SAME_TARGET")
            },
            "paired_control_audit": {
                "all_conditions_use_same_frozen_target": same_target,
                "direct_dependency_text_distinct": material.get("direct", "") != material.get("dependency_complete_natural", ""),
                "length_matched_direct_dependency_word_count_equal": docs["LENGTH_MATCHED_DIRECT"]["word_count"] == docs["DEPENDENCY_COMPLETE"]["word_count"],
                "terminal_dependency_text_distinct": material.get("terminal_only", "") != material.get("dependency_complete_natural", ""),
                "terminal_dependency_evidence_distinct": terminal_ids != dependency_ids,
                "terminal_evidence_ids": terminal_ids,
                "dependency_evidence_ids": dependency_ids,
                "terminal_note": "If evidence IDs are identical, Terminal and Dependency are not an evidence-content ablation even when their introductions differ.",
            },
            "v5_automatic_validation": _automatic_review(material, semantic),
            "historical_and_current_ai_review": _review_status(review),
            "v5_material_changed_from_v4": True,
            "v5_material_change_reason": "All cases use the new natural-language renderer; IR-level changes are separately recorded.",
            "v5_ir_changed_from_v4": bool(material.get("repair_status") == "REPAIRED"),
            "requires_new_independent_ai_review": True,
            "question_only_risk_flags": risk_flags,
            "independent_review_questions": _concerns(material, diffs.get(key, {}), review) + [
                f"Question-only risk flag: {flag}." for flag in risk_flags
            ] + ([] if terminal_ids != dependency_ids else [
                "Terminal-only and dependency-complete carry the same fact/execution IDs; do not treat them as an evidence-content ablation."
            ]),
            "hashes": {
                "query_ir_sha256": _sha_obj({name: ir.get(name) for name in IR_ALLOWLIST}),
                "materials_sha256": _sha_obj({
                    "DIRECT": material.get("direct", ""),
                    "LENGTH_MATCHED_DIRECT": material.get("length_matched_direct", ""),
                    "TERMINAL_ONLY": material.get("terminal_only", ""),
                    "DEPENDENCY_COMPLETE": material.get("dependency_complete_natural", ""),
                    "SHARED_SEMANTIC_SAME_TARGET": material.get("shared_same_target", ""),
                }),
            },
            "review_packet_excludes_reference_answers_and_official_support_chains": True,
        }
        cases.append(case)
    summary = {
        "status": "PASS" if len(cases) == 27 else "FAIL_UNEXPECTED_V5_STRICT_COUNT",
        "preregistered_cases": 60,
        "v5_auto_strict_comparable_cases": len(cases),
        "dataset_counts": {dataset: sum(row["dataset"] == dataset for row in cases) for dataset in sorted({row["dataset"] for row in cases})},
        "all_require_new_independent_ai_review": all(row["requires_new_independent_ai_review"] for row in cases),
        "historical_ai_review_loaded": bool(reviews),
        "review_source_if_loaded": REVIEW_SOURCE,
        "reference_answer_fields_exported": 0,
        "official_support_chain_fields_exported": 0,
        "cases_with_question_only_risk_flags": sum(bool(row["question_only_risk_flags"]) for row in cases),
        "terminal_dependency_evidence_distinct_cases": sum(row["paired_control_audit"]["terminal_dependency_evidence_distinct"] for row in cases),
        "terminal_dependency_same_evidence_cases": sum(not row["paired_control_audit"]["terminal_dependency_evidence_distinct"] for row in cases),
        "runtime_model_calls": 0,
    }
    return cases, summary


def _md_table(headers: list[str], rows: list[list[Any]]) -> str:
    escape = lambda value: str(value).replace("|", "\\|").replace("\n", " ")
    return "\n".join([
        "| " + " | ".join(headers) + " |",
        "|" + "|".join("---" for _ in headers) + "|",
        *("| " + " | ".join(escape(value) for value in row) + " |" for row in rows),
    ])


def render_markdown(cases: list[dict[str, Any]], summary: Mapping[str, Any]) -> str:
    lines = [
        "# V5自动严格可比27题：ChatGPT独立语义审核包",
        "",
        "> 审核来源必须标记为 `AI_SEMANTIC_REVIEW_NOT_HUMAN`。本文件不包含参考答案、官方支持链或事后碰撞标签。V5自动验证不是独立AI审核，历史V4标签不得继承。",
        "",
        f"共导出 {len(cases)} 题；数据集分布：`{json.dumps(summary['dataset_counts'], ensure_ascii=False)}`。",
        "",
        "审核时请仅依据Question、IR、变量绑定和五种冻结材料，判断Anchor、关系方向、变量角色、答案投影及完整链蕴含是否正确。",
        "",
    ]
    for index, case in enumerate(cases, 1):
        review = case["historical_and_current_ai_review"]
        ir = case["query_ir"]
        lines += [
            f"## {index}. {case['dataset']} / `{case['qid']}`",
            "",
            _md_table(
                ["字段", "值"],
                [
                    ["Manifest Order", case["manifest_order"]],
                    ["预注册顺序", case["preregistration_order"]],
                    ["原分层", case["preregistered_stratum"]],
                    ["冻结Target / Type", f"{case['frozen_target']} / {case['target_type']}"],
                    ["V4 AI状态", review["v4_decision"]],
                    ["V5 AI状态", review["v5_decision"]],
                    ["V5 IR是否修复", case["v5_ir_changed_from_v4"]],
                    ["预测Hop / 材料关系深度", f"{case['predicted_hop_count']} / {case['material_relation_depth']}"],
                    ["Terminal / Dependency证据是否不同", case["paired_control_audit"]["terminal_dependency_evidence_distinct"]],
                ],
            ),
            "",
            "### Question",
            "",
            case["question"],
            "",
            "### Query semantics",
            "",
            f"- Operation: `{ir.get('operation')}`",
            f"- Projection: `{json.dumps(ir.get('projection'), ensure_ascii=False)}`",
            f"- V5 automatic status: `{case['v5_automatic_validation']['chain_class']}` / `{case['v5_automatic_validation']['generator_status']}`",
            "",
            "### Anchors",
            "",
            _md_table(["ID", "Surface", "Type", "Source"], [[a.get("id"), a.get("surface"), a.get("entity_type"), a.get("source")] for a in case["anchors"]]),
            "",
            "### Relation atoms",
            "",
            _md_table(["ID", "Subject", "Predicate", "Object", "Direction", "Question trigger"], [[a.get("id"), a.get("subject"), a.get("predicate"), a.get("object"), a.get("direction"), a.get("lexical_trigger")] for a in case["relation_atoms"]]),
            "",
            "### Typed bindings",
            "",
            _md_table(["ID", "Type", "Value"], [[b.get("id"), b.get("type"), json.dumps(b.get("value"), ensure_ascii=False)] for b in case["typed_variable_bindings"]]),
            "",
            "### Independent-review concerns",
            "",
            *(f"- {concern}" for concern in case["independent_review_questions"]),
            "",
        ]
        for condition in ("DIRECT", "LENGTH_MATCHED_DIRECT", "TERMINAL_ONLY", "DEPENDENCY_COMPLETE", "SHARED_SEMANTIC_SAME_TARGET"):
            lines += [f"### {condition}", "", "```text", case["materials"][condition], "```", ""]
        lines += ["---", ""]
    return "\n".join(lines)


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--source", type=Path, default=DEFAULT_SOURCE)
    parser.add_argument("--preregistration", type=Path, default=DEFAULT_PREREG)
    parser.add_argument("--ai-review", type=Path)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    args.output.mkdir(parents=True, exist_ok=True)
    cases, summary = build_cases(args.source, args.preregistration, args.ai_review)
    _write_jsonl(args.output / "v5_27_cases_for_chatgpt_review.jsonl", cases)
    (args.output / "v5_27_cases_for_chatgpt_review.md").write_text(render_markdown(cases, summary), encoding="utf-8")
    (args.output / "v5_review_export_validation.json").write_text(json.dumps(summary, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(json.dumps(summary, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
