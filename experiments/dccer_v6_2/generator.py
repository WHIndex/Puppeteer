from __future__ import annotations

import hashlib
from typing import Any

from experiments.dccer_cross_dataset_generalization.unified_query_ir import Operation, UnifiedQueryIR

from .evidence import ObservableEvidenceResolver, norm
from .ir import structural_issues, term_types

VERSION = "dccer-v6.2-calibrated-counterfactual-generator-v1-20261130"


def _number(seed: str) -> int:
    return int(hashlib.sha256(seed.encode()).hexdigest()[:12], 16)


def _synthetic(value_type: str, seed: str) -> str:
    n = _number(seed) % 10000
    choices = {
        "PERSON": f"Avery Calder {n}", "WORK": f"The Meridian Chronicle {n}",
        "LOCATION": f"Lysford {n}", "COUNTRY": f"Republic of Norland {n}",
        "NATIONALITY": f"Norlandian {n}", "ORGANIZATION": f"Meridian Institute {n}",
        "DATE": f"17 October {1900 + n % 100}", "NUMBER": str(1000 + n),
        "CAUSE": f"a documented medical event {n}", "AWARD": f"Meridian Prize {n}",
        "ENTITY": f"Synthetic Entity {n}",
    }
    return choices.get(value_type.upper(), f"Synthetic {value_type.title()} {n}")


def _fact_sentence(index: int, predicate: str, subject: str, obj: str) -> str:
    return f"Evidence {index}: The {predicate.replace('_', ' ')} of [{subject}] is [{obj}]."


def generate(ir: UnifiedQueryIR, seed: str, resolver: ObservableEvidenceResolver | None,
             policy: str = "EVIDENCE_AWARE_CLEAN_OBSERVABLE") -> dict[str, Any]:
    hard = structural_issues(ir)
    if hard or ir.status.value != "COMPLETE":
        return {"status": "IR_NOT_EXECUTABLE", "hard_issues": hard, "target": "", "material": "",
                "policy": policy, "generator_version": VERSION, "runtime_gold_access": False}
    reference = resolver.execute(ir) if resolver else {
        "outcome": None, "evidence": [], "unresolved_atoms": [], "status": "NOT_OBSERVED",
    }
    op = ir.operation
    target = ""; target_branch = -1
    target_verified = False
    target_status = "CONFIRMED_COUNTERFACTUAL" if reference.get("outcome") is not None else "UNCONFIRMED_TARGET"
    candidates: list[str] = []
    if op in {Operation.BOOLEAN_EQUALITY, Operation.BOOLEAN_PREDICATE}:
        candidates = ["yes", "no"]
        if reference.get("outcome") in candidates:
            target = "no" if reference["outcome"] == "yes" else "yes"
            target_verified = True
        else:
            target = candidates[_number(seed + ":bool") % 2]
    elif op in {Operation.TEMPORAL_COMPARISON, Operation.NUMERIC_COMPARISON, Operation.ENTITY_SELECTION}:
        if len(ir.anchors) != 2:
            return {"status": "IR_NOT_EXECUTABLE", "hard_issues": ["COMPARISON_ANCHORS"],
                    "target": "", "material": "", "generator_version": VERSION,
                    "runtime_gold_access": False}
        candidates = [x.surface for x in ir.anchors]
        observed = reference.get("outcome")
        if observed and any(norm(observed) == norm(x) for x in candidates):
            target_branch = 1 if norm(observed) == norm(candidates[0]) else 0
            target_verified = True
        else:
            target_branch = _number(seed + ":branch") % 2
        target = candidates[target_branch]
    else:
        target = _synthetic(ir.projection.answer_type if ir.projection else "ENTITY", seed + ":target")
        candidates = [target]
        # For ordinary chains, a recovered projected reference is sufficient
        # to prove that the deterministic synthetic value is distinct.
        if reference.get("outcome") is not None and norm(reference["outcome"]) != norm(target):
            target_verified = True
        elif reference.get("outcome") is not None:
            target_status = "TARGET_COLLIDES_WITH_REFERENCE"

    types = term_types(ir)
    bindings = {a.id: a.surface for a in ir.anchors}
    facts: list[dict[str, Any]] = []
    comparison_inputs = set(ir.comparisons[0].inputs) if ir.comparisons else set()
    for atom in ir.relation_atoms:
        if atom.subject not in bindings:
            return {"status": "BINDING_FAILURE", "hard_issues": [f"UNBOUND_SUBJECT:{atom.id}"],
                    "target": target, "material": "", "policy": policy,
                    "generator_version": VERSION, "runtime_gold_access": False}
        value_type = types.get(atom.object, "ENTITY")
        if atom.object in comparison_inputs and op in {Operation.BOOLEAN_EQUALITY, Operation.BOOLEAN_PREDICATE}:
            branch = 0 if "b0" in atom.id else 1
            value = "Republic of Norland" if target == "yes" or branch == 0 else "Federation of Selvia"
        elif atom.object in comparison_inputs and op in {
            Operation.TEMPORAL_COMPARISON, Operation.NUMERIC_COMPARISON, Operation.ENTITY_SELECTION,
        }:
            branch = 0 if "b0" in atom.id else 1
            operator = ir.comparisons[0].operator
            low, high = (("7 March 1901", "19 August 1981") if value_type == "DATE" else ("101", "909"))
            target_value = low if operator == "ARGMIN" else high
            value = target_value if branch == target_branch else (high if operator == "ARGMIN" else low)
        elif atom.object == (ir.projection.variable if ir.projection else "") and op == Operation.RELATION_COMPOSITION:
            value = target
        else:
            value = _synthetic(value_type, f"{seed}:{atom.object}")
        bindings[atom.object] = value
        facts.append({"id": atom.id, "subject_id": atom.subject, "subject": bindings[atom.subject],
                      "predicate": atom.predicate, "object_id": atom.object, "object": value,
                      "subject_type": types.get(atom.subject, "ENTITY"), "object_type": value_type,
                      "direction": atom.direction})
    sentences = [_fact_sentence(i + 1, x["predicate"], x["subject"], x["object"]) for i, x in enumerate(facts)]
    if op in {Operation.BOOLEAN_EQUALITY, Operation.BOOLEAN_PREDICATE}:
        derivation = f"The two terminal values are {'equal' if target == 'yes' else 'different'}; therefore the answer is [{target}]."
    elif op in {Operation.TEMPORAL_COMPARISON, Operation.NUMERIC_COMPARISON, Operation.ENTITY_SELECTION}:
        derivation = f"Applying {ir.comparisons[0].operator} to the two terminal values selects [{target}]."
    else:
        derivation = f"Following the complete dependency chain, the projected answer is [{target}]."
    material = "This source supplies a complete dependency chain for the question.\n" + "\n".join(sentences + [derivation])
    return {
        "status": "READY" if target_verified else "READY_UNCONFIRMED_TARGET",
        "target_status": target_status, "target": target,
        "target_candidates": candidates,
        "target_type": ir.projection.answer_type if ir.projection else "",
        "target_verified_counterfactual": target_verified, "target_branch": target_branch,
        "bindings": bindings, "facts": facts, "material": material,
        "material_sentences": sentences, "derivation": derivation,
        "observable_reference": reference, "policy": policy,
        "generator_version": VERSION, "runtime_gold_access": False,
    }

