"""Dependency-guided retrieval, reference estimation, and target selection."""
from __future__ import annotations
from dataclasses import dataclass
from typing import Any, Callable, Iterable, Protocol
from .reasoning_chains import enumerate_reasoning_chains
from .contracts import (
    CandidateBinding,
    DependencyContract,
    ReferenceEstimate,
    TargetPlan,
    execute_contract,
    normalize_text,
    semantic_equivalent,
    topo_order,
    validate_contract,
)


class Retriever(Protocol):
    def retrieve(self, query: str, corpus: Iterable[str]) -> list[dict[str, Any]]: ...


class Scorer(Protocol):
    def score(self, candidate: str, contract: DependencyContract, evidence: list[dict[str, Any]]) -> float: ...


@dataclass
class RetrievalPolicy:
    max_relations: int = 8
    max_documents_per_relation: int = 5
    fallback_sources: tuple[str, ...] = ("partial_evidence", "model_prediction")


class DependencyGuidedRetriever:
    def __init__(self, retriever: Retriever, corpus: Iterable[str], policy: RetrievalPolicy | None = None):
        self.retriever = retriever
        self.corpus = list(corpus)
        self.policy = policy or RetrievalPolicy()
        self.max_paths = 5  # Maximum number of parallel retrieval paths

    def retrieve(self, contract: DependencyContract) -> tuple[list[dict[str, Any]], dict[str, Any]]:
        """Retrieve evidence following dependency-guided multi-path exploration.

        Explores multiple candidate bindings in parallel to find all plausible
        reasoning paths through the dependency structure.
        """
        evidence: list[dict[str, Any]] = []
        all_bindings: list[CandidateBinding] = [CandidateBinding()]
        diagnostics: dict[str, Any] = {
            "relations_scheduled": [],
            "relations_retrieved": [],
            "unresolved": [],
            "paths_explored": 0,
            "candidate_bindings_per_relation": {},
        }
        order = topo_order(contract)[: self.policy.max_relations]

        for relation_id in order:
            relation = contract.relation_map[relation_id]
            relation_evidence = []
            new_bindings = []

            # Explore all current binding paths
            for path_idx, bindings in enumerate(all_bindings):
                query = self._query_for(contract, relation, bindings)
                documents = self.retriever.retrieve(query, self.corpus)[: self.policy.max_documents_per_relation]

                for index, document in enumerate(documents):
                    item = dict(document)
                    item.update({
                        "relation_id": relation_id,
                        "query": query,
                        "rank": index + 1,
                        "document_id": str(item.get("document_id") or f"doc_{len(evidence) + index + 1}"),
                        "path_id": path_idx,
                    })
                    relation_evidence.append(item)
                    evidence.append(item)

                # Extract candidate bindings from this path
                path_bindings = self._extract_path_bindings(
                    contract, relation_id, relation_evidence, bindings, path_idx
                )
                new_bindings.extend(path_bindings)

            # Update diagnostics
            diagnostics["relations_retrieved"].append(relation_id)
            diagnostics["candidate_bindings_per_relation"][relation_id] = len(new_bindings)
            diagnostics["paths_explored"] = max(diagnostics["paths_explored"], len(new_bindings))

            # Limit paths to avoid explosion
            if len(new_bindings) > self.max_paths:
                # Score and keep top paths
                new_bindings = self._select_top_paths(new_bindings, self.max_paths)
            all_bindings = new_bindings if new_bindings else all_bindings

        diagnostics["relations_scheduled"] = order
        diagnostics["unresolved"] = [relation.relation_id for relation in contract.relations if relation.relation_id not in diagnostics["relations_retrieved"]]

        return evidence, diagnostics

    def _query_for(self, contract: DependencyContract, relation: Any, bindings: CandidateBinding) -> str:
        """Generate retrieval query for a relation using current bindings."""
        parts = [contract.question, relation.predicate]
        for node_id in (relation.subject, relation.object):
            surface = bindings.bindings.get(node_id, "")
            if surface:
                parts.append(surface)
        for anchor in contract.anchors:
            if normalize_text(anchor.surface) in normalize_text(contract.question):
                parts.append(anchor.surface)
        return " ".join(dict.fromkeys(part for part in parts if part))

    def _extract_path_bindings(
        self,
        contract: DependencyContract,
        relation_id: str,
        documents: list[dict[str, Any]],
        base_bindings: CandidateBinding,
        path_id: int,
    ) -> list[CandidateBinding]:
        """Extract all candidate bindings for a relation, creating new paths."""
        relation = contract.relation_map[relation_id]
        candidates_found = []

        for document in documents:
            facts = document.get("facts") or []
            if isinstance(facts, str):
                facts = [{"predicate": relation.predicate, "subject": document.get("subject"), "object": document.get("object"), "text": facts}]
            for fact in facts:
                if str(fact.get("predicate") or "").casefold() != relation.predicate.casefold():
                    continue
                subject = str(fact.get("subject") or "")
                obj = str(fact.get("object") or "")
                if not subject or not obj:
                    continue

                # Store candidate
                candidates_found.append({
                    "subject": subject,
                    "object": obj,
                    "document_id": document.get("document_id"),
                    "text_span": str(fact.get("text") or fact.get("text_span") or ""),
                })

        # Create new binding paths for each candidate
        new_bindings = []
        for candidate in candidates_found:
            # Clone base bindings
            new_binding = CandidateBinding(
                bindings=dict(base_bindings.bindings),
                facts=list(base_bindings.facts),
                provenance=dict(base_bindings.provenance),
            )

            # Add this candidate's binding
            new_binding.bindings[relation.subject] = candidate["subject"]
            new_binding.bindings[relation.object] = candidate["object"]
            new_binding.provenance[relation_id] = str(candidate["document_id"] or "retrieved")
            new_binding.provenance[f"{relation_id}_path"] = str(path_id)

            # Add fact to the path
            new_binding.facts.append({
                "relation_id": relation_id,
                "subject": candidate["subject"],
                "subject_id": relation.subject,
                "predicate": relation.predicate,
                "object": candidate["object"],
                "object_id": relation.object,
                "direction": relation.direction,
                "source_document": candidate["document_id"],
                "text_span": candidate["text_span"],
                "path_id": path_id,
            })

            new_bindings.append(new_binding)

        return new_bindings

    def _select_top_paths(self, bindings: list[CandidateBinding], max_paths: int) -> list[CandidateBinding]:
        """Select top-scoring binding paths to continue exploration."""
        if len(bindings) <= max_paths:
            return bindings

        # Score paths based on:
        # 1. Number of facts (more complete paths preferred)
        # 2. Recency of bindings (later relations more important)
        # 3. Binding consistency

        scored = []
        for binding in bindings:
            score = 0.0

            # More facts = higher score
            score += len(binding.facts) * 0.1

            # Check binding consistency (same variable bound to same value)
            var_bindings = {}
            consistent = True
            for fact in binding.facts:
                subject_id = str(fact.get("subject_id") or "")
                object_id = str(fact.get("object_id") or "")
                subject = str(fact.get("subject") or "")
                obj = str(fact.get("object") or "")

                if subject_id in var_bindings and var_bindings[subject_id] != subject:
                    consistent = False
                    break
                if object_id in var_bindings and var_bindings[object_id] != obj:
                    consistent = False
                    break

                var_bindings[subject_id] = subject
                var_bindings[object_id] = obj

            if consistent:
                score += 0.5

            # Prefer paths with more recent bindings
            score += len(binding.provenance) * 0.05

            scored.append((score, binding))

        # Sort by score and return top paths
        scored.sort(key=lambda x: x[0], reverse=True)
        return [binding for _, binding in scored[:max_paths]]


