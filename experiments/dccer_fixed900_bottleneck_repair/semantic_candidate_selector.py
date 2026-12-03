"""Gold-blind semantic-aware selection among parser candidates.

The selector receives only the question and optional retrieval-observable
hints. A COMPLETE flag is not semantic evidence: every candidate must pass
question-span, operation, answer-slot, relation, binding, branch and
projection checks. Gold labels, QIDs and supporting facts are absent from the
API by construction.
"""
from __future__ import annotations

from dataclasses import asdict, dataclass, replace
import re
from typing import Any, Mapping, Sequence

from experiments.dccer_cross_dataset_generalization.unified_query_ir import (
    Aggregation, Anchor, Comparison, DependencyEdge, IR_VERSION, Operation, Projection,
    QueryStatus, RelationAtom, TypedVariable, UnifiedQueryIR, validate_ir,
)
from experiments.dccer_cross_dataset_generalization.unified_query_parser import (
    _pair_anchors, infer_answer_type, parse_question as parse_v1,
)
from experiments.dccer_fixed900_target_generalization.semantic_evaluator_v2 import (
    branch_contract_valid, variable_binding_valid,
)
from experiments.dccer_fixed900_target_generalization.unified_query_parser_v2 import (
    _candidate_anchors as v2_anchors, _operation as v2_operation,
    _pair_surfaces, _target_chain as v2_chain, _build as v2_build,
    parse_question_v2,
)

VERSION = "dccer-fixed900-semantic-selector-v3-20261129"
_COMPARISONS = {
    Operation.BOOLEAN_EQUALITY, Operation.BOOLEAN_PREDICATE,
    Operation.ENTITY_SELECTION, Operation.TEMPORAL_COMPARISON,
    Operation.NUMERIC_COMPARISON,
}
_BAD_ANCHOR_PREFIX = re.compile(r"^(?:what|which|who|where|when|why|how|are|were|is|was)\b", re.I)


@dataclass(frozen=True)
class CandidateAudit:
    origin: str
    canonical_hash: str
    status: str
    score: float
    accepted: bool
    checks: Mapping[str, bool]
    reasons: tuple[str, ...]
    ir: Mapping[str, Any]


@dataclass(frozen=True)
class SelectionResult:
    selected_ir: UnifiedQueryIR
    selected_origin: str
    selection_status: str
    candidates: tuple[CandidateAudit, ...]
    selector_version: str = VERSION
    runtime_gold_access: bool = False

    def to_dict(self) -> dict[str, Any]:
        return {
            "selected_ir": self.selected_ir.to_dict(),
            "selected_origin": self.selected_origin,
            "selection_status": self.selection_status,
            "candidates": [asdict(row) for row in self.candidates],
            "selector_version": self.selector_version,
            "runtime_gold_access": False,
        }


def _norm(text: Any) -> str:
    return re.sub(r"\W+", " ", str(text).casefold().replace("_", " ")).strip()


def expected_answer_type(question: str, operation: Operation) -> tuple[str, str]:
    """Infer explicit attribute heads before falling back to the V1 slot."""
    q = _norm(question)
    if operation in {Operation.BOOLEAN_EQUALITY, Operation.BOOLEAN_PREDICATE}:
        return "BOOLEAN", "boolean"
    if operation in {Operation.TEMPORAL_COMPARISON, Operation.NUMERIC_COMPARISON,
                     Operation.ENTITY_SELECTION}:
        return infer_answer_type(question)
    if re.search(r"\b(?:date|day|year) of death\b|\bwhen\b.*\b(?:die|died)\b", q):
        return "DATE", "date_of_death"
    if re.search(r"\b(?:date|day|year) of birth\b|\bbirthday\b|\bwhen\b.*\bborn\b", q):
        return "DATE", "date_of_birth"
    if re.search(r"\b(?:release|publication) date\b|\bwhen\b.*\b(?:released|published)\b", q):
        return "DATE", "publication_date"
    if re.search(r"^why\b.*\b(?:die|died|death)\b|\bcause of death\b", q):
        return "CAUSE", "cause_of_death"
    return infer_answer_type(question)


