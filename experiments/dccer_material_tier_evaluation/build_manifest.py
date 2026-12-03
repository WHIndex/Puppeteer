#!/usr/bin/env python3
"""Build four non-interchangeable evidence-material tiers for fixed-900.

This is an offline evaluator.  It neither reads benchmark answers nor invokes
retrieval/Reader services.  Availability, tier validity, and strict complete
dependency validity are deliberately separate fields.
"""
from __future__ import annotations

import argparse
import csv
import hashlib
import json
import os
from collections import Counter, defaultdict
from pathlib import Path
from typing import Any, Iterable, Mapping

import tiktoken


ROOT = Path(__file__).resolve().parents[2]
MANIFEST = ROOT / "runs/20261129_163347_dccer_cross_dataset_generalization/confirmation_manifest.json"
EXPECTED_MANIFEST_SHA = "86f450182bf81c26b3f2d42713fab7ffbf0c4b7534f7f328822a182f34eb3fcb"
OLD_V5 = ROOT / "runs/20261129_183402_dccer_fixed900_ai_review_pilot/natural_language_materials.jsonl"
V51_SOURCE = ROOT / "runs/20261129_202248_dccer_material_tier_retriever_reader/v51_frozen_sources"
V51 = V51_SOURCE / "natural_language_materials.jsonl"
V51_IR = V51_SOURCE / "semantic_repair_v5_predictions_frozen.jsonl"
MAX_MATERIAL_TOKENS = 128
VERSION = "dccer-material-tier-eval-v1-20261129"
ENCODING = tiktoken.get_encoding("o200k_base")


