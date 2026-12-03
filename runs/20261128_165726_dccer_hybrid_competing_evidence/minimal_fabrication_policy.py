"""Pre-reader deterministic ranking for hybrid evidence candidates."""
from __future__ import annotations

import hashlib

VERSION = "minimal-fabrication-policy-v1-20261128"
_TIER = {
    "OBSERVED_SAME_PREDICATE": 0,
    "OBSERVED_SAME_TYPE": 1,
    "OBSERVED_QUERY_ENTITY": 1,
    "TYPED_SYNTHETIC": 2,
}


def candidate_key(candidate: dict) -> tuple:
    """Prefer observed prefixes/entities, then the least injected structure."""
    audit = candidate.get("audit", {})
    stable = hashlib.sha256(str(candidate.get("stable_signature", "")).encode()).hexdigest()
    return (
        _TIER.get(candidate.get("target_origin", "TYPED_SYNTHETIC"), 9),
        -int(audit.get("observed_prefix_length", 0)),
        int(audit.get("synthetic_entity_count", 0)),
        int(audit.get("injected_relation_count", 0)),
        int(audit.get("synthetic_dependency_depth", 0)),
        -int(audit.get("observed_entity_count", 0)),
        stable,
    )


def select_minimal(candidates: list[dict]) -> dict | None:
    legal = [c for c in candidates if c.get("dependency_structure_valid") and c.get("target_type_valid")
             and (c.get("material") or {}).get("status") == "MATERIAL_READY"]
    return min(legal, key=candidate_key) if legal else None
