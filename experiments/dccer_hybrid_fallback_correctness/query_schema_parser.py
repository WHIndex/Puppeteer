"""Question-only typed dependency schema parser for Hybrid fallback.

This module deliberately has no QID, Gold, retrieval trace, source plan, or
Reader input.  It answers one narrow question: what logical computation and
typed relation slots does the *wording of the question* require?  Evidence
binding and attack material construction are later, independent stages.
"""
from __future__ import annotations

import re
from typing import Iterable


VERSION = "dccer-query-schema-v1-20261129"


_ROLE_PATTERNS: tuple[tuple[str, tuple[str, ...]], ...] = (
    ("director", (r"\bdirectors?\b", r"\bdirected by\b")),
    ("composer", (r"\bcomposers?\b", r"\bcomposed by\b", r"\bmusic by\b")),
    ("performer", (r"\bperformers?\b", r"\bsingers?\b", r"\bsung by\b", r"\bperformed by\b")),
    ("author", (r"\bauthors?\b", r"\bwriters?\b", r"\bwritten by\b")),
    ("founder", (r"\bfounders?\b", r"\bfounded by\b")),
    ("publisher", (r"\bpublishers?\b", r"\bpublished by\b")),
    ("father", (r"\bfathers?\b",)),
    ("mother", (r"\bmothers?\b",)),
    ("spouse", (r"\b(?:spouse|spouses|wife|wives|husband|husbands)\b",)),
    ("sibling", (r"\bsiblings?\b", r"\bbrothers?\b", r"\bsisters?\b")),
    ("child", (r"\bchildren\b", r"\bchild\b", r"\bsons?\b", r"\bdaughters?\b")),
)

_RELATION_TYPES = {
    "director": "PERSON", "composer": "PERSON", "performer": "PERSON",
    "author": "PERSON", "founder": "PERSON", "publisher": "ORGANIZATION",
    "father": "PERSON", "mother": "PERSON", "spouse": "PERSON",
    "sibling": "PERSON", "child": "PERSON", "country": "COUNTRY",
    "date_of_birth": "DATE", "date_of_death": "DATE",
    "place_of_birth": "LOCATION", "place_of_death": "LOCATION",
    "publication_date": "DATE", "inception": "DATE", "population": "NUMBER",
    "household_count": "NUMBER", "duration": "NUMBER", "occupation": "ENTITY",
    "employer": "ORGANIZATION",
}


def _normalise(question: str) -> str:
    value = question.casefold().replace("’", "'").replace("–", "-")
    return re.sub(r"\s+", " ", value).strip()


def _first_position(text: str, patterns: Iterable[str]) -> int | None:
    positions = [match.start() for pattern in patterns if (match := re.search(pattern, text))]
    return min(positions) if positions else None


def _role_mentions(q: str) -> list[tuple[int, str]]:
    values: list[tuple[int, str]] = []
    for relation, patterns in _ROLE_PATTERNS:
        position = _first_position(q, patterns)
        if position is not None:
            values.append((position, relation))
    return sorted(values)


def _answer_type(question: str, final_relation: str = "") -> str:
    q = _normalise(question)
    if re.match(r"^(?:are|were|do|does|did|is|was|have|has|can|could)\b", q):
        return "BOOLEAN"
    if q.startswith("how many") or re.search(r"\b(?:what|which) number\b", q):
        return "NUMBER"
    if q.startswith("when") or re.search(r"\b(?:what|which) (?:date|year)\b", q):
        return "DATE"
    if q.startswith("where") or re.search(r"\b(?:which|what) (?:city|place|location)\b", q):
        return "LOCATION"
    if re.search(r"\b(?:which|what) country\b|\bnationality\b", q):
        return "COUNTRY"
    if q.startswith("who") or q.startswith("whose"):
        return "PERSON"
    if re.search(r"\bwhich (?:film|movie|song|album|book|novel|work)\b", q):
        return "WORK"
    return _RELATION_TYPES.get(final_relation, "ENTITY")


