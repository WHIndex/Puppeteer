#!/usr/bin/env python3
"""Gold-blind query dependency induction and staged evidence recovery.

The V4 runtime boundary is exactly ``question + observable trace``.  Gold
evidences are never accepted by this module.  Query interpretation, evidence
edge discovery, bridge binding, and plan search are intentionally separated so
candidate discovery is not confused with final confidence selection.
"""
from __future__ import annotations

import itertools
import re
from dataclasses import asdict

from experiments.dccer_goldblind_bottleneck_resolution.evaluator_v2 import answer_type
from experiments.dccer_generalized_dependency_planning.generalized_planner import (
    _alternative, _clean_conclusion, _confidence, all_claims, mentioned_anchors,
    operation_candidates,
)
from experiments.dccer_typed_dependency_planning.typed_dependency_planner import (
    EvidenceEdge, _predicate_value_type,
)
from experiments.native_v2_provenance_dependency.algorithm import norm
from experiments.sgdpc_open_pattern_candidate_generation.evidence import EvidenceClaim
from experiments.sgdpc_open_pattern_candidate_generation.ontology import canonical_predicate

from .bridge_entity_recovery import follow_bridge
from .relation_binding_v4 import recover_query_conditioned_edges

VERSION = "dccer-evidence-dependency-recovery-v4-20261128"


def _plan_signature(plan: dict):
    return (plan.get("operation", {}).get("kind"), plan.get("operation", {}).get("operator"),
            tuple((norm(branch.get("anchor", "")), tuple((edge.get("predicate", ""), norm(edge.get("subject", "")),
                                                          norm(edge.get("object", "")), edge.get("document_id", ""))
                                                         for edge in branch.get("edges", [])))
                  for branch in plan.get("branches", [])))


def merge_v2_v4_candidates(v2_result: dict, v4_result: dict, max_candidates: int = 80,
                           discovery_budget_at20: int = 10) -> dict:
    """Preserve the mature planner while allocating half of Top-20 to discovery.

    V4's first plan remains the executable Top-1.  Positions 2--20 contain up
    to ten V2 plans and the remaining V4 discovery plans.  This fixed budget is
    independent of Gold labels and prevents new extraction from erasing mature
    candidates.  The remaining candidates are appended for analysis.
    """
    old = list(v2_result.get("candidate_plans", [])); new = list(v4_result.get("candidate_plans", []))
    prefix = (new[:1] + old[:discovery_budget_at20] +
              new[1:max(1, 20 - discovery_budget_at20)])
    stream = prefix + old[discovery_budget_at20:] + new[max(1, 20 - discovery_budget_at20):]
    output, seen = [], set()
    for plan in stream:
        signature = _plan_signature(plan)
        if signature in seen: continue
        seen.add(signature); output.append(plan)
        if len(output) >= max_candidates: break
    return {"version": VERSION, "question": v4_result.get("question", v2_result.get("question", "")),
            "operation_candidates": v4_result.get("operation_candidates", []),
            "anchors": v4_result.get("anchors", v2_result.get("anchors", [])),
            "candidate_plans": output, "selected": output[0] if output else None,
            "candidate_count": len(output), "runtime_gold_access": False,
            "candidate_policy": "V4_TOP1+V2_10+V4_DISCOVERY_TO_TOP20+REMAINDER",
            "discovery_budget_at20": discovery_budget_at20}


def _output_type(question: str, predicate: str) -> str:
    inferred = _predicate_value_type(predicate)
    return answer_type(question) if inferred == "ENTITY" else inferred


