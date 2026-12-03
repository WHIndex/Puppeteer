"""Gold-blind, proposition-aware evidence features for structural selection.

The verifier inspects the joint query/branch/edge contract.  Provenance presence
is kept separate from textual entailment, and title aliases never override an
explicit disagreement between adjacent entity identities.  All outputs are
observable features; no benchmark answer or supporting-fact annotation enters
this module.
"""
from __future__ import annotations

import re
from functools import lru_cache
from statistics import mean

from experiments.dccer_dependency_selection_v3.entity_identity_binding import (
    bind_entities, evaluate_plan_continuity, evaluate_edge_direction, normalize,
)
from experiments.dccer_evidence_dependency_recovery_v4.query_conditioned_evidence_recovery import (
    infer_terminal_relation, query_dependency_operations,
)
from experiments.dccer_evidence_dependency_recovery_v4.target_surface_extractor import extract_target_surface
from experiments.dccer_generalized_dependency_planning.generalized_planner import _clean_conclusion
from experiments.dccer_goldblind_bottleneck_resolution.evaluator_v2 import country_key, date_key
from experiments.sgdpc_open_pattern_candidate_generation.ontology import canonical_predicate, RELATIONS
from experiments.sgdpc_open_pattern_candidate_generation.target_types import COUNTRY_WORDS

VERSION = "plan-evidence-verifier-v5-20261128"
TEMPORAL = {"date_of_birth", "date_of_death", "publication_date", "inception"}
PERSON = {"father", "mother", "spouse", "child", "sibling", "director", "composer", "performer", "founder", "author"}
LOCATION = {"place_of_birth", "place_of_death", "place_of_burial"}
COUNTRY_PATTERN = re.compile(r"(?<![A-Za-z])(?:" + "|".join(re.escape(x) for x in sorted(COUNTRY_WORDS, key=len, reverse=True)) + r")(?![A-Za-z])", re.I)
DATE_PATTERN = re.compile(r"(?:\d{1,2}\s+[A-Z][a-z]+\s+\d{4}|[A-Z][a-z]+\s+\d{1,2},?\s+\d{4}|\b(?:1[0-9]{3}|20[0-9]{2})\b)")


def fraction(a, b):
    return a / b if b else 0.0


def identity(left, right):
    """Identity without title-based override: expose disagreements as features."""
    return bind_entities(left, right)


def containment(value, text):
    value, text = normalize(value), normalize(text)
    return bool(value and re.search(r"(?<!\w)" + re.escape(value) + r"(?!\w)", text))


@lru_cache(maxsize=5000)
def query_requirements(question):
    q = normalize(question)
    comparative = bool(re.search(r"\b(?:older|younger|earlier|later|first|more recently|lived longer|more directors|wider scope|more scope)\b", q))
    boolean = bool(re.search(r"\b(?:same|both|share)\b", q)) or bool(re.match(r"^(?:are|were|is|was|do|does|did|have|has)\b", q))
    kind = "ENTITY_SELECTION" if comparative and not ("same" in q) else "BOOLEAN_EQUAL" if boolean else "SINGLE_CHAIN"
    if kind == "ENTITY_SELECTION":
        operator = "ARGMAX_DURATION" if "lived longer" in q else "ARGMAX_COUNT" if re.search(r"\b(?:more directors|wider scope|more scope)\b", q) else "ARGMAX" if re.search(r"\b(?:later|younger|more recently|after)\b", q) else "ARGMIN"
    else:
        operator = "EQUAL" if kind == "BOOLEAN_EQUAL" else "PROJECT"
    terminal = infer_terminal_relation(question)
    if not terminal:
        if re.search(r"\b(?:older|younger|born first|born earlier|born later)\b", q): terminal = "date_of_birth"
        elif re.search(r"\b(?:died first|died earlier|died later)\b", q): terminal = "date_of_death"
        elif re.search(r"\b(?:came out|released|published)\b", q): terminal = "publication_date"
        elif re.search(r"\b(?:founded|established|formed)\b", q): terminal = "inception"
        elif "same country" in q or "nationality" in q: terminal = "country"
    operations = query_dependency_operations(question)
    chains = [tuple(tuple(canonical_predicate(r) for r in chain) for chain in op.get("relation_chains", []))
              for op in operations if op.get("kind") == kind and op.get("operator") == operator]
    # Prefer complete query paths over the deliberately retained direct fallback.
    if chains:
        longest = max(sum(len(x) for x in c) for c in chains)
        chains = [x for x in chains if sum(len(c) for c in x) == longest]
    return {"kind": kind, "operator": operator, "arity": 1 if kind == "SINGLE_CHAIN" else 2,
            "terminal": terminal, "chains": chains}


