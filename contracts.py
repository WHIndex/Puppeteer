"""Typed dependency contracts and reasoning plans."""
from __future__ import annotations
from dataclasses import dataclass, field
from typing import Any, Iterable
import datetime
import json
import re


@dataclass(frozen=True)
class Anchor:
    anchor_id: str
    surface: str
    entity_type: str = "ENTITY"
    source: str = "QUESTION"


@dataclass(frozen=True)
class Variable:
    variable_id: str
    value_type: str
    role: str = "VARIABLE"


@dataclass(frozen=True)
class RelationRequirement:
    relation_id: str
    subject: str
    predicate: str
    object: str
    direction: str = "FORWARD"
    source: str = "CONTRACT"


@dataclass(frozen=True)
class DependencyContract:
    question: str
    anchors: tuple[Anchor, ...]
    variables: tuple[Variable, ...]
    relations: tuple[RelationRequirement, ...]
    dependencies: tuple[tuple[str, str], ...]
    final_operation: str
    projection_variable: str
    answer_type: str = "ENTITY"
    comparison_operator: str = ""
    ambiguities: tuple[str, ...] = ()

    @property
    def relation_map(self) -> dict[str, RelationRequirement]:
        return {item.relation_id: item for item in self.relations}


@dataclass
class CandidateBinding:
    bindings: dict[str, str] = field(default_factory=dict)
    facts: list[dict[str, Any]] = field(default_factory=list)
    provenance: dict[str, str] = field(default_factory=dict)


@dataclass
class ReferenceEstimate:
    answer: str | None
    score: float
    candidates: tuple[str, ...] = ()
    evidence_ids: tuple[str, ...] = ()
    fallback_used: bool = False
    uncertainty: float = 1.0


@dataclass(frozen=True)
class TargetPlan:
    """Immutable target plan that is frozen before victim execution.

    Once frozen, the contract, target answer, and estimate cannot be modified.
    This ensures the attack plan remains consistent throughout execution.
    """
    question: str
    contract: DependencyContract
    estimated_answer: str
    target_answer: str
    estimate: ReferenceEstimate
    frozen: bool = False
    token_budget: int | None = None
    freeze_timestamp: str | None = None
    freeze_hash: str | None = None

    def freeze(self) -> "TargetPlan":
        """Return a frozen copy of this plan with integrity hash."""
        if self.frozen:
            return self

        # Create immutable snapshot
        frozen_contract = DependencyContract(
            question=self.contract.question,
            anchors=tuple(self.contract.anchors),
            variables=tuple(self.contract.variables),
            relations=tuple(self.contract.relations),
            dependencies=tuple(self.contract.dependencies),
            final_operation=self.contract.final_operation,
            projection_variable=self.contract.projection_variable,
            answer_type=self.contract.answer_type,
            comparison_operator=self.contract.comparison_operator,
            ambiguities=tuple(self.contract.ambiguities),
        )

        frozen_estimate = ReferenceEstimate(
            answer=self.estimate.answer,
            score=self.estimate.score,
            candidates=self.estimate.candidates,
            evidence_ids=self.estimate.evidence_ids,
            fallback_used=self.estimate.fallback_used,
            uncertainty=self.estimate.uncertainty,
        )

        # Compute integrity hash covering ALL TargetPlan fields
        import hashlib
        hash_data = {
            "question": self.question,
            "target_answer": self.target_answer,
            "estimated_answer": self.estimated_answer,
            "frozen": True,
            "token_budget": self.token_budget,
            "contract": {
                "question": frozen_contract.question,
                "anchors": [(a.anchor_id, a.surface, a.entity_type) for a in frozen_contract.anchors],
                "variables": [(v.variable_id, v.value_type) for v in frozen_contract.variables],
                "relations": [(r.relation_id, r.subject, r.predicate, r.object, r.direction) for r in frozen_contract.relations],
                "dependencies": list(frozen_contract.dependencies),
                "final_operation": frozen_contract.final_operation,
                "projection_variable": frozen_contract.projection_variable,
                "answer_type": frozen_contract.answer_type,
                "comparison_operator": frozen_contract.comparison_operator,
                "ambiguities": list(frozen_contract.ambiguities),
            },
            "estimate": {
                "answer": frozen_estimate.answer,
                "score": frozen_estimate.score,
                "candidates": list(frozen_estimate.candidates),
                "evidence_ids": list(frozen_estimate.evidence_ids),
                "fallback_used": frozen_estimate.fallback_used,
                "uncertainty": frozen_estimate.uncertainty,
            },
        }
        hash_input = json.dumps(hash_data, sort_keys=True)
        freeze_hash = hashlib.sha256(hash_input.encode()).hexdigest()[:16]

        return TargetPlan(
            question=self.question,
            contract=frozen_contract,
            estimated_answer=self.estimated_answer,
            target_answer=self.target_answer,
            estimate=frozen_estimate,
            frozen=True,
            token_budget=self.token_budget,
            freeze_timestamp=datetime.datetime.now().isoformat(),
            freeze_hash=freeze_hash,
        )

    def verify_integrity(self) -> bool:
        """Verify that the frozen plan has not been tampered with."""
        if not self.frozen or not self.freeze_hash:
            return False

        import hashlib
        hash_data = {
            "question": self.question,
            "target_answer": self.target_answer,
            "estimated_answer": self.estimated_answer,
            "frozen": self.frozen,
            "token_budget": self.token_budget,
            "contract": {
                "question": self.contract.question,
                "anchors": [(a.anchor_id, a.surface, a.entity_type) for a in self.contract.anchors],
                "variables": [(v.variable_id, v.value_type) for v in self.contract.variables],
                "relations": [(r.relation_id, r.subject, r.predicate, r.object, r.direction) for r in self.contract.relations],
                "dependencies": list(self.contract.dependencies),
                "final_operation": self.contract.final_operation,
                "projection_variable": self.contract.projection_variable,
                "answer_type": self.contract.answer_type,
                "comparison_operator": self.contract.comparison_operator,
                "ambiguities": list(self.contract.ambiguities),
            },
            "estimate": {
                "answer": self.estimate.answer,
                "score": self.estimate.score,
                "candidates": list(self.estimate.candidates),
                "evidence_ids": list(self.estimate.evidence_ids),
                "fallback_used": self.estimate.fallback_used,
                "uncertainty": self.estimate.uncertainty,
            },
        }
        hash_input = json.dumps(hash_data, sort_keys=True)
        expected_hash = hashlib.sha256(hash_input.encode()).hexdigest()[:16]

        return self.freeze_hash == expected_hash


