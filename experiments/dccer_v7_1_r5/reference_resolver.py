from __future__ import annotations

from datetime import datetime
import re

from experiments.dccer_v7_1.reference_resolver import (
    DATE, Candidate, Resolution, aliases, norm,
)
from experiments.dccer_v7_1_r3.reference_resolver import CoverageReliableReferenceResolver
from . import VERSION


class ComparisonCoverageResolver(CoverageReliableReferenceResolver):
    """Conservative comparison-only coverage extensions developed off fixed300."""

    @staticmethod
    def _clean_subject(subject: str) -> list[str]:
        values = [subject.strip()]
        value = subject.strip()
        value = re.sub(
            r"^(?:was\s+|the\s+movies?\s+|movies?\s+|both\s+films?[:\s]+|films?[:\s]+|"
            r"the\s+directors?\s+of\s+both\s+films?\s+|directors?\s+of\s+films?\s+|director\s+of\s+film\s+)",
            "", value, flags=re.I,
        )
        value = re.sub(
            r"(?:\s+both|\s+have|\s+films?|,?\s+originate|\s+share\s+the\s+same\s+nationality)\s*$",
            "", value, flags=re.I,
        ).strip(" ,:?")
        if value and norm(value) != norm(subject):
            values.append(value)
        return values

    def subject_documents(self, subject: str):
        exact = super().subject_documents(subject)
        if exact:
            return exact
        found = {}
        for candidate in self._clean_subject(subject)[1:]:
            for alias in aliases(candidate):
                for document in self.by_alias.get(alias, []):
                    found[document.index] = document
        # The normalization is allowed only when it identifies one title.
        identities = {norm(document.title) for document in found.values()}
        return list(found.values()) if len(identities) == 1 else []

    def _publication_relation(self, document):
        lead = document.text[:700]
        patterns = [
            rf"\b(?:is|was)\s+(?:an?\s+)?({DATE})\s+(?:[A-Za-z-]+\s+){{0,5}}?(?:film|television\s+special|TV\s+special)\b",
            rf"\b(?:film|movie|special)\s+(?:was\s+)?released\s+(?:on|in)\s+({DATE})",
            rf"\breleased\s+(?:on|in)\s+({DATE})",
            rf"\bpremiered\s+(?:on|in)\s+({DATE})",
        ]
        candidates = []
        for pattern in patterns:
            matches = list(re.finditer(pattern, lead, re.I))
            if matches:
                for match in matches:
                    candidates.append(Candidate(
                        match.group(1), document, match.start(), match.end(), match.group(0),
                        "TYPED_PUBLICATION_DATE_EXPLICIT_RELEASE_OR_LEAD_YEAR_R5",
                        "UNIQUE_TITLE_DOCUMENT_EXPLICIT_RELEASE_DATE",
                    ))
                # Prefer the first stronger pattern category.  This prevents a
                # later re-release from conflicting with a lead film year.
                break
        return candidates

    def _date_relation(self, document, predicate):
        output = super()._date_relation(document, predicate)
        lead = document.text[:280]
        for parenthesis in re.finditer(r"\(([^()]{3,220})\)", lead):
            dates = list(re.finditer(DATE, parenthesis.group(1), re.I))
            if len(dates) != 2:
                continue
            years = []
            for match in dates:
                year = re.search(r"(?:1[0-9]{3}|20[0-9]{2})", match.group(0))
                if not year:
                    break
                years.append(int(year.group(0)))
            if len(years) != 2 or not 5 <= years[1] - years[0] <= 120:
                continue
            selected = dates[0 if predicate == "date_of_birth" else 1]
            start = parenthesis.start(1) + selected.start()
            end = parenthesis.start(1) + selected.end()
            output.append(Candidate(
                selected.group(0), document, start, end, document.text[start:end],
                "LEADING_UNIQUE_DOCUMENT_BIOGRAPHICAL_LIFE_RANGE_R5",
                "EXACTLY_TWO_PLAUSIBLE_DATES_IN_LEAD_PARENTHESIS",
            ))
            break
        unique = {}
        for item in output:
            unique.setdefault(norm(item.value), item)
        return list(unique.values())

    def resolve(self, subject: str, predicate: str) -> Resolution:
        if predicate != "publication_date":
            return super().resolve(subject, predicate)
        documents = self.subject_documents(subject)
        if not documents:
            return Resolution(None, "NO_UNIQUE_SUBJECT_DOCUMENT", rejection_reason="SUBJECT_TITLE_NOT_ALIASED_AFTER_SAFE_WRAPPER_NORMALIZATION")
        candidates = []
        for document in documents:
            candidates.extend(self._publication_relation(document))
        by_value = {}
        for candidate in candidates:
            by_value.setdefault(norm(candidate.value), []).append(candidate)
        if not by_value:
            return Resolution(None, "RELATION_NOT_STRICTLY_ENTAILED", candidates, "NO_EXPLICIT_RELEASE_DATE_OR_LEAD_FILM_YEAR")
        if len(by_value) > 1:
            return Resolution(None, "AMBIGUOUS", candidates, "MULTIPLE_DISTINCT_PUBLICATION_DATES")
        accepted = next(iter(by_value.values()))
        return Resolution(accepted[0].value, "STRICT_SUPPORTED", accepted)

    def execute(self, ir):
        result = super().execute(ir)
        result["resolver_version"] = VERSION
        return result
