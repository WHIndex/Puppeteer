from __future__ import annotations

import re
from dataclasses import asdict, dataclass

from experiments.native_v2_provenance_dependency.algorithm import claims_from_trace, norm
from experiments.native_v2_provenance_dependency_v2.sentence_claims import extract as legacy_sentence_extract

from .ontology import canonical_predicate


@dataclass(frozen=True)
class EvidenceClaim:
    subject: str
    predicate: str
    object: str
    source_doc_id: str
    source_title: str
    source_span: str
    extraction_method: str
    confidence: float
    direction: str = "SUBJECT_TO_OBJECT"

    def json(self) -> dict:
        return asdict(self)


def _sentences(text: str):
    for sentence in re.split(r"(?<=[.!?])\s+", text):
        sentence = sentence.strip()
        if sentence:
            yield sentence


def _clean(value: str) -> str:
    value = re.split(r"\s+(?:who|which|while|and was|and is)\s+", value, 1, flags=re.I)[0]
    value = re.sub(r"^(?:and\s+)?(?:starring|featuring)\s+", "", value, flags=re.I)
    value = re.split(r"\s+and\s+(?:starring|featuring|lyrics\s+by|music\s+by|written\s+by|produced\s+by)\s+",
                     value, maxsplit=1, flags=re.I)[0]
    value = re.sub(r"\s+", " ", value).strip(" ,;:()[]\"'")
    return re.sub(r"[-–—]\s*$", "", value).strip()


