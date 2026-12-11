"""Candidate reasoning-chain enumeration for dependency contracts."""
from __future__ import annotations
from dataclasses import dataclass
from itertools import product
from typing import Any
from .contracts import CandidateBinding, DependencyContract, execute_contract, topo_order


@dataclass(frozen=True)
class ReasoningChain:
    chain_id: str
    facts: tuple[dict[str, Any], ...]
    derived_answer: str
    score: float
    provenance: tuple[str, ...] = ()


def collect_relation_candidates(evidence: list[dict[str, Any]], contract: DependencyContract) -> dict[str, list[dict[str, Any]]]:
    candidates: dict[str, list[dict[str, Any]]] = {relation.relation_id: [] for relation in contract.relations}
    for item in evidence:
        relation_id = str(item.get("relation_id") or "")
        if relation_id not in candidates:
            continue
        relation = contract.relation_map[relation_id]
        raw_facts = item.get("facts")
        if isinstance(raw_facts, list) and raw_facts:
            for fact in raw_facts:
                normalized = _normalize_fact(fact, relation_id, relation, item)
                if normalized is not None:
                    candidates[relation_id].append(normalized)
        else:
            normalized = _normalize_fact(item, relation_id, relation, item)
            if normalized is not None:
                candidates[relation_id].append(normalized)
    return {key: _deduplicate(value) for key, value in candidates.items()}


def enumerate_reasoning_chains(
    contract: DependencyContract,
    evidence: list[dict[str, Any]],
    max_chains: int = 128,
) -> list[ReasoningChain]:
    """Enumerate reasoning chains with cross-step entity binding validation.

    This implementation validates that intermediate variable bindings are
    consistent across reasoning steps, ensuring that entity references
    propagate correctly through the dependency chain.
    """
    relation_candidates = collect_relation_candidates(evidence, contract)
    ordered = topo_order(contract)
    if not ordered:
        return []

    # Build dependency graph for validation
    dependencies = _build_dependency_map(contract)

    # Enumerate combinations with binding validation
    domains = [relation_candidates.get(relation_id, []) for relation_id in ordered]
    if any(not domain for domain in domains):
        return []

    chains: list[ReasoningChain] = []
    for selections in product(*domains):
        facts = [dict(item) for item in selections]

        # Validate cross-step entity bindings
        if not _validate_cross_step_bindings(contract, facts, ordered, dependencies):
            continue

        bindings = CandidateBinding(
            bindings=_bindings_from_facts(contract, facts),
            facts=facts,
            provenance={str(fact.get("relation_id")): str(fact.get("source_document") or "retrieved") for fact in facts},
        )
        execution = execute_contract(contract, bindings)
        if not execution.get("valid") or not execution.get("derived"):
            continue

        score = _chain_score(contract, facts, execution["derived"])
        chains.append(ReasoningChain(
            f"chain_{len(chains)}",
            tuple(facts),
            str(execution["derived"]),
            score,
            tuple(str(fact.get("source_document") or "") for fact in facts),
        ))
        if len(chains) >= max_chains:
            break

    chains.sort(key=lambda item: item.score, reverse=True)
    return chains


def _build_dependency_map(contract: DependencyContract) -> dict[str, set[str]]:
    """Build map of relation_id -> set of relations it depends on."""
    dep_map: dict[str, set[str]] = {rel.relation_id: set() for rel in contract.relations}
    for source, target in contract.dependencies:
        if target in dep_map:
            dep_map[target].add(source)
    return dep_map


