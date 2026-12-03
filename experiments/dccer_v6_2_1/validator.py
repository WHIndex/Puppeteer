from __future__ import annotations

from typing import Any, Mapping

from experiments.dccer_cross_dataset_generalization.unified_query_ir import UnifiedQueryIR
from experiments.dccer_v6_2.validator import validate as validate_v62

from .ir import question_ir_issues, semantic_dimensions

VERSION = "dccer-v6.2.1-independent-contract-validator-v1-20261130"


def validate(ir: UnifiedQueryIR, plan: Mapping[str, Any]) -> dict[str, Any]:
    value = validate_v62(ir, plan)
    issues = question_ir_issues(ir)
    superseded = ("QUESTION_TERMINAL_RELATION:", "ANCHOR_ROLE_POLLUTION:", "ANCHOR_NOT_QUESTION_SPAN:")
    retained = [item for item in value.get("hard_issues", [])
                if not (item.startswith(superseded) and item not in issues)]
    value["hard_issues"] = list(dict.fromkeys([*retained, *issues]))
    value["hard_pass"] = not value["hard_issues"]
    value["question_semantic_alignment"] = "PASS" if not issues else "UNCERTAIN_OR_FAIL"
    dims = semantic_dimensions(ir)
    dims.update({k: v for k, v in value.get("semantic_dimensions", {}).items()
                 if k not in dims and k not in {"issues", "source"}})
    value["semantic_dimensions"] = dims
    value["validator_version"] = VERSION
    value["runtime_gold_access"] = False
    return value