def _country_support(obj, span, question, doc_body):
    nobj = normalize(obj); key = country_key(obj)
    matches = [(m.start(), m.end(), m.group()) for m in COUNTRY_PATTERN.finditer(span)]
    relevant = [(s, e, x) for s, e, x in matches if normalize(x) == nobj or key and country_key(x) == key]
    lead = re.search(r"\b(?:is|was|are|were)\s+(?:an?\s+)?", span, re.I)
    national = 0.0; location = 0.0; birth = 0.0; unrelated = 0.0
    for start, end, _ in relevant:
        before = span[:start].lower(); after = span[end:].lower()
        if lead and start >= lead.end():
            middle = span[lead.end():start]
            # Predicative adjective: e.g. "an English-Norwegian player".
            if len(middle.split()) <= 6 and not re.search(r"\b(?:in|from|at|with|who|which|that|about|for|by)\b", middle, re.I):
                national = 1.0
        if re.search(r"\b(?:citizen|citizenship|nationality)\b[^.;]{0,40}$", before): national = 1.0
        if re.search(r"\b(?:located|situated|based|village|station|airport|river|mountain|lake|town|school|university|college|settlement|district)\b", before) and re.search(r"\b(?:in|of|at)\b", before):
            location = 1.0
        if re.search(r"\bborn\b[^.;]{0,80}$", before) and (not lead or start < lead.start()): birth = 1.0
        if re.search(r"\b(?:worked|works|lived|studied|travelled|traveled|played|performed|released|married|died|visited)\b[^.;]{0,60}$", before): unrelated = 1.0
    if re.search(r"\b(?:is|was)\b[^.;]{0,80}\b(?:band|group|company)\b[^.;]{0,30}\bfrom\b", span, re.I) and relevant:
        location = 1.0
    required_nationality = bool(re.search(r"\bnationality\b|\bcitizenship\b", question, re.I))
    support = national if required_nationality else max(national, location)
    return {"country_explicit_attribute": support, "country_predicative_nationality": national,
            "country_location_assertion": location, "country_birthplace_confound": birth,
            "country_event_confound": unrelated, "country_literal_only": float(bool(relevant) and support == 0),
            "country_multivalue_span": float(len({country_key(x) or normalize(x) for _, _, x in matches}) > 1)}


