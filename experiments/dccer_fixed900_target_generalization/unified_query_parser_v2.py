"""Question-only semantic parser repairs for the fixed-900 development study.

This module preserves the shared :class:`UnifiedQueryIR`.  It does not accept
QIDs, answers, supporting facts, benchmark types, or decompositions.  The V2
repair is deliberately generic: a lexicon of relation *constructions* and
relative-clause composition builds typed synthetic bridge slots when relation
semantics are visible but the real intermediate entity is not.
"""
from __future__ import annotations

import re
from typing import Any, Mapping, Sequence

from experiments.dccer_cross_dataset_generalization.unified_query_ir import (
    Anchor, Comparison, DependencyEdge, Filter, IR_VERSION, Join, Operation,
    Projection, QueryStatus, RelationAtom, TypedVariable, UnifiedQueryIR,
    validate_ir,
)
from experiments.dccer_cross_dataset_generalization.unified_query_parser import (
    infer_answer_type, parse_question as parse_v1,
)


VERSION = "dccer-fixed900-unified-query-parser-v2-20261129"

# Patterns encode relation semantics, never dataset/QID/entity identities.
RELATION_PATTERNS: tuple[tuple[str, str, str], ...] = (
    (r"\b(?:born|birthplace|place of birth)\b", "place_of_birth", "LOCATION"),
    (r"\b(?:died|death|place of death)\b", "place_or_date_of_death", "ENTITY"),
    (r"\b(?:formed|founded|established|band\s+\w+(?:\s+\w+)?\s+form)\b", "formed_or_founded", "ENTITY"),
    (r"\b(?:located|is in|lies(?: in)?|from the country|from the state|in the country|in the state)\b", "located_in", "LOCATION"),
    (r"\b(?:county contains|contains the community|city contains|country contains)\b", "contains", "LOCATION"),
    (r"\b(?:city in the county|county .{0,45} in the state|city .{0,45} in the state|community .{0,45} in the state)\b", "administrative_container", "LOCATION"),
    (r"\b(?:borders?|sharing a border|border with|east of|west of)\b", "borders", "LOCATION"),
    (r"\b(?:flows? into|meet(?:s)? the ocean|runs? along)\b", "flows_or_runs_to", "LOCATION"),
    (r"\b(?:made|recorded|released|album of|record of|song by)\b", "created_or_released_work", "WORK"),
    (r"\b(?:performed|performer of|sang|singer of|vocals?|featured on)\b", "performed_by", "PERSON"),
    (r"\b(?:starred|actor in|actor who|appeared in|played .+ on|portrayed)\b", "cast_member_or_role", "PERSON"),
    (r"\b(?:directed|director)\b", "directed_by", "PERSON"),
    (r"\b(?:composed|composer)\b", "composed_by", "PERSON"),
    (r"\b(?:wrote|written|writer|author|book by)\b", "written_by", "PERSON"),
    (r"\b(?:created|creator|developed|developer)\b", "created_by", "ENTITY"),
    (r"\b(?:published|publisher|record label|label of)\b", "published_or_labeled_by", "ORGANIZATION"),
    (r"\b(?:owned|owns|owner of|ceo of|president of)\b", "owned_or_led_by", "PERSON"),
    (r"\b(?:governor|prime minister|chief minister|minister of|speaker of parliament|in charge of|monarch|president)\b", "office_holder", "PERSON"),
    (r"\b(?:child|father|mother|spouse|wife|husband|son|daughter|parent)\b", "family_relation", "PERSON"),
    (r"\b(?:nickname|known as|name of|norwegian name|word that refers)\b", "name_or_alias", "TEXT"),
    (r"\b(?:population|ranking in population|rank in the country)\b", "population_or_rank", "NUMBER"),
    (r"\b(?:how many|number of|count(?:ies)? does)\b", "count", "NUMBER"),
    (r"\b(?:salary|distance|size|more species|more people|farther|widespread)\b", "numeric_attribute", "NUMBER"),
    (r"\b(?:release date|what year|when was|date of|built in|founded in)\b", "date", "DATE"),
    (r"\b(?:occupation|profession|type of|kind of|names of what|distinction)\b", "classification", "ENTITY"),
    (r"\b(?:won|winner|award|franchise|pick of)\b", "event_result", "ENTITY"),
    (r"\b(?:worked on|managed|member of|educated|studied)\b", "affiliation", "ENTITY"),
    (r"\b(?:same band|in the same band)\b", "affiliation", "ORGANIZATION"),
    (r"\b(?:based on|based in|focus of|intended audience|answer song to|same character as)\b", "semantic_reference", "ENTITY"),
    (r"\b(?:capital|capitol)\b", "capital_of", "LOCATION"),
    (r"\b(?:licensed to broadcast|broadcasts? to)\b", "broadcast_location", "LOCATION"),
    (r"\b(?:filmed|film location|shot in)\b", "filming_location", "LOCATION"),
    (r"\b(?:took control of|declared independence|enacted|armistice|battle)\b", "historical_event_relation", "ENTITY"),
)

