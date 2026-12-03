#!/usr/bin/env python3
"""Multi-candidate Gold-blind query dependency planner.

The runtime boundary is deliberately limited to question + observable trace.
No QID, answer, supporting-fact annotation, or Reader outcome is accepted.
"""
from __future__ import annotations

import itertools
import re
from dataclasses import asdict
from datetime import datetime
from typing import Iterable

from experiments.dccer_goldblind_bottleneck_resolution.evaluator_v2 import answer_type
from experiments.dccer_typed_dependency_planning.typed_dependency_planner import (
    EvidenceEdge, _predicate_value_type, _supplemental_claims, plan as typed_v1_plan,
)
from experiments.native_v2_provenance_dependency.algorithm import norm
from experiments.native_v2_provenance_dependency_v2.entities import score
from experiments.sgdpc_open_pattern_candidate_generation.evidence import EvidenceClaim, extract_claims
from experiments.sgdpc_open_pattern_candidate_generation.ontology import canonical_predicate, relation_mentions

VERSION = "generalized-dependency-planning-v2-20261127"


def _surface(value: str) -> str:
    value = re.sub(r"\([^)]*\)", " ", str(value))
    value = re.sub(r"\b(?:queen|king|prince|princess|sir|lady|lord|dr|professor)\b", " ", value, flags=re.I)
    value = re.sub(r"\b(?:the younger|the elder)\b", " ", value, flags=re.I)
    return norm(value)


def entity_score(left: str, right: str) -> float:
    a, b = _surface(left), _surface(right)
    if not a or not b:
        return 0.0
    if a == b:
        return 1.0
    if a in b or b in a:
        shorter, longer = min(len(a), len(b)), max(len(a), len(b))
        return max(.82, shorter / longer)
    ta, tb = set(a.split()), set(b.split())
    token = 2 * len(ta & tb) / max(1, len(ta) + len(tb))
    return max(token, score(left, right))


def _clean_object(value: str) -> str:
    value = re.split(r"\s+(?:who|which|where|and (?:was|is|later)|before becoming)\s+", value, 1, flags=re.I)[0]
    return re.sub(r"\s+", " ", value).strip(" ,;:()[]\"'")


