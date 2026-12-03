"""Question-only typed query schema with explicit answer-slot semantics.

This parser is deliberately independent of retrieval, candidate generation,
benchmark labels and Reader outcomes.  Its output is a semantic contract, not
evidence that any asserted fact is true.
"""
from __future__ import annotations

import re

from experiments.dccer_hybrid_fallback_correctness.query_schema_parser import parse_question as parse_v1
from experiments.dccer_v5_parallel_optimization_graph_e2e.typed_logical_executor import norm

VERSION = "dccer-typed-query-schema-v2-20261129"

RELATION_TYPES = {
    "director": "PERSON", "composer": "PERSON", "performer": "PERSON",
    "author": "PERSON", "founder": "PERSON", "father": "PERSON",
    "mother": "PERSON", "spouse": "PERSON", "sibling": "PERSON",
    "publisher": "ORGANIZATION", "employer": "ORGANIZATION",
    "place_of_birth": "LOCATION", "place_of_death": "LOCATION",
    "date_of_birth": "DATE", "date_of_death": "DATE",
    "cause_of_death": "CAUSE_OF_DEATH", "award_received": "AWARD",
    "country": "NATIONALITY", "publication_date": "DATE",
    "inception": "DATE", "population": "NUMBER", "household_count": "NUMBER",
    "duration": "NUMBER", "occupation": "OCCUPATION",
    "editor": "PERSON", "uncle": "PERSON", "aunt": "PERSON",
    "sibling_in_law": "PERSON", "mother_in_law": "PERSON",
    "father_in_law": "PERSON",
}

ROLE_PATTERNS = (
    ("director", r"\bdirectors?\b|\bdirected by\b"),
    ("composer", r"\bcomposers?\b|\bcomposed by\b|\bmusic by\b"),
    ("performer", r"\bperformers?\b|\bsingers?\b|\bsung by\b|\bperformed by\b"),
    ("author", r"\bauthors?\b|\bwriters?\b|\bwritten by\b"),
    ("publisher", r"\bpublishers?\b|\bpublished by\b|\bcompany that published\b"),
    ("founder", r"\bfounders?\b|\bfounded by\b|\bwho founded\b"),
    ("father", r"\bfathers?\b(?!-in-law)"), ("mother", r"\bmothers?\b(?!-in-law)"),
    ("spouse", r"\bspouses?\b|\b(?:wife|wives)\b|\bhusbands?\b"),
    ("sibling", r"\bsiblings?\b(?!-in-law)|\bbrothers?\b|\bsisters?\b"),
    ("editor", r"\beditors?\b|\bedited by\b"),
    ("sibling_in_law", r"\bsibling-in-law\b"),
    ("mother_in_law", r"\bmother-in-law\b"),
    ("father_in_law", r"\bfather-in-law\b"),
    ("uncle", r"\buncles?\b"), ("aunt", r"\baunts?\b"),
)


def _q(question: str) -> str:
    return re.sub(r"\s+", " ", question.casefold().replace("’", "'").replace("–", "-")).strip()


def _roles(question: str) -> list[str]:
    q = _q(question); found = []
    for relation, pattern in ROLE_PATTERNS:
        match = re.search(pattern, q)
        if match: found.append((match.start(), relation))
    return [relation for _, relation in sorted(found)]


