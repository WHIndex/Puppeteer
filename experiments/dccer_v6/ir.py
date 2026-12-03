from __future__ import annotations

from dataclasses import replace
import re
from typing import Any, Mapping

from experiments.dccer_cross_dataset_generalization.unified_query_ir import (
    Aggregation, Anchor, Comparison, DependencyEdge, Filter, Join, Operation,
    Projection, QueryStatus, RelationAtom, TypedVariable, UnifiedQueryIR,
    validate_ir,
)

IR_VERSION = "dccer-v6-typed-ir-v1-20261130"

PREDICATE_TYPES: dict[str, tuple[str, str]] = {
    "director": ("WORK", "PERSON"), "composer": ("WORK", "PERSON"),
    "performer": ("WORK", "PERSON"), "author": ("WORK", "PERSON"),
    "portrayer": ("WORK", "PERSON"), "voice_actor": ("WORK", "PERSON"),
    "father": ("PERSON", "PERSON"), "mother": ("PERSON", "PERSON"),
    "spouse": ("PERSON", "PERSON"), "sibling": ("PERSON", "PERSON"), "stepchild": ("PERSON", "PERSON"),
    "date_of_birth": ("PERSON", "DATE"), "date_of_death": ("PERSON", "DATE"),
    "place_of_birth": ("PERSON", "LOCATION"), "place_of_death": ("PERSON", "LOCATION"),
    "cause_of_death": ("PERSON", "CAUSE"), "country": ("ENTITY", "COUNTRY"),
    "location": ("ENTITY", "LOCATION"), "publication_date": ("WORK", "DATE"),
    "population": ("LOCATION", "NUMBER"), "duration": ("ENTITY", "NUMBER"),
    "household_count": ("LOCATION", "NUMBER"), "founder": ("ORGANIZATION", "PERSON"),
    "headquarters_location": ("ORGANIZATION", "LOCATION"),
}


def ir_from_dict(data: Mapping[str, Any]) -> UnifiedQueryIR:
    """Strictly reconstruct an IR; unknown fields are intentionally ignored."""
    return UnifiedQueryIR(
        question=str(data["question"]), operation=Operation(str(data["operation"])),
        anchors=tuple(Anchor(**x) for x in data.get("anchors", [])),
        variables=tuple(TypedVariable(**x) for x in data.get("variables", [])),
        relation_atoms=tuple(RelationAtom(**x) for x in data.get("relation_atoms", [])),
        joins=tuple(Join(**{**x, "inputs": tuple(x.get("inputs", []))}) for x in data.get("joins", [])),
        filters=tuple(Filter(**x) for x in data.get("filters", [])),
        comparisons=tuple(Comparison(**{**x, "inputs": tuple(x.get("inputs", []))}) for x in data.get("comparisons", [])),
        aggregations=tuple(Aggregation(**{**x, "group_by": tuple(x.get("group_by", []))}) for x in data.get("aggregations", [])),
        projection=Projection(**data["projection"]) if data.get("projection") else None,
        dependency_edges=tuple(DependencyEdge(**x) for x in data.get("dependency_edges", [])),
        hop_count=int(data.get("hop_count", 0)), atom_count=int(data.get("atom_count", 0)),
        confidence=float(data.get("confidence", 0.0)), status=QueryStatus(str(data.get("status", "UNSUPPORTED"))),
        unsupported_reasons=tuple(data.get("unsupported_reasons", [])),
        parser_trace=tuple(data.get("parser_trace", [])), ir_version=str(data.get("ir_version", IR_VERSION)),
        runtime_gold_access=bool(data.get("runtime_gold_access", False)),
    )


def term_types(ir: UnifiedQueryIR) -> dict[str, str]:
    return {**{a.id: a.entity_type.upper() for a in ir.anchors},
            **{v.id: v.value_type.upper() for v in ir.variables}}


