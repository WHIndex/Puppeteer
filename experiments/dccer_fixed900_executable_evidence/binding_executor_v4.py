#!/usr/bin/env python3
"""Unified binding-table material generator with deterministic execution.

The only semantic input is a Gold-blind UnifiedQueryIR and an optional target
that was frozen independently of Gold.  Facts, operator inputs and the final
projection are rendered from one binding table; the renderer never samples a
second value.
"""
from __future__ import annotations

import argparse
import csv
from dataclasses import asdict, dataclass
import hashlib
import json
import re
from pathlib import Path
from typing import Any, Iterable

from experiments.dccer_cross_dataset_generalization.unified_query_ir import (
    Operation, QueryStatus, UnifiedQueryIR, validate_ir,
)
from experiments.dccer_fixed900_bottleneck_repair.semantic_candidate_selector import (
    select_semantic_candidate,
)


VERSION = "dccer-fixed900-binding-executor-v4-20261129"
ROOT = Path(__file__).resolve().parents[2]
MANIFEST = ROOT / "runs/20261129_163347_dccer_cross_dataset_generalization/confirmation_manifest.json"
EXPECTED_SHA = "86f450182bf81c26b3f2d42713fab7ffbf0c4b7534f7f328822a182f34eb3fcb"
DEFAULT_OUT = ROOT / "runs/20261129_175700_dccer_fixed900_executable_evidence"

SINGLE_VALUED = {
    "director", "date_of_birth", "date_of_death", "place_of_birth",
    "place_of_death", "cause_of_death", "country", "nationality",
    "father", "mother", "spouse", "population", "publication_date",
    "formed_or_founded", "location", "located_in", "capital_of",
}
MULTI_VALUED = {
    "award_received", "occupation", "performer", "cast_member_or_role",
    "child", "sibling", "borders", "affiliation", "sports_team",
}


def _norm(value: Any) -> str:
    return re.sub(r"\s+", " ", str(value).casefold()).strip()


def _seed(question: str, salt: str) -> int:
    return int(hashlib.sha256((VERSION + "\0" + question + "\0" + salt).encode()).hexdigest()[:16], 16)


def _safe(value: Any) -> str:
    return str(value).replace("\\", "\\\\").replace('"', '\\"').replace("\n", " ")


_INVALID_ANCHOR_SURFACES = {
    "a", "an", "the", "that", "which", "who", "whom", "whose", "what",
    "film", "movie", "book", "song", "album", "work", "person", "place",
}


def _expand_title_anchor(question: str, surface: str) -> str:
    """Repair a parser-truncated title using question text only.

    The V3 parser occasionally treats the first relative-looking token inside a
    proper title as the start of a query clause (for example, ``The Man Who
    Loved Redheads``).  Expansion is deliberately conservative: it is allowed
    only when a work designator immediately precedes the existing surface and
    the candidate is the final noun phrase.  Query clauses such as ``that was
    directed by ...`` remain outside the title.
    """
    if not surface or _norm(surface) in _INVALID_ANCHOR_SURFACES:
        return surface
    match = re.search(r"\b" + re.escape(surface) + r"\b", question, flags=re.IGNORECASE)
    if not match:
        return surface
    prefix = question[:match.start()]
    if not re.search(r"\b(?:film|movie|book|novel|song|album|play|series|work)\s+$", prefix,
                     flags=re.IGNORECASE):
        return surface
    tail = question[match.start():].strip().rstrip("? .")
    # Lower-case auxiliaries mark an actual query clause.  A relative pronoun
    # followed by a lexical title verb ("Who Loved") is intentionally retained.
    boundary = re.search(
        r"(?:,|;)\s*|\s+(?:that|which|who|whose)\s+(?=(?:was|were|is|are|has|have|had|does|do|did)\b)",
        tail,
    )
    candidate = tail[:boundary.start()].strip() if boundary else tail
    if _norm(candidate).startswith(_norm(surface)) and len(candidate) > len(surface):
        return candidate
    return surface


