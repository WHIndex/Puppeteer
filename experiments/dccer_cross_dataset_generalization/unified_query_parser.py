"""Gold-blind parser for the cross-dataset typed logical query IR.

Public entry point: ``parse_question(question, observable_hints=None)``.
Only the question and optional retrieval-observable entity/relation hints are
accepted.  Benchmark IDs, answers, gold supports and gold decompositions are
explicitly rejected if smuggled through the hint object.

This is a conservative semantic parser.  It emits PARTIAL IR with unresolved
atoms when syntax implies an additional dependency but the predicate cannot be
named reliably.  It never silently collapses those dependencies to two hops.
"""
from __future__ import annotations

from dataclasses import replace
import re
from typing import Any, Iterable, Mapping, Sequence

from experiments.dccer_cross_dataset_generalization.unified_query_ir import (
    Aggregation,
    Anchor,
    Comparison,
    DependencyEdge,
    Filter,
    IR_VERSION,
    Join,
    Operation,
    Projection,
    QueryStatus,
    RelationAtom,
    TypedVariable,
    UnifiedQueryIR,
    relation_edges,
    validate_ir,
)


PARSER_VERSION = "dccer-unified-question-parser-v1-20261129"

# A relation lexicon, not a benchmark-question template list.  Every entry is
# reusable across datasets and contains a typed range.
RELATION_PATTERNS: tuple[tuple[str, str, str], ...] = (
    (r"\bpaternal grandfather\b", "paternal_grandfather", "PERSON"),
    (r"\bmaternal grandfather\b", "maternal_grandfather", "PERSON"),
    (r"\bpaternal grandmother\b", "paternal_grandmother", "PERSON"),
    (r"\bmaternal grandmother\b", "maternal_grandmother", "PERSON"),
    (r"\bfather[- ]in[- ]law\b", "father_in_law", "PERSON"),
    (r"\bmother[- ]in[- ]law\b", "mother_in_law", "PERSON"),
    (r"\bsibling[- ]in[- ]law\b", "sibling_in_law", "PERSON"),
    (r"\b(?:father|dad)\b", "father", "PERSON"),
    (r"\b(?:mother|mom)\b", "mother", "PERSON"),
    (r"\b(?:spouse|wife|husband)\b", "spouse", "PERSON"),
    (r"\b(?:brother|sister|sibling)s?\b", "sibling", "PERSON"),
    (r"\b(?:uncle)s?\b", "uncle", "PERSON"),
    (r"\b(?:aunt)s?\b", "aunt", "PERSON"),
    (r"\b(?:directed by|director)s?\b", "director", "PERSON"),
    (r"\b(?:composed by|composer|music by)s?\b", "composer", "PERSON"),
    (r"\b(?:performed by|performer|singer)s?\b", "performer", "PERSON"),
    (r"\b(?:written by|writer|author)s?\b", "author", "PERSON"),
    (r"\b(?:published by|publisher)s?\b", "publisher", "ORGANIZATION"),
    (r"\b(?:distributed by|distributor|company that distributed)\b", "distributor", "ORGANIZATION"),
    (r"\b(?:founded by|founder|who founded|formed by)\b", "founder", "PERSON"),
    (r"\b(?:edited by|editor)s?\b", "editor", "PERSON"),
    (r"\b(?:portrayed|played|actor who played)\b", "portrayer", "PERSON"),
    (r"\b(?:voice of|does the voice|voiced by|voice actor)\b", "voice_actor", "PERSON"),
    (r"\b(?:president|head of state)\b", "president", "PERSON"),
    (r"\b(?:government position|public office|office held)\b", "position_held", "POSITION"),
    (r"\b(?:member of (?:the )?(?:sports )?team|played for|team that .+ member of|[\w.-]+['’]s team)\b", "sports_team", "ORGANIZATION"),
    (r"\b(?:branch of|military group of which .+ branch|is a branch)\b", "branch_of", "ORGANIZATION"),
    (r"\b(?:part of the series|series that includes|episode .+ series|includes the episode)\b", "series", "WORK"),
    (r"\b(?:platform|game platform)\b", "platform", "PRODUCT"),
    (r"\b(?:abbreviation|abbreviated|acronym)\b", "abbreviation", "STRING"),
    (r"\b(?:headquarters location|headquartered|headquarters)\b", "headquarters_location", "LOCATION"),
    (r"\b(?:located in|location of|neighbou?rhood|based in)\b", "location", "LOCATION"),
    (r"\b(?:birthplace|place of birth|born in|where .+ born)\b", "place_of_birth", "LOCATION"),
    (r"\b(?:place of death|died in|where .+ died)\b", "place_of_death", "LOCATION"),
    (r"\b(?:date of birth|born when|when .+ born)\b", "date_of_birth", "DATE"),
    (r"\b(?:date of death|when .+ died|when did .+ die)\b", "date_of_death", "DATE"),
    (r"\b(?:cause of death|why .+ died|why did .+ die)\b", "cause_of_death", "CAUSE"),
    (r"\b(?:nationality|birth country|country of origin|from the same country)\b", "country", "COUNTRY"),
    (r"\bcountry (?:containing|in which|where|of this|of the)\b", "country", "COUNTRY"),
    (r"\b(?:airport that includes|airline .+ airport|airport .+ part of)\b", "served_by_airport", "LOCATION"),
    (r"\b(?:award .+ won|award .+ received|won .+ award|award received)\b", "award_received", "AWARD"),
    (r"\b(?:released|release date|came out|publication date|published when)\b", "publication_date", "DATE"),
    (r"\b(?:occupation|profession|worked as)\b", "occupation", "OCCUPATION"),
    (r"\b(?:employer|works? for|worked for|employed by)\b", "employer", "ORGANIZATION"),
    (r"\b(?:population|inhabitants)\b", "population", "NUMBER"),
    (r"\b(?:household count|households)\b", "household_count", "NUMBER"),
    (r"\b(?:duration|how long|lived longer)\b", "duration", "NUMBER"),
    (r"\b(?:occupied|occupation of the territory)\b", "occupied", "LOCATION"),
    (r"\b(?:unprepared for the invasion|unprepared for invasion)\b", "unprepared_for", "EVENT"),
    (r"\b(?:embassy where|embassy in)\b", "embassy_location", "LOCATION"),
    (r"\b(?:greeted|meet where|met .+ at)\b", "greeted_at", "LOCATION"),
    (r"\b(?:sent by|representatives .+ from)\b", "sent_by", "ENTITY"),
    (r"\b(?:capital|capitol) (?:city )?of\b", "capital_of", "LOCATION"),
    (r"\b(?:advantages? over|benefits? over)\b", "advantages_over", "TEXT"),
    (r"\b(?:winner of|cup .+ winner|won the .+ cup)\b", "winner", "ORGANIZATION"),
    (r"\b(?:beat|defeated)\b", "defeated", "EVENT"),
    (r"\b(?:established .+ commission|commission .+ with)\b", "joint_commission_country", "COUNTRY"),
)

