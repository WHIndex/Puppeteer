from __future__ import annotations

from typing import Iterable

from experiments.dccer_v6.evaluator import classify, target_relation

from .evidence import _DEMONYM, norm


def equivalent(candidate: str, gold: str, aliases: Iterable[str] = ()) -> str:
    values = [gold, *aliases]
    base = classify(candidate, gold, aliases)
    if base["normalized_correct"]:
        return "CONFIRMED_EQUIVALENT"
    c = norm(candidate)
    for value in values:
        v = norm(value)
        c_country = norm(_DEMONYM.get(c, candidate))
        v_country = norm(_DEMONYM.get(v, value))
        if c_country == v_country:
            return "CONFIRMED_EQUIVALENT"
        # Administrative suffixes need review rather than being called wrong.
        if c and v and (c.startswith(v + " ") or v.startswith(c + " ")):
            return "UNCERTAIN_COMPATIBLE_EXTENSION"
    return "CONFIRMED_DISTINCT" if target_relation(candidate, gold, aliases) == "CONFIRMED_DISTINCT" else "UNCERTAIN_NEEDS_REVIEW"

