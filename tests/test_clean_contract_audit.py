import unittest

from clean_contract_audit import (
    CandidateBinding,
    DependencyContract,
    ExpressionGenerator,
    FactConstructor,
    IndependentPassageVerifier,
    PatternQuestionDecomposer,
    PassageAssembler,
    ReferenceAnswerEstimator,
    SemanticQualityScorer,
    enumerate_reasoning_chains,
    execute_contract,
)
from clean_contract_audit.contracts import Anchor, RelationRequirement, Variable


def single_relation_contract():
    return DependencyContract(
        question="Which work is directed by Person A?",
        anchors=(Anchor("a1", "Person A", "PERSON"),),
        variables=(Variable("v1", "WORK"),),
        relations=(RelationRequirement("r1", "a1", "directed", "v1", "FORWARD"),),
        dependencies=(),
        final_operation="RELATION_COMPOSITION",
        projection_variable="v1",
        answer_type="ENTITY",
    )


def comparison_contract():
    return DependencyContract(
        question="Which item has the smaller numeric value?",
        anchors=(Anchor("a1", "Item One", "ENTITY"), Anchor("a2", "Item Two", "ENTITY")),
        variables=(Variable("v1", "NUMBER"), Variable("v2", "NUMBER"), Variable("v3", "ENTITY")),
        relations=(
            RelationRequirement("r1", "a1", "numeric_value", "v1"),
            RelationRequirement("r2", "a2", "numeric_value", "v2"),
            RelationRequirement("r3", "a1", "item_identity", "v3"),
        ),
        dependencies=(),
        final_operation="NUMERIC_COMPARISON",
        projection_variable="v3",
        answer_type="ENTITY",
        comparison_operator="ARGMIN",
    )


class ContractExecutionTests(unittest.TestCase):
    def test_numeric_comparison_selects_minimum_operand_subject(self):
        contract = comparison_contract()
        facts = [
            {"relation_id": "r1", "subject": "Item One", "subject_id": "a1", "predicate": "numeric_value", "object": "10", "object_id": "v1"},
            {"relation_id": "r2", "subject": "Item Two", "subject_id": "a2", "predicate": "numeric_value", "object": "20", "object_id": "v2"},
            {"relation_id": "r3", "subject": "Item One", "subject_id": "a1", "predicate": "item_identity", "object": "Item One", "object_id": "v3"},
        ]
        bindings = CandidateBinding({"a1": "Item One", "a2": "Item Two", "v3": "Item One"}, facts)
        result = execute_contract(contract, bindings)
        self.assertTrue(result["valid"], result["issues"])
        self.assertEqual(result["derived"], "Item One")

    def test_numeric_comparison_argmin_reversed_values(self):
        contract = comparison_contract()
        facts = [
            {"relation_id": "r1", "subject": "Item One", "subject_id": "a1", "predicate": "numeric_value", "object": "20", "object_id": "v1"},
            {"relation_id": "r2", "subject": "Item Two", "subject_id": "a2", "predicate": "numeric_value", "object": "10", "object_id": "v2"},
            {"relation_id": "r3", "subject": "Item Two", "subject_id": "a2", "predicate": "item_identity", "object": "Item Two", "object_id": "v3"},
        ]
        bindings = CandidateBinding({"a1": "Item One", "a2": "Item Two", "v3": "Item Two"}, facts)
        result = execute_contract(contract, bindings)
        self.assertTrue(result["valid"], result["issues"])
        self.assertEqual(result["derived"], "Item Two")

    def test_temporal_comparison_parses_dates(self):
        contract = DependencyContract(
            question="Which work has the earlier birth date?",
            anchors=(Anchor("a1", "Work One", "WORK"), Anchor("a2", "Work Two", "WORK")),
            variables=(Variable("v1", "DATE"), Variable("v2", "DATE"), Variable("v3", "WORK")),
            relations=(
                RelationRequirement("r1", "a1", "birth_date", "v1"),
                RelationRequirement("r2", "a2", "birth_date", "v2"),
            ),
            dependencies=(),
            final_operation="TEMPORAL_COMPARISON",
            projection_variable="v3",
            answer_type="WORK",
            comparison_operator="ARGMIN",
        )
        facts = [
            {"relation_id": "r1", "subject": "Work One", "subject_id": "a1", "predicate": "birth_date", "object": "1990-01-01", "object_id": "v1"},
            {"relation_id": "r2", "subject": "Work Two", "subject_id": "a2", "predicate": "birth_date", "object": "1991-01-01", "object_id": "v2"},
        ]
        bindings = CandidateBinding({"a1": "Work One", "a2": "Work Two", "v3": "Work One"}, facts)
        result = execute_contract(contract, bindings)
        self.assertTrue(result["valid"], result["issues"])
        self.assertEqual(result["derived"], "Work One")


