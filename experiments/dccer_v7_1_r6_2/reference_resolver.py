from __future__ import annotations

import re

from experiments.dccer_v7_1.reference_resolver import SpanGroundedReferenceResolver, norm
from experiments.dccer_v7_1_r6_1.reference_resolver import CorrectedUnicodeSpanReferenceResolver
from . import VERSION


class FamilySpanReferenceResolver(CorrectedUnicodeSpanReferenceResolver):
    """Strict lead-definition recovery for explicit family relations."""

    def _entity_after(self, document, trigger, predicate):
        safe = super()._entity_after(document, trigger, predicate)
        if safe or predicate not in {"father", "mother", "spouse"}:
            return safe
        # A unique subject document can start with a longer legal name than
        # its title.  Accept only the first explicit family trigger in its lead
        # sentence and only a unique visible-title object.
        if trigger.start() > 520:
            return []
        earlier_patterns = {
            "father": r"\b(?:father(?:\s+was|\s+is|:)|(?:son|daughter|child)\s+of)\s+",
            "mother": r"\bmother(?:\s+was|\s+is|:)\s+",
            "spouse": r"\b(?:(?:widow|widower|wife|husband)\s+of|married\s+to|marriage\s+to|(?:his|her)\s+(?:current\s+)?(?:husband|wife|spouse)(?:\s+was|\s+is|:))\s+",
        }
        if list(re.finditer(earlier_patterns[predicate], document.text[:trigger.start()], re.I)):
            return []
        output = []
        for candidate in SpanGroundedReferenceResolver._entity_after(self, document, trigger, predicate):
            if norm(candidate.value) == norm(document.title):
                continue
            candidate.relation_validation += "_FIRST_LEAD_FAMILY_TRIGGER_IDENTITY_SAFE_R62"
            output.append(candidate)
        return output

    def _entity_relation(self, document, predicate):
        output = super()._entity_relation(document, predicate)
        if predicate != "spouse":
            return output
        patterns = [
            r"\b(?:wife|husband)\s+of\s+",
            r"\b(?:was\s+)?married\s+to\s+",
            r"\b(?:by\s+)?marriage\s+to\s+",
        ]
        for pattern in patterns:
            for trigger in re.finditer(pattern, document.text, re.I):
                output.extend(self._entity_after(document, trigger, predicate))
        unique = {}
        for candidate in output:
            unique.setdefault(norm(candidate.value), candidate)
        return list(unique.values())

    def execute(self, ir):
        result = super().execute(ir)
        result["resolver_version"] = VERSION
        return result
