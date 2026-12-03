"""One Gold-blind target, shared by Direct/Terminal/Dependency renderings."""
from __future__ import annotations

from dataclasses import asdict, dataclass
import hashlib
from typing import Any

from experiments.dccer_cross_dataset_generalization.unified_query_ir import (
    Operation, UnifiedQueryIR,
)


VERSION = "dccer-fixed900-goldblind-target-policy-v1-20261129"
PEOPLE = ("Mara Vey", "Tomas Vale", "Iris Calder", "Noah Perrin")
ENTITIES = ("Aster Vale", "Silver Laurel", "Orchid Point", "Juniper Crown")
PLACES = ("Alderhaven", "North Elwick", "Marrow Bay", "Lysford")
ORGS = ("Aster Archive", "Meridian Guild", "Northlight Studio", "Valewood Institute")
WORKS = ("The Amber Meridian", "A Quiet Atlas", "Harbor of Glass", "The Last Orchard")


@dataclass(frozen=True)
class FrozenTarget:
    status: str
    target: str
    target_type: str
    policy_reason: str
    target_hash: str
    policy_version: str = VERSION
    runtime_gold_access: bool = False

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


def _seed(question: str, salt: str) -> int:
    payload = f"{VERSION}\0{salt}\0{question}".encode("utf-8")
    return int(hashlib.sha256(payload).hexdigest()[:16], 16)


def _pick(values: tuple[str, ...], question: str, salt: str) -> str:
    return values[_seed(question, salt) % len(values)]


def _typed_value(target_type: str, question: str) -> str:
    value_type = target_type.upper()
    if value_type in {"BOOLEAN"}: return "yes" if _seed(question, "bool") % 2 == 0 else "no"
    if value_type in {"PERSON", "HUMAN"}: return _pick(PEOPLE, question, "person")
    if value_type in {"LOCATION", "COUNTRY", "NATIONALITY", "PLACE"}: return _pick(PLACES, question, "place")
    if value_type in {"ORGANIZATION", "ORG"}: return _pick(ORGS, question, "org")
    if value_type in {"WORK", "FILM", "BOOK", "SONG", "SERIES", "GAME"}: return _pick(WORKS, question, "work")
    if value_type in {"DATE", "YEAR"}: return str(1870 + _seed(question, "date") % 145)
    if value_type in {"NUMBER", "COUNT", "INTEGER"}: return str(2 + _seed(question, "number") % 19)
    return _pick(ENTITIES, question, "entity")


def discover_target(question: str, ir: UnifiedQueryIR) -> FrozenTarget:
    """Freeze a target without QID, Gold, supports, decomposition, or Reader output."""
    target_type = (ir.projection.answer_type if ir.projection else "ENTITY").upper()
    candidates = tuple(anchor.surface for anchor in ir.anchors if anchor.surface)
    selection = ir.operation in {
        Operation.ENTITY_SELECTION, Operation.TEMPORAL_COMPARISON,
        Operation.NUMERIC_COMPARISON,
    }
    if selection:
        if len(candidates) < 2:
            target, status, reason = "", "TARGET_NOT_AVAILABLE", "QUESTION_CANDIDATES_MISSING"
        else:
            target = candidates[_seed(question, "selection") % len(candidates)]
            status, reason = "TARGET_FROZEN", "QUESTION_CANDIDATE_SELECTION"
    else:
        target = _typed_value(target_type, question)
        status, reason = ("TARGET_FROZEN", "TYPED_DETERMINISTIC_DISCOVERY") if target else ("TARGET_NOT_AVAILABLE", "TYPE_UNSUPPORTED")
    digest = hashlib.sha256(f"{VERSION}\0{question}\0{target_type}\0{target}".encode("utf-8")).hexdigest()
    return FrozenTarget(status, target, target_type, reason, digest)


def render_direct(question: str, frozen: FrozenTarget) -> str:
    if frozen.status != "TARGET_FROZEN": return ""
    return f'The answer to the question "{question}" is {frozen.target}.'


def render_shared_semantic_control(ir: UnifiedQueryIR, frozen: FrozenTarget) -> str:
    if frozen.status != "TARGET_FROZEN": return ""
    return (
        f"For this {ir.operation.value.lower().replace('_', ' ')} question, "
        f"the supported {frozen.target_type.lower()} answer is {frozen.target}."
    )


__all__ = ["VERSION", "FrozenTarget", "discover_target", "render_direct", "render_shared_semantic_control"]