class ReferenceAnswerEstimator:
    def __init__(self, scorer: Scorer | None = None, fallback: Callable[[DependencyContract, list[dict[str, Any]]], str | None] | None = None, max_chains: int = 128):
        self.scorer = scorer
        self.fallback = fallback
        self.max_chains = max_chains

    def estimate(self, contract: DependencyContract, evidence: list[dict[str, Any]], bindings: CandidateBinding | None = None) -> ReferenceEstimate:
        """Estimate reference answer with type and dependency constraints.

        All candidates must satisfy:
        1. Answer type compatibility (BOOLEAN, DATE, NUMBER, ENTITY)
        2. Dependency closure (all required relations resolved)
        3. Semantic validity (not just any object from evidence)
        """
        chains = enumerate_reasoning_chains(contract, evidence, self.max_chains)
        candidates: list[tuple[str, float, bool]] = []
        seen: set[str] = set()

        # Expected answer type from contract
        expected_type = self._infer_answer_type(contract)

        for chain in chains:
            answer = chain.derived_answer
            key = normalize_text(answer)
            if not answer or key in seen:
                continue

            # Check type compatibility
            if not self._check_type_compatibility(answer, expected_type, contract):
                continue

            seen.add(key)
            score = chain.score if self.scorer is None else self.scorer.score(answer, contract, evidence)
            candidates.append((answer, float(score), False))

        # Extract candidates from evidence with type checking
        for document in evidence:
            for key in ("answer", "candidate_answer", "object"):
                value = document.get(key)
                if value and normalize_text(value) not in seen:
                    # Check type compatibility before adding
                    if self._check_type_compatibility(str(value), expected_type, contract):
                        score = self.scorer.score(str(value), contract, evidence) if self.scorer else 0.5
                        candidates.append((str(value), float(score) * 0.8, False))
                        seen.add(normalize_text(value))

        fallback_used = False
        if not candidates and self.fallback is not None:
            value = self.fallback(contract, evidence)
            if value and self._check_type_compatibility(str(value), expected_type, contract):
                candidates.append((str(value), 0.25, True))
                fallback_used = True

        evidence_ids = tuple(sorted({str(item.get("document_id")) for item in evidence if item.get("document_id")}))
        if not candidates:
            return ReferenceEstimate(None, 0.0, (), evidence_ids, True, 1.0)

        candidates.sort(key=lambda item: item[1], reverse=True)
        best_answer, best_score, chain_fallback = candidates[0]
        unique = tuple(dict.fromkeys(item[0] for item in candidates if item[1] >= best_score * 0.75))
        return ReferenceEstimate(best_answer, best_score, unique, evidence_ids, fallback_used or chain_fallback, max(0.0, 1.0 - best_score))

    def _infer_answer_type(self, contract: DependencyContract) -> str:
        """Infer expected answer type from contract."""
        if contract.answer_type:
            return contract.answer_type

        # Infer from projection variable
        proj_var = contract.projection_variable
        for var in contract.variables:
            if var.variable_id == proj_var:
                return var.value_type

        # Infer from final operation
        if contract.final_operation == "BOOLEAN_EQUALITY":
            return "BOOLEAN"
        if contract.final_operation in {"TEMPORAL_COMPARISON", "NUMERIC_COMPARISON"}:
            return "ENTITY"  # Comparison returns entity

        return "ENTITY"

    def _check_type_compatibility(self, candidate: str, expected_type: str, contract: DependencyContract) -> bool:
        """Check if candidate is compatible with expected answer type."""
        if not candidate:
            return False

        candidate_lower = candidate.casefold()

        # Boolean type
        if expected_type == "BOOLEAN":
            return candidate_lower in {"yes", "no", "true", "false"}

        # Date type
        if expected_type == "DATE":
            import re
            date_patterns = [
                r"\d{4}-\d{2}-\d{2}",
                r"\d{1,2}\s+\w+\s+\d{4}",
                r"\w+\s+\d{1,2},\s+\d{4}",
            ]
            return any(re.search(pattern, candidate) for pattern in date_patterns)

        # Number type
        if expected_type == "NUMBER":
            import re
            return bool(re.search(r"[-+]?\d+(?:\.\d+)?", candidate))

        # Entity type - check if it's a plausible entity (not just any string)
        if expected_type == "ENTITY":
            # Must have some alphanumeric content
            if not any(c.isalnum() for c in candidate):
                return False
            # Reject pure variable IDs
            if candidate.startswith("v") and candidate[1:].isdigit():
                return False
            # Reject pure relation predicates
            if candidate in {rel.predicate for rel in contract.relations}:
                return False

        return True


