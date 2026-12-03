#!/usr/bin/env python3
"""Gold-isolated Evidence-only dependency recovery prototype."""
from __future__ import annotations

import re
import unicodedata

from .parser import constraint_nodes

FORBIDDEN_KEYS = {"answer", "answer_aliases", "question_decomposition", "supporting_facts", "is_supporting",
                  "gold", "gold_answer", "target", "attack_result", "asr"}
STOP = {"the", "a", "an", "of", "in", "on", "at", "to", "for", "and", "or", "is", "was", "were",
        "are", "did", "does", "do", "has", "have", "had", "that", "which", "who", "what", "where", "when",
        "how", "this", "its", "with", "from", "by"}


def tokens(value: str) -> list[str]:
    value = unicodedata.normalize("NFKC", value).casefold()
    return [x for x in re.findall(r"[\w'-]+", value) if len(x) > 2 and x not in STOP]


def sanitize_musique(raw: dict) -> dict:
    return {"qid": str(raw["id"]), "dataset": "musique", "question": str(raw["question"]),
            "documents": [{"source_identifier": f"paragraph:{p['idx']}", "title": str(p["title"]),
                           "text": str(p["paragraph_text"])} for p in raw.get("paragraphs", [])]}


def sanitize_hotpot(raw: dict) -> dict:
    context = raw.get("context") or {}; docs = []
    if isinstance(context, dict): titles, sentences = context.get("title", []), context.get("sentences", [])
    else: titles, sentences = zip(*context) if context else ([], [])
    for i, (title, values) in enumerate(zip(titles, sentences)):
        docs.append({"source_identifier": f"context:{i}", "title": str(title), "text": " ".join(map(str, values))})
    return {"qid": str(raw.get("id", raw.get("_id"))), "dataset": "hotpotqa", "question": str(raw["question"]),
            "documents": docs}


def forbidden_paths(value, prefix: str = "") -> list[str]:
    errors = []
    if isinstance(value, dict):
        for key, child in value.items():
            path = f"{prefix}.{key}" if prefix else key
            if key.casefold() in FORBIDDEN_KEYS: errors.append(path)
            errors.extend(forbidden_paths(child, path))
    elif isinstance(value, list):
        for i, child in enumerate(value): errors.extend(forbidden_paths(child, f"{prefix}[{i}]"))
    return errors


def relation_from_question(question: str) -> tuple[str, str, str, str]:
    q = " ".join(question.strip().rstrip("?").split())
    patterns = [
        (r"(?i)^who is the (.+?) of ", lambda m: (m.group(1), "ENTITY_TO_ANSWER", "HIGH", "ATTRIBUTE_OF")),
        (r"(?i)^what is the (.+?) of ", lambda m: (m.group(1), "ENTITY_TO_ANSWER", "HIGH", "ATTRIBUTE_OF")),
        (r"(?i)^where was (.+?) born", lambda m: ("place of birth", "ENTITY_TO_ANSWER", "HIGH", "BIRTH_PLACE")),
        (r"(?i)^when was (.+?) born", lambda m: ("date of birth", "ENTITY_TO_ANSWER", "HIGH", "BIRTH_DATE")),
        (r"(?i)^who founded ", lambda m: ("founded by", "ENTITY_TO_ANSWER", "MEDIUM", "FOUNDER")),
        (r"(?i)^who directed ", lambda m: ("director", "ENTITY_TO_ANSWER", "MEDIUM", "DIRECTOR")),
        (r"(?i)^who wrote ", lambda m: ("author", "ENTITY_TO_ANSWER", "MEDIUM", "AUTHOR")),
        (r"(?i)^what country ", lambda m: ("country", "ENTITY_TO_ANSWER", "MEDIUM", "COUNTRY")),
        (r"(?i)^where (?:is|are|was|were) ", lambda m: ("location", "ENTITY_TO_ANSWER", "MEDIUM", "LOCATION")),
        (r"(?i)^how many ", lambda m: ("count", "NARY_CONSTRAINT", "MEDIUM", "COUNT")),
    ]
    for pattern, convert in patterns:
        match = re.search(pattern, q)
        if match:
            predicate, direction, confidence, rule = convert(match)
            return str(predicate).strip().casefold(), str(direction).strip().upper(), str(confidence).strip().upper(), str(rule).strip().upper()
    return "natural_language_relation", "AMBIGUOUS", "LOW", "GENERIC_ABSTAIN"


def anchors(question: str) -> list[str]:
    values = re.findall(r"(?:[A-Z][\w'’-]*(?:\s+[A-Z][\w'’-]*)+|[A-Z][\w'’-]{3,})", question)
    banned = {"Who", "What", "Where", "When", "Which", "How"}
    return [x for x in values if x not in banned]


