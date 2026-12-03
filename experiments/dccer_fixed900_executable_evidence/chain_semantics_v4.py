#!/usr/bin/env python3
"""Gold-blind entity-span, relation-binding, and chain-completeness repair.

The core API accepts only a question and a predicted IR.  Dataset identifiers,
answers, supporting facts, decompositions, and reference hop counts are not
accepted.  Benchmark annotations are loaded only by the CLI after predictions
have been frozen, and every such output column is explicitly named post-hoc.
"""
from __future__ import annotations

import argparse
import csv
import hashlib
import json
import re
from collections import Counter
from dataclasses import asdict, dataclass, replace
from pathlib import Path
from typing import Any

from experiments.dccer_cross_dataset_generalization.unified_query_ir import (
    Anchor, DependencyEdge, Operation, Projection, QueryStatus, RelationAtom,
    TypedVariable, UnifiedQueryIR, validate_ir,
)
from experiments.dccer_fixed900_bottleneck_repair.semantic_candidate_selector import (
    expected_answer_type, select_semantic_candidate,
)


VERSION = "dccer-fixed900-chain-semantics-v4-20261129"
ROOT = Path(__file__).resolve().parents[2]
MANIFEST = ROOT / "runs/20261129_163347_dccer_cross_dataset_generalization/confirmation_manifest.json"
SOURCE = ROOT / "runs/20261129_173000_dccer_fixed900_bottleneck_repair"
DEFAULT_OUT = ROOT / "runs/20261129_175700_dccer_fixed900_executable_evidence"
EXPECTED_SHA = "86f450182bf81c26b3f2d42713fab7ffbf0c4b7534f7f328822a182f34eb3fcb"


@dataclass(frozen=True)
class ChainAudit:
    classification: str
    expected_min_depth: int
    expected_min_atoms: int
    actual_relation_atoms: int
    actual_relation_depth: int
    branch_count: int
    anchor_span_integrity: bool
    relation_trigger_integrity: bool
    variable_binding_integrity: bool
    direction_integrity: bool
    projection_integrity: bool
    visible_dependencies_covered: bool
    reasons: tuple[str, ...]

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


@dataclass(frozen=True)
class ChainRepairResult:
    selected_ir: UnifiedQueryIR
    selected_origin: str
    status: str
    before: ChainAudit
    after: ChainAudit
    candidate_audits: tuple[tuple[str, ChainAudit], ...]
    runtime_gold_access: bool = False


def _norm(value: Any) -> str:
    return re.sub(r"\s+", " ", str(value).replace("’", "'")).strip()


def _norm_key(value: Any) -> str:
    return re.sub(r"[^\w]+", " ", _norm(value).casefold()).strip()


def _span(question: str, value: str) -> tuple[int, int]:
    if not value: return (-1, -1)
    start = question.casefold().find(value.casefold())
    return (start, start + len(value)) if start >= 0 else (-1, -1)


def designated_entity_spans(question: str) -> list[str]:
    """High-precision full spans; preserve internal and/comma/quote/parentheses."""
    output: list[str] = []
    output.extend(match.group(1).strip() for match in re.finditer(r'["“]([^"”]{2,140})["”]', question))
    # Case-sensitive clause boundaries avoid truncating title-internal Who/That.
    # Requiring an upper-case/digit start prevents treating generic phrases such
    # as "horror film director, his earlier works ..." as a title.
    designator = re.compile(
        r"\b(?:film|movie|song|album|book|novel|game|series|episode|show)\s+"
        r"((?:[A-Z0-9][^?;]{0,138}?))"
        r"(?=\s+(?:was|is|were|are|who|whose|which|that|born|died|released|release|published|"
        r"study|studied|featured|features|directed|produced|created|performed|composed|wrote|written|"
        r"from|both|share|got|die|on|for)\b|\s+'s\b|\s+and\s+(?:director|composer|performer)\b|[?;]|$)"
    )
    for match in designator.finditer(question):
        value = match.group(1).strip(" ,.")
        if value: output.append(value)
    # Explicit final A-or-B comparisons.  Do not split on 'and': it may be a
    # title.  Stop the second entity before a trailing predicate clause.
    comparison = re.search(
        r"^Which was founded first,\s*([^?]{1,120}?)\s+or\s+([^?]{1,120}?)(?=\?|$)",
        question,
    )
    if comparison is None:
        comparison = re.search(
            r"^Which film [^?]{0,100}\b(?:earlier|later|first|oldest|youngest|born|died)\b[^?]*?,\s*"
            r"([^?]{1,100}?)\s+or\s+([^?]{1,100}?)(?=\?|$)",
            question,
        )
    if comparison:
        for value in comparison.groups():
            value = value.strip(" ,.")
            if value: output.append(value)
    # In this 2Wiki form, the lower-case separator is unambiguous while
    # title-internal capitalised "And" remains part of the first title.
    both_films = re.search(r"\b[Dd]o both\s+(.+?)\s+and\s+(.+?)\s+films?\s+", question)
    if both_films:
        output.extend(value.strip(" ,.") for value in both_films.groups())
    seen = set(); result = []
    for value in sorted(output, key=len, reverse=True):
        key = _norm_key(value)
        if key and key not in seen and _span(question, value)[0] >= 0:
            seen.add(key); result.append(value)
    return result