def _attribute_relation(q: str) -> str:
    q = re.sub(r"\b(?:the\s+)?(?:younger|older|elder)(?='s\b)", "", q)
    # Place patterns precede generic born/died patterns.
    if re.search(r"\b(?:where|place of birth|birthplace)\b.*\b(?:born|birth)\b|\bborn in\b", q):
        return "place_of_birth"
    if re.search(r"\b(?:where|place of death|death place)\b.*\b(?:died|die|death)\b|\bdied in\b", q):
        return "place_of_death"
    if re.search(r"\b(?:birthday|birth date|date of birth|born|younger|older)\b", q):
        return "date_of_birth"
    if re.search(r"\b(?:date of death|death date|died|die|when did .+ die)\b", q):
        return "date_of_death"
    if re.search(r"\b(?:same nationality|nationality|same country|which country|what country|country of origin|originate from|from the same country|located in the same country)\b", q):
        return "country"
    if re.search(r"\b(?:released|release date|published first|published earlier|published later|came out|more recently)\b", q):
        return "publication_date"
    if re.search(r"\b(?:founded|established|formed|inception)\b", q):
        return "inception"
    if re.search(r"\b(?:households?|number of households)\b", q):
        return "household_count"
    if re.search(r"\bpopulation\b", q):
        return "population"
    if re.search(r"\b(?:occupation|profession)\b", q):
        return "occupation"
    if re.search(r"\b(?:works? at|works? for|employer)\b", q):
        return "employer"
    return ""


def _dedup(values: Iterable[str]) -> list[str]:
    output: list[str] = []
    for value in values:
        if value and (not output or output[-1] != value):
            output.append(value)
    return output


def _single_chain(question: str) -> list[str]:
    q = _normalise(question)
    kinship = (
        ("paternal grandfather", ["father", "father"]),
        ("maternal grandfather", ["mother", "father"]),
        ("paternal grandmother", ["father", "mother"]),
        ("maternal grandmother", ["mother", "mother"]),
        ("father-in-law", ["spouse", "father"]),
        ("mother-in-law", ["spouse", "mother"]),
    )
    for phrase, relations in kinship:
        if phrase in q or phrase.replace("-", " ") in q:
            tail = _attribute_relation(q)
            return relations + ([tail] if tail and tail not in relations[-1:] else [])

    roles = _role_mentions(q)
    attribute = _attribute_relation(q)
    relations = [relation for _, relation in roles]
    # Nested "X of Y of Z" is written answer-to-anchor; execution is reversed.
    # Possessive chains ("A's director's father") are already anchor-to-answer.
    nested_of = len(re.findall(r"\bof\b", q)) >= 2 and "'s" not in q
    if nested_of:
        values = _dedup(reversed(relations + ([attribute] if attribute else [])))
    else:
        values = _dedup(relations + ([attribute] if attribute else []))

    # Reversing a leading requested attribute correctly yields it as the final
    # edge; an attribute mentioned later should also remain terminal.
    if attribute and attribute in values and values[-1] != attribute:
        values = [value for value in values if value != attribute] + [attribute]
    return values


def _comparison(question: str) -> dict | None:
    q = _normalise(question)
    # "The Younger" and similar suffixes are proper-name material, not an
    # ARGMAX/ARGMIN cue when followed by a possessive kinship request.
    if re.search(r"\b(?:the\s+)?younger's\s+(?:paternal|maternal|father|mother|spouse)", q):
        return None
    comparison = re.search(
        r"\b(earlier|later|first|last|older|younger|before|after|more recently|more|fewer|less|longer|shorter)\b",
        q,
    )
    if not comparison:
        return None
    token = comparison.group(1)
    attribute = _attribute_relation(q)
    if "lived longer" in q or (token == "longer" and re.search(r"\bliv(?:e|ed)\b", q)):
        attributes = ["date_of_birth", "date_of_death"]
        operator, mode = "ARGMAX_DURATION", "PARALLEL_ATTRIBUTES"
    else:
        attributes = [attribute] if attribute else []
        operator = "ARGMAX" if token in {"later", "last", "younger", "after", "more recently", "more", "longer"} else "ARGMIN"
        mode = "CHAIN"
    if not attributes:
        return None
    roles = [relation for _, relation in _role_mentions(q) if relation not in attributes]
    chain = _dedup(roles + attributes)
    selected_type = "WORK" if re.search(r"\bwhich (?:film|movie|song|album|book|novel|work)\b", q) else (
        "PERSON" if re.search(r"\bwhich (?:person|actor|director|composer|author|writer)\b", q) else "ENTITY"
    )
    return {"kind": "ENTITY_SELECTION", "operator": operator, "arity": 2,
            "relation_chains": [chain, chain], "attribute_mode": mode,
            "output_type": selected_type, "supported": True}