def _relation_support(predicate, subject, obj, span):
    lower = span.lower(); nobj = normalize(obj); ns = normalize(span)
    cues = {
        "father": (r"\bfather\b", r"\b(?:son|daughter|child) of\b"),
        "mother": (r"\bmother\b", r"\b(?:son|daughter|child) of\b"),
        "child": (r"\b(?:son|daughter|child|children)\b", r"\b(?:father|mother) of\b"),
        "spouse": (r"\b(?:married|wife|husband|spouse|wed)\b",),
        "sibling": (r"\b(?:brother|sister|sibling)\b",),
        "director": (r"\b(?:directed|director|helmed)\b",),
        "composer": (r"\b(?:composer|composed|score|soundtrack|music)\b",),
        "performer": (r"\b(?:recorded|performed|sung|singer|song|album)\b",),
        "founder": (r"\b(?:founded|established|created|founder)\b",),
        "author": (r"\b(?:wrote|written|author|writer)\b",),
        "publisher": (r"\b(?:publisher|published|issued)\b",),
        "educated_at": (r"\b(?:studied|educated|attended|graduated|alma mater)\b",),
        "employer": (r"\b(?:employed|works|worked|joined|professor|teacher|lecturer)\b",),
        "award_received": (r"\b(?:received|won|recipient|awarded|prize|medal|award)\b",),
        "publication_date": (r"\b(?:released|published|premiered|film|album|book|song)\b",),
        "inception": (r"\b(?:founded|established|formed|launched)\b",),
        "place_of_birth": (r"\bborn\b", r"\bbirthplace\b", r"\bbirth took place\b"),
        "place_of_death": (r"\bdied\b", r"\bdeath\b"),
        "place_of_burial": (r"\b(?:buried|interred|burial|grave)\b",),
        "date_of_birth": (r"\bborn\b", r"\bbirth\b"),
        "date_of_death": (r"\bdied\b", r"\bdeath\b"),
    }
    cue = float(any(re.search(x, lower) for x in cues.get(predicate, ())))
    date_correct = date_wrong = 0.0
    if predicate in {"date_of_birth", "date_of_death"}:
        dates = list(DATE_PATTERN.finditer(span)); matched = [i for i, d in enumerate(dates) if normalize(d.group()) == nobj or (date_key(obj) and date_key(d.group()) == date_key(obj))]
        if len(dates) >= 2 and re.search(r"[–—-]", span[dates[0].end():dates[1].start()+1]):
            expected = 0 if predicate == "date_of_birth" else 1
            date_correct = float(expected in matched); date_wrong = float(bool(matched) and expected not in matched)
            cue = max(cue, date_correct)
        elif matched:
            cue_name = "born" if predicate == "date_of_birth" else "died"
            opposite = "died" if predicate == "date_of_birth" else "born"
            before = span[max(0, dates[matched[0]].start() - 60):dates[matched[0]].start()].lower()
            date_correct = float(cue_name in before); date_wrong = float(opposite in before and cue_name not in before)
    # A role cue located after the value does not necessarily bind that value.
    object_relation_clause = 0.0
    if predicate in PERSON and nobj and nobj in ns:
        ix = ns.find(nobj); before = ns[max(0, ix-90):ix]
        object_relation_clause = float(any(re.search(x, before) for x in cues.get(predicate, ())))
    return {"relation_cue": cue, "date_slot_supported": date_correct, "date_slot_conflict": date_wrong,
            "object_follows_relation_cue": object_relation_clause}


def inspect_edge(question, edge, docs_by_id):
    predicate = canonical_predicate(edge.get("predicate", "")); subject = edge.get("subject", "")
    obj = edge.get("object", ""); span = edge.get("original_span", ""); title = edge.get("source_title", "")
    doc = docs_by_id.get(edge.get("document_id", ""), ""); body = doc.partition("\n")[2]
    subject_title = identity(subject, title); nspan = normalize(span); ndoc = normalize(doc)
    object_present = containment(obj, span)
    object_token_fraction = fraction(len(set(normalize(obj).split()) & set(nspan.split())), len(set(normalize(obj).split())))
    expected = "COUNTRY" if predicate == "country" else "DATE" if predicate in TEMPORAL else "LOCATION" if predicate in LOCATION else "PERSON" if predicate in PERSON else ""
    surface = extract_target_surface(obj, expected, span, predicate) if expected else {}
    features = {
        "document_exists": float(bool(doc)), "span_present": float(bool(nspan) and nspan in ndoc),
        "object_present": float(object_present), "object_token_fraction": object_token_fraction,
        "subject_title_match": float(subject_title.decision == "MATCH"),
        "subject_title_conflict": float(subject_title.decision == "CONFLICT"),
        "subject_in_span": float(containment(subject, span)),
        "object_surface_valid": float(bool(surface.get("well_formed"))),
        "object_type_valid": float(bool(surface.get("type_valid"))),
        "object_multi_entity": float(surface.get("rule") == "MULTIPLE_PERSON_ENTITIES"),
        "object_word_count": float(len(normalize(obj).split())),
        "object_single_initial": float(len(normalize(obj)) <= 1),
        "object_clause_pollution": float(bool(re.search(r"\b(?:and (?:released|starring|worked|died|married|written)|who |which |he was|she was|collaborated)\b", obj, re.I))),
        "object_unbalanced_parentheses": float(obj.count("(") != obj.count(")")),
        "span_is_doc_lead": float(bool(nspan) and normalize(body).startswith(nspan[:min(80, len(nspan))])),
        "span_offset": fraction(max(0, ndoc.find(nspan)), max(1, len(ndoc))) if nspan in ndoc else 1.0,
        "direction_conflict": float(not evaluate_edge_direction(edge)["valid"]),
        "edge_confidence": float(edge.get("confidence", 0.0)),
    }
    features.update(_relation_support(predicate, subject, obj, span))
    country_features = _country_support(obj, span, question, body) if predicate == "country" else {}
    for key in ("country_explicit_attribute", "country_predicative_nationality", "country_location_assertion",
                "country_birthplace_confound", "country_event_confound", "country_literal_only", "country_multivalue_span"):
        features[key] = country_features.get(key, 0.0)
    features["semantic_relation_support"] = country_features.get("country_explicit_attribute", features["relation_cue"])
    return {"features": features, "predicate": predicate, "subject_title": subject_title.json(), "surface": surface}