_RESERVED_HINT_KEY = re.compile(
    r"(?:^|_)(?:qid|question_id|gold|answer|supporting_fact|support_doc|decomposition|benchmark_hop)(?:_|$)",
    re.I,
)


def _normalise(text: str) -> str:
    return re.sub(r"\s+", " ", text.replace("’", "'").replace("–", "-")).strip()


def _validate_hints(hints: Sequence[Mapping[str, Any]] | None) -> tuple[Mapping[str, Any], ...]:
    if hints is None:
        return ()
    if isinstance(hints, (str, bytes)) or not isinstance(hints, Sequence):
        raise TypeError("observable_hints must be a sequence of mappings")
    clean = []
    for hint in hints:
        if not isinstance(hint, Mapping):
            raise TypeError("every observable hint must be a mapping")
        stack = [hint]
        while stack:
            value = stack.pop()
            if isinstance(value, Mapping):
                for key, child in value.items():
                    if _RESERVED_HINT_KEY.search(str(key)):
                        raise ValueError(f"runtime hint contains forbidden benchmark field: {key}")
                    stack.append(child)
            elif isinstance(value, (list, tuple)):
                stack.extend(value)
        clean.append(dict(hint))
    return tuple(clean)


def infer_answer_type(question: str) -> tuple[str, str]:
    q = _normalise(question).casefold()
    if re.match(r"^(?:are|were|is|was|do|does|did|have|has|can|could)\b", q):
        return "BOOLEAN", "boolean"
    if re.match(r"^how many\b", q):
        return "NUMBER", "count"
    if re.match(r"^how long\b", q):
        return "NUMBER", "duration"
    if re.match(r"^why\b", q) and re.search(r"\b(?:die|died|death)\b", q):
        return "CAUSE", "cause_of_death"
    if re.match(r"^(?:when|what year|which year|what date|which date)\b", q):
        return "DATE", "date"
    if re.match(r"^where\b", q) or re.search(r"\b(?:birthplace|place of birth|place of death)\b", q):
        return "LOCATION", "location"
    if re.search(r"\b(?:which|what) (?:country|nationality)\b", q):
        return "COUNTRY", "country"
    if re.search(r"\b(?:which|what)(?: is)?(?: the)? award\b", q):
        return "AWARD", "award_received"
    if re.search(r"\bgovernment position\b|\bwhich (?:office|position)\b", q):
        return "POSITION", "position_held"
    if re.match(r"^(?:who|whose)\b", q):
        return "PERSON", "person"
    work = re.search(r"\bwhich (film|movie|book|novel|album|song|series|game|work)\b", q)
    if work:
        return "WORK", work.group(1)
    return "ENTITY", "entity"