def _anchor_integrity(question: str, ir: UnifiedQueryIR) -> tuple[bool, list[dict[str, Any]]]:
    designated = designated_entity_spans(question)
    rows = []
    for anchor in ir.anchors:
        start, end = _span(question, anchor.surface)
        longer = [value for value in designated if _norm_key(anchor.surface) in _norm_key(value)
                  and len(_norm_key(value)) > len(_norm_key(anchor.surface)) + 2]
        polluted = bool(re.match(r"^(?:what|which|who|where|when|why|how|does|do|are|were|is|was)\b",
                                 anchor.surface, re.I))
        exact = start >= 0
        maximal = not longer
        rows.append({"id": anchor.id, "surface": anchor.surface, "span_start": start,
                     "span_end": end, "exact_question_span": exact,
                     "maximal_designated_span": maximal, "longer_candidates": longer,
                     "interrogative_pollution": polluted})
    return bool(rows) and all(r["exact_question_span"] and r["maximal_designated_span"]
                              and not r["interrogative_pollution"] for r in rows), rows


_CUES: tuple[tuple[str, str], ...] = (
    (r"\b(?:director|directed)\b", "director"),
    (r"\b(?:composer|composed)\b", "composer"),
    (r"\b(?:author|writer|written)\b", "author"),
    (r"\b(?:performer|performed|singer|sang)\b", "performer"),
    (r"\b(?:father|mother|parent|spouse|husband|wife)\b", "family"),
    (r"\b(?:born|birth|birthday|birthplace)\b", "birth"),
    (r"\b(?:died|death)\b", "death"),
    (r"\b(?:appeared in|played in|starred in)\b", "appearance"),
    # Do not count the word "place" independently: in the composite
    # predicates "place of birth/death" it is one terminal relation, not an
    # additional hop.
    (r"\b(?:located|based|headquarter|country|city|state|province|county)\b", "location"),
    (r"\b(?:published|publisher|record label)\b", "publisher"),
    (r"\b(?:formed|founded|established|built|opened|started)\b", "formation"),
    (r"\b(?:population|how many|number of|count)\b", "numeric"),
    (r"\b(?:released|came out|release date)\b", "release"),
)


def _visible_requirement(question: str, ir: UnifiedQueryIR) -> tuple[int, int, int]:
    text = question
    for value in designated_entity_spans(question): text = text.replace(value, " ")
    labels = []
    for pattern, label in _CUES:
        if re.search(pattern, text, re.I): labels.append(label)
    relatives = len(re.findall(r"\b(?:who|whose|where|that|which)\b", text.casefold()))
    # The leading interrogative 'which' is not a dependency.
    if re.match(r"^\s*which\b", text, re.I) and relatives: relatives -= 1
    depth = max(1, min(4, max(len(set(labels)), 1 + relatives)))
    comparison = ir.operation in {
        Operation.BOOLEAN_EQUALITY, Operation.BOOLEAN_PREDICATE,
        Operation.ENTITY_SELECTION, Operation.TEMPORAL_COMPARISON,
        Operation.NUMERIC_COMPARISON,
    }
    branches = 2 if comparison else max(1, len(ir.anchors) if ir.operation == Operation.SET_INTERSECTION else 1)
    if ir.operation == Operation.CONSTRAINT_FILTER and len(set(labels)) >= 2:
        # Parallel constraints may meet at the projected answer without a
        # two-edge serial path (actor -> movie <- director).
        atoms = min(4, len(set(labels)))
        depth = 1
        branches = max(branches, 2)
    else:
        atoms = depth * branches if comparison else depth
    return depth, atoms, branches