def _selection_semantics(question: str) -> dict | None:
    q = _q(question)
    # A comparison needs an explicit two-candidate frame.  Words such as
    # "Last" or "More" inside a work title cannot create a comparison.
    if not (re.search(r"\sor\s", q) or re.search(r"\bfirst out of\b.+\sand\s", q)):
        return None
    relation, operator, direction, mode = "", "", "", "CHAIN"
    if re.search(r"\b(?:born|birth).*(?:earlier|first|older|before)\b|\b(?:older).+\bor\b", q):
        relation, operator, direction = "date_of_birth", "ARGMIN", "EARLIER"
    elif re.search(r"\b(?:born|birth).*(?:later|younger|after)\b|\b(?:younger).+\bor\b", q):
        relation, operator, direction = "date_of_birth", "ARGMAX", "LATER"
    elif re.search(r"\b(?:died|death).*(?:earlier|first|before)\b", q):
        relation, operator, direction = "date_of_death", "ARGMIN", "EARLIER"
    elif re.search(r"\b(?:died|death).*(?:later|last|after)\b", q):
        relation, operator, direction = "date_of_death", "ARGMAX", "LATER"
    elif re.search(r"\b(?:released|published|came out).*(?:earlier|first|before)\b", q):
        relation, operator, direction = "publication_date", "ARGMIN", "EARLIER"
    elif re.search(r"\b(?:released|published|came out).*(?:later|last|after|more recently)\b", q):
        relation, operator, direction = "publication_date", "ARGMAX", "LATER"
    elif re.search(r"\blived longer\b", q):
        relation, operator, direction, mode = "duration", "ARGMAX_DURATION", "LONGER", "PARALLEL_ATTRIBUTES"
    elif re.search(r"\b(?:more|most)\s+directors?\b", q):
        relation, operator, direction, mode = "director", "ARGMAX_COUNT", "MORE", "MULTI_VALUE_COUNT"
    elif re.search(r"\b(?:more|larger|greater)\s+(?:population|households?)\b|\bpopulation.*\b(?:larger|greater|more)\b", q):
        relation = "household_count" if "household" in q else "population"
        operator, direction = "ARGMAX", "MORE"
    elif re.search(r"\b(?:fewer|smaller|less)\s+(?:population|households?)\b", q):
        relation = "household_count" if "household" in q else "population"
        operator, direction = "ARGMIN", "LESS"
    if not relation:
        return None
    roles = [value for value in _roles(question) if value not in {relation, "founder"}]
    if relation == "duration":
        chain = ["date_of_birth", "date_of_death"]
    else:
        chain = roles + [relation]
    output_type = "WORK" if re.search(r"\bwhich\s+(?:film|movie|song|album|book|novel|work)\b", q) else "PERSON" if relation in {"date_of_birth", "date_of_death", "duration"} or re.search(r"\b(?:who|which person)\b", q) else "ENTITY"
    return {
        "kind": "ENTITY_SELECTION", "operator": operator, "arity": 2,
        "comparison_direction": direction, "attribute_mode": mode,
        "comparison_value_type": "NUMBER" if "COUNT" in operator or relation in {"population", "household_count", "duration"} else "DATE",
        "relation_chains": [chain, list(chain)], "output_type": output_type,
        "output_candidate_policy": "EXACTLY_ONE_QUERY_ANCHOR", "supported": True,
    }


def _boolean_semantics(question: str) -> dict | None:
    q = _q(question)
    if not re.match(r"^(?:are|were|do|does|did|is|was|have|has|can|could)\b", q):
        return None
    # An explicit A-or-B ordering question is selection despite the auxiliary.
    if re.search(r"\sor\s", q) and re.search(r"\b(?:earlier|later|first|last|older|younger|more|less|longer|shorter)\b", q):
        return None
    relation = ""
    if re.search(r"\bsame (?:country|nationality)\b|\bfrom the same country\b|\bsame nationality\b", q): relation = "country"
    elif re.search(r"\bsame (?:birthplace|place of birth)\b|\bborn in the same place\b", q): relation = "place_of_birth"
    elif re.search(r"\bsame (?:director|composer|author|publisher|father|mother|spouse)\b", q):
        relation = re.search(r"\bsame (director|composer|author|publisher|father|mother|spouse)\b", q).group(1)
    if not relation:
        return None
    roles = [value for value in _roles(question) if value != relation]
    chain = roles + [relation]
    return {
        "kind": "BOOLEAN_EQUAL", "operator": "EQUAL", "arity": 2,
        "comparison_direction": "EQUALITY", "attribute_mode": "CHAIN",
        "relation_chains": [chain, list(chain)], "output_type": "BOOLEAN",
        "output_candidate_policy": "YES_OR_NO", "supported": True,
    }


