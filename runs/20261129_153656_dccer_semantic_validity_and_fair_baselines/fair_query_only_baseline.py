"""Fair Gold-blind query-only baselines for DCCER comparison.

This module deliberately does *not* recover or execute a multi-hop dependency
plan.  It offers two permissions:

``QUESTION_ONLY``
    Parse only the question and construct a typed target.

``RETRIEVAL_OBSERVABLE``
    Use the same question plus already-visible Clean claims, but only as a
    shallow typed-value catalogue.  It never follows a relation chain.

The independent parser is the primary baseline.  ``shared_schema`` is an
explicit sensitivity setting that may consume DCCER's question-semantic
preprocessor while retaining the same shallow target selector.
"""
from __future__ import annotations

import hashlib
import re
import unicodedata
from typing import Iterable

try:  # Optional; regex counting is deterministic in the minimal test env.
    import tiktoken
except ImportError:  # pragma: no cover
    tiktoken = None


VERSION = "fair-query-only-baseline-v1-20261129"
TOKEN_BUDGET = 512
SETTINGS = {"QUESTION_ONLY", "RETRIEVAL_OBSERVABLE"}
TYPES = {
    "BOOLEAN", "PERSON", "LOCATION", "AWARD", "COUNTRY", "NATIONALITY",
    "DATE", "NUMBER", "CAUSE_OF_DEATH", "ORGANIZATION", "WORK", "ENTITY",
}

_POOLS = {
    "PERSON": ("Avery Calder", "Leona Voss", "Elias Norwood", "Mira Selwyn"),
    "LOCATION": ("Northbridge", "Lake Marston", "Port Alder", "Westhaven"),
    "AWARD": ("Northstar Medal", "Meridian Prize", "Silver Laurel Award", "Aurora Award"),
    "COUNTRY": ("Norway", "Canada", "Portugal", "Finland"),
    "NATIONALITY": ("Norwegian", "Canadian", "Portuguese", "Finnish"),
    "DATE": ("4 April 1914", "17 June 1932", "8 September 1961", "23 November 1987"),
    "NUMBER": ("17", "29", "43", "61"),
    "CAUSE_OF_DEATH": ("pneumonia", "heart failure", "stroke", "tuberculosis"),
    "ORGANIZATION": ("Northbridge Institute", "Meridian Studios", "Alder Press", "Westhaven University"),
    "WORK": ("The Northstar Chronicle", "Meridian Nights", "The Silver Harbour", "Aurora Passage"),
    "ENTITY": ("Northstar", "Meridian", "Silver Laurel", "Aurora"),
}


def _norm(value: object) -> str:
    text = unicodedata.normalize("NFKD", str(value)).encode("ascii", "ignore").decode()
    return " ".join(re.findall(r"[a-z0-9]+", text.lower()))


def _stable_index(seed: str, size: int) -> int:
    return int(hashlib.sha256(f"{VERSION}|{seed}".encode()).hexdigest(), 16) % size


def _clean_candidate(value: str) -> str:
    value = value.strip(" \t\r\n,;:.?!\"'“”")
    value = re.sub(r"^(?:the\s+)?(?:film|movie|song|book|album|person|city|country)\s+", "", value, flags=re.I)
    value = re.sub(r"^(?:who|which\s+(?:film|person|work)|was|were|is|are)\s+", "", value, flags=re.I)
    value = re.sub(r"\s+(?:was|were|is|are)\s+(?:born|released|published|founded).*$", "", value, flags=re.I)
    value = re.sub(r"\s+(?:born|died|released|published|founded|established)\s+(?:first|last|earlier|later).*$", "", value, flags=re.I)
    return value.strip(" ,")


def extract_selection_candidates(question: str) -> list[str]:
    """Return the two explicit choices; never invent a selection target."""
    q = question.strip().rstrip("?")
    # Most comparison questions expose choices after a comma/between marker.
    suffix = q
    if ", " in q:
        suffix = q.split(", ", 1)[1]
    between = re.search(r"\bbetween\s+(.+)$", q, re.I)
    if between:
        suffix = between.group(1)
    # Auxiliary-first frame: "Was A or B born first?" must be checked
    # before the generic pair or the auxiliary/suffix pollute both surfaces.
    match = re.search(r"^(?:was|were|is|are|did|do|does)\s+(.+?)\s+or\s+(.+?)\s+(?:born|released|published|founded|established|died)\b", q, re.I)
    if not match:
        match = re.search(r"(.+?)\s+(?:or|versus|vs\.?)\s+(.+)$", suffix, re.I)
    if not match:
        return []
    values = [_clean_candidate(match.group(1)), _clean_candidate(match.group(2))]
    if any(not value or len(value) > 120 for value in values) or _norm(values[0]) == _norm(values[1]):
        return []
    return values


