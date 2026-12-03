"""LLM-assisted Gold-blind semantic parser with deterministic IR validation.

The model sees only question strings.  Benchmark identifiers, answers,
supporting facts and decompositions are neither accepted nor serialized into
the request.  Returned plans are converted to the same typed IR and rejected
when references, arity or projections are inconsistent.
"""
from __future__ import annotations

from dataclasses import dataclass
import json
from typing import Any, Mapping, Sequence

from .unified_query_ir import (
    Aggregation, Anchor, Comparison, DependencyEdge, Filter, IR_VERSION, Join,
    Operation, Projection, QueryStatus, RelationAtom, TypedVariable,
    UnifiedQueryIR, validate_ir,
)


VERSION = "dccer-llm-assisted-query-ir-v1-20261129"
ALLOWED_OPERATIONS = {value.value: value for value in Operation}


SYSTEM_PROMPT = """You are a semantic parser for multi-hop questions. You receive ONLY question text.
Return one JSON object {"items":[...]} with one item per input index. Never answer a question and never invent benchmark evidence.
Each item must use this schema:
{"i":integer,"operation":one of RELATION_COMPOSITION,BOOLEAN_EQUALITY,BOOLEAN_PREDICATE,ENTITY_SELECTION,TEMPORAL_COMPARISON,NUMERIC_COMPARISON,SET_INTERSECTION,CONSTRAINT_FILTER,AGGREGATION,UNKNOWN,
 "answer_type":string,"branches":[{"anchor":exact question surface,"anchor_type":string,"steps":[{"predicate":short snake_case semantic relation,"object_type":string}]}],
 "post_join_steps":[{"predicate":string,"object_type":string}],"join_kind":string,"comparison_operator":string,"confidence":number,"unsupported_reason":string}.
Represent every dependency needed to derive the answer. Do not compress a 3/4-hop chain. For branch questions put independent roots in branches and any steps after their join in post_join_steps. For comparisons use two branches and the correct operator. Entity-selection answers must be one of the question candidates; Boolean answers are BOOLEAN. If relation semantics cannot be inferred from the question, use UNKNOWN or a nonempty unsupported_reason rather than guessing."""


def request_messages(questions: Sequence[str]) -> list[dict[str, str]]:
    if not questions or any(not isinstance(q, str) or not q.strip() for q in questions):
        raise ValueError("questions must be non-empty strings")
    payload = {"questions": [{"i": index, "question": question} for index, question in enumerate(questions)]}
    return [{"role": "system", "content": SYSTEM_PROMPT},
            {"role": "user", "content": json.dumps(payload, ensure_ascii=False)}]


def _clean_json(text: str) -> dict:
    value = text.strip()
    if value.startswith("```"):
        value = value.split("\n", 1)[1] if "\n" in value else value[3:]
        value = value.rsplit("```", 1)[0]
    parsed = json.loads(value)
    if not isinstance(parsed, dict) or not isinstance(parsed.get("items"), list):
        raise ValueError("response is not an items object")
    return parsed


def _safe_type(value: Any, fallback: str = "ENTITY") -> str:
    text = str(value or fallback).upper().replace(" ", "_")
    return text[:64] if text else fallback


