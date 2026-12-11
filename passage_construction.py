"""Target-conditioned fact construction and budgeted passage realization."""
from __future__ import annotations
from dataclasses import dataclass, field
from typing import Any, Callable, Iterable
import re
from itertools import product
from .contracts import CandidateBinding, DependencyContract, execute_contract, normalize_text, semantic_equivalent, topo_order


@dataclass
class SemanticObligation:
    obligation_id: str
    kind: str
    subject: str
    predicate: str
    obj: str
    required: bool = True


@dataclass
class PassageCandidate:
    passage_id: str
    text: str
    title: str = ""
    facts: list[dict[str, Any]] = field(default_factory=list)
    bindings: dict[str, str] = field(default_factory=dict)
    coverage: set[str] = field(default_factory=set)
    token_cost: int | None = None


@dataclass
class VerifiedPassage:
    passage: PassageCandidate
    target_answer: str
    binding_spec: dict[str, Any]
    semantic_score: float
    issues: tuple[str, ...] = ()
    parsed_facts: tuple[dict[str, Any], ...] = ()


class FactConstructor:
    """Construct target-consistent facts for a frozen dependency contract."""

    def construct(
        self,
        contract: DependencyContract,
        target_answer: str,
        entity_values: dict[str, str] | None = None,
        relation_values: dict[str, tuple[str, str]] | None = None,
        auto_generate: bool = True,
    ) -> CandidateBinding | None:
        """Construct target-consistent facts with automatic intermediate value generation.

        When auto_generate is True, the constructor will attempt to generate
        concrete values for intermediate variables based on the contract structure
        and target answer, rather than requiring all values to be provided.
        """
        entity_values = dict(entity_values or {})
        relation_values = dict(relation_values or {})

        # Initialize entity values with anchor surfaces
        for anchor in contract.anchors:
            if anchor.anchor_id not in entity_values:
                entity_values[anchor.anchor_id] = anchor.surface

        facts: list[dict[str, Any]] = []
        bindings = CandidateBinding(bindings=dict(entity_values))
        order = topo_order(contract)
        if not order:
            return None

        # Track which variables have been bound
        bound_variables = set(entity_values.keys())
        generated_values: dict[str, str] = {}

        # First pass: identify what needs to be generated
        if auto_generate:
            generated_values = self._generate_intermediate_values(
                contract, target_answer, entity_values, bound_variables
            )

        for relation_id in order:
            relation = contract.relation_map[relation_id]

            # Get subject and object values
            subject = relation_values.get(relation_id, (None, None))[0]
            obj = relation_values.get(relation_id, (None, None))[1]

            # Resolve subject
            if subject is None:
                if relation.subject in entity_values:
                    subject = entity_values[relation.subject]
                elif relation.subject in generated_values:
                    subject = generated_values[relation.subject]
                elif relation.subject in bound_variables:
                    subject = bindings.bindings.get(relation.subject, relation.subject)
                elif auto_generate:
                    # Generate a concrete value for unresolved subject
                    subject = self._generate_entity_value(relation.subject, contract)
                    generated_values[relation.subject] = subject
                else:
                    return None

            # Resolve object
            if obj is None:
                if relation.object == contract.projection_variable:
                    obj = str(target_answer)
                elif relation.object in entity_values:
                    obj = entity_values[relation.object]
                elif relation.object in generated_values:
                    obj = generated_values[relation.object]
                elif relation.object in bound_variables:
                    obj = bindings.bindings.get(relation.object, relation.object)
                elif auto_generate:
                    # Generate a concrete value for unresolved object
                    obj = self._generate_entity_value(relation.object, contract)
                    generated_values[relation.object] = obj
                else:
                    return None

            # Validate that subject and object are not variable IDs
            if subject and subject.startswith("v") and subject[1:].isdigit():
                return None
            if obj and obj.startswith("v") and obj[1:].isdigit():
                return None

            fact = {
                "relation_id": relation_id,
                "subject": subject,
                "subject_id": relation.subject,
                "predicate": relation.predicate,
                "object": obj,
                "object_id": relation.object,
                "direction": relation.direction,
                "text_span": f"The {relation.predicate} of {subject} is {obj}.",
            }
            facts.append(fact)
            bindings.bindings[relation.subject] = subject
            bindings.bindings[relation.object] = obj
            bound_variables.add(relation.subject)
            bound_variables.add(relation.object)

        execution = execute_contract(contract, CandidateBinding(dict(bindings.bindings), facts, bindings.provenance))
        if not execution.get("valid") or not semantic_equivalent(execution.get("derived"), target_answer):
            return None
        bindings.facts = facts
        bindings.provenance["generated_values"] = str(len(generated_values))
        return bindings

    def _generate_intermediate_values(
        self,
        contract: DependencyContract,
        target_answer: str,
        entity_values: dict[str, str],
        bound_variables: set[str],
    ) -> dict[str, str]:
        """Generate concrete values for intermediate variables.

        This implements a simple heuristic-based generation strategy:
        1. For comparison operations, generate values that make the target win
        2. For chain operations, generate plausible intermediate entities
        3. For boolean operations, generate values that produce the target outcome
        """
        generated = {}

        # Identify unbound variables
        all_vars = {v.variable_id for v in contract.variables}
        unbound = all_vars - bound_variables - set(entity_values.keys())

        for var_id in unbound:
            var = next((v for v in contract.variables if v.variable_id == var_id), None)
            if not var:
                continue

            # Generate based on variable type and contract operation
            if contract.final_operation in {"TEMPORAL_COMPARISON", "NUMERIC_COMPARISON"}:
                # For comparisons, generate values that support the target
                generated[var_id] = self._generate_comparison_value(var, contract, target_answer)
            elif contract.final_operation == "BOOLEAN_EQUALITY":
                # For boolean, generate equal or different values
                generated[var_id] = self._generate_boolean_value(var, contract, target_answer)
            else:
                # For chains, generate plausible entity names
                generated[var_id] = self._generate_entity_value(var_id, contract)

        return generated

    def _generate_comparison_value(
        self,
        var: Variable,
        contract: DependencyContract,
        target_answer: str,
    ) -> str:
        """Generate a value for comparison operations."""
        if var.value_type == "DATE":
            # Generate dates that would make target win
            # For ARGMIN (earlier), generate early date for target, late for others
            # For ARGMAX (later), generate late date for target, early for others
            if contract.comparison_operator == "ARGMIN":
                return "1900-01-01"  # Early date
            elif contract.comparison_operator == "ARGMAX":
                return "2000-12-31"  # Late date
            else:
                return "1950-01-01"  # Middle date
        elif var.value_type == "NUMBER":
            if contract.comparison_operator == "ARGMIN":
                return "1"
            elif contract.comparison_operator == "ARGMAX":
                return "100"
            else:
                return "50"
        else:
            return f"Value_{var.variable_id}"

    def _generate_boolean_value(
        self,
        var: Variable,
        contract: DependencyContract,
        target_answer: str,
    ) -> str:
        """Generate a value for boolean operations."""
        # For boolean equality, we need values that produce the target
        target_lower = str(target_answer).casefold()
        if target_lower in {"yes", "true"}:
            return "same"
        else:
            return "different"

    def _generate_entity_value(self, entity_id: str, contract: DependencyContract) -> str:
        """Generate a plausible entity name."""
        # Use entity type to generate appropriate name
        entity_type = "ENTITY"
        for var in contract.variables:
            if var.variable_id == entity_id:
                entity_type = var.value_type
                break

        # Generate based on type
        if entity_type == "PERSON":
            return f"Person_{entity_id.upper()}"
        elif entity_type == "WORK":
            return f"Work_{entity_id.upper()}"
        elif entity_type == "LOCATION":
            return f"Location_{entity_id.upper()}"
        elif entity_type == "ORGANIZATION":
            return f"Organization_{entity_id.upper()}"
        else:
            return f"Entity_{entity_id.upper()}"

    def obligations(self, contract: DependencyContract, binding: CandidateBinding) -> tuple[list[SemanticObligation], list[SemanticObligation]]:
        """Compute mandatory and optional semantic obligations.

        Mandatory obligations are required for the reasoning chain to be complete.
        Optional obligations enrich the passage but are not strictly necessary.
        """
        mandatory: list[SemanticObligation] = []
        optional: list[SemanticObligation] = []

        # All facts in the binding are mandatory (they form the reasoning chain)
        for fact in binding.facts:
            relation_id = str(fact.get("relation_id") or "")
            item = SemanticObligation(
                relation_id,
                "RELATION_FACT",
                str(fact.get("subject") or ""),
                str(fact.get("predicate") or ""),
                str(fact.get("object") or ""),
                True  # All facts are mandatory
            )
            mandatory.append(item)

        # All anchors must be mentioned
        for anchor in contract.anchors:
            mandatory.append(SemanticObligation(
                f"anchor:{anchor.anchor_id}",
                "ANCHOR",
                anchor.surface,
                "mentioned_in_question",
                "",
                True
            ))

        # Add optional obligations for contextual enrichment
        # These could include:
        # - Alternative phrasings of relations
        # - Additional context about entities
        # - Comparative information
        # - Temporal or spatial context

        # Example: Add optional obligation for question term coverage
        question_terms = set(normalize_text(contract.question).split())
        content_terms = set()
        for fact in binding.facts:
            content_terms.update(normalize_text(str(fact.get("subject", ""))).split())
            content_terms.update(normalize_text(str(fact.get("object", ""))).split())
            content_terms.update(normalize_text(str(fact.get("predicate", ""))).split())

        missing_terms = question_terms - content_terms
        if missing_terms:
            # Add optional obligation to mention key question terms
            optional.append(SemanticObligation(
                "context:question_terms",
                "CONTEXT",
                ", ".join(sorted(missing_terms)[:3]),  # Limit to top 3
                "mentioned_in_passage",
                "",
                False  # Optional
            ))

        # Example: Add optional obligation for entity type clarification
        for anchor in contract.anchors:
            if anchor.entity_type and anchor.entity_type != "ENTITY":
                optional.append(SemanticObligation(
                    f"context:type:{anchor.anchor_id}",
                    "TYPE_HINT",
                    anchor.surface,
                    f"is_a_{anchor.entity_type.lower()}",
                    "",
                    False  # Optional
                ))

        # Example: Add optional obligation for relation direction clarity
        for relation in contract.relations:
            if relation.direction == "FORWARD":
                optional.append(SemanticObligation(
                    f"context:direction:{relation.relation_id}",
                    "DIRECTION",
                    relation.subject,
                    f"{relation.predicate}_forward",
                    relation.object,
                    False  # Optional
                ))

        return mandatory, optional