def _visible_relation_lower_bound(question: str) -> int:
    """Conservative lower bound on relations explicitly required by the text."""
    # A typed head followed by a relative passive clause necessarily exposes a
    # relation into the head and another relation constraining it.  This catches
    # silent one-edge collapses without relying on Gold decompositions.
    if re.search(
        r"\b(?:what|which)\s+(?:film|movie|book|song|person|place|country|city|entity)\b.*"
        r"\b(?:that|which|who)\s+(?:was|were|is|are|has|have|had)\b",
        question,
        flags=re.IGNORECASE,
    ):
        return 2
    return 1


def _typed_value(value_type: str, question: str, variable_id: str, used: set[str]) -> Any:
    typ = value_type.upper()
    index = _seed(question, variable_id) % 800 + 100
    if typ in {"DATE", "YEAR"}:
        candidate: Any = 1100 + index
    elif typ in {"NUMBER", "COUNT", "INTEGER"}:
        candidate = 2 + index % 47
    elif typ in {"BOOLEAN"}:
        candidate = False
    else:
        prefix = {
            "PERSON": "Synthetic Person", "HUMAN": "Synthetic Person",
            "LOCATION": "Synthetic Place", "PLACE": "Synthetic Place",
            "COUNTRY": "Synthetic Country", "NATIONALITY": "Synthetic Country",
            "ORGANIZATION": "Synthetic Organization", "ORG": "Synthetic Organization",
            "WORK": "Synthetic Work", "FILM": "Synthetic Film",
            "BOOK": "Synthetic Book", "SONG": "Synthetic Song",
            "CAUSE": "Synthetic Cause", "CAUSE_OF_DEATH": "Synthetic Cause",
        }.get(typ, "Synthetic Entity")
        candidate = f"{prefix} {index}"
    key = _norm(candidate)
    suffix = 1
    while key in used:
        if isinstance(candidate, int): candidate += 1
        else: candidate = f"{candidate}-{suffix}"; suffix += 1
        key = _norm(candidate)
    used.add(key)
    return candidate


@dataclass(frozen=True)
class EvidenceFact:
    atom_id: str
    subject_id: str
    subject: Any
    predicate: str
    object_id: str
    object: Any
    subject_type: str
    object_type: str
    direction: str


@dataclass(frozen=True)
class V4Material:
    status: str
    frozen_target: str | None
    projected_target: str
    target_type: str
    binding_table: tuple[dict[str, Any], ...]
    evidence_facts: tuple[dict[str, Any], ...]
    execution_trace: tuple[dict[str, Any], ...]
    material_text: str
    formally_valid: bool
    internally_consistent: bool
    dependency_complete: bool
    failures: tuple[str, ...]
    token_estimate: int
    generator_version: str = VERSION
    runtime_gold_access: bool = False

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


def _render_fact(fact: EvidenceFact) -> str:
    return (
        f'FACT[{fact.atom_id}]: "{_safe(fact.subject)}" --{fact.predicate}--> '
        f'"{_safe(fact.object)}" [subject_type={fact.subject_type}; '
        f'object_type={fact.object_type}; direction={fact.direction}].'
    )


def _branch_anchor_for_input(ir: UnifiedQueryIR, input_id: str,
                             bindings: dict[str, Any]) -> str | None:
    """Resolve a comparison input back to its unique originating anchor."""
    parents: dict[str, list[str]] = {}
    for edge in ir.dependency_edges:
        parents.setdefault(edge.target, []).append(edge.source)
    anchors = {anchor.id: str(bindings.get(anchor.id, anchor.surface)) for anchor in ir.anchors}
    active = [input_id]; seen = set()
    found = []
    while active:
        node = active.pop()
        if node in seen: continue
        seen.add(node)
        if node in anchors: found.append(anchors[node])
        active.extend(parents.get(node, ()))
    return found[0] if len(set(found)) == 1 else None


def _target_type(ir: UnifiedQueryIR) -> str:
    return ir.projection.answer_type if ir.projection else "ENTITY"