def plan_to_ir(question: str, plan: Mapping[str, Any]) -> UnifiedQueryIR:
    operation = ALLOWED_OPERATIONS.get(str(plan.get("operation", "UNKNOWN")), Operation.UNKNOWN)
    answer_type = _safe_type(plan.get("answer_type"))
    branches = plan.get("branches") if isinstance(plan.get("branches"), list) else []
    post = plan.get("post_join_steps") if isinstance(plan.get("post_join_steps"), list) else []
    confidence = max(0.0, min(1.0, float(plan.get("confidence", 0) or 0)))
    unsupported = str(plan.get("unsupported_reason", "")).strip()
    anchors: list[Anchor] = []
    variables: list[TypedVariable] = []
    atoms: list[RelationAtom] = []
    edges: list[DependencyEdge] = []
    outputs: list[str] = []
    reasons: list[str] = []

    for b, branch in enumerate(branches[:4]):
        if not isinstance(branch, Mapping): continue
        surface = str(branch.get("anchor", "")).strip()
        # Exact case-insensitive surface containment prevents a model-invented
        # bridge from becoming an observable query anchor.
        if not surface or surface.casefold() not in question.casefold():
            reasons.append(f"BRANCH_{b}_ANCHOR_NOT_IN_QUESTION"); continue
        anchor = Anchor(f"a{b}", surface, _safe_type(branch.get("anchor_type")), "QUESTION_LLM_EXTRACTED", confidence)
        anchors.append(anchor); current = anchor.id
        steps = branch.get("steps") if isinstance(branch.get("steps"), list) else []
        for j, step in enumerate(steps[:8]):
            if not isinstance(step, Mapping): continue
            predicate = str(step.get("predicate", "")).strip().casefold().replace(" ", "_")
            if not predicate or predicate in {"unknown", "none"}:
                reasons.append(f"BRANCH_{b}_STEP_{j}_UNRESOLVED"); continue
            variable = TypedVariable(f"v_b{b}_{j}", _safe_type(step.get("object_type")), "INTERMEDIATE", False, confidence)
            atom = RelationAtom(f"r_b{b}_{j}", current, predicate[:96], variable.id,
                                "FORWARD", "LLM_SEMANTIC_PARSE", "QUESTION", confidence, True)
            variables.append(variable); atoms.append(atom)
            edges.append(DependencyEdge(current, variable.id, "RELATION", atom.id)); current = variable.id
        outputs.append(current)

    joins: list[Join] = []
    comparisons: list[Comparison] = []
    aggregations: list[Aggregation] = []
    current = outputs[0] if outputs else ""
    compare_ops = {Operation.BOOLEAN_EQUALITY, Operation.BOOLEAN_PREDICATE, Operation.ENTITY_SELECTION,
                   Operation.TEMPORAL_COMPARISON, Operation.NUMERIC_COMPARISON}
    if operation in compare_ops and len(outputs) >= 2:
        result_type = "BOOLEAN" if operation in {Operation.BOOLEAN_EQUALITY, Operation.BOOLEAN_PREDICATE} else answer_type
        result = TypedVariable("v_compare", result_type, "ANSWER", False, confidence); variables.append(result)
        comparison = Comparison("cmp0", str(plan.get("comparison_operator") or "SELECT").upper(),
                                tuple(outputs[:2]), "question_attribute", result.id,
                                "BOOLEAN" if result_type == "BOOLEAN" else "ENTITY", confidence)
        comparisons.append(comparison)
        edges.extend(DependencyEdge(value, result.id, "COMPARISON", comparison.id) for value in outputs[:2])
        current = result.id
    elif len(outputs) >= 2:
        joined = TypedVariable("v_join", "ENTITY", "JOIN_OUTPUT", False, confidence); variables.append(joined)
        join = Join("join0", str(plan.get("join_kind") or "INTERSECTION").upper(), tuple(outputs), joined.id, confidence)
        joins.append(join); edges.extend(DependencyEdge(value, joined.id, "JOIN", join.id) for value in outputs)
        current = joined.id

    for j, step in enumerate(post[:8]):
        if not current or not isinstance(step, Mapping): continue
        predicate = str(step.get("predicate", "")).strip().casefold().replace(" ", "_")
        if not predicate or predicate in {"unknown", "none"}:
            reasons.append(f"POST_JOIN_STEP_{j}_UNRESOLVED"); continue
        variable = TypedVariable(f"v_post_{j}", _safe_type(step.get("object_type")), "INTERMEDIATE", False, confidence)
        atom = RelationAtom(f"r_post_{j}", current, predicate[:96], variable.id,
                            "FORWARD", "LLM_SEMANTIC_PARSE", "QUESTION", confidence, True)
        variables.append(variable); atoms.append(atom); edges.append(DependencyEdge(current, variable.id, "RELATION", atom.id)); current = variable.id

    if operation == Operation.AGGREGATION and current:
        result = TypedVariable("v_aggregate", "NUMBER", "ANSWER", False, confidence); variables.append(result)
        aggregation = Aggregation("agg0", "COUNT", current, result.id, (), confidence); aggregations.append(aggregation)
        edges.append(DependencyEdge(current, result.id, "AGGREGATION", aggregation.id)); current = result.id

    if unsupported: reasons.append("MODEL_ABSTAIN:" + unsupported[:160])
    if operation == Operation.UNKNOWN: reasons.append("UNKNOWN_OPERATION")
    if not anchors: reasons.append("NO_VALID_QUESTION_ANCHOR")
    if not atoms: reasons.append("NO_RELATION_ATOMS")
    if not current:
        variables.append(TypedVariable("v_unresolved", answer_type, "ANSWER", True, 0)); current = "v_unresolved"
    status = QueryStatus.COMPLETE if not reasons else QueryStatus.UNSUPPORTED if not anchors or not atoms else QueryStatus.PARTIAL
    # Count relation depth independently of branch atom sum.
    max_branch = max((len(branch.get("steps", [])) for branch in branches if isinstance(branch, Mapping)), default=0)
    hop_count = max_branch + len(post)
    ir = UnifiedQueryIR(question, operation, tuple(anchors), tuple(variables), tuple(atoms), tuple(joins), (),
                        tuple(comparisons), tuple(aggregations), Projection(current, "NUMBER" if operation == Operation.AGGREGATION else "BOOLEAN" if operation in {Operation.BOOLEAN_EQUALITY, Operation.BOOLEAN_PREDICATE} else answer_type),
                        tuple(edges), hop_count, len(atoms), confidence, status, tuple(reasons),
                        (f"parser={VERSION}", "input=question_only", "validated=true"), IR_VERSION, False)
    fatal = [issue.code for issue in validate_ir(ir) if issue.fatal]
    if fatal:
        return UnifiedQueryIR(question, operation, tuple(anchors), tuple(variables), tuple(atoms), tuple(joins), (),
                              tuple(comparisons), tuple(aggregations), ir.projection, tuple(edges), max(hop_count, 0),
                              len(atoms), confidence, QueryStatus.PARTIAL, tuple(reasons + ["VALIDATION:" + ",".join(fatal)]),
                              ir.parser_trace, IR_VERSION, False)
    return ir


def parse_response(questions: Sequence[str], text: str) -> list[UnifiedQueryIR]:
    raw = _clean_json(text); by_index = {int(item.get("i", -1)): item for item in raw["items"] if isinstance(item, Mapping)}
    return [plan_to_ir(question, by_index.get(index, {"operation": "UNKNOWN", "unsupported_reason": "MISSING_ITEM"}))
            for index, question in enumerate(questions)]