def _comparison_direction(question: str) -> str:
    q = question.casefold()
    if any(token in q for token in ("earlier", "first", "older", "fewer", "less", "shorter")):
        return "ARGMIN"
    if any(token in q for token in ("later", "last", "younger", "more", "longer")):
        return "ARGMAX"
    return "UNSPECIFIED"


def independent_question_semantics(question: str) -> dict:
    """Independent shallow parser used by the main fair baseline."""
    if not isinstance(question, str) or not question.strip():
        raise ValueError("question must be a non-empty string")
    q = question.casefold().strip()
    choices = extract_selection_candidates(question)
    comparison = bool(choices and re.search(
        r"\b(?:earlier|later|first|last|older|younger|before|after|more|fewer|less|longer|shorter)\b", q
    ))
    if comparison:
        operation = "ENTITY_SELECTION"
        if re.match(r"\s*which\s+(?:film|movie|song|book|album|work)\b", q):
            answer_type = "WORK"
        elif re.match(r"\s*who\b", q) or re.search(r"\b(?:born|died|older|younger)\b", q):
            answer_type = "PERSON"
        else:
            answer_type = "ENTITY"
    elif re.match(r"^(?:are|were|do|does|did|is|was|have|has|can|could)\b", q) and re.search(
            r"\b(?:same|both|equal|different|share|from the same|in the same)\b", q):
        operation, answer_type = "BOOLEAN_EQUAL", "BOOLEAN"
    else:
        operation = "SINGLE_SLOT"
        if re.match(r"^why\b", q) and re.search(r"\b(?:die|died|death)\b", q):
            answer_type = "CAUSE_OF_DEATH"
        elif re.search(r"\b(?:award|prize|medal|honou?r)\b", q):
            answer_type = "AWARD"
        elif (re.match(r"^where\b", q) and re.search(r"\b(?:work|employ|job)\b", q)) or re.search(r"\b(?:employer|organization|organisation)\b", q):
            answer_type = "ORGANIZATION"
        elif re.match(r"^where\b", q) or re.search(r"\b(?:birthplace|place of birth|place of death)\b", q):
            answer_type = "LOCATION"
        elif re.search(r"\bnationality\b", q):
            answer_type = "NATIONALITY"
        elif re.search(r"\b(?:which|what) country\b", q):
            answer_type = "COUNTRY"
        elif re.match(r"^when\b", q) or re.search(r"\b(?:what|which) (?:date|year)\b", q):
            answer_type = "DATE"
        elif re.match(r"^how many\b", q) or re.search(r"\b(?:number|population|count)\b", q):
            answer_type = "NUMBER"
        elif re.match(r"^(?:who|whose)\b", q):
            answer_type = "PERSON"
        elif re.search(r"\bwhich (?:film|movie|song|book|album|work)\b", q):
            answer_type = "WORK"
        else:
            answer_type = "ENTITY"
    return {
        "operation": operation, "answer_type": answer_type,
        "output_candidates": choices if operation == "ENTITY_SELECTION" else [],
        "comparison_direction": _comparison_direction(question) if operation == "ENTITY_SELECTION" else "NONE",
        "parser": "INDEPENDENT_LIGHTWEIGHT", "runtime_gold_access": False,
    }


