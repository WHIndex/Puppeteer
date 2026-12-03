from __future__ import annotations

import re
from datetime import datetime
from typing import Any, Iterable, Mapping

from experiments.dccer_cross_dataset_generalization.unified_query_ir import UnifiedQueryIR
from experiments.dccer_v6_2.evidence import (
    ObservableEvidenceResolver as V62Resolver,
    Resolution,
    norm,
)

VERSION = "dccer-v6.2.1-canonical-step-resolver-v1-20261130"
PERSON_PREDICATES = {
    "director", "composer", "performer", "author", "presenter", "producer",
    "father", "mother", "spouse", "sibling", "stepchild", "uncle",
    "father_in_law", "mother_in_law", "child", "office_holder", "president",
}


def temporal_key(value: str) -> tuple[int, int, int, str] | None:
    text = value.strip().replace(",", "")
    for fmt, precision in (("%d %B %Y", "DAY"), ("%B %d %Y", "DAY"), ("%Y", "YEAR")):
        try:
            parsed = datetime.strptime(text, fmt)
            return parsed.year, parsed.month, parsed.day, precision
        except ValueError:
            pass
    match = re.search(r"(?<!\d)(1[0-9]{3}|20[0-9]{2})(?!\d)", text)
    return (int(match.group(1)), 1, 1, "YEAR") if match else None


class ObservableEvidenceResolver(V62Resolver):
    """V6.2 resolver plus canonical entity binding and strict chain status."""

    def __init__(self, documents: Iterable[Mapping[str, str]]):
        super().__init__(documents)
        self._titles = [doc["title"] for doc in self.docs if doc["title"]]

    def _canonical_titles(self, value: str) -> list[str]:
        wanted = norm(value)
        if not wanted:
            return []
        candidates = []
        for title in self._titles:
            current = norm(title)
            if current == wanted:
                candidates.append(title); continue
            # Recover a name swallowed with a following clause, or a name cut
            # after an initial (Harry A -> Harry A. Pollard).  Require at least
            # two tokens to avoid unsafe single-token prefix binding.
            if len(wanted.split()) >= 2 and (wanted.startswith(current + " ") or current.startswith(wanted + " ")):
                candidates.append(title)
        unique = {norm(title): title for title in candidates}
        return sorted(unique.values(), key=lambda title: (-len(norm(title)), title))

    def _canonicalize_person(self, result: Resolution) -> Resolution:
        raw_values = ([result.value] if result.value else []) + list(result.alternatives)
        candidates: dict[str, str] = {}
        for raw in raw_values:
            if not raw or re.search(r"['’]s\s+(?:son|daughter|wife|husband|child)\b", raw, re.I):
                continue
            for title in self._canonical_titles(raw):
                candidates[norm(title)] = title
        if len(candidates) == 1:
            title = next(iter(candidates.values()))
            span = result.evidence_span
            # Keep the auditable sentence fragment but make the accepted
            # entity boundary explicit in the resolution value.
            return Resolution(title, result.source_title, span, max(result.confidence, .93), "FOUND_CANONICAL_TITLE")
        if len(candidates) > 1:
            return Resolution(None, result.source_title, result.evidence_span, 0.0,
                              "AMBIGUOUS_ENTITY_BINDING", sorted(candidates.values()))
        return Resolution(None, result.source_title, result.evidence_span, 0.0,
                          "ENTITY_NOT_CANONICALLY_BOUND", [x for x in raw_values if x])

    def resolve(self, subject: str, predicate: str) -> Resolution:
        result = super().resolve(subject, predicate)
        if predicate in PERSON_PREDICATES:
            return self._canonicalize_person(result)
        return result

    def execute(self, ir: UnifiedQueryIR) -> dict[str, Any]:
        result = super().execute(ir)
        # V6.2 reduced dates to years.  That made two different dates in the
        # same year look tied and incorrectly surfaced as Projection failure.
        if (not result["unresolved_atoms"] and ir.comparisons and result.get("outcome") is None):
            comp = ir.comparisons[0]
            values = [result["bindings"].get(item, "") for item in comp.inputs]
            if comp.operator in {"ARGMIN", "ARGMAX"} and len(values) == 2:
                parsed = [temporal_key(value) for value in values]
                if all(parsed):
                    comparable = [item[:3] for item in parsed]
                    # Year-only evidence cannot break a same-year tie.
                    if comparable[0] != comparable[1]:
                        winner = 0 if (comparable[0] < comparable[1]) == (comp.operator == "ARGMIN") else 1
                        result["outcome"] = ir.anchors[winner].surface
                        result["status"] = "REFERENCE_CONFIRMED"
                        result["comparison_precision"] = [item[3] for item in parsed]
        atoms = {atom.id: atom for atom in ir.relation_atoms}
        for step in result.get("evidence", []):
            atom = atoms.get(step.get("atom_id"))
            step["subject_binding_status"] = "BOUND_FROM_ANCHOR_OR_PRIOR_STEP"
            step["object_binding_status"] = (
                "CANONICAL_CLEAN_TITLE" if atom and atom.predicate in PERSON_PREDICATES else "TYPED_LITERAL"
            )
            step["resolver_version"] = VERSION
        strict = bool(
            result.get("outcome") is not None
            and not result.get("unresolved_atoms")
            and len(result.get("evidence", [])) == len(ir.relation_atoms)
            and all(step.get("source_title") and step.get("evidence_span") for step in result.get("evidence", []))
        )
        result["strict_reference_confirmed"] = strict
        if result.get("outcome") is not None and not strict:
            result["candidate_outcome"] = result["outcome"]
            result["outcome"] = None
            result["status"] = "REFERENCE_CANDIDATE_UNVERIFIED"
        elif strict:
            result["status"] = "REFERENCE_CONFIRMED"
        result["resolver_version"] = VERSION
        result["gold_access"] = False
        return result