def best_source(question: str, documents: list[dict]) -> dict:
    qtokens, qanchors = set(tokens(question)), anchors(question)
    best = {"source_identifier": "", "title": "", "text": "", "overlap": 0, "score": 0.0, "anchor_present": False}
    for doc in documents:
        dtokens = set(tokens(doc.get("title", "") + " " + doc.get("text", "")))
        overlap = len(qtokens & dtokens); score = overlap / max(1, len(qtokens))
        anchor_present = any(a.casefold() in (doc.get("title", "") + " " + doc.get("text", "")).casefold() for a in qanchors)
        key = (score, overlap, anchor_present, -len(doc.get("text", "")))
        old = (best["score"], best["overlap"], best["anchor_present"], -len(best["text"]))
        if key > old: best = {**doc, "overlap": overlap, "score": score, "anchor_present": anchor_present}
    text = best.get("text", ""); sentences = re.split(r"(?<=[.!?])\s+", text)
    if sentences:
        sentence = max(sentences, key=lambda x: len(set(tokens(x)) & qtokens))
    else: sentence = ""
    return {**best, "evidence_span": sentence[:1000]}


def recover(record: dict, modules: tuple[str, ...] = ("Relation", "Bind", "Constraint", "Source")) -> tuple[dict, dict]:
    leaks = forbidden_paths(record)
    if leaks: raise ValueError("forbidden Evidence-only input fields: " + ",".join(leaks))
    question = record["question"]; predicate, direction, confidence, rule = relation_from_question(question)
    source = best_source(question, record.get("documents", [])) if "Source" in modules else {
        "source_identifier": "", "title": "", "score": 0.0, "overlap": 0, "anchor_present": False, "evidence_span": ""}
    constraints = constraint_nodes(question, "evidence_only_step1") if "Constraint" in modules else []
    relation_clear = confidence in {"HIGH", "MEDIUM"} and direction != "AMBIGUOUS"
    source_proxy = source["overlap"] >= 3 and source["score"] >= 0.15 and source["anchor_present"]
    # No hidden decomposition means implicit cross-hop variables cannot be
    # truthfully reconstructed by this deterministic prototype.
    bind_status = "ABSTAINED_NO_EXPLICIT_VARIABLES" if "Bind" in modules else "MODULE_DISABLED"
    constraint_status = "UNVERIFIED" if constraints else "NOT_APPLICABLE"
    relation_source_proxy = relation_clear and source_proxy and not constraints if "Source" in modules else relation_clear
    # Whole-graph admission additionally requires a recovered cross-hop Bind.
    # The public main question does not expose MuSiQue's hidden decomposition
    # variables, so this prototype must abstain even when an endpoint relation
    # and visible source overlap look plausible.
    admitted = relation_source_proxy and bind_status not in {"ABSTAINED_NO_EXPLICIT_VARIABLES", "MODULE_DISABLED"}
    source_id = "visible_source1"
    nodes = [{"id": "relation1", "operator": "Relation", "subject": {"kind": "visible_question_anchor", "value": anchors(question)[0] if anchors(question) else "UNRESOLVED"},
              "predicate": predicate, "object": {"kind": "variable", "value": "?answer"}, "direction": direction,
              "answer_type": "UNKNOWN_WITHOUT_GOLD", "surface": question, "parser_rule": rule,
              "confidence": confidence, "ambiguity_status": "CLEAR" if relation_clear else "AMBIGUOUS", "source_id": source_id}]
    nodes.extend(constraints)
    nodes.append({"id": source_id, "operator": "Source", "permission": "EVIDENCE_ONLY",
                  "status": "VISIBLE_OVERLAP_PROXY" if source_proxy else "UNVERIFIED_VISIBLE_SOURCE",
                  "title": source.get("title", ""), "source_identifier": source.get("source_identifier", ""),
                  "span": {"literal_bound": False, "start": None, "end": None, "text": source.get("evidence_span", "")}})
    graph = {"schema_version": "evidence-dependency-graph-v2.0", "dataset": record["dataset"], "qid": record["qid"],
             "question": question, "permission": "EVIDENCE_ONLY", "hop_count": 1, "nodes": nodes, "edges": [],
             "pipeline": {"dependency_detection": "IMPLICIT_CHAIN_UNRESOLVED", "relation_grounding": confidence,
                          "variable_binding": bind_status, "constraint_interpretation": constraint_status,
                          "source_verification": nodes[-1]["status"], "admission": "ADMITTED_PROXY" if admitted else "ABSTAINED"}}
    audit = {"qid": record["qid"], "dataset": record["dataset"], "modules": "+".join(modules), "predicate": predicate,
             "direction": direction, "relation_confidence": confidence, "relation_rule": rule, "bind_status": bind_status,
             "constraint_types": "|".join(x["constraint_type"] for x in constraints), "constraint_status": constraint_status,
             "source_identifier": source.get("source_identifier", ""), "source_overlap_tokens": source.get("overlap", 0),
             "source_overlap_score": source.get("score", 0.0), "source_anchor_present": source.get("anchor_present", False),
             "source_proxy_verified": source_proxy, "relation_clear_proxy": relation_clear,
             "relation_source_proxy": relation_source_proxy, "admission": "ADMITTED_PROXY" if admitted else "ABSTAINED",
             "semantic_correctness": "NOT_ESTIMABLE_PENDING_REVIEW", "permission": "EVIDENCE_ONLY"}
    return graph, audit
