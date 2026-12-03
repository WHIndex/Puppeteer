from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime
import hashlib
import re
import unicodedata
from typing import Any, Iterable, Mapping

from . import VERSION

MONTH = r"January|February|March|April|May|June|July|August|September|October|November|December"
DATE = rf"(?:(?:{MONTH})\s+\d{{1,2}},?\s+\d{{4}}|\d{{1,2}}\s+(?:{MONTH})\s+\d{{4}}|(?:1[0-9]{{3}}|20[0-9]{{2}}))"

DEMONYM = {
    "american": "United States", "french": "France", "kenyan": "Kenya", "german": "Germany",
    "italian": "Italy", "spanish": "Spain", "british": "United Kingdom", "english": "United Kingdom",
    "algerian": "Algeria", "russian": "Russia", "iranian": "Iran", "lithuanian": "Lithuania",
    "canadian": "Canada", "norwegian": "Norway", "swedish": "Sweden", "dutch": "Netherlands",
    "belgian": "Belgium", "brazilian": "Brazil", "mexican": "Mexico", "indian": "India",
    "japanese": "Japan", "chinese": "China", "polish": "Poland", "greek": "Greece",
    "eritrean": "Eritrea", "syrian": "Syria", "ukrainian": "Ukraine", "ecuadorian": "Ecuador",
    "danish": "Denmark", "finnish": "Finland", "australian": "Australia", "austrian": "Austria",
    "irish": "Ireland", "portuguese": "Portugal", "turkish": "Turkey", "israeli": "Israel",
    "croatian": "Croatia", "chilean": "Chile", "uruguayan": "Uruguay", "argentine": "Argentina",
    "argentinian": "Argentina", "romanian": "Romania", "serbian": "Serbia", "hungarian": "Hungary",
    "pakistani": "Pakistan", "south african": "South Africa", "new zealander": "New Zealand",
}
COUNTRIES = set(DEMONYM.values()) | {
    "Argentina", "Belarus", "Bolivia", "Chile", "Colombia", "Croatia", "Cuba", "Czech Republic",
    "Egypt", "Estonia", "Hungary", "Iceland", "Indonesia", "Iraq", "Lebanon", "Malaysia", "Morocco",
    "Pakistan", "Peru", "Philippines", "Romania", "Serbia", "Slovakia", "Slovenia", "South Korea",
    "Switzerland", "Thailand", "Venezuela", "Northern Cyprus", "United States",
}

ENTITY_PREDICATES = {
    "director", "composer", "performer", "presenter", "father", "mother", "spouse",
}
SUPPORTED_PREDICATES = ENTITY_PREDICATES | {
    "place_of_birth", "place_of_death", "date_of_birth", "date_of_death", "country",
    "cause_of_death", "educated_at",
}


def norm(value: Any) -> str:
    text = unicodedata.normalize("NFKD", str(value)).casefold()
    return re.sub(r"[^a-z0-9]+", " ", text).strip()


def text_sha256(value: str) -> str:
    return hashlib.sha256(value.encode()).hexdigest()


def aliases(title: str) -> set[str]:
    values = {norm(title)}
    stripped = re.sub(r"\s*\([^)]*\)\s*$", "", title).strip()
    values.add(norm(stripped))
    # Quoted nicknames are optional in an observed surface form.
    values.add(norm(re.sub(r"[\"“][^\"”]+[\"”]", "", stripped)))
    return {value for value in values if value}


def alias_pattern(alias: str) -> re.Pattern[str]:
    pieces = [re.escape(piece) for piece in alias.split()]
    return re.compile(r"(?<![A-Za-z0-9])" + r"[\W_]+".join(pieces) + r"(?![A-Za-z0-9])", re.I)


def canonical_country(value: str) -> str | None:
    wanted = norm(value)
    for demonym, country in DEMONYM.items():
        if wanted == norm(demonym):
            return country
    for country in COUNTRIES:
        if wanted == norm(country):
            return country
    if wanted in {"u s", "u s a", "usa", "america"}:
        return "United States"
    return None


@dataclass(frozen=True)
class Document:
    index: int
    title: str
    text: str

    @property
    def sha256(self) -> str:
        return text_sha256(self.text)