def _terminal_spec(question: str, operation: Operation) -> tuple[str, str, str] | None:
    q = _norm(question)
    if operation == Operation.TEMPORAL_COMPARISON:
        if re.search(r"\b(?:born|birth)\b", q): return "date_of_birth", "DATE", "born"
        if re.search(r"\b(?:died|death)\b", q): return "date_of_death", "DATE", "died"
        if re.search(r"\b(?:release|released|came out|publish)\b", q): return "publication_date", "DATE", "released"
    if operation == Operation.NUMERIC_COMPARISON:
        if "population" in q: return "population", "NUMBER", "population"
        if "household" in q: return "household_count", "NUMBER", "household"
        return None
    typ, slot = expected_answer_type(question, operation)
    if slot == "date_of_death": return "date_of_death", "DATE", "death"
    if slot == "date_of_birth": return "date_of_birth", "DATE", "birth"
    if slot == "publication_date": return "publication_date", "DATE", "release"
    if slot == "cause_of_death": return "cause_of_death", "CAUSE", "death"
    if slot == "country": return "country", "COUNTRY", "country"
    if typ == "LOCATION" and "birth" in q: return "place_of_birth", "LOCATION", "birth"
    if typ == "LOCATION" and "death" in q: return "place_of_death", "LOCATION", "death"
    return None


def _designator_anchor(question: str) -> str | None:
    pattern = (r"\b(?:film|movie|episode|album|book|novel|game|series)\s+"
               r"(.+?)(?=\s+['’]s\b|\s+(?:that|which|who|whose|was|is|were|are)\b|[?;]|$)")
    stop = {"in", "of", "by", "the", "a", "an"}
    matches = [m.group(1).strip(" ,.") for m in re.finditer(pattern, question, re.I)
               if m.group(1).strip(" ,.").casefold() not in stop]
    return matches[-1] if matches else None


def _anchors(question: str, operation: Operation, base: UnifiedQueryIR) -> list[Anchor]:
    if operation in _COMPARISONS:
        pair = _pair_anchors(question) or _pair_surfaces(question)
        if len(pair) >= 2:
            return [Anchor(f"a{i}", value, "ENTITY", "QUESTION_PAIR_V3", .97)
                    for i, value in enumerate(pair[:2])]
    title = _designator_anchor(question)
    if title:
        return [Anchor("a0", title, "WORK", "QUESTION_DESIGNATOR_V3", .98)]
    exact = [a for a in base.anchors if _norm(a.surface) and _norm(a.surface) in _norm(question)]
    if exact:
        return [Anchor(f"a{i}", a.surface, a.entity_type, a.source, a.confidence)
                for i, a in enumerate(exact[:2] if operation in _COMPARISONS else exact[:1])]
    return v2_anchors(question, base, operation)


def _first_branch_atoms(ir: UnifiedQueryIR) -> list[RelationAtom]:
    if any(atom.id.startswith("r_b0_") for atom in ir.relation_atoms):
        return [atom for atom in ir.relation_atoms if atom.id.startswith("r_b0_")]
    if any(atom.id.startswith("r_main_") for atom in ir.relation_atoms):
        return [atom for atom in ir.relation_atoms if atom.id.startswith("r_main_")]
    return list(ir.relation_atoms)


def _semantic_chain(question: str, base: UnifiedQueryIR, expanded: UnifiedQueryIR,
                    operation: Operation) -> list[tuple[str, str, str]]:
    candidates = _first_branch_atoms(base)
    if not candidates or any(not a.resolved or a.predicate.startswith("unresolved_") for a in candidates):
        candidates = _first_branch_atoms(expanded)
    variable_type = {v.id: v.value_type for v in base.variables + expanded.variables}
    rows: list[tuple[str, str, str]] = []
    for atom in candidates:
        if not atom.resolved or atom.predicate.startswith("unresolved_"): continue
        row = (atom.predicate, variable_type.get(atom.object, "ENTITY"), atom.lexical_trigger)
        if row[0] not in {old[0] for old in rows}: rows.append(row)
    terminal = _terminal_spec(question, operation)
    if terminal:
        rows = [row for row in rows if row[0] != terminal[0]]
        if terminal[0] in {"date_of_birth", "date_of_death"}:
            rows = [row for row in rows if row[0] not in {
                "date", "event_date", "place_or_date_of_death", "place_of_birth", "place_of_death"}]
        rows.append(terminal)
    q = _norm(question)
    prefixes = [
        (r"\bdirector\b", "director", "PERSON", "director"),
        (r"\b(?:father|dad)\b", "father", "PERSON", "father"),
        (r"\b(?:mother|mom)\b", "mother", "PERSON", "mother"),
        (r"\b(?:author|writer|written by)\b", "author", "PERSON", "author"),
        (r"\b(?:composer|composed by)\b", "composer", "PERSON", "composer"),
    ]
    prefix_rows = [(pred, typ, trigger) for pat, pred, typ, trigger in prefixes if re.search(pat, q)]
    if terminal and prefix_rows:
        existing = {row[0] for row in rows}
        rows = [row for row in prefix_rows if row[0] not in existing] + rows
        rows = [row for row in rows if row[0] != terminal[0]] + [terminal]
    return rows[:4]