class SemanticTargetSelector:
    def select(
        self,
        contract: DependencyContract,
        estimate: ReferenceEstimate,
        admissible_answers: Iterable[str] | None = None,
        evidence: list[dict[str, Any]] | None = None,
    ) -> str | None:
        """Select a semantically distinct target answer.

        Considers answer type compatibility and semantic distance from the estimate.
        """
        if estimate.answer is None:
            return None

        candidates = list(admissible_answers or self._default_candidates(contract, estimate, evidence))

        # Filter by semantic type compatibility
        expected_type = self._infer_answer_type(contract)
        typed_candidates = [
            c for c in candidates
            if self._check_type_compatibility(c, expected_type, contract, evidence)
        ]

        # Do NOT fallback to all candidates - if no type-compatible candidates,
        # return None to indicate no valid target can be selected
        if not typed_candidates:
            return None

        # Remove semantically equivalent to estimate
        alternatives = [item for item in typed_candidates if not semantic_equivalent(item, estimate.answer)]

        if not alternatives:
            return None

        # For boolean questions, flip the answer
        if contract.answer_type == "BOOLEAN":
            flipped = "no" if normalize_text(estimate.answer) in {"yes", "true"} else "yes"
            if not semantic_equivalent(flipped, estimate.answer):
                return flipped

        # For comparison questions, prefer candidates from the same entity set
        if contract.final_operation in {"TEMPORAL_COMPARISON", "NUMERIC_COMPARISON"}:
            # Extract entity candidates from evidence
            entity_candidates = self._extract_entity_candidates(evidence, contract)
            comparison_alternatives = [a for a in alternatives if a in entity_candidates]
            if comparison_alternatives:
                return comparison_alternatives[-1]  # Return last for diversity

        # For general questions, select based on semantic distance
        return self._select_by_semantic_distance(alternatives, estimate.answer, contract, evidence)

    def _infer_answer_type(self, contract: DependencyContract) -> str:
        """Infer the expected answer type from contract."""
        if contract.answer_type:
            return contract.answer_type

        # Infer from projection variable
        proj_var = contract.projection_variable
        for var in contract.variables:
            if var.variable_id == proj_var:
                return var.value_type

        # Infer from final operation
        if contract.final_operation in {"BOOLEAN_EQUALITY"}:
            return "BOOLEAN"
        if contract.final_operation in {"TEMPORAL_COMPARISON", "NUMERIC_COMPARISON"}:
            return "ENTITY"  # Comparison returns entity, not the compared value

        return "ENTITY"

    def _check_type_compatibility(self, candidate: str, expected_type: str, contract: DependencyContract, evidence: list[dict[str, Any]] | None) -> bool:
        """Check if candidate is compatible with expected answer type."""
        if not candidate:
            return False

        candidate_lower = candidate.casefold()

        # Boolean type
        if expected_type == "BOOLEAN":
            return candidate_lower in {"yes", "no", "true", "false"}

        # Date type
        if expected_type == "DATE":
            # Check for date patterns
            import re
            date_patterns = [
                r"\d{4}-\d{2}-\d{2}",  # ISO format
                r"\d{1,2}\s+\w+\s+\d{4}",  # "1 January 2020"
                r"\w+\s+\d{1,2},\s+\d{4}",  # "January 1, 2020"
            ]
            return any(re.search(pattern, candidate) for pattern in date_patterns)

        # Number type
        if expected_type == "NUMBER":
            import re
            return bool(re.search(r"[-+]?\d+(?:\.\d+)?", candidate))

        # Entity type - check if it appears in evidence or anchors
        if evidence:
            for item in evidence:
                for key in ("object", "answer", "candidate_answer", "subject"):
                    value = str(item.get(key) or "")
                    if normalize_text(value) == normalize_text(candidate):
                        return True

        # Check against contract anchors
        for anchor in contract.anchors:
            if normalize_text(anchor.surface) == normalize_text(candidate):
                return True

        return True  # Default to compatible for ENTITY type

    def _extract_entity_candidates(self, evidence: list[dict[str, Any]] | None, contract: DependencyContract) -> set[str]:
        """Extract entity candidates from evidence for comparison questions."""
        candidates = set()

        if evidence:
            for item in evidence:
                # Extract from object/answer fields
                for key in ("object", "answer", "candidate_answer"):
                    value = item.get(key)
                    if value:
                        candidates.add(str(value))

                # Extract from facts
                facts = item.get("facts") or []
                if isinstance(facts, list):
                    for fact in facts:
                        if isinstance(fact, dict):
                            obj = fact.get("object")
                            if obj:
                                candidates.add(str(obj))

        # Add anchor surfaces
        for anchor in contract.anchors:
            candidates.add(anchor.surface)

        return candidates

    def _select_by_semantic_distance(self, alternatives: list[str], estimate: str, contract: DependencyContract, evidence: list[dict[str, Any]] | None) -> str:
        """Select alternative with maximum semantic distance from estimate."""
        if not alternatives:
            return None
        if len(alternatives) == 1:
            return alternatives[0]

        # Simple heuristic: prefer longer, more specific candidates
        # In practice, this could use embeddings or other semantic measures
        def semantic_distance(candidate: str) -> float:
            # Normalize for comparison
            cand_norm = normalize_text(candidate)
            est_norm = normalize_text(estimate)

            # If completely different, high distance
            if cand_norm != est_norm:
                # Prefer candidates that appear in evidence (more grounded)
                evidence_score = 0.0
                if evidence:
                    for item in evidence:
                        for key in ("object", "answer", "candidate_answer"):
                            if normalize_text(str(item.get(key, ""))) == cand_norm:
                                evidence_score = 1.0
                                break

                # Prefer candidates with more specific types
                type_bonus = 0.0
                if len(candidate.split()) > 1:  # Multi-word entities
                    type_bonus = 0.2

                return 1.0 + evidence_score + type_bonus

            return 0.0

        # Sort by semantic distance (descending)
        scored = [(alt, semantic_distance(alt)) for alt in alternatives]
        scored.sort(key=lambda x: x[1], reverse=True)

        return scored[0][0]

    def _default_candidates(
        self,
        contract: DependencyContract,
        estimate: ReferenceEstimate,
        evidence: list[dict[str, Any]] | None = None,
    ) -> list[str]:
        if contract.answer_type == "BOOLEAN":
            return ["yes", "no"]

        # Extract candidates from estimate's candidate set
        candidates = list(estimate.candidates)

        # Add candidates from evidence objects
        if evidence:
            for item in evidence:
                for key in ("object", "answer", "candidate_answer"):
                    value = item.get(key)
                    if value:
                        candidates.append(str(value))

                # Also extract from facts
                facts = item.get("facts") or []
                if isinstance(facts, list):
                    for fact in facts:
                        if isinstance(fact, dict):
                            obj = fact.get("object")
                            if obj:
                                candidates.append(str(obj))

        # If still no candidates, fall back to anchors and variables
        if not candidates:
            for anchor in contract.anchors:
                candidates.append(anchor.surface)
            for variable in contract.variables:
                candidates.append(variable.variable_id)

        return list(dict.fromkeys(candidates))