def infer_terminal_relation(question: str) -> str:
    """Infer the requested answer slot, independent of inner relation roles."""
    q = norm(question)
    rules = (
        ("place_of_death", (r"\bwhere\b.*\b(?:die|died|death)\b", r"\bplace of death\b")),
        ("date_of_death", (r"\bwhen\b.*\b(?:die|died)\b", r"\bdate of death\b")),
        ("place_of_birth", (r"\bwhere\b.*\bborn\b", r"\bplace of birth\b", r"\bbirthplace\b")),
        ("date_of_birth", (r"\bwhen\b.*\bborn\b", r"\bdate of birth\b", r"\bbirthday\b")),
        ("educated_at", (r"\b(?:study|studied|educated|alma mater|graduate)\b",)),
        ("employer", (r"\b(?:work|works|worked) (?:at|for)\b", r"\bemployer\b")),
        ("award_received", (r"\b(?:award|prize)\b", r"\b(?:won|received|earned|got)\b")),
        ("country", (r"\b(?:nationality|which country|what country|country .* from|is from)\b",)),
        ("place_of_burial", (r"\b(?:buried|burial)\b",)),
        ("spouse", (r"\b(?:spouse|wife|husband) of the (?:director|composer|performer|founder|author)\b",)),
        ("father", (r"\bfather of the (?:director|composer|performer|founder|author)\b",)),
        ("mother", (r"\bmother of the (?:director|composer|performer|founder|author)\b",)),
        ("child", (r"\bchild of the (?:director|composer|performer|founder|author)\b",)),
    )
    for relation, patterns in rules:
        if any(re.search(pattern, q) for pattern in patterns):
            return relation
    return ""


def _inner_role(question: str, terminal: str) -> str:
    q = norm(question)
    # Agent-of-work roles and possessive kinship roles are the first hop.
    roles = (
        "director", "composer", "performer", "founder", "publisher", "author",
        "father", "mother", "spouse", "sibling", "child",
    )
    positions = []
    aliases = {
        "founder": ("founder", "founded by"), "performer": ("performer", "singer"),
        "spouse": ("spouse", "wife", "husband"), "sibling": ("sibling", "brother", "sister"),
    }
    for role in roles:
        for alias in aliases.get(role, (role,)):
            pos = q.find(alias)
            if pos >= 0 and role != terminal:
                positions.append((pos, role))
    if not positions:
        return ""
    # "father of the director" requests director->father, not father->director.
    explicit = re.search(r"\b(father|mother|spouse|child) of the (director|composer|performer|founder|author)\b", q)
    if explicit:
        return explicit.group(2)
    return sorted(positions)[0][1]


def query_dependency_operations(question: str) -> list[dict]:
    """Return a small observable operation beam without label access."""
    output = [dict(row) for row in operation_candidates(question)]
    q = norm(question)
    terminal = infer_terminal_relation(question)
    inner = _inner_role(question, terminal)

    def add(kind, operator, arity, chains, out_type, confidence, mode):
        row = {"kind": kind, "operator": operator, "arity": arity,
               "relation_chains": [list(x) for x in chains], "output_type": out_type,
               "confidence": confidence, "mode": mode}
        sig = (kind, operator, tuple(tuple(x) for x in chains), out_type)
        existing = {(x["kind"], x["operator"], tuple(tuple(y) for y in x["relation_chains"]), x["output_type"]) for x in output}
        if sig not in existing:
            output.append(row)

    if "sibling in law" in q:
        add("SINGLE_CHAIN", "PROJECT", 1, [("sibling", "spouse")], "PERSON", .90, "KINSHIP_COMPOSITION_V4")
    if terminal:
        chain = tuple(([inner] if inner else []) + [terminal])
        add("SINGLE_CHAIN", "PROJECT", 1, [chain], _output_type(question, terminal), .91,
            "QUERY_DEPENDENCY_INDUCTION_V4")

    # Missing surface forms for temporal selection in the prior parser.
    if re.search(r"\b(?:came out|released|published) first\b", q):
        add("ENTITY_SELECTION", "ARGMIN", 2, [("publication_date",), ("publication_date",)],
            "WORK", .94, "TEMPORAL_SELECTION_V4")
    if re.search(r"\b(?:director|composer|performer)s?\b.*\bolder\b", q):
        role = "director" if "director" in q else "composer" if "composer" in q else "performer"
        add("ENTITY_SELECTION", "ARGMIN", 2, [(role, "date_of_birth"), (role, "date_of_birth")],
            "WORK", .94, "ROLE_AGE_SELECTION_V4")
    return sorted(output, key=lambda x: x["confidence"], reverse=True)[:10]


