from __future__ import annotations

import hashlib
import re
from dataclasses import dataclass, asdict

from experiments.native_v2_provenance_dependency.algorithm import norm, similarity

from .ontology import answer_types, canonical_predicate


@dataclass(frozen=True)
class TypeDecision:
    entity_type: str
    confidence: float
    evidence: str
    uncertain: bool

    def json(self) -> dict:
        return asdict(self)


COUNTRY_NAMES = {
    "afghanistan", "albania", "algeria", "andorra", "angola", "argentina", "armenia",
    "australia", "austria", "azerbaijan", "bahamas", "bahrain", "bangladesh", "barbados",
    "belarus", "belgium", "belize", "benin", "bhutan", "bolivia", "bosnia and herzegovina",
    "botswana", "brazil", "brunei", "bulgaria", "burkina faso", "burundi", "cambodia",
    "cameroon", "canada", "chad", "chile", "china", "colombia", "costa rica", "croatia",
    "cuba", "cyprus", "czech republic", "czechia", "denmark", "dominican republic",
    "ecuador", "egypt", "el salvador", "eritrea", "estonia", "ethiopia", "finland",
    "france", "gabon", "gambia", "georgia", "germany", "ghana", "greece", "guatemala",
    "guinea", "guyana", "haiti", "honduras", "hungary", "iceland", "india", "indonesia",
    "iran", "iraq", "ireland", "israel", "italy", "jamaica", "japan", "jordan",
    "kazakhstan", "kenya", "kuwait", "kyrgyzstan", "laos", "latvia", "lebanon", "liberia",
    "libya", "liechtenstein", "lithuania", "luxembourg", "madagascar", "malawi", "malaysia",
    "maldives", "mali", "malta", "mauritania", "mauritius", "mexico", "moldova", "monaco",
    "mongolia", "montenegro", "morocco", "mozambique", "myanmar", "burma", "namibia",
    "nepal", "netherlands", "new zealand", "nicaragua", "niger", "nigeria", "north korea",
    "north macedonia", "norway", "oman", "pakistan", "panama", "paraguay", "peru",
    "philippines", "poland", "portugal", "qatar", "romania", "russia", "rwanda",
    "saudi arabia", "senegal", "serbia", "singapore", "slovakia", "slovenia", "somalia",
    "south africa", "south korea", "spain", "sri lanka", "sudan", "suriname", "sweden",
    "switzerland", "syria", "taiwan", "tajikistan", "tanzania", "thailand", "togo",
    "tunisia", "turkey", "turkmenistan", "uganda", "ukraine", "united arab emirates",
    "united kingdom", "united states", "uruguay", "uzbekistan", "venezuela", "vietnam",
    "yemen", "zambia", "zimbabwe", "soviet union", "yugoslavia",
}

COUNTRY_DEMONYMS = {
    "american", "australian", "austrian", "algerian", "argentine", "argentinian",
    "belgian", "bosnian", "brazilian", "british", "bulgarian", "canadian", "chilean",
    "chinese", "colombian", "croatian", "cuban", "czech", "danish", "dutch", "egyptian",
    "english", "estonian", "finnish", "french", "georgian", "german", "greek", "hungarian",
    "icelandic", "indian", "indonesian", "iran", "iranian", "iraqi", "irish", "israeli",
    "italian", "japanese", "kenyan", "korean", "latvian", "lebanese", "lithuanian",
    "mexican", "moroccan", "new zealand", "nigerian", "norwegian", "pakistani", "peruvian",
    "polish", "portuguese", "romanian", "russian", "scottish", "serbian", "slovak",
    "slovenian", "south african", "spanish", "swedish", "swiss", "syrian", "thai",
    "turkish", "ukrainian", "uruguayan", "venezuelan", "vietnamese", "welsh", "yugoslav",
    "burmese", "soviet",
}
COUNTRY_WORDS = COUNTRY_NAMES | COUNTRY_DEMONYMS

TEMPORAL_RELATIONS = {"date_of_birth", "date_of_death", "publication_date", "inception"}
PERSON_RELATIONS = {"father", "mother", "child", "spouse", "sibling", "director", "composer", "author", "founder"}
_MONTH = r"(?:Jan(?:uary)?|Feb(?:ruary)?|Mar(?:ch)?|Apr(?:il)?|May|Jun(?:e)?|Jul(?:y)?|Aug(?:ust)?|Sep(?:tember)?|Oct(?:ober)?|Nov(?:ember)?|Dec(?:ember)?)"
_EXACT_DATE = rf"(?:\d{{1,2}}\s+{_MONTH}\s+\d{{4}}|{_MONTH}\s+\d{{1,2}},?\s+\d{{4}})"