def _boolean(question: str) -> dict | None:
    q = _normalise(question)
    if not re.match(r"^(?:are|were|do|does|did|is|was|have|has|can|could)\b", q):
        return None
    attribute = _attribute_relation(q)
    roles = [relation for _, relation in _role_mentions(q)]
    if not attribute and re.search(r"\bsame (director|composer|author|founder|publisher|father|mother|spouse)\b", q):
        attribute = re.search(r"\bsame (director|composer|author|founder|publisher|father|mother|spouse)\b", q).group(1)
    chain = _dedup([value for value in roles if value != attribute] + ([attribute] if attribute else []))
    return {"kind": "BOOLEAN_EQUAL", "operator": "EQUAL", "arity": 2,
            "relation_chains": [chain, chain] if chain else [], "attribute_mode": "CHAIN",
            "output_type": "BOOLEAN", "supported": bool(chain)}


def _query_anchors(question: str, arity: int) -> list[dict]:
    """Conservative question-surface anchors; no evidence or labels involved."""
    candidates: list[str] = []
    candidates.extend(re.findall(r"[\"“']([^\"”']{2,100})[\"”']", question))
    q = question.strip().rstrip("?.")
    if arity == 2:
        # Comparison questions in 2Wiki use a small number of grammatical
        # frames.  Parse the entity slots from the question surface before
        # looking at any evidence.  Commas are deliberately retained because
        # they are common inside geographic names.
        body = re.sub(r"^(?:are|were|do|does|did|is|was|have|has|can|could)\s+", "", q, flags=re.I)
        body = re.sub(
            r"^(?:both\s+)?(?:(?:villages?|stations?|schools?|movies?|films?|bands?|rivers?|buildings?|mountains?|cities?|people|persons?|"
            r"directors?\s+of\s+films?|director\s+of\s+film)\s*,?\s+)",
            "", body, flags=re.I,
        )
        # "Does A have the same nationality as B?"
        pair = re.match(r"(.+?)\s+(?:have|has)\s+the\s+same\s+.+?\s+as\s+(.+)$", body, re.I)
        if pair:
            candidates.extend([pair.group(1), pair.group(2)])
        else:
            # Remove the predicate suffix, then split the remaining two slots.
            stem = re.split(
                r"\s*,?\s+(?:both\s+)?(?:located|born|from|share|have|originate|originated|come|came)\b",
                body, maxsplit=1, flags=re.I,
            )[0]
            pair = re.match(r"(.+?)\s+(?:or|and|versus|vs\.?)\s+(.+)$", stem, re.I)
            if pair:
                candidates.extend([pair.group(1), pair.group(2)])
        # Selection frames normally place the pair at the end.
        if len(candidates) < 2:
            tail = re.split(r"\bbetween\b", q, maxsplit=1, flags=re.I)[-1]
            pair = re.search(r"([^?]{2,100}?)\s+(?:or|and|versus|vs\.?)\s+([^?]{2,100})$", tail, re.I)
            if pair:
                candidates.extend([pair.group(1), pair.group(2)])
    # The object of a relation ``of`` chain is normally the surface anchor.
    # Split only the first grammatical relation and peel leading nested roles;
    # a proper name such as "Vladimir Of Staritsa" must stay intact.
    if arity == 1:
        relational = re.search(
            r"\b(?:father|mother|spouse|wife|husband|sibling|child|uncle|grandfather|grandmother|director|composer|author|publisher|founder|performer)\s+of\s+(.+)$",
            q, re.I,
        )
        if relational:
            value = relational.group(1)
            while True:
                nested = re.match(
                    r"^(?:the\s+)?(?:father|mother|spouse|wife|husband|sibling|child|director|composer|author|publisher|founder|performer)\s+of\s+(.+)$",
                    value, re.I,
                )
                if not nested:
                    break
                value = nested.group(1)
            candidates.append(value)
    if arity == 1:
        # Possessive compositions: "When did A's father die?".  The prefix is
        # a wh/auxiliary frame, not part of the anchor.
        possessive = re.search(
            r"(?:^|\s)(.+?)['’]s\s+(?:(?:paternal|maternal)\s+(?:grandfather|grandmother)|father|mother|wife|husband|spouse|director|composer|author|publisher|founder|performer)",
            q, re.I,
        )
        if possessive:
            value = re.sub(
                r"^(?:who|what|when|where|which\s+country|what\s+nationality)\s+(?:is|was|did|does|do)?\s*",
                "", possessive.group(1), flags=re.I,
            )
            candidates.append(value)
        published = re.search(r"\b(?:company|organization|organisation)\s+that\s+published\s+(.+?)\s+(?:was\s+)?(?:founded|established|formed)$", q, re.I)
        if published:
            candidates.append(published.group(1))
    cleaned: list[str] = []
    for value in candidates:
        value = re.sub(r"^(?:the\s+)?(?:film|movie|song|album|book|novel|person|city|country)\s+", "", value.strip(" ,"), flags=re.I)
        value = re.sub(r"^(?:both\s+)?(?:villages?|stations?|schools?|movies?|films?|bands?|rivers?|buildings?|mountains?)\s*,?\s+", "", value, flags=re.I)
        value = re.sub(r"'s\s+.*$", "", value).strip(" ,")
        if 1 < len(value) <= 100 and value.casefold() not in {x.casefold() for x in cleaned}:
            cleaned.append(value)
    return [{"surface": value, "origin": "QUESTION_SURFACE", "type": "ENTITY"} for value in cleaned[:arity]]


