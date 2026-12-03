from __future__ import annotations

import copy
import re
from typing import Any, Mapping

from experiments.dccer_v6.ir import ir_from_dict
from experiments.dccer_v6_2.ir import PREDICATE_TYPES, question_ir_issues, structural_issues
from experiments.dccer_v7_1.reference_resolver import norm

VERSION = "dccer-question-title-span-parser-repair-v1-20261201"


def _title_spans(question: str, documents: list[Mapping[str, Any]]) -> list[dict[str, Any]]:
    q = norm(question)
    found: list[dict[str, Any]] = []
    for document in documents:
        title = str(document.get("title") or "").strip()
        key = norm(title)
        if len(key) < 3:
            continue
        match = re.search(r"(?<![a-z0-9])" + re.escape(key).replace(r"\ ", r"\s+") + r"(?![a-z0-9])", q)
        if match:
            found.append({"title": title, "normalized": key, "start": match.start(), "end": match.end()})
    unique: dict[str, dict[str, Any]] = {}
    for item in sorted(found, key=lambda x: (x["start"], -(x["end"] - x["start"]))):
        unique.setdefault(item["normalized"], item)
    return list(unique.values())


def _choose_anchors(ir: dict[str, Any], spans: list[dict[str, Any]]) -> tuple[list[str], str]:
    anchors = ir.get("anchors") or []
    if not anchors or not spans:
        return [str(a.get("surface") or "") for a in anchors], "NO_TITLE_SPAN_CANDIDATE"
    chosen: list[dict[str, Any] | None] = []
    for anchor in anchors:
        current = norm(anchor.get("surface"))
        related = [s for s in spans if s["normalized"] in current or current in s["normalized"]]
        chosen.append(max(related, key=lambda x: len(x["normalized"])) if related else None)
    if len(anchors) == 1 and chosen[0] is None:
        chosen = [max(spans, key=lambda x: len(x["normalized"]))]
    if len(anchors) == 2 and (any(x is None for x in chosen) or chosen[0]["normalized"] == chosen[1]["normalized"]):
        ordered = sorted(spans, key=lambda x: (x["start"], -(x["end"] - x["start"])))
        nonoverlap: list[dict[str, Any]] = []
        for item in ordered:
            if not any(item["start"] < old["end"] and old["start"] < item["end"] for old in nonoverlap):
                nonoverlap.append(item)
        chosen = nonoverlap[:2]
    if len(chosen) != len(anchors) or any(x is None for x in chosen):
        return [str(a.get("surface") or "") for a in anchors], "TITLE_SPAN_CARDINALITY_MISMATCH"
    return [str(x["title"]) for x in chosen], "UNIQUE_OBSERVABLE_TITLE_SPAN"


def _repair_award_chain(ir: dict[str, Any]) -> bool:
    q = str(ir.get("question") or "")
    if not re.search(r"^which\s+award\b.*\b(?:got|received|won)\??$", q, re.I):
        return False
    atoms = ir.get("relation_atoms") or []
    if not atoms:
        return False
    terminal_subject = str(atoms[-1]["object"])
    terminal_id = "v_repair_award"
    atom_id = "r_repair_award"
    if any(a.get("predicate") == "award_received" for a in atoms):
        return False
    atoms.append({
        "id": atom_id, "subject": terminal_subject, "predicate": "award_received",
        "object": terminal_id, "direction": "FORWARD", "lexical_trigger": "award",
        "source": "QUESTION_SEMANTIC_REPAIR", "confidence": .98, "resolved": True,
    })
    ir.setdefault("variables", []).append({
        "id": terminal_id, "value_type": "AWARD", "role": "ANSWER", "nullable": False, "confidence": .98,
    })
    for variable in ir["variables"]:
        if variable["id"] == terminal_subject:
            variable["role"] = "INTERMEDIATE"
    ir.setdefault("dependency_edges", []).append({"source": terminal_subject, "target": terminal_id, "kind": "RELATION", "via": atom_id})
    ir["projection"] = {"variable": terminal_id, "answer_type": "AWARD", "cardinality": "ONE"}
    ir["hop_count"] = len(atoms); ir["atom_count"] = len(atoms)
    return True