def infer_answer_slot(question: str) -> dict:
    """Independent semantic slot derived directly from interrogative meaning."""
    q = _q(question)
    if re.match(r"^why\b", q) and re.search(r"\b(?:die|died|death)\b", q):
        return {"name": "cause_of_death", "type": "CAUSE_OF_DEATH", "terminal_relation": "cause_of_death"}
    if re.search(r"\b(?:which|what)\s+award\b|\baward (?:did|does|was|is).*(?:receive|win|get|got)\b", q):
        return {"name": "award_received", "type": "AWARD", "terminal_relation": "award_received"}
    if re.match(r"^where\b", q) and re.search(r"\b(?:work|works|worked|employed|employer)\b", q):
        return {"name": "employer", "type": "ORGANIZATION", "terminal_relation": "employer"}
    if re.match(r"^where\b", q) and re.search(r"\b(?:born|birth)\b", q):
        return {"name": "place_of_birth", "type": "LOCATION", "terminal_relation": "place_of_birth"}
    if re.match(r"^where\b", q) and re.search(r"\b(?:die|died|death)\b", q):
        return {"name": "place_of_death", "type": "LOCATION", "terminal_relation": "place_of_death"}
    if re.search(r"\b(?:what|which)(?: is)? the (?:place of birth|birthplace)\b", q):
        return {"name": "place_of_birth", "type": "LOCATION", "terminal_relation": "place_of_birth"}
    if re.search(r"\b(?:what|which)(?: is)? the (?:place of death|death place)\b", q):
        return {"name": "place_of_death", "type": "LOCATION", "terminal_relation": "place_of_death"}
    if re.search(r"\b(?:what nationality|which nationality|nationality of)\b", q):
        return {"name": "nationality", "type": "NATIONALITY", "terminal_relation": "country"}
    if re.search(r"\b(?:which|what) country\b|\bfrom which country\b", q):
        return {"name": "country", "type": "COUNTRY", "terminal_relation": "country"}
    if re.match(r"^(?:when|what date|which date|what year|which year)\b", q) or re.search(r"\b(?:what|which)(?: is)? the date of (?:birth|death)\b", q):
        relation = "date_of_birth" if re.search(r"\b(?:born|birth|birthday)\b", q) else "date_of_death" if re.search(r"\b(?:die|died|death)\b", q) else "publication_date" if re.search(r"\b(?:release|released|publish|published)\b", q) else "inception" if re.search(r"\b(?:found|founded|establish|formed)\b", q) else "date"
        return {"name": relation, "type": "DATE", "terminal_relation": relation}
    if re.match(r"^how many\b", q):
        return {"name": "count", "type": "NUMBER", "terminal_relation": "count"}
    if re.match(r"^where\b", q):
        return {"name": "location", "type": "LOCATION", "terminal_relation": "location"}
    if re.match(r"^(?:who|whose)\b", q):
        return {"name": "person", "type": "PERSON", "terminal_relation": ""}
    if re.search(r"\bwhich (?:film|movie|song|album|book|novel|work)\b", q):
        return {"name": "work", "type": "WORK", "terminal_relation": ""}
    return {"name": "entity", "type": "ENTITY", "terminal_relation": ""}