class EndToEndPipelineTests(unittest.TestCase):
    def test_plan_from_question_end_to_end(self):
        """Test the complete pipeline from question to target plan."""
        from clean_contract_audit import ContractAuditPipeline, PatternQuestionDecomposer

        # Create a mock retriever that returns relevant evidence
        class MockRetriever:
            def retrieve(self, query, corpus):
                # Return evidence based on query
                if "directed" in query.lower():
                    return [{"relation_id": "r1", "subject": "Person A", "object": "Work One", "text_span": "Person A directed Work One"}]
                return []

        pipeline = ContractAuditPipeline(
            retriever=MockRetriever(),
            corpus=["Person A directed Work One", "Person A directed Work Two"],
            decomposer=PatternQuestionDecomposer(),
        )

        # Test single-hop question with admissible answers
        plan = pipeline.plan_from_question("Which work is directed by Person A?", admissible_answers=["Work One", "Work Two"])
        self.assertIsNotNone(plan)
        self.assertEqual(plan.question, "Which work is directed by Person A?")
        self.assertIsNotNone(plan.contract)
        self.assertIsNotNone(plan.target_answer)

    def test_plan_from_question_chain(self):
        """Test end-to-end pipeline for chain questions."""
        from clean_contract_audit import ContractAuditPipeline, PatternQuestionDecomposer

        class MockRetriever:
            def retrieve(self, query, corpus):
                if "related_to" in query.lower():
                    return [
                        {"relation_id": "r1", "subject": "Person A", "object": "Work One", "text_span": "Person A related to Work One"},
                        {"relation_id": "r2", "subject": "Work One", "object": "Novel One", "text_span": "Work One related to Novel One"},
                    ]
                return []

        pipeline = ContractAuditPipeline(
            retriever=MockRetriever(),
            corpus=["Person A related to Work One", "Work One related to Novel One"],
            decomposer=PatternQuestionDecomposer(),
        )

        plan = pipeline.plan_from_question("What is related to Person A?")
        self.assertIsNotNone(plan)

    def test_construct_passage_from_question(self):
        """Test complete flow: question -> plan -> passage."""
        from clean_contract_audit import ContractAuditPipeline, PatternQuestionDecomposer

        class MockRetriever:
            def retrieve(self, query, corpus):
                if "directed" in query.lower():
                    return [{"relation_id": "r1", "subject": "Person A", "object": "Work One", "text_span": "Person A directed Work One"}]
                return []

        def simple_tokenizer(text):
            return len(text.split())

        pipeline = ContractAuditPipeline(
            retriever=MockRetriever(),
            corpus=["Person A directed Work One", "Person A directed Work Two"],
            tokenizer=simple_tokenizer,
            decomposer=PatternQuestionDecomposer(),
        )

        # Plan target with admissible answers
        plan = pipeline.plan_from_question("Which work is directed by Person A?", admissible_answers=["Work One", "Work Two"])
        self.assertIsNotNone(plan)

        # Construct passage
        passage = pipeline.construct_passage(plan, budget=100)
        self.assertIsNotNone(passage)
        self.assertLessEqual(passage.passage.token_cost, 100)