def _repair_director_country_comparison(ir: dict[str, Any]) -> bool:
    q = str(ir.get("question") or "")
    if ir.get("operation") != "BOOLEAN_EQUALITY" or len(ir.get("anchors") or []) != 2:
        return False
    if not re.search(r"\bdirectors?\s+of\s+(?:both\s+)?films?\b|\bdirector\s+of\s+film\b", q, re.I):
        return False
    if not re.search(r"\b(?:same\s+(?:country|nationality)|both\s+from\s+the\s+same\s+country)\b", q, re.I):
        return False
    atoms, variables, edges = [], [], []
    inputs = []
    for branch in (0, 1):
        person, country = f"v_b{branch}_0", f"v_b{branch}_1"
        a0, a1 = f"r_b{branch}_0", f"r_b{branch}_1"
        atoms += [
            {"id": a0, "subject": f"a{branch}", "predicate": "director", "object": person, "direction": "FORWARD", "lexical_trigger": "director", "source": "QUESTION_SEMANTIC_REPAIR", "confidence": .98, "resolved": True},
            {"id": a1, "subject": person, "predicate": "country", "object": country, "direction": "FORWARD", "lexical_trigger": "nationality", "source": "QUESTION_SEMANTIC_REPAIR", "confidence": .98, "resolved": True},
        ]
        variables += [
            {"id": person, "value_type": "PERSON", "role": "INTERMEDIATE", "nullable": False, "confidence": .98},
            {"id": country, "value_type": "COUNTRY", "role": "COMPARISON_OPERAND", "nullable": False, "confidence": .98},
        ]
        edges += [
            {"source": f"a{branch}", "target": person, "kind": "RELATION", "via": a0},
            {"source": person, "target": country, "kind": "RELATION", "via": a1},
        ]
        inputs.append(country)
    variables.append({"id": "v_result", "value_type": "BOOLEAN", "role": "ANSWER", "nullable": False, "confidence": .98})
    edges += [{"source": x, "target": "v_result", "kind": "COMPARISON", "via": "cmp0"} for x in inputs]
    ir["relation_atoms"] = atoms; ir["variables"] = variables; ir["dependency_edges"] = edges
    ir["comparisons"] = [{"id": "cmp0", "inputs": inputs, "operator": "EQUAL", "output": "v_result", "value_type": "COUNTRY", "attribute": "country", "confidence": .98}]
    ir["projection"] = {"variable": "v_result", "answer_type": "BOOLEAN", "cardinality": "ONE"}
    ir["hop_count"] = 2; ir["atom_count"] = 4
    return True


def _force_consistent_types(ir: dict[str, Any]) -> list[str]:
    wanted: dict[str, set[str]] = {}
    for atom in ir.get("relation_atoms") or []:
        domain, range_type = PREDICATE_TYPES.get(str(atom.get("predicate")), ("ENTITY", "ENTITY"))
        if domain != "ENTITY": wanted.setdefault(str(atom.get("subject")), set()).add(domain)
        if range_type != "ENTITY": wanted.setdefault(str(atom.get("object")), set()).add(range_type)
    conflicts = [f"TYPE_CONSTRAINT_CONFLICT:{key}:{','.join(sorted(values))}" for key, values in wanted.items() if len(values) > 1]
    for group, id_key, type_key in ((ir.get("anchors") or [], "id", "entity_type"), (ir.get("variables") or [], "id", "value_type")):
        for item in group:
            values = wanted.get(str(item.get(id_key)), set())
            if len(values) == 1:
                item[type_key] = next(iter(values))
    return conflicts


def repair_ir(source_ir: Mapping[str, Any], documents: list[Mapping[str, Any]]) -> tuple[dict[str, Any], dict[str, Any]]:
    original = copy.deepcopy(dict(source_ir)); repaired = copy.deepcopy(original)
    spans = _title_spans(str(repaired.get("question") or ""), documents)
    selected, basis = _choose_anchors(repaired, spans)
    changed_anchors = []
    for anchor, surface in zip(repaired.get("anchors") or [], selected):
        if norm(anchor.get("surface")) != norm(surface):
            changed_anchors.append({"id": anchor.get("id"), "old": anchor.get("surface"), "new": surface})
            anchor["surface"] = surface; anchor["source"] = "QUESTION_OBSERVABLE_TITLE_SPAN_REPAIR"; anchor["confidence"] = .995
    award = _repair_award_chain(repaired)
    director_country = _repair_director_country_comparison(repaired)
    type_conflicts = _force_consistent_types(repaired)
    repaired["status"] = "COMPLETE"; repaired["unsupported_reasons"] = []
    repaired["ir_version"] = VERSION
    repaired.setdefault("parser_trace", []).extend([f"parser_repair={VERSION}", f"anchor_basis={basis}"])
    try:
        typed = ir_from_dict(repaired)
        issues = list(dict.fromkeys([*type_conflicts, *structural_issues(typed), *question_ir_issues(typed)]))
    except Exception as exc:
        issues = [f"IR_RECONSTRUCTION_ERROR:{type(exc).__name__}:{exc}"]
    if issues:
        repaired["status"] = "PARTIAL"; repaired["unsupported_reasons"] = issues
    return repaired, {
        "parser_version": VERSION, "title_spans": spans, "anchor_basis": basis,
        "changed_anchors": changed_anchors, "award_chain_repaired": award,
        "director_country_comparison_repaired": director_country,
        "issues": issues, "runtime_gold_access": False, "qid_access": False,
    }

