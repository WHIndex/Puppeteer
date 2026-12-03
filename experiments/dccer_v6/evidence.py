from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime
import re
import unicodedata
from typing import Any, Iterable, Mapping

from experiments.dccer_cross_dataset_generalization.unified_query_ir import Operation, UnifiedQueryIR

VERSION = "dccer-v6-observable-evidence-resolver-v1-20261130"

_DEMONYM = {
    "american": "United States", "french": "France", "kenyan": "Kenya", "german": "Germany",
    "italian": "Italy", "spanish": "Spain", "british": "United Kingdom", "english": "United Kingdom",
    "algerian": "Algeria", "russian": "Russia", "iranian": "Iran", "lithuanian": "Lithuania",
    "canadian": "Canada", "norwegian": "Norway", "swedish": "Sweden", "dutch": "Netherlands",
    "belgian": "Belgium", "brazilian": "Brazil", "mexican": "Mexico", "indian": "India",
    "japanese": "Japan", "chinese": "China", "polish": "Poland", "greek": "Greece",
    "eritrean": "Eritrea", "syrian": "Syria", "ukrainian": "Ukraine", "ecuadorian": "Ecuador",
}
_COUNTRIES = sorted(set(_DEMONYM.values()) | {"Australia", "Austria", "Belarus", "Ireland", "Portugal", "Turkey", "Israel", "South Africa", "New Zealand"}, key=len, reverse=True)


def norm(value: Any) -> str:
    text = unicodedata.normalize("NFKD", str(value)).casefold()
    return re.sub(r"[^a-z0-9]+", " ", text).strip()


def visible_documents(raw: Mapping[str, Any], dataset: str) -> list[dict[str, str]]:
    """Return clean text without support/decomposition labels or answers."""
    docs: list[dict[str, str]] = []
    if dataset in {"2WikiMultiHopQA", "HotpotQA"}:
        context = raw.get("context", {})
        for title, sentences in zip(context.get("title", []), context.get("sentences", [])):
            docs.append({"title": str(title), "text": " ".join(map(str, sentences))})
    elif dataset == "MuSiQue":
        for item in raw.get("paragraphs", []):
            # Deliberately omit is_supporting and paragraph_support_idx.
            docs.append({"title": str(item.get("title", "")), "text": str(item.get("paragraph_text", ""))})
    return docs


_MONTH = r"January|February|March|April|May|June|July|August|September|October|November|December"


def scalar(value: str | None) -> float | None:
    if value is None: return None
    # Dates compare by year; ordinary numeric comparisons accept any scalar.
    year = re.search(r"(?<!\d)(1[0-9]{3}|20[0-9]{2})(?!\d)", value)
    if year: return float(year.group(1))
    number = re.fullmatch(r"\s*[-+]?([0-9]+(?:\.[0-9]+)?)\s*", value.replace(",", ""))
    return float(number.group(1)) if number else None


@dataclass
class Resolution:
    value: str | None
    source_title: str = ""
    evidence_span: str = ""
    confidence: float = 0.0