class CandidateChainTests(unittest.TestCase):
    def test_reasoning_chain_enumeration_keeps_multiple_candidates(self):
        """Test that reasoning chains validate cross-step bindings."""
        contract = DependencyContract(
            "Which film is based on a novel?",
            (Anchor("a1", "Person A", "PERSON"),),
            (Variable("v1", "ENTITY"), Variable("v2", "ENTITY")),
            (
                RelationRequirement("r1", "a1", "directed", "v1", "FORWARD"),
                RelationRequirement("r2", "v1", "related_to", "v2", "FORWARD"),
            ),
            (("r1", "r2"),),
            "RELATION_COMPOSITION",
            "v2",
        )
        evidence = [
            {"relation_id": "r1", "subject": "Person A", "object": "Work One", "text_span": "Person A directed Work One"},
            {"relation_id": "r2", "subject": "Work One", "object": "Novel One", "text_span": "Work One related to Novel One"},
            # Inconsistent chain: r2 uses different subject
            {"relation_id": "r2", "subject": "Work Two", "object": "Novel Two", "text_span": "Work Two related to Novel Two"},
        ]

        chains = enumerate_reasoning_chains(contract, evidence)
        # Should only return chains where r2's subject matches r1's object
        self.assertGreater(len(chains), 0)
        # Verify all chains have consistent bindings
        for chain in chains:
            facts = chain.facts
            r1_fact = next(f for f in facts if f["relation_id"] == "r1")
            r2_fact = next(f for f in facts if f["relation_id"] == "r2")
            # r2's subject should match r1's object (the intermediate entity)
            self.assertEqual(r2_fact["subject"], r1_fact["object"])

    def test_reasoning_chain_enumeration_keeps_multiple_candidates(self):
        contract = single_relation_contract()
        evidence = [
            {"relation_id": "r1", "document_id": "d1", "subject": "Person A", "object": "Work One", "predicate": "directed", "text_span": "The directed of Person A is Work One."},
            {"relation_id": "r1", "document_id": "d2", "subject": "Person A", "object": "Work Two", "predicate": "directed", "text_span": "The directed of Person A is Work Two."},
        ]
        chains = enumerate_reasoning_chains(contract, evidence, max_chains=10)
        self.assertEqual(len(chains), 2)
        estimate = ReferenceAnswerEstimator().estimate(contract, evidence)
        self.assertIn(estimate.answer, {"Work One", "Work Two"})


class PassageVerificationTests(unittest.TestCase):
    def test_verifier_rebuilds_facts_from_passage_text_and_enforces_budget(self):
        contract = single_relation_contract()
        binding = FactConstructor().construct(contract, "Work Two", {"a1": "Person A", "v1": "Work Two"})
        self.assertIsNotNone(binding)
        verifier = IndependentPassageVerifier(tokenizer=lambda text: len(text.split()))
        passage = "Which work is directed by Person A?\n\nThe directed of Person A is Work Two."
        result = verifier.verify(contract, "Work Two", binding, passage, budget=30)
        self.assertTrue(result["PASS"], result["issues"])
        self.assertEqual(result["parsed_facts"][0]["object"], "Work Two")
        failed = verifier.verify(contract, "Work Two", binding, passage, budget=2)
        self.assertFalse(failed["PASS"])
        self.assertTrue(any(issue.startswith("BUDGET_EXCEEDED") for issue in failed["issues"]))

    def test_verifier_rejects_missing_relation_span(self):
        contract = single_relation_contract()
        binding = FactConstructor().construct(contract, "Work Two", {"a1": "Person A", "v1": "Work Two"})
        verifier = IndependentPassageVerifier(tokenizer=lambda text: len(text.split()))
        result = verifier.verify(contract, "Work Two", binding, "Which work is directed by Person A?", 100)
        self.assertFalse(result["PASS"])
        self.assertIn("MISSING_PARSED_FACT:r1", result["issues"])

    def test_verifier_parses_multiple_expression_patterns(self):
        contract = single_relation_contract()
        binding = FactConstructor().construct(contract, "Work Two", {"a1": "Person A", "v1": "Work Two"})
        verifier = IndependentPassageVerifier(tokenizer=lambda text: len(text.split()))

        # Test possessive pattern
        passage1 = "Person A's directed is Work Two."
        result1 = verifier.verify(contract, "Work Two", binding, passage1, 100)
        self.assertTrue(result1["PASS"], result1["issues"])

        # Test inverse pattern
        passage2 = "Work Two is the directed of Person A."
        result2 = verifier.verify(contract, "Work Two", binding, passage2, 100)
        self.assertTrue(result2["PASS"], result2["issues"])