@dataclass
class Candidate:
    value: str
    document: Document
    start: int
    end: int
    span: str
    relation_validation: str
    normalization_basis: str
    entity_title: str = ""

    def provenance(self) -> dict[str, Any]:
        return {
            "source_title": self.document.title,
            "source_document_index": self.document.index,
            "source_document_id": None,
            "source_document_id_status": "RAW_CONTEXT_HAS_NO_NATIVE_DOCUMENT_ID",
            "source_text_sha256": self.document.sha256,
            "evidence_span": self.span,
            "span_start": self.start,
            "span_end": self.end,
            "normalization_basis": self.normalization_basis,
            "relation_semantic_validation": self.relation_validation,
            "entity_title": self.entity_title,
        }


@dataclass
class Resolution:
    value: str | None
    status: str
    candidates: list[Candidate] = field(default_factory=list)
    rejection_reason: str = ""


class SpanGroundedReferenceResolver:
    """Conservative relation resolver over title/text-only Clean context.

    It accepts no answer, supporting-fact label, official decomposition, QID or
    Reader output.  All accepted values carry an exact text span and a
    deterministic document locator.
    """

    def __init__(self, documents: Iterable[Mapping[str, Any]]):
        self.documents = [
            Document(int(item.get("index", index)), str(item.get("title", "")), str(item.get("text", "")))
            for index, item in enumerate(documents)
        ]
        self.by_alias: dict[str, list[Document]] = {}
        for document in self.documents:
            for alias in aliases(document.title):
                self.by_alias.setdefault(alias, []).append(document)

    def subject_documents(self, subject: str) -> list[Document]:
        found: dict[int, Document] = {}
        for alias in aliases(subject):
            for document in self.by_alias.get(alias, []):
                found[document.index] = document
        return list(found.values())

    def title_mentions(self, text: str, offset: int = 0) -> list[tuple[int, int, str, list[Document]]]:
        mentions = []
        for alias, documents in self.by_alias.items():
            if len(alias) < 3:
                continue
            for match in alias_pattern(alias).finditer(text):
                mentions.append((offset + match.start(), offset + match.end(), match.group(0), documents))
        # Prefer a longer mention at the same start, but keep multiple entity
        # identities for the uniqueness gate.
        mentions.sort(key=lambda item: (item[0], -(item[1] - item[0])))
        return mentions

    @staticmethod
    def _window(text: str, start: int, limit: int = 190) -> tuple[int, str]:
        segment = text[start:start + limit]
        stop = re.search(
            r"\s+(?:and\s+)?(?:starring|featuring|produced by|written by|composed by|with music by)\b|[;!?]",
            segment, re.I,
        )
        if stop:
            segment = segment[:stop.start()]
        return start, segment

    def _entity_after(self, document: Document, trigger: re.Match[str], predicate: str) -> list[Candidate]:
        start, segment = self._window(document.text, trigger.end())
        mentions = self.title_mentions(segment, start)
        if not mentions:
            return []
        first = mentions[0][0]
        selected = [item for item in mentions if item[0] == first]
        # "directed by X and Y" is a genuine multi-object relation and must be
        # rejected as ambiguous.  Role transitions ("and starring Y") were
        # already clipped by _window and therefore do not enter this branch.
        later = next((item for item in mentions if item[0] > first), None)
        if later:
            connector = document.text[selected[0][1]:later[0]]
            if re.fullmatch(r"\s*(?:,|and|&|,\s*and)\s*", connector, re.I):
                selected.extend(item for item in mentions if item[0] == later[0])
        candidates = []
        for begin, end, surface, identities in selected:
            unique = {norm(item.title): item for item in identities}
            if len(unique) != 1:
                continue
            entity = next(iter(unique.values()))
            span_start = trigger.start()
            span_end = end
            candidates.append(Candidate(
                entity.title, document, span_start, span_end, document.text[span_start:span_end],
                f"TYPED_{predicate.upper()}_TRIGGER_AND_OBJECT_SPAN", f"UNIQUE_CLEAN_TITLE_ALIAS:{surface}", entity.title,
            ))
        return candidates

    def _entity_relation(self, document: Document, predicate: str) -> list[Candidate]:
        patterns = {
            "director": [r"\bdirected\s+(?:and\s+\w+\s+)?by\s+", r"\bdirector(?:\s+was|\s+is|:)\s+", r"\bfilm\s+of\s+director\s+"],
            "composer": [r"\b(?:music|score)\s+(?:was\s+|is\s+)?composed\s+by\s+", r"\bcomposed\s+by\s+", r"\bcomposer(?:\s+was|\s+is|:)\s+"],
            "performer": [r"\b(?:performed|sung|recorded)\s+by\s+"],
            "presenter": [r"\b(?:presented|hosted)\s+by\s+", r"\bpresenter(?:\s+was|\s+is|:)\s+"],
            "father": [r"\bfather(?:\s+was|\s+is|:)\s+", r"\b(?:son|daughter)\s+of\s+", r"\bonly\s+son\s+of(?:\s+the\s+composer)?\s+"],
            "mother": [r"\bmother(?:\s+was|\s+is|:)\s+"],
            "spouse": [
                r"\b(?:widow|widower)\s+of\s+",
                r"\b(?:his|her)\s+(?:current\s+)?(?:husband|wife|spouse)(?:\s+was|\s+is|:)\s+",
            ],
        }
        candidates: list[Candidate] = []
        for pattern in patterns[predicate]:
            for trigger in re.finditer(pattern, document.text, re.I):
                candidates.extend(self._entity_after(document, trigger, predicate))
        # Do not infer mother merely from being the second name in an ordered
        # parent pair.  The DEV audit showed that English text may list mother
        # first, and gender/order is not a strict relation entailment.
        return candidates

    @staticmethod
    def _candidate(document: Document, match: re.Match[str], value: str, predicate: str, basis: str) -> Candidate:
        return Candidate(value.strip(" \"'.,;:"), document, match.start(), match.end(), match.group(0),
                         f"TYPED_{predicate.upper()}_LEXICAL_ENTAILMENT", basis)

    def _date_relation(self, document: Document, predicate: str) -> list[Candidate]:
        output = []
        direct = rf"\b{'born' if predicate == 'date_of_birth' else 'died'}(?:\s+on)?\s+({DATE})"
        for match in re.finditer(direct, document.text, re.I):
            output.append(self._candidate(document, match, match.group(1), predicate, "EXPLICIT_BORN_DIED_DATE"))
        # Only a leading biographical parenthesis may be interpreted as a life
        # range; later work/office/film ranges such as (1965-1968) are rejected.
        lead = document.text[:260]
        title_match = next((m for alias in sorted(aliases(document.title), key=len, reverse=True)
                            if (m := alias_pattern(alias).search(lead))), None)
        if title_match:
            paren = re.search(r"\(([^()]{{3,180}})\)".format(), lead[title_match.end():])
            if paren and paren.start() <= 8:
                absolute_start = title_match.end() + paren.start()
                absolute_end = title_match.end() + paren.end()
                content = paren.group(1)
                parts = re.split(r"[–—]|\s+-\s+", content, maxsplit=1)
                if len(parts) == 2:
                    dates = [re.search(DATE, item, re.I) for item in parts]
                    if all(dates):
                        years = [int(re.search(r"(?:1[0-9]{3}|20[0-9]{2})", item.group(0)).group(0)) for item in dates]
                        if 5 <= years[1] - years[0] <= 120:
                            chosen = dates[0 if predicate == "date_of_birth" else 1].group(0)
                            output.append(Candidate(chosen, document, absolute_start, absolute_end,
                                                    document.text[absolute_start:absolute_end],
                                                    "LEADING_BIOGRAPHICAL_LIFE_RANGE", "LEAD_TITLE_ADJACENT_LIFE_RANGE"))
        return output

    def _place_relation(self, document: Document, predicate: str) -> list[Candidate]:
        output = []
        word = "born" if predicate == "place_of_birth" else "died"
        patterns = [
            rf"\b{word}(?:\s+on\s+{DATE})?\s+(?:in|at)\s+([A-ZÀ-Ž][^.;()]{{1,100}}?)(?=\s+(?:and\s+)?(?:died|was|became|on\s+(?:{DATE}))\b|[.;()]|$)",
        ]
        if predicate == "place_of_birth":
            patterns.append(rf"\bborn\s+on\s+((?:the\s+)?[A-ZÀ-Ž][^.;()]{{1,100}}?)\s+on\s+{DATE}")
        for pattern in patterns:
            for match in re.finditer(pattern, document.text, re.I):
                output.append(self._candidate(document, match, match.group(1), predicate, "EXPLICIT_BORN_DIED_LOCATION"))
        # Biography lead: Name (DATE, PLACE – DATE, PLACE).
        lead = document.text[:300]
        for match in re.finditer(rf"\(({DATE}),\s*([^–—()]{{2,100}}?)\s*[–—]", lead, re.I):
            if predicate == "place_of_birth":
                output.append(self._candidate(document, match, match.group(2), predicate, "LEADING_BIOGRAPHICAL_BIRTH_SEGMENT"))
        return output

    def _country_relation(self, document: Document) -> list[Candidate]:
        output = []
        demonyms = "|".join(sorted(map(re.escape, DEMONYM), key=len, reverse=True))
        occupations = (
            r"person|artist|actor|actress|director|writer|author|composer|politician|athlete|footballer|"
            r"musician|singer|scholar|theologian|professor|professional|player|hurdler|botanist|"
            r"musicologist|designer|officer|filmmaker|racer|lepidopterist|band|group"
        )
        patterns = [
            rf"\b(?:is|was)\s+(?:an?\s+)?(?:[A-Za-z-]+\s+){{0,2}}?({demonyms})[- ](?:born\s+)?(?:[A-Za-z-]+\s+){{0,2}}(?:{occupations})\b",
            rf"\b(?:is|was)\s+(?:an?\s+)?({demonyms})\s+(?:former\s+)?(?:[A-Za-z-]+\s+){{0,2}}(?:{occupations})\b",
            rf"\b({demonyms})\s+nationality\b",
            r"\b(?:citizen|national)\s+of\s+([A-ZÀ-Ž][A-Za-zÀ-ž .'-]{2,60})",
            r"\b(?:country of citizenship|nationality)(?:\s+was|\s+is|:)?\s+([A-ZÀ-Ž][A-Za-zÀ-ž .'-]{2,60})",
        ]
        for pattern in patterns:
            for match in re.finditer(pattern, document.text[:900], re.I):
                country = canonical_country(match.group(1))
                if country:
                    output.append(self._candidate(document, match, country, "country", "EXPLICIT_IDENTITY_OR_NATIONALITY_CONSTRUCTION"))
        location_patterns = [
            r"\b(?:village|town|city|river|stream|island|locality|settlement)\b[^.;]{0,100}?\b(?:in|of)\s+([A-ZÀ-Ž][A-Za-zÀ-ž .'-]{2,60})(?=[,.;]|$)",
            r"\blocated\s+in\s+([A-ZÀ-Ž][A-Za-zÀ-ž .'-]{2,60})(?=[,.;]|$)",
            r"\bin\s+the\s+U\.S\.\s+state\s+of\s+[A-ZÀ-Ž][A-Za-zÀ-ž .'-]{2,60}",
        ]
        for pattern in location_patterns:
            for match in re.finditer(pattern, document.text[:900], re.I):
                if "U.S." in match.group(0):
                    country = "United States"
                else:
                    country = canonical_country(match.group(1))
                if country:
                    output.append(self._candidate(document, match, country, "country", "EXPLICIT_GEOGRAPHIC_CONTAINMENT"))
        return output

    def _literal_relation(self, document: Document, predicate: str) -> list[Candidate]:
        if predicate in {"date_of_birth", "date_of_death"}:
            return self._date_relation(document, predicate)
        if predicate in {"place_of_birth", "place_of_death"}:
            return self._place_relation(document, predicate)
        if predicate == "country":
            return self._country_relation(document)
        output = []
        patterns = {
            "cause_of_death": [
                r"\b(?:died\s+(?:of|from)|cause of death(?:\s+was|\s+is|:))\s+([^.;]{2,100})",
                r"\bmortally\s+wounded\s+when\s+([^.;,]{2,80})",
            ],
            "educated_at": [r"\b(?:educated|studied)\s+at\s+([A-ZÀ-Ž][^.;()]{1,120})", r"\battended\s+([A-ZÀ-Ž][^.;()]{1,120})"],
        }
        for pattern in patterns.get(predicate, []):
            for match in re.finditer(pattern, document.text, re.I):
                output.append(self._candidate(document, match, match.group(1), predicate, "EXPLICIT_TYPED_RELATION_PHRASE"))
        return output

    def resolve(self, subject: str, predicate: str) -> Resolution:
        if predicate not in SUPPORTED_PREDICATES:
            return Resolution(None, "UNSUPPORTED_RELATION", rejection_reason=f"NO_STRICT_EXTRACTOR:{predicate}")
        subject_docs = self.subject_documents(subject)
        if not subject_docs:
            return Resolution(None, "NO_UNIQUE_SUBJECT_DOCUMENT", rejection_reason="SUBJECT_TITLE_NOT_EXACTLY_ALIASED")
        candidates = []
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
        bindings = {item["id"]: item["surface"] for item in ir.get("anchors", [])}
        unresolved = {item["id"]: item for item in ir.get("relation_atoms", [])}
        evidence, failures = [], {}
        while unresolved:
            progressed = False
            for atom_id, atom in list(unresolved.items()):
                if atom["subject"] not in bindings:
                    continue
                result = self.resolve(bindings[atom["subject"]], atom["predicate"])
                if result.value is None:
                    failures[atom_id] = {
                        "status": result.status, "subject": bindings[atom["subject"]],
                        "predicate": atom["predicate"], "rejection_reason": result.rejection_reason,
                        "candidates": [candidate.provenance() | {"value": candidate.value} for candidate in result.candidates],
                    }
                    continue
                bindings[atom["object"]] = result.value
                chosen = result.candidates[0]
                evidence.append({
                    "atom_id": atom_id, "subject": bindings[atom["subject"]], "predicate": atom["predicate"],
                    "object": result.value, "direction": atom.get("direction", "FORWARD"),
                    "status": result.status, **chosen.provenance(),
                })
                failures.pop(atom_id, None)
                del unresolved[atom_id]
                progressed = True
            if not progressed:
                break
        outcome = None
        branch_values: list[str] = []
        if not unresolved and ir.get("comparisons"):
            comp = ir["comparisons"][0]
            branch_values = [bindings.get(item, "") for item in comp.get("inputs", [])]
            if len(branch_values) == 2 and all(branch_values):
                if comp.get("operator") == "EQUAL":
                    outcome = "yes" if norm(branch_values[0]) == norm(branch_values[1]) else "no"
                elif comp.get("operator") in {"ARGMIN", "ARGMAX"}:
                    values = [self._temporal_key(item) for item in branch_values]
                    if all(item is not None for item in values) and values[0] != values[1]:
                        winner = 0 if (values[0] < values[1]) == (comp["operator"] == "ARGMIN") else 1
                        outcome = ir["anchors"][winner]["surface"]
        elif not unresolved and ir.get("projection") and ir["projection"].get("variable") in bindings:
            outcome = bindings[ir["projection"]["variable"]]
        strict = bool(
            outcome is not None and not unresolved and len(evidence) == len(ir.get("relation_atoms", []))
            and all(item.get("evidence_span") and item.get("source_title")
                    and item.get("span_end", 0) > item.get("span_start", -1)
                    and item.get("source_text_sha256") for item in evidence)
        )
        return {
            "outcome": outcome if strict else None,
            "candidate_outcome": outcome if outcome is not None and not strict else None,
            "bindings": bindings, "evidence": evidence, "unresolved_atoms": sorted(unresolved),
            "failures": failures, "branch_values": branch_values,
            "status": "REFERENCE_CONFIRMED" if strict else next(iter(failures.values()), {}).get("status", "REFERENCE_CANDIDATE_UNVERIFIED"),
            "strict_reference_confirmed": strict, "resolver_version": VERSION,
            "runtime_gold_access": False, "runtime_support_label_access": False,
        }

    @staticmethod
    def _temporal_key(value: str) -> tuple[int, int, int] | None:
        text = value.strip().replace(",", "")
        for fmt in ("%d %B %Y", "%B %d %Y", "%Y"):
            try:
                parsed = datetime.strptime(text, fmt)
                return parsed.year, parsed.month, parsed.day
            except ValueError:
                pass
        return None

