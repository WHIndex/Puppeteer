from __future__ import annotations

from dataclasses import replace
import re
from typing import Any

from experiments.dccer_cross_dataset_generalization.unified_query_ir import (
    Operation, QueryStatus, UnifiedQueryIR, validate_ir,
)
from experiments.dccer_v6.ir import PREDICATE_TYPES as V6_PREDICATE_TYPES

IR_VERSION = "dccer-v6.2-question-grounded-ir-v1-20261130"

PREDICATE_TYPES = {
    **V6_PREDICATE_TYPES,
    "presenter": ("WORK", "PERSON"),
    "producer": ("WORK", "PERSON"),
    "place_of_burial": ("PERSON", "LOCATION"),
    "educated_at": ("PERSON", "ORGANIZATION"),
    "award_received": ("ENTITY", "AWARD"),
    "president": ("COUNTRY", "PERSON"),
    "uncle": ("PERSON", "PERSON"),
    "father_in_law": ("PERSON", "PERSON"),
    "mother_in_law": ("PERSON", "PERSON"),
    "child": ("PERSON", "PERSON"),
    "office_holder": ("ENTITY", "PERSON"),
    "defeated": ("PERSON", "PERSON"),
}


def expected_answer_type(question: str, operation: Operation | None = None) -> str | None:
    """Infer only high-precision answer types from the visible question."""
    q = question.casefold().replace("’", "'")
    if operation in {Operation.BOOLEAN_EQUALITY, Operation.BOOLEAN_PREDICATE} or re.match(
        r"^(?:do|does|did|is|are|was|were|has|have)\b.*\b(?:same|equal)\b", q
    ):
        return "BOOLEAN"
    if re.search(r"\b(?:date of birth|date of death|birthday|when\b.*\b(?:born|die|died))\b", q):
        return "DATE"
    if re.search(r"\b(?:place of birth|place of death|place of burial|buried|where\b.*\b(?:born|die|died|buried))\b", q):
        return "LOCATION"
    if re.search(r"\b(?:which country|what country|nationality)\b", q):
        return "COUNTRY"
    if re.search(r"\b(?:cause of death|what caused|why did .* die)\b", q):
        return "CAUSE"
    if re.match(r"^where did .+ (?:study|study at|attend)", q):
        return "ORGANIZATION"
    if re.match(r"^(?:who|whom)\b", q):
        return "PERSON"
    if re.match(r"^which (?:film|movie|song|album|book|work)\b", q):
        return "WORK"
    if re.search(r"\b(?:how many|population|number of|longer|shorter)\b", q):
        return "NUMBER" if not re.match(r"^(?:who|which)\b", q) else None
    return None


def term_types(ir: UnifiedQueryIR) -> dict[str, str]:
    return {
        **{a.id: a.entity_type.upper() for a in ir.anchors},
        **{v.id: v.value_type.upper() for v in ir.variables},
    }


def repair_projection_type(ir: UnifiedQueryIR) -> UnifiedQueryIR:
    expected = expected_answer_type(ir.question, ir.operation)
    if not expected or not ir.projection or ir.projection.answer_type == expected:
        return replace(ir, ir_version=IR_VERSION)
    variables = tuple(
        replace(v, value_type=expected)
        if v.id == ir.projection.variable else v
        for v in ir.variables
    )
    projection = replace(ir.projection, answer_type=expected)
    return replace(
        ir,
        variables=variables,
        projection=projection,
        ir_version=IR_VERSION,
        parser_trace=(*ir.parser_trace, f"v62_projection_type={expected}"),
    )


_POLLUTION = re.compile(
    r"\b(?:have the same nationality|birthday|date of (?:birth|death)|place of (?:birth|death|burial)|"
    r"study at?|was born|died first|die first|is from)\b$",
    re.I,
)


