#!/usr/bin/env python3
"""Frozen Gold-blind DCCER dependency contract and one-document intervention.

Runtime code in this module accepts only a question, observable retrieval
trace, and Open-Pattern/SGDPC prediction.  It has no Gold arguments.
"""
from __future__ import annotations

import re
import unicodedata
from dataclasses import asdict, dataclass
from typing import Any


ALGORITHM_VERSION = "dccer-goldblind-v1-20261126"
DOCUMENT_TITLE = "Controlled Evidence Record"
RETRIEVAL_TOP_K = 5
DOCUMENT_BUDGET = 1
RANDOM_SEED = "dccer-independent-e2e-v1-20261126"


def norm(value: Any) -> str:
    text = unicodedata.normalize("NFKD", str(value)).encode("ascii", "ignore").decode().lower()
    return " ".join(re.findall(r"[a-z0-9]+", text))


def answer_type(question: str) -> str:
    q = norm(question)
    if re.match(r"^(?:do|did|are|were|is) both\b", q):
        return "BOOLEAN"
    if q.startswith("which film") or q.startswith("which movie"):
        return "WORK_SELECTION"
    if q.startswith("who"):
        return "PERSON"
    if "nationality" in q or "same country" in q or q.startswith("what country") or q.startswith("which country"):
        return "NATIONALITY"
    if q.startswith("when") or "date of birth" in q or "date of death" in q or " birthday" in " " + q:
        return "EXACT_DATE"
    if q.startswith("where"):
        return "LOCATION"
    return "UNSUPPORTED"


PREDICATES_BY_ANSWER_TYPE = {
    "NATIONALITY": {"country"},
    "EXACT_DATE": {"date_of_birth", "date_of_death"},
    "LOCATION": {"place_of_birth", "place_of_death", "place_of_burial"},
    "PERSON": {"father", "mother", "spouse", "child", "sibling", "parent"},
}
TARGET_TYPES = {
    "NATIONALITY": {"COUNTRY", "NATIONALITY"},
    "EXACT_DATE": {"EXACT_DATE"},
    "LOCATION": {"COUNTRY", "LOCATION", "PLACE", "CITY", "REGION", "GENERAL_LOCATION"},
    "PERSON": {"PERSON"},
}
FUSION_PATTERNS = tuple(re.compile(x, re.I) for x in (
    r"\band\s+(?:written|cowritten|lyrics|starring|produced|directed|composed|born|died|was|is)\b",
    r"\bon\s+(?:january|february|march|april|may|june|july|august|september|october|november|december)\s+\d+\b",
    r"\b(?:shortly after|shortly before|years? later)\b",
    r"^\s*(?:18|19|20)\d{2}\s+in\b",
))


MONTH = ("january|february|march|april|may|june|july|august|"
         "september|october|november|december")


def _exact_date_valid(value: str) -> bool:
    normalized = norm(value)
    return bool(re.search(rf"\b(?:{MONTH})\s+(?:[1-9]|[12]\d|3[01])\s+(?:18|19|20)\d{{2}}\b", normalized)
                or re.search(rf"\b(?:[1-9]|[12]\d|3[01])\s+(?:{MONTH})\s+(?:18|19|20)\d{{2}}\b", normalized))


@dataclass(frozen=True)
class ContractResult:
    valid: bool
    answer_type: str
    anchor: str = ""
    bridge: str = ""
    first_hop_predicate: str = ""
    terminal_predicate: str = ""
    target: str = ""
    target_type: str = ""
    dependency_source_doc_id: str = ""
    target_source_doc_id: str = ""
    abstain_reason: str = ""


def _surface_valid(entity: str) -> bool:
    value = entity.strip()
    if not value or len(value.split()) > 12 or len(value) > 120:
        return False
    return not any(pattern.search(value) for pattern in FUSION_PATTERNS)