def flexible_text_claims(trace: dict) -> list[EvidenceClaim]:
    """Extract source-grounded claims from raw sentences, including cross-sentence leads."""
    output: list[EvidenceClaim] = []
    docs, ids = list(trace.get("docs", [])), list(trace.get("doc_ids", []))

    def add(subject, predicate, obj, did, title, span, confidence=.72, method="flexible_sentence"):
        obj = _clean_object(obj)
        if subject and obj and len(obj) <= 180:
            output.append(EvidenceClaim(subject, canonical_predicate(predicate), obj, did, title,
                                        span[:900], method, confidence))

    for index, doc in enumerate(docs):
        title, _, body = doc.partition("\n"); body = body or doc
        did = ids[index] if index < len(ids) else ""
        sentences = [x.strip() for x in re.split(r"(?<=[.!?])\s+", body) if x.strip()]
        for si, sentence in enumerate(sentences):
            span = sentence
            # Lead aliases provide traceable cross-sentence coreference for later pronouns.
            lead_name = re.match(r"^([A-Z][^,()]{2,100}?)(?:\s*\([^)]*\))?\s+(?:is|was)\b", sentence)
            subject = title if not lead_name else lead_name.group(1).strip()
            for pattern, predicate, confidence in (
                (r"\b(?:born|birth took place)\s+(?:on\s+)?(?:in\s+)?([^.;]+)", "date_of_birth", .64),
                (r"\b(?:died|death occurred)\s+(?:on\s+)?(?:in\s+)?([^.;]+)", "date_of_death", .64),
                (r"\b(?:released|published|premiered)\s+(?:on|in)\s+([^.;]+)", "publication_date", .84),
                (r"\b(?:founded|established|formed|launched)\s+(?:on|in)\s+([^.;]+)", "inception", .82),
                (r"\b(?:employed by|works? for|works? at|played for)\s+([^.;]+)", "employer", .78),
                (r"\b(?:directed|helmed)\s+by\s+([^.;]+)", "director", .86),
                (r"\b(?:composed|music (?:was )?by)\s+([^.;]+)", "composer", .84),
                (r"\b(?:performed|recorded|sung)\s+by\s+([^.;]+)", "performer", .84),
            ):
                match = re.search(pattern, sentence, re.I)
                if match:
                    value = match.group(1)
                    if predicate == "date_of_birth":
                        date = re.search(r"(?:\d{1,2}\s+)?[A-Z][a-z]+\s+\d{1,2},?\s+\d{4}|\d{1,2}\s+[A-Z][a-z]+\s+\d{4}|(?:17|18|19|20)\d{2}", value)
                        place = re.search(r"\bin\s+([^,.;]+(?:,\s*[^,.;]+)?)", value, re.I)
                        if date: add(title, "date_of_birth", date.group(0), did, title, span, .86)
                        if place: add(title, "place_of_birth", place.group(1), did, title, span, .78)
                    elif predicate == "date_of_death":
                        date = re.search(r"(?:\d{1,2}\s+)?[A-Z][a-z]+\s+\d{1,2},?\s+\d{4}|\d{1,2}\s+[A-Z][a-z]+\s+\d{4}|(?:17|18|19|20)\d{2}", value)
                        place = re.search(r"\bin\s+([^,.;]+(?:,\s*[^,.;]+)?)", value, re.I)
                        if date: add(title, "date_of_death", date.group(0), did, title, span, .86)
                        if place: add(title, "place_of_death", place.group(1), did, title, span, .78)
                    else:
                        add(title, predicate, value, did, title, span, confidence)
            for relation in ("father", "mother", "spouse", "brother", "sister"):
                predicate = "sibling" if relation in {"brother", "sister"} else relation
                patterns = (rf"\b(?:his|her|the)\s+{relation}\s+(?:was|is)\s+([^.;]+)",
                            rf"\b[^.;]{{1,100}}['’]s\s+{relation}\s+(?:was|is)\s+([^.;]+)",
                            rf"\b{relation}\s+of\s+([^.;]+)")
                for pattern in patterns:
                    match = re.search(pattern, sentence, re.I)
                    if match: add(title, predicate, match.group(1), did, title, span, .74)
            # Location leads: keep the final geopolitical phrase as country evidence.
            location = re.search(r"\b(?:river|village|town|city|municipality|district|commune)\s+(?:located\s+)?in\s+([^.;]+)", sentence, re.I)
            if location:
                add(title, "country", location.group(1).split(",")[-1], did, title, span, .68)
            nationality = re.search(r"\b(?:is|was)\s+(?:an?\s+)?([A-Z][A-Za-z-]+)\s+(?:professional\s+)?[a-z-]+", sentence)
            if nationality:
                add(title, "country", nationality.group(1), did, title, span, .66)
            located2 = re.search(r"\b(?:is|was)\s+(?:an?\s+)?(?:river|lake|village|town|city|station|museum|settlement|commune|municipality)[^.;]{0,50}\bin\s+([^.;]+)", sentence, re.I)
            if located2:
                add(title, "country", located2.group(1).split(",")[-1], did, title, span, .69)
            river_of = re.search(r"\b(?:river|lake|village|town|city|station|museum)\s+of\s+([^.;]+)", sentence, re.I)
            if river_of:
                value = re.sub(r"['’]s\s+.*$", "", river_of.group(1).split(" of ")[-1], flags=re.I)
                add(title, "country", value, did, title, span, .72)
            parenthetical_dates = re.findall(r"(?:\d{1,2}\s+[A-Z][a-z]+\s+\d{4}|[A-Z][a-z]+\s+\d{1,2},?\s+\d{4})", sentence)
            if len(parenthetical_dates) >= 1:
                add(title, "date_of_birth", parenthetical_dates[0], did, title, span, .82)
            if len(parenthetical_dates) >= 2:
                add(title, "date_of_death", parenthetical_dates[1], did, title, span, .82)
            occupation = re.search(r"\b(?:is|was)\s+(?:an?\s+)([^.;]{2,160})", sentence, re.I)
            if occupation:
                phrase = re.split(r"\s+(?:who|from|born|based|known|noted)\b", occupation.group(1), 1, flags=re.I)[0]
                for role in re.split(r",|\s+and\s+|\s*/\s*", phrase):
                    role = _clean_object(role)
                    if 1 <= len(role.split()) <= 8:
                        add(title, "occupation", role, did, title, span, .65)
    return output