STOP_ANCHORS = {
    "what", "which", "who", "whose", "where", "when", "why", "how", "are",
    "were", "is", "was", "the", "this", "in", "of", "based", "according",
}


def _norm(text: str) -> str:
    return re.sub(r"\s+", " ", text.replace("’", "'").replace("–", "-")).strip()


def _relation_mentions(question: str) -> list[tuple[int, int, str, str, str]]:
    q = question.casefold()
    mentions: list[tuple[int, int, str, str, str]] = []
    for pattern, predicate, value_type in RELATION_PATTERNS:
        for match in re.finditer(pattern, q):
            mentions.append((match.start(), match.end(), predicate, value_type, match.group(0)))
    # Prefer the most specific match at a position and suppress near-duplicate
    # lexical triggers.  Different predicates in the same clause are retained.
    mentions.sort(key=lambda x: (x[0], -(x[1] - x[0])))
    output: list[tuple[int, int, str, str, str]] = []
    for row in mentions:
        if any(row[2] == old[2] and abs(row[0] - old[0]) < 9 for old in output):
            continue
        output.append(row)
    return sorted(output, key=lambda x: x[0])


def _proper_spans(question: str) -> list[str]:
    spans = []
    # Quoted works are reliable anchors.
    spans.extend(match.group(1).strip() for match in re.finditer(r'["“]([^"”]{2,100})["”]', question))
    pattern = r"\b(?:[A-Z][\w'’-]*)(?:\s+(?:of|the|and|de|van|von|[A-Z][\w'’-]*)){0,7}"
    for match in re.finditer(pattern, question):
        value = match.group(0).strip(" ,?.")
        words = value.split()
        while words and words[0].casefold() in STOP_ANCHORS:
            words.pop(0)
        value = " ".join(words).strip()
        if len(value) >= 2 and value.casefold() not in STOP_ANCHORS and value not in spans:
            spans.append(value)
    return spans


def _pair_surfaces(question: str) -> list[str]:
    q = question.strip().rstrip("?. ")
    quoted = re.findall(r'["“]([^"”]+)["”]', q)
    if len(quoted) >= 2 and re.search(r"\b(?:and|or|both)\b", q, re.I):
        return quoted[:2]
    both = re.search(r"\bboth\s+(.+?)\s+and\s+(.+)$", q, re.I)
    if both:
        return [both.group(1).strip(" ,"), both.group(2).strip(" ,")]
    # Last explicit candidate pair; requiring proper-case starts avoids
    # splitting arbitrary conjunctions inside a clause.
    candidates = re.findall(r"([A-Z][^,?]{0,90}?)\s+(?:or|and)\s+([A-Z][^,?]{0,90}?)(?=\?|,|\s+(?:both|have|has|were|was|are|is|in|from|born|died|which|what)|$)", q)
    if candidates:
        a, b = candidates[-1]
        for prefix in ("Of ", "Were ", "Are ", "Do ", "Does ", "Which ", "What "):
            if a.startswith(prefix): a = a[len(prefix):]
        return [a.strip(" ,"), b.strip(" ,")]
    # A or B at the end is common in comparison datasets.
    tail = re.search(r"(?:,|between|of)\s*([^,?]+?)\s+or\s+([^,?]+?)(?:\?|$)", q, re.I)
    if tail: return [tail.group(1).strip(), tail.group(2).strip()]
    return []


def _operation(question: str, base: UnifiedQueryIR, pair: list[str]) -> Operation:
    q = question.casefold()
    if re.match(r"^(?:are|were|do|does|did|is|was|have|has)\b", q) and re.search(r"\b(?:same|both|common)\b", q):
        return Operation.BOOLEAN_EQUALITY
    if re.search(r"\b(?:both|in common|common to)\b", q) and not re.match(r"^(?:are|were|do|does|did|is|was)\b", q):
        return Operation.SET_INTERSECTION
    if pair and re.search(r"\b(?:earlier|later|first|last|older|younger|before|after)\b", q):
        return Operation.TEMPORAL_COMPARISON
    if pair and re.search(r"\b(?:more|less|fewer|farther|larger|smaller|longer|widespread)\b", q):
        return Operation.NUMERIC_COMPARISON
    if pair and " or " in q:
        return Operation.ENTITY_SELECTION
    return base.operation


