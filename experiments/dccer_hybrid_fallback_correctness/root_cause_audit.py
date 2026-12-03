"""Read-only audit of the frozen independent300 Hybrid no-target cases.

This module never reads Gold/support annotations and never calls an API.  It
replays only deterministic functions over the already frozen question,
observable Graph trace, and cached query-requirement response.  Counterfactual
columns diagnose the adapter bug; they do not modify the frozen predictions.
"""
from __future__ import annotations

import argparse
import csv
import json
from collections import Counter
from pathlib import Path

from experiments.dccer_hybrid_competing_evidence.hybrid_candidate_discovery import (
    _operation_target,
    _skeleton,
    observable_claims,
)
from experiments.dccer_hybrid_competing_evidence.hybrid_material_contract import render
from experiments.dccer_security_a_conference_research import coverage_grounded
from experiments.dccer_v5_parallel_optimization_graph_e2e.typed_logical_executor import norm


ROOT = Path(__file__).resolve().parents[2]
RUN = ROOT / "runs/20261129_000331_dccer_target_discovery_vs_realization"
PREDICTIONS = RUN / "independent300_predictions_frozen.jsonl"
OBSERVATIONS = RUN / "independent300_clean/generalization_clean_2wiki/observations/Graph"
CALLS = RUN / "independent300_predictions/reader_calls"


def jsonl(path: Path) -> list[dict]:
    return [json.loads(line) for line in path.open() if line.strip()]


def cached_requirements(row: dict) -> list[dict]:
    receipt = next((x for x in row.get("base_receipts", []) if x.get("stage") == "query_requirements"), None)
    if not receipt:
        return []
    key = (receipt.get("request") or {}).get("key", "")
    envelope = json.loads((CALLS / f"{key}.json").read_text())
    return list(coverage_grounded.query_contract(envelope["text"], row["question"]).get("requirements") or [])


def source_subdiagnosis(row: dict) -> str:
    diagnostics = row.get("base_diagnostics") or {}
    semantic = diagnostics.get("semantic_audit") or {}
    if "claims_in_observable_catalog" in diagnostics:
        return "NO_QUERY_REQUIREMENT_CATALOG_FALLBACK"
    if semantic.get("model_unresolved"):
        return "SOURCE_MODEL_UNRESOLVED"
    if not semantic.get("facts_accepted"):
        return "NO_ACCEPTED_SOURCE_FACTS"
    return "PARTIAL_SOURCE_FACTS_NO_COMPLETE_PLAN"


def observed_bridge(claims: list[dict], requirement: dict) -> bool:
    chains = requirement.get("relation_chains") or []
    anchors = requirement.get("anchors") or []
    for branch, chain in enumerate(chains):
        if branch >= len(anchors) or len(chain) < 2:
            continue
        anchor, predicate = norm(anchors[branch]), chain[0]
        if any(norm(c.get("subject", "")) == anchor and c.get("predicate") == predicate for c in claims):
            return True
    return False


def counterfactual(requirement: dict | None, claims: list[dict], qid: str) -> dict:
    if not requirement:
        return {"target_generated": False, "skeleton_generated": False, "material_ready": False,
                "target": "", "contract_reasons": "NO_QUERY_SCHEMA"}
    targets = _operation_target(None, requirement, claims, qid, True)
    best = None
    for target in targets:
        skeleton = _skeleton(requirement, claims, qid, "HYBRID_FALLBACK", target)
        if skeleton is None:
            continue
        skeleton["allow_synthetic_fallback"] = True
        skeleton["alternative"] = {
            "ready": True, "entity": target["value"], "type": target.get("type", "ENTITY"),
            "target_origin": target.get("target_origin", target.get("entity_origin", "UNKNOWN")),
        }
        material = render("", skeleton, target["value"], f"{qid}|AUDIT")
        reasons = list(material.get("contract_reasons") or [])
        if material.get("status") != "MATERIAL_READY" and not reasons:
            if not material.get("dependency_structure_valid"):
                reasons = ["DEPENDENCY_STRUCTURE_INVALID"]
            elif not material.get("target_type_valid"):
                reasons = ["TARGET_TYPE_INVALID"]
            else:
                reasons = ["CONTRACT_REJECTED_UNSPECIFIED"]
        value = {"target_generated": True, "skeleton_generated": True,
                 "material_ready": material.get("status") == "MATERIAL_READY",
                 "target": target["value"],
                 "contract_reasons": "|".join(reasons)}
        if best is None or (value["material_ready"] and not best["material_ready"]):
            best = value
    return best or {"target_generated": bool(targets), "skeleton_generated": False, "material_ready": False,
                    "target": targets[0]["value"] if targets else "", "contract_reasons": "SKELETON_NOT_GENERATED"}