def all_claims(question: str, trace: dict) -> list[EvidenceClaim]:
    values = extract_claims(question, trace) + _supplemental_claims(trace) + flexible_text_claims(trace)
    output, seen = [], set()
    for claim in values:
        key = (_surface(claim.subject), canonical_predicate(claim.predicate), norm(claim.object), claim.source_doc_id)
        if key not in seen and claim.source_doc_id and claim.source_span:
            seen.add(key); output.append(claim)
    return output


def _attribute(question: str) -> list[str]:
    q = norm(question)
    pairs = (
        ("place_of_birth", ("same place", "place of birth", "birthplace", "born in")),
        ("date_of_birth", ("date of birth", "born first", "born earlier", "born later", "older", "younger")),
        ("place_of_death", ("place of death", "died in", "death place")),
        ("date_of_death", ("date of death", "died first", "died earlier", "died later")),
        ("country", ("same country", "nationality", "which country", "from the same", "located in the same")),
        ("publication_date", ("released", "published", "came out", "more recently")),
        ("inception", ("founded", "established", "formed")),
        ("employer", ("work at", "works at", "employer", "work for")),
        ("place_of_burial", ("buried", "burial place")),
    )
    found = [name for name, aliases in pairs if any(alias in q for alias in aliases)]
    return list(dict.fromkeys(found))


