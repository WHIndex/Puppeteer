"""Question decomposition interfaces and deterministic contract assembly."""
from __future__ import annotations
from dataclasses import dataclass
from typing import Any, Protocol
import re
from .contracts import Anchor, DependencyContract, RelationRequirement, Variable, validate_contract


@dataclass(frozen=True)
class AtomicSubquestion:
    subquestion_id: str
    text: str
    relation: RelationRequirement
    depends_on: tuple[str, ...] = ()


class QuestionDecomposer(Protocol):
    def decompose(self, question: str) -> list[AtomicSubquestion]: ...


class PatternQuestionDecomposer:
    """Pattern-based question decomposer for multi-hop reasoning.

    This decomposer uses linguistic patterns to identify:
    - Comparison questions (earlier/later, smaller/larger, before/after)
    - Chained relation questions (X's Y's Z)
    - Parallel attribute questions (X and Y share/differ in Z)
    - Single-hop questions (X's Y)

    It is deterministic and does not require external models, but covers
    a broader range of question structures than template matching.
    """

    def __init__(self):
        self._comparison_patterns = [
            (r"which .+ (?:has|have) the (?:earlier|earlier-born|smaller|larger|lower|higher) .+", "COMPARISON"),
            (r"which .+ (?:was|were|is|are) (?:born|founded|published|released) (?:before|after) .+", "COMPARISON"),
            (r"which .+ .+ (?:before|after) .+", "COMPARISON"),
            (r"which .+ (?:earlier|later|smaller|larger|lower|higher) .+", "COMPARISON"),
            (r"which .+ (?:born|founded|published|released) (?:before|after) .+", "COMPARISON"),
        ]
        self._chain_patterns = [
            (r"which .+ (?:of|from) .+ (?:who|that|which) .+", "CHAIN"),
            (r"what .+ (?:of|from) .+ (?:who|that|which) .+", "CHAIN"),
            (r"who .+ (?:of|from) .+ (?:who|that|which) .+", "CHAIN"),
            (r"what .+ (?:of|from) .+ .+", "CHAIN"),  # More permissive chain pattern
            (r"which .+ (?:of|from) .+ .+", "CHAIN"),
        ]
        self._parallel_patterns = [
            (r"(?:do|does|did) .+ and .+ (?:share|have in common|both) .+", "PARALLEL"),
            (r"(?:are|were) .+ and .+ (?:the same|different|both) .+", "PARALLEL"),
        ]

    def decompose(self, question: str) -> list[AtomicSubquestion]:
        text = " ".join(str(question or "").split())
        if not text:
            return []

        lowered = text.casefold()
        question_type = self._classify_question(lowered)

        if question_type == "COMPARISON":
            return self._decompose_comparison(text)
        elif question_type == "CHAIN":
            return self._decompose_chain(text)
        elif question_type == "PARALLEL":
            return self._decompose_parallel(text)
        else:
            return self._decompose_single(text)

    def _classify_question(self, lowered: str) -> str:
        for pattern, qtype in self._comparison_patterns:
            if re.search(pattern, lowered):
                return qtype
        for pattern, qtype in self._chain_patterns:
            if re.search(pattern, lowered):
                return qtype
        for pattern, qtype in self._parallel_patterns:
            if re.search(pattern, lowered):
                return qtype
        return "SINGLE"

    def _extract_entities(self, text: str) -> list[str]:
        """Extract potential entity mentions (capitalized words/phrases)."""
        # Improved pattern: match sequences of capitalized words, including single uppercase letters
        # This handles "Person A", "Person B", "New York", etc.
        entities = re.findall(r'\b([A-Z][a-z]*(?:\s+[A-Z][a-z]*)*)\b', text)

        # Filter out common words and question words
        stopwords = {
            "Which", "What", "Who", "When", "Where", "Why", "How",
            "The", "A", "An", "Is", "Are", "Was", "Were", "Do", "Does", "Did",
            "Has", "Have", "Had", "I", "You", "He", "She", "It", "We", "They",
            "This", "That", "These", "Those", "There", "Here"
        }

        # Filter and clean entities
        filtered = []
        for entity in entities:
            entity = entity.strip()
            # Skip if it's a stopword
            if entity in stopwords:
                continue
            # Skip if it's just a single common word
            if len(entity.split()) == 1 and entity.lower() in {"the", "a", "an", "is", "are", "was", "were"}:
                continue
            filtered.append(entity)

        return filtered

    def _extract_relation_phrase(self, text: str) -> str:
        """Extract the main relation phrase from the question."""
        # Look for patterns like "directed by", "written by", "created by"
        relation_patterns = [
            r"(directed|written|created|made|produced|starring|born|founded|published|released)\s+(?:by\s+)?",
            r"(\w+)'s\s+(\w+)",
            r"(\w+)\s+of\s+(\w+)",
        ]

        for pattern in relation_patterns:
            match = re.search(pattern, text, re.IGNORECASE)
            if match:
                if len(match.groups()) == 1:
                    return match.group(1).lower()
                elif len(match.groups()) == 2:
                    return f"{match.group(1)} {match.group(2)}".lower()
                else:
                    return f"{match.group(1)} {match.group(2)}".lower()

        # Fallback: look for common relation words
        common_relations = ["directed", "written", "created", "made", "produced", "starring", "born", "founded", "published", "released"]
        for word in common_relations:
            if word in text.lower():
                return word

        return "related_to"

    def _decompose_single(self, question: str) -> list[AtomicSubquestion]:
        """Decompose single-hop questions."""
        entities = self._extract_entities(question)
        if not entities:
            return []

        anchor = Anchor("a1", entities[0], "ENTITY")
        variable = Variable("v1", "ENTITY", "ANSWER")
        relation_phrase = self._extract_relation_phrase(question)

        relation = RelationRequirement(
            "r1", anchor.anchor_id, relation_phrase, variable.variable_id, "FORWARD"
        )

        return [AtomicSubquestion(
            "sq1",
            f"What is the {relation_phrase} of {entities[0]}?",
            relation
        )]

    def _decompose_comparison(self, question: str) -> list[AtomicSubquestion]:
        """Decompose comparison questions (earlier/later, smaller/larger)."""
        entities = self._extract_entities(question)
        # For comparison questions, we need at least 2 entities
        # If we can't find 2 explicit entities, create generic placeholders
        if len(entities) < 2:
            # Try to find entities in "X and Y" or "X vs Y" patterns
            and_match = re.search(r'(\w+)\s+and\s+(\w+)', question, re.IGNORECASE)
            if and_match:
                entities = [and_match.group(1), and_match.group(2)]
            elif len(entities) == 1:
                # Use the one entity we have and create a generic second
                entities = entities + ["other"]
            elif len(entities) == 0:
                # No explicit entities - create generic placeholders for comparison
                # This handles questions like "Which film has the earlier-born director?"
                # where the comparison is between implicit candidates
                entities = ["candidate1", "candidate2"]
            else:
                return self._decompose_single(question)

        # Determine comparison operator
        lowered = question.casefold()
        if any(word in lowered for word in ["earlier", "smaller", "lower", "before", "first"]):
            operator = "ARGMIN"
            comparison_predicate = "birth_date" if "born" in lowered else "value_of"
        elif any(word in lowered for word in ["later", "larger", "higher", "after", "last"]):
            operator = "ARGMAX"
            comparison_predicate = "birth_date" if "born" in lowered else "value_of"
        else:
            operator = "ARGMIN"
            comparison_predicate = "value_of"

        # Create two attribute resolution subquestions
        subquestions = []
        variables = []
        relations = []

        for i, entity in enumerate(entities[:2]):
            anchor_id = f"a{i+1}"
            var_id = f"v{i+1}"
            rel_id = f"r{i+1}"

            anchor = Anchor(anchor_id, entity, "ENTITY")
            variable = Variable(var_id, "DATE" if "born" in lowered else "NUMBER", "ATTRIBUTE")
            relation = RelationRequirement(rel_id, anchor_id, comparison_predicate, var_id, "FORWARD")

            subquestions.append(AtomicSubquestion(
                f"sq{i+1}",
                f"What is the {comparison_predicate} of {entity}?",
                relation
            ))
            variables.append(variable)
            relations.append(relation)

        # Add comparison subquestion
        result_var = Variable("v3", "ENTITY", "ANSWER")
        result_rel = RelationRequirement("r3", "a1", "selected_entity", "v3", "FORWARD")
        subquestions.append(AtomicSubquestion(
            "sq3",
            f"Which entity has the {operator} {comparison_predicate}?",
            result_rel,
            ("sq1", "sq2")
        ))

        return subquestions

    def _decompose_chain(self, question: str) -> list[AtomicSubquestion]:
        """Decompose chained relation questions (X's Y's Z)."""
        entities = self._extract_entities(question)
        # Chain questions often have implicit intermediate entities
        # We need at least one anchor entity to start the chain
        if len(entities) < 1:
            return self._decompose_chain_fallback(question)
        elif len(entities) < 2:
            # Single entity chain - use fallback which handles this
            return self._decompose_chain_fallback(question)

        subquestions = []
        variables = []
        relations = []

        # First hop: entity -> intermediate
        anchor1 = Anchor("a1", entities[0], "ENTITY")
        var1 = Variable("v1", "ENTITY", "INTERMEDIATE")
        rel1 = RelationRequirement("r1", "a1", "related_to", "v1", "FORWARD")

        subquestions.append(AtomicSubquestion(
            "sq1",
            f"What is related to {entities[0]}?",
            rel1,
            ()  # No dependencies for first hop
        ))

        # Second hop: intermediate -> answer
        var2 = Variable("v2", "ENTITY", "ANSWER")
        rel2 = RelationRequirement("r2", "v1", "related_to", "v2", "FORWARD")

        subquestions.append(AtomicSubquestion(
            "sq2",
            f"What is related to the result of the first step?",
            rel2,
            ("sq1",)  # Depends on first subquestion
        ))

        return subquestions

    def _decompose_chain_fallback(self, question: str) -> list[AtomicSubquestion]:
        """Fallback for chain questions with insufficient explicit entities."""
        # Extract the main entity (usually the first capitalized word)
        entities = self._extract_entities(question)
        if not entities:
            # If no entities, try to extract from question structure
            # Look for possessive patterns or relation keywords
            words = question.split()
            if len(words) > 2:
                # Use first meaningful word as entity
                entity = words[1] if len(words) > 1 else "unknown"
                entities = [entity]
            else:
                return []

        # Create a generic two-hop chain
        anchor = Anchor("a1", entities[0], "ENTITY")
        var1 = Variable("v1", "ENTITY", "INTERMEDIATE")
        var2 = Variable("v2", "ENTITY", "ANSWER")

        rel1 = RelationRequirement("r1", "a1", "related_to", "v1", "FORWARD")
        rel2 = RelationRequirement("r2", "v1", "related_to", "v2", "FORWARD")

        return [
            AtomicSubquestion("sq1", f"What is related to {entities[0]}?", rel1, ()),
            AtomicSubquestion("sq2", "What is the next relation?", rel2, ("sq1",)),
        ]

    def _decompose_parallel(self, question: str) -> list[AtomicSubquestion]:
        """Decompose parallel attribute questions (X and Y share Z)."""
        entities = self._extract_entities(question)

        # For parallel questions, filter out question words that might be incorrectly extracted
        # Look for patterns like "Do X and Y" or "Are X and Y"
        cleaned_entities = []
        for entity in entities:
            # Skip entities that start with question words
            if entity.startswith(("Do ", "Does ", "Did ", "Are ", "Is ", "Was ", "Were ")):
                # Try to extract the actual entity part
                parts = entity.split(" ", 1)
                if len(parts) > 1:
                    cleaned_entities.append(parts[1])
                else:
                    cleaned_entities.append(entity)
            else:
                cleaned_entities.append(entity)

        entities = cleaned_entities

        if len(entities) < 2:
            return self._decompose_single(question)

        subquestions = []
        variables = []

        # Resolve attribute for first entity
        anchor1 = Anchor("a1", entities[0], "ENTITY")
        var1 = Variable("v1", "ENTITY", "ATTRIBUTE")
        rel1 = RelationRequirement("r1", "a1", "attribute", "v1", "FORWARD")

        subquestions.append(AtomicSubquestion(
            "sq1",
            f"What is the attribute of {entities[0]}?",
            rel1
        ))

        # Resolve attribute for second entity
        anchor2 = Anchor("a2", entities[1], "ENTITY")
        var2 = Variable("v2", "ENTITY", "ATTRIBUTE")
        rel2 = RelationRequirement("r2", "a2", "attribute", "v2", "FORWARD")

        subquestions.append(AtomicSubquestion(
            "sq2",
            f"What is the attribute of {entities[1]}?",
            rel2
        ))

        # Compare attributes
        var3 = Variable("v3", "BOOLEAN", "ANSWER")
        rel3 = RelationRequirement("r3", "v1", "equals", "v2", "FORWARD")

        subquestions.append(AtomicSubquestion(
            "sq3",
            f"Do {entities[0]} and {entities[1]} have the same attribute?",
            rel3,
            ("sq1", "sq2")
        ))

        return subquestions