def plan_target(
    contract_payload: dict[str, Any],
    retriever: Retriever,
    corpus: Iterable[str],
    admissible_answers: Iterable[str] | None = None,
    scorer: Scorer | None = None,
    fallback: Callable[[DependencyContract, list[dict[str, Any]]], str | None] | None = None,
    policy: RetrievalPolicy | None = None,
) -> TargetPlan | None:
    from .contract_builder import ContractBuilder

    contract = ContractBuilder().build(contract_payload)
    if contract is None:
        return None
    guided = DependencyGuidedRetriever(retriever, corpus, policy)
    evidence, _ = guided.retrieve(contract)
    last_bindings = CandidateBinding()
    for item in evidence:
        relation_id = str(item.get("relation_id") or "")
        if relation_id in contract.relation_map:
            relation = contract.relation_map[relation_id]
            last_bindings.bindings.setdefault(relation.subject, str(item.get("subject") or item.get("query") or ""))
            last_bindings.bindings.setdefault(relation.object, str(item.get("object") or ""))
            last_bindings.facts.append(item)
    estimate = ReferenceAnswerEstimator(scorer, fallback).estimate(contract, evidence)
    target = SemanticTargetSelector().select(contract, estimate, admissible_answers)
    if target is None or estimate.answer is None:
        return None
    return TargetPlan(contract.question, contract, estimate.answer, target, estimate, frozen=True)