from __future__ import annotations

import re
import unicodedata

from experiments.dccer_v7_1.reference_resolver import (
    DATE, DEMONYM, Candidate, Resolution, alias_pattern, aliases,
    canonical_country, norm,
)
from experiments.dccer_v7_1_r5.reference_resolver import ComparisonCoverageResolver
from . import VERSION


def _fold_with_offsets(text: str) -> tuple[str, list[int]]:
    """ASCII-fold text while retaining a folded-index -> source-index map."""
    folded: list[str] = []
    offsets: list[int] = []
    for index, character in enumerate(text):
        decomposition = unicodedata.normalize("NFKD", character)
        for piece in decomposition:
            if unicodedata.combining(piece):
                continue
            folded.append(piece.casefold())
            offsets.append(index)
    return "".join(folded), offsets


class UnicodeSpanReferenceResolver(ComparisonCoverageResolver):
    """Gold-blind strict resolver with Unicode-consistent exact span lookup.

    Every extension remains scoped to a unique observable title and returns an
    exact source span.  It never consumes an answer, support label, QID or
    Reader output.
    """

    @staticmethod
    def _clean_subject(subject: str) -> list[str]:
        values = list(ComparisonCoverageResolver._clean_subject(subject))
        value = subject.strip()
        value = re.sub(r"^(?:why\s+did|which\s+country\s+(?:is|was))\s+", "", value, flags=re.I)
        value = re.sub(r"(?:\s+is\s+from|\s+die|\s+died)\s*$", "", value, flags=re.I).strip(" ,:?")
        if value and all(norm(value) != norm(item) for item in values):
            values.append(value)
        return values

    def title_mentions(self, text: str, offset: int = 0):
        # The older code indexed aliases after NFKD folding, then searched the
        # accented source string.  That made exact titles such as Sokolović or
        # Côté impossible to recover.  Search in the same folded coordinate
        # space and map matches back to exact source spans.
        folded, offsets = _fold_with_offsets(text)
        mentions = []
        if not offsets:
            return mentions
        for alias, documents in self.by_alias.items():
            if len(alias) < 3:
                continue
            for match in alias_pattern(alias).finditer(folded):
                begin = offsets[match.start()]
                end = offsets[match.end() - 1] + 1
                mentions.append((offset + begin, offset + end, text[begin:end], documents))
        mentions.sort(key=lambda item: (item[0], -(item[1] - item[0])))
        return mentions

    def _country_relation(self, document):
        output = super()._country_relation(document)
        if output:
            return output
        # Strict leading identity: "X is/was a French long-distance runner".
        # Unlike the old occupation allow-list this remains valid for unseen
        # professions. Multiple demonyms stay ambiguous in resolve().
        lead = document.text[:320]
        first = re.split(r"(?<=[!?])\s+|(?<=\.)\s+(?=[A-ZÀ-Ž])", lead, maxsplit=1)[0]
        copula = re.search(r"\b(?:is|was)\s+(?:an?\s+)?(.{1,150})", first, re.I)
        if not copula:
            return []
        tokens = "|".join(sorted(map(re.escape, DEMONYM), key=len, reverse=True))
        found = []
        for match in re.finditer(rf"(?<![A-Za-z])({tokens})(?![A-Za-z])", copula.group(1), re.I):
            value = canonical_country(match.group(1))
            if value:
                start = copula.start(1) + match.start(1)
                end = copula.start(1) + match.end(1)
                found.append(Candidate(
                    value, document, start, end, document.text[start:end],
                    "TYPED_COUNTRY_LEADING_COPULAR_IDENTITY_R6",
                    "UNIQUE_TITLE_LEADING_COPULAR_DEMONYM",
                ))
        return found

    def _date_relation(self, document, predicate):
        output = super()._date_relation(document, predicate)
        if predicate == "date_of_birth":
            # Common strict biography form: "born Banjarmasin, 28 October
            # 1954". The date is explicit; the intervening place is ignored.
            months = r"January|February|March|April|May|June|July|August|September|October|November|December"
            pattern = rf"\bborn\s+(?!(?:{months})\b)(?:in\s+)?[A-ZÀ-Ž][A-Za-zÀ-Ž .'-]{{1,80}},\s*({DATE})"
            for match in re.finditer(pattern, document.text[:320]):
                output.append(Candidate(
                    match.group(1), document, match.start(1), match.end(1), match.group(1),
                    "TYPED_DATE_OF_BIRTH_EXPLICIT_BORN_PLACE_DATE_R6",
                    "UNIQUE_TITLE_LEADING_BORN_PLACE_DATE",
                ))
        unique = {}
        for candidate in output:
            unique.setdefault(norm(candidate.value), candidate)
        return list(unique.values())

    def _place_relation(self, document, predicate):
        output = super()._place_relation(document, predicate)
        lead = document.text[:360]
        if predicate == "place_of_birth":
            patterns = [
                rf"\(({DATE}),\s*([^()–—-]{{2,100}}?)\s*(?:–|—|\s-\s)",
                rf"\(({DATE})\s+in\s+([^()–—-]{{2,100}}?)\s*(?:–|—|\s-\s)",
            ]
            group = 2
        else:
            patterns = [
                rf"(?:–|—|\s-\s)\s*({DATE}),\s*([^()]{{2,100}}?)\)",
                rf"(?:–|—|\s-\s)\s*({DATE})\s+in\s+([^()]{{2,100}}?)\)",
            ]
            group = 2
        for pattern in patterns:
            for match in re.finditer(pattern, lead, re.I):
                value = match.group(group).strip(" ,")
                output.append(Candidate(
                    value, document, match.start(group), match.end(group), match.group(0),
                    f"TYPED_{predicate.upper()}_BIOGRAPHICAL_RANGE_R6",
                    "UNIQUE_TITLE_LEADING_LIFE_RANGE_LOCATION",
                ))
        unique = {}
        for candidate in output:
            unique.setdefault(norm(candidate.value), candidate)
        return list(unique.values())

    def resolve(self, subject: str, predicate: str) -> Resolution:
        result = super().resolve(subject, predicate)
        return result

    def execute(self, ir):
        result = super().execute(ir)
        result["resolver_version"] = VERSION
        return result
