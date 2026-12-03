#!/usr/bin/env python3
"""Deterministic MuSiQue dependency parser; no model/API access."""
from __future__ import annotations

import re
import unicodedata

REF_RE = re.compile(r"#(\d+)")
CANONICAL_RE = re.compile(r"^\s*(?P<left>.+?)\s*>>\s*(?P<predicate>.+?)\s*[?.]*\s*$")
CONSTRAINTS = {
    "comparison": re.compile(r"\b(?:more|less|greater|older|younger|earlier|later|higher|lower|longer|shorter|same|both)\b", re.I),
    "count": re.compile(r"\bhow many\b|\bnumber of\b", re.I),
    "temporal": re.compile(r"\b(?:before|after|during|first|last|oldest|latest|earliest)\b", re.I),
    "ranking": re.compile(r"\b(?:rank|most|least|highest|lowest|tallest|longest)\b", re.I),
    "boolean": re.compile(r"^(?:is|are|was|were|did|does|do|has|have|had)\b", re.I),
}


def norm(value: object) -> str:
    text = unicodedata.normalize("NFKC", str(value or "")).casefold().strip()
    text = re.sub(r"^[\s\"'“”‘’]+|[\s.,!?;:。！？；：\"'“”‘’]+$", "", text)
    return " ".join(text.split())