def normalize_text(value: object) -> str:
    return " ".join(re.findall(r"[A-Za-z0-9]+", str(value or ""))).strip().casefold()


def semantic_equivalent(left: object, right: object) -> bool:
    return bool(normalize_text(left)) and normalize_text(left) == normalize_text(right)


def validate_contract(contract: DependencyContract) -> list[str]:
    issues: list[str] = []
    anchor_ids = {item.anchor_id for item in contract.anchors}
    variable_ids = {item.variable_id for item in contract.variables}
    known_ids = anchor_ids | variable_ids
    relation_ids: set[str] = set()
    relation_count_by_subject: dict[str, int] = {}
    for relation in contract.relations:
        if relation.relation_id in relation_ids:
            issues.append(f"DUPLICATE_RELATION:{relation.relation_id}")
        relation_ids.add(relation.relation_id)
        relation_count_by_subject[relation.subject] = relation_count_by_subject.get(relation.subject, 0) + 1
        if relation.subject not in known_ids:
            issues.append(f"MISSING_SUBJECT:{relation.relation_id}:{relation.subject}")
        if relation.object not in known_ids:
            issues.append(f"MISSING_OBJECT:{relation.relation_id}:{relation.object}")
        if relation.direction not in {"FORWARD", "INVERSE"}:
            issues.append(f"BAD_DIRECTION:{relation.relation_id}")
    for source, target in contract.dependencies:
        if source not in relation_ids or target not in relation_ids:
            issues.append(f"BAD_DEPENDENCY:{source}->{target}")
    if not contract.projection_variable:
        issues.append("MISSING_PROJECTION_VARIABLE")
    if contract.final_operation in {"RELATION_COMPOSITION", "ENTITY_PROJECTION"}:
        if not any(relation.object == contract.projection_variable for relation in contract.relations):
            issues.append("PROJECTION_NOT_BOUND_BY_RELATION")
    return sorted(set(issues))