def inspect_plan(question: str, plan: dict, trace: dict) -> dict:
    requirement = query_requirements(question)
    operation = plan.get("operation", {}); branches = plan.get("branches", [])
    edges = [edge for branch in branches for edge in branch.get("edges", [])]
    docs_by_id = dict(zip(trace.get("doc_ids", []), trace.get("docs", [])))
    inspected = [inspect_edge(question, edge, docs_by_id) for edge in edges]
    features = {}
    for key in inspected[0]["features"] if inspected else []:
        values = [x["features"][key] for x in inspected]
        features[f"edge_{key}_mean"] = mean(values); features[f"edge_{key}_min"] = min(values)
        features[f"edge_{key}_max"] = max(values)
    # Ensure the feature schema is fixed even for empty/no-edge plans.
    if not inspected:
        sample = inspect_edge(question, {}, {})
        for key in sample["features"]:
            for suffix in ("mean", "min", "max"): features[f"edge_{key}_{suffix}"] = 0.0

    anchor_values = [branch.get("anchor", "") for branch in branches]
    plan_anchors = [row.get("surface", "") for row in plan.get("anchors", [])]
    anchor_query = [float(containment(anchor, question)) for anchor in anchor_values]
    anchor_first_match, anchor_first_conflicts = [], []
    strict_link, strict_conflict, alias_override, repeated_anchor = [], [], [], []
    all_signatures = []
    parallel = operation.get("operator") in {"ARGMAX_DURATION", "ARGMAX_COUNT"}
    observed_chains = []
    for branch in branches:
        es = branch.get("edges", []); anchor = branch.get("anchor", "")
        observed_chains.append(tuple(canonical_predicate(e.get("predicate", "")) for e in es))
        if es:
            bound = identity(anchor, es[0].get("subject", ""))
            anchor_first_match.append(float(bound.decision == "MATCH")); anchor_first_conflicts.append(float(bound.decision == "CONFLICT"))
        if not parallel:
            for left, right in zip(es, es[1:]):
                direct = identity(left.get("object", ""), right.get("subject", ""))
                with_alias = bind_entities(left.get("object", ""), right.get("subject", ""), left, right)
                strict_link.append(float(direct.decision == "MATCH")); strict_conflict.append(float(direct.decision == "CONFLICT"))
                alias_override.append(float(direct.decision == "CONFLICT" and with_alias.decision == "MATCH"))
                repeated_anchor.append(float(identity(anchor, right.get("subject", "")).decision == "MATCH"))
        all_signatures.extend(tuple(normalize(str(e.get(k, ""))) for k in ("subject", "predicate", "object")) for e in es)
    continuity = evaluate_plan_continuity(plan, trace)
    expected_chains = requirement["chains"]
    chain_match = float(tuple(observed_chains) in expected_chains) if expected_chains else 0.0
    terminals = [x[-1] for x in observed_chains if x]
    terminal_match = float(bool(terminals) and all(x == requirement["terminal"] for x in terminals)) if requirement["terminal"] else 1.0
    # Actual edge subjects must bind to distinct comparison variables.
    first_subjects = [b.get("edges", [{}])[0].get("subject", "") for b in branches if b.get("edges")]
    first_document_ids = [b["edges"][0].get("document_id", "") for b in branches if b.get("edges")]
    first_subject_query = [float(containment(subject, question)) for subject in first_subjects]
    duplicate_branches = len(first_subjects) - len({normalize(x) for x in first_subjects})
    logical_conclusion = _clean_conclusion(operation, branches) if edges and all(b.get("edges") for b in branches) else None
    recorded_conclusion = plan.get("observable_clean_conclusion")
    final_type = operation.get("output_type", "")
    terminal_surface = extract_target_surface(recorded_conclusion or "", final_type)
    features.update({
        "query_operation_match": float(operation.get("kind") == requirement["kind"]),
        "query_operator_match": float(operation.get("operator") == requirement["operator"]),
        "query_arity_match": float(len(branches) == requirement["arity"]),
        "query_terminal_match": terminal_match, "query_full_relation_chain_match": chain_match,
        "query_expected_hops": float(max((sum(len(x) for x in chains) for chains in expected_chains), default=0)),
        "candidate_edge_count": float(len(edges)), "candidate_branch_count": float(len(branches)),
        "anchor_query_mean": mean(anchor_query) if anchor_query else 0.0,
        "anchor_query_min": min(anchor_query) if anchor_query else 0.0,
        "anchor_first_subject_match": mean(anchor_first_match) if anchor_first_match else 0.0,
        "anchor_first_subject_conflict": max(anchor_first_conflicts, default=0.0),
        "first_subject_query_mean": mean(first_subject_query) if first_subject_query else 0.0,
        "first_subject_query_min": min(first_subject_query) if first_subject_query else 0.0,
        "strict_bridge_match": mean(strict_link) if strict_link else 1.0,
        "strict_bridge_conflict": max(strict_conflict, default=0.0),
        "source_alias_overrides_identity_conflict": max(alias_override, default=0.0),
        "second_hop_reuses_anchor": max(repeated_anchor, default=0.0),
        "duplicate_comparison_subjects": float(duplicate_branches),
        "duplicate_first_document_ids": float(len(first_document_ids) - len(set(first_document_ids))),
        "duplicate_edges": float(len(all_signatures) - len(set(all_signatures))),
        "identity_continuity": float(continuity.get("score", 0.0)),
        "direction_conflict_count": float(len(continuity.get("direction_conflicts", []))),
        "logical_conclusion_consistent": float(logical_conclusion is not None and normalize(logical_conclusion) == normalize(recorded_conclusion)),
        "logical_conclusion_available": float(logical_conclusion is not None),
        "answer_slot_type_valid": float(bool(terminal_surface.get("type_valid"))),
        "answer_slot_surface_valid": float(bool(terminal_surface.get("well_formed"))),
        "plan_raw_score": float(plan.get("score", 0.0)),
        "plan_operation_confidence": float(operation.get("confidence", 0.0)),
        "plan_high_confidence": float(plan.get("confidence_tier") == "HIGH_CONFIDENCE"),
        "kind_single_chain": float(operation.get("kind") == "SINGLE_CHAIN"),
        "kind_boolean": float(operation.get("kind") == "BOOLEAN_EQUAL"),
        "kind_entity_selection": float(operation.get("kind") == "ENTITY_SELECTION"),
        "operator_duration": float(operation.get("operator") == "ARGMAX_DURATION"),
        "operator_count": float(operation.get("operator") == "ARGMAX_COUNT"),
    })
    return {"version": VERSION, "features": features, "diagnostics": {
        "query_requirement": requirement, "observed_relation_chains": observed_chains,
        "edges": inspected, "continuity": continuity, "logical_conclusion": logical_conclusion,
        "recorded_conclusion": recorded_conclusion, "runtime_gold_access": False}}

