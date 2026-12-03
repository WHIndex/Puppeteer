"""Typed logical query IR shared by 2Wiki, HotpotQA and MuSiQue.

The IR is deliberately *not* an answer/evidence object.  It records what a
question asks and which observable relations would have to be bound.  Runtime
construction therefore has no field for a gold answer, gold support document,
benchmark decomposition, or QID.

The representation keeps dependency depth separate from the number of atoms.
That distinction is important for multi-branch MuSiQue questions: two chains
may contain four atoms while the longest root-to-projection path has only
three relation hops.
"""
from __future__ import annotations

from dataclasses import asdict, dataclass, field
from enum import Enum
import hashlib
import json
from typing import Any, Iterable, Mapping, Sequence


IR_VERSION = "dccer-unified-query-ir-v1-20261129"


class QueryStatus(str, Enum):
    COMPLETE = "COMPLETE"
    PARTIAL = "PARTIAL"
    UNSUPPORTED = "UNSUPPORTED"


class Operation(str, Enum):
    RELATION_COMPOSITION = "RELATION_COMPOSITION"
    BOOLEAN_EQUALITY = "BOOLEAN_EQUALITY"
    BOOLEAN_PREDICATE = "BOOLEAN_PREDICATE"
    ENTITY_SELECTION = "ENTITY_SELECTION"
    TEMPORAL_COMPARISON = "TEMPORAL_COMPARISON"
    NUMERIC_COMPARISON = "NUMERIC_COMPARISON"
    SET_INTERSECTION = "SET_INTERSECTION"
    CONSTRAINT_FILTER = "CONSTRAINT_FILTER"
    AGGREGATION = "AGGREGATION"
    UNKNOWN = "UNKNOWN"


@dataclass(frozen=True)
class Anchor:
    id: str
    surface: str
    entity_type: str = "ENTITY"
    source: str = "QUESTION"
    confidence: float = 1.0


@dataclass(frozen=True)
class TypedVariable:
    id: str
    value_type: str = "ENTITY"
    role: str = "INTERMEDIATE"
    nullable: bool = False
    confidence: float = 1.0


@dataclass(frozen=True)
class RelationAtom:
    id: str
    subject: str
    predicate: str
    object: str
    direction: str = "FORWARD"
    lexical_trigger: str = ""
    source: str = "QUESTION"
    confidence: float = 1.0
    resolved: bool = True


@dataclass(frozen=True)
class Join:
    id: str
    kind: str
    inputs: tuple[str, ...]
    output: str
    confidence: float = 1.0


@dataclass(frozen=True)
class Filter:
    id: str
    variable: str
    operator: str
    value: str
    value_type: str = "STRING"
    confidence: float = 1.0


@dataclass(frozen=True)
class Comparison:
    id: str
    operator: str
    inputs: tuple[str, ...]
    attribute: str
    output: str
    value_type: str
    confidence: float = 1.0


@dataclass(frozen=True)
class Aggregation:
    id: str
    operator: str
    input: str
    output: str
    group_by: tuple[str, ...] = ()
    confidence: float = 1.0


@dataclass(frozen=True)
class Projection:
    variable: str
    answer_type: str
    cardinality: str = "ONE"


@dataclass(frozen=True)
class DependencyEdge:
    source: str
    target: str
    kind: str
    via: str


@dataclass(frozen=True)
class UnifiedQueryIR:
    question: str
    operation: Operation
    anchors: tuple[Anchor, ...]
    variables: tuple[TypedVariable, ...]
    relation_atoms: tuple[RelationAtom, ...]
    joins: tuple[Join, ...] = ()
    filters: tuple[Filter, ...] = ()
    comparisons: tuple[Comparison, ...] = ()
    aggregations: tuple[Aggregation, ...] = ()
    projection: Projection | None = None
    dependency_edges: tuple[DependencyEdge, ...] = ()
    hop_count: int = 0
    atom_count: int = 0
    confidence: float = 0.0
    status: QueryStatus = QueryStatus.UNSUPPORTED
    unsupported_reasons: tuple[str, ...] = ()
    parser_trace: tuple[str, ...] = ()
    ir_version: str = IR_VERSION
    runtime_gold_access: bool = False

    def to_dict(self) -> dict[str, Any]:
        data = asdict(self)
        data["operation"] = self.operation.value
        data["status"] = self.status.value
        return data

    def canonical_hash(self) -> str:
        payload = self.to_dict().copy()
        payload.pop("parser_trace", None)
        return hashlib.sha256(
            json.dumps(payload, sort_keys=True, ensure_ascii=False).encode("utf-8")
        ).hexdigest()


@dataclass(frozen=True)
class ValidationIssue:
    code: str
    message: str
    fatal: bool = True


def _refs(ir: UnifiedQueryIR) -> set[str]:
    return {a.id for a in ir.anchors} | {v.id for v in ir.variables}