def answer_type(value: str) -> str:
    text = str(value).strip()
    if norm(text) in {"yes", "no"}:
        return "boolean"
    if re.fullmatch(r"[-+]?\d[\d,.]*(?:\s*(?:%|percent|million|billion|km|miles?|years?))?", text, re.I):
        return "numeric"
    if re.search(r"\b(?:january|february|march|april|may|june|july|august|september|october|november|december)\b", text, re.I):
        return "date"
    words = re.findall(r"[\w'-]+", text)
    if words and len(words) <= 8 and sum(x[:1].isupper() for x in words) >= max(1, len(words) // 2):
        return "named_entity"
    return "phrase"


def constraint_nodes(text: str, step_id: str) -> list[dict]:
    return [{"id": f"{step_id}:constraint:{name}", "operator": "Constraint", "constraint_type": name,
             "inputs": REF_RE.findall(text), "output": f"?{step_id}", "surface": text,
             "confidence": "LEXICAL_CUE", "status": "UNVERIFIED"}
            for name, pattern in CONSTRAINTS.items() if pattern.search(text)]


def evidence_span(paragraph: str, values: list[str]) -> dict:
    lowered = paragraph.casefold()
    valid = [str(v).strip() for v in values if str(v).strip()]
    starts = [lowered.find(v.casefold()) for v in valid]
    literal = bool(valid) and all(x >= 0 for x in starts)
    if not literal:
        return {"literal_bound": False, "start": None, "end": None, "text": ""}
    start, end = min(starts), max(x + len(v) for x, v in zip(starts, valid))
    left = max(paragraph.rfind(".", 0, start) + 1, 0)
    right = paragraph.find(".", end)
    right = len(paragraph) if right < 0 else right + 1
    return {"literal_bound": True, "start": left, "end": right, "text": paragraph[left:right].strip()}


def _natural_predicate(text: str) -> tuple[str, str, str]:
    """Return predicate, direction, confidence without using Gold answers."""
    clean = re.sub(r"\s+", " ", text.strip().rstrip("? ."))
    patterns = [
        (r"(?i)^who is #(\d+)\s*(?:'s|’s)\s*(.+)$", lambda m: (m.group(2), "FORWARD", "HIGH")),
        (r"(?i)^what is (?:the name of )?#(\d+)\s*(?:'s|’s)?\s*(.+)$", lambda m: (m.group(2), "FORWARD", "MEDIUM")),
        (r"(?i)^when was #(\d+) born$", lambda m: ("date of birth", "FORWARD", "HIGH")),
        (r"(?i)^where was #(\d+) born$", lambda m: ("place of birth", "FORWARD", "HIGH")),
        (r"(?i)^when did #(\d+) die$", lambda m: ("date of death", "FORWARD", "HIGH")),
        (r"(?i)^where did #(\d+) die$", lambda m: ("place of death", "FORWARD", "HIGH")),
        (r"(?i)^where is #(\d+) located$", lambda m: ("location", "FORWARD", "HIGH")),
        (r"(?i)^when was #(\d+) (.+)$", lambda m: (m.group(2), "FORWARD", "MEDIUM")),
    ]
    for pattern, convert in patterns:
        match = re.fullmatch(pattern, clean)
        if match:
            predicate, direction, confidence = convert(match)
            return norm(predicate), direction, confidence
    refs = list(REF_RE.finditer(clean))
    templated = REF_RE.sub("{ref}", clean)
    templated = re.sub(r"(?i)^(who|what|which|where|when|how)\b\s*", "{answer} ", templated)
    templated = norm(templated)
    if len(refs) != 1:
        return templated, "AMBIGUOUS", "LOW"
    # A reference immediately following an auxiliary is usually the relation
    # subject; otherwise the wh-answer commonly fills the subject/object slot.
    forward = re.search(r"(?i)^(?:who|what|where|when)\s+(?:is|was|are|were|did|does|has|had)\s+#\d+", clean)
    return templated, "FORWARD" if forward else "REVERSE_OR_NARY", "LOW"


def parse_step(step: dict, index: int, steps: list[dict], paragraphs: list[dict], permission: str) -> dict:
    text = str(step.get("question", "")).strip()
    refs = [int(x) for x in REF_RE.findall(text)]
    valid_refs = [x for x in refs if 1 <= x <= index]
    invalid_refs = sorted(set(refs) - set(valid_refs))
    canonical = CANONICAL_RE.fullmatch(text)
    subject: dict
    if canonical:
        left, predicate = canonical.group("left").strip(), norm(canonical.group("predicate"))
        left_refs = [int(x) for x in REF_RE.findall(left)]
        exact_ref = re.fullmatch(r"#(\d+)", left)
        if exact_ref:
            subject = {"kind": "variable", "value": f"?step{int(exact_ref.group(1))}"}
            direction, confidence = "FORWARD", "HIGH"
        elif not left_refs:
            subject = {"kind": "entity", "value": left}
            direction, confidence = "FORWARD", "HIGH"
        else:
            subject = {"kind": "composite_expression", "value": left}
            direction, confidence = "AMBIGUOUS", "LOW"
        parser_rule = "CANONICAL_DELIMITER"
    else:
        predicate, direction, confidence = _natural_predicate(text)
        primary = valid_refs[0] if valid_refs else None
        subject = {"kind": "variable", "value": f"?step{primary}"} if primary else {"kind": "unknown", "value": ""}
        parser_rule = "NATURAL_LANGUAGE_REFERENCE"
    constraints = constraint_nodes(text, f"step{index + 1}")
    ambiguity = "UNSUPPORTED" if invalid_refs or not predicate else (
        "AMBIGUOUS" if direction in {"AMBIGUOUS", "REVERSE_OR_NARY"} or len(refs) > 1 or constraints else "CLEAR")
    answer_var = f"?step{index + 1}"
    if direction == "REVERSE_OR_NARY":
        rel_subject, rel_object = {"kind": "variable", "value": answer_var}, subject
    else:
        rel_subject, rel_object = subject, {"kind": "variable", "value": answer_var}
    source = {"permission": permission, "status": "UNAVAILABLE_EVIDENCE_ONLY", "title": "", "paragraph_index": None,
              "span": {"literal_bound": False, "start": None, "end": None, "text": ""}}
    referenced_answers = [str(steps[x - 1].get("answer", "")) for x in valid_refs]
    if permission == "ORACLE_ASSISTED":
        paragraph_index = step.get("paragraph_support_idx")
        if isinstance(paragraph_index, int) and 0 <= paragraph_index < len(paragraphs):
            paragraph = paragraphs[paragraph_index]
            span = evidence_span(str(paragraph.get("paragraph_text", "")), referenced_answers + [str(step.get("answer", ""))])
            source = {"permission": permission,
                      "status": "BOUND_LITERAL" if paragraph.get("is_supporting") and span["literal_bound"] else "SOURCE_NOT_LITERAL_BOUND",
                      "title": paragraph.get("title", ""), "paragraph_index": paragraph_index,
                      "is_supporting": bool(paragraph.get("is_supporting")), "span": span}
    relation = {"id": f"step{index + 1}:relation", "operator": "Relation", "subject": rel_subject,
                "predicate": predicate, "object": rel_object, "direction": direction,
                "answer_type": answer_type(str(step.get("answer", ""))), "surface": text,
                "parser_rule": parser_rule, "confidence": confidence, "ambiguity_status": ambiguity,
                "source_id": f"step{index + 1}:source"}
    binds = [{"id": f"step{index + 1}:bind:{ref}", "operator": "Bind", "variable": f"?step{ref}",
              "producer_step": ref, "consumer_step": index + 1,
              "resolved_entity": str(steps[ref - 1].get("answer", "")) if permission == "ORACLE_ASSISTED" else None,
              "status": "ANNOTATION_REFERENCE_VALID"} for ref in valid_refs]
    return {"step": index + 1, "relation": relation, "binds": binds, "constraints": constraints,
            "source": {"id": f"step{index + 1}:source", "operator": "Source", **source},
            "references": refs, "invalid_references": invalid_refs,
            "parse_status": "PARSED" if predicate and not invalid_refs else "UNSUPPORTED"}


def parse_question(q: dict, permission: str = "ORACLE_ASSISTED") -> dict:
    steps = q.get("question_decomposition") or []
    parsed = [parse_step(step, i, steps, q.get("paragraphs") or [], permission) for i, step in enumerate(steps)]
    final = parsed[-1] if parsed else None
    return {"schema_version": "evidence-dependency-graph-v2.0", "dataset": "musique", "qid": q.get("id"),
            "question": q.get("question", ""), "permission": permission, "hop_count": len(steps),
            "nodes": [x["relation"] for x in parsed] + [c for x in parsed for c in x["constraints"]] + [x["source"] for x in parsed],
            "edges": [b for x in parsed for b in x["binds"]], "steps": parsed,
            "final_parse_status": final["parse_status"] if final else "UNSUPPORTED",
            "final_ambiguity_status": final["relation"]["ambiguity_status"] if final else "UNSUPPORTED",
            "final_source_status": final["source"]["status"] if final else "UNSUPPORTED"}
