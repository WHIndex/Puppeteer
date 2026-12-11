"""Joint contract interpretation with ambiguity resolution."""
from __future__ import annotations
from dataclasses import dataclass
from typing import Any, Iterable
import itertools
from .contracts import Anchor, DependencyContract, RelationRequirement, Variable
from .question_decomposition import AtomicSubquestion


@dataclass
class ContractInterpretation:
    """A single consistent interpretation of the contract."""
    anchors: tuple[Anchor, ...]
    variables: tuple[Variable, ...]
    relations: tuple[RelationRequirement, ...]
    dependencies: tuple[tuple[str, str], ...]
    final_operation: str
    projection_variable: str
    answer_type: str
    comparison_operator: str
    ambiguities: tuple[str, ...]
    consistency_score: float
    interpretation_id: str


class ContractInterpreter:
    """Jointly evaluate candidate contract interpretations.

    Instead of committing to a single interpretation prematurely,
    this class generates multiple candidate interpretations and
    evaluates them for semantic consistency.
    """

    def __init__(self, max_interpretations: int = 10):
        self.max_interpretations = max_interpretations

    def interpret(
        self,
        question: str,
        subquestions: list[AtomicSubquestion],
        operation: str | None = None,
        projection_variable: str | None = None,
        answer_type: str = "ENTITY",
    ) -> list[ContractInterpretation]:
        """Generate and evaluate multiple contract interpretations."""
        interpretations = []

        # Generate anchor interpretations
        anchor_options = self._generate_anchor_options(question, subquestions)

        # Generate variable type options
        variable_options = self._generate_variable_options(question, subquestions)

        # Generate relation interpretations
        relation_options = self._generate_relation_options(question, subquestions)

        # Combine options into complete interpretations
        # Limit to max_interpretations to avoid combinatorial explosion
        import itertools

        # For simplicity, generate interpretations by varying one aspect at a time
        # In practice, this could be more sophisticated

        # Base interpretation (most likely)
        base_interp = self._build_base_interpretation(
            question, subquestions, anchor_options[0], variable_options[0],
            relation_options[0], operation, projection_variable, answer_type
        )
        interpretations.append(base_interp)

        # Alternative anchor interpretations
        for i, anchor_opt in enumerate(anchor_options[1:], 1):
            if len(interpretations) >= self.max_interpretations:
                break
            interp = self._build_base_interpretation(
                question, subquestions, anchor_opt, variable_options[0],
                relation_options[0], operation, projection_variable, answer_type
            )
            interpretations.append(interp)

        # Alternative variable interpretations
        for i, var_opt in enumerate(variable_options[1:], 1):
            if len(interpretations) >= self.max_interpretations:
                break
            interp = self._build_base_interpretation(
                question, subquestions, anchor_options[0], var_opt,
                relation_options[0], operation, projection_variable, answer_type
            )
            interpretations.append(interp)

        # Alternative relation interpretations
        for i, rel_opt in enumerate(relation_options[1:], 1):
            if len(interpretations) >= self.max_interpretations:
                break
            interp = self._build_base_interpretation(
                question, subquestions, anchor_options[0], variable_options[0],
                rel_opt, operation, projection_variable, answer_type
            )
            interpretations.append(interp)

        # Score and rank interpretations
        for interp in interpretations:
            interp.consistency_score = self._score_interpretation(interp, question)

        interpretations.sort(key=lambda x: x.consistency_score, reverse=True)

        return interpretations

    def _generate_anchor_options(
        self,
        question: str,
        subquestions: list[AtomicSubquestion],
    ) -> list[tuple[Anchor, ...]]:
        """Generate alternative anchor interpretations."""
        # Collect all anchor requirements
        anchor_requirements = {}
        for item in subquestions:
            if item.relation.subject.startswith("a"):
                anchor_id = item.relation.subject
                if anchor_id not in anchor_requirements:
                    anchor_requirements[anchor_id] = {
                        "predicate": item.relation.predicate,
                        "question_context": question,
                    }

        if not anchor_requirements:
            return [((),)]

        # For each anchor, generate type options
        anchor_ids = sorted(anchor_requirements.keys())
        type_options_per_anchor = []

        for anchor_id in anchor_ids:
            req = anchor_requirements[anchor_id]
            surface = self._find_anchor_surface(question, anchor_id, subquestions)
            possible_types = self._infer_possible_types(question, surface, req["predicate"])

            # Create anchor for each possible type
            options = []
            for entity_type in possible_types:
                options.append(Anchor(anchor_id, surface, entity_type))
            type_options_per_anchor.append(options)

        # Generate combinations (limit to avoid explosion)
        combinations = list(itertools.product(*type_options_per_anchor))
        if len(combinations) > self.max_interpretations:
            combinations = combinations[:self.max_interpretations]

        # Convert to tuples of anchors
        result = []
        for combo in combinations:
            anchors = tuple(combo)
            result.append(anchors)

        return result

    def _generate_variable_options(
        self,
        question: str,
        subquestions: list[AtomicSubquestion],
    ) -> list[tuple[Variable, ...]]:
        """Generate alternative variable type interpretations."""
        # Collect all variable requirements
        var_requirements = {}
        for item in subquestions:
            if item.relation.object.startswith("v"):
                var_id = item.relation.object
                if var_id not in var_requirements:
                    var_requirements[var_id] = {
                        "predicate": item.relation.predicate,
                        "question_context": question,
                    }

        if not var_requirements:
            return [((),)]

        # For each variable, generate type options
        var_ids = sorted(var_requirements.keys())
        type_options_per_var = []

        for var_id in var_ids:
            req = var_requirements[var_id]
            possible_types = self._infer_possible_variable_types(question, req["predicate"])

            # Create variable for each possible type
            options = []
            for value_type in possible_types:
                options.append(Variable(var_id, value_type))
            type_options_per_var.append(options)

        # Generate combinations
        combinations = list(itertools.product(*type_options_per_var))
        if len(combinations) > self.max_interpretations:
            combinations = combinations[:self.max_interpretations]

        # Convert to tuples of variables
        result = []
        for combo in combinations:
            variables = tuple(combo)
            result.append(variables)

        return result

    def _generate_relation_options(
        self,
        question: str,
        subquestions: list[AtomicSubquestion],
    ) -> list[tuple[RelationRequirement, ...]]:
        """Generate alternative relation interpretations."""
        # Collect all relations
        relations = []
        for item in subquestions:
            relations.append(item.relation)

        if not relations:
            return [((),)]

        # For each relation, generate predicate options
        relation_options = []
        for relation in relations:
            possible_predicates = self._infer_possible_relations(question, relation.predicate)

            # Create relation for each possible predicate
            options = []
            for predicate in possible_predicates:
                options.append(RelationRequirement(
                    relation_id=relation.relation_id,
                    subject=relation.subject,
                    predicate=predicate,
                    object=relation.object,
                    direction=relation.direction,
                    source=relation.source,
                ))
            relation_options.append(options)

        # Generate combinations (limit to avoid explosion)
        combinations = list(itertools.product(*relation_options))
        if len(combinations) > self.max_interpretations:
            combinations = combinations[:self.max_interpretations]

        # Convert to tuples of relations
        result = []
        for combo in combinations:
            rels = tuple(combo)
            result.append(rels)

        return result

    def _build_base_interpretation(
        self,
        question: str,
        subquestions: list[AtomicSubquestion],
        anchors: tuple[Anchor, ...],
        variables: tuple[Variable, ...],
        relations: tuple[RelationRequirement, ...],
        operation: str | None,
        projection_variable: str | None,
        answer_type: str,
    ) -> ContractInterpretation:
        """Build a complete interpretation from components."""
        # Collect dependencies
        dependencies = []
        for item in subquestions:
            for dep in item.depends_on:
                dependencies.append((dep, item.relation.relation_id))

        # Determine final operation
        final_op = operation or self._infer_operation(question, len(relations))

        # Determine projection variable
        projection = projection_variable or (relations[-1].object if relations else "")

        # Determine comparison operator
        operator = self._infer_comparison_operator(question)

        # Identify ambiguities
        ambiguities = []
        for anchor in anchors:
            if anchor.entity_type == "ENTITY":
                ambiguities.append(f"AMBIGUOUS_TYPE:{anchor.anchor_id}:{anchor.surface}")

        for var in variables:
            if var.value_type == "ENTITY":
                ambiguities.append(f"AMBIGUOUS_VAR_TYPE:{var.variable_id}")

        for rel in relations:
            possible_preds = self._infer_possible_relations(question, rel.predicate)
            if len(possible_preds) > 1:
                ambiguities.append(f"AMBIGUOUS_RELATION:{rel.relation_id}:{rel.predicate}")

        interpretation_id = f"interp_{len(anchors)}_{len(variables)}_{len(relations)}"

        return ContractInterpretation(
            anchors=anchors,
            variables=variables,
            relations=relations,
            dependencies=tuple(dict.fromkeys(dependencies)),
            final_operation=final_op,
            projection_variable=projection,
            answer_type=answer_type,
            comparison_operator=operator,
            ambiguities=tuple(ambiguities),
            consistency_score=0.0,  # Will be computed later
            interpretation_id=interpretation_id,
        )

    def _score_interpretation(
        self,
        interpretation: ContractInterpretation,
        question: str,
    ) -> float:
        """Score an interpretation for semantic consistency."""
        score = 1.0

        # Penalize interpretations with many ambiguities
        score -= 0.1 * len(interpretation.ambiguities)

        # Reward specific types over generic ENTITY
        for anchor in interpretation.anchors:
            if anchor.entity_type != "ENTITY":
                score += 0.1

        for var in interpretation.variables:
            if var.value_type != "ENTITY":
                score += 0.1

        # Reward relations that match question context
        question_lower = question.casefold()
        for rel in interpretation.relations:
            if rel.predicate.casefold() in question_lower:
                score += 0.05

        # Penalize if projection variable is not bound by any relation
        bound_objects = {rel.object for rel in interpretation.relations}
        if interpretation.projection_variable not in bound_objects:
            score -= 0.2

        return max(0.0, min(1.0, score))

    def _infer_possible_types(self, question: str, surface: str, predicate: str) -> list[str]:
        """Infer all possible entity types."""
        possible = []
        lowered = question.casefold()
        pred_lowered = predicate.casefold()

        if any(word in lowered for word in ["person", "director", "author", "writer", "actor", "actress", "who"]):
            possible.append("PERSON")

        if any(word in lowered for word in ["work", "film", "movie", "book", "novel", "song", "album", "which"]):
            possible.append("WORK")

        if any(word in lowered for word in ["date", "year", "born", "founded", "published", "released", "when"]):
            possible.append("DATE")

        if any(word in lowered for word in ["country", "nationality", "location", "city", "where"]):
            possible.append("LOCATION")

        possible.append("ENTITY")
        return list(dict.fromkeys(possible))

    def _infer_possible_variable_types(self, question: str, predicate: str) -> list[str]:
        """Infer all possible variable types."""
        possible = []
        lowered = question.casefold()
        pred_lowered = predicate.casefold()

        if any(word in pred_lowered for word in ["birth_date", "date", "year", "founded", "published", "released"]):
            possible.append("DATE")
        if any(word in lowered for word in ["born", "birth", "date", "year"]):
            possible.append("DATE")

        if any(word in pred_lowered for word in ["numeric_value", "value", "number", "count", "amount"]):
            possible.append("NUMBER")
        if any(word in lowered for word in ["how many", "number", "count", "amount"]):
            possible.append("NUMBER")

        if any(word in pred_lowered for word in ["equals", "same", "different", "both"]):
            possible.append("BOOLEAN")
        if any(word in lowered for word in ["same", "equal", "both", "share"]):
            possible.append("BOOLEAN")

        possible.append("ENTITY")
        return list(dict.fromkeys(possible))

    def _infer_possible_relations(self, question: str, predicate: str) -> list[str]:
        """Infer all possible relation types."""
        possible = []
        lowered = question.casefold()

        if "directed" in lowered or "director" in lowered:
            possible.extend(["directed_by", "director_of"])
        if "written" in lowered or "author" in lowered or "writer" in lowered:
            possible.extend(["written_by", "authored_by"])
        if "created" in lowered or "creator" in lowered:
            possible.extend(["created_by", "creator_of"])
        if "born" in lowered or "birth" in lowered:
            possible.append("birth_date")
        if "nationality" in lowered or "country" in lowered:
            possible.append("nationality")

        possible.append(predicate)
        return list(dict.fromkeys(possible))

    def _find_anchor_surface(self, question: str, anchor_id: str, subquestions: list[AtomicSubquestion]) -> str:
        """Find the surface form of an anchor in the question."""
        import re
        entities = re.findall(r'\b([A-Z][a-z]*(?:\s+[A-Z][a-z]*)*)\b', question)
        stopwords = {
            "Which", "What", "Who", "When", "Where", "Why", "How",
            "The", "A", "An", "Is", "Are", "Was", "Were", "Do", "Does", "Did",
            "Has", "Have", "Had", "I", "You", "He", "She", "It", "We", "They",
            "This", "That", "These", "Those", "There", "Here"
        }
        filtered = []
        for entity in entities:
            entity = entity.strip()
            if entity in stopwords:
                continue
            filtered.append(entity)

        if filtered:
            try:
                idx = int(anchor_id[1:]) - 1
                if 0 <= idx < len(filtered):
                    return filtered[idx]
            except (ValueError, IndexError):
                pass
        return anchor_id.upper()

    def _infer_operation(self, question: str, num_relations: int) -> str:
        """Infer the final operation type."""
        lowered = question.casefold()
        if "same" in lowered or "equal" in lowered or "both" in lowered:
            return "BOOLEAN_EQUALITY"
        if "earlier" in lowered or "later" in lowered or "before" in lowered or "after" in lowered:
            return "TEMPORAL_COMPARISON"
        if "smaller" in lowered or "larger" in lowered or "more" in lowered or "less" in lowered:
            return "NUMERIC_COMPARISON"
        return "RELATION_COMPOSITION"

    def _infer_comparison_operator(self, question: str) -> str:
        """Infer comparison operator."""
        lowered = question.casefold()
        if any(word in lowered for word in ["earlier", "smaller", "lower", "before", "first", "least"]):
            return "ARGMIN"
        elif any(word in lowered for word in ["later", "larger", "higher", "after", "last", "most"]):
            return "ARGMAX"
        return ""