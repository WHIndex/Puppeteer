from __future__ import annotations

from dataclasses import replace
import re
from typing import Any, Mapping

from experiments.dccer_cross_dataset_generalization.unified_query_ir import (
    Anchor, DependencyEdge, Operation, Projection, QueryStatus, RelationAtom,
    TypedVariable, UnifiedQueryIR,
)
from experiments.dccer_v6.parser import parse_v6

from .ir import IR_VERSION, PREDICATE_TYPES, question_ir_issues, repair_projection_type

VERSION = "dccer-v6.2-question-semantic-parser-v1-20261130"


def _clean_surface(value: str) -> str:
    value = value.strip().rstrip("?").strip(" ,")
    value = re.sub(r"\s+", " ", value)
    return value


def _explicit_anchor(question: str, first_predicate: str) -> tuple[str, str] | None:
    role = {
        "director": r"director of (?:the )?(?:film|movie)\s+",
        "composer": r"composer of (?:the )?(?:song|film|movie|album)\s+",
        "performer": r"performer of (?:the )?(?:song|film|movie)\s+",
        "author": r"author of (?:the )?(?:book|novel)\s+",
        "presenter": r"presenter of\s+",
    }.get(first_predicate)
    if role:
        # Do not stop at a bare ``Who/That/And``: these tokens legitimately
        # occur inside work titles (e.g. *The Man Who Loved Redheads*).
        match = re.search(
            role + r"(.+?)(?=\s+(?:whose\b|which\s+(?:was|is|has)\b|"
            r"who\s+(?:was|is|has|had)\b|was\b|were\b|is\b|are\b|has\b|have\b)|"
            r"\s+(?:study|study at|attend)\??$|\s+['’]s\s+birthday\??$|\?$|$)",
            question, re.I,
        )
        if match:
            return _clean_surface(match.group(1)), "WORK"
    kin = re.search(r"(.+?)['’]s\s+(?:husband|wife|spouse|father|mother)\b", question, re.I)
    if kin:
        prefix = re.sub(r"^(?:what|where|when|who)\s+(?:is|was|did)\s+", "", kin.group(1), flags=re.I)
        return _clean_surface(prefix.rsplit(" of ", 1)[-1]), "PERSON"
    return None


def _relation_chain(question: str) -> list[tuple[str, str, str]]:
    q = question.casefold().replace("’", "'")
    chain: list[tuple[str, str, str]] = []
    for token, pred in (("director", "director"), ("composer", "composer"),
                        ("performer", "performer"), ("author", "author"),
                        ("presenter", "presenter")):
        if re.search(rf"\b{token} of\b", q):
            chain.append((pred, PREDICATE_TYPES[pred][1], token)); break
    if not chain:
        kin = re.search(r"['’]s\s+(father-in-law|mother-in-law|father|mother|husband|wife|spouse)\b", question, re.I)
        if kin:
            pred = {"husband": "spouse", "wife": "spouse", "father-in-law": "father_in_law",
                    "mother-in-law": "mother_in_law"}.get(kin.group(1).casefold(), kin.group(1).casefold())
            chain.append((pred, "PERSON", kin.group(1)))
    terminal: tuple[str, str, str] | None = None
    terminal_specs = (
        (r"\bdate of death\b|\bwhen\b.*\b(?:die|died)\b", "date_of_death", "DATE", "date of death"),
        (r"\bdate of birth\b|\bbirthday\b|\bwhen\b.*\bborn\b", "date_of_birth", "DATE", "date of birth"),
        (r"\bplace of burial\b|\bwhere\b.*\bburied\b", "place_of_burial", "LOCATION", "place of burial"),
        (r"\bplace of death\b|\bwhere\b.*\b(?:die|died)\b", "place_of_death", "LOCATION", "place of death"),
        (r"\bplace of birth\b|\bwhere\b.*\bborn\b", "place_of_birth", "LOCATION", "place of birth"),
        (r"\bcause of death\b|\bwhy did .* die\b", "cause_of_death", "CAUSE", "cause of death"),
        (r"\b(?:which country|what country|nationality|is from)\b", "country", "COUNTRY", "country"),
        (r"\bwhere did .+\b(?:study|study at|attend)\b", "educated_at", "ORGANIZATION", "study"),
        (r"^(?:who|whom)\s+(?:is|was)\s+the\s+spouse of\b", "spouse", "PERSON", "spouse"),
        (r"^(?:who|whom)\s+(?:is|was)\s+the\s+father of\b", "father", "PERSON", "father"),
        (r"^(?:who|whom)\s+(?:is|was)\s+the\s+mother of\b", "mother", "PERSON", "mother"),
        (r"^(?:who|whom)\s+(?:is|was)\s+the\s+child of\b", "child", "PERSON", "child"),
    )
    for pattern, predicate, typ, trigger in terminal_specs:
        if re.search(pattern, q):
            terminal = (predicate, typ, trigger); break
    if terminal and (not chain or chain[-1][0] != terminal[0]):
        chain.append(terminal)
    return chain