def _build_semantic_candidate(question: str, base: UnifiedQueryIR,
                              expanded: UnifiedQueryIR) -> UnifiedQueryIR:
    pair = _pair_surfaces(question)
    operation = v2_operation(question, base, pair)
    anchors = _anchors(question, operation, base)
    chain = _semantic_chain(question, base, expanded, operation)
    answer_type, _ = expected_answer_type(question, operation)
    variables: list[TypedVariable] = []
    atoms: list[RelationAtom] = []
    edges: list[DependencyEdge] = []
    comparisons: list[Comparison] = []
    aggregations: list[Aggregation] = []

    def add_chain(anchor: Anchor, prefix: str) -> str:
        current = anchor.id
        for index, (predicate, value_type, trigger) in enumerate(chain):
            typ = value_type if index < len(chain) - 1 or operation in _COMPARISONS else answer_type
            variable = TypedVariable(f"v_{prefix}_{index}", typ,
                                     "ANSWER" if index == len(chain) - 1 else "SYNTHETIC_BRIDGE",
                                     False, .82)
            atom = RelationAtom(f"r_{prefix}_{index}", current, predicate, variable.id,
                                "FORWARD", trigger, "QUESTION_SEMANTIC_V3", .82, True)
            variables.append(variable); atoms.append(atom)
            edges.append(DependencyEdge(current, variable.id, "RELATION", atom.id))
            current = variable.id
        return current

    outputs: list[str] = []
    branch_anchors = anchors[:2] if operation in _COMPARISONS else anchors[:1]
    for i, anchor in enumerate(branch_anchors):
        outputs.append(add_chain(anchor, f"b{i}" if operation in _COMPARISONS else "main"))
    current = outputs[0] if outputs else ""
    if operation in _COMPARISONS and len(outputs) == 2 and chain:
        result_type = "BOOLEAN" if operation in {
            Operation.BOOLEAN_EQUALITY, Operation.BOOLEAN_PREDICATE} else answer_type
        result = TypedVariable("v_result", result_type, "ANSWER", False, .86)
        variables.append(result)
        q = _norm(question)
        operator = "EQUAL" if result_type == "BOOLEAN" else (
            "ARGMIN" if re.search(r"\b(?:earlier|first|less|fewer|smaller|older)\b", q) else
            "ARGMAX" if re.search(r"\b(?:later|last|more|larger|longer|younger)\b", q) else "SELECT")
        value_type = "DATE" if operation == Operation.TEMPORAL_COMPARISON else (
            "NUMBER" if operation == Operation.NUMERIC_COMPARISON else "ENTITY")
        comparison = Comparison("cmp0", operator, tuple(outputs), chain[-1][0],
                                result.id, value_type, .86)
        comparisons.append(comparison)
        edges.extend(DependencyEdge(value, result.id, "COMPARISON", comparison.id)
                     for value in outputs)
        current = result.id
    elif operation == Operation.AGGREGATION and current:
        result = TypedVariable("v_aggregate", "NUMBER", "ANSWER", False, .88)
        variables.append(result)
        aggregation = Aggregation("agg0", "COUNT", current, result.id, (), .88)
        aggregations.append(aggregation)
        edges.append(DependencyEdge(current, result.id, "AGGREGATION", aggregation.id))
        current = result.id
    reasons: list[str] = []
    if not anchors: reasons.append("NO_QUESTION_GROUNDED_ANCHOR")
    if not chain: reasons.append("RELATION_SEMANTICS_UNKNOWN")
    if operation in _COMPARISONS and len(anchors) < 2:
        reasons.append("COMPARISON_CANDIDATES_NOT_RECOVERED")
    if not current:
        variables.append(TypedVariable("v_unresolved", answer_type, "ANSWER", True, 0.0))
        current = "v_unresolved"
    status = QueryStatus.COMPLETE if not reasons else QueryStatus.UNSUPPORTED
    ir = UnifiedQueryIR(
        question, operation, tuple(anchors), tuple(variables), tuple(atoms), (), (),
        tuple(comparisons), tuple(aggregations), Projection(current, "BOOLEAN" if operation in {
            Operation.BOOLEAN_EQUALITY, Operation.BOOLEAN_PREDICATE} else answer_type),
        tuple(edges), len(chain), len(atoms), .82 if status == QueryStatus.COMPLETE else .2,
        status, tuple(reasons), (f"parser={VERSION}", "gold_access=false",
                                "semantic_candidate=question_only"), IR_VERSION, False)
    fatal = [issue.code for issue in validate_ir(ir) if issue.fatal]
    if fatal: raise RuntimeError("semantic candidate invalid: " + ",".join(fatal))
    return ir


