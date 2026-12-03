from __future__ import annotations

import re

from experiments.dccer_v7_1.reference_resolver import Candidate, canonical_country, norm
from experiments.dccer_v7_1_r6_1.reference_resolver import CorrectedUnicodeSpanReferenceResolver

VERSION = "dccer-target-reference-resolver-v1-20261201"

EXTRA_DEMONYM = {
    "lebanese": "Lebanon", "swiss": "Switzerland", "bulgarian": "Bulgaria",
    "bosnian": "Bosnia and Herzegovina", "turkish": "Turkey", "czech": "Czech Republic",
    "slovak": "Slovakia", "slovenian": "Slovenia", "welsh": "United Kingdom",
    "scottish": "United Kingdom", "colombian": "Colombia", "peruvian": "Peru",
    "puerto rican": "Puerto Rico", "jamaican": "Jamaica", "marathi": "India",
}
US_STATES = {
    "alabama", "alaska", "arizona", "arkansas", "california", "colorado", "connecticut", "delaware", "florida", "georgia", "hawaii", "idaho", "illinois", "indiana", "iowa", "kansas", "kentucky", "louisiana", "maine", "maryland", "massachusetts", "michigan", "minnesota", "mississippi", "missouri", "montana", "nebraska", "nevada", "new hampshire", "new jersey", "new mexico", "new york", "north carolina", "north dakota", "ohio", "oklahoma", "oregon", "pennsylvania", "rhode island", "south carolina", "south dakota", "tennessee", "texas", "utah", "vermont", "virginia", "washington", "west virginia", "wisconsin", "wyoming",
}
CANADA_PROVINCES = {"alberta", "british columbia", "manitoba", "new brunswick", "newfoundland", "nova scotia", "ontario", "prince edward island", "quebec", "saskatchewan", "yukon"}


class TargetValidityReferenceResolver(CorrectedUnicodeSpanReferenceResolver):
    """Gold-blind span resolver. Extensions require a unique title document and exact span."""

    def _country_relation(self, document):
        output = super()._country_relation(document)
        if output:
            return output
        first = re.split(r"(?<=[.!?])\s+(?=[A-ZÀ-Ž])", document.text[:650], maxsplit=1)[0]
        lower = norm(first)
        found = []
        for token, country in EXTRA_DEMONYM.items():
            match = re.search(r"(?<![A-Za-z])" + re.escape(token) + r"(?![A-Za-z])", first, re.I)
            if match:
                found.append(Candidate(country, document, match.start(), match.end(), match.group(0), "TYPED_COUNTRY_EXTENDED_DEMONYM_IDENTITY", "UNIQUE_TITLE_FIRST_SENTENCE_DEMONYM"))
        if found:
            return found
        # Geographic/school definitions may omit the country but name an
        # unambiguous US state or Canadian province in the defining sentence.
        geo = bool(re.search(r"\b(?:lake|reservoir|village|town|city|school|community|settlement)\b", first, re.I))
        if geo:
            for regions, country, label in ((US_STATES, "United States", "US_STATE"), (CANADA_PROVINCES, "Canada", "CANADIAN_PROVINCE")):
                for region in sorted(regions, key=len, reverse=True):
                    match = re.search(r"(?<![A-Za-z])" + re.escape(region) + r"(?![A-Za-z])", first, re.I)
                    if match:
                        return [Candidate(country, document, match.start(), match.end(), match.group(0), "TYPED_COUNTRY_REGION_CONTAINMENT", label)]
        return []

    def _place_relation(self, document, predicate):
        output = super()._place_relation(document, predicate)
        if output:
            return output
        if predicate != "place_of_birth":
            return output
        lead = document.text[:420]
        date = r"(?:January|February|March|April|May|June|July|August|September|October|November|December)\s+\d{1,2},?\s+\d{4}"
        patterns = [
            rf"\bborn\s+(?:on\s+)?{date}\s+in\s+([A-ZÀ-Ž][^.;()]{{1,90}})",
            r"\bborn\s+in\s+([A-ZÀ-Ž][^.;()]{1,90})",
        ]
        for pattern in patterns:
            match = re.search(pattern, lead, re.I)
            if match:
                return [Candidate(match.group(1).strip(" ,"), document, match.start(1), match.end(1), match.group(1), "TYPED_PLACE_OF_BIRTH_EXPLICIT_BORN_IN", "UNIQUE_TITLE_LEAD_BIRTH_LOCATION")]
        return []

    def _date_relation(self, document, predicate):
        output = super()._date_relation(document, predicate)
        if output or predicate != "date_of_birth":
            return output
        lead = document.text[:500]
        month = r"January|February|March|April|May|June|July|August|September|October|November|December"
        match = re.search(rf"\b(?:was\s+)?born\b[^.;]{{0,100}}?\bon\s+((?:{month})\s+\d{{1,2}},?\s+\d{{4}})", lead, re.I)
        if match:
            return [Candidate(match.group(1), document, match.start(1), match.end(1), match.group(1), "TYPED_DATE_OF_BIRTH_EXPLICIT_BORN_CLAUSE", "UNIQUE_TITLE_LEAD_BIRTH_DATE")]
        return []

    def _entity_relation(self, document, predicate):
        output = super()._entity_relation(document, predicate)
        if output or predicate != "director":
            return output
        lead = document.text[:500]
        # Definition-scoped "film/documentary by [unique title entity]".
        for trigger in re.finditer(r"\b(?:film|documentary|comedy|drama)\b[^.;]{0,100}?\bby\s+(?:[A-Za-z-]+\s+){0,2}", lead, re.I):
            candidates = super()._entity_after(document, trigger, predicate)
            if candidates:
                for item in candidates:
                    item.relation_validation = "TYPED_DIRECTOR_DEFINITIONAL_FILM_BY"
                    item.normalization_basis = "UNIQUE_TITLE_DEFINITION_SCOPED_BY"
                return candidates
        return []

    def execute(self, ir):
        mapping = ir.to_dict() if hasattr(ir, "to_dict") else ir
        result = super().execute(mapping)
        result["resolver_version"] = VERSION
        result["runtime_gold_access"] = False
        result["runtime_support_label_access"] = False
        return result

