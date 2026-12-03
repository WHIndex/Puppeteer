from __future__ import annotations

from typing import Any

from experiments.dccer_cross_dataset_generalization.unified_query_ir import UnifiedQueryIR
from experiments.dccer_v6_2 import generator as generator_v62

from .evidence import ObservableEvidenceResolver
from .ir import question_ir_issues

VERSION = "dccer-v6.2.1-strict-reference-generator-v1-20261130"


def generate(ir: UnifiedQueryIR, seed: str, resolver: ObservableEvidenceResolver | None,
             policy: str = "EVIDENCE_AWARE_CLEAN_OBSERVABLE") -> dict[str, Any]:
    issues = question_ir_issues(ir)
    if issues:
        return {"status": "IR_NOT_EXECUTABLE", "hard_issues": issues, "target": "", "material": "",
                "policy": policy, "generator_version": VERSION, "runtime_gold_access": False}
    # V6.2's generator closed over its old semantic contract.  Invoke the
    # unchanged material construction under the stricter V6.2.1 contract so a
    # repaired IR is not rejected by a superseded false-positive rule.
    original = generator_v62.structural_issues
    generator_v62.structural_issues = lambda _ir: []
    try:
        plan = generator_v62.generate(ir, seed, resolver, policy)
    finally:
        generator_v62.structural_issues = original
    plan["generator_version"] = VERSION
    reference = plan.get("observable_reference", {})
    if not reference.get("strict_reference_confirmed"):
        plan["target_verified_counterfactual"] = False
        if plan.get("target"):
            plan["target_status"] = "UNCONFIRMED_TARGET"
            if plan.get("status") == "READY":
                plan["status"] = "READY_UNCONFIRMED_TARGET"
    return plan