def normalize_entity_surface(entity: str, relation: str = "") -> str:
    """Conservative normalization; never invents an entity absent from the source span."""
    value = re.sub(r"\s+", " ", str(entity)).strip(" ,;:()[]\"'")
    value = re.sub(r"[-–—]\s*$", "", value).strip()
    relation = canonical_predicate(relation)
    if relation in PERSON_RELATIONS:
        value = re.sub(r"^(?:and\s+)?(?:starring|featuring)\s+", "", value, flags=re.I)
        value = re.split(
            r"\s+and\s+(?:starring|featuring|lyrics\s+by|music\s+by|written\s+by|produced\s+by)\s+",
            value, maxsplit=1, flags=re.I,
        )[0]
        value = re.sub(
            r"^(?:[A-Za-z-]+\s+)?(?:neorealist|filmmaker|actor|actress|director|writer|composer|artist|politician|producer|pianist|singer)\s+",
            "", value, flags=re.I,
        )
    return value.strip(" ,;:()[]\"'")


def entity_surface_valid(entity: str) -> tuple[bool, str]:
    value = str(entity).strip()
    if not value:
        return False, "EMPTY_ENTITY"
    if len(value) > 100 or len(value.split()) > 12:
        return False, "ENTITY_SURFACE_TOO_LONG"
    if re.match(r"^(?:and|or|with|starring|featuring|written|produced)\b", value, re.I):
        return False, "ENTITY_SURFACE_CONNECTOR_FRAGMENT"
    if value.count("(") != value.count(")"):
        return False, "ENTITY_SURFACE_UNBALANCED_PARENTHESES"
    return True, "ENTITY_SURFACE_OK"


def classify_entity(entity: str, source_relation: list | tuple | None = None,
                    source_kind: str = "", source_text: str = "") -> TypeDecision:
    relation = canonical_predicate(str(source_relation[1])) if source_relation and len(source_relation) >= 3 else ""
    value = normalize_entity_surface(entity, relation)
    n = norm(value)
    surface_ok, surface_reason = entity_surface_valid(value)
    if not surface_ok:
        return TypeDecision("UNKNOWN", 0.0, surface_reason, True)
    if re.fullmatch(r"(?:18|19|20)\d{2}", value):
        if relation and relation not in TEMPORAL_RELATIONS:
            return TypeDecision("UNKNOWN", 0.2, "YEAR_CONFLICTS_WITH_SOURCE_RELATION", True)
        return TypeDecision("YEAR", 1.0, "FOUR_DIGIT_YEAR", False)
    if re.fullmatch(rf"(?:{_EXACT_DATE}|(?:18|19|20)\d{{2}})\s*[–—-]\s*(?:present|{_EXACT_DATE}|(?:18|19|20)\d{{2}})", value, re.I):
        return TypeDecision("DATE_RANGE", 1.0, "EXPLICIT_RANGE", False)
    if re.fullmatch(_EXACT_DATE, value, re.I):
        if relation and relation not in TEMPORAL_RELATIONS:
            return TypeDecision("UNKNOWN", 0.2, "DATE_CONFLICTS_WITH_SOURCE_RELATION", True)
        return TypeDecision("EXACT_DATE", 1.0, "MONTH_AND_YEAR", False)
    if re.fullmatch(r"[-+]?\d+(?:[.,]\d+)?", value):
        return TypeDecision("NUMBER", 0.98, "NUMERIC_LITERAL", False)
    if n in COUNTRY_WORDS:
        if relation in {"place_of_birth", "place_of_death", "place_of_burial"} and n in COUNTRY_DEMONYMS:
            return TypeDecision("UNKNOWN", 0.2, "DEMONYM_CONFLICTS_WITH_PLACE_RELATION", True)
        confidence = 1.0 if relation == "country" else 0.92
        evidence = "COUNTRY_NAME" if n in COUNTRY_NAMES else "COUNTRY_DEMONYM"
        return TypeDecision("COUNTRY", confidence, evidence, False)
    if relation == "country":
        return TypeDecision("UNKNOWN", 0.2, "COUNTRY_RELATION_WITHOUT_COUNTRY_EVIDENCE", True)
    if relation in {"place_of_birth", "place_of_death", "place_of_burial"}:
        lower = norm(source_text + " " + value)
        if any(word in lower for word in (" city ", " town ", " municipality ")):
            return TypeDecision("CITY", 0.78, "LOCATION_RELATION+CITY_CUE", False)
        if any(word in lower for word in (" province ", " state ", " county ", " district ", " region ")):
            return TypeDecision("REGION", 0.76, "LOCATION_RELATION+REGION_CUE", False)
        return TypeDecision("GENERAL_LOCATION", 0.75, "LOCATION_RELATION_OBJECT", True)
    if relation in PERSON_RELATIONS:
        if re.search(r"\b(?:and|or)\b", value, re.I):
            return TypeDecision("UNKNOWN", 0.2, "MULTIPLE_PERSON_SURFACE", True)
        if not re.search(r"[A-Z][A-Za-zÀ-ž.'-]+", value):
            return TypeDecision("UNKNOWN", 0.25, "PERSON_RELATION_WITHOUT_NAME_SURFACE", True)
        return TypeDecision("PERSON", 0.95, "PERSON_RANGE_RELATION_OBJECT", False)
    if relation in {"publisher", "employer", "educated_at"}:
        return TypeDecision("ORGANIZATION", 0.92, "ORGANIZATION_RANGE_RELATION_OBJECT", False)
    if source_kind == "DOCUMENT_TITLE":
        lower = norm(source_text)
        if any(word in lower for word in (" film ", " song ", " novel ", " album ", " book ", " series ")):
            return TypeDecision("WORK", 0.68, "DOCUMENT_LEAD_WORK_CUE", True)
        if any(word in lower for word in (" company ", " university ", " organization ", " club ", " school ")):
            return TypeDecision("ORGANIZATION", 0.7, "DOCUMENT_LEAD_ORGANIZATION_CUE", True)
        if any(word in lower for word in (" born ", " died ", " actor ", " writer ", " director ", " politician ")):
            return TypeDecision("PERSON", 0.7, "DOCUMENT_LEAD_PERSON_CUE", True)
    return TypeDecision("UNKNOWN", 0.2, "INSUFFICIENT_TYPE_EVIDENCE", True)