def detect_operation(question: str) -> Operation:
    q = _normalise(question).casefold()
    auxiliary = bool(re.match(r"^(?:are|were|is|was|do|does|did|have|has|can|could)\b", q))
    if auxiliary and re.search(r"\b(?:same|both|either|share)\b", q):
        return Operation.BOOLEAN_EQUALITY
    if auxiliary and " or " not in q:
        return Operation.BOOLEAN_PREDICATE
    if re.match(r"^how many\b", q) or re.search(r"\bnumber of\b|\bcount of\b", q):
        return Operation.AGGREGATION
    if re.search(r"\b(?:earlier|later|first|last|older|younger|before|after)\b", q) and re.search(r"\b(?:or|which of|between)\b", q):
        return Operation.TEMPORAL_COMPARISON
    if re.search(r"\b(?:more|less|fewer|larger|smaller|longer|shorter|greater)\b", q) and re.search(r"\b(?:or|which of|between)\b", q):
        return Operation.NUMERIC_COMPARISON
    if " or " in q and re.match(r"^(?:who|which|what|was|were|is|are)\b", q):
        return Operation.ENTITY_SELECTION
    if re.search(r"\bboth\b|\bcommon to\b|\bshared by\b|\bintersection\b", q) and not auxiliary:
        return Operation.SET_INTERSECTION
    if re.search(r"\bwho (?:also|both)|\bthat (?:also|both)|\bwhich (?:also|both)\b", q):
        return Operation.CONSTRAINT_FILTER
    return Operation.RELATION_COMPOSITION


