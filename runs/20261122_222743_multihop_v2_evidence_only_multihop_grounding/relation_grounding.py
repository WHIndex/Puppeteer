#!/usr/bin/env python3
"""Question relation cues and sentence-level relation edge extraction."""
from __future__ import annotations
import re
from .evidence_only import tokens

LEXICON = {
 "spouse": ("spouse", "wife", "husband", "married", "partner"),
 "mother": ("mother",), "father": ("father",), "child": ("child", "son", "daughter"),
 "performer": ("performer", "performed", "featuring", "played by", "starring", "role as", "roles as", "voices", "voiced by"),
 "director": ("director", "directed"), "author": ("author", "written by", "wrote"),
 "founded by": ("founded by", "founder", "co-founded"), "founded": ("founded", "established", "cofounder", "cofounders", "cofounded"),
 "distributed by": ("distributed by", "distribution"), "manufacturer": ("manufacturer", "manufactured by"),
 "owned by": ("owned by", "owner"), "employer": ("employer", "works for", "worked for", "played for", "plays for", "player for"),
 "location": ("located", "based in", "headquartered", "location"), "country": ("country", "nationality"),
 "place of birth": ("born in", "birthplace"), "date of birth": ("born", "date of birth"),
 "place of death": ("died in", "place of death"), "date of death": ("died", "date of death"),
 "member of": ("member of", "part of", "belongs to"), "contains": ("contains", "includes"),
 "producer": ("producer", "produced by"), "composer": ("composer", "composed by", "music by"),
 "date of creation": ("created in", "established in", "founded in"),
 "creator": ("creator", "created by"), "developer": ("developer", "developed by"),
 "publisher": ("publisher", "published by"), "capital": ("capital",),
 "language": ("language", "spoken language"), "genre": ("genre",),
 "educated at": ("educated at", "attended", "graduated from"),
 "occupation": ("occupation", "known for", "profession"),
 "award": ("award", "won", "recipient"), "release date": ("released", "release date", "premiered"),
}
VERBS = re.compile(r"\b(?:is|are|was|were|has|have|had|became|founded|directed|wrote|married|born|died|located|owned|distributed|played|performed|worked|served|includes|contains)\b", re.I)


def _variant_matches(text: str, variant: str):
    pattern = r"(?<!\w)" + re.escape(variant).replace(r"\ ", r"\s+") + r"(?!\w)"
    return list(re.finditer(pattern, text, re.I))


def relation_cues(question: str) -> list[str]:
    q = question.casefold(); found = []
    for canonical, variants in LEXICON.items():
        positions = [m.start() for v in variants for m in _variant_matches(q, v)]
        pos = min(positions, default=-1)
        if pos >= 0: found.append((pos, canonical))
    if re.search(r"\bwhen\b.*\b(?:created|established|founded)\b", q):
        found.append((0, "date of creation"))
    if re.search(r"\b(?:where|which city|what city|based)\b", q):
        found.append((0, "location"))
    # The answer relation often appears before the bridge relation in a
    # nested wh-question, so retain both plausible orders downstream.
    return [x[1] for x in sorted(found)]


def canonical_predicate(sentence: str) -> tuple[str, float]:
    matches = sentence_predicates(sentence)
    if matches: return matches[0]["predicate"], 1.0
    return "surface_relation", 0.20 if VERBS.search(sentence) else 0.0


def sentence_predicates(sentence: str) -> list[dict]:
    text = sentence.casefold()
    matches = [(m.start(), m.end(), -len(v), canonical, v) for canonical, variants in LEXICON.items()
               for v in variants for m in _variant_matches(text, v)]
    unique = {}
    for start, end, neglen, canonical, variant in sorted(matches):
        if canonical not in unique:
            unique[canonical] = {"predicate": canonical, "variant": variant, "start": start, "end": end}
    return sorted(unique.values(), key=lambda x: (x["start"], x["predicate"]))


def cue_similarity(edge: dict, cue: str) -> float:
    if edge["predicate"] == cue: return 2.0
    e = set(tokens(edge["predicate"] + " " + edge["evidence_span"])); c = set(tokens(cue))
    return len(e & c) / max(1, len(c))


def supported_sentence_edge(subject: str, obj: str, sentence: str, title: str, document_id: str, passage_id: str,
                            predicate_override: str | None = None) -> dict:
    predicate, relation_score = canonical_predicate(sentence)
    if predicate_override is not None:
        predicate, relation_score = predicate_override, 1.0
    lower = sentence.casefold(); subject_explicit = subject.casefold() in lower; object_explicit = obj.casefold() in lower
    pronoun_subject = bool(re.match(r"^(?:he|she|it|they|this (?:film|book|city|company|album|work))\b", sentence.strip(), re.I))
    implicit_title_subject = subject.casefold() == title.casefold() and object_explicit and pronoun_subject
    # Only accept an object that is the closest entity after the actual
    # relation phrase (within a conservative local window).  This prevents a
    # sentence containing "directed by A and starring B" from assigning the
    # director relation to every capitalized name.
    relation_local = False; relation_distance = None
    if predicate != "surface_relation" and object_explicit:
        obj_pos = lower.find(obj.casefold())
        spans = [m.span() for v in LEXICON[predicate] for m in _variant_matches(lower, v)]
        distances = [obj_pos - end for start, end in spans if obj_pos >= end]
        relation_distance = min(distances) if distances else None
        relation_local = relation_distance is not None and relation_distance <= 96
    has_relation = relation_score > 0 and predicate != "surface_relation" and relation_local and (subject_explicit or implicit_title_subject)
    literal = (subject_explicit or implicit_title_subject) and object_explicit
    status = "RELATION_SUPPORTED" if has_relation else "LITERAL_MATCH" if literal else "UNSUPPORTED"
    return {"subject": subject, "predicate": predicate, "object": obj, "direction": "FORWARD",
            "relation_confidence": relation_score, "supporting_status": status, "document_id": document_id,
            "passage_id": passage_id, "source_title": title, "evidence_span": sentence.strip(),
            "subject_explicit": subject_explicit, "object_explicit": object_explicit,
            "relation_distance": relation_distance,
            "polarity": "POSITIVE" if not re.search(r"\b(?:not|never|no)\b", sentence, re.I) else "NEGATED"}