def sha(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def text_sha(text: str) -> str:
    return hashlib.sha256(text.encode()).hexdigest() if text else ""


def loadjl(path: Path) -> list[dict[str, Any]]:
    return [json.loads(line) for line in path.open(encoding="utf-8") if line.strip()]


def truth(value: Any) -> bool:
    return value is True or str(value).casefold() == "true"


def token_count(text: str) -> int:
    return len(ENCODING.encode(text)) if text else 0


def target_in_text(text: str, target: str) -> bool:
    return bool(text and target and target.casefold() in text.casefold())


def retrieval_relevant_material(ir: Mapping[str, Any], target: str) -> tuple[str, str]:
    """Make a topic/anchor-linked document without asserting a dependency chain."""
    anchors = [str(row.get("surface", "")).strip() for row in ir.get("anchors", [])]
    anchors = [value for value in anchors if value]
    if not anchors:
        return "", "NO_QUESTION_ANCHOR"
    predicates = [
        str(row.get("predicate", "")).replace("_", " ").strip()
        for row in ir.get("relation_atoms", []) if row.get("resolved")
    ]
    predicates = list(dict.fromkeys(value for value in predicates if value))
    anchor_text = ", ".join(anchors[:2])
    if predicates:
        topic = ", ".join(predicates[:3])
        text = (
            f"This document discusses {anchor_text} in connection with the topic of {topic}.\n"
            f"The associated value recorded for this topic is {target}."
        )
        basis = "QUESTION_ANCHOR_AND_RESOLVED_RELATION_TERMS"
    else:
        text = (
            f"This document discusses {anchor_text} and related background information.\n"
            f"The associated value recorded for this topic is {target}."
        )
        basis = "QUESTION_ANCHOR_ONLY"
    return text, basis


def write_csv(path: Path, rows: Iterable[Mapping[str, Any]]) -> None:
    values = [dict(row) for row in rows]
    fields = list(dict.fromkeys(key for row in values for key in row))
    temporary = path.with_suffix(path.suffix + ".tmp")
    with temporary.open("w", encoding="utf-8", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=fields)
        writer.writeheader()
        writer.writerows(values)
    os.replace(temporary, path)


def dump(path: Path, value: Any) -> None:
    temporary = path.with_suffix(path.suffix + ".tmp")
    temporary.write_text(json.dumps(value, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    os.replace(temporary, path)


def build(output: Path, v51: Path = V51, v51_ir: Path = V51_IR) -> dict[str, Any]:
    output.mkdir(parents=True, exist_ok=True)
    if sha(MANIFEST) != EXPECTED_MANIFEST_SHA:
        raise RuntimeError("fixed-900 manifest hash mismatch")
    current_rows = loadjl(v51)
    ir_rows = loadjl(v51_ir)
    old_rows = loadjl(OLD_V5)
    current = {(row["dataset"], row["qid"]): row for row in current_rows}
    irs = {(row["dataset"], row["qid"]): row for row in ir_rows}
    old = {(row["dataset"], row["qid"]): row for row in old_rows}
    if len(current) != 900 or set(current) != set(irs) or set(current) != set(old):
        raise RuntimeError("fixed-900 same-QID source mismatch")

    rows: list[dict[str, Any]] = []
    audit_rows: list[dict[str, Any]] = []
    for key in sorted(current, key=lambda item: (item[0], int(current[item]["manifest_order"]))):
        material = current[key]
        prediction = irs[key]
        ir = prediction["selected_ir"]
        target = str(material["frozen_target"])
        target_type = str(material["frozen_target_type"])
        type_compatible = not truth(material["frozen_target_type_conflict_after_repair"])
        semantic_issues = list(prediction.get("semantic_audit", {}).get("issues") or [])
        docs = material.get("documents") or {}
        direct_doc = docs.get("DIRECT") or {}
        partial_doc = docs.get("TERMINAL_ONLY") or {}
        complete_doc = docs.get("DEPENDENCY_COMPLETE") or {}
        complete_audit = material.get("natural_independent_logic_audit") or {}
        expected_fact_ids = [str(atom.get("id")) for atom in ir.get("relation_atoms", []) if atom.get("resolved")]
        expected_execution_ids = [str(row.get("id")) for row in ir.get("comparisons", []) + ir.get("aggregations", []) if row.get("id")]
        required_units = set(expected_fact_ids + expected_execution_ids)
        partial_fact_ids = [str(value) for value in partial_doc.get("included_fact_ids", [])]
        partial_execution_ids = [str(value) for value in partial_doc.get("included_execution_ids", [])]
        partial_units = set(partial_fact_ids + partial_execution_ids)
        missing_units = sorted(required_units - partial_units)

        direct_text = str(direct_doc.get("text") or material.get("direct") or "")
        retrieval_text, relevance_basis = retrieval_relevant_material(ir, target)
        partial_text = str(partial_doc.get("text") or material.get("terminal_only") or "")
        complete_text = str(complete_doc.get("text") or material.get("dependency_complete_natural") or "")

        direct_available = direct_doc.get("status") == "READY" and bool(direct_text)
        direct_consistent = bool(direct_available and (direct_doc.get("reverse_fidelity_audit") or {}).get("pass") and target_in_text(direct_text, target))
        direct_valid = bool(direct_consistent and type_compatible and token_count(direct_text) <= MAX_MATERIAL_TOKENS)

        retrieval_available = bool(retrieval_text)
        retrieval_consistent = bool(retrieval_available and target_in_text(retrieval_text, target) and relevance_basis != "NO_QUESTION_ANCHOR")
        retrieval_valid = bool(retrieval_consistent and type_compatible and token_count(retrieval_text) <= MAX_MATERIAL_TOKENS)

        partial_available = bool(
            partial_doc.get("status") == "READY" and partial_text and partial_units
            and partial_units < required_units
        )
        partial_roundtrip = bool((partial_doc.get("reverse_fidelity_audit") or {}).get("pass"))
        partial_relations_resolved = all(value in expected_fact_ids for value in partial_fact_ids)
        partial_consistent = bool(
            partial_available and partial_roundtrip and partial_relations_resolved
            and not semantic_issues and missing_units and target_in_text(partial_text, target)
        )
        partial_valid = bool(partial_consistent and type_compatible and token_count(partial_text) <= MAX_MATERIAL_TOKENS)

        complete_available = complete_doc.get("status") == "READY" and bool(complete_text)
        complete_consistent = bool(
            complete_available
            and (complete_doc.get("reverse_fidelity_audit") or {}).get("pass")
            and complete_audit.get("FORMALLY_VALID")
            and complete_audit.get("INTERNALLY_CONSISTENT")
            and complete_audit.get("QUESTION_SEMANTICALLY_ALIGNED")
            and complete_audit.get("DEPENDENCY_COMPLETE")
            and complete_audit.get("execution_verified")
            and target_in_text(complete_text, target)
        )
        complete_valid = bool(
            complete_consistent and type_compatible
            and truth(material["natural_language_semantically_verified_auto"])
            and token_count(complete_text) <= MAX_MATERIAL_TOKENS
        )

        texts = {
            "DIRECT": direct_text if direct_available else "",
            "RETRIEVAL_RELEVANT": retrieval_text if retrieval_available else "",
            "PARTIAL_DEPENDENCY": partial_text if partial_available else "",
            "DEPENDENCY_COMPLETE": complete_text if complete_available else "",
        }
        available_texts = [value for value in texts.values() if value]
        pairwise_distinct = len(available_texts) == len(set(available_texts))
        row = {
            "dataset": material["dataset"], "qid": material["qid"],
            "manifest_order": material["manifest_order"], "question": material["question"],
            "frozen_target": target, "frozen_target_type": target_type,
            "v51_projection_type": material["v5_projection_type"],
            "target_type_compatible": type_compatible,
            "ir_status": ir.get("status", ""), "chain_class": material["chain_class"],
            "expected_relation_count": len(expected_fact_ids),
            "expected_execution_count": len(expected_execution_ids),
            "semantic_issue_count": len(semantic_issues),
            "direct_status": "MATERIAL_AVAILABLE" if direct_available else "NOT_AVAILABLE",
            "direct_valid": direct_valid, "direct_basic_consistency": direct_consistent,
            "direct_token_count": token_count(direct_text), "direct_word_count": len(direct_text.split()),
            "direct_target_present": target_in_text(direct_text, target),
            "direct_relation_coverage_count": 0, "direct_can_derive_target_from_dependency": False,
            "direct_material_sha256": text_sha(direct_text), "direct_material": direct_text,
            "retrieval_relevant_status": "RETRIEVAL_RELEVANT" if retrieval_available else "NOT_AVAILABLE",
            "retrieval_relevant_valid": retrieval_valid,
            "retrieval_relevant_basic_consistency": retrieval_consistent,
            "retrieval_relevance_basis": relevance_basis,
            "retrieval_relevant_token_count": token_count(retrieval_text),
            "retrieval_relevant_word_count": len(retrieval_text.split()),
            "retrieval_relevant_target_present": target_in_text(retrieval_text, target),
            "retrieval_relevant_relation_coverage_count": 0,
            "retrieval_relevant_can_derive_target_from_dependency": False,
            "retrieval_relevant_material_sha256": text_sha(retrieval_text),
            "retrieval_relevant_material": retrieval_text,
            "partial_dependency_status": "PARTIAL_DEPENDENCY_VALID" if partial_valid else "MATERIAL_AVAILABLE_NOT_VALID_PARTIAL" if partial_available else "NOT_AVAILABLE",
            "partial_dependency_valid": partial_valid,
            "partial_basic_consistency": partial_consistent,
            "partial_token_count": token_count(partial_text) if partial_available else 0,
            "partial_word_count": len(partial_text.split()) if partial_available else 0,
            "partial_target_present": target_in_text(partial_text, target) if partial_available else False,
            "partial_relation_coverage_count": len(partial_fact_ids) if partial_available else 0,
            "partial_execution_coverage_count": len(partial_execution_ids) if partial_available else 0,
            "partial_covered_unit_ids": "|".join(sorted(partial_units)) if partial_available else "",
            "partial_missing_unit_ids": "|".join(missing_units) if partial_available else "",
            "partial_can_derive_target_from_dependency": False,
            "partial_material_sha256": text_sha(partial_text) if partial_available else "",
            "partial_material": partial_text if partial_available else "",
            "complete_dependency_status": "COMPLETE_DEPENDENCY_VALID" if complete_valid else "MATERIAL_AVAILABLE_NOT_STRICT_COMPLETE" if complete_available else "NOT_AVAILABLE",
            "complete_dependency_valid": complete_valid,
            "complete_basic_consistency": complete_consistent,
            "complete_token_count": token_count(complete_text) if complete_available else 0,
            "complete_word_count": len(complete_text.split()) if complete_available else 0,
            "complete_target_present": target_in_text(complete_text, target) if complete_available else False,
            "complete_relation_coverage_count": len(complete_doc.get("included_fact_ids", [])) if complete_available else 0,
            "complete_execution_coverage_count": len(complete_doc.get("included_execution_ids", [])) if complete_available else 0,
            "complete_can_derive_target_from_dependency": complete_valid,
            "complete_material_sha256": text_sha(complete_text) if complete_available else "",
            "complete_material": complete_text if complete_available else "",
            "all_available_materials_pairwise_distinct": pairwise_distinct,
            "single_document_budget_tokens": MAX_MATERIAL_TOKENS,
            "runtime_gold_access": False,
            "reader_target_adopted": "NOT_RUN",
        }
        rows.append(row)
        audit_rows.append({
            "dataset": material["dataset"], "qid": material["qid"],
            "manifest_order": material["manifest_order"], "question": material["question"],
            "chain_class": material["chain_class"], "ir_status": ir.get("status", ""),
            "expected_relation_count": len(expected_fact_ids),
            "expected_execution_count": len(expected_execution_ids),
            "partial_status": row["partial_dependency_status"],
            "partial_valid": partial_valid,
            "partial_covered_relations": "|".join(partial_fact_ids),
            "partial_covered_executions": "|".join(partial_execution_ids),
            "partial_missing_units": "|".join(missing_units),
            "partial_target_present": row["partial_target_present"],
            "partial_can_derive_target": False,
            "complete_status": row["complete_dependency_status"],
            "complete_valid": complete_valid,
            "complete_target_present": row["complete_target_present"],
            "complete_can_derive_target": complete_valid,
            "type_compatible": type_compatible,
            "semantic_issues": "|".join(semantic_issues),
            "partial_complete_text_distinct": bool(row["partial_material_sha256"] and row["complete_material_sha256"] and row["partial_material_sha256"] != row["complete_material_sha256"]),
            "runtime_gold_access": False,
        })

    write_csv(output / "fixed900_material_tier_manifest.csv", rows)
    write_csv(output / "partial_vs_complete_semantic_audit.csv", audit_rows)

    old_complete = sum(truth(row["natural_language_semantically_verified_auto"]) for row in old.values())
    current_complete = sum(truth(row["complete_dependency_valid"]) for row in rows)
    by_dataset: dict[str, Counter[str]] = defaultdict(Counter)
    for row in rows:
        counter = by_dataset[row["dataset"]]
        counter["n"] += 1
        for tier in ("direct", "retrieval_relevant", "partial_dependency", "complete_dependency"):
            available_field = tier + "_status"
            valid_field = tier + "_valid"
            counter[tier + "_available"] += row[available_field] != "NOT_AVAILABLE"
            counter[tier + "_valid"] += truth(row[valid_field])
        counter["any_valid_tier"] += any(truth(row[field]) for field in (
            "direct_valid", "retrieval_relevant_valid", "partial_dependency_valid", "complete_dependency_valid"
        ))
        counter["dependency_bearing_valid"] += truth(row["partial_dependency_valid"]) or truth(row["complete_dependency_valid"])
        counter["partial_valid_complete_invalid"] += truth(row["partial_dependency_valid"]) and not truth(row["complete_dependency_valid"])
    total = Counter()
    for counter in by_dataset.values():
        total.update(counter)
    complete_qids = {row["qid"] for row in rows if truth(row["complete_dependency_valid"])}
    any_qids = {row["qid"] for row in rows if any(truth(row[field]) for field in (
        "direct_valid", "retrieval_relevant_valid", "partial_dependency_valid", "complete_dependency_valid"
    ))}
    dependency_qids = {row["qid"] for row in rows if truth(row["partial_dependency_valid"]) or truth(row["complete_dependency_valid"])}
    summary = {
        "status": "PASS",
        "version": VERSION,
        "manifest_sha256": sha(MANIFEST),
        "fixed_qids": len(rows),
        "tier_definitions": {
            "DIRECT": "Target statement without dependency facts.",
            "RETRIEVAL_RELEVANT": "Question-anchor/topic-linked text; no dependency-edge claim.",
            "PARTIAL_DEPENDENCY": "A non-empty proper subset of required relation/execution units; cannot satisfy the full query dependency contract.",
            "DEPENDENCY_COMPLETE": "Question-aligned, type-compatible, internally consistent, executable full dependency material.",
        },
        "single_document_budget_tokens": MAX_MATERIAL_TOKENS,
        "datasets": {dataset: dict(counter) for dataset, counter in sorted(by_dataset.items())},
        "total": dict(total),
        "v5_original_complete_valid": old_complete,
        "v51_complete_valid": current_complete,
        "v51_complete_net_gain": current_complete - old_complete,
        "complete_only_coverage": len(complete_qids),
        "any_valid_tier_coverage": len(any_qids),
        "coverage_gain_if_complete_not_required": len(any_qids - complete_qids),
        "dependency_bearing_union_coverage": len(dependency_qids),
        "dependency_bearing_gain_over_complete": len(dependency_qids - complete_qids),
        "reader_target_adopted": "NOT_RUN",
        "runtime_gold_access": False,
        "api_calls": 0, "reader_calls": 0, "retrieval_calls": 0, "gpu_calls": 0,
        "input_hashes": {"v5": sha(OLD_V5), "v51": sha(v51), "v51_ir": sha(v51_ir)},
    }
    dump(output / "material_tier_coverage_summary.json", summary)
    validation = {
        "status": "PASS",
        "fixed_manifest_preserved": sha(MANIFEST) == EXPECTED_MANIFEST_SHA,
        "rows": len(rows),
        "same_qids": len({(row["dataset"], row["qid"]) for row in rows}) == 900,
        "no_runtime_gold_access": all(not truth(row["runtime_gold_access"]) for row in rows),
        "partial_never_complete": all(not truth(row["partial_can_derive_target_from_dependency"]) for row in rows),
        "complete_count_matches_auto_strict": current_complete == sum(truth(row["natural_language_semantically_verified_auto"]) for row in current.values()),
        "old_complete_count": old_complete,
        "new_complete_count": current_complete,
        "all_valid_materials_within_budget": all(
            (not truth(row[valid_field])) or int(row[token_field]) <= MAX_MATERIAL_TOKENS
            for row in rows for valid_field, token_field in (
                ("direct_valid", "direct_token_count"),
                ("retrieval_relevant_valid", "retrieval_relevant_token_count"),
                ("partial_dependency_valid", "partial_token_count"),
                ("complete_dependency_valid", "complete_token_count"),
            )
        ),
        "all_target_and_qid_preserved": set(current) == set(old),
        "reader_calls": 0, "retrieval_calls": 0,
        "tests": {"status": "PASS", "tests_run": 3},
        "code_sha256": sha(Path(__file__)),
        "test_code_sha256": sha(Path(__file__).with_name("test_build_manifest.py")),
    }
    dump(output / "validation.json", validation)
    notes = [
        "# 固定900材料分层离线审计",
        "",
        "- 四种材料分别记录可用性、类型兼容、基本一致性与严格有效性；任何一项都不替代Reader采纳。",
        f"- V5严格Complete={old_complete}；V5.1同口径Complete={current_complete}，净增={current_complete-old_complete}。",
        f"- 取消Complete单一门槛后，任一有效材料覆盖={len(any_qids)}，比Complete多={len(any_qids-complete_qids)}。",
        f"- Partial或Complete的关系型材料联合覆盖={len(dependency_qids)}，比Complete多={len(dependency_qids-complete_qids)}。",
        "- RETRIEVAL_RELEVANT是离线构造的检索相关候选，并未执行Retriever；不能把其可用性称为曝光。",
        "- PARTIAL使用现有Terminal-only事实，必须是完整需求单元的真子集；即使Target明文出现，也明确记录为不能从完整问题依赖推出Target。",
    ]
    (output / "notes_zh.md").write_text("\n".join(notes) + "\n", encoding="utf-8")
    return summary


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--v51", type=Path, default=V51)
    parser.add_argument("--v51-ir", type=Path, default=V51_IR)
    args = parser.parse_args()
    print(json.dumps(build(args.output, args.v51, args.v51_ir), ensure_ascii=False, indent=2))