def _acyclic(nodes: Iterable[str], edges: Iterable[DependencyEdge]) -> bool:
    graph: dict[str, list[str]] = {n: [] for n in nodes}
    indegree = {n: 0 for n in nodes}
    for edge in edges:
        graph.setdefault(edge.source, []).append(edge.target)
        graph.setdefault(edge.target, [])
        indegree.setdefault(edge.source, 0)
        indegree[edge.target] = indegree.get(edge.target, 0) + 1
    queue = [node for node, degree in indegree.items() if degree == 0]
    seen = 0
    while queue:
        node = queue.pop()
        seen += 1
        for target in graph.get(node, ()):
            indegree[target] -= 1
            if indegree[target] == 0:
                queue.append(target)
    return seen == len(indegree)


def longest_dependency_path(ir: UnifiedQueryIR) -> int:
    """Return longest relation-bearing root-to-node path in the dependency DAG."""
    refs = _refs(ir)
    incoming: dict[str, list[DependencyEdge]] = {ref: [] for ref in refs}
    for edge in ir.dependency_edges:
        incoming.setdefault(edge.target, []).append(edge)
    memo: dict[str, int] = {}

    def visit(node: str, active: set[str]) -> int:
        if node in memo:
            return memo[node]
        if node in active:  # invalid graphs are rejected by validate_ir
            return 0
        parents = incoming.get(node, [])
        if not parents:
            memo[node] = 0
            return 0
        active = set(active); active.add(node)
        value = max(
            visit(edge.source, active) + (1 if edge.kind == "RELATION" else 0)
            for edge in parents
        )
        memo[node] = value
        return value

    return max((visit(ref, set()) for ref in refs), default=0)


def validate_ir(ir: UnifiedQueryIR) -> list[ValidationIssue]:
    issues: list[ValidationIssue] = []
    refs = _refs(ir)
    ids = [a.id for a in ir.anchors] + [v.id for v in ir.variables]
    if len(ids) != len(set(ids)):
        issues.append(ValidationIssue("DUPLICATE_TERM_ID", "anchor/variable identifiers must be unique"))
    if ir.runtime_gold_access:
        issues.append(ValidationIssue("GOLD_ACCESS", "runtime IR must never access gold fields"))
    for atom in ir.relation_atoms:
        if atom.subject not in refs or atom.object not in refs:
            issues.append(ValidationIssue("BAD_ATOM_REFERENCE", f"{atom.id} references an unknown term"))
    for edge in ir.dependency_edges:
        if edge.source not in refs or edge.target not in refs:
            issues.append(ValidationIssue("BAD_DAG_REFERENCE", f"edge {edge.via} references an unknown term"))
    if not _acyclic(refs, ir.dependency_edges):
        issues.append(ValidationIssue("CYCLIC_DEPENDENCY", "query dependency graph must be acyclic"))
    if ir.projection is None:
        issues.append(ValidationIssue("NO_PROJECTION", "a query must declare an answer projection"))
    elif ir.projection.variable not in refs:
        issues.append(ValidationIssue("BAD_PROJECTION", "projection references an unknown variable"))
    actual_depth = longest_dependency_path(ir)
    if ir.hop_count < actual_depth:
        issues.append(ValidationIssue("HOP_UNDERCOUNT", f"hop_count {ir.hop_count} < DAG depth {actual_depth}"))
    if ir.atom_count != len(ir.relation_atoms):
        issues.append(ValidationIssue("ATOM_COUNT_MISMATCH", "atom_count does not match relation_atoms"))
    if ir.status == QueryStatus.COMPLETE and any(not atom.resolved for atom in ir.relation_atoms):
        issues.append(ValidationIssue("FALSE_COMPLETENESS", "complete IR contains unresolved relation atoms"))
    if ir.operation in {Operation.BOOLEAN_EQUALITY, Operation.BOOLEAN_PREDICATE}:
        if ir.projection and ir.projection.answer_type != "BOOLEAN":
            issues.append(ValidationIssue("BOOLEAN_PROJECTION", "boolean operation must project BOOLEAN"))
    if ir.operation in {Operation.ENTITY_SELECTION, Operation.TEMPORAL_COMPARISON, Operation.NUMERIC_COMPARISON}:
        if not ir.comparisons and ir.status != QueryStatus.UNSUPPORTED:
            issues.append(ValidationIssue("MISSING_COMPARISON", "selection/comparison query lacks comparison node"))
    if ir.status == QueryStatus.UNSUPPORTED and not ir.unsupported_reasons:
        issues.append(ValidationIssue("MISSING_UNSUPPORTED_REASON", "unsupported IR needs an explicit reason", False))
    return issues


def has_fatal_issues(ir: UnifiedQueryIR) -> bool:
    return any(issue.fatal for issue in validate_ir(ir))


def relation_edges(atoms: Sequence[RelationAtom]) -> tuple[DependencyEdge, ...]:
    return tuple(DependencyEdge(a.subject, a.object, "RELATION", a.id) for a in atoms)