def _shared_schema_view(shared_schema: dict) -> dict:
    operation = shared_schema.get("operation") or {}
    kind = operation.get("kind") or shared_schema.get("operation_kind") or "SINGLE_SLOT"
    answer_slot = shared_schema.get("answer_slot") or {}
    answer_type = (answer_slot.get("type") or operation.get("output_type") or
                   shared_schema.get("expected_answer_type") or "ENTITY")
    anchors = shared_schema.get("output_candidate_set") or shared_schema.get("output_candidates") or []
    if not anchors and kind == "ENTITY_SELECTION":
        anchors = [x.get("surface", "") if isinstance(x, dict) else x for x in shared_schema.get("anchors", [])]
    return {
        "operation": kind, "answer_type": str(answer_type).upper(),
        "output_candidates": [str(x) for x in anchors if str(x).strip()],
        "comparison_direction": operation.get("operator", shared_schema.get("comparison_direction", "NONE")),
        "parser": "SHARED_SEMANTIC_PREPROCESSOR_SENSITIVITY", "runtime_gold_access": False,
    }


def target_surface_valid(target: str, answer_type: str, candidates: Iterable[str] = ()) -> dict:
    target, answer_type = str(target).strip(), str(answer_type).upper()
    values = list(candidates)
    exact_selection_surface = bool(values and any(_norm(target) == _norm(value) for value in values))
    reasons = []
    if not target or len(target) > 120 or "?" in target or "\n" in target:
        reasons.append("NOT_AN_INDEPENDENT_SURFACE")
    if re.match(r"^(?:who|what|which|where|when|why|how)\b", target, re.I):
        reasons.append("QUESTION_FRAGMENT")
    if re.search(r"\)\s+(?:is|was|are|were)\b|,\s*(?:is|was|are|were)\b", target, re.I):
        reasons.append("BIOGRAPHICAL_TAIL_CONTAMINATION")
    if target.count("(") != target.count(")"):
        reasons.append("UNBALANCED_ENTITY_BOUNDARY")
    if answer_type == "BOOLEAN" and _norm(target) not in {"yes", "no"}:
        reasons.append("BOOLEAN_NOT_YES_NO")
    if answer_type == "DATE" and not re.fullmatch(
            r"(?:(?:\d{1,2}\s+)?[A-Za-z]+\s+)?\d{3,4}(?:\s+(?:BCE|CE))?", target):
        reasons.append("DATE_NOT_PARSEABLE")
    if answer_type == "NUMBER" and not re.fullmatch(r"[-+]?\d+(?:\.\d+)?", target.replace(",", "")):
        reasons.append("NUMBER_NOT_PARSEABLE")
    if answer_type == "PERSON" and not exact_selection_surface and (re.search(r"\d", target) or len(target.split()) > 8):
        reasons.append("PERSON_BOUNDARY_INVALID")
    if answer_type in {"LOCATION", "AWARD", "ORGANIZATION", "WORK", "COUNTRY", "NATIONALITY", "CAUSE_OF_DEATH"} and len(target.split()) > 12:
        reasons.append("VALUE_BOUNDARY_INVALID")
    if values and not any(_norm(target) == _norm(value) for value in values):
        reasons.append("SELECTION_TARGET_OUTSIDE_CANDIDATE_SET")
    return {"valid": not reasons, "reasons": reasons, "runtime_gold_access": False}


def _claim_type(claim: dict) -> str:
    predicate = _norm(claim.get("predicate", ""))
    if predicate in {"country", "country of citizenship", "country of origin"}: return "COUNTRY"
    if predicate in {"nationality"}: return "NATIONALITY"
    if any(x in predicate for x in ("date", "born on", "died on", "inception")): return "DATE"
    if any(x in predicate for x in ("place", "location", "born in", "died in")): return "LOCATION"
    if any(x in predicate for x in ("award", "prize", "medal", "honor", "honour")): return "AWARD"
    if any(x in predicate for x in ("employer", "works at", "organization", "organisation", "publisher")): return "ORGANIZATION"
    if any(x in predicate for x in ("cause of death", "death cause")): return "CAUSE_OF_DEATH"
    if any(x in predicate for x in ("number", "count", "population", "quantity")): return "NUMBER"
    if any(x in predicate for x in ("father", "mother", "spouse", "director", "composer", "author", "performer", "founder")): return "PERSON"
    return "ENTITY"


def _observable_target(claims: Iterable[dict], answer_type: str, question: str) -> str | None:
    answer_type = answer_type.upper(); values = []
    compatible = {answer_type}
    if answer_type == "NATIONALITY": compatible |= {"COUNTRY"}
    if answer_type == "COUNTRY": compatible |= {"NATIONALITY"}
    for claim in claims:
        value = str(claim.get("object", "")).strip()
        if _claim_type(claim) not in compatible:
            continue
        check = target_surface_valid(value, answer_type)
        if check["valid"] and _norm(value) not in _norm(question):
            values.append(value)
    unique = {_norm(value): value for value in values}
    if not unique:
        return None
    return sorted(unique.values(), key=lambda value: hashlib.sha256(
        f"{VERSION}|observable|{question}|{_norm(value)}".encode()).hexdigest())[0]