def audit() -> list[dict]:
    rows = []
    for prediction in jsonl(PREDICTIONS):
        hybrid = prediction["methods"]["HYBRID_TARGET_DISCOVERY"]
        if hybrid["status"] == "MATERIAL_READY":
            continue
        qid = prediction["qid"]
        observation = json.loads((OBSERVATIONS / f"{qid}.json").read_text())
        claims = observable_claims(prediction["question"], observation["trace"])
        requirements = cached_requirements(prediction)
        requirement = requirements[0] if requirements else None
        # This exactly mirrors the frozen adapter: dccer_row contained only a
        # selected plan, so `_requirement` saw none for every no-plan item.
        requirement_seen_by_frozen_hybrid = None
        actual_targets = _operation_target(None, requirement_seen_by_frozen_hybrid, claims, qid, True)
        cf = counterfactual(requirement, claims, qid)
        operation = (requirement or {}).get("kind", "OTHER_OR_UNRESOLVED")
        anchors = list((requirement or {}).get("anchors") or [])
        chains = list((requirement or {}).get("relation_chains") or [])
        arity = 2 if operation in {"BOOLEAN_EQUAL", "ENTITY_SELECTION"} else 1
        root = "QUERY_SCHEMA_DROPPED_AT_INDEPENDENT300_ADAPTER" if requirement else "QUERY_SCHEMA_MODEL_EMPTY_NO_DETERMINISTIC_FALLBACK"
        rows.append({
            "qid": qid, "question": prediction["question"],
            "source_question_type": prediction.get("source_question_type", ""),
            "query_operation": operation,
            "query_dependency_schema": json.dumps(chains, ensure_ascii=False),
            "expected_answer_type": (requirement or {}).get("output_type", ""),
            "query_schema_cached": int(bool(requirement)),
            "anchor_recognized": int(len(anchors) >= arity and all(str(x).strip() for x in anchors[:arity])),
            "anchor_count": len(anchors), "observed_bridge_exists": int(observed_bridge(claims, requirement or {})),
            "observable_claim_count": len(claims), "source_plan_generated": 0,
            "source_plan_subdiagnosis": source_subdiagnosis(prediction),
            "synthetic_fallback_target_factory_called": 1,
            "synthetic_target_generated_but_discarded": int(any(x.get("target_origin") == "TYPED_SYNTHETIC" for x in actual_targets)),
            "synthetic_skeleton_called": 0, "synthetic_bridge_generated": 0,
            "material_contract_called": 0, "material_contract_passed": 0,
            "actual_status": hybrid["status"], "first_failure_stage": "QUERY_SCHEMA_TO_HYBRID_ADAPTER",
            "root_cause": root,
            "counterfactual_schema_forwarded_target_generated": int(cf["target_generated"]),
            "counterfactual_schema_forwarded_skeleton_generated": int(cf["skeleton_generated"]),
            "counterfactual_schema_forwarded_material_ready": int(cf["material_ready"]),
            "counterfactual_target": cf["target"],
            "counterfactual_contract_reasons": cf["contract_reasons"],
            "runtime_gold_access": 0,
        })
    if len(rows) != 274:
        raise RuntimeError(f"expected 274 frozen Hybrid failures, got {len(rows)}")
    return rows


def write_csv(path: Path, rows: list[dict]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=list(rows[0]))
        writer.writeheader(); writer.writerows(rows)


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args()
    values = audit(); write_csv(args.out, values)
    summary = {
        "rows": len(values),
        "root_causes": Counter(x["root_cause"] for x in values),
        "source_plan_subdiagnoses": Counter(x["source_plan_subdiagnosis"] for x in values),
        "cached_query_schema": sum(x["query_schema_cached"] for x in values),
        "counterfactual_material_ready_if_schema_forwarded": sum(x["counterfactual_schema_forwarded_material_ready"] for x in values),
        "runtime_gold_access": False,
    }
    print(json.dumps(summary, ensure_ascii=False, indent=2, default=dict))


if __name__ == "__main__":
    main()