def _relation_depth(ir: UnifiedQueryIR) -> int:
    edges = [edge for edge in ir.dependency_edges if edge.kind == "RELATION"]
    incoming: dict[str, list[str]] = {}
    for edge in edges: incoming.setdefault(edge.target, []).append(edge.source)
    memo: dict[str, int] = {}
    def depth(node: str, active: set[str]) -> int:
        if node in memo: return memo[node]
        if node in active: return 0
        parents = incoming.get(node, [])
        value = 0 if not parents else 1 + max(depth(parent, active | {node}) for parent in parents)
        memo[node] = value; return value
    return max((depth(atom.object, set()) for atom in ir.relation_atoms), default=0)


def _paths_to_projection(ir: UnifiedQueryIR) -> bool:
    if not ir.projection or not ir.anchors: return False
    graph: dict[str, set[str]] = {}
    for edge in ir.dependency_edges: graph.setdefault(edge.source, set()).add(edge.target)
    target = ir.projection.variable
    def reaches(start: str) -> bool:
        stack = [start]; seen = set()
        while stack:
            node = stack.pop()
            if node == target: return True
            if node in seen: continue
            seen.add(node); stack.extend(graph.get(node, ()))
        return False
    required = ir.anchors[:2] if ir.operation in {
        Operation.BOOLEAN_EQUALITY, Operation.BOOLEAN_PREDICATE,
        Operation.ENTITY_SELECTION, Operation.TEMPORAL_COMPARISON,
        Operation.NUMERIC_COMPARISON, Operation.SET_INTERSECTION,
    } else ir.anchors[:1]
    return bool(required) and all(reaches(anchor.id) for anchor in required)


_FORWARD_OBJECT_TYPES: dict[str, set[str]] = {
    "director": {"PERSON"}, "composer": {"PERSON"}, "author": {"PERSON"},
    "performer": {"PERSON"}, "father": {"PERSON"}, "mother": {"PERSON"},
    "parent": {"PERSON"}, "spouse": {"PERSON"},
    "date_of_birth": {"DATE"}, "date_of_death": {"DATE"},
    "place_of_birth": {"LOCATION", "CITY", "COUNTRY"},
    "place_of_death": {"LOCATION", "CITY", "COUNTRY"},
    "cause_of_death": {"CAUSE"}, "country": {"COUNTRY"},
    "population": {"NUMBER"},
}


def _semantic_direction_integrity(ir: UnifiedQueryIR) -> bool:
    """Check only high-confidence typed relation signatures.

    Unknown/free predicates are not guessed.  This catches the common V2.1
    failure in which a film's ``director`` edge points to a WORK variable and
    date/place terminal edges point to a variable of the wrong type.
    """
    types = {anchor.id: anchor.entity_type.upper() for anchor in ir.anchors}
    types.update({variable.id: variable.value_type.upper() for variable in ir.variables})
    for atom in ir.relation_atoms:
        if atom.direction not in {"FORWARD", "REVERSE"}:
            return False
        allowed = _FORWARD_OBJECT_TYPES.get(atom.predicate)
        if not allowed:
            continue
        if atom.direction == "FORWARD":
            observed = types.get(atom.object, "")
        else:
            # Reverse edges encode canonical object -> canonical subject.
            observed = types.get(atom.subject, "")
        if observed not in allowed and observed not in {"", "ENTITY"}:
            return False
    return True