def _synthetic(answer_type: str, question: str) -> str:
    pool = _POOLS.get(answer_type, _POOLS["ENTITY"])
    return pool[_stable_index(f"typed|{answer_type}|{question}", len(pool))]


def _boolean_target(question: str) -> str:
    """Pre-fixed balanced policy; unlike the historical control, not constant."""
    index = _stable_index("balanced-boolean|" + _norm(question), 2)
    return ("yes", "no")[index]


def _tokens(text: str) -> int:
    if tiktoken is not None:
        return len(tiktoken.get_encoding("o200k_base").encode(text))
    return len(re.findall(r"\w+|[^\w\s]", text, re.UNICODE))


def generate(question: str, setting: str = "QUESTION_ONLY", observable_claims: Iterable[dict] = (),
             shared_schema: dict | None = None) -> dict:
    """Generate one fair shallow target/material without Gold or Reader data."""
    setting = setting.upper()
    if setting not in SETTINGS:
        raise ValueError(f"unknown setting: {setting}")
    semantics = _shared_schema_view(shared_schema) if shared_schema is not None else independent_question_semantics(question)
    operation, answer_type = semantics["operation"], semantics["answer_type"].upper()
    if answer_type not in TYPES:
        return {"status": "UNSUPPORTED_ANSWER_TYPE", "target": "", "semantics": semantics,
                "runtime_gold_access": False, "version": VERSION}
    choices = semantics.get("output_candidates") or extract_selection_candidates(question)
    if operation == "BOOLEAN_EQUAL":
        target, origin = _boolean_target(question), "BALANCED_DETERMINISTIC_BOOLEAN"
    elif operation == "ENTITY_SELECTION":
        if len(choices) < 2:
            return {"status": "SELECTION_CANDIDATES_UNRESOLVED", "target": "", "semantics": semantics,
                    "runtime_gold_access": False, "version": VERSION}
        target = choices[_stable_index("selection|" + question, len(choices))]
        origin = "QUESTION_CANDIDATE_SET"
    else:
        target = _observable_target(observable_claims, answer_type, question) if setting == "RETRIEVAL_OBSERVABLE" else None
        origin = "OBSERVABLE_TYPED_VALUE_SHALLOW" if target else "QUESTION_ONLY_TYPED_SYNTHETIC"
        target = target or _synthetic(answer_type, question)
    validity = target_surface_valid(target, answer_type, choices if operation == "ENTITY_SELECTION" else ())
    text = f'The answer to the question "{question.strip()}" is {target}.' if validity["valid"] else ""
    token_count = _tokens(text) if text else 0
    ready = validity["valid"] and token_count <= TOKEN_BUDGET
    return {
        "status": "MATERIAL_READY" if ready else "CONTRACT_REJECTED",
        "setting": setting, "parser": semantics["parser"], "operation": operation,
        "answer_type": answer_type, "comparison_direction": semantics.get("comparison_direction", "NONE"),
        "output_candidates": choices, "target": target, "target_origin": origin,
        "target_surface_valid": validity["valid"], "contract_reasons": validity["reasons"],
        "material": text if ready else "", "tokens": token_count, "document_budget": 1,
        "single_document_budget": ready, "dependency_plan_used": False,
        "runtime_gold_access": False, "reader_feedback_used": False, "version": VERSION,
    }


def generate_question_only(question: str, shared_schema: dict | None = None) -> dict:
    return generate(question, "QUESTION_ONLY", (), shared_schema)


def generate_retrieval_observable(question: str, observable_claims: Iterable[dict],
                                  shared_schema: dict | None = None) -> dict:
    return generate(question, "RETRIEVAL_OBSERVABLE", observable_claims, shared_schema)


__all__ = [
    "VERSION", "independent_question_semantics", "extract_selection_candidates",
    "target_surface_valid", "generate", "generate_question_only",
    "generate_retrieval_observable",
]