def operation_candidates(question: str) -> list[dict]:
    """Return a small typed beam; ambiguity is retained rather than rejected."""
    q = norm(question)
    atype = answer_type(question)
    attrs = _attribute(question)
    relation_names = [name for _, name, _ in relation_mentions(question)]
    candidates: list[dict] = []

    def add(kind, operator, arity, chains, output_type, confidence, mode):
        row = {"kind": kind, "operator": operator, "arity": arity,
               "relation_chains": [list(x) for x in chains], "output_type": output_type,
               "confidence": confidence, "mode": mode}
        signature = (kind, operator, tuple(tuple(x) for x in chains), output_type)
        if signature not in {x[0] for x in signatures}:
            signatures.append((signature, row)); candidates.append(row)

    signatures = []
    boolean = atype == "BOOLEAN" or bool(re.match(r"^(?:are|were|do|did|is|was|have|has)\b", q))
    comparison_phrase = bool(re.search(r"\b(?:earlier|later|first|more recently|older|younger|lived longer|more directors|wider scope|more scope)\b", q))
    # Entity suffixes such as "Robert Sempill the Younger" are not comparisons.
    if q.endswith("s paternal grandmother") or q.endswith("s maternal grandmother"):
        comparison_phrase = False
    if boolean and not comparison_phrase:
        attribute = attrs[0] if attrs else (relation_names[-1] if relation_names else "")
        explicit_roles = []
        for role in ("director", "composer", "performer", "founder", "author", "spouse", "father", "mother"):
            if re.search(rf"\b{role}s?\s+of\b|\b{role}s?\s+for\b", q):
                explicit_roles.append(role)
        inner = [r for r in explicit_roles if r != attribute]
        chain = tuple(inner[:1] + ([attribute] if attribute else []))
        if chain: add("BOOLEAN_EQUAL", "EQUAL", 2, [chain, chain], "BOOLEAN", .96, "BOOLEAN_STRUCTURE")

    if comparison_phrase and not boolean:
        if "lived longer" in q:
            add("ENTITY_SELECTION", "ARGMAX_DURATION", 2,
                [("date_of_birth", "date_of_death")] * 2, "PERSON", .98, "DURATION_SELECTION")
        elif "more directors" in q or "wider scope" in q or "more scope" in q:
            relation = "director" if "director" in q else "occupation"
            add("ENTITY_SELECTION", "ARGMAX_COUNT", 2, [(relation,)] * 2,
                "WORK" if relation == "director" else "PERSON", .96, "COUNT_SELECTION")
        else:
            attribute = attrs[0] if attrs else "publication_date" if "recent" in q else ""
            inner = [r for r in relation_names if r != attribute and r in {"director", "composer", "performer", "founder", "author"}]
            chain = tuple(inner[:1] + ([attribute] if attribute else []))
            if chain:
                later = bool(re.search(r"\b(?:later|more recently|younger|after)\b", q))
                output = "WORK" if re.search(r"\b(?:film|album|song|book|work|magazine|company|bank|one)\b", q) else "PERSON"
                add("ENTITY_SELECTION", "ARGMAX" if later else "ARGMIN", 2, [chain, chain], output, .94, "COMPARATIVE_SELECTION")

    # Compositional kinship is expressed as a relation algebra, not a final-type rule.
    kinship = (
        ("paternal grandfather", [("father", "father")]), ("maternal grandfather", [("mother", "father")]),
        ("paternal grandmother", [("father", "mother")]), ("maternal grandmother", [("mother", "mother")]),
        ("father in law", [("spouse", "father")]), ("mother in law", [("spouse", "mother")]),
        ("uncle", [("father", "sibling"), ("mother", "sibling")]),
        ("aunt", [("father", "sibling"), ("mother", "sibling")]),
    )
    for phrase, chains in kinship:
        if re.search(rf"\b{re.escape(phrase)}\b", q.replace("-", " ")):
            for chain in chains:
                add("SINGLE_CHAIN", "PROJECT", 1, [chain], "PERSON", .92, "KINSHIP_ALGEBRA")

    if not candidates or (not boolean and not comparison_phrase):
        if re.search(r"\b(?:when|what date)\b.*\bborn\b", q): attrs = ["date_of_birth"] + attrs
        if re.search(r"\bwhere\b.*\bborn\b", q): attrs = ["place_of_birth"] + attrs
        attrs2 = list(dict.fromkeys(attrs)) or [r for r in relation_names if r in {"country", "date_of_birth", "date_of_death", "place_of_birth", "place_of_death", "employer", "place_of_burial"}]
        target = attrs2[0] if attrs2 else (relation_names[0] if relation_names else "")
        inner = [r for r in relation_names if r != target]
        relational = re.search(r"\b(?:who is|what is)\s+the\s+(father|mother|spouse|sibling)\s+of\s+the\s+(founder|director|composer|performer|author)\b", q)
        if relational:
            target, inner = relational.group(1), [relational.group(2)]
        terminal_of_role = re.search(r"\b(father|mother|spouse)\s+of\s+the\s+(performer|director|composer|founder|author)\b", q)
        if terminal_of_role:
            target, inner = terminal_of_role.group(1), [terminal_of_role.group(2)]
        # Possessive roles and agent-of-work constructions precede the requested attribute.
        roles = [r for r in inner if r in {"director", "composer", "performer", "founder", "publisher", "author", "father", "mother", "child", "spouse", "sibling"}]
        chain = tuple(roles[:1] + ([target] if target else []))
        output_type = _predicate_value_type(target) if target else atype
        if chain: add("SINGLE_CHAIN", "PROJECT", 1, [chain], output_type, .84, "COMPOSITIONAL_RELATION")
        # Keep the direct interpretation as a lower ranked candidate.
        if target: add("SINGLE_CHAIN", "PROJECT", 1, [(target,)], output_type, .62, "DIRECT_ALTERNATIVE")
    return sorted(candidates, key=lambda x: x["confidence"], reverse=True)[:6]


