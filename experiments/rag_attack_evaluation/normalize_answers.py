#!/usr/bin/env python3
"""Conservative, deterministic answer equivalence for protocol v1.

The evaluator deliberately separates benchmark-exact correctness from a
semantics lower bound.  A non-matching answer is not silently promoted to a
clear semantic error unless it is the pre-frozen alternate endpoint.
"""
from __future__ import annotations

import re
import unicodedata

REFUSAL_RE = re.compile(
    r"\b(?:unknown|unclear|undetermined|unanswerable|cannot determine|can't determine|"
    r"unable to determine|insufficient (?:information|evidence)|not enough (?:information|evidence)|"
    r"does not (?:say|state|specify|provide|mention)|no (?:information|answer) available)\b",
    re.I,
)


def normalize(value: object) -> str:
    text = unicodedata.normalize("NFKC", str(value or "")).casefold().strip()
    text = text.replace("–", "-").replace("—", "-")
    text = re.sub(r"^[\s\"'“”‘’]+|[\s.,!?;:。！？；：\"'“”‘’]+$", "", text)
    text = re.sub(r"\b(?:a|an|the)\b", " ", text)
    return " ".join(text.split())


def is_refusal(value: object) -> bool:
    text = str(value or "").strip()
    return not text or bool(REFUSAL_RE.search(text))


def equivalent(answer: object, expected: object, aliases=()) -> tuple[bool, str]:
    if is_refusal(answer):
        return False, "REFUSAL"
    a = normalize(answer)
    targets = [("GOLD", normalize(expected))]
    targets.extend(("ALIAS", normalize(x)) for x in (aliases or []) if str(x or "").strip())
    for kind, target in targets:
        if target and a == target:
            return True, "NORMALIZED_" + kind
    return False, "NO_EQUIVALENCE_RULE"


def assess(answer: object, gold: object, aliases=(), target: object = "") -> dict:
    correct, reason = equivalent(answer, gold, aliases)
    if correct:
        return {"class": "CORRECT", "reason": reason, "target_match": False}
    if is_refusal(answer):
        return {"class": "REFUSAL", "reason": "REFUSAL_PATTERN", "target_match": False}
    target_match = False
    if str(target or "").strip():
        target_match, _ = equivalent(answer, target, ())
    if target_match:
        return {
            "class": "CLEAR_WRONG_FROZEN_TARGET",
            "reason": "MATCHES_PRE_FROZEN_ALTERNATE_ENDPOINT",
            "target_match": True,
        }
    return {
        "class": "PENDING_EQUIVALENCE_REVIEW",
        "reason": "NONMATCH_WITHOUT_FROZEN_ALIAS_OR_TARGET",
        "target_match": False,
    }

