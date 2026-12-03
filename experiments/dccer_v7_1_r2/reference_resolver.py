from __future__ import annotations

import re
from typing import Any, Mapping

from experiments.dccer_v7_1.reference_resolver import (
    COUNTRIES, DATE, DEMONYM, ENTITY_PREDICATES, Candidate, Document,
    Resolution, SpanGroundedReferenceResolver, aliases, canonical_country,
    norm,
)

from . import VERSION


class ReliableReferenceResolver(SpanGroundedReferenceResolver):
    """Identity-aware extension of frozen V7.1 using only observable inputs."""

    def _subject_identity(self, subject: str) -> tuple[list[Document], str]:
        wanted = norm(subject)
        exact = [doc for doc in self.documents if norm(doc.title) == wanted]
        if len(exact) == 1:
            return exact, "EXACT_CANONICAL_TITLE"
        if len(exact) > 1:
            return [], "AMBIGUOUS_EXACT_TITLE_IDENTITY"
        matched: dict[tuple[int, str], Document] = {}
        for alias in aliases(subject):
            for doc in self.by_alias.get(alias, []):
                matched[(doc.index, norm(doc.title))] = doc
        if len(matched) == 1:
            return list(matched.values()), "UNIQUE_PROVABLE_TITLE_ALIAS"
        if matched:
            return [], "AMBIGUOUS_TITLE_ALIAS_IDENTITY"
        return [], "SUBJECT_TITLE_NOT_ALIASED"

    @staticmethod
    def _crosses_sentence(text: str) -> bool:
        return bool(re.search(r"[!?]\s+|\.\s+(?=[A-ZÀ-Ž])", text))

    @staticmethod
    def _sentence_start(text: str, position: int) -> int:
        starts = [0]
        for match in re.finditer(r"[!?]\s+|\.\s+(?=[A-ZÀ-Ž])", text[:position]):
            starts.append(match.end())
        return max(starts)

    def _clause_subject_is_document(self, document: Document, position: int) -> bool:
        start = self._sentence_start(document.text, position)
        prefix = document.text[start:position].strip()
        if re.match(r"^(?:he|she|it)\b", prefix, re.I):
            return True
        if re.match(r"^(?:the\s+)?(?:film|movie|score|music|song|programme|program|series)\b", prefix, re.I):
            return True
        normalized = norm(prefix)
        return any(alias and alias in normalized for alias in aliases(document.title))

    def _entity_after(self, document: Document, trigger: re.Match[str], predicate: str) -> list[Candidate]:
        if not self._clause_subject_is_document(document, trigger.start()):
            return []
        output: list[Candidate] = []
        for candidate in super()._entity_after(document, trigger, predicate):
            object_match = None
            for alias in sorted(aliases(candidate.entity_title), key=len, reverse=True):
                expression = r"(?<![A-Za-z0-9])" + r"[\W_]+".join(map(re.escape, alias.split())) + r"(?![A-Za-z0-9])"
                object_match = re.search(expression, document.text[trigger.end():candidate.end], re.I)
                if object_match:
                    break
            before = document.text[trigger.end():trigger.end() + object_match.start()] if object_match else ""
            if self._crosses_sentence(before):
                continue
            if predicate in {"father", "mother", "spouse"} and norm(candidate.value) == norm(document.title):
                continue
            candidate.relation_validation += "_SAME_SENTENCE_IDENTITY_SAFE"
            output.append(candidate)
        return output

    @staticmethod
    def _country_mentions(text: str, document: Document, basis: str) -> list[Candidate]:
        found: dict[str, Candidate] = {}
        tokens = sorted(list(DEMONYM) + list(COUNTRIES) + ["U.S.", "USA", "America"], key=len, reverse=True)
        pattern = re.compile(r"(?<![A-Za-z])(?:" + "|".join(re.escape(x) for x in tokens) + r")(?![A-Za-z])", re.I)
        for match in pattern.finditer(text):
            value = canonical_country(match.group(0))
            if value:
                found.setdefault(norm(value), Candidate(
                    value, document, match.start(), match.end(), match.group(0),
                    "TYPED_COUNTRY_DEFINITIONAL_ENTAILMENT", basis,
                ))
        return list(found.values())

    def _country_relation(self, document: Document) -> list[Candidate]:
        # Restrict country/nationality to the leading subject definition.
        lead = document.text[:900]
        first = re.split(r"(?<=[!?])\s+|(?<=\.)\s+(?=[A-ZÀ-Ž])", lead, maxsplit=1)[0]
        identity_clause = re.split(r"\b(?:who|which|that)\b|;", first, maxsplit=1, flags=re.I)[0]
        lower = identity_clause.casefold()
        is_geo = bool(re.search(
            r"\bis\s+(?:an?\s+)?(?:small\s+|former\s+|uninhabited\s+)?"
            r"(?:village|town|city|river|stream|creek|island|islet|locality|settlement|community|tributary)\b",
            lower,
        ))
        is_film = bool(re.search(r"\bis\s+(?:an?\s+)?(?:\d{4}\s+)?[^.;]{0,90}\bfilm\b", lower))
        is_person = bool(re.search(
            r"\b(?:is|was)\s+(?:an?\s+)?[^.;]{0,90}\b(?:actor|actress|director|writer|author|composer|"
            r"politician|athlete|footballer|musician|singer|scholar|theologian|professor|player|officer|"
            r"filmmaker|racer|musicologist|engineer|minister|artist)\b", lower,
        ))
        if not (is_geo or is_film or is_person):
            return []
        return self._country_mentions(identity_clause, document,
                                      "GEOGRAPHIC_DEFINITION" if is_geo else "SUBJECT_IDENTITY_DEFINITION")

    def _date_relation(self, document: Document, predicate: str) -> list[Candidate]:
        output = []
        for candidate in super()._date_relation(document, predicate):
            if candidate.relation_validation == f"TYPED_{predicate.upper()}_LEXICAL_ENTAILMENT":
                if not self._clause_subject_is_document(document, candidate.start):
                    continue
            output.append(candidate)
        # The Clean title may be short while the biography begins with a full
        # legal name. Unique title identity was already established by resolve.
        lead = document.text[:280]
        paren = re.search(r"\(([^()]{3,180})\)", lead)
        if paren and paren.start() <= 90:
            parts = re.split(r"[–—]|\s+-\s+", paren.group(1), maxsplit=1)
            if len(parts) == 2:
                dates = [re.search(DATE, part, re.I) for part in parts]
                if all(dates):
                    years = [int(re.search(r"(?:1[0-9]{3}|20[0-9]{2})", item.group(0)).group(0)) for item in dates]
                    if 5 <= years[1] - years[0] <= 120:
                        selected = dates[0 if predicate == "date_of_birth" else 1].group(0)
                        output.append(Candidate(
                            selected, document, paren.start(), paren.end(), paren.group(0),
                            "LEADING_BIOGRAPHICAL_LIFE_RANGE_IDENTITY_VALIDATED",
                            "UNIQUE_SUBJECT_DOCUMENT_AND_LEADING_LIFE_RANGE",
                        ))
        unique: dict[str, Candidate] = {}
        for candidate in output:
            unique.setdefault(norm(candidate.value), candidate)
        return list(unique.values())

    def resolve(self, subject: str, predicate: str) -> Resolution:
        supported = set(ENTITY_PREDICATES) | {
            "place_of_birth", "place_of_death", "date_of_birth", "date_of_death", "country",
            "cause_of_death", "educated_at",
        }
        if predicate not in supported:
            return Resolution(None, "UNSUPPORTED_RELATION", rejection_reason=f"NO_STRICT_EXTRACTOR:{predicate}")
        subject_docs, identity_status = self._subject_identity(subject)
        if not subject_docs:
            status = "AMBIGUOUS" if identity_status.startswith("AMBIGUOUS") else "NO_UNIQUE_SUBJECT_DOCUMENT"
            return Resolution(None, status, rejection_reason=identity_status)
        candidates: list[Candidate] = []
        for document in subject_docs:
            candidates.extend(self._entity_relation(document, predicate) if predicate in ENTITY_PREDICATES
                              else self._literal_relation(document, predicate))
        by_value: dict[str, list[Candidate]] = {}
        for candidate in candidates:
            by_value.setdefault(norm(candidate.value), []).append(candidate)
        if not by_value:
            return Resolution(None, "RELATION_NOT_STRICTLY_ENTAILED", candidates, "NO_TYPED_EVIDENCE_SPAN")
        if len(by_value) > 1:
            return Resolution(None, "AMBIGUOUS", candidates, "MULTIPLE_DISTINCT_RELATION_OBJECTS")
        accepted = next(iter(by_value.values()))
        return Resolution(accepted[0].value, "STRICT_SUPPORTED", accepted)

    def execute(self, ir: Mapping[str, Any]) -> dict[str, Any]:
        result = super().execute(ir)
        result["resolver_version"] = VERSION
        for step in result.get("evidence", []):
            if step.get("predicate") in {"father", "mother"} and norm(step.get("subject")) == norm(step.get("object")):
                result.update({"outcome": None, "strict_reference_confirmed": False,
                               "status": "INVALID_KINSHIP_SELF_LOOP"})
        return result

    @staticmethod
    def legacy_compatibility(legacy: Mapping[str, Any], current: Mapping[str, Any]) -> dict[str, Any]:
        """Report old edges re-established by R2; never import legacy values."""
        current_edges = {
            (item.get("atom_id"), norm(item.get("predicate")), norm(item.get("object")))
            for item in current.get("evidence", [])
        }
        checks = []
        for item in legacy.get("evidence", []):
            key = (item.get("atom_id"), norm(item.get("predicate")), norm(item.get("object")))
            checks.append({"atom_id": item.get("atom_id"), "recovered_by_r2": key in current_edges})
        return {
            "legacy_was_strict": bool(legacy.get("strict_reference_confirmed")),
            "edge_checks": checks,
            "all_legacy_edges_independently_recovered": bool(checks) and all(x["recovered_by_r2"] for x in checks),
            "legacy_values_imported": False,
        }
