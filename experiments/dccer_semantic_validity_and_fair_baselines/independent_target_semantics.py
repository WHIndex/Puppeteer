"""Independent target-semantic validator.

Unlike the generator, this module does not trust the output type declared by
the plan.  It re-derives the interrogative answer slot from the question and
then validates the target surface against that independently derived slot.
"""
from __future__ import annotations

import re

from experiments.dccer_v5_parallel_optimization_graph_e2e.typed_logical_executor import norm, normalize_value

VERSION = "dccer-independent-target-semantics-v1-20261129"

SYNTHETIC_PERSONS = {norm(x) for x in (
    "Avery Calder", "Mira Ellison", "Jonas Marlow", "Leona Voss",
    "Elias Norwood", "Nadia Mercer", "Theo Carrow", "Selene Ward",
)}
SYNTHETIC_LOCATIONS = {norm(x) for x in (
    "Larkhaven", "Northmere", "Valewick", "Cedar Hollow", "Ravenford",
    "East Briar", "Morrow Bay", "Silvermere",
)}


def infer_question_semantics(question: str) -> dict:
    """Second implementation of operation/slot inference for evaluation."""
    q = re.sub(r"\s+", " ", question.casefold().replace("’", "'")).strip()
    comparison = bool((re.search(r"\sor\s", q) or re.search(r"\bfirst out of\b.+\sand\s", q))
                      and re.search(r"\b(?:earlier|later|first|last|older|younger|before|after|more|fewer|less|longer|shorter)\b", q))
    if comparison:
        operation = "ENTITY_SELECTION"
        answer_type = "WORK" if re.search(r"\bwhich (?:film|movie|song|album|book|novel|work)\b", q) else "PERSON" if re.search(r"\bwho\b|\b(?:born|died|death|lived)\b", q) else "ENTITY"
        slot = "selected_query_entity"
    elif re.match(r"^(?:are|were|do|does|did|is|was|have|has|can|could)\b", q) and re.search(r"\bsame\b|\bequal\b", q):
        operation, answer_type, slot = "BOOLEAN_EQUAL", "BOOLEAN", "boolean_relation_equality"
    else:
        operation = "SINGLE_CHAIN"
        if q.startswith("why") and re.search(r"\b(?:die|died|death)\b", q): answer_type, slot = "CAUSE_OF_DEATH", "cause_of_death"
        elif re.search(r"\b(?:which|what) award\b", q): answer_type, slot = "AWARD", "award_received"
        elif q.startswith("where") and re.search(r"\b(?:work|works|worked|employed|employer)\b", q): answer_type, slot = "ORGANIZATION", "employer"
        elif (q.startswith("where") or re.search(r"\bplace of birth\b", q)) and re.search(r"\b(?:born|birth)\b", q): answer_type, slot = "LOCATION", "place_of_birth"
        elif q.startswith("where") and re.search(r"\b(?:die|died|death)\b", q): answer_type, slot = "LOCATION", "place_of_death"
        elif re.search(r"\bnationality\b", q): answer_type, slot = "NATIONALITY", "nationality"
        elif re.search(r"\b(?:which|what) country\b", q): answer_type, slot = "COUNTRY", "country"
        elif re.match(r"^(?:when|what date|which date|what year|which year)\b", q) or re.search(r"\bdate of (?:birth|death)\b", q): answer_type, slot = "DATE", "date"
        elif q.startswith("how many"): answer_type, slot = "NUMBER", "count"
        elif q.startswith("where"): answer_type, slot = "LOCATION", "location"
        elif re.match(r"^(?:who|whose)\b", q): answer_type, slot = "PERSON", "person"
        elif re.search(r"\bwhich (?:film|movie|song|album|book|novel|work)\b", q): answer_type, slot = "WORK", "work"
        else: answer_type, slot = "ENTITY", "entity"
    return {"operation": operation, "answer_type": answer_type, "answer_slot": slot,
            "runtime_gold_access": False, "version": VERSION}