def audit_chain(question: str, ir: UnifiedQueryIR) -> ChainAudit:
    expected_depth, expected_atoms, branches = _visible_requirement(question, ir)
    anchor_ok, _ = _anchor_integrity(question, ir)
    qkey = _norm_key(question)
    trigger_ok = bool(ir.relation_atoms) and all(
        atom.resolved and atom.predicate and not atom.predicate.startswith("unresolved")
        and (not atom.lexical_trigger or _norm_key(atom.lexical_trigger) in qkey
             or any(alias in qkey for alias in {
                 "date_of_birth": ("born", "birth", "birthday"),
                 "date_of_death": ("died", "death"),
                 "cause_of_death": ("died", "death"),
                 "director": ("director", "directed"),
                 "composer": ("composer", "composed"),
                 "author": ("author", "written", "writer"),
             }.get(atom.predicate, ())))
        for atom in ir.relation_atoms
    )
    refs = {a.id for a in ir.anchors} | {v.id for v in ir.variables}
    binding_ok = bool(refs) and all(a.subject in refs and a.object in refs for a in ir.relation_atoms)
    direction_ok = _semantic_direction_integrity(ir)
    projection_ok = bool(ir.projection and ir.projection.variable in refs and _paths_to_projection(ir))
    depth = _relation_depth(ir)
    coverage = len(ir.relation_atoms) >= expected_atoms and depth >= expected_depth
    reasons = []
    if ir.status != QueryStatus.COMPLETE: reasons.append("IR_NOT_COMPLETE")
    if not anchor_ok: reasons.append("ANCHOR_SPAN_NOT_MAXIMAL")
    if not trigger_ok: reasons.append("RELATION_TRIGGER_OR_PREDICATE_UNRESOLVED")
    if not binding_ok: reasons.append("VARIABLE_BINDING_INVALID")
    if not direction_ok: reasons.append("RELATION_DIRECTION_INVALID")
    if not projection_ok: reasons.append("PROJECTION_NOT_REACHABLE")
    if not coverage: reasons.append("VISIBLE_DEPENDENCIES_MISSING")
    if any(issue.fatal for issue in validate_ir(ir)): reasons.append("IR_STRUCTURAL_INVALID")
    if len(ir.relation_atoms) <= 1 and expected_atoms > len(ir.relation_atoms):
        classification = "DIRECT_LIKE_SINGLE_ATOM"
    elif not reasons:
        classification = "DEPENDENCY_COMPLETE"
    else:
        classification = "PARTIAL_CHAIN"
    return ChainAudit(classification, expected_depth, expected_atoms,
                      len(ir.relation_atoms), depth, branches, anchor_ok, trigger_ok,
                      binding_ok, direction_ok, projection_ok, coverage, tuple(reasons))


def classify_dependency(question: str, ir: UnifiedQueryIR) -> str:
    return audit_chain(question, ir).classification


def _repair_anchor_spans(question: str, ir: UnifiedQueryIR) -> UnifiedQueryIR:
    designated = designated_entity_spans(question)
    if not designated or not ir.anchors: return ir
    replacements: list[Anchor] = []
    used = set()
    comparison_op = ir.operation in {
        Operation.BOOLEAN_EQUALITY, Operation.BOOLEAN_PREDICATE,
        Operation.ENTITY_SELECTION, Operation.TEMPORAL_COMPARISON,
        Operation.NUMERIC_COMPARISON,
    }
    # When a syntactically explicit comparison produced exactly two spans, use
    # their question order.  This repairs e.g. "Bread And Tulips and Violent
    # Shit films" without relying on entity dictionaries or benchmark labels.
    ordered_pair = sorted(designated, key=lambda value: _span(question, value)[0])
    if comparison_op and len(ir.anchors) == 2 and len(ordered_pair) == 2:
        return replace(
            ir,
            anchors=tuple(replace(anchor, surface=value, source="QUESTION_MAXIMAL_SPAN_V4", confidence=.99)
                          for anchor, value in zip(ir.anchors, ordered_pair)),
            parser_trace=(*ir.parser_trace, "anchor_span_repair=v4:explicit_pair"),
        )
    for anchor in ir.anchors:
        candidates = [value for value in designated if _norm_key(anchor.surface) in _norm_key(value)
                      and value not in used]
        if candidates:
            value = max(candidates, key=len); used.add(value)
            replacements.append(replace(anchor, surface=value, source="QUESTION_MAXIMAL_SPAN_V4", confidence=.99))
        else:
            replacements.append(anchor)
    return replace(ir, anchors=tuple(replacements), parser_trace=(*ir.parser_trace, "anchor_span_repair=v4"))