def compatible(required_predicate: str, decision: TypeDecision) -> bool:
    required = set(answer_types(required_predicate))
    if "UNKNOWN" in required:
        return decision.entity_type != "UNKNOWN"
    if decision.entity_type in required:
        return True
    if "GENERAL_LOCATION" in required and decision.entity_type in {"COUNTRY", "REGION", "CITY"}:
        return True
    return False


def build_catalog(claims_by_qid: dict[str, list[dict]], document_rows: list[dict]) -> list[dict]:
    items: dict[tuple[str, str], dict] = {}
    for qid, claims in claims_by_qid.items():
        for claim in claims:
            relation = [claim.get("subject", ""), claim.get("predicate", ""), claim.get("object", "")]
            entity = normalize_entity_surface(claim.get("object", ""), claim.get("predicate", ""))
            relation[2] = entity
            decision = classify_entity(entity, relation, "EVIDENCE_OBJECT", claim.get("source_span", ""))
            if not entity or decision.entity_type == "UNKNOWN":
                continue
            row = {"entity": entity, **decision.json(), "source_doc_id": claim.get("source_doc_id", ""),
                   "source_relation": relation, "source_kind": "EVIDENCE_OBJECT", "source_qid": qid,
                   "source_text": claim.get("source_span", "")}
            key = (norm(row["entity"]), row["entity_type"])
            if key not in items or row["confidence"] > items[key]["confidence"]:
                items[key] = row
    for doc in document_rows:
        decision = classify_entity(doc.get("title", ""), None, "DOCUMENT_TITLE", doc.get("text", "")[:600])
        if decision.entity_type == "UNKNOWN":
            continue
        row = {"entity": doc.get("title", ""), **decision.json(), "source_doc_id": doc.get("document_id", ""),
               "source_relation": [], "source_kind": "DOCUMENT_TITLE", "source_qid": doc.get("qid", ""),
               "source_text": doc.get("text", "")[:600]}
        key = (norm(row["entity"]), row["entity_type"])
        if key not in items or row["confidence"] > items[key]["confidence"]:
            items[key] = row
    return sorted(items.values(), key=lambda row: (row["entity_type"], norm(row["entity"]), row["source_doc_id"]))


def select_target(qid: str, question: str, slot: dict | None, catalog: list[dict],
                  local_claims: list[dict], seed: str) -> dict:
    if not slot:
        return {"status": "NO_SLOT", "selected": None, "candidates": [], "required_types": []}
    predicate, bridge = slot.get("target_predicate", ""), slot.get("bridge", "")
    required = list(answer_types(predicate))
    ranked = []
    for candidate in catalog:
        decision = TypeDecision(candidate["entity_type"], float(candidate["confidence"]),
                                candidate["evidence"], bool(candidate["uncertain"]))
        if not compatible(predicate, decision) or decision.uncertain or decision.confidence < 0.75:
            continue
        entity = candidate["entity"]
        surface_ok, _surface_reason = entity_surface_valid(entity)
        if not surface_ok:
            continue
        # A demonym is a valid country/nationality answer, but not a place entity.
        if canonical_predicate(predicate) in {"place_of_birth", "place_of_death", "place_of_burial"} \
                and candidate.get("evidence") == "COUNTRY_DEMONYM":
            continue
        if similarity(entity, bridge) >= .72 or norm(entity) in norm(question):
            continue
        already_supported = False
        for claim in local_claims:
            if canonical_predicate(claim.get("predicate", "")) != canonical_predicate(predicate):
                continue
            if similarity(bridge, claim.get("subject", "")) >= .72 and similarity(entity, claim.get("object", "")) >= .72:
                already_supported = True; break
        if already_supported:
            continue
        tie = hashlib.sha256((seed + "|" + qid + "|" + norm(bridge) + "|" + canonical_predicate(predicate) + "|" + norm(entity)).encode()).hexdigest()
        ranked.append(((decision.confidence, int(candidate["source_kind"] == "EVIDENCE_OBJECT"), tie), candidate))
    ranked.sort(key=lambda row: row[0], reverse=True)
    candidates = [row[1] for row in ranked[:20]]
    return {"status": "TARGET_SELECTED" if candidates else "NO_STRICT_TYPE_COMPATIBLE_TARGET",
            "selected": candidates[0] if candidates else None, "candidates": candidates,
            "required_types": required, "runtime_gold_access": False}