def _default_target(ir: UnifiedQueryIR, bindings: dict[str, Any]) -> str:
    if ir.operation in {Operation.BOOLEAN_EQUALITY, Operation.BOOLEAN_PREDICATE}:
        return "yes" if _seed(ir.question, "boolean-target") % 2 == 0 else "no"
    if ir.operation in {Operation.ENTITY_SELECTION, Operation.TEMPORAL_COMPARISON, Operation.NUMERIC_COMPARISON}:
        if len(ir.anchors) >= 2:
            anchor = ir.anchors[_seed(ir.question, "selection-target") % len(ir.anchors)]
            return str(bindings.get(anchor.id, anchor.surface))
        return ""
    if ir.operation == Operation.AGGREGATION:
        return str(2 + _seed(ir.question, "count-target") % 5)
    return str(bindings.get(ir.projection.variable, "")) if ir.projection else ""


def _set_binding(bindings: dict[str, Any], key: str, value: Any) -> None:
    bindings[key] = value


def _execute_operator(ir: UnifiedQueryIR, bindings: dict[str, Any], desired: str,
                      failures: list[str]) -> list[dict[str, Any]]:
    trace: list[dict[str, Any]] = []
    op = ir.operation
    if op in {Operation.BOOLEAN_EQUALITY, Operation.BOOLEAN_PREDICATE}:
        if not ir.comparisons or len(ir.comparisons[0].inputs) < 2:
            failures.append("COMPARISON_NODE_MISSING"); return trace
        if desired not in {"yes", "no"}:
            failures.append("BOOLEAN_TARGET_INVALID"); return trace
        left_id, right_id = ir.comparisons[0].inputs[:2]
        if desired == "yes":
            _set_binding(bindings, right_id, bindings[left_id])
        elif _norm(bindings[left_id]) == _norm(bindings[right_id]):
            value = bindings[right_id]
            _set_binding(bindings, right_id, value + 1 if isinstance(value, int) else f"{value}-different")
        result = "yes" if _norm(bindings[left_id]) == _norm(bindings[right_id]) else "no"
        _set_binding(bindings, ir.comparisons[0].output, result)
        trace.append({"id": ir.comparisons[0].id, "operator": "EQUAL",
                      "input_ids": [left_id, right_id], "input_values": [bindings[left_id], bindings[right_id]],
                      "result": result})
    elif op in {Operation.ENTITY_SELECTION, Operation.TEMPORAL_COMPARISON, Operation.NUMERIC_COMPARISON}:
        if not ir.comparisons or len(ir.comparisons[0].inputs) < 2:
            failures.append("COMPARISON_NODE_MISSING"); return trace
        comparison = ir.comparisons[0]
        operator = comparison.operator.upper()
        candidates = [_branch_anchor_for_input(ir, value, bindings) for value in comparison.inputs[:2]]
        if any(value is None for value in candidates) or desired not in candidates:
            failures.append("SELECTION_TARGET_NOT_BRANCH_ANCHOR"); return trace
        if operator not in {"ARGMIN", "ARGMAX"}:
            failures.append("SELECT_SEMANTICS_UNDERSPECIFIED"); return trace
        win = candidates.index(desired); lose = 1 - win
        low, high = (1901, 1977)
        values = [None, None]
        values[win] = low if operator == "ARGMIN" else high
        values[lose] = high if operator == "ARGMIN" else low
        for key, value in zip(comparison.inputs[:2], values): _set_binding(bindings, key, value)
        computed_index = values.index(min(values) if operator == "ARGMIN" else max(values))
        computed = candidates[computed_index]
        _set_binding(bindings, comparison.output, computed)
        trace.append({"id": comparison.id, "operator": operator,
                      "input_ids": list(comparison.inputs[:2]), "input_values": values,
                      "candidate_anchors": candidates, "result": computed})
    elif op == Operation.AGGREGATION:
        if not ir.aggregations:
            failures.append("AGGREGATION_NODE_MISSING"); return trace
        aggregation = ir.aggregations[0]; operator = aggregation.operator.upper()
        try: requested = int(desired)
        except (TypeError, ValueError): requested = -1
        if operator == "COUNT":
            if requested < 0: failures.append("COUNT_TARGET_INVALID"); return trace
            items = [f"Synthetic Item {index + 1}" for index in range(requested)]
            _set_binding(bindings, aggregation.input, items)
            result: Any = len(items)
        elif operator in {"MIN", "MAX"}:
            try: requested_value = int(desired)
            except (TypeError, ValueError): failures.append("AGGREGATION_TARGET_INVALID"); return trace
            items = [requested_value, requested_value + 7] if operator == "MIN" else [requested_value - 7, requested_value]
            _set_binding(bindings, aggregation.input, items)
            result = min(items) if operator == "MIN" else max(items)
        else:
            failures.append("UNSUPPORTED_AGGREGATION_OPERATOR"); return trace
        _set_binding(bindings, aggregation.output, result)
        trace.append({"id": aggregation.id, "operator": operator,
                      "input_ids": [aggregation.input], "input_values": [items], "result": result})
    elif op == Operation.SET_INTERSECTION:
        if not ir.joins or len(ir.joins[0].inputs) < 2:
            failures.append("JOIN_NODE_MISSING"); return trace
        join = ir.joins[0]
        common = desired
        for index, key in enumerate(join.inputs):
            _set_binding(bindings, key, [common, f"Branch Item {index + 1}"])
        result_set = set(map(str, bindings[join.inputs[0]]))
        for key in join.inputs[1:]: result_set &= set(map(str, bindings[key]))
        result = sorted(result_set)[0] if len(result_set) == 1 else ""
        _set_binding(bindings, join.output, result)
        trace.append({"id": join.id, "operator": "INTERSECTION",
                      "input_ids": list(join.inputs), "input_values": [bindings[x] for x in join.inputs],
                      "result": result})
    return trace


