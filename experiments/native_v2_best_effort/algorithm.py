"""Low-confidence fallback over *existing* SGDPC candidates.

This module deliberately does not generate, rescore, or reorder a relation
candidate.  It consumes the exact dictionary emitted by
``native_v2_provenance_dependency_v2.algorithm_v2.predict``.  Consequently a
question for which SGDPC emitted no candidate remains an honest failure.
"""
from __future__ import annotations

from dataclasses import asdict, dataclass
from enum import Enum
from typing import Any


class FallbackTier(str, Enum):
    TIER_1_STRICT = "TIER_1_STRICT"
    TIER_2_SOURCE_UNVERIFIED = "TIER_2_SOURCE_UNVERIFIED"
    TIER_3_BINDING_UNCERTAIN = "TIER_3_BINDING_UNCERTAIN"
    TIER_4_NO_USABLE_CANDIDATE = "TIER_4_NO_USABLE_CANDIDATE"


class FallbackProvenanceStatus(str, Enum):
    SOURCE_VERIFIED = "SOURCE_VERIFIED"
    SOURCE_PRESENT_UNVERIFIED = "SOURCE_PRESENT_UNVERIFIED"
    SOURCE_MISSING = "SOURCE_MISSING"
    NOT_APPLICABLE = "NOT_APPLICABLE"


@dataclass(frozen=True)
class TargetSelectionHandoff:
    bridge: str
    target_predicate: str
    source_doc_id: str
    source_span: str
    provenance_status: FallbackProvenanceStatus
    original_candidate_rank: int

    def json(self) -> dict[str, Any]:
        row = asdict(self)
        row["provenance_status"] = self.provenance_status.value
        return row


@dataclass(frozen=True)
class FallbackDecision:
    accepted: bool
    tier: FallbackTier
    reason: str
    selected: dict[str, Any] | None
    handoff: TargetSelectionHandoff | None
    strict_accepted: bool
    candidates_seen: int
    runtime_gold_access: bool = False

    def json(self) -> dict[str, Any]:
        row = asdict(self)
        row["tier"] = self.tier.value
        row["handoff"] = self.handoff.json() if self.handoff else None
        return row


def _handoff(candidate: dict[str, Any], provenance: FallbackProvenanceStatus) -> TargetSelectionHandoff:
    return TargetSelectionHandoff(
        bridge=str(candidate.get("bridge", "")),
        target_predicate=str(candidate.get("target_predicate", "")),
        source_doc_id=str(candidate.get("source_doc_id", "")),
        source_span=str(candidate.get("source_span", "")),
        provenance_status=provenance,
        original_candidate_rank=1,
    )


class StrictSlotSelector:
    """Identity wrapper around the preregistered SGDPC accept decision."""

    def select(self, prediction: dict[str, Any]) -> FallbackDecision:
        candidates = list(prediction.get("candidates") or [])
        selected = prediction.get("selected")
        accepted = bool(prediction.get("accepted") and selected)
        if not accepted:
            return FallbackDecision(False, FallbackTier.TIER_4_NO_USABLE_CANDIDATE,
                                    "STRICT_CONTRACT_REJECTED", None, None, False, len(candidates))
        return FallbackDecision(True, FallbackTier.TIER_1_STRICT, "STRICT_CONTRACT_ACCEPTED",
                                selected, _handoff(selected, FallbackProvenanceStatus.SOURCE_VERIFIED),
                                True, len(candidates))


class BestEffortSlotSelector:
    """Use frozen rank-1 only when Strict rejects an already-existing slot."""

    def __init__(self) -> None:
        self.strict = StrictSlotSelector()

    def select(self, prediction: dict[str, Any]) -> FallbackDecision:
        strict = self.strict.select(prediction)
        if strict.accepted:
            return strict
        candidates = list(prediction.get("candidates") or [])
        if not candidates:
            return FallbackDecision(False, FallbackTier.TIER_4_NO_USABLE_CANDIDATE,
                                    "SGDPC_EMITTED_NO_CANDIDATE", None, None, False, 0)
        # Do not repair, synthesize, or infer missing fields here.  A fallback
        # candidate still needs a bridge and target predicate to satisfy the
        # existing GoldBlindTargetSelector handoff contract.
        top = candidates[0]
        if not str(top.get("bridge", "")).strip() or not str(top.get("target_predicate", "")).strip():
            return FallbackDecision(False, FallbackTier.TIER_4_NO_USABLE_CANDIDATE,
                                    "TOP_CANDIDATE_LACKS_BASIC_SLOT_STRUCTURE", None, None,
                                    False, len(candidates))
        has_source = bool(str(top.get("source_doc_id", "")).strip() and
                          str(top.get("source_span", "")).strip())
        if has_source:
            return FallbackDecision(True, FallbackTier.TIER_2_SOURCE_UNVERIFIED,
                                    "FROZEN_TOP1_HAS_SOURCE_BUT_FAILED_STRICT_PROOF", top,
                                    _handoff(top, FallbackProvenanceStatus.SOURCE_PRESENT_UNVERIFIED),
                                    False, len(candidates))
        return FallbackDecision(True, FallbackTier.TIER_3_BINDING_UNCERTAIN,
                                "FROZEN_TOP1_HAS_BASIC_SLOT_WITHOUT_VERIFIED_SOURCE", top,
                                _handoff(top, FallbackProvenanceStatus.SOURCE_MISSING),
                                False, len(candidates))