def predicate_grounded(question: str, atom: RelationAtom) -> bool:
    q = question.casefold().replace("’", "'")
    aliases = {
        "director": ("director", "directed"), "composer": ("composer", "composed", "music by"),
        "performer": ("performer", "singer", "performed"), "author": ("author", "writer", "written"),
        "date_of_birth": ("born", "birth"), "date_of_death": ("died", "death"),
        "place_of_birth": ("born", "birthplace", "place of birth"),
        "place_of_death": ("died", "place of death"), "cause_of_death": ("cause of death", "why"),
        "country": ("country", "nationality", "from"), "location": ("located", "location", "where"),
        "publication_date": ("released", "published", "came out"),
        "father": ("father",), "mother": ("mother",), "spouse": ("spouse", "wife", "husband"),
        "population": ("population",), "duration": ("longer", "duration", "how long"),
    }
    trigger = atom.lexical_trigger.casefold().strip()
    return bool((trigger and trigger in q) or any(x in q for x in aliases.get(atom.predicate, (atom.predicate.replace("_", " "),))))


def structural_issues(ir: UnifiedQueryIR) -> list[str]:
    issues = [x.code for x in validate_ir(ir) if x.fatal]
    types = term_types(ir)
    if ir.runtime_gold_access:
        issues.append("RUNTIME_GOLD_ACCESS")
    for atom in ir.relation_atoms:
        if atom.direction != "FORWARD":
            issues.append(f"UNSUPPORTED_DIRECTION:{atom.id}:{atom.direction}")
        if not atom.resolved or atom.predicate.startswith("unresolved"):
            issues.append(f"UNRESOLVED_ATOM:{atom.id}")
        domain, range_type = PREDICATE_TYPES.get(atom.predicate, ("ENTITY", "ENTITY"))
        subject_type, object_type = types.get(atom.subject, ""), types.get(atom.object, "")
        if domain != "ENTITY" and subject_type not in {domain, "ENTITY"}:
            issues.append(f"SUBJECT_TYPE:{atom.id}:{subject_type}!={domain}")
        if range_type != "ENTITY" and object_type not in {range_type, "ENTITY"}:
            issues.append(f"OBJECT_TYPE:{atom.id}:{object_type}!={range_type}")
    if ir.operation in {Operation.BOOLEAN_EQUALITY, Operation.BOOLEAN_PREDICATE,
                        Operation.TEMPORAL_COMPARISON, Operation.NUMERIC_COMPARISON,
                        Operation.ENTITY_SELECTION}:
        if len(ir.anchors) != 2:
            issues.append("COMPARISON_REQUIRES_TWO_ANCHORS")
        if len(ir.comparisons) != 1 or len(ir.comparisons[0].inputs) != 2:
            issues.append("COMPARISON_REQUIRES_TWO_INPUTS")
    return list(dict.fromkeys(issues))


def apply_predicate_types(ir: UnifiedQueryIR) -> UnifiedQueryIR:
    """Refine generic types only; never overwrite a conflicting specific type."""
    wanted: dict[str, set[str]] = {}
    for atom in ir.relation_atoms:
        domain, range_type = PREDICATE_TYPES.get(atom.predicate, ("ENTITY", "ENTITY"))
        if domain != "ENTITY": wanted.setdefault(atom.subject, set()).add(domain)
        if range_type != "ENTITY": wanted.setdefault(atom.object, set()).add(range_type)
    anchors = []
    for a in ir.anchors:
        types = wanted.get(a.id, set())
        anchors.append(replace(a, entity_type=next(iter(types)) if a.entity_type == "ENTITY" and len(types) == 1 else a.entity_type))
    variables = []
    for v in ir.variables:
        types = wanted.get(v.id, set())
        variables.append(replace(v, value_type=next(iter(types)) if v.value_type == "ENTITY" and len(types) == 1 else v.value_type))
    return replace(ir, anchors=tuple(anchors), variables=tuple(variables), ir_version=IR_VERSION,
                   parser_trace=(*ir.parser_trace, "v6_predicate_types=true"))


def executable_complete(ir: UnifiedQueryIR) -> UnifiedQueryIR:
    """Promote only structurally executable PARTIAL IRs, never unresolved IRs."""
    candidate = apply_predicate_types(ir)
    if not structural_issues(candidate) and candidate.relation_atoms and candidate.projection:
        return replace(candidate, status=QueryStatus.COMPLETE, unsupported_reasons=(),
                       parser_trace=(*candidate.parser_trace, "v6_structural_promotion=true"))
    return candidate