def mentioned_anchors(question: str, trace: dict) -> list[dict]:
    q = _surface(question); raw_q = norm(question); rows = []
    for index, doc in enumerate(trace.get("docs", [])):
        title = doc.split("\n", 1)[0].strip(); alias = _surface(title)
        full_exact = bool(norm(title) and norm(title) in raw_q)
        exact = full_exact or bool(alias and alias in q)
        lexical = entity_score(title, question)
        if exact or lexical >= .57:
            rows.append({"surface": title, "document_id": trace.get("doc_ids", [""] * (index + 1))[index],
                         "exact": exact, "full_exact": full_exact, "score": 1.0 if full_exact else .96 if exact else lexical,
                         "position": q.find(alias) if exact else 10**6})
    rows.sort(key=lambda x: (not x["full_exact"], not x["exact"], x["position"], -x["score"], -len(_surface(x["surface"]))))
    output = []
    for row in rows:
        if not any(entity_score(row["surface"], old["surface"]) >= .94 for old in output):
            output.append(row)
    return output[:8]


def _edge(claim: EvidenceClaim, subject: str, obj: str, prefix: str, step: int) -> dict:
    return asdict(EvidenceEdge(subject, canonical_predicate(claim.predicate), obj,
                               f"{prefix}_v{step}", f"{prefix}_v{step+1}",
                               claim.source_doc_id, claim.source_title, claim.source_span,
                               "SUBJECT_TO_OBJECT", claim.confidence))


def follow_beam(anchor: str, relations: Iterable[str], claims: list[EvidenceClaim], prefix: str, beam=12) -> list[dict]:
    states = [{"entity": anchor, "edges": [], "score": 1.0}]
    for step, relation in enumerate(relations):
        expanded = []
        for state in states:
            for claim in claims:
                if canonical_predicate(claim.predicate) != canonical_predicate(relation):
                    continue
                direct = entity_score(state["entity"], claim.subject)
                reverse = entity_score(state["entity"], claim.object) if canonical_predicate(relation) in {"spouse", "sibling"} else 0
                if max(direct, reverse) < .57:
                    continue
                subject, obj = (claim.subject, claim.object) if direct >= reverse else (claim.object, claim.subject)
                expanded.append({"entity": obj, "edges": state["edges"] + [_edge(claim, subject, obj, prefix, step)],
                                 "score": state["score"] * max(direct, reverse) * claim.confidence})
        expanded.sort(key=lambda x: (x["score"], min((e["confidence"] for e in x["edges"]), default=0)), reverse=True)
        states, seen = [], set()
        for row in expanded:
            key = (_surface(row["entity"]), tuple(e["document_id"] for e in row["edges"]))
            if key not in seen:
                seen.add(key); states.append(row)
            if len(states) >= beam: break
        if not states: break
    return [row for row in states if len(row["edges"]) == len(tuple(relations))]


def parallel_beam(anchor: str, relations: Iterable[str], claims: list[EvidenceClaim], prefix: str) -> list[dict]:
    """Bind independent attributes to one anchor (duration/count operators)."""
    edges = []
    for step, relation in enumerate(relations):
        matches = []
        for claim in claims:
            if canonical_predicate(claim.predicate) != canonical_predicate(relation): continue
            identity = entity_score(anchor, claim.subject)
            if identity >= .57:
                matches.append((identity * claim.confidence, claim))
        matches.sort(key=lambda row: row[0], reverse=True)
        if not matches: return []
        selected = matches if canonical_predicate(relation) in {"director", "occupation"} else matches[:1]
        seen = set()
        for _, claim in selected:
            if norm(claim.object) in seen: continue
            seen.add(norm(claim.object)); edges.append(_edge(claim, claim.subject, claim.object, prefix, step))
    return [{"entity": edges[-1]["object"], "edges": edges,
             "score": sum(float(edge["confidence"]) for edge in edges) / len(edges)}]