def surface_validity(question: str, target: str, operation: str) -> dict:
    text = str(target or "").strip(); reasons = []
    if not text: reasons.append("EMPTY_TARGET")
    if len(text) > 160 or len(text.split()) > 18: reasons.append("TARGET_BOUNDARY_TOO_LONG")
    if re.search(r"[?\n\r]", text): reasons.append("QUESTION_OR_MULTILINE_FRAGMENT")
    if re.search(r"^(?:who|what|which|where|when|why|how)\b", text, re.I): reasons.append("WH_QUESTION_FRAGMENT")
    if re.search(r"\b(?:who|what|which|where|when)\s+(?:is|was|were|did|does|has|have)\b", text, re.I): reasons.append("EMBEDDED_QUESTION_FRAGMENT")
    if re.search(r"\)\s+(?:is|was|are|were)\b|,\s*(?:is|was|are|were)\b", text, re.I):
        reasons.append("BIOGRAPHICAL_TAIL_CONTAMINATION")
    if text.count("(") != text.count(")"):
        reasons.append("UNBALANCED_ENTITY_BOUNDARY")
    if operation not in {"ENTITY_SELECTION", "BOOLEAN_EQUAL"} and norm(text) and norm(text) == norm(question):
        reasons.append("TARGET_COPIED_FROM_QUESTION_ANCHOR")
    return {"valid": not reasons, "reasons": reasons, "surface": text}


def _type_surface(target: str, expected: str) -> dict:
    text = str(target or "").strip(); key = norm(text); reasons = []; status = "RESOLVED"
    if expected == "BOOLEAN":
        valid = key in {"yes", "no", "true", "false"}
        return {"valid": valid, "status": "RESOLVED" if valid else "INVALID", "reasons": [] if valid else ["BOOLEAN_NOT_YES_NO"]}
    if expected == "DATE":
        value = normalize_value(text, "DATE"); valid = value["status"] == "RESOLVED"
        return {"valid": valid, "status": value["status"], "reasons": [] if valid else ["DATE_NOT_RESOLVED"], "typed": value}
    if expected == "NUMBER":
        value = normalize_value(text, "NUMBER"); valid = value["status"] == "RESOLVED"
        return {"valid": valid, "status": value["status"], "reasons": [] if valid else ["NUMBER_NOT_RESOLVED"], "typed": value}
    if expected in {"COUNTRY", "NATIONALITY"}:
        value = normalize_value(text, "COUNTRY")
        if re.search(r"\b(?:born|director|actor|singer|writer|was|is|known for|citizen of)\b", text, re.I):
            return {"valid": False, "status": "INVALID", "reasons": ["BIOGRAPHICAL_PHRASE_NOT_NATIONALITY"], "typed": value}
        valid = value["status"] == "RESOLVED"
        return {"valid": valid, "status": value["status"], "reasons": [] if valid else ["COUNTRY_OR_NATIONALITY_NOT_RESOLVED"], "typed": value}
    if expected == "PERSON":
        if key in SYNTHETIC_LOCATIONS or re.search(r"\b(?:city|county|province|river|mount|lake|bay|valley|university|council|institute|award|prize|medal)\b", text, re.I):
            reasons.append("NON_PERSON_SURFACE")
        if normalize_value(text, "DATE")["status"] == "RESOLVED": reasons.append("DATE_IN_PERSON_SLOT")
    elif expected == "LOCATION":
        if key in SYNTHETIC_PERSONS or re.search(r"^(?:mr|mrs|ms|dr|sir|dame)\.?\s", text, re.I): reasons.append("PERSON_SURFACE_IN_LOCATION_SLOT")
        if normalize_value(text, "DATE")["status"] == "RESOLVED": reasons.append("DATE_IN_LOCATION_SLOT")
    elif expected == "ORGANIZATION":
        if key in SYNTHETIC_PERSONS or normalize_value(text, "DATE")["status"] == "RESOLVED": reasons.append("NON_ORGANIZATION_SURFACE")
        elif len(text.split()) > 1 and not re.search(r"\b(?:company|corporation|corp|inc|ltd|university|college|school|institute|society|council|group|studio|records?|organization|organisation|agency|foundation|association|club|team|bank|museum|press)\b", text, re.I):
            status = "UNCERTAIN"; reasons.append("ORGANIZATION_BOUNDARY_UNCERTAIN")
    elif expected == "AWARD":
        if key in SYNTHETIC_PERSONS or normalize_value(text, "DATE")["status"] == "RESOLVED": reasons.append("NON_AWARD_SURFACE")
        elif not re.search(r"\b(?:award|prize|medal|order|oscar|emmy|grammy|palme|lion|globe|honou?r|fellowship|trophy)\b", text, re.I):
            status = "UNCERTAIN"; reasons.append("AWARD_BOUNDARY_UNCERTAIN")
    elif expected == "CAUSE_OF_DEATH":
        if key in SYNTHETIC_PERSONS or normalize_value(text, "DATE")["status"] == "RESOLVED": reasons.append("NON_CAUSE_SURFACE")
        elif not re.search(r"\b(?:cancer|disease|illness|failure|attack|stroke|accident|injur|murder|assassin|suicide|infection|pneumonia|tuberculosis|complication|natural causes|execution|overdose|drown|fire|war|wound)\b", text, re.I):
            status = "UNCERTAIN"; reasons.append("CAUSE_BOUNDARY_UNCERTAIN")
    elif expected == "WORK":
        if key in SYNTHETIC_PERSONS or normalize_value(text, "DATE")["status"] == "RESOLVED": reasons.append("NON_WORK_SURFACE")
    if reasons and status == "RESOLVED": status = "INVALID"
    return {"valid": not reasons, "status": status, "reasons": reasons}