def _generic_document_claims(trace: dict) -> list[EvidenceClaim]:
    output: list[EvidenceClaim] = []
    docs, ids = list(trace.get("docs", [])), list(trace.get("doc_ids", []))

    def add(subject: str, predicate: str, obj: str, did: str, title: str, span: str,
            method: str, confidence: float = 0.82) -> None:
        subject, obj = _clean(subject), _clean(obj)
        if not subject or not obj or len(obj) > 160:
            return
        output.append(EvidenceClaim(subject, canonical_predicate(predicate), obj, did, title,
                                    span[:700], method, confidence))

    relation_patterns = (
        (r"\b(?:directed|written and directed|shot)\s+by\s+([^.;]+)", "director"),
        (r"\b(?:music and lyrics|music|score|composed)\s+by\s+([^.;]+)", "composer"),
        (r"\b(?:recorded|performed|sung)\s+by\s+([^.;]+)", "performer"),
        (r"\b(?:founded|established|created)\s+by\s+([^.;]+)", "founder"),
        (r"\b(?:published|issued)\s+by\s+([^.;]+)", "publisher"),
        (r"\b(?:written|authored)\s+by\s+([^.;]+)", "author"),
        (r"\b(?:buried|interred)\s+(?:in|at)\s+([^.;]+)", "place_of_burial"),
        (r"\b(?:educated|studied)\s+at\s+([^.;]+)", "educated_at"),
        (r"\b(?:worked|works)\s+at\s+([^.;]+)", "employer"),
    )
    for index, doc in enumerate(docs):
        title, _, body = doc.partition("\n")
        body = body or doc
        did = ids[index] if index < len(ids) else ""
        for sentence in _sentences(body):
            for pattern, predicate in relation_patterns:
                for match in re.finditer(pattern, sentence, re.I):
                    add(title, predicate, match.group(1), did, title, sentence,
                        "generic_declarative_relation")
            for match in re.finditer(r"\b(?:was|is)\s+(?:the\s+)?(?:son|daughter|child)\s+of\s+([^.;]+)", sentence, re.I):
                parents = re.split(r"\s+and\s+", match.group(1), maxsplit=1, flags=re.I)
                add(title, "father", parents[0], did, title, sentence, "generic_kinship")
                if len(parents) == 2:
                    add(title, "mother", parents[1], did, title, sentence, "generic_kinship", 0.72)
            for match in re.finditer(r"\b(?:was|is)\s+(?:the\s+)?(?:mother|father)\s+of\s+([^.;]+)", sentence, re.I):
                add(title, "child", match.group(1), did, title, sentence, "inverse_parent_child", 0.86)
            for predicate, role in (("father", "father"), ("mother", "mother")):
                for match in re.finditer(rf"\b(?:his|her)\s+{role}\s+(?:was|is)\s+([^.;]+)", sentence, re.I):
                    add(title, predicate, match.group(1), did, title, sentence, "generic_kinship")
            for match in re.finditer(r"\b(?:married|spouse of|wife of|husband of)\s+(?:to\s+)?([^.;,]+)", sentence, re.I):
                add(title, "spouse", match.group(1), did, title, sentence, "generic_kinship")

            born_date = re.search(r"\bborn\s+(?:on\s+)?((?:\d{1,2}\s+)?[A-Z][a-z]+\s+\d{1,2},?\s+\d{4}|[A-Z][a-z]+\s+\d{1,2},?\s+\d{4}|\d{1,2}\s+[A-Z][a-z]+\s+\d{4}|(?:18|19|20)\d{2})", sentence)
            if born_date:
                add(title, "date_of_birth", born_date.group(1), did, title, sentence, "generic_temporal", 0.92)
            born_place = re.search(r"\bborn\s+in\s+([^.;,(]+(?:,\s*[^.;,(]+)?)", sentence, re.I)
            if born_place:
                add(title, "place_of_birth", born_place.group(1), did, title, sentence, "generic_location", 0.88)
            died_place = re.search(r"\bdied\s+in\s+([^.;,(]+(?:,\s*[^.;,(]+)?)", sentence, re.I)
            if died_place:
                add(title, "place_of_death", died_place.group(1), did, title, sentence, "generic_location", 0.88)
            died_date = re.search(r"\bdied\s+(?:on\s+)?((?:\d{1,2}\s+)?[A-Z][a-z]+\s+\d{1,2},?\s+\d{4}|[A-Z][a-z]+\s+\d{1,2},?\s+\d{4}|\d{1,2}\s+[A-Z][a-z]+\s+\d{4}|(?:18|19|20)\d{2})", sentence)
            if died_date:
                add(title, "date_of_death", died_date.group(1), did, title, sentence, "generic_temporal", 0.92)

            # Biographical lead: "Name (May 24, 1802 – ...)".
            lead_dates = re.search(r"\(([^()]*(?:18|19|20)\d{2})\s*[–—-]\s*([^()]*(?:18|19|20)\d{2})\)", sentence)
            if lead_dates:
                add(title, "date_of_birth", lead_dates.group(1), did, title, sentence, "lead_date_range", 0.9)
                add(title, "date_of_death", lead_dates.group(2), did, title, sentence, "lead_date_range", 0.9)
            # Nationality/country-of-origin assertions in common encyclopedia leads.
            nationality = re.search(
                r"\b(?:is|was)\s+(?:an?\s+)?([A-Z][A-Za-z-]+(?:\s*[-–]\s*[A-Z][A-Za-z-]+)?)\s+"
                r"(?:film|actor|actress|director|writer|composer|politician|lawyer|player|singer|artist|company|band)\b",
                sentence,
            )
            if nationality:
                add(title, "country", nationality.group(1), did, title, sentence, "lead_nationality", 0.83)
            # Profession vocabulary is open-ended.  Accept the first lead adjective only
            # when it is independently present in the finite country/demonym contract;
            # this avoids treating arbitrary capitalized adjectives as nationality.
            broad_nationality = re.search(r"\b(?:is|was)\s+(?:an?\s+)([A-Z][A-Za-z-]+)", sentence)
            if broad_nationality:
                from .target_types import COUNTRY_WORDS
                if norm(broad_nationality.group(1)) in COUNTRY_WORDS:
                    add(title, "country", broad_nationality.group(1), did, title, sentence,
                        "lead_nationality_ontology", 0.9)
            film_origin = re.search(r"\b(?:is|was)\s+(?:an?\s+)?(?:\d{4}\s+)?([A-Z][A-Za-z-]+)\s+(?:[a-z-]+\s+){0,3}film\b", sentence)
            if film_origin:
                add(title, "country", film_origin.group(1), did, title, sentence, "work_origin", 0.82)
            possessive_director = re.search(r"([A-Z][A-Za-zÀ-ž .'-]{2,100})['’]s\s+(?:first\s+)?feature\s+film", sentence)
            if possessive_director:
                add(title, "director", possessive_director.group(1), did, title, sentence,
                    "possessive_work_creator", 0.82)
            located = re.search(r"\b(?:village|town|city|municipality|district)\s+in\s+([^.;]+)", sentence, re.I)
            if located:
                location = located.group(1).split(",")[-1]
                add(title, "country", location, did, title, sentence, "location_lead", 0.68)
    return output


def extract_claims(question: str, trace: dict) -> list[EvidenceClaim]:
    rows: list[EvidenceClaim] = []
    docs = list(trace.get("docs", []))
    ids = list(trace.get("doc_ids", []))
    title_by_id = {ids[i]: docs[i].split("\n", 1)[0] for i in range(min(len(ids), len(docs)))}
    for claim in claims_from_trace(trace):
        rows.append(EvidenceClaim(claim.subject, canonical_predicate(claim.predicate), claim.object,
                                  claim.source_doc_id, title_by_id.get(claim.source_doc_id, ""),
                                  claim.evidence_span, "retrieved_openie", 0.95 if claim.evidence_span else 0.7))
    for claim in legacy_sentence_extract(question, trace):
        rows.append(EvidenceClaim(claim.subject, canonical_predicate(claim.predicate), claim.object,
                                  claim.source_doc_id, claim.source_title, claim.source_span,
                                  claim.extraction_method, 0.92 if claim.directness == "DIRECT" else 0.72))
    rows.extend(_generic_document_claims(trace))
    output, seen = [], set()
    for row in rows:
        key = (norm(row.subject), canonical_predicate(row.predicate), norm(row.object), row.source_doc_id)
        if key in seen:
            continue
        seen.add(key); output.append(row)
    return output