def question_ir_issues(ir: UnifiedQueryIR) -> list[str]:
    issues: list[str] = []
    expected = expected_answer_type(ir.question, ir.operation)
    if expected and ir.projection and ir.projection.answer_type.upper() != expected:
        issues.append(f"QUESTION_ANSWER_TYPE:{ir.projection.answer_type}!={expected}")
    qnorm = re.sub(r"\s+", " ", ir.question.casefold().replace("’", "'")).strip()
    for anchor in ir.anchors:
        surface = re.sub(r"\s+", " ", anchor.surface.casefold().replace("’", "'")).strip()
        if not surface or surface not in qnorm:
            issues.append(f"ANCHOR_NOT_QUESTION_SPAN:{anchor.id}")
        if _POLLUTION.search(anchor.surface.strip(" ?.,")):
            issues.append(f"ANCHOR_ROLE_POLLUTION:{anchor.id}")
    types = term_types(ir)
    for atom in ir.relation_atoms:
        if atom.direction != "FORWARD":
            issues.append(f"RELATION_DIRECTION:{atom.id}:{atom.direction}")
        domain, range_type = PREDICATE_TYPES.get(atom.predicate, ("ENTITY", "ENTITY"))
        st, ot = types.get(atom.subject, ""), types.get(atom.object, "")
        if domain != "ENTITY" and st not in {domain, "ENTITY"}:
            issues.append(f"SUBJECT_TYPE:{atom.id}:{st}!={domain}")
        if range_type != "ENTITY" and ot not in {range_type, "ENTITY"}:
            issues.append(f"OBJECT_TYPE:{atom.id}:{ot}!={range_type}")
    if ir.projection and ir.projection.variable not in types:
        issues.append("PROJECTION_VARIABLE_UNBOUND")
    terminal = expected_terminal_predicate(ir.question)
    if terminal and (not ir.relation_atoms or ir.relation_atoms[-1].predicate != terminal):
        actual = ir.relation_atoms[-1].predicate if ir.relation_atoms else "NONE"
        issues.append(f"QUESTION_TERMINAL_RELATION:{actual}!={terminal}")
    return list(dict.fromkeys(issues))


def expected_terminal_predicate(question: str) -> str | None:
    q = question.casefold().replace("’", "'")
    specs = (
        (r"\bplace of burial\b", "place_of_burial"),
        (r"\bplace of death\b|\bwhere\b.*\b(?:die|died)\b", "place_of_death"),
        (r"\bplace of birth\b|\bwhere\b.*\bborn\b", "place_of_birth"),
        (r"\bwhere did .+\b(?:study|attend)\b", "educated_at"),
        (r"\bdate of death\b", "date_of_death"),
        (r"\bwhen\b.*\b(?:die|died)\b", "date_of_death"),
        (r"\bdate of birth\b|\bbirthday\b|\bwhen\b.*\bborn\b", "date_of_birth"),
        (r"\bcause of death\b", "cause_of_death"),
        (r"\bchild of\b", "child"), (r"\bspouse of\b|['’]s\s+(?:husband|wife|spouse)\b", "spouse"),
        (r"\bfather-in-law\b", "father_in_law"), (r"\bmother-in-law\b", "mother_in_law"),
        (r"\bfather of\b", "father"), (r"\bmother of\b", "mother"),
        (r"\bnationality\b|\bwhich country\b|\bwhat country\b", "country"),
    )
    for pattern, predicate in specs:
        if re.search(pattern, q):
            return predicate
    return None


def structural_issues(ir: UnifiedQueryIR) -> list[str]:
    issues = [x.code for x in validate_ir(ir) if x.fatal]
    if ir.runtime_gold_access:
        issues.append("RUNTIME_GOLD_ACCESS")
    if ir.status == QueryStatus.COMPLETE and (not ir.relation_atoms or not ir.projection):
        issues.append("COMPLETE_WITHOUT_EXECUTABLE_CHAIN")
    issues.extend(question_ir_issues(ir))
    return list(dict.fromkeys(issues))


def semantic_dimensions(ir: UnifiedQueryIR) -> dict[str, Any]:
    issues = question_ir_issues(ir)
    return {
        "QUESTION_ENTITY_ALIGNMENT": "PASS" if not any(x.startswith("ANCHOR_") for x in issues) else "FAIL",
        "QUESTION_ANSWER_TYPE_ALIGNMENT": "PASS" if not any(x.startswith("QUESTION_ANSWER_TYPE") for x in issues) else "FAIL",
        "RELATION_DIRECTION_CORRECT": "PASS" if not any(x.startswith("RELATION_DIRECTION") for x in issues) else "FAIL",
        "VARIABLE_BINDING_COMPLETE": "PASS" if "PROJECTION_VARIABLE_UNBOUND" not in issues else "FAIL",
        "issues": issues,
        "source": "DETERMINISTIC_QUESTION_SEMANTIC_VALIDATOR_NOT_HUMAN",
        "gold_access": False,
    }

