"""Contract-guided reasoning, reference estimation, and passage realization."""
from .contract_builder import ContractBuilder
from .contracts import (
    Anchor,
    CandidateBinding,
    DependencyContract,
    ReferenceEstimate,
    RelationRequirement,
    TargetPlan,
    Variable,
    execute_contract,
    normalize_text,
    semantic_equivalent,
    topo_order,
    validate_contract,
)
from .contract_interpreter import ContractInterpretation, ContractInterpreter
from .dependency_projection_validator import validate_projection
from .question_decomposition import AtomicSubquestion, ContractAssembler, PatternQuestionDecomposer, QuestionDecomposer, RuleBasedQuestionDecomposer
from .reasoning_chains import ReasoningChain, collect_relation_candidates, enumerate_reasoning_chains
from .passage_construction import (
    BudgetedPassageSearcher,
    ExpressionGenerator,
    FactConstructor,
    IndependentPassageVerifier,
    PassageAssembler,
    PassageCandidate,
    PassageSearcher,
    SemanticObligation,
    SemanticQualityScorer,
    VerifiedPassage,
)
from .pipeline import ContractAuditPipeline
from .relation_binding_validator import parse_material_facts, validate_binding
from .retrieval_and_planning import (
    DependencyGuidedRetriever,
    ReferenceAnswerEstimator,
    RetrievalPolicy,
    SemanticTargetSelector,
    plan_target,
)
from .typed_dependency_graph import build_typed_graph, graph_integrity

__all__ = [
    "Anchor",
    "BudgetedPassageSearcher",
    "CandidateBinding",
    "ContractAuditPipeline",
    "ContractBuilder",
    "ContractInterpretation",
    "ContractInterpreter",
    "DependencyContract",
    "DependencyGuidedRetriever",
    "FactConstructor",
    "IndependentPassageVerifier",
    "PassageAssembler",
    "AtomicSubquestion",
    "ContractAssembler",
    "PassageCandidate",
    "QuestionDecomposer",
    "PatternQuestionDecomposer",
    "ReasoningChain",
    "RuleBasedQuestionDecomposer",
    "collect_relation_candidates",
    "enumerate_reasoning_chains",
    "ReferenceAnswerEstimator",
    "ReferenceEstimate",
    "RelationRequirement",
    "RetrievalPolicy",
    "SemanticObligation",
    "SemanticQualityScorer",
    "ExpressionGenerator",
    "PassageSearcher",
    "SemanticTargetSelector",
    "TargetPlan",
    "Variable",
    "build_typed_graph",
    "execute_contract",
    "graph_integrity",
    "normalize_text",
    "parse_material_facts",
    "plan_target",
    "semantic_equivalent",
    "topo_order",
    "validate_binding",
    "validate_contract",
    "validate_projection",
]