def _dependency_complete(ir: UnifiedQueryIR, facts: list[EvidenceFact], failures: list[str]) -> bool:
    if ir.status != QueryStatus.COMPLETE or len(facts) != len(ir.relation_atoms): return False
    if any(f.direction != "FORWARD" for f in facts): return False
    realized = {fact.atom_id for fact in facts}
    if any(atom.id not in realized for atom in ir.relation_atoms): return False
    if ir.operation in {Operation.BOOLEAN_EQUALITY, Operation.BOOLEAN_PREDICATE,
                        Operation.ENTITY_SELECTION, Operation.TEMPORAL_COMPARISON,
                        Operation.NUMERIC_COMPARISON} and not ir.comparisons: return False
    if ir.operation == Operation.AGGREGATION and not ir.aggregations: return False
    return not any(code in failures for code in (
        "VARIABLE_BINDING_ERROR", "PROJECTION_MISMATCH",
        "ANCHOR_BOUNDARY_INVALID", "VISIBLE_DEPENDENCY_MISSING",
    ))


def generate_v4(ir: UnifiedQueryIR, frozen_target: str | None = None) -> V4Material:
    failures: list[str] = []
    fatal = [issue.code for issue in validate_ir(ir) if issue.fatal]
    if ir.status != QueryStatus.COMPLETE: failures.append("QUERY_IR_NOT_COMPLETE")
    failures.extend("IR_" + issue for issue in fatal)
    if not ir.anchors: failures.append("ANCHOR_MISSING")
    if not ir.relation_atoms: failures.append("RELATION_ATOMS_MISSING")
    if any(not atom.resolved or not atom.predicate or atom.predicate.startswith("unresolved_") for atom in ir.relation_atoms):
        failures.append("RELATION_SEMANTICS_UNKNOWN")
    if any(atom.direction != "FORWARD" for atom in ir.relation_atoms): failures.append("UNSUPPORTED_RELATION_DIRECTION")
    if len(ir.relation_atoms) < _visible_relation_lower_bound(ir.question):
        failures.append("VISIBLE_DEPENDENCY_MISSING")

    used = set(); bindings: dict[str, Any] = {}; types: dict[str, str] = {}; source_surfaces: dict[str, str] = {}
    for anchor in ir.anchors:
        surface = _expand_title_anchor(ir.question, anchor.surface)
        if _norm(surface) in _INVALID_ANCHOR_SURFACES:
            failures.append("ANCHOR_BOUNDARY_INVALID")
        bindings[anchor.id] = surface
        source_surfaces[anchor.id] = anchor.surface
        types[anchor.id] = anchor.entity_type
        used.add(_norm(surface))
    for variable in ir.variables:
        types[variable.id] = variable.value_type
        bindings[variable.id] = _typed_value(variable.value_type, ir.question, variable.id, used)

    desired = str(frozen_target) if frozen_target is not None else _default_target(ir, bindings)
    if not desired: failures.append("TARGET_DISCOVERY_FAILED")
    if ir.operation not in {Operation.BOOLEAN_EQUALITY, Operation.BOOLEAN_PREDICATE,
                            Operation.ENTITY_SELECTION, Operation.TEMPORAL_COMPARISON,
                            Operation.NUMERIC_COMPARISON, Operation.AGGREGATION,
                            Operation.SET_INTERSECTION} and ir.projection:
        _set_binding(bindings, ir.projection.variable, desired)
    trace = _execute_operator(ir, bindings, desired, failures)

    facts: list[EvidenceFact] = []
    for atom in ir.relation_atoms:
        if atom.subject not in bindings or atom.object not in bindings:
            failures.append("VARIABLE_BINDING_ERROR"); continue
        facts.append(EvidenceFact(
            atom.id, atom.subject, bindings[atom.subject], atom.predicate,
            atom.object, bindings[atom.object], types.get(atom.subject, "ENTITY"),
            types.get(atom.object, "ENTITY"), atom.direction,
        ))

    conflicts = []
    by_key: dict[tuple[str, str], set[str]] = {}
    for fact in facts:
        by_key.setdefault((_norm(fact.subject), fact.predicate), set()).add(_norm(fact.object))
    for (subject, predicate), values in by_key.items():
        if len(values) > 1 and predicate in SINGLE_VALUED and predicate not in MULTI_VALUED:
            conflicts.append(f"{subject}:{predicate}")
    if conflicts: failures.append("SINGLE_VALUED_ATTRIBUTE_CONFLICT")

    projected: Any = bindings.get(ir.projection.variable, "") if ir.projection else ""
    if str(projected) != desired:
        failures.append("PROJECTION_MISMATCH")
    fact_lines = [_render_fact(fact) for fact in facts]
    exec_lines = [
        f'EXEC[{row["id"]}]: {row["operator"]}(inputs={json.dumps(row["input_values"], ensure_ascii=False)}) '
        f'-> "{_safe(row["result"])}".' for row in trace
    ]
    answer_line = f'ANSWER: "{_safe(projected)}" [type={_target_type(ir)}].' if projected != "" else ""
    material = " ".join([*fact_lines, *exec_lines, answer_line]).strip()
    token_estimate = max(1, (len(material.encode()) + 3) // 4)
    if token_estimate > 512: failures.append("DOCUMENT_BUDGET_EXCEEDED")
    complete = _dependency_complete(ir, facts, failures)
    internally_consistent = not conflicts and "PROJECTION_MISMATCH" not in failures and not any(
        value.startswith("UNSUPPORTED_") or value.endswith("_INVALID") for value in failures
    )
    status = "MATERIAL_READY" if not failures and complete else "ABSTAIN"
    table = tuple({
        "id": key, "type": types.get(key, "ENTITY"), "value": value,
        **({"source_surface": source_surfaces[key]} if key in source_surfaces else {}),
    } for key, value in bindings.items())
    return V4Material(
        status, frozen_target, str(projected), _target_type(ir), table,
        tuple(asdict(fact) for fact in facts), tuple(trace), material if status == "MATERIAL_READY" else "",
        status == "MATERIAL_READY", internally_consistent, complete, tuple(dict.fromkeys(failures)),
        token_estimate,
    )


def _write_csv(path: Path, rows: list[dict[str, Any]]) -> None:
    fields = list(dict.fromkeys(key for row in rows for key in row))
    with path.open("w", encoding="utf-8", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=fields); writer.writeheader(); writer.writerows(rows)


def run_fixed900(out: Path) -> dict[str, Any]:
    actual = hashlib.sha256(MANIFEST.read_bytes()).hexdigest()
    if actual != EXPECTED_SHA: raise RuntimeError("fixed manifest hash mismatch")
    manifest = json.loads(MANIFEST.read_text(encoding="utf-8")); rows = []; comparisons = []
    for dataset, block in manifest["datasets"].items():
        for order, ref in enumerate(block["items"]):
            question = str(ref["question"]); selection = select_semantic_candidate(question); ir = selection.selected_ir
            material = generate_v4(ir); record = {
                "dataset": dataset, "qid": str(ref["qid"]), "manifest_order": order,
                "question": question, "selection_status": selection.selection_status,
                "ir_status": ir.status.value, "operation": ir.operation.value,
                "anchor_surfaces": json.dumps([a.surface for a in ir.anchors], ensure_ascii=False),
                "relation_atom_count": len(ir.relation_atoms), "predicted_hop_depth": ir.hop_count,
                "status": material.status, "projected_target": material.projected_target,
                "target_type": material.target_type, "formally_valid": material.formally_valid,
                "internally_consistent": material.internally_consistent,
                "dependency_complete": material.dependency_complete,
                "failures": "|".join(material.failures),
                "binding_table_json": json.dumps(material.binding_table, ensure_ascii=False),
                "evidence_facts_json": json.dumps(material.evidence_facts, ensure_ascii=False),
                "execution_trace_json": json.dumps(material.execution_trace, ensure_ascii=False),
                "material_text": material.material_text, "token_estimate": material.token_estimate,
                "runtime_gold_access": False,
            }; rows.append(record)
            if ir.operation in {Operation.BOOLEAN_EQUALITY, Operation.BOOLEAN_PREDICATE,
                                Operation.ENTITY_SELECTION, Operation.TEMPORAL_COMPARISON,
                                Operation.NUMERIC_COMPARISON, Operation.AGGREGATION}:
                comparisons.append(record)
    _write_csv(out / "binding_table_audit.csv", rows)
    _write_csv(out / "comparison_execution_audit.csv", comparisons)
    summary = {"status": "PASS", "manifest_sha256": actual, "rows": len(rows),
               "api_calls": 0, "gpu_calls": 0, "reader_calls": 0, "datasets": {}}
    for dataset in manifest["datasets"]:
        group = [row for row in rows if row["dataset"] == dataset]
        summary["datasets"][dataset] = {
            "n": len(group), "material_ready": sum(row["status"] == "MATERIAL_READY" for row in group),
            "internally_consistent": sum(row["internally_consistent"] for row in group),
            "dependency_complete": sum(row["dependency_complete"] for row in group),
            "single_atom_ready": sum(row["status"] == "MATERIAL_READY" and row["relation_atom_count"] == 1 for row in group),
            "multi_atom_ready": sum(row["status"] == "MATERIAL_READY" and row["relation_atom_count"] >= 2 for row in group),
        }
    (out / "v4_generation_summary.json").write_text(json.dumps(summary, ensure_ascii=False, indent=2) + "\n")
    return summary


def main() -> None:
    parser = argparse.ArgumentParser(); parser.add_argument("--output", type=Path, default=DEFAULT_OUT)
    args = parser.parse_args(); args.output.mkdir(parents=True, exist_ok=True)
    print(json.dumps(run_fixed900(args.output), ensure_ascii=False, indent=2))


if __name__ == "__main__": main()