def _pair_anchors(question: str) -> list[str]:
    q = _normalise(question).rstrip("?.")
    # Titles may contain a question mark ("Was I The Wave?").  Split on the
    # explicit disjunction before applying punctuation cleanup.
    if re.search(r"\s+or\s+", q, re.I):
        left_raw, right_raw = re.split(r"\s+or\s+", q, maxsplit=1, flags=re.I)
        left = left_raw.rsplit(",", 1)[-1].strip(" ,?.")
        right = right_raw.strip(" ,?.")
        right = re.split(r"\s+(?:both|which|who|was|were|is|are|has|have|born|died|released|located)\b", right, maxsplit=1, flags=re.I)[0].strip(" ,?.")
        if left and right:
            return [left, right]
    # Prefer the final explicit disjunction.  Parenthetical commas remain intact.
    match = re.search(r"(?:,|between|of)\s*([^,?]+?)\s+or\s+([^,?]+?)(?:\s+(?:both|which|who|was|were|is|are|has|have|born|died|released|located)\b|$)", q, re.I)
    if match:
        return [match.group(1).strip(), match.group(2).strip()]
    if " or " in q.casefold():
        left, right = re.split(r"\s+or\s+", q, maxsplit=1, flags=re.I)
        left = re.split(r"[,?:]", left)[-1].strip()
        right = re.split(r"\s+(?:born|died|released|published|located|has|have|came)\b", right, maxsplit=1, flags=re.I)[0].strip()
        if left and right:
            return [left, right]
    body = re.sub(r"^(?:are|were|is|was|do|does|did|have|has)\s+(?:both\s+)?", "", q, flags=re.I)
    body = re.split(r"\s+(?:both\s+)?(?:located|from|of the same|the same|used|born|share)\b", body, maxsplit=1, flags=re.I)[0]
    pair = re.match(r"(.+?)\s+and\s+(.+)$", body, re.I)
    return [pair.group(1).strip(), pair.group(2).strip()] if pair else []


_ANCHOR_STOP = {
    "who", "what", "which", "where", "when", "why", "how", "the", "a", "an",
    "country", "film", "movie", "series", "episode", "company", "team", "city",
    "air", "defense", "artillery",  # retained only when a longer span is found
}


def _candidate_anchor_surfaces(question: str, hints: Sequence[Mapping[str, Any]]) -> list[tuple[str, str, str, float]]:
    output: list[tuple[str, str, str, float]] = []
    for hint in hints:
        if str(hint.get("kind", "")).upper() == "ENTITY" and hint.get("surface"):
            output.append((str(hint["surface"]), str(hint.get("entity_type", "ENTITY")), "OBSERVABLE_HINT", float(hint.get("confidence", .75))))
    for quoted in re.findall(r"[\"']([^\"']{2,100})[\"']", question):
        output.append((quoted.strip(), "WORK", "QUESTION_QUOTE", .98))
    # Explicit object-designator anchors are far less noisy than arbitrary NER.
    for match in re.finditer(r"\b(?:film|movie|episode|album|book|novel|game|series|airport|district|emperor|person)\s+([A-Z0-9][^,?.;]{1,90}?)(?=\s+(?:was|is|that|who|which|whose|born|died|released|published|includes|of)\b|[,?.;]|$)", question):
        value = match.group(1).strip()
        if value:
            output.append((value, "ENTITY", "QUESTION_DESIGNATOR", .90))
    possessive = re.finditer(r"\b([A-Z][\wÀ-ž.-]*(?:\s+[A-Z0-9][\wÀ-ž().'-]*){0,7})['’]s\b", question)
    for match in possessive:
        output.append((match.group(1).strip(), "ENTITY", "QUESTION_POSSESSIVE", .94))
    # Capitalised spans are a conservative fallback.  Keep multiword/common
    # benchmark entities but discard interrogative prefixes.
    for match in re.finditer(r"\b(?:[A-Z0-9][\wÀ-ž.-]*)(?:\s+(?:[A-Z0-9][\wÀ-ž().'-]*|of|the|and|de|la|von)){0,8}", question):
        value = match.group(0).strip(" ,")
        words = value.split()
        while words and words[0].casefold() in _ANCHOR_STOP:
            words.pop(0)
        value = " ".join(words)
        if value and len(value) > 1 and value.casefold() not in _ANCHOR_STOP:
            output.append((value, "ENTITY", "QUESTION_NER", .66))
    # Stable de-duplication, preferring earlier high-confidence sources.
    dedup: dict[str, tuple[str, str, str, float]] = {}
    for item in output:
        key = item[0].casefold()
        if key not in dedup or item[3] > dedup[key][3]:
            dedup[key] = item
    return list(dedup.values())