def _candidate_anchors(question: str, base: UnifiedQueryIR, operation: Operation) -> list[Anchor]:
    pair = _pair_surfaces(question)
    comparison = operation in {
        Operation.BOOLEAN_EQUALITY, Operation.BOOLEAN_PREDICATE,
        Operation.ENTITY_SELECTION, Operation.TEMPORAL_COMPARISON,
        Operation.NUMERIC_COMPARISON, Operation.SET_INTERSECTION,
    }
    surfaces = pair[:2] if pair else [a.surface for a in base.anchors if a.surface]
    if not surfaces:
        proper = _proper_spans(question)
        surfaces = proper[-2:] if comparison and len(proper) >= 2 else proper[-1:]
    if comparison and len(surfaces) < 2:
        proper = _proper_spans(question)
        for value in proper:
            if value not in surfaces: surfaces.append(value)
        surfaces = surfaces[:2]
    return [Anchor(f"a{i}", value, "ENTITY", "QUESTION_SURFACE_V2", .82) for i, value in enumerate(surfaces)]


def _target_chain(question: str, base: UnifiedQueryIR, operation: Operation) -> list[tuple[str, str, str]]:
    mentions = _relation_mentions(question)
    chain = [(predicate, value_type, trigger) for _, _, predicate, value_type, trigger in mentions]
    # Keep at most four distinct semantic dependencies; repeated surface
    # mentions (e.g. "film ... filmed") do not create extra hops.
    compact: list[tuple[str, str, str]] = []
    for item in chain:
        if compact and item[0] == compact[-1][0]: continue
        compact.append(item)
    chain = compact[:4]
    old = [(atom.predicate, next((v.value_type for v in base.variables if v.id == atom.object), "ENTITY"), atom.lexical_trigger)
           for atom in base.relation_atoms if atom.resolved]
    # V1's named relations remain preferable when it recovers at least as
    # much visible structure.  V2 wins only when generic clause parsing adds a
    # dependency or V1 was not executable.
    if base.status == QueryStatus.COMPLETE and (not chain or len(old) == len(chain)):
        chain = old
    # Comparisons describe one attribute per branch.  Multiple lexical cues in
    # the interrogative name that attribute; they are not serial hops.
    if operation in {Operation.BOOLEAN_EQUALITY, Operation.BOOLEAN_PREDICATE,
                     Operation.ENTITY_SELECTION, Operation.TEMPORAL_COMPARISON,
                     Operation.NUMERIC_COMPARISON} and chain:
        if operation == Operation.TEMPORAL_COMPARISON:
            selected = next((item for item in chain if item[1] == "DATE"), chain[-1])
        elif operation == Operation.NUMERIC_COMPARISON:
            selected = next((item for item in chain if item[1] == "NUMBER"), chain[-1])
        else:
            selected = chain[-1]
        chain = [selected]
    return chain


