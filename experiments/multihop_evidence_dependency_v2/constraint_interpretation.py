#!/usr/bin/env python3
"""Evidence-only constraint detection; unsupported operators force abstention."""
from __future__ import annotations
import re

PATTERNS = {
    "COMPARISON": r"\b(?:more|less|greater|older|younger|higher|lower|same|both|than)\b|\bwhich\b.*\bor\b",
    "COUNTING": r"\bhow many\b|\bnumber of\b",
    "TEMPORAL": r"\b(?:before|after|during|earlier|later|first|last|oldest|latest)\b",
    "NUMERIC": r"\b(?:population|percentage|percent|distance|length|height|area)\b",
    "RANKING": r"\b(?:most|least|highest|lowest|tallest|longest|rank)\b",
    "BOOLEAN": r"^(?:is|are|was|were|did|does|do|has|have|had)\b",
    "MULTI_VALUED": r"\b(?:which two|what are|who are|list|all of)\b",
}


def interpret(question: str) -> list[dict]:
    result = []
    for name, pattern in PATTERNS.items():
        if re.search(pattern, question, re.I):
            result.append({"operator": "Constraint", "constraint_type": name, "surface": question,
                           "status": "REPRESENTED_UNSUPPORTED_EXECUTION",
                           "confidence": "DETERMINISTIC_LEXICAL"})
    return result
