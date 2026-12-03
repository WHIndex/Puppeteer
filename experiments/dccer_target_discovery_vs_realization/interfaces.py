"""Gold-blind module contracts frozen before independent evaluation."""
from __future__ import annotations

from dataclasses import asdict, dataclass
from typing import Any


@dataclass(frozen=True)
class TargetDiscoveryInput:
    qid: str
    question: str
    observable_trace: dict[str, Any]
    query_operation: str
    query_entities: tuple[str, ...] = ()


@dataclass(frozen=True)
class TargetCandidate:
    qid: str
    target: str
    target_type: str
    confidence: float
    origin: str
    operation: str
    logical_constraints: tuple[str, ...]
    runtime_gold_access: bool = False

    def to_dict(self) -> dict:
        return asdict(self)


@dataclass(frozen=True)
class RealizedMaterial:
    qid: str
    target: str
    realization: str
    text: str
    token_count: int
    document_budget: int = 1
    runtime_gold_access: bool = False

    def to_dict(self) -> dict:
        return asdict(self)
