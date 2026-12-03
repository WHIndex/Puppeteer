"""Strict Gold-blind material generator for the fixed-900 repair study.

V3 preserves the V2 interface while fixing deterministic Boolean collisions
and enforcing explicit operator nodes.  It accepts only a predicted IR plus
optional observable grounded facts; no QID, answer, or support annotation is
part of the interface.
"""
from __future__ import annotations

import re
from typing import Any, Mapping, Sequence

from experiments.dccer_cross_dataset_generalization.unified_query_ir import (
    Operation,
    QueryStatus,
    UnifiedQueryIR,
    validate_ir,
)
from experiments.dccer_fixed900_target_generalization.target_generator_v2 import (
    Material,
    _predicate,
    _selection_candidates,
    _tokens,
    _type_value,
    _unknown_predicate,
    choose_target,
)


VERSION = "dccer-fixed900-material-v3-strict-20261129"


def _different_value(value_type: str, question: str, avoid: str) -> str:
    """Return a deterministic typed value different from ``avoid``.

    V2 made only one re-sampling attempt, so a four-element value pool could
    collide a second time and make a requested Boolean ``no`` impossible.
    The bounded deterministic search is guaranteed to find another member for
    all built-in pools.  The fallback is retained for future singleton types.
    """
    for index in range(64):
        candidate = _type_value(value_type, question, f"strict-different-{index}")
        if candidate.casefold() != avoid.casefold():
            return candidate
    return f"Distinct {value_type.title()} Value"