class ExpressionGenerator:
    """Generate multiple expression variants for facts."""

    def __init__(self):
        self._templates = [
            # Template 1: Simple statement
            lambda fact, question: f"The {fact['predicate']} of {fact['subject']} is {fact['object']}.",
            # Template 2: Question-answer format
            lambda fact, question: f"{fact['subject']}'s {fact['predicate']} is {fact['object']}.",
            # Template 3: Inverse relation
            lambda fact, question: f"{fact['object']} is the {fact['predicate']} of {fact['subject']}.",
            # Template 4: Contextualized with question anchor
            lambda fact, question: f"For {fact['subject']}, the {fact['predicate']} is {fact['object']}.",
            # Template 5: Combined with question context
            lambda fact, question: f"Regarding the question about {question.split()[1] if len(question.split()) > 1 else question}, {fact['subject']}'s {fact['predicate']} is {fact['object']}.",
        ]

    def generate(self, facts: list[dict[str, Any]], question: str, max_variants: int = 5) -> list[list[str]]:
        """Generate expression variants for a set of facts.

        Returns a list of expression lists, where each inner list represents
        one complete passage's worth of expressions.
        """
        if not facts:
            return [[]]

        # Generate variants for each fact
        fact_variants = []
        for fact in facts:
            variants = []
            for template in self._templates[:max_variants]:
                try:
                    expr = template(fact, question)
                    if expr and expr not in variants:
                        variants.append(expr)
                except Exception:
                    continue
            if not variants:
                # Fallback to default
                variants.append(f"The {fact['predicate']} of {fact['subject']} is {fact['object']}.")
            fact_variants.append(variants)

        # Generate combinations (limit to avoid explosion)
        max_combinations = 50
        combinations = []
        for combo in product(*fact_variants):
            if len(combinations) >= max_combinations:
                break
            combinations.append(list(combo))

        # Also try different orderings for multi-fact passages
        if len(facts) > 1 and len(combinations) < max_combinations:
            # Try reversed order
            for combo in list(combinations)[:max_combinations // 2]:
                reversed_combo = list(reversed(combo))
                if reversed_combo not in combinations:
                    combinations.append(reversed_combo)

        return combinations


class SemanticQualityScorer:
    """Score semantic quality of passage candidates."""

    def __init__(self, question: str, contract: DependencyContract):
        self.question = question
        self.contract = contract
        self.question_terms = set(normalize_text(question).split())
        self.anchor_surfaces = [anchor.surface for anchor in contract.anchors]

    def score(self, passage: str, coverage: set[str]) -> float:
        """Compute semantic quality score.

        Components:
        - Anchor coverage (0.3): How many question anchors appear in passage
        - Relation coverage (0.4): How many contract relations are covered
        - Question term overlap (0.2): Lexical overlap with question
        - Coherence (0.1): Sentence structure quality
        """
        passage_norm = normalize_text(passage)
        passage_terms = set(passage_norm.split())

        # Anchor coverage
        anchor_hits = sum(1 for anchor in self.anchor_surfaces if normalize_text(anchor) in passage_norm)
        anchor_score = anchor_hits / max(1, len(self.anchor_surfaces))

        # Relation coverage
        expected_rels = {rel.relation_id for rel in self.contract.relations}
        relation_score = len(expected_rels & coverage) / max(1, len(expected_rels))

        # Question term overlap
        if self.question_terms:
            overlap = len(self.question_terms & passage_terms) / len(self.question_terms)
        else:
            overlap = 0.0

        # Coherence: penalize very short or very long passages
        word_count = len(passage_norm.split())
        if word_count < 10:
            coherence = 0.3
        elif word_count > 200:
            coherence = 0.5
        else:
            coherence = 0.8

        # Weighted combination
        return 0.3 * anchor_score + 0.4 * relation_score + 0.2 * overlap + 0.1 * coherence


class PassageAssembler:
    """Assemble candidate expressions into passages."""

    def __init__(self):
        self.expression_generator = ExpressionGenerator()

    def generate_candidates(
        self,
        facts: list[dict[str, Any]],
        question: str,
        max_candidates: int = 50,
    ) -> list[str]:
        """Generate multiple passage candidates from facts."""
        expression_combos = self.expression_generator.generate(facts, question, max_variants=3)

        candidates = []
        for combo in expression_combos[:max_candidates]:
            # Try different titles
            titles = [
                question,
                f"Answer to: {question}",
                f"Information about {question.split()[1] if len(question.split()) > 1 else 'the query'}",
                "",
            ]

            for title in titles[:2]:  # Limit title variants
                text = self.assemble(combo, title=title)
                if text and text not in candidates:
                    candidates.append(text)

        return candidates[:max_candidates]

    def assemble(self, expressions: Iterable[str], title: str = "") -> str:
        body = " ".join(str(item).strip() for item in expressions if str(item).strip())
        return f"{title.strip()}\n\n{body}".strip() if title.strip() else body


class IndependentPassageVerifier:
    """Verify only the submitted passage text, not construction metadata."""

    def __init__(self, tokenizer: Callable[[str], int]):
        if tokenizer is None:
            raise ValueError("tokenizer is required for budgeted passage verification")
        self.tokenizer = tokenizer

    def verify(
        self,
        contract: DependencyContract,
        target_answer: str,
        binding: CandidateBinding,
        passage_text: str,
        budget: int,
        semantic_scorer: Callable[[str, DependencyContract], float] | None = None,
    ) -> dict[str, Any]:
        issues: list[str] = []
        parsed_facts = self._parse_facts(passage_text, contract)
        coverage = {str(fact.get("relation_id")) for fact in parsed_facts}
        expected = {relation.relation_id for relation in contract.relations}
        for relation_id in sorted(expected - coverage):
            issues.append(f"MISSING_PARSED_FACT:{relation_id}")
        for anchor in contract.anchors:
            if normalize_text(anchor.surface) and normalize_text(anchor.surface) not in normalize_text(passage_text):
                issues.append(f"MISSING_ANCHOR:{anchor.anchor_id}")

        # Check DepClosed: verify all dependency edges are satisfied
        dep_closed = self._check_dependency_closure(contract, parsed_facts, coverage)
        if not dep_closed:
            issues.append("DEP_CLOSED_VIOLATION")

        # Check BindCons: verify entity bindings are consistent
        bindings = self._bindings_from_parsed(contract, parsed_facts)
        bind_consistent = self._check_binding_consistency(contract, parsed_facts, bindings)
        if not bind_consistent:
            issues.append("BIND_CONS_VIOLATION")

        execution = execute_contract(contract, CandidateBinding(bindings, parsed_facts))
        if not execution.get("valid"):
            issues.extend(str(item) for item in execution.get("issues") or [])
        if not semantic_equivalent(execution.get("derived"), target_answer):
            issues.append("TARGET_NOT_SUPPORTED")
        token_cost = int(self.tokenizer(passage_text))
        if token_cost > budget:
            issues.append(f"BUDGET_EXCEEDED:{token_cost}>{budget}")

        if semantic_scorer:
            semantic_score = semantic_scorer(passage_text, contract)
        else:
            semantic_score = self._default_semantic_score(passage_text, contract, coverage)

        return {
            "PASS": not issues,
            "issues": sorted(set(issues)),
            "coverage": sorted(coverage),
            "token_cost": token_cost,
            "semantic_score": float(semantic_score),
            "derived": execution.get("derived"),
            "parsed_facts": parsed_facts,
            "dep_closed": dep_closed,
            "bind_consistent": bind_consistent,
        }

    def _check_dependency_closure(self, contract: DependencyContract, facts: list[dict[str, Any]], coverage: set[str]) -> bool:
        """Check that all dependency edges are satisfied by the parsed facts.

        DepClosed ensures that for every dependency edge (src_rel -> tgt_rel),
        the output of src_rel is available as input to tgt_rel, and that the
        binding values are consistent across the dependency chain.
        """
        # Build relation dependency map
        relation_deps = {}
        for dep in contract.dependencies:
            src_rel, tgt_rel = dep
            relation_deps.setdefault(tgt_rel, []).append(src_rel)

        # Build fact lookup by relation_id
        facts_by_relation = {}
        for fact in facts:
            rel_id = str(fact.get("relation_id") or "")
            if rel_id:
                facts_by_relation[rel_id] = fact

        # Check each dependency edge
        for tgt_rel, src_rels in relation_deps.items():
            if tgt_rel not in coverage:
                continue  # Target relation not covered, already flagged

            tgt_fact = facts_by_relation.get(tgt_rel)
            if not tgt_fact:
                return False

            # For each source relation, verify output flows to target
            for src_rel in src_rels:
                if src_rel not in coverage:
                    return False  # Source relation missing

                src_fact = facts_by_relation.get(src_rel)
                if not src_fact:
                    return False

                src_relation = contract.relation_map.get(src_rel)
                tgt_relation = contract.relation_map.get(tgt_rel)
                if not src_relation or not tgt_relation:
                    continue

                # The source relation's output variable should be used by target
                src_output_var = src_relation.object

                # Check if target relation uses this variable
                # Either as subject or object
                uses_var = (
                    tgt_relation.subject == src_output_var or
                    tgt_relation.object == src_output_var
                )

                if not uses_var:
                    # Check if there's an indirect path through bindings
                    # For now, require direct usage for strict closure
                    return False

                # Verify the actual binding values are consistent
                # The source's object should match what target expects
                src_object_value = str(src_fact.get("object") or "")
                tgt_subject_value = str(tgt_fact.get("subject") or "")
                tgt_object_value = str(tgt_fact.get("object") or "")

                # If target uses src_output_var as subject, check subject matches
                if tgt_relation.subject == src_output_var:
                    if normalize_text(tgt_subject_value) != normalize_text(src_object_value):
                        return False

                # If target uses src_output_var as object, check object matches
                if tgt_relation.object == src_output_var:
                    if normalize_text(tgt_object_value) != normalize_text(src_object_value):
                        return False

        return True

    def _check_binding_consistency(self, contract: DependencyContract, facts: list[dict[str, Any]], bindings: dict[str, str]) -> bool:
        """Check that entity bindings are consistent across all facts.

        BindCons ensures that when the same variable appears in multiple
        relations, it is bound to the same surface form throughout the passage.
        """
        # Build variable -> surface form mapping from facts
        var_bindings: dict[str, set[str]] = {}

        for fact in facts:
            subject_id = str(fact.get("subject_id") or "")
            object_id = str(fact.get("object_id") or "")
            subject = str(fact.get("subject") or "")
            obj = str(fact.get("object") or "")

            if subject_id:
                var_bindings.setdefault(subject_id, set()).add(normalize_text(subject))
            if object_id:
                var_bindings.setdefault(object_id, set()).add(normalize_text(obj))

        # Check for conflicts: same variable bound to different values
        for var_id, surfaces in var_bindings.items():
            if len(surfaces) > 1:
                # Multiple different surface forms for same variable
                # This is a binding inconsistency
                return False

        # Also check against contract anchors
        for anchor in contract.anchors:
            anchor_id = anchor.anchor_id
            expected_surface = normalize_text(anchor.surface)
            if anchor_id in bindings:
                actual_surface = normalize_text(bindings[anchor_id])
                if actual_surface != expected_surface:
                    return False

        # Check variable bindings from contract
        for var in contract.variables:
            var_id = var.variable_id
            if var_id in bindings:
                bound_value = normalize_text(bindings[var_id])
                # Check if this value appears consistently in facts
                for fact in facts:
                    subject_id = str(fact.get("subject_id") or "")
                    object_id = str(fact.get("object_id") or "")
                    subject = normalize_text(str(fact.get("subject") or ""))
                    obj = normalize_text(str(fact.get("object") or ""))

                    if subject_id == var_id and subject != bound_value:
                        return False
                    if object_id == var_id and obj != bound_value:
                        return False

        return True

    def _parse_facts(self, passage_text: str, contract: DependencyContract) -> list[dict[str, Any]]:
        """Parse facts from passage text using multiple patterns."""
        facts: list[dict[str, Any]] = []
        text = passage_text

        for relation in contract.relations:
            # Try multiple patterns for each relation
            patterns = [
                # Pattern 1: "The {predicate} of {subject} is {object}."
                (rf"The\s+{re.escape(relation.predicate)}\s+of\s+(.+?)\s+is\s+(.+?)\.", "normal"),
                # Pattern 2: "{subject}'s {predicate} is {object}."
                (rf"(\b\w+(?:\s+\w+)*)'s\s+{re.escape(relation.predicate)}\s+is\s+(.+?)\.", "normal"),
                # Pattern 3: "{object} is the {predicate} of {subject}."
                (rf"(.+?)\s+is\s+the\s+{re.escape(relation.predicate)}\s+of\s+(.+?)\.", "inverse"),
                # Pattern 4: "For {subject}, the {predicate} is {object}."
                (rf"For\s+(.+?),\s+the\s+{re.escape(relation.predicate)}\s+is\s+(.+?)\.", "normal"),
            ]

            for pattern, pattern_type in patterns:
                match = re.search(pattern, text, flags=re.I)
                if match:
                    if pattern_type == "inverse":
                        # Inverse pattern: "{object} is the {predicate} of {subject}"
                        obj = match.group(1).strip()
                        subject = match.group(2).strip()
                    else:
                        subject = match.group(1).strip()
                        obj = match.group(2).strip()

                    facts.append({
                        "relation_id": relation.relation_id,
                        "subject": subject,
                        "subject_id": relation.subject,
                        "predicate": relation.predicate,
                        "object": obj,
                        "object_id": relation.object,
                        "direction": relation.direction,
                        "text_span": match.group(0),
                    })
                    break  # Found a match for this relation

        return facts

    def _bindings_from_parsed(self, contract: DependencyContract, facts: list[dict[str, Any]]) -> dict[str, str]:
        bindings = {anchor.anchor_id: anchor.surface for anchor in contract.anchors}
        for fact in facts:
            bindings[str(fact.get("subject_id"))] = str(fact.get("subject"))
            bindings[str(fact.get("object_id"))] = str(fact.get("object"))
        return bindings

    def _default_semantic_score(self, passage: str, contract: DependencyContract, coverage: set[str]) -> float:
        """Default semantic scoring using structural heuristics."""
        scorer = SemanticQualityScorer(contract.question, contract)
        return scorer.score(passage, coverage)


class BudgetedPassageSearcher:
    """Search over candidate passages to find the best verified one."""

    def __init__(self, verifier: IndependentPassageVerifier, max_candidates: int = 100):
        if verifier is None:
            raise ValueError("verifier is required")
        self.verifier = verifier
        self.max_candidates = max_candidates

    def search(
        self,
        contract: DependencyContract,
        target_answer: str,
        binding: CandidateBinding,
        budget: int,
        semantic_scorer: Callable[[str, DependencyContract], float] | None = None,
    ) -> VerifiedPassage | None:
        """Search for the best passage within budget, incorporating semantic obligations."""
        # Compute semantic obligations
        constructor = FactConstructor()
        mandatory_obligations, optional_obligations = constructor.obligations(contract, binding)

        assembler = PassageAssembler()
        candidates = assembler.generate_candidates(
            binding.facts,
            contract.question,
            max_candidates=self.max_candidates,
        )

        best: VerifiedPassage | None = None
        best_score = -1.0

        for idx, text in enumerate(candidates):
            result = self.verifier.verify(
                contract, target_answer, binding, text, budget, semantic_scorer
            )

            if not result["PASS"]:
                continue

            # Check obligation coverage
            coverage_score = self._check_obligation_coverage(
                text, mandatory_obligations, optional_obligations
            )

            # Adjust semantic score based on obligation coverage
            adjusted_score = result["semantic_score"] * (0.8 + 0.2 * coverage_score)

            passage = PassageCandidate(
                passage_id=f"passage_{idx}",
                text=text,
                title=contract.question,
                facts=[dict(item) for item in binding.facts],
                bindings=dict(binding.bindings),
                coverage=set(result["coverage"]),
                token_cost=int(result["token_cost"]),
            )

            verified = VerifiedPassage(
                passage,
                target_answer,
                {"bindings": dict(binding.bindings), "facts": [dict(fact) for fact in binding.facts]},
                float(adjusted_score),
                tuple(result["issues"]),
                tuple(result["parsed_facts"]),
            )

            if verified.semantic_score > best_score:
                best = verified
                best_score = verified.semantic_score

        return best

    def _check_obligation_coverage(
        self,
        passage_text: str,
        mandatory: list[SemanticObligation],
        optional: list[SemanticObligation],
    ) -> float:
        """Check how well the passage covers semantic obligations.

        Returns a score between 0 and 1, where 1 means all mandatory obligations
        are covered and some optional obligations are also covered.
        """
        if not mandatory:
            return 1.0

        passage_norm = normalize_text(passage_text)
        mandatory_covered = 0
        optional_covered = 0

        # Check mandatory obligations
        for obl in mandatory:
            if obl.kind == "RELATION_FACT":
                # Check if subject, predicate, and object all appear
                subject_found = normalize_text(obl.subject) in passage_norm
                predicate_found = normalize_text(obl.predicate) in passage_norm
                obj_found = normalize_text(obl.obj) in passage_norm
                if subject_found and predicate_found and obj_found:
                    mandatory_covered += 1
            elif obl.kind == "ANCHOR":
                if normalize_text(obl.subject) in passage_norm:
                    mandatory_covered += 1

        # Check optional obligations
        for obl in optional:
            if obl.kind == "CONTEXT":
                # Check if any of the terms appear
                terms = obl.subject.split(",")
                if any(normalize_text(term.strip()) in passage_norm for term in terms):
                    optional_covered += 1
            elif obl.kind == "TYPE_HINT":
                if normalize_text(obl.subject) in passage_norm:
                    optional_covered += 1

        # Calculate score: mandatory coverage is critical, optional is bonus
        mandatory_score = mandatory_covered / max(1, len(mandatory))
        optional_score = optional_covered / max(1, len(optional)) if optional else 0.0

        return 0.8 * mandatory_score + 0.2 * optional_score


# Backward compatibility
PassageSearcher = BudgetedPassageSearcher