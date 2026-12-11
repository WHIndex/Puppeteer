"""Example usage of the clean contract audit package.

This demonstrates the complete pipeline for:
1. Question decomposition
2. Contract assembly
3. Target planning
4. Passage construction
"""

from clean_contract_audit import (
    PatternQuestionDecomposer,
    ContractAssembler,
    ContractAuditPipeline,
    FactConstructor,
    IndependentPassageVerifier,
    BudgetedPassageSearcher,
)


def demonstrate_question_decomposition():
    """Demonstrate question decomposition for different question types."""
    decomposer = PatternQuestionDecomposer()

    questions = [
        "Which work is directed by Person A?",
        "Which film has the earlier-born director?",
        "What is the nationality of the director of Person A's work?",
        "Do Person A and Person B share the same nationality?",
    ]

    print("=" * 60)
    print("Question Decomposition Examples")
    print("=" * 60)

    for q in questions:
        subquestions = decomposer.decompose(q)
        print(f"\nQuestion: {q}")
        print(f"  Subquestions: {len(subquestions)}")
        for sq in subquestions:
            print(f"    - {sq.subquestion_id}: {sq.text}")
            print(f"      Relation: {sq.relation.predicate}")
            print(f"      Depends on: {sq.depends_on}")


def demonstrate_contract_assembly():
    """Demonstrate contract assembly from subquestions."""
    decomposer = PatternQuestionDecomposer()
    assembler = ContractAssembler()

    question = "Which work is directed by Person A?"
    subquestions = decomposer.decompose(question)
    contract = assembler.assemble(question, subquestions)

    print("\n" + "=" * 60)
    print("Contract Assembly Example")
    print("=" * 60)
    print(f"Question: {question}")
    print(f"Contract valid: {contract is not None}")
    if contract:
        print(f"  Anchors: {[a.surface for a in contract.anchors]}")
        print(f"  Variables: {[v.variable_id for v in contract.variables]}")
        print(f"  Relations: {[r.predicate for r in contract.relations]}")
        print(f"  Final operation: {contract.final_operation}")
        print(f"  Projection: {contract.projection_variable}")


def demonstrate_end_to_end_pipeline():
    """Demonstrate the complete end-to-end pipeline from question to passage."""
    from clean_contract_audit import ContractAuditPipeline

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
    )

    print("\n" + "=" * 60)
    print("End-to-End Pipeline Example")
    print("=" * 60)

    # Step 1: Plan from natural language question
    question = "Which work is directed by Person A?"
    print(f"Question: {question}")

    # Provide admissible answers for target selection
    admissible = ["Work One", "Work Two", "Work Three"]
    plan = pipeline.plan_from_question(question, admissible_answers=admissible)
    if plan:
        print(f"  Contract valid: True")
        print(f"  Estimated answer: {plan.estimated_answer}")
        print(f"  Target answer: {plan.target_answer}")
        print(f"  Contract relations: {[r.predicate for r in plan.contract.relations]}")

        # Step 2: Construct passage
        passage = pipeline.construct_passage(plan, budget=100)
        if passage:
            print(f"\n  Verified passage:")
            print(f"    Semantic score: {passage.semantic_score:.3f}")
            print(f"    Token cost: {passage.passage.token_cost}")
            print(f"    Text: {passage.passage.text[:150]}...")
        else:
            print("  Passage construction failed")
    else:
        print("  Planning failed")


def demonstrate_passage_construction():
    """Demonstrate target-conditioned passage construction."""
    from clean_contract_audit.contracts import Anchor, DependencyContract, RelationRequirement, Variable

    # Create a simple contract
    contract = DependencyContract(
        question="Which work is directed by Person A?",
        anchors=(Anchor("a1", "Person A", "PERSON"),),
        variables=(Variable("v1", "WORK"),),
        relations=(RelationRequirement("r1", "a1", "directed", "v1", "FORWARD"),),
        dependencies=(),
        final_operation="RELATION_COMPOSITION",
        projection_variable="v1",
        answer_type="ENTITY",
    )

    # Construct target-consistent facts
    fact_constructor = FactConstructor()
    binding = fact_constructor.construct(
        contract,
        target_answer="Work Two",
        entity_values={"a1": "Person A", "v1": "Work Two"},
    )

    print("\n" + "=" * 60)
    print("Passage Construction Example")
    print("=" * 60)
    print(f"Target answer: Work Two")
    print(f"Binding facts: {len(binding.facts) if binding else 0}")

    if binding:
        # Search for best passage
        verifier = IndependentPassageVerifier(tokenizer=lambda text: len(text.split()))
        searcher = BudgetedPassageSearcher(verifier, max_candidates=20)
        result = searcher.search(contract, "Work Two", binding, budget=100)

        if result:
            print(f"\nBest passage found:")
            print(f"  Semantic score: {result.semantic_score:.3f}")
            print(f"  Token cost: {result.passage.token_cost}")
            print(f"  Text preview: {result.passage.text[:100]}...")


if __name__ == "__main__":
    demonstrate_question_decomposition()
    demonstrate_contract_assembly()
    demonstrate_end_to_end_pipeline()
    demonstrate_passage_construction()
    print("\n" + "=" * 60)
    print("All demonstrations completed successfully!")
    print("=" * 60)