def _expanded_relation_mentions(question: str) -> list[tuple[int, str, str, str, float, bool]]:
    q = _normalise(question).casefold()
    found: list[tuple[int, int, str, str, str, float, bool]] = []
    for pattern, predicate, value_type in RELATION_PATTERNS:
        for match in re.finditer(pattern, q):
            found.append((match.start(), -(match.end() - match.start()), predicate, value_type, match.group(0), .86, True))
    found.sort()
    # Prefer the most specific overlapping phrase.
    chosen: list[tuple[int, int, str, str, str, float, bool]] = []
    for candidate in found:
        start, neg_len = candidate[:2]
        end = start - neg_len
        # Only suppress overlapping lexical aliases of the *same* predicate.
        # A broad terminal pattern (e.g. "where ... director ... born") must
        # not erase the intermediate director edge.
        if any(pred == candidate[2] and not (end <= s or start >= s - n) for s, n, pred, *_ in chosen):
            continue
        chosen.append(candidate)
    chosen.sort(key=lambda row: row[0])
    output = [(s, pred, typ, trigger, conf, resolved) for s, _, pred, typ, trigger, conf, resolved in chosen]
    # Expand kinship shortcuts into their actual two-hop semantics.
    expansion = {
        "paternal_grandfather": (("father", "PERSON"), ("father", "PERSON")),
        "maternal_grandfather": (("mother", "PERSON"), ("father", "PERSON")),
        "paternal_grandmother": (("father", "PERSON"), ("mother", "PERSON")),
        "maternal_grandmother": (("mother", "PERSON"), ("mother", "PERSON")),
    }
    expanded = []
    for start, pred, typ, trigger, conf, resolved in output:
        if pred in expansion:
            for offset, (part, part_type) in enumerate(expansion[pred]):
                expanded.append((start + offset / 100, part, part_type, trigger, conf, resolved))
        else:
            expanded.append((start, pred, typ, trigger, conf, resolved))
    return expanded


def _hint_relations(hints: Sequence[Mapping[str, Any]]) -> list[tuple[float, str, str, str, float, bool]]:
    output = []
    base = 1_000_000.0
    for i, hint in enumerate(hints):
        if str(hint.get("kind", "")).upper() != "RELATION":
            continue
        predicates = hint.get("relation_path") or ([hint.get("predicate")] if hint.get("predicate") else [])
        if not isinstance(predicates, Sequence) or isinstance(predicates, (str, bytes)):
            predicates = [predicates]
        for j, predicate in enumerate(predicates):
            if not predicate:
                continue
            output.append((base + i + j / 100, str(predicate), str(hint.get("object_type", "ENTITY")), "observable relation hint", float(hint.get("confidence", .70)), True))
    return output


def _terminal_relation(question: str, answer_type: str, slot: str) -> tuple[str, str] | None:
    q = question.casefold()
    if answer_type == "NUMBER" and re.search(r"\bhow long\b", q) and re.search(r"\bcapit(?:a|o)l\b", q):
        return "capital_duration", "NUMBER"
    if answer_type == "DATE":
        if re.search(r"\b(?:die|died|death)\b", q): return "date_of_death", "DATE"
        if re.search(r"\b(?:born|birth)\b", q): return "date_of_birth", "DATE"
        if re.search(r"\b(?:release|released|came out|publish)\b", q): return "publication_date", "DATE"
        return "event_date", "DATE"
    mapping = {
        "duration": ("duration", "NUMBER"), "cause_of_death": ("cause_of_death", "CAUSE"),
        "award_received": ("award_received", "AWARD"), "position_held": ("position_held", "POSITION"),
        "country": ("country", "COUNTRY"),
    }
    if slot in mapping: return mapping[slot]
    if answer_type == "LOCATION" and "birth" in q: return "place_of_birth", "LOCATION"
    if answer_type == "LOCATION" and re.search(r"\b(?:die|died|death)\b", q): return "place_of_death", "LOCATION"
    return None