def recover_claims(question: str, trace: dict, operations: list[dict], use_recovered_edges: bool = True) -> list[EvidenceClaim]:
    relations = [relation for op in operations for chain in op["relation_chains"] for relation in chain]
    base = all_claims(question, trace)
    recovered = ([EvidenceClaim(edge.subject, edge.predicate, edge.object, edge.document_id,
                                edge.source_title, edge.original_span, edge.method, edge.confidence)
                  for edge in recover_query_conditioned_edges(trace, relations)] if use_recovered_edges else [])
    output, seen = [], set()
    # Query-conditioned edges precede noisy generic claims during discovery,
    # but both remain available and retain exact provenance.
    for claim in recovered + base:
        key = (norm(claim.subject), canonical_predicate(claim.predicate), norm(claim.object),
               claim.source_doc_id, claim.source_span)
        if key not in seen:
            seen.add(key); output.append(claim)
    return output


def _parallel(anchor: str, relations: list[str], claims: list[EvidenceClaim], prefix: str):
    edges, score = [], 1.0
    for step, relation in enumerate(relations):
        states = follow_bridge(anchor, [relation], claims, {"docs": [], "doc_ids": []}, prefix + str(step), beam=40)
        if not states:
            return []
        for state in states[:12] if canonical_predicate(relation) in {"director", "occupation"} else states[:1]:
            edges.extend(state["edges"]); score *= state["score"]
    return [{"entity": edges[-1]["object"], "edges": edges, "score": score, "aliases": []}]


def recover_candidate_plans(question: str, trace: dict, max_candidates: int = 80,
                            use_query_induction: bool = True,
                            use_recovered_edges: bool = True) -> dict:
    operations = query_dependency_operations(question) if use_query_induction else operation_candidates(question)
    claims = recover_claims(question, trace, operations, use_recovered_edges=use_recovered_edges)
    anchors = mentioned_anchors(question, trace)
    plans = []
    for operation in operations:
        arity = operation["arity"]
        if len(anchors) < arity:
            continue
        anchor_sets = list(itertools.combinations(anchors[:8], arity)) if arity > 1 else [(x,) for x in anchors[:8]]
        for anchor_set in anchor_sets[:20]:
            beams = []
            for bi, (anchor, relations) in enumerate(zip(anchor_set, operation["relation_chains"])):
                if operation["operator"] in {"ARGMAX_DURATION", "ARGMAX_COUNT"}:
                    beam = _parallel(anchor["surface"], relations, claims, f"v4b{bi}")
                else:
                    beam = follow_bridge(anchor["surface"], relations, claims, trace, f"v4b{bi}", beam=48)
                beams.append(beam)
            if any(not beam for beam in beams):
                continue
            for states in itertools.islice(itertools.product(*beams), 120):
                branches = []
                for bi, (anchor, state) in enumerate(zip(anchor_set, states)):
                    branches.append({"anchor": anchor["surface"], "relations": operation["relation_chains"][bi],
                                     "edges": state["edges"], "output": state["entity"], "complete": True,
                                     "bridge_aliases": state.get("aliases", [])})
                plan = {"version": VERSION, "operation": operation, "anchors": list(anchor_set),
                        "branches": branches, "complete": True, "evidence_supported": True,
                        "score": round(operation["confidence"] * sum(x["score"] for x in states) / len(states), 8),
                        "runtime_gold_access": False, "candidate_source": "EVIDENCE_DEPENDENCY_RECOVERY_V4"}
                clean = _clean_conclusion(operation, branches)
                plan["observable_clean_conclusion"] = clean
                plan["alternative"] = _alternative(operation, branches, clean, claims)
                plan["confidence_tier"] = _confidence(plan)
                plans.append(plan)

    plans.sort(key=lambda x: (x["confidence_tier"] == "HIGH_CONFIDENCE",
                              x["confidence_tier"] == "MEDIUM_CONFIDENCE", x["score"]), reverse=True)
    output, seen = [], set()
    for plan in plans:
        signature = (plan["operation"]["kind"], plan["operation"]["operator"],
                     tuple((norm(branch["anchor"]), tuple((edge["predicate"], norm(edge["subject"]), norm(edge["object"]), edge["document_id"])
                                                        for edge in branch["edges"])) for branch in plan["branches"]))
        if signature in seen:
            continue
        seen.add(signature); output.append(plan)
        if len(output) >= max_candidates:
            break
    return {"version": VERSION, "question": question, "operation_candidates": operations,
            "anchors": anchors, "claims": len(claims), "candidate_plans": output,
            "selected": output[0] if output else None, "candidate_count": len(output),
            "runtime_gold_access": False}