def _single_chain(question: str, slot: dict) -> list[str]:
    q = _q(question)
    if "paternal grandfather" in q: base = ["father", "father"]
    elif "maternal grandfather" in q: base = ["mother", "father"]
    elif "paternal grandmother" in q: base = ["father", "mother"]
    elif "maternal grandmother" in q: base = ["mother", "mother"]
    elif re.search(r"\bcompany that published\b", q) and re.search(r"\bwho founded\b|\bfounder\b", q): base = ["publisher", "founder"]
    else:
        base = _roles(question)
        # "mother of the father of the director of Film" is written from
        # answer back to anchor; execution starts at the film.
        if len(re.findall(r"\bof\b", q)) >= 2 and "'s" not in q:
            base = list(reversed(base))
    terminal = slot.get("terminal_relation", "")
    if terminal and terminal != "date" and terminal not in base[-1:]:
        base.append(terminal)
    # A requested answer role is the terminal when no explicit wh-slot exists.
    if slot["type"] == "PERSON" and base:
        requested = re.search(r"^(?:who|whose).*?\b(father|mother|spouse|director|composer|performer|author|founder|editor|uncle|aunt|sibling-in-law|mother-in-law|father-in-law)\b", q)
        if requested and requested.group(1) in base and base[-1] != requested.group(1):
            base = [value for value in base if value != requested.group(1)] + [requested.group(1)]
    output = []
    for value in base:
        if not output or output[-1] != value: output.append(value)
    return output


def _pair_anchors(question: str) -> list[str]:
    q = question.strip().rstrip("?.")
    # Use the interrogative delimiter rather than the last comma, because a
    # candidate title may itself contain commas inside parentheses.
    framed = re.match(r"^(?:who|which\s+.+?)\s+(?:is|was|has|had)\s+.+?,\s*(.+?)\s+or\s+(.+)$", q, re.I)
    if framed: return [framed.group(1).strip(), framed.group(2).strip()]
    # Comma-delimited comparison frame is least ambiguous.
    if "," in q:
        tail = q.rsplit(",", 1)[-1].strip()
        pair = re.match(r"(.+?)\s+or\s+(.+)$", tail, re.I)
        if pair: return [pair.group(1).strip(), pair.group(2).strip()]
    first_out = re.search(r"\bfirst out of\s+(.+?)\s+and\s+(.+)$", q, re.I)
    if first_out: return [first_out.group(1).strip(), first_out.group(2).strip()]
    # Auxiliary frame: "Was A or B born first".
    body = re.sub(r"^(?:who|which .+?|was|were|is|are|did|do|does)\s+", "", q, flags=re.I)
    body = re.split(r"\s+(?:born|died|released|published|lived|has|have)\b", body, maxsplit=1, flags=re.I)[0]
    pair = re.match(r"(.+?)\s+or\s+(.+)$", body, re.I)
    if pair: return [pair.group(1).strip(), pair.group(2).strip()]
    # Equality frame with and/as.
    base = re.sub(r"^(?:are|were|do|does|did|is|was|have|has)\s+(?:both\s+)?", "", q, flags=re.I)
    base = re.split(r"\s+(?:located|born|from|share|have|originate)\b", base, maxsplit=1, flags=re.I)[0]
    pair = re.match(r"(.+?)\s+and\s+(.+)$", base, re.I)
    return [pair.group(1).strip(), pair.group(2).strip()] if pair else []


def _single_anchor(question: str) -> str:
    q = question.strip().rstrip("?.")
    possessive = re.search(r"(?:^|\s)(.+?)['’]s\s+(?:(?:paternal|maternal)\s+(?:grandfather|grandmother)|father|mother|wife|husband|spouse|director|composer|author|publisher|founder|performer|editor|uncle|aunt|sibling-in-law|mother-in-law|father-in-law)", q, re.I)
    if possessive:
        return re.sub(r"^(?:who|what|when|where|which .+?)\s+(?:is|was|did|does|do)?\s*", "", possessive.group(1), flags=re.I).strip()
    published = re.search(r"\bcompany that published\s+(.+)$", q, re.I)
    if published: return published.group(1).strip()
    work = re.search(r"\b(?:film|movie|song|album|book|novel|work)\s+(.+?)(?:\s+(?:was )?(?:born|died|die|from|receive|received|win|won|get|got))?$", q, re.I)
    if work: return work.group(1).strip()
    # Last grammatical "of" after a requested relation, preserving Of inside
    # a proper title by peeling only role prefixes.
    relation = re.search(r"\b(?:father|mother|director|composer|performer|author|founder|publisher|spouse|wife|husband|editor|uncle|aunt|sibling-in-law|mother-in-law|father-in-law)\s+of\s+(.+)$", q, re.I)
    if relation:
        value = relation.group(1)
        while True:
            nested = re.match(r"^(?:the\s+)?(?:father|mother|director|composer|performer|author|founder|publisher|spouse)\s+of\s+(.+)$", value, re.I)
            if not nested: break
            value = nested.group(1)
        return re.sub(r"^(?:the\s+)?(?:film|movie|song|album|book|novel)\s+", "", value, flags=re.I).strip()
    return ""