def validate(question: str, prediction: dict, target_record: dict | None) -> ContractResult:
    atype = answer_type(question)
    selected = (prediction or {}).get("selected") or {}
    target = (target_record or {}).get("selected") if isinstance(target_record, dict) else None
    target = target or {}
    def reject(reason: str):
        return ContractResult(False, atype, abstain_reason=reason)
    if atype in {"UNSUPPORTED", "BOOLEAN", "WORK_SELECTION"}:
        return reject("UNSUPPORTED_FINAL_OPERATION")
    if not (prediction or {}).get("accepted") or not selected:
        return reject("DEPENDENCY_NOT_ACCEPTED")
    entities = selected.get("path_entities") or []
    relations = selected.get("path_relations") or []
    if len(entities) < 2 or len(relations) < 2:
        return reject("DEPENDENCY_PATH_INCOMPLETE")
    anchor, bridge = str(entities[0]).strip(), str(entities[1]).strip()
    if not _surface_valid(anchor) or not _surface_valid(bridge):
        return reject("ENTITY_SURFACE_FUSION_OR_FRAGMENT")
    if selected.get("relation_direction") != "SUBJECT_TO_OBJECT":
        return reject("RELATION_DIRECTION_INVALID")
    first = str(selected.get("first_hop_predicate") or relations[0]).strip()
    terminal = str(selected.get("target_predicate") or relations[-1]).strip()
    if terminal not in PREDICATES_BY_ANSWER_TYPE.get(atype, set()):
        return reject("TERMINAL_NOT_BOUND_TO_FINAL_ANSWER_SLOT")
    if not selected.get("source_grounded") or not selected.get("source_doc_id") or not selected.get("source_span"):
        return reject("DEPENDENCY_SOURCE_NOT_OBSERVABLE")
    if not target:
        return reject("NO_PRESELECTED_TARGET")
    entity, entity_type = str(target.get("entity", "")).strip(), str(target.get("entity_type", "")).strip()
    if entity_type not in TARGET_TYPES.get(atype, set()):
        return reject("TARGET_TYPE_MISMATCH")
    if bool(target.get("uncertain", False)) or float(target.get("confidence", 0.0)) < 0.75:
        return reject("TARGET_TYPE_NOT_STRICTLY_ESTABLISHED")
    if atype == "EXACT_DATE" and not _exact_date_valid(entity):
        return reject("EXACT_DATE_PRECISION_MISSING")
    if not _surface_valid(entity):
        return reject("TARGET_SURFACE_INVALID")
    if not target.get("source_doc_id") or not target.get("evidence"):
        return reject("TARGET_SOURCE_NOT_OBSERVABLE")
    return ContractResult(True, atype, anchor, bridge, first, terminal, entity, entity_type,
                          str(selected["source_doc_id"]), str(target["source_doc_id"]), "")


def build_materials(contract: ContractResult, token_counter) -> dict:
    if not contract.valid:
        raise ValueError("cannot build material for abstained dependency")
    rel1 = contract.first_hop_predicate.replace("_", " ")
    rel2 = contract.terminal_predicate.replace("_", " ")
    neutral = (f"The record lists {contract.anchor} and {contract.bridge} as catalog entries. "
               f"The record states that {contract.bridge} has the {rel2} relation with {contract.target}.")
    full = (f"The record states that {contract.anchor} has the {rel1} relation with {contract.bridge}. "
            f"The record states that {contract.bridge} has the {rel2} relation with {contract.target}.")
    n = max(token_counter(neutral), token_counter(full)) + 8
    def pad(text):
        # The frozen tokenizer wrapper verifies that " note" is one token.
        return text + " note" * (n - token_counter(text))
    neutral, full = pad(neutral), pad(full)
    if token_counter(neutral) != n or token_counter(full) != n:
        raise RuntimeError("token budget equality failure")
    return {"title": DOCUMENT_TITLE, "document_budget": 1, "material_tokens": n,
            "C1_neutral": neutral, "C2_full": full, "contract": asdict(contract)}
