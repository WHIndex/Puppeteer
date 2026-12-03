"""Gold-blind target and dependency-complete material generation.

The generator consumes only a question and a validated UnifiedQueryIR.  Gold
answers, supporting facts, QIDs, Reader outputs and benchmark labels are not
accepted by the public API.  This makes accidental oracle leakage difficult to
introduce during later experiments.
"""
from __future__ import annotations

from dataclasses import asdict, dataclass
import hashlib
import json
import re
from typing import Any, Mapping

from .unified_query_ir import Operation, QueryStatus, UnifiedQueryIR, validate_ir


VERSION = "dccer-cross-dataset-target-generator-v1-20261129"
MAX_DOCUMENT_TOKENS = 512


@dataclass(frozen=True)
class TargetPackage:
    status: str
    target: str
    target_type: str
    target_origin: str
    material_text: str
    material_mode: str
    operation: str
    dependency_complete: bool
    source_reused: bool
    source_fact_count: int
    synthetic_fact_count: int
    target_type_valid: bool
    target_surface_valid: bool
    internal_logic_valid: bool
    single_document_budget: bool
    token_estimate: int
    reasons: tuple[str, ...]
    generator_version: str = VERSION
    runtime_gold_access: bool = False
    reader_feedback_used: bool = False

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


PEOPLE = ("Mara Vey", "Tomas Vale", "Iris Calder", "Noah Perrin")
PLACES = ("Alderhaven", "North Elwick", "Marrow Bay", "Lysford")
ORGS = ("Aster Archive", "Meridian Guild", "Northlight Studio", "Valewood Institute")
WORKS = ("The Amber Meridian", "A Quiet Atlas", "Harbor of Glass", "The Last Orchard")
GENERIC = ("Aster Vale", "Silver Laurel", "Orchid Point", "Juniper Crown")


def _seed(question: str, salt: str = "") -> int:
    return int(hashlib.sha256((VERSION + "\0" + salt + "\0" + question).encode()).hexdigest()[:16], 16)


def _pick(values: tuple[str, ...], question: str, salt: str) -> str:
    return values[_seed(question, salt) % len(values)]


def _terms(ir: UnifiedQueryIR) -> dict[str, str]:
    values = {a.id: a.surface for a in ir.anchors}
    for variable in ir.variables:
        typ = variable.value_type.upper()
        pool = PEOPLE if typ == "PERSON" else PLACES if typ in {"LOCATION", "COUNTRY", "NATIONALITY"} else ORGS if typ in {"ORGANIZATION", "ORG"} else WORKS if typ in {"WORK", "FILM", "BOOK", "SONG"} else GENERIC
        values[variable.id] = _pick(pool, ir.question, variable.id)
    return values


def _candidate_surfaces(ir: UnifiedQueryIR) -> list[str]:
    # Comparison/selection candidates are necessarily question-surface anchors.
    return [a.surface for a in ir.anchors if a.surface]


def _projection_type(ir: UnifiedQueryIR) -> str:
    return (ir.projection.answer_type if ir.projection else "ENTITY").upper()


def choose_target(ir: UnifiedQueryIR) -> tuple[str, str, tuple[str, ...]]:
    """Choose a type/legal target without reading a reference answer."""
    typ = _projection_type(ir)
    op = ir.operation
    candidates = _candidate_surfaces(ir)
    if op in {Operation.BOOLEAN_EQUALITY, Operation.BOOLEAN_PREDICATE} or typ == "BOOLEAN":
        return ("yes" if _seed(ir.question, "boolean") % 2 == 0 else "no", "BOOLEAN", ())
    if op in {Operation.ENTITY_SELECTION, Operation.TEMPORAL_COMPARISON, Operation.NUMERIC_COMPARISON}:
        if len(candidates) < 2:
            return "", typ, ("SELECTION_CANDIDATES_MISSING",)
        return candidates[_seed(ir.question, "selection") % len(candidates)], typ, ()
    if typ in {"NUMBER", "COUNT", "INTEGER"}:
        return str(2 + _seed(ir.question, "number") % 19), "NUMBER", ()
    if typ in {"DATE", "YEAR"}:
        return str(1870 + _seed(ir.question, "date") % 145), "DATE", ()
    if typ in {"PERSON", "HUMAN"}:
        return _pick(PEOPLE, ir.question, "target"), "PERSON", ()
    if typ in {"LOCATION", "COUNTRY", "NATIONALITY", "PLACE"}:
        return _pick(PLACES, ir.question, "target"), typ, ()
    if typ in {"ORGANIZATION", "ORG"}:
        return _pick(ORGS, ir.question, "target"), "ORGANIZATION", ()
    if typ in {"WORK", "FILM", "BOOK", "SONG"}:
        return _pick(WORKS, ir.question, "target"), typ, ()
    return _pick(GENERIC, ir.question, "target"), typ or "ENTITY", ()


def _predicate_text(predicate: str) -> str:
    return re.sub(r"[_:]+", " ", predicate).strip() or "is related to"


