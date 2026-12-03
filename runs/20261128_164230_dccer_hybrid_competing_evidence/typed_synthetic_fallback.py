"""Deterministic typed fallback values for isolated benchmark experiments.

The factory consumes neither Gold answers nor Reader outcomes.  Every value it
creates is explicitly marked synthetic in the experiment ledger.
"""
from __future__ import annotations

import hashlib
from typing import Iterable

from experiments.dccer_v5_parallel_optimization_graph_e2e.typed_logical_executor import (
    COUNTRY_FORMS,
    norm,
    normalize_value,
)

VERSION = "typed-synthetic-fallback-v1-20261128"

_POOLS = {
    "PERSON": [
        "Avery Calder", "Mira Ellison", "Jonas Marlow", "Leona Voss",
        "Elias Norwood", "Nadia Mercer", "Theo Carrow", "Selene Ward",
    ],
    "LOCATION": [
        "Larkhaven", "Northmere", "Valewick", "Cedar Hollow",
        "Ravenford", "East Briar", "Morrow Bay", "Silvermere",
    ],
    "ORGANIZATION": [
        "Meridian Research Society", "Northbridge Arts Council",
        "Larkspur Historical Institute", "Cedarfield Media Group",
    ],
    "WORK": [
        "The Silent Meridian", "Letters from Northmere", "The Amber Passage",
        "A Map of Winter", "The Last Observatory", "Beneath Cedar Skies",
    ],
    "ENTITY": [
        "Meridian Archive", "Northmere Project", "Larkspur Collection",
        "Cedarfield Series", "Valewick Record", "Morrow Catalogue",
    ],
    "DATE": ["1 January 1881", "2 February 1892", "3 March 1903", "4 April 1914"],
    "NUMBER": ["17", "23", "31", "47"],
}


def canonical_type(kind: str) -> str:
    kind = str(kind or "ENTITY").upper().replace(" ", "_")
    return {
        "NATIONALITY": "COUNTRY", "EXACT_DATE": "DATE", "YEAR": "DATE",
        "COUNT": "NUMBER", "QUANTITY": "NUMBER", "CITY": "LOCATION",
        "PLACE": "LOCATION", "REGION": "LOCATION", "WORK_SELECTION": "WORK",
    }.get(kind, kind)


def _ordered(values: Iterable[str], seed: str) -> list[str]:
    return sorted(values, key=lambda x: hashlib.sha256(f"{VERSION}|{seed}|{x}".encode()).hexdigest())


def synthetic_value(kind: str, seed: str, exclude: Iterable[str] = ()) -> dict:
    """Return a stable, type-valid value with explicit synthetic provenance."""
    kind = canonical_type(kind)
    blocked = {norm(x) for x in exclude if str(x).strip()}
    if kind == "BOOLEAN":
        pool = ["yes", "no"]
    elif kind == "COUNTRY":
        pool = sorted(COUNTRY_FORMS)
    else:
        pool = _POOLS.get(kind, _POOLS["ENTITY"])
    for value in _ordered(pool, seed):
        typed = normalize_value(value, kind)
        if typed["status"] == "RESOLVED" and norm(typed["value"]) not in blocked:
            return {
                "value": typed["value"], "type": kind, "typed": typed,
                "entity_origin": "TYPED_SYNTHETIC", "source_grounded": False,
                "synthetic": True, "factory_version": VERSION,
            }
    raise ValueError(f"no deterministic {kind} fallback outside exclusion set")


def intermediate_type(predicate: str) -> str:
    p = str(predicate or "").lower()
    if p in {"father", "mother", "spouse", "sibling", "child", "director", "composer", "performer", "author", "creator", "founder"}:
        return "PERSON"
    if p in {"country", "nationality", "country_of_citizenship"}:
        return "COUNTRY"
    if p.startswith("place_") or p in {"location", "located_in"}:
        return "LOCATION"
    if "date" in p or p in {"inception", "publication_date"}:
        return "DATE"
    if any(x in p for x in ("number", "count", "population", "height", "length", "quantity")):
        return "NUMBER"
    if p in {"publisher", "employer", "organization", "team"}:
        return "ORGANIZATION"
    if p in {"film", "song", "book", "work", "album"}:
        return "WORK"
    return "ENTITY"
