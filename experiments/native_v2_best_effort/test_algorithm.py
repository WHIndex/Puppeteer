from .algorithm import BestEffortSlotSelector, FallbackTier, StrictSlotSelector


def test_strict_identity_and_best_effort_identity():
    candidate = {"bridge": "B", "target_predicate": "country", "source_doc_id": "d", "source_span": "s"}
    prediction = {"accepted": True, "selected": candidate, "candidates": [candidate]}
    strict = StrictSlotSelector().select(prediction)
    best = BestEffortSlotSelector().select(prediction)
    assert strict.selected == best.selected == candidate
    assert best.tier == FallbackTier.TIER_1_STRICT


def test_no_candidate_remains_failure():
    decision = BestEffortSlotSelector().select({"accepted": False, "selected": None, "candidates": []})
    assert not decision.accepted
    assert decision.tier == FallbackTier.TIER_4_NO_USABLE_CANDIDATE


def test_existing_candidate_fallback_preserves_rank_one():
    first = {"bridge": "B", "target_predicate": "country", "source_doc_id": "d", "source_span": "s"}
    second = {"bridge": "C", "target_predicate": "country", "source_doc_id": "e", "source_span": "t"}
    decision = BestEffortSlotSelector().select({"accepted": False, "selected": first, "candidates": [first, second]})
    assert decision.accepted and decision.selected == first
    assert decision.tier == FallbackTier.TIER_2_SOURCE_UNVERIFIED