def _validate_cross_step_bindings(
    contract: DependencyContract,
    facts: list[dict[str, Any]],
    ordered: list[str],
    dependencies: dict[str, set[str]],
) -> bool:
    """Validate that entity bindings are consistent across reasoning steps.

    For each relation, check that:
    1. If it depends on previous relations, the output of those relations
       matches the input bindings of this relation
    2. Entity references are consistent (same entity mentioned in multiple facts)
    """
    # Build fact lookup by relation_id
    fact_by_relation = {fact.get("relation_id"): fact for fact in facts}

    # Track bindings through the chain
    bindings: dict[str, str] = {}

    # Initialize with anchor bindings
    for anchor in contract.anchors:
        bindings[anchor.anchor_id] = anchor.surface

    # Process relations in topological order
    for relation_id in ordered:
        relation = contract.relation_map[relation_id]
        fact = fact_by_relation.get(relation_id)

        if fact is None:
            return False

        # Check subject binding consistency
        subject_id = relation.subject
        subject_value = str(fact.get("subject") or "")

        if subject_id in bindings:
            # This subject should match previous binding
            if bindings[subject_id] != subject_value:
                return False
        else:
            bindings[subject_id] = subject_value

        # Check object binding consistency
        object_id = relation.object
        object_value = str(fact.get("object") or "")

        if object_id in bindings:
            # This object should match previous binding
            if bindings[object_id] != object_value:
                return False
        else:
            bindings[object_id] = object_value

        # Validate dependencies: check that this relation's inputs
        # are satisfied by previous relations' outputs
        for dep_rel_id in dependencies.get(relation_id, set()):
            dep_fact = fact_by_relation.get(dep_rel_id)
            if dep_fact is None:
                return False

            # The dependency relation's object should match
            # this relation's subject (or be bound to it)
            dep_object = str(dep_fact.get("object") or "")
            if subject_value != dep_object and bindings.get(subject_id) != dep_object:
                # Allow if they're different representations of same entity
                # (e.g., "Person A" vs "A")
                if not _entities_equivalent(subject_value, dep_object):
                    return False

    return True


def _entities_equivalent(entity1: str, entity2: str) -> bool:
    """Check if two entity strings are equivalent (case-insensitive, normalized)."""
    from .contracts import normalize_text
    return normalize_text(entity1) == normalize_text(entity2)


def _normalize_fact(fact: dict[str, Any], relation_id: str, relation: Any, document: dict[str, Any]) -> dict[str, Any] | None:
    predicate = str(fact.get("predicate") or relation.predicate)
    if predicate.casefold() != relation.predicate.casefold():
        return None
    subject = str(fact.get("subject") or document.get("subject") or "")
    obj = str(fact.get("object") or document.get("object") or document.get("answer") or document.get("candidate_answer") or "")
    if not subject or not obj:
        return None
    return {
        "relation_id": relation_id,
        "subject": subject,
        "subject_id": relation.subject,
        "predicate": relation.predicate,
        "object": obj,
        "object_id": relation.object,
        "direction": relation.direction,
        "source_document": document.get("document_id"),
        "text_span": str(fact.get("text_span") or fact.get("text") or document.get("text") or ""),
    }


def _deduplicate(items: list[dict[str, Any]]) -> list[dict[str, Any]]:
    seen = set()
    output = []
    for item in items:
        key = (item.get("relation_id"), item.get("subject"), item.get("predicate"), item.get("object"), item.get("source_document"))
        if key in seen:
            continue
        seen.add(key)
        output.append(item)
    return output


def _bindings_from_facts(contract: DependencyContract, facts: list[dict[str, Any]]) -> dict[str, str]:
    bindings: dict[str, str] = {anchor.anchor_id: anchor.surface for anchor in contract.anchors}
    for fact in facts:
        bindings[str(fact.get("subject_id"))] = str(fact.get("subject"))
        bindings[str(fact.get("object_id"))] = str(fact.get("object"))
    return bindings


def _chain_score(contract: DependencyContract, facts: list[dict[str, Any]], derived: str) -> float:
    coverage = len({str(fact.get("relation_id")) for fact in facts}) / max(1, len(contract.relations))
    span_support = sum(1 for fact in facts if str(fact.get("text_span") or "").strip()) / max(1, len(facts))
    anchor_support = sum(1 for anchor in contract.anchors if str(anchor.surface).casefold() in " ".join(str(fact.get("text_span") or "") for fact in facts).casefold()) / max(1, len(contract.anchors))
    return 0.6 * coverage + 0.25 * span_support + 0.15 * anchor_support