def evaluate_target_semantics(question: str, schema: dict, target: str) -> dict:
    independent = infer_question_semantics(question)
    operation = (schema.get("operation") or {}).get("kind", "")
    declared_type = (schema.get("answer_slot") or {}).get("type") or schema.get("expected_answer_type", "")
    operation_valid = operation == independent["operation"]
    answer_slot_valid = declared_type == independent["answer_type"]
    surface = surface_validity(question, target, independent["operation"])
    typed = _type_surface(target, independent["answer_type"])
    candidate_valid = True; candidate_reasons = []
    if independent["operation"] == "ENTITY_SELECTION":
        choices = [x.get("surface", "") if isinstance(x, dict) else str(x) for x in schema.get("anchors", [])]
        candidate_valid = bool(target and any(norm(target) == norm(choice) for choice in choices))
        if not candidate_valid: candidate_reasons.append("SELECTION_TARGET_NOT_EXACT_QUERY_CANDIDATE")
        # Exact membership in the query's finite candidate set is the type
        # authority for selection.  Parenthetical years are disambiguators,
        # not date answers.
        if candidate_valid and surface["valid"]:
            typed = {"valid": True, "status": "RESOLVED", "reasons": [],
                     "basis": "EXACT_QUERY_CANDIDATE_MEMBERSHIP"}
    elif independent["operation"] == "BOOLEAN_EQUAL":
        candidate_valid = norm(target) in {"yes", "no", "true", "false"}
        if not candidate_valid: candidate_reasons.append("BOOLEAN_TARGET_OUTSIDE_DOMAIN")
    ready = operation_valid and answer_slot_valid and surface["valid"] and typed["valid"] and candidate_valid
    return {
        "valid": ready, "query_operation_valid": operation_valid,
        "answer_slot_valid": answer_slot_valid, "target_type_valid": typed["valid"],
        "target_surface_valid": surface["valid"], "output_candidate_valid": candidate_valid,
        "independent_semantics": independent, "declared_operation": operation,
        "declared_answer_type": declared_type, "target": target,
        "type_evaluation": typed, "surface_evaluation": surface,
        "reasons": ([] if operation_valid else ["QUERY_OPERATION_MISMATCH"])
                   + ([] if answer_slot_valid else ["ANSWER_SLOT_MISMATCH"])
                   + typed["reasons"] + surface["reasons"] + candidate_reasons,
        "runtime_gold_access": False, "version": VERSION,
    }


__all__ = ["VERSION", "evaluate_target_semantics", "infer_question_semantics", "surface_validity"]
