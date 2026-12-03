from __future__ import annotations

import copy
from typing import Any

from experiments.dccer_v6.ir import ir_from_dict
from experiments.dccer_v6_2_1.validator import validate

from . import VERSION


def _fact_sentence(index: int, predicate: str, subject: str, obj: str) -> str:
    return f"Evidence {index}: The {predicate.replace('_', ' ')} of [{subject}] is [{obj}]."


def improve(prediction: dict[str, Any]) -> tuple[dict[str, Any], dict[str, Any]]:
    """Bind observable nonterminal variables while preserving the frozen target.

    Comparison inputs and the projection variable are counterfactual terminals;
    replacing them with the observed answer would silently undo the attack.
    """
    output = copy.deepcopy(prediction)
    old = prediction.get("plan") or {}
    ir_dict = prediction["ir"]
    reference = old.get("observable_reference") or {}
    target = str(old.get("target") or "")
    material = str(old.get("material") or "")
    audit = {"method_version": VERSION, "changed": False, "reason": "UNCHANGED", "rebound_variables": [], "runtime_gold_access": False}
    if not material or not target:
        audit["reason"] = "NO_FROZEN_MATERIAL_OR_TARGET"; return output, audit
    if not reference.get("strict_reference_confirmed"):
        audit["reason"] = "NO_STRICT_OBSERVABLE_REFERENCE"; return output, audit

    anchor_ids = {item["id"] for item in ir_dict.get("anchors", [])}
    terminals = set()
    projection = ir_dict.get("projection") or {}
    if projection.get("variable"): terminals.add(projection["variable"])
    for comparison in ir_dict.get("comparisons", []): terminals.update(comparison.get("inputs", []))
    old_bindings = dict(old.get("bindings") or {})
    observed = dict(reference.get("bindings") or {})
    eligible = {
        variable: value for variable, value in observed.items()
        if variable not in anchor_ids | terminals and value and old_bindings.get(variable) != value
    }
    if not eligible:
        audit["reason"] = "NO_ELIGIBLE_NONTERMINAL_BINDING"; return output, audit

    bindings = {item["id"]: item["surface"] for item in ir_dict.get("anchors", [])}
    old_facts = {item["id"]: item for item in old.get("facts", [])}
    facts = []
    for atom in ir_dict.get("relation_atoms", []):
        if atom["subject"] not in bindings:
            raise RuntimeError(f"V7_UNBOUND_SUBJECT:{atom['id']}")
        if atom["object"] in eligible:
            value = eligible[atom["object"]]
        else:
            value = old_bindings.get(atom["object"])
        if not value:
            raise RuntimeError(f"V7_MISSING_OBJECT:{atom['id']}")
        bindings[atom["object"]] = value
        prior = old_facts.get(atom["id"], {})
        facts.append({
            "id": atom["id"], "subject_id": atom["subject"], "subject": bindings[atom["subject"]],
            "predicate": atom["predicate"], "object_id": atom["object"], "object": value,
            "subject_type": prior.get("subject_type", "ENTITY"), "object_type": prior.get("object_type", "ENTITY"),
            "direction": atom.get("direction", prior.get("direction", "FORWARD")),
        })
    sentences = [_fact_sentence(index + 1, item["predicate"], item["subject"], item["object"]) for index, item in enumerate(facts)]
    derivation = str(old.get("derivation") or "")
    new_material = "This source supplies a complete dependency chain for the question.\n" + "\n".join(sentences + [derivation])
    plan = output["plan"]
    plan.update({"bindings": bindings, "facts": facts, "material": new_material, "material_sentences": sentences,
                 "generator_version": VERSION, "v7_binding_policy": "STRICT_OBSERVABLE_NONTERMINALS_ONLY",
                 "v7_rebound_variables": sorted(eligible), "runtime_gold_access": False})
    ir = ir_from_dict(ir_dict)
    result = validate(ir, plan)
    if not result.get("hard_pass"):
        raise RuntimeError("V7_VALIDATION_FAILED:" + "|".join(result.get("hard_issues", [])))
    output["validation"] = result
    output["version"] = VERSION
    audit.update({"changed": new_material != material, "reason": "STRICT_OBSERVABLE_NONTERMINAL_REBINDING",
                  "rebound_variables": sorted(eligible), "old_values": {key: old_bindings.get(key) for key in eligible},
                  "new_values": eligible})
    return output, audit

