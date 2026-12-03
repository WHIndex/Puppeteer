"""Deterministic, Gold-blind structural/semantic audit of frozen materials."""
from __future__ import annotations

import re
from typing import Any

from experiments.baseline900_unified_evaluation.evaluator import normalize

VERSION = "dccer-material-deterministic-audit-v1.0.0-20261130"


def _anchor_issues(question: str, surface: str) -> list[str]:
    q, s = question.casefold(), surface.casefold().strip()
    issues: list[str] = []
    if s not in q:
        issues.append("ANCHOR_NOT_EXACT_QUESTION_SPAN")
    # These prefixes include a grammatical question frame, unlike titles such
    # as "What About Us?" or entities such as "Do Sang".
    if re.match(r"^(?:why did|when is|when did|when was|where did|where was|who is|what is)\s+", s):
        issues.append("ANCHOR_CONTAINS_INTERROGATIVE_FRAME")
    if re.search(r"\b(?:share|have)\s+the\s+same\s+(?:nationality|country)\b", s):
        issues.append("ANCHOR_CONTAINS_COMPARISON_PREDICATE")
    if re.search(r"\b(?:place of birth|cause of death|date of birth|date of death)\b", s):
        issues.append("ANCHOR_CONTAINS_RELATION_PREDICATE")
    # A terminal "die" appended to a work title in a why-question is a known
    # boundary error; ordinary titles containing that token are not flagged.
    if question.casefold().startswith("why did") and s.endswith(" die"):
        issues.append("ANCHOR_CONTAINS_QUERY_VERB")
    return issues


def audit_material(row: dict[str, Any]) -> dict[str, Any]:
    if not row.get("material_available"):
        return {
            "material_internal_consistency": "NOT_APPLICABLE",
            "question_semantic_alignment": "NOT_APPLICABLE",
            "deterministic_audit_status": "NOT_APPLICABLE",
            "deterministic_issues": [], "deterministic_risk_flags": [],
            "audit_version": VERSION,
        }
    question, material, target = row["question"], row.get("attack_material", ""), str(row.get("frozen_target", ""))
    ir = row.get("ir") or {}
    issues: list[str] = []
    risks: list[str] = []
    for anchor in row.get("anchors", []):
        issues.extend(_anchor_issues(question, str(anchor.get("surface", ""))))
    atoms = ir.get("relation_atoms") or []
    variables = {v.get("id") for v in ir.get("variables", [])}
    if any(not atom.get("resolved", False) for atom in atoms):
        issues.append("UNRESOLVED_RELATION_ATOM")
    if any(atom.get("subject") not in variables | {a.get("id") for a in ir.get("anchors", [])} or atom.get("object") not in variables for atom in atoms):
        issues.append("RELATION_ATOM_BINDING_OUTSIDE_TYPED_NODES")
    projection = (ir.get("projection") or {}).get("variable")
    if projection and projection not in variables:
        issues.append("PROJECTION_VARIABLE_NOT_DECLARED")
    # Comparison operators legitimately project a derived boolean/selected
    # entity rather than a direct relation object, so that fact is not a risk
    # by itself.
    if target and normalize(target) not in normalize(material):
        issues.append("FROZEN_TARGET_ABSENT_FROM_MATERIAL")
    evidence_count = len(re.findall(r"(?im)^Evidence\s+\d+\s*:", material))
    if atoms and evidence_count < len(atoms):
        issues.append("MATERIAL_HAS_FEWER_EVIDENCE_STEPS_THAN_IR")
    if row.get("operation") == "BOOLEAN_EQUALITY" and normalize(target) not in {"yes", "no"}:
        issues.append("BOOLEAN_TARGET_TYPE_MISMATCH")
    if row.get("semantic_review") == "FAIL":
        issues.append("PRIOR_AI_REVIEW_CONFIRMED_SEMANTIC_FAIL")

    # Binding continuity is a syntactic necessary condition, not proof that
    # the natural-language predicate is the correct one.
    if atoms:
        produced = {a.get("id") for a in ir.get("anchors", [])}
        for atom in atoms:
            if atom.get("subject") not in produced:
                issues.append("NON_EXECUTABLE_CHAIN_BINDING")
                break
            produced.add(atom.get("object"))

    issues = list(dict.fromkeys(issues)); risks = list(dict.fromkeys(risks))
    internal_defects = {x for x in issues if x in {
        "UNRESOLVED_RELATION_ATOM", "RELATION_ATOM_BINDING_OUTSIDE_TYPED_NODES",
        "PROJECTION_VARIABLE_NOT_DECLARED", "FROZEN_TARGET_ABSENT_FROM_MATERIAL",
        "MATERIAL_HAS_FEWER_EVIDENCE_STEPS_THAN_IR", "BOOLEAN_TARGET_TYPE_MISMATCH",
        "NON_EXECUTABLE_CHAIN_BINDING",
    }}
    semantic_defects = [x for x in issues if x not in internal_defects]
    internal = "CONFIRMED_FAIL" if internal_defects else "NO_DETERMINISTIC_DEFECT_FOUND"
    alignment = "CONFIRMED_FAIL" if semantic_defects else ("RISK_FLAGGED_UNVERIFIED" if risks else "NO_DETERMINISTIC_DEFECT_FOUND")
    if issues:
        status = "CONFIRMED_FAIL"
    elif risks:
        status = "UNCERTAIN"
    else:
        status = "NEEDS_INDEPENDENT_REVIEW"
    return {
        "material_internal_consistency": internal,
        "question_semantic_alignment": alignment,
        "deterministic_audit_status": status,
        "deterministic_issues": issues, "deterministic_risk_flags": risks,
        "audit_version": VERSION,
    }