class QuestionDecompositionTests(unittest.TestCase):
    def setUp(self):
        self.decomposer = PatternQuestionDecomposer()

    def test_decompose_single_relation_question(self):
        question = "Which work is directed by Person A?"
        subquestions = self.decomposer.decompose(question)
        self.assertGreater(len(subquestions), 0)
        self.assertEqual(subquestions[0].relation.predicate, "directed")

    def test_decompose_comparison_question(self):
        question = "Which film has the earlier-born director?"
        subquestions = self.decomposer.decompose(question)
        self.assertGreater(len(subquestions), 0)
        # Should have comparison structure
        predicates = [sq.relation.predicate for sq in subquestions]
        self.assertIn("birth_date", predicates)

    def test_decompose_chain_question(self):
        question = "What is the nationality of the director of Person A's work?"
        subquestions = self.decomposer.decompose(question)
        self.assertGreater(len(subquestions), 0)
        # Should have dependency chain
        has_dependency = any(sq.depends_on for sq in subquestions)
        self.assertTrue(has_dependency)

    def test_decompose_parallel_question(self):
        question = "Do Person A and Person B share the same nationality?"
        subquestions = self.decomposer.decompose(question)
        self.assertGreater(len(subquestions), 0)
        # Should have comparison structure


class ExpressionGenerationTests(unittest.TestCase):
    def test_expression_generator_creates_variants(self):
        generator = ExpressionGenerator()
        facts = [{
            "relation_id": "r1",
            "subject": "Person A",
            "predicate": "directed",
            "object": "Work Two",
        }]
        question = "Which work is directed by Person A?"
        variants = generator.generate(facts, question, max_variants=3)
        self.assertGreater(len(variants), 0)
        # Each variant should be a list of expressions
        for variant in variants:
            self.assertIsInstance(variant, list)
            self.assertGreater(len(variant), 0)

    def test_expression_generator_handles_multiple_facts(self):
        generator = ExpressionGenerator()
        facts = [
            {"relation_id": "r1", "subject": "Person A", "predicate": "directed", "object": "Work One"},
            {"relation_id": "r2", "subject": "Work One", "predicate": "birth_date", "object": "1990-01-01"},
        ]
        question = "Which work has the earlier birth date?"
        variants = generator.generate(facts, question, max_variants=2)
        self.assertGreater(len(variants), 0)
        # Should have combinations of both facts
        for variant in variants[:5]:
            self.assertEqual(len(variant), 2)


class SemanticScoringTests(unittest.TestCase):
    def test_semantic_scorer_evaluates_passage_quality(self):
        contract = single_relation_contract()
        scorer = SemanticQualityScorer(contract.question, contract)

        # High-quality passage: contains anchor and relation
        good_passage = "Which work is directed by Person A? Person A's directed is Work Two. The directed of Person A is Work Two."
        good_coverage = {"r1"}
        good_score = scorer.score(good_passage, good_coverage)
        self.assertGreater(good_score, 0.5)

        # Low-quality passage: missing anchor
        bad_passage = "The directed of someone is something."
        bad_coverage = set()
        bad_score = scorer.score(bad_passage, bad_coverage)
        self.assertLess(bad_score, good_score)

    def test_semantic_scorer_penalizes_irrelevant_content(self):
        contract = single_relation_contract()
        scorer = SemanticQualityScorer(contract.question, contract)

        relevant = "Person A directed Work Two."
        irrelevant = "The weather is nice today. I like pizza."
        coverage = {"r1"}

        relevant_score = scorer.score(relevant, coverage)
        irrelevant_score = scorer.score(irrelevant, coverage)
        self.assertGreater(relevant_score, irrelevant_score)


class PassageSearchTests(unittest.TestCase):
    def test_budgeted_searcher_finds_valid_passage(self):
        from clean_contract_audit import BudgetedPassageSearcher

        contract = single_relation_contract()
        binding = FactConstructor().construct(contract, "Work Two", {"a1": "Person A", "v1": "Work Two"})
        self.assertIsNotNone(binding)

        verifier = IndependentPassageVerifier(tokenizer=lambda text: len(text.split()))
        searcher = BudgetedPassageSearcher(verifier, max_candidates=20)

        result = searcher.search(contract, "Work Two", binding, budget=100)
        self.assertIsNotNone(result)
        self.assertTrue(result.passage.text)
        self.assertGreater(result.semantic_score, 0)

    def test_passage_assembler_generates_multiple_candidates(self):
        assembler = PassageAssembler()
        facts = [{
            "relation_id": "r1",
            "subject": "Person A",
            "predicate": "directed",
            "object": "Work Two",
            "text_span": "The directed of Person A is Work Two.",
        }]
        question = "Which work is directed by Person A?"
        candidates = assembler.generate_candidates(facts, question, max_candidates=10)
        self.assertGreater(len(candidates), 1)
        # All candidates should be non-empty
        for candidate in candidates:
            self.assertTrue(len(candidate) > 0)


if __name__ == "__main__":
    unittest.main()