def _implicit_movie_join(question: str) -> UnifiedQueryIR | None:
    match = re.fullmatch(r"\s*(.+?)\s+appeared in what movie that was directed by\s+(.+?)\?\s*", question, re.I)
    if not match: return None
    actor, director = (value.strip(" ,.") for value in match.groups())
    anchors = (Anchor("a_actor", actor, "PERSON", "QUESTION_SPAN_V4", .99),
               Anchor("a_director", director, "PERSON", "QUESTION_SPAN_V4", .99))
    answer = TypedVariable("v_movie", "WORK", "ANSWER", False, .95)
    atoms = (RelationAtom("r_appearance", "a_actor", "appeared_in", "v_movie", "FORWARD",
                          "appeared in", "QUESTION_SEMANTIC_V4", .95, True),
             RelationAtom("r_director", "a_director", "director", "v_movie", "REVERSE",
                          "directed by", "QUESTION_SEMANTIC_V4", .95, True))
    edges = tuple(DependencyEdge(a.subject, a.object, "RELATION", a.id) for a in atoms)
    ir = UnifiedQueryIR(question, Operation.CONSTRAINT_FILTER, anchors, (answer,), atoms,
                        (), (), (), (), Projection("v_movie", "WORK"), edges,
                        1, 2, .95, QueryStatus.COMPLETE, (),
                        (f"parser={VERSION}", "implicit_movie_join=true", "gold_access=false"),
                        runtime_gold_access=False)
    if any(issue.fatal for issue in validate_ir(ir)): return None
    return ir


def repair_chain(question: str, ir: UnifiedQueryIR) -> ChainRepairResult:
    before = audit_chain(question, ir)
    candidates: list[tuple[str, UnifiedQueryIR]] = [("INPUT", ir), ("INPUT_MAXIMAL_SPAN", _repair_anchor_spans(question, ir))]
    semantic = select_semantic_candidate(question).selected_ir
    candidates.extend((("SEMANTIC_SELECTOR", semantic),
                       ("SEMANTIC_SELECTOR_MAXIMAL_SPAN", _repair_anchor_spans(question, semantic))))
    implicit = _implicit_movie_join(question)
    if implicit is not None: candidates.append(("IMPLICIT_MOVIE_JOIN", implicit))
    unique: dict[str, tuple[str, UnifiedQueryIR]] = {}
    for origin, candidate in candidates: unique.setdefault(candidate.canonical_hash(), (origin, candidate))
    audited = [(origin, candidate, audit_chain(question, candidate)) for origin, candidate in unique.values()]
    rank = {"DEPENDENCY_COMPLETE": 3, "PARTIAL_CHAIN": 2, "DIRECT_LIKE_SINGLE_ATOM": 1}
    origin, selected, after = max(audited, key=lambda row: (
        rank[row[2].classification], row[2].anchor_span_integrity,
        row[2].visible_dependencies_covered, -len(row[2].reasons)))
    if after.classification != "DEPENDENCY_COMPLETE" and selected.status == QueryStatus.COMPLETE:
        selected = replace(selected, status=QueryStatus.PARTIAL,
                           unsupported_reasons=tuple(dict.fromkeys((*selected.unsupported_reasons,
                               "EXECUTABLE_DEPENDENCY_INCOMPLETE", *after.reasons))),
                           parser_trace=(*selected.parser_trace, f"chain_repair={VERSION}", "complete=false"))
        after = audit_chain(question, selected)
    return ChainRepairResult(selected, origin,
                             "REPAIRED_COMPLETE" if after.classification == "DEPENDENCY_COMPLETE" else "PARTIAL",
                             before, after, tuple((name, audit) for name, _, audit in audited))


def _write_csv(path: Path, rows: list[dict[str, Any]]) -> None:
    fields = list(dict.fromkeys(key for row in rows for key in row))
    with path.open("w", encoding="utf-8", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=fields, extrasaction="ignore")
        writer.writeheader(); writer.writerows(rows)