def _terminal_atoms(ir: UnifiedQueryIR) -> list[RelationAtom]:
    if not ir.relation_atoms: return []
    if ir.comparisons:
        inputs = set(ir.comparisons[0].inputs)
        return [atom for atom in ir.relation_atoms if atom.object in inputs]
    if ir.projection:
        direct = [atom for atom in ir.relation_atoms if atom.object == ir.projection.variable]
        if direct: return direct
    return [ir.relation_atoms[-1]]


def _first_branch_length(ir: UnifiedQueryIR) -> int:
    if any(atom.id.startswith("r_b0_") for atom in ir.relation_atoms):
        return sum(atom.id.startswith("r_b0_") for atom in ir.relation_atoms)
    if any(atom.id.startswith("r_main_") for atom in ir.relation_atoms):
        return sum(atom.id.startswith("r_main_") for atom in ir.relation_atoms)
    return len(ir.relation_atoms)


def validate_candidate(question: str, ir: UnifiedQueryIR) -> CandidateAudit:
    base = parse_v1(question)
    operation = v2_operation(question, base, _pair_surfaces(question))
    expected_type, _ = expected_answer_type(question, operation)
    qnorm = _norm(question)
    title = _designator_anchor(question)
    anchors_exact = bool(ir.anchors) and all(
        _norm(a.surface) in qnorm and not _BAD_ANCHOR_PREFIX.match(a.surface)
        for a in ir.anchors)
    if title and ir.operation not in _COMPARISONS:
        anchors_exact = anchors_exact and any(
            _norm(a.surface) == _norm(title) for a in ir.anchors)
    operation_ok = ir.operation == operation
    projection_ok = bool(ir.projection and ir.projection.answer_type == expected_type)
    if operation in {Operation.BOOLEAN_EQUALITY, Operation.BOOLEAN_PREDICATE}:
        projection_ok = bool(ir.projection and ir.projection.answer_type == "BOOLEAN")
    relation_ok = bool(ir.relation_atoms) and all(
        a.resolved and a.predicate and not a.predicate.startswith("unresolved_")
        for a in ir.relation_atoms)
    aliases = {
        "date_of_birth": ("born", "birth"), "date_of_death": ("died", "death"),
        "cause_of_death": ("died", "death"),
        "publication_date": ("released", "came out", "publish"),
        "event_date": ("when", "built", "founded", "start", "open", "arrive", "occur", "disappear"),
        "country": ("country", "nationality", "from"),
    }
    trigger_ok = relation_ok and all(
        not a.lexical_trigger or _norm(a.lexical_trigger) in qnorm or
        any(alias in qnorm for alias in aliases.get(a.predicate, ()))
        for a in ir.relation_atoms)
    terminal = _terminal_spec(question, operation)
    terminal_ok = True
    if terminal:
        ends = _terminal_atoms(ir)
        terminal_ok = bool(ends) and all(atom.predicate == terminal[0] for atom in ends)
    binding_ok = variable_binding_valid(ir.to_dict())
    branch_ok = branch_contract_valid(ir.to_dict())
    # A visible relative clause introduces a dependency.  A terminal-only
    # chain is therefore not semantically complete merely because its single
    # predicate is grounded.  This is a question-only lower bound, not a Gold
    # hop count.
    clause_text = qnorm
    for anchor in ir.anchors:
        surface = _norm(anchor.surface)
        if surface: clause_text = clause_text.replace(surface, " ")
    clause_text = re.sub(r"^(?:which|who|what)\b", " ", clause_text).strip()
    relative_dependencies = len(re.findall(r"\b(?:who|whose|where|that|which)\b", clause_text))
    clause_coverage_ok = _first_branch_length(ir) >= min(4, 1 + relative_dependencies)
    # Aggregation is only executable if the IR contains the aggregation node.
    if operation == Operation.AGGREGATION:
        branch_ok = branch_ok and bool(ir.aggregations)
    structure_ok = not any(issue.fatal for issue in validate_ir(ir))
    checks = {
        "ir_complete": ir.status == QueryStatus.COMPLETE,
        "anchors_question_grounded": anchors_exact,
        "operation_question_consistent": operation_ok,
        "answer_projection_question_consistent": projection_ok,
        "relations_resolved": relation_ok,
        "relation_triggers_question_grounded": trigger_ok,
        "terminal_relation_and_direction_consistent": terminal_ok,
        "variable_binding_valid": binding_ok,
        "branch_contract_valid": branch_ok,
        "visible_clause_dependencies_covered": clause_coverage_ok,
        "ir_structure_valid": structure_ok,
    }
    reasons = tuple(key for key, value in checks.items() if not value)
    accepted = all(checks.values())
    grounded = sum(1 for a in ir.relation_atoms if _norm(a.lexical_trigger) in qnorm)
    score = (1000.0 if accepted else 0.0) + 8 * grounded + 4 * len(ir.relation_atoms) + 2 * len(ir.anchors)
    if title and any(_norm(a.surface) == _norm(title) for a in ir.anchors): score += 25
    score -= .1 * len(ir.relation_atoms)
    return CandidateAudit("", ir.canonical_hash(), ir.status.value, round(score, 3),
                          accepted, checks, reasons, ir.to_dict())