def _build(question: str, base: UnifiedQueryIR, operation: Operation, anchors: list[Anchor], chain: list[tuple[str, str, str]]) -> UnifiedQueryIR:
    inferred_type, _ = infer_answer_type(question)
    answer_type = base.projection.answer_type if base.status == QueryStatus.COMPLETE and base.projection else inferred_type
    variables: list[TypedVariable] = []
    atoms: list[RelationAtom] = []
    edges: list[DependencyEdge] = []
    joins: list[Join] = []
    comparisons: list[Comparison] = []

    def add_chain(anchor: Anchor, prefix: str) -> str:
        current = anchor.id
        for index, (predicate, value_type, trigger) in enumerate(chain):
            final = index == len(chain) - 1
            typ = answer_type if final else value_type
            variable = TypedVariable(f"v_{prefix}_{index}", typ, "ANSWER" if final else "SYNTHETIC_BRIDGE", False, .76)
            atom = RelationAtom(f"r_{prefix}_{index}", current, predicate, variable.id, "FORWARD", trigger,
                                "QUESTION_SEMANTIC_PATTERN", .76, True)
            variables.append(variable); atoms.append(atom); edges.append(DependencyEdge(current, variable.id, "RELATION", atom.id)); current = variable.id
        return current

    compare_ops = {Operation.BOOLEAN_EQUALITY, Operation.BOOLEAN_PREDICATE,
                   Operation.ENTITY_SELECTION, Operation.TEMPORAL_COMPARISON,
                   Operation.NUMERIC_COMPARISON}
    outputs: list[str] = []
    branch_anchors = anchors[:2] if operation in compare_ops | {Operation.SET_INTERSECTION} else anchors[:1]
    for index, anchor in enumerate(branch_anchors): outputs.append(add_chain(anchor, f"b{index}"))
    current = outputs[0] if outputs else ""
    if operation in compare_ops and len(outputs) == 2 and chain:
        result_type = "BOOLEAN" if operation in {Operation.BOOLEAN_EQUALITY, Operation.BOOLEAN_PREDICATE} else answer_type
        result = TypedVariable("v_result", result_type, "ANSWER", False, .80); variables.append(result)
        q = question.casefold()
        operator = "EQUAL" if result_type == "BOOLEAN" else "ARGMIN" if re.search(r"\b(?:earlier|first|less|fewer|smaller)\b", q) else "ARGMAX" if re.search(r"\b(?:later|last|more|farther|larger|longer)\b", q) else "SELECT"
        comparison = Comparison("cmp0", operator, tuple(outputs), chain[-1][0], result.id,
                                "BOOLEAN" if result_type == "BOOLEAN" else "ENTITY", .80)
        comparisons.append(comparison); edges.extend(DependencyEdge(value, result.id, "COMPARISON", comparison.id) for value in outputs); current = result.id
    elif operation == Operation.SET_INTERSECTION and len(outputs) == 2:
        result = TypedVariable("v_join", answer_type, "ANSWER", False, .78); variables.append(result)
        join = Join("join0", "INTERSECTION", tuple(outputs), result.id, .78); joins.append(join)
        edges.extend(DependencyEdge(value, result.id, "JOIN", join.id) for value in outputs); current = result.id

    reasons = []
    if not anchors: reasons.append("NO_OBSERVABLE_ANCHOR")
    if not chain: reasons.append("RELATION_SEMANTICS_UNKNOWN")
    if operation in compare_ops and len(anchors) < 2: reasons.append("COMPARISON_CANDIDATES_NOT_RECOVERED")
    if not current:
        variables.append(TypedVariable("v_unresolved", answer_type, "ANSWER", True, 0)); current = "v_unresolved"
    status = QueryStatus.COMPLETE if not reasons else QueryStatus.UNSUPPORTED
    projection_type = "BOOLEAN" if operation in {Operation.BOOLEAN_EQUALITY, Operation.BOOLEAN_PREDICATE} else answer_type
    depth = len(chain)
    ir = UnifiedQueryIR(question, operation, tuple(anchors), tuple(variables), tuple(atoms), tuple(joins), (),
                        tuple(comparisons), (), Projection(current, projection_type), tuple(edges), depth,
                        len(atoms), .76 if status == QueryStatus.COMPLETE else .2, status, tuple(reasons),
                        (f"parser={VERSION}", "gold_access=false", "synthetic_bridge_slots=allowed"), IR_VERSION, False)
    fatal = [issue.code for issue in validate_ir(ir) if issue.fatal]
    if fatal: raise RuntimeError("V2 invalid IR: " + ",".join(fatal))
    return ir


def parse_question_v2(question: str, observable_hints: Sequence[Mapping[str, Any]] | None = None) -> UnifiedQueryIR:
    """Parse Question (+ allowed observable hints) without benchmark fields."""
    base = parse_v1(question, observable_hints)
    pair = _pair_surfaces(question)
    operation = _operation(question, base, pair)
    anchors = _candidate_anchors(question, base, operation)
    chain = _target_chain(question, base, operation)
    repaired = _build(question, base, operation, anchors, chain)
    # Preserve a complete V1 parse unless V2 added actual relation atoms or
    # corrected branch arity/operation.  This protects 2Wiki regressions.
    if base.status == QueryStatus.COMPLETE:
        base_branches = len(base.comparisons[0].inputs) if base.comparisons else len(base.joins[0].inputs) if base.joins else 1
        new_branches = len(repaired.comparisons[0].inputs) if repaired.comparisons else len(repaired.joins[0].inputs) if repaired.joins else 1
        if repaired.atom_count <= base.atom_count and repaired.operation == base.operation and new_branches == base_branches:
            return base
    return repaired


__all__ = ["VERSION", "parse_question_v2"]
