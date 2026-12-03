#!/usr/bin/env python3
from __future__ import annotations

import copy
import csv
import hashlib
import json

from experiments.dccer_v7_global_dense300.common import ROOT, atomic_json, atomic_jsonl, read_jsonl, sha
from experiments.dccer_v7_global_dense300.method import improve
from . import VERSION
from .reference_resolver import CorrectedUnicodeSpanReferenceResolver

SOURCE = ROOT / "runs/20261130_dccer_v71_r5_comparison_coverage/r5_predictions_frozen.jsonl"
OBS = ROOT / "runs/20261130_dccer_v71_global_dense300/fixed300_clean_observable_inputs.jsonl"
OUT = ROOT / "runs/20261130_dccer_v71_r61_unicode_reference"


def digest(value: str) -> str:
    return hashlib.sha256(value.encode()).hexdigest()


def write_csv(path, rows):
    fields = list(dict.fromkeys(key for row in rows for key in row))
    with path.open("w", newline="", encoding="utf-8") as handle:
        writer = csv.DictWriter(handle, fieldnames=fields); writer.writeheader(); writer.writerows(rows)


def main() -> None:
    validation = json.loads((ROOT / "runs/20261130_dccer_v71_r61_independent150/validation.json").read_text())
    if validation["added_confirmed_incorrect"] or validation["regressions"]:
        raise RuntimeError("R61_INDEPENDENT_GATE_FAILED")
    source = read_jsonl(SOURCE); observable = {row["qid"]: row for row in read_jsonl(OBS)}
    if len(source) != 300 or len(observable) != 300:
        raise RuntimeError("R61_FIXED_CARDINALITY")
    output, audit = [], []
    for base in source:
        qid = base["qid"]
        reference = CorrectedUnicodeSpanReferenceResolver(observable[qid]["documents"]).execute(base["ir"])
        candidate = copy.deepcopy(base)
        candidate["plan"]["observable_reference"] = reference
        updated, change = improve(candidate)
        updated["version"] = VERSION
        updated["r61_changed_from_r5"] = bool(change["changed"])
        updated["r61_policy"] = "STRICT_UNICODE_SPAN_OBSERVABLE_NONTERMINAL_REBINDING"
        updated["runtime_gold_access"] = False
        output.append(updated)
        audit.append({
            "order": base["order"], "qid": qid, "operation": base["ir"]["operation"],
            "strict_reference": bool(reference.get("strict_reference_confirmed")),
            "reference_outcome": reference.get("outcome") or "",
            "old_target": base["plan"].get("target", ""), "r61_target": updated["plan"].get("target", ""),
            "target_unchanged": base["plan"].get("target", "") == updated["plan"].get("target", ""),
            "material_changed": bool(change["changed"]), "change_reason": change["reason"],
            "rebound_variables": json.dumps(change.get("rebound_variables", []), ensure_ascii=False),
            "old_material_sha256": digest(base["plan"].get("material", "")),
            "r61_material_sha256": digest(updated["plan"].get("material", "")),
            "runtime_gold_access": False,
        })
    if any(not row["target_unchanged"] for row in audit):
        raise RuntimeError("R61_TARGET_CHANGED")
    OUT.mkdir(parents=True, exist_ok=True)
    atomic_jsonl(OUT / "r61_predictions_frozen.jsonl", output)
    write_csv(OUT / "r61_material_diff.csv", audit)
    receipt = {
        "status": "FROZEN_BEFORE_GOLD_SUPPORT_AND_READER_EVALUATION", "version": VERSION,
        "qids": len(output), "strict_references": sum(row["strict_reference"] for row in audit),
        "changed_materials": sum(row["material_changed"] for row in audit),
        "changed_qids": [row["qid"] for row in audit if row["material_changed"]],
        "source_sha256": sha(SOURCE), "observable_input_sha256": sha(OBS),
        "prediction_sha256": sha(OUT / "r61_predictions_frozen.jsonl"),
        "independent150_validation_sha256": sha(ROOT / "runs/20261130_dccer_v71_r61_independent150/validation.json"),
        "runtime_gold_access": False, "reader_output_access": False,
    }
    atomic_json(OUT / "r61_prediction_freeze.json", receipt)
    print(json.dumps(receipt, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
