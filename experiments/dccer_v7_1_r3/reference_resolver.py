from __future__ import annotations

import re

from experiments.dccer_v7_1.reference_resolver import (
    COUNTRIES, DATE, DEMONYM, Candidate, Document,
    SpanGroundedReferenceResolver, canonical_country, norm,
)
from experiments.dccer_v7_1_r2.reference_resolver import ReliableReferenceResolver

from . import VERSION


class CoverageReliableReferenceResolver(ReliableReferenceResolver):
    """R2 identity safety plus conservative, definition-scoped coverage."""

    @staticmethod
    def _matches(tokens: list[str], text: str, document: Document, basis: str) -> list[Candidate]:
        found: dict[str, Candidate] = {}
        pattern = re.compile(r"(?<![A-Za-z])(?:" + "|".join(re.escape(x) for x in sorted(tokens, key=len, reverse=True)) + r")(?![A-Za-z])", re.I)
        for match in pattern.finditer(text):
            value = canonical_country(match.group(0))
            if value:
                found.setdefault(norm(value), Candidate(value, document, match.start(), match.end(), match.group(0),
                                                        "TYPED_COUNTRY_DEFINITIONAL_ENTAILMENT_R3", basis))
        return list(found.values())

    def _country_relation(self, document: Document) -> list[Candidate]:
        lead = document.text[:900]
        first = re.split(r"(?<=[!?])\s+|(?<=\.)\s+(?=[A-ZÀ-Ž])", lead, maxsplit=1)[0]
        lower = first.casefold()
        geo_types = r"village|town|city|river|stream|creek|island|islet|locality|settlement|community|tributary|selo|khutor"
        is_geo = bool(re.search(rf"\b(?:{geo_types})\b", lower))
        explicit_tokens = list(COUNTRIES) + ["U.S.", "USA", "United States of America"]
        if is_geo:
            explicit = self._matches(explicit_tokens, first, document, "GEOGRAPHIC_DEFINITION_EXPLICIT_COUNTRY")
            if explicit:
                return explicit
            # Only a demonym directly modifying the geographic type is usable.
            demonyms = "|".join(sorted(map(re.escape, DEMONYM), key=len, reverse=True))
            output = []
            for match in re.finditer(rf"\b({demonyms})[- ]+(?:{geo_types})\b", first, re.I):
                value = canonical_country(match.group(1))
                if value:
                    output.append(Candidate(value, document, match.start(1), match.end(1), match.group(1),
                                            "TYPED_GEOGRAPHIC_DEMONYM_ENTAILMENT", "DEMONYM_MODIFIES_GEOGRAPHIC_TYPE"))
            return output

        # Country of a film is taken only from the copular identity phrase up
        # to the word film, never a later filming/release location.
        film = re.search(r"\b(?:is|was)\s+(?:an?\s+)?(.{0,110}?)\bfilm\b", first, re.I)
        if film:
            offset = film.start(1)
            output = self._matches(list(DEMONYM), film.group(1), document, "DEMONYM_IN_FILM_IDENTITY")
            for item in output:
                item.start += offset; item.end += offset; item.span = document.text[item.start:item.end]
            return output

        # For a person, only nationality/demonym identity terms are accepted;
        # explicit birth/work/residence countries are not.
        person_roles = r"actor|actress|director|writer|author|composer|politician|athlete|footballer|musician|singer|scholar|theologian|professor|player|officer|filmmaker|racer|musicologist|engineer|minister|artist|activist|translator|mathematician|physician"
        identity = re.search(rf"\b(?:is|was)\s+(?:an?\s+)?(.{{0,120}}?)\b(?:{person_roles})\b", first, re.I)
        if identity:
            offset = identity.start(1)
            output = self._matches(list(DEMONYM), identity.group(1), document, "DEMONYM_IN_PERSON_IDENTITY")
            for item in output:
                item.start += offset; item.end += offset; item.span = document.text[item.start:item.end]
            return output
        return []

    def _entity_after(self, document: Document, trigger: re.Match[str], predicate: str) -> list[Candidate]:
        safe = super()._entity_after(document, trigger, predicate)
        if safe or predicate not in {"director", "composer", "performer", "presenter"}:
            return safe
        # Punctuated/translated titles can defeat the sentence-subject check.
        # A first role trigger in the lead definition is still attributable to
        # the uniquely resolved source document.
        trigger_words = {
            "director": r"\bdirected\s+(?:and\s+\w+\s+)?by\s+",
            "composer": r"\b(?:composed\s+by|composer(?:\s+was|\s+is|:))\s+",
            "performer": r"\b(?:performed|sung|recorded)\s+by\s+",
            "presenter": r"\b(?:presented|hosted)\s+by\s+",
        }
        prior = list(re.finditer(trigger_words[predicate], document.text[:trigger.start()], re.I))
        if prior or trigger.start() > 500:
            return []
        candidates = SpanGroundedReferenceResolver._entity_after(self, document, trigger, predicate)
        output = []
        for candidate in candidates:
            if predicate in {"father", "mother", "spouse"} and norm(candidate.value) == norm(document.title):
                continue
            candidate.relation_validation += "_FIRST_LEAD_ROLE_TRIGGER_IDENTITY_SAFE"
            output.append(candidate)
        return output

    def _date_relation(self, document: Document, predicate: str) -> list[Candidate]:
        output = super()._date_relation(document, predicate)
        word = "born" if predicate == "date_of_birth" else "died"
        # Full legal name in text may differ from the unique Clean title. A
        # leading biographical parenthesis still binds to that title entity.
        for match in re.finditer(rf"\b{word}(?:\s+on)?\s+({DATE})", document.text[:160], re.I):
            if "(" not in document.text[:match.start()] or ")" in document.text[:match.start()]:
                continue
            output.append(Candidate(match.group(1), document, match.start(), match.end(), match.group(0),
                                    "LEADING_BIOGRAPHICAL_EXPLICIT_DATE_R3",
                                    "UNIQUE_SUBJECT_DOCUMENT_LEADING_PARENTHESIS"))
        unique: dict[str, Candidate] = {}
        for item in output:
            unique.setdefault(norm(item.value), item)
        return list(unique.values())

    def execute(self, ir):
        result = super().execute(ir)
        result["resolver_version"] = VERSION
        return result