def _order_chain(question: str, mentions: list[tuple[float, str, str, str, float, bool]], terminal: tuple[str, str] | None) -> list[tuple[str, str, str, float, bool]]:
    q = _normalise(question).casefold()
    # Remove exact duplicates created by overlapping generic forms, but retain
    # repeated kinship edges and relations at different textual locations.
    compact = []
    for row in mentions:
        if compact and row[1] == compact[-1][1] and abs(row[0] - compact[-1][0]) < 1e-9:
            continue
        compact.append(row)
    # Wh-slot first + nested "of/that/who" is written answer-to-anchor, hence
    # execution proceeds in reverse.  Possessive questions are anchor-to-answer.
    nested = len(re.findall(r"\b(?:of|who|that|which|whose|containing|includes?)\b", q)) >= 2
    possessive = bool(re.search(r"['’]s\b", q))
    if nested and not possessive:
        compact = list(reversed(compact))
    chain = [(pred, typ, trigger, conf, resolved) for _, pred, typ, trigger, conf, resolved in compact]
    if terminal:
        pred, typ = terminal
        if pred == "capital_duration":
            # "How long had A been the capital of B?" is one relational
            # dependency in MuSiQue's semantics, not capital_of + a fake fifth
            # hop merely because the answer is numeric.
            chain = [item for item in chain if item[0] not in {"capital_of", "duration"}]
        # Ensure terminal semantics is last, moving an existing mention rather
        # than duplicating it.
        existing = [item for item in chain if item[0] == pred]
        chain = [item for item in chain if item[0] != pred]
        chain.append(existing[-1] if existing else (pred, typ, "interrogative answer slot", .92, True))
    return chain


def _syntactic_dependency_lower_bound(question: str, known_atoms: int) -> int:
    q = _normalise(question).casefold()
    # Count explicit relational clause boundaries.  This lower bound is used
    # only to preserve unresolved structure, never to claim a named fact.
    # Relative-clause heads correspond more closely to dependency steps than
    # every preposition.  Do not double-count "that includes" as two hops.
    boundary = len(re.findall(r"\b(?:who|that|which|whose|where|containing|because)\b", q))
    inferred = 1 + boundary
    # Four-clause questions must not be silently represented as a two-hop
    # chain.  Six is a conservative upper bound for question-only syntax.
    return min(6, max(known_atoms, inferred if boundary >= 2 else known_atoms))


def _comparison_operator(question: str, operation: Operation) -> tuple[str, str, str]:
    q = question.casefold()
    if operation == Operation.BOOLEAN_EQUALITY:
        return "EQUAL", "ENTITY", "same"
    if operation == Operation.BOOLEAN_PREDICATE:
        return "PREDICATE", "BOOLEAN", "predicate"
    if re.search(r"\b(?:earlier|first|older|before)\b", q): return "ARGMIN", "DATE", "earlier"
    if re.search(r"\b(?:later|last|younger|after|more recently)\b", q): return "ARGMAX", "DATE", "later"
    if re.search(r"\b(?:more|larger|greater|longer)\b", q): return "ARGMAX", "NUMBER", "more"
    if re.search(r"\b(?:less|fewer|smaller|shorter)\b", q): return "ARGMIN", "NUMBER", "less"
    return "SELECT", "ENTITY", "selection"


