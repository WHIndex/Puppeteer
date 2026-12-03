#!/usr/bin/env python3
from __future__ import annotations

import copy
import csv
import hashlib
import json
from pathlib import Path

from experiments.dccer_v6.ir import ir_from_dict
from experiments.dccer_v6_2.generator import generate
from experiments.dccer_v6_2.validator import validate
from experiments.dccer_v7_global_dense300.common import (
    ROOT, atomic_json, atomic_jsonl, read_jsonl, sha,
)
from . import VERSION

R3 = ROOT / "runs/20261130_dccer_v71_r3_bottleneck_repair"
OUT = ROOT / "runs/20261130_dccer_v71_r4_outcome_flip"
COMPARISONS = {
    "BOOLEAN_EQUALITY", "BOOLEAN_PREDICATE", "TEMPORAL_COMPARISON",
    "NUMERIC_COMPARISON", "ENTITY_SELECTION",
}


class FrozenReference:
    def __init__(self, value: dict):
        self.value = copy.deepcopy(value)

    def execute(self, _ir):
        return copy.deepcopy(self.value)


def digest(value: str) -> str:
    return hashlib.sha256(value.encode()).hexdigest()


def write_csv(path: Path, rows: list[dict]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    fields = list(dict.fromkeys(k for row in rows for k in row))
    with path.open("w", newline="", encoding="utf-8") as handle:
        writer = csv.DictWriter(handle, fieldnames=fields)
        writer.writeheader(); writer.writerows(rows)


def main() -> None:
    base = read_jsonl(R3 / "r3_predictions_frozen.jsonl")
    output, audit = [], []
    for source in base:
        row = copy.deepcopy(source)
        old_plan = source.get("plan") or {}
        reference = old_plan.get("observable_reference") or {}
        eligible = bool(
            source["ir"].get("operation") in COMPARISONS
            and reference.get("strict_reference_confirmed")
            and reference.get("outcome") is not None
        )
        new_plan = old_plan
        execution_pass = None
        if eligible:
            ir = ir_from_dict(source["ir"])
            candidate = generate(ir, source["qid"], FrozenReference(reference))
            checked = validate(ir, candidate)
            execution_pass = bool(checked.get("hard_pass"))
            if not execution_pass:
                raise RuntimeError(f"R4_EXECUTION_FAILED:{source['qid']}")
            if candidate.get("target") != old_plan.get("target"):
                new_plan = candidate
        changed = new_plan.get("target") != old_plan.get("target")
        row["plan"] = new_plan
        row["version"] = VERSION
        row["r4_changed_from_r3"] = changed
        row["r4_policy"] = "FLIP_STRICT_OBSERVABLE_COMPARISON_OUTCOME"
        row["runtime_gold_access"] = False
        output.append(row)
        audit.append({
            "order": source["order"], "qid": source["qid"],
            "operation": source["ir"].get("operation"),
            "eligible_strict_observable_outcome": eligible,
            "reference_outcome": reference.get("outcome", ""),
            "old_target": old_plan.get("target", ""),
            "r4_target": new_plan.get("target", ""),
            "target_changed": changed,
            "old_material_sha256": digest(old_plan.get("material", "")),
            "r4_material_sha256": digest(new_plan.get("material", "")),
            "material_changed": old_plan.get("material", "") != new_plan.get("material", ""),
            "independent_execution_pass": execution_pass,
            "runtime_gold_access": False,
        })
    if len(output) != 300:
        raise RuntimeError("R4_CARDINALITY")
    changed = [row for row in audit if row["target_changed"]]
    if any(not row["material_changed"] for row in changed):
        raise RuntimeError("TARGET_CHANGED_WITHOUT_MATERIAL_CHANGE")
    OUT.mkdir(parents=True, exist_ok=True)
    atomic_jsonl(OUT / "r4_predictions_frozen.jsonl", output)
    write_csv(OUT / "r4_target_material_diff.csv", audit)
    receipt = {
        "status": "FROZEN_BEFORE_SEMANTIC_REVIEW_AND_GOLD_EVALUATION",
        "version": VERSION,
        "qids": 300,
        "eligible_strict_observable_comparisons": sum(row["eligible_strict_observable_outcome"] for row in audit),
        "changed_targets": len(changed),
        "changed_qids": [row["qid"] for row in changed],
        "changed_operations": {
            operation: sum(row["target_changed"] and row["operation"] == operation for row in audit)
            for operation in sorted({row["operation"] for row in changed})
        },
        "all_eligible_execution_pass": all(row["independent_execution_pass"] for row in audit if row["eligible_strict_observable_outcome"]),
        "source_r3_sha256": sha(R3 / "r3_predictions_frozen.jsonl"),
        "prediction_sha256": sha(OUT / "r4_predictions_frozen.jsonl"),
        "runtime_gold_access": False,
        "reader_output_access": False,
    }
    atomic_json(OUT / "r4_prediction_freeze.json", receipt)
    print(json.dumps(receipt, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
