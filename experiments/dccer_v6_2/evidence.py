from __future__ import annotations

from dataclasses import dataclass, field
import re
import unicodedata
from typing import Any, Iterable, Mapping

from experiments.dccer_cross_dataset_generalization.unified_query_ir import UnifiedQueryIR
from experiments.dccer_v6.evidence import visible_documents

VERSION = "dccer-v6.2-directional-evidence-resolver-v1-20261130"

_DEMONYM = {
    "american": "United States", "french": "France", "kenyan": "Kenya",
    "german": "Germany", "italian": "Italy", "spanish": "Spain",
    "british": "United Kingdom", "english": "United Kingdom",
    "algerian": "Algeria", "russian": "Russia", "iranian": "Iran",
    "lithuanian": "Lithuania", "canadian": "Canada", "norwegian": "Norway",
    "swedish": "Sweden", "dutch": "Netherlands", "belgian": "Belgium",
    "brazilian": "Brazil", "mexican": "Mexico", "indian": "India",
    "japanese": "Japan", "chinese": "China", "polish": "Poland",
    "greek": "Greece", "eritrean": "Eritrea", "syrian": "Syria",
    "ukrainian": "Ukraine", "ecuadorian": "Ecuador", "danish": "Denmark",
    "finnish": "Finland", "australian": "Australia", "austrian": "Austria",
    "irish": "Ireland", "portuguese": "Portugal", "turkish": "Turkey",
    "israeli": "Israel", "new zealander": "New Zealand",
}
_COUNTRIES = set(_DEMONYM.values()) | {
    "Argentina", "Belarus", "Bolivia", "Chile", "Colombia", "Croatia",
    "Cuba", "Czech Republic", "Egypt", "Estonia", "Hungary", "Iceland",
    "Indonesia", "Iraq", "Lebanon", "Malaysia", "Morocco", "Pakistan",
    "Peru", "Philippines", "Romania", "Serbia", "Slovakia", "Slovenia",
    "South Africa", "South Korea", "Switzerland", "Thailand", "Venezuela",
}
_MONTH = r"January|February|March|April|May|June|July|August|September|October|November|December"
_DATE = rf"(?:{_MONTH})\s+\d{{1,2}},?\s+\d{{4}}|\d{{1,2}}\s+(?:{_MONTH})\s+\d{{4}}|(?:1[0-9]{{3}}|20[0-9]{{2}})"
_PERSON_STOP = r"(?=\s+(?:and\s+(?:starring|featuring|produced|written|composed|performed|directed)\b)|[.;,()]|$)"


def norm(value: Any) -> str:
    text = unicodedata.normalize("NFKD", str(value)).casefold()
    return re.sub(r"[^a-z0-9]+", " ", text).strip()


def scalar(value: str | None) -> float | None:
    if value is None:
        return None
    year = re.search(r"(?<!\d)(1[0-9]{3}|20[0-9]{2})(?!\d)", value)
    if year:
        return float(year.group(1))
    number = re.fullmatch(r"\s*[-+]?([0-9]+(?:\.[0-9]+)?)\s*", value.replace(",", ""))
    return float(number.group(1)) if number else None


def _title_aliases(value: str) -> set[str]:
    aliases = {norm(value)}
    stripped = re.sub(r"\s*\([^)]*(?:film|song|album|book|person|director|actor|disambiguation|\d{4})[^)]*\)\s*$", "", value, flags=re.I)
    aliases.add(norm(stripped))
    aliases.discard("")
    return aliases


def _valid_value(predicate: str, value: str) -> bool:
    value = value.strip()
    if not value or len(value) > 120:
        return False
    if predicate in {"date_of_birth", "date_of_death", "publication_date"}:
        return bool(re.fullmatch(_DATE, value, re.I))
    if predicate == "country":
        return value in _COUNTRIES
    if predicate in {"director", "composer", "performer", "author", "presenter", "producer",
                     "father", "mother", "spouse", "sibling", "stepchild", "uncle",
                     "father_in_law", "mother_in_law", "child", "office_holder", "president"}:
        bad = re.search(r"\b(?:starring|featuring|produced|directed|former|director|actor|film|television|and uncle had)\b", value, re.I)
        return not bad and value[0].isupper() and bool(re.search(r"[A-Za-zÀ-ž]", value))
    if predicate in {"population", "duration", "household_count"}:
        return scalar(value) is not None
    return bool(re.search(r"[A-Za-zÀ-ž0-9]", value))