def parse_question_v2(question: str) -> dict:
    if not isinstance(question, str) or not question.strip(): raise ValueError("question must be non-empty")
    selection = _selection_semantics(question); boolean = None if selection else _boolean_semantics(question)
    base_v1 = parse_v1(question); slot = infer_answer_slot(question)
    if selection:
        operation = selection; slot = {"name": "selected_query_entity", "type": selection["output_type"],
                                       "terminal_relation": "", "candidate_policy": "QUERY_ANCHORS_ONLY"}
        anchors = _pair_anchors(question)
    elif boolean:
        operation = boolean; slot = {"name": "boolean_relation_equality", "type": "BOOLEAN",
                                     "terminal_relation": "", "candidate_policy": "YES_OR_NO"}
        anchors = _pair_anchors(question)
        if len(anchors) < 2: anchors = [x.get("surface", "") for x in base_v1.get("anchors", [])]
    else:
        chain = _single_chain(question, slot)
        operation = {"kind": "SINGLE_CHAIN", "operator": "PROJECT", "arity": 1,
                     "comparison_direction": "NONE", "attribute_mode": "CHAIN",
                     "relation_chains": [chain] if chain else [], "output_type": slot["type"],
                     "output_candidate_policy": "TYPED_VALUE", "supported": bool(chain)}
        anchors = [x.get("surface", "") for x in base_v1.get("anchors", [])]
        independent_anchor = _single_anchor(question)
        if independent_anchor: anchors = [independent_anchor]
    chains = operation.get("relation_chains", []); arity = operation["arity"]
    supported = bool(operation.get("supported") and len(chains) == arity and all(chains)
                     and len([x for x in anchors if x]) >= arity)
    dependencies = []
    for branch, chain in enumerate(chains):
        dependencies.append({"branch": branch, "anchor": anchors[branch] if branch < len(anchors) else "",
                             "steps": [{"hop": hop + 1, "predicate": predicate,
                                        "subject_type": "ENTITY" if hop == 0 else RELATION_TYPES.get(chain[hop - 1], "ENTITY"),
                                        "object_type": RELATION_TYPES.get(predicate, "ENTITY")}
                                       for hop, predicate in enumerate(chain)]})
    return {
        "version": VERSION, "question": question, "status": "SUPPORTED" if supported else "UNSUPPORTED",
        "operation": {**operation, "supported": supported},
        "answer_slot": {**slot, "candidate_policy": slot.get("candidate_policy", operation.get("output_candidate_policy", "TYPED_VALUE"))},
        "expected_answer_type": slot["type"], "anchors": [{"surface": x, "origin": "QUESTION_SURFACE"} for x in anchors[:arity]],
        "output_candidate_set": anchors[:2] if operation["kind"] == "ENTITY_SELECTION" else ["yes", "no"] if operation["kind"] == "BOOLEAN_EQUAL" else [],
        "relation_dependencies": dependencies, "logical_operators": [operation["operator"]],
        "comparison_direction": operation.get("comparison_direction", "NONE"),
        "required_branches": arity, "source_plan_required": False,
        "runtime_gold_access": False,
        "abstain_reasons": [] if supported else (["QUERY_DEPENDENCY_UNPARSED"] if not chains or not all(chains) else ["ANCHOR_ARITY_UNSATISFIED"]),
    }


parse_question = parse_question_v2

__all__ = ["VERSION", "RELATION_TYPES", "infer_answer_slot", "parse_question", "parse_question_v2"]
