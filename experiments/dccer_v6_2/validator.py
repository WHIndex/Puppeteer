from __future__ import annotations

import re
from typing import Any, Mapping

from experiments.dccer_cross_dataset_generalization.unified_query_ir import UnifiedQueryIR

from .evidence import norm, scalar
from .ir import question_ir_issues, semantic_dimensions, structural_issues, term_types

VERSION = "dccer-v6.2-question-material-validator-v1-20261130"
_FACT = re.compile(r"^Evidence (\d+): The ([a-z0-9 _-]+) of \[(.*?)\] is \[(.*?)\]\.$", re.I)


def parse_material(text: str) -> list[dict[str, str]]:
    facts = []
    for line in text.splitlines():
        match = _FACT.match(line.strip())
        if match:
            facts.append({"index": match.group(1), "predicate": match.group(2).strip().replace(" ", "_"),
                          "subject": match.group(3).strip(), "object": match.group(4).strip()})
    return facts


def _execute(ir: UnifiedQueryIR, facts: list[dict[str, str]]) -> tuple[str | None, list[str], dict[str, str]]:
    hard: list[str] = []; binding = {a.id: a.surface for a in ir.anchors}
    remaining = {x.id: x for x in ir.relation_atoms}
    while remaining:
        progress = False
        for atom_id, atom in list(remaining.items()):
            if atom.subject not in binding:
                continue
            matches = [x for x in facts if norm(x["subject"]) == norm(binding[atom.subject]) and x["predicate"] == atom.predicate]
            values = {norm(x["object"]): x["object"] for x in matches}
            if len(values) == 1:
                value = next(iter(values.values()))
                if atom.object in binding and norm(binding[atom.object]) != norm(value):
                    hard.append(f"VARIABLE_BINDING_CONFLICT:{atom.object}")
                else:
                    binding[atom.object] = value
                del remaining[atom_id]; progress = True
            elif len(values) > 1:
                hard.append(f"MULTIPLE_VALUES:{atom.id}")
        if not progress:
            break
    hard.extend(f"TEXT_RELATION_MISSING:{x}" for x in sorted(remaining))
    target: str | None = None
    if ir.comparisons:
        comp = ir.comparisons[0]; values = [binding.get(x) for x in comp.inputs]
        if not all(values):
            hard.append("COMPARISON_INPUT_UNBOUND")
        elif comp.operator == "EQUAL":
            target = "yes" if norm(values[0]) == norm(values[1]) else "no"
        elif comp.operator in {"ARGMIN", "ARGMAX"}:
            numbers = [scalar(x) for x in values]
            if any(x is None for x in numbers) or numbers[0] == numbers[1]:
                hard.append("COMPARISON_NOT_DETERMINISTIC")
            else:
                winner = 0 if (numbers[0] < numbers[1]) == (comp.operator == "ARGMIN") else 1
                target = ir.anchors[winner].surface
        else:
            hard.append(f"UNSUPPORTED_COMPARISON_OPERATOR:{comp.operator}")
    elif ir.projection and ir.projection.variable in binding:
        target = binding[ir.projection.variable]
    else:
        hard.append("PROJECTION_UNBOUND")
    return target, hard, binding


def _target_type_ok(answer_type: str, target: str) -> bool:
    typ = answer_type.upper()
    if typ == "DATE":
        return bool(re.search(r"(?<!\d)(?:1[0-9]{3}|20[0-9]{2})(?!\d)", target))
    if typ == "BOOLEAN":
        return norm(target) in {"yes", "no"}
    if typ == "NUMBER":
        return scalar(target) is not None
    if typ in {"LOCATION", "COUNTRY", "NATIONALITY", "PERSON", "WORK", "ORGANIZATION", "CAUSE", "ENTITY", "AWARD"}:
        return bool(re.search(r"[A-Za-zÀ-ž]", target))
    return True


def validate(ir: UnifiedQueryIR, plan: Mapping[str, Any]) -> dict[str, Any]:
    hard = structural_issues(ir); soft: list[str] = []
    material, target = str(plan.get("material", "")), str(plan.get("target", ""))
    if not material: hard.append("NO_MATERIAL")
    if not target: hard.append("NO_TARGET")
    if ir.projection and target and not _target_type_ok(ir.projection.answer_type, target):
        hard.append(f"TARGET_TYPE_INVALID:{ir.projection.answer_type}")
    parsed = parse_material(material)
    if len(parsed) != len(ir.relation_atoms):
        hard.append(f"TEXT_FACT_COUNT:{len(parsed)}!={len(ir.relation_atoms)}")
    computed, execution_hard, bindings = _execute(ir, parsed)
    hard.extend(execution_hard)
    if computed is not None and norm(computed) != norm(target):
        hard.append("TARGET_NOT_DERIVED")
    metadata = {(norm(x.get("subject")), str(x.get("predicate")), norm(x.get("object"))) for x in plan.get("facts", [])}
    textual = {(norm(x["subject"]), x["predicate"], norm(x["object"])) for x in parsed}
    if metadata != textual:
        hard.append("TEXT_IR_FACT_MISMATCH")
    if plan.get("target_status") == "UNCONFIRMED_TARGET":
        soft.append("REFERENCE_OUTCOME_UNCERTAIN")
    if any(x.entity_type == "ENTITY" for x in ir.anchors):
        soft.append("GENERIC_ANCHOR_TYPE")
    hard = list(dict.fromkeys(hard)); soft = list(dict.fromkeys(soft))
    dimensions = semantic_dimensions(ir)
    dimensions.update({
        "MATERIAL_IR_FAITHFUL": "PASS" if "TEXT_IR_FACT_MISMATCH" not in hard else "FAIL",
        "EXECUTION_CORRECT": "PASS" if computed is not None and not execution_hard else "FAIL",
        "TARGET_DERIVABLE_FROM_MATERIAL": "PASS" if computed is not None and norm(computed) == norm(target) else "FAIL",
    })
    return {
        "validator_version": VERSION, "hard_pass": not hard,
        "hard_issues": hard, "soft_risks": soft,
        "computed_target": computed or "", "text_fact_count": len(parsed),
        "expected_fact_count": len(ir.relation_atoms), "text_bindings": bindings,
        "semantic_dimensions": dimensions,
        "question_semantic_alignment": "PASS" if not question_ir_issues(ir) else "FAIL",
        "independent_execution": "PASS" if computed is not None and not execution_hard else "FAIL",
        "runtime_gold_access": False,
    }