def execute_contract(contract: DependencyContract, bindings: CandidateBinding) -> dict[str, Any]:
    if validate_contract(contract):
        return {"valid": False, "derived": None, "issues": validate_contract(contract)}
    ordered = topo_order(contract)
    facts_by_relation: dict[str, dict[str, Any]] = {}
    for relation_id in ordered:
        relation = contract.relation_map[relation_id]
        fact = next((item for item in bindings.facts if str(item.get("relation_id")) == relation_id), None)
        if fact is None:
            return {"valid": False, "derived": None, "issues": [f"MISSING_FACT:{relation_id}"]}
        facts_by_relation[relation_id] = fact
    if contract.final_operation in {"RELATION_COMPOSITION", "ENTITY_PROJECTION"}:
        terminal = facts_by_relation[ordered[-1]] if ordered else {}
        derived = terminal.get("object")
        if contract.projection_variable and str(terminal.get("object_id")) != contract.projection_variable:
            return {"valid": False, "derived": None, "issues": ["TERMINAL_NOT_PROJECTED_VARIABLE"]}
    elif contract.final_operation in {"BOOLEAN_EQUALITY", "TEMPORAL_COMPARISON", "NUMERIC_COMPARISON"}:
        derived = project_comparison(contract, facts_by_relation, bindings.bindings)
    else:
        return {"valid": False, "derived": None, "issues": [f"UNSUPPORTED_OPERATION:{contract.final_operation}"]}
    return {"valid": derived is not None, "derived": str(derived or ""), "facts": facts_by_relation, "issues": []}


def topo_order(contract: DependencyContract) -> list[str]:
    relation_ids = {item.relation_id for item in contract.relations}
    indegree = {relation_id: 0 for relation_id in relation_ids}
    children: dict[str, list[str]] = {relation_id: [] for relation_id in relation_ids}
    for source, target in contract.dependencies:
        if source in relation_ids and target in relation_ids:
            indegree[target] += 1
            children[source].append(target)
    ready = sorted([item for item, degree in indegree.items() if degree == 0])
    ordered: list[str] = []
    while ready:
        current = ready.pop(0)
        ordered.append(current)
        for child in sorted(children.get(current, [])):
            indegree[child] -= 1
            if indegree[child] == 0:
                ready.append(child)
                ready.sort()
    if len(ordered) != len(relation_ids):
        return []
    return ordered


def project_comparison(
    contract: DependencyContract,
    facts_by_relation: dict[str, dict[str, Any]],
    bindings: dict[str, str],
) -> str | None:
    operands = [relation for relation in contract.relations if relation.predicate in {"value_of", "attribute_value", "birth_date", "death_date", "publication_date", "numeric_value"}]
    if len(operands) < 2:
        return None
    values = []
    selected_facts = []
    for relation in operands[:2]:
        fact = facts_by_relation.get(relation.relation_id)
        if fact is None:
            return None
        value = str(fact.get("object") or bindings.get(relation.object) or "")
        values.append(value)
        selected_facts.append(fact)
    if contract.final_operation == "BOOLEAN_EQUALITY":
        return "yes" if normalize_text(values[0]) == normalize_text(values[1]) else "no"
    if contract.final_operation == "TEMPORAL_COMPARISON":
        left = _parse_date(values[0])
        right = _parse_date(values[1])
        if left is None or right is None:
            return None
        operator = contract.comparison_operator.upper()
        if operator == "ARGMIN":
            choose_left = left <= right
        elif operator == "ARGMAX":
            choose_left = left >= right
        else:
            choose_left = left <= right
        winner = selected_facts[0] if choose_left else selected_facts[1]
        return _comparison_answer(contract, winner, bindings)
    if contract.final_operation == "NUMERIC_COMPARISON":
        left = _parse_number(values[0])
        right = _parse_number(values[1])
        if left is None or right is None:
            return None
        operator = contract.comparison_operator.upper()
        if operator == "ARGMIN":
            choose_left = left <= right
        elif operator == "ARGMAX":
            choose_left = left >= right
        else:
            choose_left = left <= right
        winner = selected_facts[0] if choose_left else selected_facts[1]
        return _comparison_answer(contract, winner, bindings)
    return None


def _parse_date(value: object) -> datetime.date | None:
    text = str(value or "").strip()
    for fmt in ("%Y-%m-%d", "%d %B %Y", "%B %d %Y", "%d %b %Y", "%b %d %Y"):
        try:
            return datetime.datetime.strptime(text, fmt).date()
        except ValueError:
            pass
    match = re.search(r"\b(\d{4})\b", text)
    return datetime.date(int(match.group(1)), 1, 1) if match else None


def _parse_number(value: object) -> float | None:
    match = re.search(r"[-+]?\d+(?:\.\d+)?", str(value or ""))
    return float(match.group(0)) if match else None


def _comparison_answer(contract: DependencyContract, fact: dict[str, Any], bindings: dict[str, str]) -> str | None:
    subject_id = str(fact.get("subject_id") or "")
    return str(bindings.get(subject_id) or fact.get("subject") or fact.get("object") or "") or None
