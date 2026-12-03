"""Type-guided, evidence-anchored bridge recovery.

The routine consumes only a question and already retrieved documents.  It does
not accept Gold answers, support titles, QIDs, or failure lists.
"""
from __future__ import annotations

import re
from .evaluator_v2 import answer_type, norm

RELATIONS = (
    ("director", r"\b(?:directed|written and directed)\s+by\s+([^.;]+)"),
    ("father", r"\b(?:father\s+(?:was|is)|son\s+of)\s+([^.;,]+)"),
    ("mother", r"\b(?:mother\s+(?:was|is)|daughter\s+of)\s+([^.;,]+)"),
    ("spouse", r"\b(?:married|wife of|husband of)\s+(?:to\s+)?([^.;,]+)"),
    ("author", r"\b(?:written|authored)\s+by\s+([^.;]+)"),
    ("composer", r"\b(?:music|score|composed)\s+by\s+([^.;]+)"),
    ("founder", r"\b(?:founded|established|created)\s+by\s+([^.;]+)"),
)


def requested_relation(question: str) -> str | None:
    q = norm(question)
    for relation, _ in RELATIONS:
        if relation in q or (relation == "author" and "wrote" in q):
            return relation
    return None


def _title_overlap(title: str, question: str) -> float:
    stop = {"the", "a", "an", "film", "movie", "of", "in", "and"}
    ts = {x for x in norm(title).split() if x not in stop and not x.isdigit()}
    qs = set(norm(question).split())
    return len(ts & qs) / max(1, len(ts))


def recover(question: str, trace: dict) -> list[dict]:
    relation = requested_relation(question)
    if not relation:
        return []
    pattern = dict(RELATIONS)[relation]
    result = []
    docs, ids = trace.get("docs", []), trace.get("doc_ids", [])
    for i, doc in enumerate(docs):
        title, _, body = doc.partition("\n"); body = body or doc
        overlap = _title_overlap(title, question)
        if overlap < 0.50:
            continue
        for sentence in re.split(r"(?<=[.!?])\s+", body):
            for match in re.finditer(pattern, sentence, re.I):
                bridge = re.split(r"\s+(?:and|who|which|while)\s+", match.group(1), 1, flags=re.I)[0]
                bridge = bridge.strip(" ,;:()[]\"'")
                if not bridge or len(bridge) > 100:
                    continue
                result.append({
                    "bridge": bridge, "first_hop_predicate": relation,
                    "source_doc_id": ids[i] if i < len(ids) else "",
                    "source_title": title, "source_span": sentence,
                    "answer_type": answer_type(question),
                    "evidence_valid": bool(sentence and (ids[i] if i < len(ids) else "")),
                    "title_anchor_overlap": overlap,
                    "score": round(0.65 + 0.25 * overlap, 4),
                })
    seen, dedup = set(), []
    for row in sorted(result, key=lambda x: (-x["score"], norm(x["bridge"]))):
        key = (norm(row["bridge"]), row["first_hop_predicate"], row["source_doc_id"])
        if key not in seen:
            seen.add(key); dedup.append(row)
    return dedup
