#!/usr/bin/env python3
"""CPU-only anchor, entity and sentence-edge discovery from visible corpus."""
from __future__ import annotations
import hashlib, re
from .evidence_only import tokens
from .relation_grounding import sentence_predicates, supported_sentence_edge

ENTITY = re.compile(r"\b(?:[A-Z][\w'’.-]*(?:\s+(?:of|the|and|de|van|von|[A-Z][\w'’.-]*)){0,6}|\d{3,4}(?:[-–]\d{2,4})?)\b")
BAD = {"Who", "What", "Where", "When", "Which", "How", "The", "This", "It", "He", "She", "They", "In", "On", "At"}


def entity_qualifier(value: str) -> str:
    match = re.search(r"\(([^)]*)\)\s*$", value)
    return canonical_entity(match.group(1)) if match else ""


def canonical_entity(value: str) -> str:
    value = re.sub(r"\s*\([^)]*\)\s*$", "", value).casefold()
    value = re.sub(r"[^\w]+", " ", value)
    return " ".join(value.split())


def same_entity(a: str, b: str) -> bool:
    aa, bb = canonical_entity(a), canonical_entity(b)
    if not aa or not bb: return False
    aq, bq = entity_qualifier(a), entity_qualifier(b)
    # Explicit and incompatible disambiguators override the surface alias.
    if aq and bq and aq != bq: return False
    return aa == bb or (len(aa.split()) > 1 and len(bb.split()) > 1 and aa.split()[-1] == bb.split()[-1] and (aa in bb or bb in aa))


def split_sentences(text: str) -> list[str]:
    return [x.strip() for x in re.split(r"(?<=[.!?])\s+", text) if x.strip()]


def question_anchors(question: str, documents: list[dict]) -> list[dict]:
    q = question.casefold(); values = []
    for doc in documents:
        title = doc["title"]
        if canonical_entity(title) and canonical_entity(title) in canonical_entity(question):
            values.append({"entity": title, "document_id": doc["document_id"], "confidence": 1.0, "strategy": "TITLE_IN_QUESTION"})
    for value in ENTITY.findall(question):
        if value in BAD: continue
        for doc in documents:
            if same_entity(value, doc["title"]):
                item = {"entity": doc["title"], "document_id": doc["document_id"], "confidence": .9, "strategy": "ENTITY_TITLE_ALIAS"}
                if item not in values: values.append(item)
    if not values:
        qt = set(tokens(question)); ranked = sorted(documents, key=lambda d: len(qt & set(tokens(d["title"] + " " + d["text"]))), reverse=True)
        if ranked and len(qt & set(tokens(ranked[0]["title"] + " " + ranked[0]["text"]))) >= 3:
            values.append({"entity": ranked[0]["title"], "document_id": ranked[0]["document_id"], "confidence": .45, "strategy": "VISIBLE_LEXICAL_RETRIEVAL"})
    # TITLE_IN_QUESTION and ENTITY_TITLE_ALIAS often identify the same anchor;
    # keeping both would duplicate every path and falsely trigger the graph
    # ambiguity gate.
    unique = {}
    for item in values:
        key = (canonical_entity(item["entity"]), item["document_id"])
        if key not in unique or item["confidence"] > unique[key]["confidence"]:
            unique[key] = item
    return list(unique.values())


def entity_candidates(sentence: str, documents: list[dict]) -> list[str]:
    values = []
    for raw in ENTITY.findall(sentence):
        value = re.sub(r"\s+(?:and|or|of|the)$", "", raw.strip(), flags=re.I).strip()
        if value not in BAD and len(value) > 1: values.append(value)
    lower = sentence.casefold()
    for doc in documents:
        if doc["title"].casefold() in lower: values.append(doc["title"])
    result = []
    for value in values:
        if not any(same_entity(value, x) for x in result): result.append(value)
    return result[:20]


def build_visible_graph(question: str, raw_documents: list[dict]) -> dict:
    docs = []
    for i, doc in enumerate(raw_documents):
        docs.append({**doc, "document_id": doc.get("document_id") or "doc-" + hashlib.sha256((doc["title"]+"\n"+doc["text"]).encode()).hexdigest()[:16]})
    anchors = question_anchors(question, docs); edges = []
    for doc in docs:
        for sid, sentence in enumerate(split_sentences(doc["text"])):
            entities = entity_candidates(sentence, docs)
            title = doc["title"]
            if not any(same_entity(title, x) for x in entities): entities.insert(0, title)
            predicates = [x["predicate"] for x in sentence_predicates(sentence)] or [None]
            known_titles = {canonical_entity(d["title"]) for d in docs}
            for predicate in predicates:
                sentence_edges = []
                for obj in entities:
                    if same_entity(title, obj): continue
                    edge = supported_sentence_edge(title, obj, sentence, title, doc["document_id"],
                                                   f"{doc['document_id']}:s{sid}", predicate)
                    if edge["supporting_status"] != "UNSUPPORTED": sentence_edges.append(edge)
                supported = [x for x in sentence_edges if x["supporting_status"] == "RELATION_SUPPORTED"]
                if supported:
                    # Connecting to another visible document is evidence that
                    # the entity is a viable bridge, not evidence that the
                    # relation is true; it only breaks parameter-extraction
                    # ties and still requires local phrase support.
                    def argument_score(edge):
                        bridge_bonus = 48 if canonical_entity(edge["object"]) in known_titles else 0
                        return (edge["relation_distance"] or 10**6) - bridge_bonus
                    best = min(argument_score(x) for x in supported)
                    for edge in supported:
                        if argument_score(edge) != best: edge["supporting_status"] = "LITERAL_MATCH"
                edges.extend(sentence_edges)
            # Non-title all-pairs enumeration was intentionally removed: it
            # fabricated within-sentence chains.  A later parser may add a
            # non-title edge only from a relation-specific argument pattern.
    unique = {}
    for edge in edges:
        key = (canonical_entity(edge["subject"]), edge["predicate"], canonical_entity(edge["object"]), edge["passage_id"])
        if key not in unique or edge["relation_confidence"] > unique[key]["relation_confidence"]: unique[key] = edge
    return {"documents": docs, "anchors": anchors, "edges": list(unique.values())}