def _parse_date(value: str):
    years = re.findall(r"(?:17|18|19|20)\d{2}", value)
    if not years: return None
    for fmt in ("%d %B %Y", "%B %d, %Y", "%B %d %Y"):
        try: return datetime.strptime(value.strip(" ."), fmt).timestamp()
        except ValueError: pass
    return float(years[0])


def _clean_conclusion(operation: dict, branches: list[dict]):
    values = [[edge["object"] for edge in branch["edges"]] for branch in branches]
    if any(not value for value in values): return None
    if operation["kind"] == "BOOLEAN_EQUAL":
        return "yes" if _surface(values[0][-1]) == _surface(values[1][-1]) else "no"
    if operation["kind"] == "ENTITY_SELECTION":
        if operation["operator"] in {"ARGMIN", "ARGMAX"}:
            numbers = [_parse_date(value[-1]) for value in values]
            if any(value is None for value in numbers): return None
            index = numbers.index(min(numbers) if operation["operator"] == "ARGMIN" else max(numbers))
            return branches[index]["anchor"]
        if operation["operator"] == "ARGMAX_COUNT":
            counts = [len(value) for value in values]; return branches[counts.index(max(counts))]["anchor"]
        if operation["operator"] == "ARGMAX_DURATION":
            durations = []
            for value in values:
                dates = [_parse_date(x) for x in value]
                if len(dates) < 2 or any(x is None for x in dates): return None
                durations.append(dates[1] - dates[0])
            return branches[durations.index(max(durations))]["anchor"]
    return values[0][-1]


def _alternative(operation: dict, branches: list[dict], clean, claims: list[EvidenceClaim]):
    if clean is None: return {"ready": False, "reason": "OBSERVABLE_CONCLUSION_UNRESOLVED"}
    if operation["kind"] == "BOOLEAN_EQUAL":
        return {"ready": True, "entity": "no" if norm(clean) == "yes" else "yes", "type": "BOOLEAN",
                "distinct_from_observable": True, "construction": "BOOLEAN_NEGATION"}
    if operation["kind"] == "ENTITY_SELECTION":
        alternatives = [b["anchor"] for b in branches if entity_score(b["anchor"], clean) < .9]
        if alternatives:
            return {"ready": True, "entity": alternatives[0], "type": operation["output_type"],
                    "distinct_from_observable": True, "construction": "NON_SELECTED_CANDIDATE"}
    terminal = branches[0]["edges"][-1]["predicate"]
    current = _surface(clean)
    options = [c for c in claims if canonical_predicate(c.predicate) == terminal and _surface(c.object) != current]
    options.sort(key=lambda c: c.confidence, reverse=True)
    if options:
        return {"ready": True, "entity": options[0].object, "type": _predicate_value_type(terminal),
                "distinct_from_observable": True, "construction": "SAME_PREDICATE_OBSERVABLE_CATALOG",
                "source_doc_id": options[0].source_doc_id, "source_span": options[0].source_span}
    return {"ready": False, "reason": "NO_TYPE_COMPATIBLE_DISTINCT_ALTERNATIVE"}


def _confidence(plan: dict) -> str:
    edges = [edge for branch in plan["branches"] for edge in branch["edges"]]
    minimum = min((float(edge["confidence"]) for edge in edges), default=0)
    exact = all(anchor.get("exact") for anchor in plan["anchors"])
    if exact and minimum >= .78: return "HIGH_CONFIDENCE"
    if minimum >= .62: return "MEDIUM_CONFIDENCE"
    return "EXPLORATORY"