def _deterministic_linear(question: str) -> UnifiedQueryIR | None:
    chain = _relation_chain(question)
    if not chain:
        return None
    anchor_data = _explicit_anchor(question, chain[0][0])
    if anchor_data is None:
        return None
    surface, anchor_type = anchor_data
    anchor = Anchor("a0", surface, anchor_type, "QUESTION_EXACT_SPAN_V62", .99)
    variables, atoms, edges = [], [], []
    current = anchor.id
    for index, (predicate, value_type, trigger) in enumerate(chain):
        variable = TypedVariable(
            f"v_v62_{index}", value_type,
            "ANSWER" if index == len(chain) - 1 else "INTERMEDIATE", False, .98,
        )
        atom = RelationAtom(
            f"r_v62_{index}", current, predicate, variable.id, "FORWARD",
            trigger, "QUESTION_SEMANTIC_V62", .98, True,
        )
        variables.append(variable); atoms.append(atom)
        edges.append(DependencyEdge(current, variable.id, "RELATION", atom.id))
        current = variable.id
    return UnifiedQueryIR(
        question=question, operation=Operation.RELATION_COMPOSITION,
        anchors=(anchor,), variables=tuple(variables), relation_atoms=tuple(atoms),
        projection=Projection(current, chain[-1][1]), dependency_edges=tuple(edges),
        hop_count=len(atoms), atom_count=len(atoms), confidence=.98,
        status=QueryStatus.COMPLETE, unsupported_reasons=(),
        parser_trace=(f"parser={VERSION}", "deterministic_linear=true"),
        ir_version=IR_VERSION, runtime_gold_access=False,
    )


def _repair_existing(ir: UnifiedQueryIR) -> UnifiedQueryIR:
    repaired = repair_projection_type(ir)
    # V6's generic equality fallback sometimes retained the grammatical
    # suffix in the second person.  Strip only this explicit suffix.
    if repaired.operation in {Operation.BOOLEAN_EQUALITY, Operation.BOOLEAN_PREDICATE}:
        anchors = tuple(
            replace(a, surface=re.sub(
                r"\s+(?:have|has)\s+the\s+same\s+(?:nationality|country|birthplace|place)\s*$",
                "", a.surface, flags=re.I,
            ).strip())
            for a in repaired.anchors
        )
        repaired = replace(repaired, anchors=anchors)
    expected = repaired.projection.answer_type if repaired.projection else None
    if expected and repaired.projection:
        variables = tuple(
            replace(v, value_type=expected) if v.id == repaired.projection.variable else v
            for v in repaired.variables
        )
        repaired = replace(repaired, variables=variables, ir_version=IR_VERSION)
    return repaired


def parse_v62(question: str, legacy_question_only_ir: Mapping[str, Any] | None = None) -> tuple[UnifiedQueryIR, dict[str, Any]]:
    base, old_trace = parse_v6(question, legacy_question_only_ir)
    candidates = [("V6_REPAIRED_V62", _repair_existing(base))]
    deterministic = _deterministic_linear(question)
    if deterministic is not None:
        candidates.append(("V62_DETERMINISTIC_LINEAR", deterministic))
    scored = []
    for origin, candidate in candidates:
        issues = question_ir_issues(candidate)
        score = (int(not issues), -len(issues), int(origin.startswith("V62")), candidate.confidence)
        scored.append((origin, candidate, score, issues))
    origin, selected, score, issues = max(scored, key=lambda x: x[2])
    trace = {
        "selector_version": VERSION,
        "selected_origin": origin,
        "selected_score": score,
        "selected_question_semantic_issues": issues,
        "candidates": [
            {"origin": o, "hash": c.canonical_hash(), "score": s, "question_semantic_issues": i}
            for o, c, s, i in scored
        ],
        "v6_trace": old_trace,
        "selection_inputs": ["question", "question_only_ir"] if legacy_question_only_ir else ["question"],
        "forbidden_inputs_used": [],
        "runtime_gold_access": False,
    }
    return selected, trace