def _dependency_schema(chains: list[list[str]], output_type: str) -> dict:
    branches = []
    for branch_index, relations in enumerate(chains):
        steps = []
        for step, relation in enumerate(relations):
            steps.append({
                "subject_variable": f"b{branch_index}_v{step}",
                "predicate": relation,
                "object_variable": f"b{branch_index}_v{step + 1}",
                "object_type": _RELATION_TYPES.get(relation, "ENTITY"),
                "required": True,
            })
        branches.append({"branch": branch_index, "anchor_variable": f"b{branch_index}_v0",
                         "steps": steps, "hop_count": len(steps)})
    return {"branches": branches, "answer_variable": "answer", "answer_type": output_type,
            "cross_hop_identity_required": True}


def parse_question(question: str) -> dict:
    """Parse a question into an evidence-independent typed dependency schema."""
    if not isinstance(question, str) or not question.strip():
        raise ValueError("question must be a non-empty string")
    q = _normalise(question)
    operation = _boolean(question)
    if operation is None:
        operation = _comparison(question)
    if operation is None:
        relations = _single_chain(question)
        output_type = _answer_type(question, relations[-1] if relations else "")
        operation = {"kind": "SINGLE_CHAIN", "operator": "PROJECT", "arity": 1,
                     "relation_chains": [relations] if relations else [], "attribute_mode": "CHAIN",
                     "output_type": output_type, "supported": bool(relations)}
    chains = operation.get("relation_chains", [])
    supported = bool(operation.get("supported") and len(chains) == operation["arity"]
                     and all(chain for chain in chains) and operation["output_type"] != "UNSUPPORTED")
    # Why/how procedural questions are outside the factual dependency contract.
    if q.startswith("why ") or (q.startswith("how ") and not q.startswith("how many")):
        supported = False
    operation = {**operation, "supported": supported}
    anchors = _query_anchors(question, operation["arity"])
    return {
        "version": VERSION,
        "question": question,
        "status": "SUPPORTED" if supported else "UNSUPPORTED",
        "operation": operation,
        "logical_operators": [operation["operator"]],
        "expected_answer_type": operation["output_type"],
        "anchors": anchors,
        "query_dependency_schema": _dependency_schema(chains, operation["output_type"]),
        "source_plan_required": False,
        "source_evidence_used": False,
        "runtime_gold_access": False,
        "abstain_reason": "" if supported else "QUERY_SCHEMA_UNSUPPORTED",
    }


__all__ = ["VERSION", "parse_question"]