@dataclass
class Resolution:
    value: str | None
    source_title: str = ""
    evidence_span: str = ""
    confidence: float = 0.0
    status: str = "NOT_FOUND"
    alternatives: list[str] = field(default_factory=list)


class ObservableEvidenceResolver:
    """Direction-aware conservative resolver over clean observable documents."""

    def __init__(self, documents: Iterable[Mapping[str, str]]):
        self.docs = [{"title": str(x.get("title", "")), "text": str(x.get("text", ""))} for x in documents]
        self.by_alias: dict[str, list[dict[str, str]]] = {}
        for doc in self.docs:
            for alias in _title_aliases(doc["title"]):
                self.by_alias.setdefault(alias, []).append(doc)

    def _docs_for(self, subject: str) -> list[dict[str, str]]:
        candidates: dict[str, dict[str, str]] = {}
        for alias in _title_aliases(subject):
            for doc in self.by_alias.get(alias, []):
                candidates[doc["title"]] = doc
        if candidates:
            return list(candidates.values())
        # Do not bind an intermediate entity merely because its name appears
        # in another entity's paragraph; that previously caused the next hop
        # to execute against the predecessor document.
        return []

    @staticmethod
    def _patterns(predicate: str) -> tuple[str, ...]:
        people = {
            "director": (rf"(?:directed by|director(?: was| is|:))\s+([A-ZÀ-Ž][^.;,()]{{1,100}}?){_PERSON_STOP}",),
            "composer": (rf"(?:composed by|music by|composer(?: was| is|:))\s+([A-ZÀ-Ž][^.;,()]{{1,100}}?){_PERSON_STOP}",),
            "performer": (rf"(?:performed by|sung by|recorded by|starring)\s+([A-ZÀ-Ž][^.;,()]{{1,100}}?){_PERSON_STOP}",),
            "author": (rf"(?:written by|authored by|author(?: was| is|:))\s+([A-ZÀ-Ž][^.;,()]{{1,100}}?){_PERSON_STOP}",),
            "presenter": (rf"(?:presented|hosted) by\s+([A-ZÀ-Ž][^.;,()]{{1,100}}?){_PERSON_STOP}",),
            "producer": (rf"(?:produced by|producer(?: was| is|:))\s+([A-ZÀ-Ž][^.;,()]{{1,100}}?){_PERSON_STOP}",),
            "father": (
                rf"father(?: was| is|:)?\s+([A-ZÀ-Ž][^.;,()]{{1,100}}?){_PERSON_STOP}",
                r"\b(?:son|daughter)\b of\s+([A-ZÀ-Ž][^.;,()]{1,100}?)(?=\s*,?\s+and\s+)",
            ),
            "mother": (rf"(?:mother(?: was| is|:))\s+([A-ZÀ-Ž][^.;,()]{{1,100}}?){_PERSON_STOP}",),
            "spouse": (rf"(?:married to|husband(?: was| is|:)|wife(?: was| is|:)|spouse(?: was| is|:))\s+([A-ZÀ-Ž][^.;,()]{{1,100}}?){_PERSON_STOP}",),
            "stepchild": (rf"(?:stepchild(?: was| is|:)|stepfather of|stepmother of)\s+([A-ZÀ-Ž][^.;,()]{{1,100}}?){_PERSON_STOP}",),
            "child": (
                rf"(?:son|daughter|child)(?: was| is|:)?\s+([A-ZÀ-Ž][^.;,()]{{1,100}}?){_PERSON_STOP}",
                rf"(?:children include|children were|children are)\s+([A-ZÀ-Ž][^.;,()]{{1,100}}?){_PERSON_STOP}",
            ),
            "father_in_law": (rf"father-in-law(?: was| is|:)?\s+([A-ZÀ-Ž][^.;,()]{{1,100}}?){_PERSON_STOP}",),
            "mother_in_law": (rf"mother-in-law(?: was| is|:)?\s+([A-ZÀ-Ž][^.;,()]{{1,100}}?){_PERSON_STOP}",),
        }
        if predicate in people:
            return people[predicate]
        return {
            "date_of_birth": (rf"\bborn(?: on)?\s+({_DATE})",),
            "date_of_death": (rf"\bdied(?: on)?\s+({_DATE})",),
            "publication_date": (rf"\b(?:released|published|premiered|opened)(?: on| in)?\s+({_DATE})",),
            "place_of_birth": (r"\bborn(?:\s+on\s+[^,.;]+)?\s+in\s+([A-ZÀ-Ž][^.;()]{1,100}?)(?=\s*,?\s+and\s+(?:died|was|became)\b|[.;()]|$)",),
            "place_of_death": (r"\bdied(?:\s+on\s+[^,.;]+)?\s+in\s+([A-ZÀ-Ž][^.;()]{1,100}?)(?=[.;()]|$)",),
            "place_of_burial": (r"\b(?:buried|interred)(?:\s+at|\s+in)?\s+([A-ZÀ-Ž][^.;()]{1,100})",),
            "cause_of_death": (r"\b(?:died of|died from|cause of death(?: was| is|:))\s+([^.;]{2,100})",),
            "educated_at": (r"\b(?:educated at|studied at|attended)\s+([A-ZÀ-Ž][^.;()]{1,120})",),
            "country": (
                r"\b(?:citizen|national) of\s+([A-ZÀ-Ž][A-Za-zÀ-ž .'-]{2,60})",
                r"\b(?:country of citizenship|nationality)(?: was| is|:)?\s+([A-ZÀ-Ž][A-Za-zÀ-ž .'-]{2,60})",
            ),
            "location": (r"\b(?:located|situated|based) in\s+([A-ZÀ-Ž][^.;()]{1,100})",),
            "population": (r"\bpopulation(?: of| was| is|:)?\s+([\d,]+)",),
            "duration": (r"\b(?:running time|duration)(?: was| is|:)?\s+([\d,.]+)",),
            "award_received": (r"\b(?:won|received|awarded)\s+(?:the\s+)?([A-ZÀ-Ž][^.;()]{1,100})",),
        }.get(predicate, ())

    def resolve(self, subject: str, predicate: str) -> Resolution:
        docs = self._docs_for(subject)
        if not docs:
            return Resolution(None, status="NO_SUBJECT_DOCUMENT")
        matches: list[Resolution] = []
        for doc in docs:
            text = doc["text"]
            if predicate == "country":
                lead = text[:700]
                # A demonym is a nationality only in a grammatical identity
                # construction, not when it appears as a language, degree, or
                # unrelated place mention elsewhere in the paragraph.
                demonyms = "|".join(sorted(map(re.escape, _DEMONYM), key=len, reverse=True))
                identity = re.search(
                    rf"\b(?:is|was)\s+(?:an?\s+)?(?:[A-Za-z-]+\s+){{0,3}}?({demonyms})\s+"
                    r"(?:(?:film|television|installation|visual|professional)\s+)?"
                    r"(?:person|film|artist|actor|actress|director|writer|author|composer|politician|"
                    r"athlete|footballer|musician|singer|scholar|theologian|professor|professional)\b",
                    lead, re.I,
                )
                born_identity = re.search(rf"\b({demonyms})-born\b", lead, re.I)
                if born_identity:
                    key = born_identity.group(1).casefold()
                    matches.append(Resolution(_DEMONYM[key], doc["title"], born_identity.group(0), .94, "FOUND"))
                elif identity:
                    key = identity.group(1).casefold()
                    matches.append(Resolution(_DEMONYM[key], doc["title"], identity.group(0), .90, "FOUND"))
                else:
                    named = [country for country in _COUNTRIES if re.search(rf"\b{re.escape(country)}\b", lead, re.I)]
                    if len(set(named)) == 1:
                        country = next(iter(set(named)))
                        matches.append(Resolution(country, doc["title"], lead, .72, "FOUND"))
            for pattern in self._patterns(predicate):
                for match in re.finditer(pattern, text, re.I):
                    value = match.group(1).strip(" \"'.,;:")
                    if predicate == "country":
                        key = value.casefold()
                        value = _DEMONYM.get(key, next((c for c in _COUNTRIES if c.casefold() == key), value))
                    if _valid_value(predicate, value):
                        matches.append(Resolution(value, doc["title"], match.group(0), .88, "FOUND"))
            if predicate in {"date_of_birth", "date_of_death"}:
                # Require a true parenthesized life range.  Preserve the full
                # date when present instead of reducing every value to a year.
                for paren in re.finditer(r"\(([^()]{3,180})\)", text[:350]):
                    parts = re.split(r"[–—]|\s+-\s+", paren.group(1), maxsplit=1)
                    if len(parts) != 2:
                        continue
                    dates = [re.search(_DATE, part, re.I) for part in parts]
                    if all(dates):
                        value = dates[0 if predicate == "date_of_birth" else 1].group(0)
                        matches.append(Resolution(value, doc["title"], paren.group(0), .86, "FOUND"))
                        break
        values: dict[str, Resolution] = {}
        for item in matches:
            values.setdefault(norm(item.value), item)
        if len(values) == 1:
            return next(iter(values.values()))
        if len(values) > 1:
            return Resolution(None, status="AMBIGUOUS", alternatives=sorted(x.value or "" for x in values.values()))
        return Resolution(None, status="RELATION_NOT_EXTRACTED")

    def execute(self, ir: UnifiedQueryIR) -> dict[str, Any]:
        bindings = {a.id: a.surface for a in ir.anchors}
        evidence: list[dict[str, Any]] = []
        unresolved = {a.id: a for a in ir.relation_atoms}
        failures: dict[str, dict[str, Any]] = {}
        progress = True
        while progress and unresolved:
            progress = False
            for atom_id, atom in list(unresolved.items()):
                if atom.subject not in bindings:
                    continue
                result = self.resolve(bindings[atom.subject], atom.predicate)
                if result.value is None:
                    failures[atom.id] = {"status": result.status, "subject": bindings[atom.subject],
                                         "predicate": atom.predicate, "alternatives": result.alternatives}
                    continue
                bindings[atom.object] = result.value
                evidence.append({"atom_id": atom.id, "subject": bindings[atom.subject],
                                 "predicate": atom.predicate, "object": result.value,
                                 "source_title": result.source_title, "evidence_span": result.evidence_span,
                                 "confidence": result.confidence})
                failures.pop(atom.id, None)
                del unresolved[atom_id]
                progress = True
        outcome: str | None = None
        branch_values: list[str] = []
        execution_status = "UNRESOLVED"
        if not unresolved and ir.comparisons:
            comp = ir.comparisons[0]
            branch_values = [bindings.get(x, "") for x in comp.inputs]
            if len(branch_values) == 2 and all(branch_values):
                if comp.operator == "EQUAL":
                    outcome = "yes" if norm(branch_values[0]) == norm(branch_values[1]) else "no"
                elif comp.operator in {"ARGMIN", "ARGMAX"}:
                    nums = [scalar(x) for x in branch_values]
                    if all(x is not None for x in nums) and nums[0] != nums[1]:
                        winner = 0 if (nums[0] < nums[1]) == (comp.operator == "ARGMIN") else 1
                        outcome = ir.anchors[winner].surface
                    else:
                        execution_status = "AMBIGUOUS"
        elif not unresolved and ir.projection and ir.projection.variable in bindings:
            # V6.2 fix: an ordinary complete chain must write its projected
            # binding back to the observable reference outcome.
            outcome = bindings[ir.projection.variable]
        if outcome is not None:
            execution_status = "REFERENCE_CONFIRMED"
        elif any(x.get("status") == "AMBIGUOUS" for x in failures.values()):
            execution_status = "AMBIGUOUS"
        elif failures:
            execution_status = next(iter(failures.values()))["status"]
        return {
            "outcome": outcome, "bindings": bindings, "evidence": evidence,
            "unresolved_atoms": sorted(unresolved), "branch_values": branch_values,
            "failures": failures, "status": execution_status,
            "resolver_version": VERSION, "gold_access": False,
        }