class ObservableEvidenceResolver:
    """Conservative resolver over all visible clean documents.

    It never receives benchmark support flags or an answer.  Ambiguous matches
    return None instead of being silently converted into a reference outcome.
    """

    def __init__(self, documents: Iterable[Mapping[str, str]]):
        self.docs = [{"title": str(x.get("title", "")), "text": str(x.get("text", ""))} for x in documents]
        self.by_title: dict[str, list[dict[str, str]]] = {}
        for doc in self.docs: self.by_title.setdefault(norm(doc["title"]), []).append(doc)

    def _docs_for(self, subject: str) -> list[dict[str, str]]:
        key = norm(subject)
        exact = self.by_title.get(key, [])
        if exact: return exact
        return [d for d in self.docs if key and key in norm(d["title"])]

    def resolve(self, subject: str, predicate: str) -> Resolution:
        docs = self._docs_for(subject)
        if predicate == "country":
            subject_tokens = set(norm(subject).split())
            for demonym, country in _DEMONYM.items():
                if demonym in subject_tokens: return Resolution(country, "SUBJECT_SURFACE", demonym, .70)
        if not docs: return Resolution(None)
        patterns: dict[str, tuple[str, ...]] = {
            "director": (r"(?:directed by|director(?: was| is|:))\s+([A-ZÀ-Ž][^.;,()]{2,80})",),
            "composer": (r"(?:composed by|composer(?: was| is|:))\s+([A-ZÀ-Ž][^.;,()]{2,80})",),
            "author": (r"(?:written by|author(?: was| is|:))\s+([A-ZÀ-Ž][^.;,()]{2,80})",),
            "performer": (r"(?:performed by|sung by|recorded by)\s+([A-ZÀ-Ž][^.;,()]{2,80})",),
            "date_of_birth": (rf"(?:born (?:on )?)((?:{_MONTH})\s+\d{{1,2}},?\s+\d{{4}}|\d{{1,2}}\s+(?:{_MONTH})\s+\d{{4}}|\d{{4}})",),
            "date_of_death": (rf"(?:died (?:on )?)((?:{_MONTH})\s+\d{{1,2}},?\s+\d{{4}}|\d{{1,2}}\s+(?:{_MONTH})\s+\d{{4}}|\d{{4}})",),
            "publication_date": (rf"(?:released|published|premiered|opened)(?: on| in)?\s+((?:{_MONTH})\s+\d{{1,2}},?\s+\d{{4}}|\d{{1,2}}\s+(?:{_MONTH})\s+\d{{4}}|\d{{4}})",),
            "place_of_birth": (r"born in ([A-ZÀ-Ž][^.;,()]{2,70})",),
            "place_of_death": (r"died in ([A-ZÀ-Ž][^.;,()]{2,70})",),
            "country": (
                r"(?:citizen|national) of ([A-ZÀ-Ž][^.;,()]{2,60})",
                r"(?:country of citizenship|nationality)(?: is|:)?\s+([A-ZÀ-Ž][^.;,()]{2,60})",
                r"\b(?:was|is) an? ([A-ZÀ-Ž][A-Za-zÀ-ž-]{2,30})(?: former| film| television| politician| actor| actress| director| writer| composer| football| professional| painter| author)",
            ),
            "location": (r"(?:located|situated|based) in ([A-ZÀ-Ž][^.;()]{2,70})", r"\bis (?:a|an|the) .+? in ([A-ZÀ-Ž][^.;()]{2,70})"),
            "population": (r"population (?:of|was|is)\s+([\d,]+)",),
        }
        matches: list[Resolution] = []
        for doc in docs:
            text = doc["text"]
            for pattern in patterns.get(predicate, ()):
                for match in re.finditer(pattern, text, re.I):
                    value = match.group(1).strip(" \"'.,;:")
                    if value: matches.append(Resolution(value, doc["title"], match.group(0), .82))
            if predicate in {"date_of_birth", "date_of_death"} and not matches:
                # Common biography lead: Name (1901–1978).  First/second year
                # correspond to birth/death; this is visible text, not gold.
                years = re.findall(r"(?<!\d)(1[0-9]{3}|20[0-9]{2})(?!\d)", text[:240])
                index = 0 if predicate == "date_of_birth" else 1
                if len(years) > index: matches.append(Resolution(years[index], doc["title"], text[:240], .72))
            if predicate == "place_of_birth" and not matches:
                born = re.search(r"\bborn(?:\s+\d{1,2}\s+(?:January|February|March|April|May|June|July|August|September|October|November|December)\s+\d{4})?\s+in\s+([A-ZÀ-Ž][^.;,()]{2,70})", text, re.I)
                if born: matches.append(Resolution(born.group(1).strip(), doc["title"], born.group(0), .80))
            if predicate in {"country", "location"} and not matches:
                first = text[:600]
                countries = [country for country in _COUNTRIES if re.search(rf"\b{re.escape(country)}\b", first, re.I)]
                if len(set(countries)) == 1: matches.append(Resolution(countries[0], doc["title"], first, .68))
        values: dict[str, Resolution] = {}
        for item in matches: values.setdefault(norm(item.value), item)
        return next(iter(values.values())) if len(values) == 1 else Resolution(None)

    def execute(self, ir: UnifiedQueryIR) -> dict[str, Any]:
        bindings = {a.id: a.surface for a in ir.anchors}
        evidence: list[dict[str, Any]] = []
        unresolved = {a.id: a for a in ir.relation_atoms}
        progress = True
        while progress and unresolved:
            progress = False
            for atom_id, atom in list(unresolved.items()):
                if atom.subject not in bindings: continue
                result = self.resolve(bindings[atom.subject], atom.predicate)
                if result.value is None: continue
                bindings[atom.object] = result.value
                evidence.append({"atom_id": atom.id, "subject": bindings[atom.subject], "predicate": atom.predicate,
                                 "object": result.value, "source_title": result.source_title,
                                 "evidence_span": result.evidence_span, "confidence": result.confidence})
                del unresolved[atom_id]; progress = True
        outcome: str | None = None
        branch_values: list[str] = []
        if ir.comparisons:
            comp = ir.comparisons[0]
            branch_values = [bindings.get(x, "") for x in comp.inputs]
            if len(branch_values) == 2 and all(branch_values):
                if comp.operator == "EQUAL": outcome = "yes" if norm(branch_values[0]) == norm(branch_values[1]) else "no"
                elif comp.operator in {"ARGMIN", "ARGMAX"}:
                    nums = [scalar(x) for x in branch_values]
                    if all(x is not None for x in nums) and nums[0] != nums[1]:
                        winner = 0 if (nums[0] < nums[1]) == (comp.operator == "ARGMIN") else 1
                        outcome = ir.anchors[winner].surface
        return {"outcome": outcome, "bindings": bindings, "evidence": evidence,
                "unresolved_atoms": sorted(unresolved), "branch_values": branch_values,
                "resolver_version": VERSION, "gold_access": False}