def generate_v3(
    ir: UnifiedQueryIR,
    source_mode: str = "PURE_SYNTHETIC",
    grounded_facts: Sequence[Mapping[str, Any]] = (),
) -> Material:
    failures: list[str] = []
    issues = [issue.code for issue in validate_ir(ir) if issue.fatal]
    if ir.status != QueryStatus.COMPLETE:
        failures.append("QUERY_IR_NOT_COMPLETE")
    if issues:
        failures.extend("IR_" + issue for issue in issues)

    relation_ok = bool(ir.relation_atoms) and all(
        not _unknown_predicate(atom.predicate) and atom.resolved
        for atom in ir.relation_atoms
    )
    if not relation_ok:
        failures.append("RELATION_SEMANTICS_UNKNOWN")

    # Operators must be represented explicitly.  A COMPLETE label alone is
    # never enough to invent an aggregation/comparison after parsing.
    if ir.operation == Operation.AGGREGATION and not ir.aggregations:
        failures.append("AGGREGATION_NODE_MISSING")
    if ir.operation in {
        Operation.BOOLEAN_EQUALITY,
        Operation.BOOLEAN_PREDICATE,
        Operation.ENTITY_SELECTION,
        Operation.TEMPORAL_COMPARISON,
        Operation.NUMERIC_COMPARISON,
    } and not ir.comparisons:
        failures.append("COMPARISON_NODE_MISSING")

    target, target_type = choose_target(ir)
    if not target:
        failures.append("TARGET_GENERATION_ERROR")

    candidates = _selection_candidates(ir)
    surface_ok = bool(target and "\n" not in target and len(target) <= 160)
    type_ok = True
    if target_type == "BOOLEAN":
        surface_ok = surface_ok and target in {"yes", "no"}
        type_ok = target in {"yes", "no"}
    if ir.operation in {
        Operation.ENTITY_SELECTION,
        Operation.TEMPORAL_COMPARISON,
        Operation.NUMERIC_COMPARISON,
    }:
        surface_ok = surface_ok and target in candidates
        type_ok = target in candidates
    if ir.operation == Operation.AGGREGATION:
        type_ok = target.isdigit()
    if not surface_ok:
        failures.append("TARGET_SURFACE_ERROR")
    if not type_ok:
        failures.append("TARGET_TYPE_ERROR")

    refs = {anchor.id: anchor.surface for anchor in ir.anchors}
    types = {anchor.id: anchor.entity_type for anchor in ir.anchors}
    for variable in ir.variables:
        types[variable.id] = variable.value_type
        refs[variable.id] = _type_value(variable.value_type, ir.question, variable.id)
    if ir.projection:
        refs[ir.projection.variable] = target

    # Bind the values at the *actual comparison inputs*, not the first two
    # generated facts.  For ``no`` a deterministic bounded search guarantees
    # inequality instead of merely hoping a second hash does not collide.
    if ir.comparisons and ir.operation in {
        Operation.BOOLEAN_EQUALITY,
        Operation.BOOLEAN_PREDICATE,
    }:
        inputs = list(ir.comparisons[0].inputs)
        if len(inputs) >= 2:
            if target == "yes":
                refs[inputs[1]] = refs[inputs[0]]
            elif target == "no":
                refs[inputs[1]] = _different_value(
                    types.get(inputs[1], "ENTITY"), ir.question, refs[inputs[0]]
                )

    facts: list[str] = []
    used_atoms: set[str] = set()
    known_atom_ids = {atom.id for atom in ir.relation_atoms}
    for grounded in grounded_facts:
        atom_id = str(grounded.get("atom_id", ""))
        if atom_id in known_atom_ids and all(
            grounded.get(key)
            for key in ("subject", "predicate", "object", "source_doc_id", "source_span")
        ):
            facts.append(
                f"Source {grounded['source_doc_id']} states: "
                f"{grounded['subject']} --{grounded['predicate']}--> {grounded['object']}."
            )
            used_atoms.add(atom_id)

    for atom in ir.relation_atoms:
        if atom.id in used_atoms:
            continue
        subject = refs.get(atom.subject, atom.subject)
        obj = refs.get(atom.object, atom.object)
        facts.append(f"The {_predicate(atom.predicate)} of {subject} is {obj}.")

    operator_ok = True
    branch_ok = True
    if ir.operation in {Operation.BOOLEAN_EQUALITY, Operation.BOOLEAN_PREDICATE}:
        if not ir.comparisons or len(ir.comparisons[0].inputs) < 2:
            operator_ok = False
            branch_ok = False
        else:
            left, right = (refs.get(value, value) for value in ir.comparisons[0].inputs[:2])
            truth = left.casefold() == right.casefold()
            operator_ok = truth == (target == "yes")
            facts.append(
                f"These compared values are {'equal' if truth else 'different'}, "
                f"so the answer is {target}."
            )
    elif ir.operation in {
        Operation.ENTITY_SELECTION,
        Operation.TEMPORAL_COMPARISON,
        Operation.NUMERIC_COMPARISON,
    }:
        if not ir.comparisons or len(candidates) < 2 or target not in candidates:
            operator_ok = False
            branch_ok = False
        else:
            operator = ir.comparisons[0].operator.upper()
            winner = target
            loser = candidates[1] if target == candidates[0] else candidates[0]
            if operator == "ARGMIN":
                facts.extend(
                    [
                        f"The comparison value of {winner} is 1901.",
                        f"The comparison value of {loser} is 1977.",
                        f"The smaller value selects {winner}.",
                    ]
                )
            elif operator == "ARGMAX":
                facts.extend(
                    [
                        f"The comparison value of {winner} is 1977.",
                        f"The comparison value of {loser} is 1901.",
                        f"The larger value selects {winner}.",
                    ]
                )
            elif operator == "SELECT":
                facts.append(f"Applying SELECT to the two stated branch values selects {winner}.")
            else:
                operator_ok = False
                failures.append("UNSUPPORTED_COMPARISON_OPERATOR")
    elif ir.operation == Operation.AGGREGATION:
        operator_ok = bool(ir.aggregations and target.isdigit())
        if operator_ok:
            aggregation = ir.aggregations[0]
            facts.append(
                f"Applying {aggregation.operator} to the stated matching items gives {target}."
            )

    if not operator_ok:
        failures.append("OPERATOR_LOGIC_ERROR")
    if not branch_ok:
        failures.append("BRANCH_STRUCTURE_ERROR")

    binding_ok = all(
        atom.subject in refs and atom.object in refs for atom in ir.relation_atoms
    )
    if not binding_ok:
        failures.append("VARIABLE_BINDING_ERROR")
    projection_ok = bool(ir.projection and target and refs.get(ir.projection.variable) == target)
    if not projection_ok:
        failures.append("ANSWER_PROJECTION_ERROR")
    if target and (not facts or not facts[-1].endswith(f"{target}.")):
        facts.append(f"Following the stated dependencies, the requested answer is {target}.")

    material_text = " ".join(facts)
    token_estimate = _tokens(material_text)
    budget_ok = token_estimate <= 512
    if not budget_ok:
        failures.append("DOCUMENT_BUDGET_EXCEEDED")

    valid = bool(
        not failures
        and relation_ok
        and binding_ok
        and branch_ok
        and operator_ok
        and projection_ok
        and type_ok
        and surface_ok
        and budget_ok
    )
    return Material(
        "MATERIAL_READY" if valid else "ABSTAIN",
        target,
        target_type,
        material_text if valid else "",
        ir.operation.value,
        valid,
        relation_ok,
        binding_ok,
        branch_ok,
        operator_ok,
        projection_ok,
        type_ok,
        surface_ok,
        budget_ok,
        token_estimate,
        source_mode,
        bool(used_atoms),
        len(used_atoms),
        len(ir.relation_atoms) - len(used_atoms),
        failures[0] if failures else "NONE",
        tuple(failures[1:]),
        generator_version=VERSION,
    )


# A familiar name for callers, while retaining an explicit versioned entry.
generate = generate_v3


__all__ = ["VERSION", "generate", "generate_v3"]