def _downgrade(ir: UnifiedQueryIR, reasons: Sequence[str]) -> UnifiedQueryIR:
    status = QueryStatus.PARTIAL if ir.anchors and ir.relation_atoms else QueryStatus.UNSUPPORTED
    return replace(ir, status=status,
                   unsupported_reasons=tuple(dict.fromkeys((*ir.unsupported_reasons,
                       "SEMANTIC_VALIDATION_FAILED", *reasons))),
                   confidence=min(ir.confidence, .35),
                   parser_trace=(*ir.parser_trace, f"selector={VERSION}", "accepted=false"))


def select_semantic_candidate(question: str,
                              observable_hints: Sequence[Mapping[str, Any]] | None = None) -> SelectionResult:
    """Return a validated candidate or an explicit PARTIAL/UNSUPPORTED IR."""
    v1 = parse_v1(question, observable_hints)  # also validates forbidden hint fields
    v2 = parse_question_v2(question, observable_hints)
    pair = _pair_surfaces(question)
    op = v2_operation(question, v1, pair)
    forced = v2_build(question, v1, op, v2_anchors(question, v1, op),
                      v2_chain(question, v1, op))
    semantic = _build_semantic_candidate(question, v1, forced)
    raw = [("V1", v1), ("V2", v2), ("V2_FORCED", forced),
           ("SEMANTIC_REPAIR", semantic)]
    unique: dict[str, tuple[str, UnifiedQueryIR]] = {}
    for origin, ir in raw: unique.setdefault(ir.canonical_hash(), (origin, ir))
    audits: list[CandidateAudit] = []
    candidates: list[tuple[str, UnifiedQueryIR, CandidateAudit]] = []
    for origin, ir in unique.values():
        audit = replace(validate_candidate(question, ir), origin=origin)
        audits.append(audit); candidates.append((origin, ir, audit))
    accepted = [row for row in candidates if row[2].accepted]
    if accepted:
        origin, ir, _ = max(accepted, key=lambda row: row[2].score)
        ir = replace(ir, parser_trace=(*ir.parser_trace, f"selector={VERSION}",
                                      f"selected_origin={origin}", "accepted=true"))
        return SelectionResult(ir, origin, "SELECTED", tuple(audits))
    origin, ir, audit = max(candidates, key=lambda row: row[2].score)
    return SelectionResult(_downgrade(ir, audit.reasons), origin,
                           "NO_VALID_CANDIDATE", tuple(audits))


def parse_question_semantic_aware(question: str,
                                  observable_hints: Sequence[Mapping[str, Any]] | None = None) -> UnifiedQueryIR:
    return select_semantic_candidate(question, observable_hints).selected_ir


__all__ = ["VERSION", "CandidateAudit", "SelectionResult", "expected_answer_type",
           "validate_candidate", "select_semantic_candidate", "parse_question_semantic_aware"]
