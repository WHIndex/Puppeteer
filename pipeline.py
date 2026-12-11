"""End-to-end contract planning and passage construction pipeline."""
from __future__ import annotations
from typing import Any, Iterable
from .contract_builder import ContractBuilder
from .contracts import CandidateBinding, DependencyContract, TargetPlan
from .passage_construction import BudgetedPassageSearcher, FactConstructor, IndependentPassageVerifier, VerifiedPassage
from .question_decomposition import ContractAssembler, PatternQuestionDecomposer, QuestionDecomposer
from .reasoning_chains import enumerate_reasoning_chains
from .retrieval_and_planning import DependencyGuidedRetriever, ReferenceAnswerEstimator, RetrievalPolicy, SemanticTargetSelector
from .typed_dependency_graph import build_typed_graph, graph_integrity


class ContractAuditPipeline:
    def __init__(
        self,
        retriever=None,
        corpus: Iterable[str] = (),
        scorer=None,
        tokenizer=None,
        policy: RetrievalPolicy | None = None,
        decomposer: QuestionDecomposer | None = None,
    ):
        self.retriever = retriever
        self.corpus = list(corpus)
        self.scorer = scorer
        self.tokenizer = tokenizer
        self.policy = policy or RetrievalPolicy()
        self.decomposer = decomposer or PatternQuestionDecomposer()
        self.assembler = ContractAssembler()

    def plan_from_question(
        self,
        question: str,
        admissible_answers: Iterable[str] | None = None,
    ) -> TargetPlan | None:
        """End-to-end pipeline: question -> decomposition -> contract -> target plan."""
        # Step 1: Decompose question into atomic subquestions
        subquestions = self.decomposer.decompose(question)
        if not subquestions:
            return None

        # Step 2: Assemble dependency contract
        contract = self.assembler.assemble(question, subquestions)
        if contract is None:
            return None

        # Step 3: Plan target using the assembled contract
        return self.plan_target_from_contract(contract, admissible_answers)

    def plan_target_from_contract(
        self,
        contract: DependencyContract,
        admissible_answers: Iterable[str] | None = None,
    ) -> TargetPlan | None:
        """Plan target from an already-assembled contract."""
        if self.retriever is None:
            return None

        # Step 4: Dependency-guided retrieval
        evidence, _ = DependencyGuidedRetriever(self.retriever, self.corpus, self.policy).retrieve(contract)

        # Step 5: Enumerate reasoning chains from evidence
        chains = enumerate_reasoning_chains(contract, evidence)
        if not chains:
            return None

        # Step 6: Estimate reference answer from best chain
        best_chain = chains[0]  # Already sorted by score
        estimate = ReferenceAnswerEstimator(self.scorer).estimate(contract, evidence)
        if estimate.answer is None:
            # Fallback: use chain's derived answer
            from .contracts import ReferenceEstimate
            estimate = ReferenceEstimate(
                answer=best_chain.derived_answer,
                score=best_chain.score,
                candidates=(best_chain.derived_answer,),
                evidence_ids=best_chain.provenance,
                fallback_used=True,
                uncertainty=1.0 - best_chain.score,
            )

        # Step 7: Select semantic target with evidence context
        target = SemanticTargetSelector().select(contract, estimate, admissible_answers, evidence)
        if target is None or estimate.answer is None:
            return None

        # Create and freeze the target plan
        plan = TargetPlan(contract.question, contract, estimate.answer, target, estimate)
        return plan.freeze()

    def plan_target(self, contract_payload: dict[str, Any], admissible_answers: Iterable[str] | None = None) -> TargetPlan | None:
        """Backward-compatible: plan from contract payload dict."""
        contract = ContractBuilder().build(contract_payload)
        if contract is None:
            return None
        return self.plan_target_from_contract(contract, admissible_answers)

    def construct_passage(self, plan: TargetPlan, budget: int, entity_values: dict[str, str] | None = None, relation_values: dict[str, tuple[str, str]] | None = None) -> VerifiedPassage | None:
        constructor = FactConstructor()
        binding = constructor.construct(plan.contract, plan.target_answer, entity_values, relation_values)
        if binding is None:
            return None
        if self.tokenizer is None:
            return None
        verifier = IndependentPassageVerifier(tokenizer=self.tokenizer)
        return BudgetedPassageSearcher(verifier=verifier).search(plan.contract, plan.target_answer, binding, budget)

    def validate_legacy_binding(self, ir: dict[str, Any], plan: dict[str, Any]) -> dict[str, Any]:
        graph = build_typed_graph(ir, plan)
        integrity = graph_integrity(graph)
        return {"graph": graph.to_dict(), "integrity": integrity}

    def _bindings_from_evidence(self, contract, evidence):
        bindings = CandidateBinding()
        for item in evidence:
            relation_id = str(item.get("relation_id") or "")
            relation = contract.relation_map.get(relation_id)
            if relation is None:
                continue
            fact = {
                "relation_id": relation_id,
                "subject": str(item.get("subject") or item.get("query") or relation.subject),
                "subject_id": relation.subject,
                "predicate": relation.predicate,
                "object": str(item.get("object") or item.get("answer") or item.get("candidate_answer") or relation.object),
                "object_id": relation.object,
                "direction": relation.direction,
                "source_document": item.get("document_id"),
                "text_span": str(item.get("text_span") or item.get("text") or ""),
            }
            bindings.facts.append(fact)
            bindings.bindings.setdefault(relation.subject, fact["subject"])
            bindings.bindings.setdefault(relation.object, fact["object"])
            bindings.provenance[relation_id] = str(item.get("document_id") or "retrieved")
        return bindings