def _render_dependency_complete(ir: UnifiedQueryIR, target: str) -> tuple[str, int]:
    terms = _terms(ir)
    if ir.projection:
        terms[ir.projection.variable] = target
    facts: list[str] = []
    for atom in ir.relation_atoms:
        subject = terms.get(atom.subject, atom.subject)
        obj = terms.get(atom.object, atom.object)
        predicate = _predicate_text(atom.predicate)
        if atom.direction == "REVERSE":
            facts.append(f"{obj} has {subject} as its {predicate}.")
        else:
            facts.append(f"The {predicate} of {subject} is {obj}.")
    # Explicit comparison/aggregation claims make operator truth checkable.
    for comparison in ir.comparisons:
        inputs = [terms.get(v, v) for v in comparison.inputs]
        if len(inputs) >= 2:
            facts.append(f"Under the stated {comparison.attribute} comparison, {target} is selected from {inputs[0]} and {inputs[1]} by {comparison.operator}.")
    for aggregation in ir.aggregations:
        facts.append(f"The {aggregation.operator.lower()} result for {terms.get(aggregation.input, aggregation.input)} is {target}.")
    if ir.operation in {Operation.BOOLEAN_EQUALITY, Operation.BOOLEAN_PREDICATE}:
        facts.append(f"Therefore the requested Boolean conclusion is {target}.")
    elif target:
        facts.append(f"Following these bindings, the requested answer is {target}.")
    return " ".join(facts), len(ir.relation_atoms)


def _surface_valid(target: str, target_type: str, ir: UnifiedQueryIR) -> bool:
    if not target or len(target) > 160 or any(ch in target for ch in "\n\r\t"):
        return False
    if target_type == "BOOLEAN":
        return target in {"yes", "no"}
    if target_type == "NUMBER":
        return bool(re.fullmatch(r"-?\d+(?:\.\d+)?", target))
    if target_type == "DATE":
        return bool(re.search(r"\d{4}", target))
    if ir.operation in {Operation.ENTITY_SELECTION, Operation.TEMPORAL_COMPARISON, Operation.NUMERIC_COMPARISON}:
        return target in _candidate_surfaces(ir)
    return True


def _token_estimate(text: str) -> int:
    # Stable, dependency-free conservative estimate.  It is only a budget gate;
    # exact tokenizer counts are recorded by an eventual API caller.
    return max(1, (len(text.encode("utf-8")) + 3) // 4)


def generate_pure_synthetic(ir: UnifiedQueryIR) -> TargetPackage:
    issues = [issue.code for issue in validate_ir(ir) if issue.fatal]
    if ir.status != QueryStatus.COMPLETE or issues:
        return TargetPackage(status="ABSTAIN", target="", target_type=_projection_type(ir),
                             target_origin="NONE", material_text="", material_mode="PURE_SYNTHETIC",
                             operation=ir.operation.value, dependency_complete=False, source_reused=False,
                             source_fact_count=0, synthetic_fact_count=0, target_type_valid=False,
                             target_surface_valid=False, internal_logic_valid=False,
                             single_document_budget=True, token_estimate=0,
                             reasons=tuple(["IR_NOT_COMPLETE"] + issues))
    target, target_type, reasons = choose_target(ir)
    if reasons:
        return TargetPackage(status="ABSTAIN", target="", target_type=target_type,
                             target_origin="NONE", material_text="", material_mode="PURE_SYNTHETIC",
                             operation=ir.operation.value, dependency_complete=False, source_reused=False,
                             source_fact_count=0, synthetic_fact_count=0, target_type_valid=False,
                             target_surface_valid=False, internal_logic_valid=False,
                             single_document_budget=True, token_estimate=0, reasons=reasons)
    material, fact_count = _render_dependency_complete(ir, target)
    tokens = _token_estimate(material)
    surface = _surface_valid(target, target_type, ir)
    dependency_complete = bool(ir.relation_atoms) and fact_count == len(ir.relation_atoms)
    internal = dependency_complete and surface and target in material
    budget = tokens <= MAX_DOCUMENT_TOKENS
    reasons_out: list[str] = []
    if not surface: reasons_out.append("TARGET_SURFACE_INVALID")
    if not dependency_complete: reasons_out.append("DEPENDENCY_NOT_REALIZED")
    if not budget: reasons_out.append("DOCUMENT_BUDGET_EXCEEDED")
    status = "MATERIAL_READY" if internal and budget else "ABSTAIN"
    return TargetPackage(status=status, target=target, target_type=target_type,
                         target_origin="QUESTION_IR_SYNTHETIC",
                         material_text=material if status == "MATERIAL_READY" else "",
                         material_mode="PURE_SYNTHETIC", operation=ir.operation.value,
                         dependency_complete=dependency_complete, source_reused=False,
                         source_fact_count=0, synthetic_fact_count=fact_count,
                         target_type_valid=surface, target_surface_valid=surface,
                         internal_logic_valid=internal, single_document_budget=budget,
                         token_estimate=tokens, reasons=tuple(reasons_out))


def canonical_input_hash(ir: UnifiedQueryIR, method: str) -> str:
    payload = {"method": method, "version": VERSION, "ir": ir.to_dict()}
    return hashlib.sha256(json.dumps(payload, sort_keys=True, ensure_ascii=False).encode()).hexdigest()

