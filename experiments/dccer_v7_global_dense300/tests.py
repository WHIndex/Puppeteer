from __future__ import annotations

import json

from .common import V621_SOURCE
from .method import improve
from .unified_evaluator import partial_target


def run() -> dict:
    checks = {
        "synthetic_suffix_is_partial": partial_target("Lysford", "Lysford 7712") == (True, "SYNTHETIC_NUMERIC_SUFFIX_OMITTED"),
        "exact_is_not_partial": partial_target("Lysford 7712", "Lysford 7712")[0] is False,
        "unrelated_is_not_partial": partial_target("Magdeburg", "Lysford 7712")[0] is False,
        "year_only_full_date_partial": partial_target("1980", "17 October 1980")[0] is True,
    }
    rows = [json.loads(line) for line in V621_SOURCE.open(encoding="utf-8") if line.strip()]
    changed = []
    unchanged = []
    for row in rows:
        candidate, audit = improve(row)
        if audit["changed"]: changed.append((row, candidate, audit))
        else: unchanged.append((row, candidate, audit))
    old, new, audit = changed[0]
    old_plan, new_plan = old["plan"], new["plan"]
    terminals = {old["ir"].get("projection", {}).get("variable")}
    for comparison in old["ir"].get("comparisons", []): terminals.update(comparison.get("inputs", []))
    terminals.discard(None)
    checks.update({
        "frozen_300_coverage": len(rows) == 300,
        "generic_rule_changes_nonzero_subset": len(changed) == 45,
        "changed_target_preserved": old_plan["target"] == new_plan["target"],
        "changed_validator_passes": bool(new["validation"]["hard_pass"]),
        "nonterminal_rebound": all(new_plan["bindings"][key] == audit["new_values"][key] for key in audit["rebound_variables"]),
        "counterfactual_terminals_preserved": all(old_plan["bindings"].get(key) == new_plan["bindings"].get(key) for key in terminals),
        "unchanged_material_is_byte_identical": all(old_row.get("plan", {}).get("material", "") == new_row.get("plan", {}).get("material", "") for old_row, new_row, _ in unchanged),
        "all_targets_preserved": all(old_row.get("plan", {}).get("target", "") == new_row.get("plan", {}).get("target", "") for old_row, new_row, _ in changed + unchanged),
    })
    return {"success": all(checks.values()), "tests_run": len(checks), "passed": sum(checks.values()), "checks": checks}