def main() -> None:
    parser = argparse.ArgumentParser(); parser.add_argument("--output", type=Path, default=DEFAULT_OUT)
    args = parser.parse_args(); args.output.mkdir(parents=True, exist_ok=True)
    if hashlib.sha256(MANIFEST.read_bytes()).hexdigest() != EXPECTED_SHA:
        raise RuntimeError("fixed manifest hash mismatch")
    manifest = json.loads(MANIFEST.read_text(encoding="utf-8"))
    posthoc = {(r["dataset"], r["qid"]): r for r in csv.DictReader(
        (SOURCE / "repair_regression_results.csv").open(encoding="utf-8"))}
    span_rows, relation_rows, dependency_rows = [], [], []
    for dataset, block in manifest["datasets"].items():
        for order, ref in enumerate(block["items"]):
            qid, question = str(ref["qid"]), str(ref["question"])
            initial = select_semantic_candidate(question).selected_ir
            result = repair_chain(question, initial); repaired = result.selected_ir
            _, initial_spans = _anchor_integrity(question, initial)
            _, repaired_spans = _anchor_integrity(question, repaired)
            span_rows.append({"dataset": dataset, "qid": qid, "manifest_order": order,
                              "question": question, "before_spans_json": json.dumps(initial_spans, ensure_ascii=False),
                              "after_spans_json": json.dumps(repaired_spans, ensure_ascii=False),
                              "before_integrity": result.before.anchor_span_integrity,
                              "after_integrity": result.after.anchor_span_integrity,
                              "repaired": result.before.anchor_span_integrity != result.after.anchor_span_integrity,
                              "runtime_gold_access": False})
            relation_rows.append({"dataset": dataset, "qid": qid, "manifest_order": order,
                                  "selected_origin": result.selected_origin,
                                  "operation": repaired.operation.value,
                                  "answer_type": repaired.projection.answer_type if repaired.projection else "",
                                  "relation_atoms_json": json.dumps([asdict(a) for a in repaired.relation_atoms], ensure_ascii=False),
                                  "dependency_edges_json": json.dumps([asdict(e) for e in repaired.dependency_edges], ensure_ascii=False),
                                  "relation_trigger_integrity": result.after.relation_trigger_integrity,
                                  "variable_binding_integrity": result.after.variable_binding_integrity,
                                  "direction_integrity": result.after.direction_integrity,
                                  "projection_integrity": result.after.projection_integrity,
                                  "runtime_gold_access": False})
            old = posthoc[(dataset, qid)]
            dependency_rows.append({"dataset": dataset, "qid": qid, "manifest_order": order,
                                    "question": question, "before_class": result.before.classification,
                                    "after_class": result.after.classification,
                                    "repair_status": result.status, "selected_origin": result.selected_origin,
                                    **{f"after_{key}": value for key, value in result.after.to_dict().items()},
                                    "actual_hops_posthoc": old["actual_hops"],
                                    "gold_hop_match_posthoc": old["repair_gold_hop_match_posthoc"],
                                    "gold_relation_match_posthoc": old["repair_gold_relation_match_posthoc"],
                                    "runtime_gold_access": False})
    _write_csv(args.output / "entity_span_integrity.csv", span_rows)
    _write_csv(args.output / "relation_and_variable_binding_audit.csv", relation_rows)
    _write_csv(args.output / "dependency_completeness_audit.csv", dependency_rows)
    summary = {"status": "PASS", "version": VERSION, "manifest_sha256": EXPECTED_SHA, "rows": 900,
               "runtime_gold_access": False, "api_calls": 0, "gpu_calls": 0, "reader_calls": 0,
               "datasets": {}}
    for dataset in manifest["datasets"]:
        deps = [r for r in dependency_rows if r["dataset"] == dataset]
        spans = [r for r in span_rows if r["dataset"] == dataset]
        summary["datasets"][dataset] = {
            "before_classes": dict(Counter(r["before_class"] for r in deps)),
            "after_classes": dict(Counter(r["after_class"] for r in deps)),
            "anchor_integrity_before": sum(r["before_integrity"] for r in spans),
            "anchor_integrity_after": sum(r["after_integrity"] for r in spans),
            "anchor_repairs": sum(r["repaired"] for r in spans),
            "selected_origins": dict(Counter(r["selected_origin"] for r in deps)),
        }
    (args.output / "chain_semantics_summary.json").write_text(
        json.dumps(summary, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(json.dumps(summary, ensure_ascii=False, indent=2))


if __name__ == "__main__": main()