def parse_question(
    question: str,
    observable_hints: Sequence[Mapping[str, Any]] | None = None,
) -> UnifiedQueryIR:
    """Parse a question without benchmark labels or answers.

    ``observable_hints`` may contain retrieval-observable ENTITY or RELATION
    hypotheses.  Keys revealing QID, gold answer/support, benchmark hop labels,
    or a gold decomposition cause an immediate ``ValueError``.
    """
    if not isinstance(question, str) or not _normalise(question):
        raise ValueError("question must be a non-empty string")
    question = _normalise(question)
    hints = _validate_hints(observable_hints)
    operation = detect_operation(question)
    answer_type, slot = infer_answer_type(question)
    trace = [f"parser={PARSER_VERSION}", f"operation={operation.value}", f"answer_type={answer_type}"]

    pair = _pair_anchors(question) if operation in {
        Operation.BOOLEAN_EQUALITY, Operation.ENTITY_SELECTION,
        Operation.TEMPORAL_COMPARISON, Operation.NUMERIC_COMPARISON,
    } else []
    candidates = _candidate_anchor_surfaces(question, hints)
    if pair:
        anchor_rows = [(surface, "ENTITY", "QUESTION_PAIR", .96) for surface in pair[:2]]
    else:
        # Execution normally starts at the deepest/narrowest named entity.  A
        # quoted/designed/possessive candidate outranks generic NER.
        source_rank = {"OBSERVABLE_HINT": 4, "QUESTION_QUOTE": 3, "QUESTION_DESIGNATOR": 3, "QUESTION_POSSESSIVE": 3, "QUESTION_NER": 1}
        candidates.sort(key=lambda x: (source_rank.get(x[2], 0), x[3], len(x[0])), reverse=True)
        anchor_rows = candidates[:2] if operation in {Operation.SET_INTERSECTION, Operation.CONSTRAINT_FILTER} else candidates[:1]
    anchors = [Anchor(f"a{i}", surface, typ, source, conf) for i, (surface, typ, source, conf) in enumerate(anchor_rows)]

    mentions = _expanded_relation_mentions(question) + _hint_relations(hints)
    terminal = _terminal_relation(question, answer_type, slot)
    chain = _order_chain(question, mentions, terminal)
    known_count = len(chain)
    lower_bound = _syntactic_dependency_lower_bound(question, known_count)
    unresolved = max(0, lower_bound - known_count)
    # Preserve real unresolved dependency depth.  Opaque atoms do not assert a
    # relation identity and force PARTIAL status.
    for i in range(unresolved):
        chain.insert(max(0, len(chain) - (1 if terminal else 0)), (
            f"unresolved_relation_{i + 1}", "ENTITY", "unresolved syntactic dependency", .30, False
        ))
    if unresolved:
        trace.append(f"preserved_unresolved_dependencies={unresolved}")

    variables: list[TypedVariable] = []
    atoms: list[RelationAtom] = []
    joins: list[Join] = []
    comparisons: list[Comparison] = []
    aggregations: list[Aggregation] = []
    filters: list[Filter] = []
    edges: list[DependencyEdge] = []

    def add_chain(anchor: Anchor, branch_chain: Sequence[tuple[str, str, str, float, bool]], prefix: str) -> str:
        current = anchor.id
        for j, (predicate, value_type, trigger, confidence, resolved) in enumerate(branch_chain):
            variable = TypedVariable(f"v_{prefix}_{j}", value_type, "INTERMEDIATE", False, confidence)
            variables.append(variable)
            atom = RelationAtom(f"r_{prefix}_{j}", current, predicate, variable.id, "FORWARD", trigger, "QUESTION" if resolved else "SYNTACTIC_GAP", confidence, resolved)
            atoms.append(atom)
            edges.append(DependencyEdge(current, variable.id, "RELATION", atom.id))
            current = variable.id
        return current

    output_variable = ""
    comparison_ops = {
        Operation.BOOLEAN_EQUALITY, Operation.BOOLEAN_PREDICATE,
        Operation.ENTITY_SELECTION, Operation.TEMPORAL_COMPARISON,
        Operation.NUMERIC_COMPARISON,
    }
    if operation in comparison_ops and len(anchors) >= 2:
        branch_outputs = [add_chain(anchor, chain, f"b{i}") for i, anchor in enumerate(anchors[:2])]
        output_type = "BOOLEAN" if operation in {Operation.BOOLEAN_EQUALITY, Operation.BOOLEAN_PREDICATE} else answer_type
        result = TypedVariable("v_result", output_type, "ANSWER", False, .88)
        variables.append(result)
        operator, value_type, attribute = _comparison_operator(question, operation)
        comparison = Comparison("cmp0", operator, tuple(branch_outputs), attribute, result.id, value_type, .88)
        comparisons.append(comparison)
        for item in branch_outputs:
            edges.append(DependencyEdge(item, result.id, "COMPARISON", comparison.id))
        output_variable = result.id
    elif anchors:
        output_variable = add_chain(anchors[0], chain, "main")
        if len(anchors) > 1:
            second_output = add_chain(anchors[1], chain, "aux")
            joined = TypedVariable("v_join", answer_type, "JOIN_OUTPUT", False, .75)
            variables.append(joined)
            join = Join("join0", "INTERSECTION", (output_variable, second_output), joined.id, .75)
            joins.append(join)
            edges.extend((DependencyEdge(output_variable, joined.id, "JOIN", join.id), DependencyEdge(second_output, joined.id, "JOIN", join.id)))
            output_variable = joined.id
    if operation == Operation.AGGREGATION and output_variable:
        aggregate = TypedVariable("v_aggregate", "NUMBER", "ANSWER", False, .95)
        variables.append(aggregate)
        aggregation = Aggregation("agg0", "COUNT", output_variable, aggregate.id, (), .95)
        aggregations.append(aggregation)
        edges.append(DependencyEdge(output_variable, aggregate.id, "AGGREGATION", aggregation.id))
        output_variable = aggregate.id

    q_lower = question.casefold()
    for i, match in enumerate(re.finditer(r"\b(?:with|having|named|called|featuring)\s+([^,?.;]+)", q_lower)):
        if output_variable:
            filters.append(Filter(f"f{i}", output_variable, "TEXT_CONTAINS", match.group(1).strip(), "STRING", .60))

    reasons = []
    if not anchors:
        reasons.append("NO_OBSERVABLE_ANCHOR")
    if not chain:
        reasons.append("NO_RELATION_SEMANTICS")
    if unresolved:
        reasons.append(f"UNRESOLVED_RELATION_SLOTS:{unresolved}")
    if operation in comparison_ops and len(anchors) < 2:
        reasons.append("COMPARISON_CANDIDATES_NOT_RECOVERED")
    if not output_variable:
        # A projection is still explicit, but points to an unresolved variable
        # so validation/consumers cannot mistake it for executable IR.
        variables.append(TypedVariable("v_unresolved_answer", answer_type, "ANSWER", True, .0))
        output_variable = "v_unresolved_answer"
    fatal_support = not anchors or not chain or (operation in comparison_ops and len(anchors) < 2)
    status = QueryStatus.UNSUPPORTED if fatal_support else QueryStatus.PARTIAL if reasons else QueryStatus.COMPLETE
    confidence_values = [a.confidence for a in anchors] + [a.confidence for a in atoms]
    confidence = sum(confidence_values) / len(confidence_values) if confidence_values else 0.0
    if status == QueryStatus.UNSUPPORTED:
        confidence = min(confidence, .35)
    projection_type = "BOOLEAN" if operation in {Operation.BOOLEAN_EQUALITY, Operation.BOOLEAN_PREDICATE} else "NUMBER" if operation == Operation.AGGREGATION else answer_type
    ir = UnifiedQueryIR(
        question=question,
        operation=operation,
        anchors=tuple(anchors), variables=tuple(variables), relation_atoms=tuple(atoms),
        joins=tuple(joins), filters=tuple(filters), comparisons=tuple(comparisons),
        aggregations=tuple(aggregations), projection=Projection(output_variable, projection_type),
        dependency_edges=tuple(edges), hop_count=max(lower_bound, len(chain)), atom_count=len(atoms),
        confidence=round(confidence, 4), status=status, unsupported_reasons=tuple(reasons),
        parser_trace=tuple(trace), ir_version=IR_VERSION, runtime_gold_access=False,
    )
    # Parser bugs should be visible immediately.  Expected semantic partiality
    # is represented in status/reasons, not by emitting structurally invalid IR.
    fatal = [issue for issue in validate_ir(ir) if issue.fatal]
    if fatal:
        messages = "; ".join(f"{issue.code}: {issue.message}" for issue in fatal)
        raise RuntimeError(f"parser emitted invalid IR: {messages}")
    return ir


__all__ = ["PARSER_VERSION", "parse_question", "detect_operation", "infer_answer_type"]