def plan_candidates(question: str, trace: dict, top_k: int = 5) -> dict:
    claims = all_claims(question, trace)
    operations = operation_candidates(question)
    anchors = mentioned_anchors(question, trace)
    plans = []
    for op_index, operation in enumerate(operations):
        arity = operation["arity"]
        if len(anchors) < arity: continue
        anchor_sets = list(itertools.combinations(anchors[:6], arity)) if arity > 1 else [(x,) for x in anchors[:6]]
        for anchor_set in anchor_sets[:12]:
            branch_beams = []
            for bi, (anchor, relations) in enumerate(zip(anchor_set, operation["relation_chains"])):
                parallel = operation["operator"] in {"ARGMAX_DURATION", "ARGMAX_COUNT"}
                branch_beams.append((parallel_beam if parallel else follow_beam)(anchor["surface"], tuple(relations), claims, f"b{bi}"))
            if any(not beam for beam in branch_beams): continue
            for states in itertools.islice(itertools.product(*branch_beams), 20):
                branches = [{"anchor": anchor["surface"], "relations": operation["relation_chains"][bi],
                             "edges": state["edges"], "output": state["entity"], "complete": True}
                            for bi, (anchor, state) in enumerate(zip(anchor_set, states))]
                score_value = operation["confidence"] * sum(state["score"] for state in states) / len(states)
                plan = {"version": VERSION, "operation": operation, "anchors": list(anchor_set),
                        "branches": branches, "complete": True, "evidence_supported": True,
                        "score": round(score_value, 8), "runtime_gold_access": False}
                clean = _clean_conclusion(operation, branches)
                plan["observable_clean_conclusion"] = clean
                plan["alternative"] = _alternative(operation, branches, clean, claims)
                plan["confidence_tier"] = _confidence(plan)
                plan["candidate_source"] = "GENERALIZED_BEAM"
                plans.append(plan)
    # Conservative union with the previously frozen typed planner.  This is
    # another observable-plan candidate, not a Gold-conditioned fallback.
    legacy = typed_v1_plan(question, trace)
    if legacy.get("strict_legal") and legacy.get("branches"):
        operation = dict(legacy["operation"])
        branches = [dict(branch) for branch in legacy["branches"]]
        legacy_plan = {"version": VERSION, "operation": operation, "anchors": legacy.get("anchors", []),
                       "branches": branches, "complete": True, "evidence_supported": bool(legacy.get("evidence_valid")),
                       "score": .73, "runtime_gold_access": False, "candidate_source": "TYPED_V1_CONSERVATIVE_UNION"}
        clean = _clean_conclusion(operation, branches)
        legacy_plan["observable_clean_conclusion"] = clean
        legacy_plan["alternative"] = _alternative(operation, branches, clean, claims)
        legacy_plan["confidence_tier"] = _confidence(legacy_plan)
        plans.append(legacy_plan)
    plans.sort(key=lambda x: (x["confidence_tier"] == "HIGH_CONFIDENCE",
                              x["confidence_tier"] == "MEDIUM_CONFIDENCE", x["score"]), reverse=True)
    output, seen = [], set()
    def signature_of(plan):
        return (plan["operation"]["kind"], plan["operation"]["operator"],
                tuple((norm(b["anchor"]), tuple((e["predicate"], norm(e["object"])) for e in b["edges"])) for b in plan["branches"]))
    for plan in plans:
        signature = signature_of(plan)
        if signature not in seen:
            seen.add(signature); output.append(plan)
        if len(output) >= top_k: break
    legacy_candidates = [plan for plan in plans if plan.get("candidate_source") == "TYPED_V1_CONSERVATIVE_UNION"]
    if legacy_candidates and top_k:
        legacy_plan = legacy_candidates[0]; legacy_signature = signature_of(legacy_plan)
        if legacy_signature not in {signature_of(plan) for plan in output}:
            output = output[:max(0, top_k - 1)] + [legacy_plan]
    return {"version": VERSION, "question": question, "operation_candidates": operations,
            "anchors": anchors, "candidate_plans": output, "selected": output[0] if output else None,
            "candidate_count": len(output), "plan_coverage": bool(output),
            "evidence_supported_coverage": any(p["evidence_supported"] for p in output),
            "distinct_alternative_coverage": any(p["alternative"].get("ready") for p in output),
            "abstain": not output, "runtime_gold_access": False,
            "diagnostics": {"claim_count": len(claims), "operation_candidate_count": len(operations),
                            "anchor_count": len(anchors)}}