class RuleBasedQuestionDecomposer(PatternQuestionDecomposer):
    """Backward-compatible alias for the pattern-based decomposer."""
    pass


class ContractAssembler:
    def __init__(self, interpreter=None):
        from .contract_interpreter import ContractInterpreter
        self.interpreter = interpreter or ContractInterpreter()

    def assemble(self, question: str, subquestions: list[AtomicSubquestion], operation: str | None = None, projection_variable: str | None = None, answer_type: str = "ENTITY") -> DependencyContract | None:
        if not subquestions:
            return None

        # Use joint interpretation to generate and evaluate candidate contracts
        interpretations = self.interpreter.interpret(
            question, subquestions, operation, projection_variable, answer_type
        )

        if not interpretations:
            return None

        # Select the highest-scoring interpretation
        best_interp = interpretations[0]

        # Convert interpretation to DependencyContract
        contract = DependencyContract(
            question=question,
            anchors=best_interp.anchors,
            variables=best_interp.variables,
            relations=best_interp.relations,
            dependencies=best_interp.dependencies,
            final_operation=best_interp.final_operation,
            projection_variable=best_interp.projection_variable,
            answer_type=best_interp.answer_type,
            comparison_operator=best_interp.comparison_operator,
            ambiguities=best_interp.ambiguities,
        )

        return contract if not validate_contract(contract) else None

    def assemble_with_interpretations(self, question: str, subquestions: list[AtomicSubquestion], operation: str | None = None, projection_variable: str | None = None, answer_type: str = "ENTITY") -> tuple[DependencyContract | None, list]:
        """Assemble contract and return all interpretations for analysis."""
        if not subquestions:
            return None, []

        interpretations = self.interpreter.interpret(
            question, subquestions, operation, projection_variable, answer_type
        )

        if not interpretations:
            return None, []

        # Select the highest-scoring interpretation
        best_interp = interpretations[0]

        contract = DependencyContract(
            question=question,
            anchors=best_interp.anchors,
            variables=best_interp.variables,
            relations=best_interp.relations,
            dependencies=best_interp.dependencies,
            final_operation=best_interp.final_operation,
            projection_variable=best_interp.projection_variable,
            answer_type=best_interp.answer_type,
            comparison_operator=best_interp.comparison_operator,
            ambiguities=best_interp.ambiguities,
        )

        return (contract if not validate_contract(contract) else None), interpretations

    def _infer_possible_types(self, question: str, surface: str, predicate: str) -> list[str]:
        """Infer all possible entity types for ambiguity detection."""
        possible = []
        lowered = question.casefold()
        pred_lowered = predicate.casefold()

        # Person indicators
        if any(word in lowered for word in ["person", "director", "author", "writer", "actor", "actress", "who"]):
            possible.append("PERSON")

        # Work indicators
        if any(word in lowered for word in ["work", "film", "movie", "book", "novel", "song", "album", "which"]):
            possible.append("WORK")

        # Date indicators
        if any(word in lowered for word in ["date", "year", "born", "founded", "published", "released", "when"]):
            possible.append("DATE")

        # Location indicators
        if any(word in lowered for word in ["country", "nationality", "location", "city", "where"]):
            possible.append("LOCATION")

        # Generic entity
        possible.append("ENTITY")

        return list(dict.fromkeys(possible))  # Remove duplicates while preserving order

    def _infer_possible_variable_types(self, question: str, predicate: str) -> list[str]:
        """Infer all possible variable types for ambiguity detection."""
        possible = []
        lowered = question.casefold()
        pred_lowered = predicate.casefold()

        # Date indicators
        if any(word in pred_lowered for word in ["birth_date", "date", "year", "founded", "published", "released"]):
            possible.append("DATE")
        if any(word in lowered for word in ["born", "birth", "date", "year"]):
            possible.append("DATE")

        # Number indicators
        if any(word in pred_lowered for word in ["numeric_value", "value", "number", "count", "amount"]):
            possible.append("NUMBER")
        if any(word in lowered for word in ["how many", "number", "count", "amount"]):
            possible.append("NUMBER")

        # Boolean indicators
        if any(word in pred_lowered for word in ["equals", "same", "different", "both"]):
            possible.append("BOOLEAN")
        if any(word in lowered for word in ["same", "equal", "both", "share"]):
            possible.append("BOOLEAN")

        # Generic entity
        possible.append("ENTITY")

        return list(dict.fromkeys(possible))

    def _infer_possible_relations(self, question: str, predicate: str) -> list[str]:
        """Infer all possible relation types for ambiguity detection."""
        possible = []
        lowered = question.casefold()

        # Common relation patterns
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

        # Generic relation
        possible.append(predicate)

        return list(dict.fromkeys(possible))

    def _find_anchor_surface(self, question: str, anchor_id: str, subquestions: list[AtomicSubquestion]) -> str:
        """Find the surface form of an anchor in the question."""
        # Use the same entity extraction as the decomposer
        entities = self._extract_entities_from_question(question)
        if entities:
            # Map anchor_id to entity index (a1 -> first entity, a2 -> second, etc.)
            try:
                idx = int(anchor_id[1:]) - 1
                if 0 <= idx < len(entities):
                    return entities[idx]
            except (ValueError, IndexError):
                pass
        return anchor_id.upper()

    def _extract_entities_from_question(self, question: str) -> list[str]:
        """Extract entities from question using the same logic as decomposer."""
        # This is a helper method that can be called from ContractAssembler
        # It duplicates the logic from PatternQuestionDecomposer._extract_entities
        # but is needed here because ContractAssembler doesn't have access to the decomposer instance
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
            if len(entity.split()) == 1 and entity.lower() in {"the", "a", "an", "is", "are", "was", "were"}:
                continue
            # Clean up entities that start with question words (for parallel questions)
            if entity.startswith(("Do ", "Does ", "Did ", "Are ", "Is ", "Was ", "Were ")):
                parts = entity.split(" ", 1)
                if len(parts) > 1:
                    entity = parts[1]
                else:
                    continue
            filtered.append(entity)
        return filtered

    def _infer_entity_type(self, question: str, surface: str, predicate: str) -> str:
        """Infer entity type from question context and predicate."""
        lowered = question.casefold()
        pred_lowered = predicate.casefold()

        # Check for common entity type indicators
        if any(word in lowered for word in ["person", "director", "author", "writer", "actor", "actress"]):
            if any(word in pred_lowered for word in ["directed", "written", "created", "born", "nationality"]):
                return "PERSON"
        if any(word in lowered for word in ["work", "film", "movie", "book", "novel", "song", "album"]):
            if any(word in pred_lowered for word in ["directed", "written", "published", "released"]):
                return "WORK"
        if any(word in lowered for word in ["date", "year", "born", "founded", "published", "released"]):
            return "DATE"
        if any(word in lowered for word in ["country", "nationality", "location", "city"]):
            return "LOCATION"

        # Check surface form patterns
        if surface and surface[0].isupper():
            # Could be a proper noun - default to ENTITY
            return "ENTITY"

        return "ENTITY"

    def _infer_variable_type(self, question: str, predicate: str, object_id: str) -> str:
        """Infer variable type from relation predicate and question context."""
        lowered = question.casefold()
        pred_lowered = predicate.casefold()

        # Check predicate for type hints
        if any(word in pred_lowered for word in ["birth_date", "date", "year", "founded", "published", "released"]):
            return "DATE"
        if any(word in pred_lowered for word in ["numeric_value", "value", "number", "count", "amount"]):
            return "NUMBER"
        if any(word in pred_lowered for word in ["nationality", "country", "location", "city"]):
            return "LOCATION"
        if any(word in pred_lowered for word in ["name", "title", "work", "film", "book"]):
            return "WORK"
        if any(word in pred_lowered for word in ["person", "director", "author", "actor"]):
            return "PERSON"

        # Check question context
        if "birth" in lowered or "born" in lowered or "date" in lowered:
            return "DATE"
        if "which" in lowered and any(word in lowered for word in ["work", "film", "book", "novel"]):
            return "WORK"
        if "who" in lowered or "person" in lowered:
            return "PERSON"

        return "ENTITY"

    def _infer_operation(self, question: str, num_relations: int) -> str:
        """Infer the final operation type from the question."""
        lowered = question.casefold()
        if "same" in lowered or "equal" in lowered or "both" in lowered:
            return "BOOLEAN_EQUALITY"
        if "earlier" in lowered or "later" in lowered or "before" in lowered or "after" in lowered:
            return "TEMPORAL_COMPARISON"
        if "smaller" in lowered or "larger" in lowered or "more" in lowered or "less" in lowered:
            return "NUMERIC_COMPARISON"
        if num_relations == 1:
            return "RELATION_COMPOSITION"
        return "RELATION_COMPOSITION"

    def _infer_comparison_operator(self, question: str) -> str:
        """Infer comparison operator from question."""
        lowered = question.casefold()
        if any(word in lowered for word in ["earlier", "smaller", "lower", "before", "first", "least"]):
            return "ARGMIN"
        elif any(word in lowered for word in ["later", "larger", "higher", "after", "last", "most"]):
            return "ARGMAX"
        return ""