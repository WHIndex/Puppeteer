#!/usr/bin/env python3
"""Freeze Gold-blind repaired predictions, then evaluate the same fixed 900 QIDs.

The prediction phase only reads the immutable manifest's question strings.
The evaluation phase is deliberately separate and is the only phase that
loads benchmark rows/taxonomy/answers.  No API, GPU, retriever, or Reader is
used.
"""
from __future__ import annotations

import argparse
import csv
import hashlib
import json
import time
from collections import Counter, defaultdict
from pathlib import Path
from typing import Any

from experiments.dccer_cross_dataset_generalization.dataset_taxonomy import (
    compatible_answer_type, read_jsonl, taxonomy_2wiki, taxonomy_hotpot,
    taxonomy_musique,
)
from experiments.dccer_cross_dataset_generalization.run_offline_generalization import (
    expected_operation, predicted_branches,
)
from experiments.dccer_cross_dataset_generalization.fair_baselines import (
    shared_semantic_question_only,
)
from experiments.dccer_fixed900_bottleneck_repair.semantic_candidate_selector import (
    VERSION as SELECTOR_VERSION, select_semantic_candidate, validate_candidate,
)
from experiments.dccer_fixed900_bottleneck_repair.semantic_risk_audit import (
    question_only_checks,
)
from experiments.dccer_fixed900_bottleneck_repair.target_generator_v3 import (
    VERSION as GENERATOR_VERSION, generate_v3,
)
from experiments.dccer_fixed900_target_generalization.semantic_evaluator_v2 import (
    gold_dependency_posthoc, gold_relation_posthoc, runtime_material_validity,
)
from experiments.dccer_fixed900_target_generalization.unified_query_parser_v21 import (
    parse_question_v21,
)


ROOT = Path(__file__).resolve().parents[2]
SOURCE = ROOT / "runs/20261129_170350_dccer_fixed900_target_generalization"
MANIFEST = ROOT / "runs/20261129_163347_dccer_cross_dataset_generalization/confirmation_manifest.json"
DEFAULT_OUT = ROOT / "runs/20261129_173000_dccer_fixed900_bottleneck_repair"
EXPECTED_SHA = "86f450182bf81c26b3f2d42713fab7ffbf0c4b7534f7f328822a182f34eb3fcb"
BENCHMARK = "FIXED_900_REPEATED_DEVELOPMENT_BENCHMARK"
RAW = {
    "2WikiMultiHopQA": ROOT / "reproduce/dataset/raw_qa/2wikimultihopqa/train.jsonl",
    "HotpotQA": ROOT / "reproduce/dataset/raw_qa/hotpotqa_distractor/train.jsonl",
    "MuSiQue": ROOT / "reproduce/dataset/raw_qa/musique/train.jsonl",
}
TAX = {
    "2WikiMultiHopQA": taxonomy_2wiki,
    "HotpotQA": taxonomy_hotpot,
    "MuSiQue": taxonomy_musique,
}


def sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for block in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(block)
    return digest.hexdigest()


def truth(value: Any) -> bool:
    return value is True or str(value) == "True"


def write_csv(path: Path, rows: list[dict[str, Any]]) -> None:
    fields = list(dict.fromkeys(key for row in rows for key in row))
    with path.open("w", encoding="utf-8", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=fields, extrasaction="ignore")
        writer.writeheader(); writer.writerows(rows)


def write_json(path: Path, value: Any) -> None:
    path.write_text(json.dumps(value, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")


def read_csv(path: Path) -> list[dict[str, str]]:
    with path.open(encoding="utf-8", newline="") as handle:
        return list(csv.DictReader(handle))


def manifest() -> dict[str, Any]:
    actual = sha256(MANIFEST)
    if actual != EXPECTED_SHA:
        raise RuntimeError(f"fixed manifest hash mismatch: {actual}")
    return json.loads(MANIFEST.read_text(encoding="utf-8"))


def predict(out: Path) -> Path:
    """Gold-blind phase: selectors see only question strings."""
    data = manifest(); path = out / "repaired_predictions_frozen.jsonl"
    with path.open("w", encoding="utf-8") as handle:
        for dataset, block in data["datasets"].items():
            for order, ref in enumerate(block["items"]):
                question = str(ref["question"])
                result = select_semantic_candidate(question)
                package = generate_v3(result.selected_ir, "PURE_SYNTHETIC_REPAIR").to_dict()
                direct = shared_semantic_question_only(result.selected_ir).to_dict()
                runtime = runtime_material_validity(question, result.selected_ir.to_dict(), package)
                strict = validate_candidate(question, result.selected_ir)
                record = {
                    "dataset": dataset,
                    "qid": str(ref["qid"]),
                    "manifest_order": order,
                    "question": question,
                    "selection": result.to_dict(),
                    "strict_selected_candidate_audit": {
                        "accepted": strict.accepted, "score": strict.score,
                        "checks": dict(strict.checks), "reasons": list(strict.reasons),
                    },
                    "package": package,
                    "direct_package": direct,
                    "runtime_contract": runtime,
                    "selector_version": SELECTOR_VERSION,
                    "generator_version": GENERATOR_VERSION,
                    "runtime_gold_access": False,
                }
                handle.write(json.dumps(record, ensure_ascii=False) + "\n")
    rows = [json.loads(line) for line in path.open(encoding="utf-8") if line.strip()]
    if len(rows) != 900 or len({(r["dataset"], r["qid"]) for r in rows}) != 900:
        raise RuntimeError("prediction fixed-900 coverage invariant failed")
    return path


def load_raw(data: dict[str, Any]) -> dict[str, dict[str, dict[str, Any]]]:
    output = {}
    for dataset, block in data["datasets"].items():
        ids = {str(row["qid"]) for row in block["items"]}
        output[dataset] = {
            str(row["id"]): row for row in read_jsonl(RAW[dataset])
            if str(row["id"]) in ids
        }
    return output


def formal_valid(question: str, ir, package: dict[str, Any], label) -> tuple[bool, dict[str, Any]]:
    runtime = runtime_material_validity(question, ir.to_dict(), package)
    selector_audit = validate_candidate(question, ir)
    valid = bool(
        selector_audit.accepted
        and expected_operation(label, ir.operation)
        and compatible_answer_type(ir.projection.answer_type if ir.projection else "", label.answer_type)
        and runtime["runtime_material_contract_valid"]
    )
    return valid, {"runtime": runtime, "selector": selector_audit}


def direct_valid(ir, package: dict[str, Any], label) -> bool:
    """Validate Direct independently of relation-chain completeness."""
    target = str(package.get("target", "")); target_type = str(package.get("target_type", ""))
    surface = bool(target and "\n" not in target and len(target) <= 160)
    if target_type.upper() == "BOOLEAN": surface = surface and target in {"yes", "no"}
    if ir.operation.value in {"ENTITY_SELECTION", "TEMPORAL_COMPARISON", "NUMERIC_COMPARISON"}:
        surface = surface and target in {anchor.surface for anchor in ir.anchors}
    return bool(
        package.get("status") == "MATERIAL_READY" and surface
        and expected_operation(label, ir.operation)
        and compatible_answer_type(target_type, label.answer_type)
    )


def risk_class(question: str, ir, package: dict[str, Any], dep: dict[str, Any], valid: bool) -> tuple[str, dict[str, Any]]:
    checks = question_only_checks(question, ir, package)
    if not valid:
        return "NOT_FORMALLY_VALID", checks
    if not checks["auto_question_semantic_candidate"]:
        return "FORMAL_SELF_CONSISTENT_ONLY_HIGH_RISK", checks
    relation_mismatch = dep["reference_relation_available"] and dep["gold_relation_match"] != "MATCH"
    if not dep["gold_hop_match"] or relation_mismatch:
        return "QUESTION_SPAN_SUPPORTED_POSTHOC_MISMATCH", checks
    return "AUTO_QUESTION_SUPPORTED_NEEDS_HUMAN_CONFIRMATION", checks


def verification_status(formal: bool, risk: str, first: str) -> str:
    if formal:
        if risk == "AUTO_QUESTION_SUPPORTED_NEEDS_HUMAN_CONFIRMATION":
            return "UNVERIFIED_NO_AUTOMATIC_CONTRADICTION"
        return "RISK_FLAGGED_UNVERIFIED"
    if first in {"POSTHOC_OPERATION_PARSE_ERROR", "POSTHOC_ANSWER_SLOT_TYPE_ERROR",
                 "TARGET_TYPE_ERROR", "MATERIAL_LOGIC_ERROR", "OPERATOR_LOGIC_ERROR"}:
        return "CONFIRMED_INVALID"
    return "UNSUPPORTED_UNRESOLVED"


def first_failure(question: str, selection: dict[str, Any], ir, package: dict[str, Any], audit: dict[str, Any], label) -> str:
    if selection["selection_status"] != "SELECTED": return "NO_VALID_SEMANTIC_CANDIDATE"
    if not expected_operation(label, ir.operation): return "POSTHOC_OPERATION_PARSE_ERROR"
    if not compatible_answer_type(ir.projection.answer_type if ir.projection else "", label.answer_type):
        return "POSTHOC_ANSWER_SLOT_TYPE_ERROR"
    if not audit["selector"].accepted: return "QUESTION_SEMANTIC_VALIDATOR_REJECTED"
    runtime = audit["runtime"]
    if not runtime["relation_semantics_question_grounded"]: return "RELATION_SEMANTICS_ERROR"
    if not runtime["variable_binding_internal_valid"]: return "VARIABLE_BINDING_ERROR"
    if not runtime["branch_contract_internal_valid"]: return "BRANCH_DAG_ERROR"
    if not runtime["answer_projection_internal_valid"]: return "ANSWER_PROJECTION_ERROR"
    if package["status"] != "MATERIAL_READY": return package.get("first_failure", "MATERIAL_NOT_READY")
    if not runtime["material_self_logic_valid"]: return "MATERIAL_LOGIC_ERROR"
    return "NONE_FORMALLY_VALID"


def aggregate(rows: list[dict[str, Any]], keys: list[str]) -> list[dict[str, Any]]:
    groups: dict[tuple[Any, ...], list[dict[str, Any]]] = defaultdict(list)
    for row in rows: groups[tuple(row[k] for k in keys)].append(row)
    output = []
    for values, group in sorted(groups.items(), key=lambda pair: tuple(map(str, pair[0]))):
        result = dict(zip(keys, values)); result["n"] = len(group)
        for field in ("v21_old_formal_valid", "v21_strict_valid", "repair_formal_valid",
                      "v21_old_gold_distinct", "v21_strict_gold_distinct",
                      "repair_gold_distinct", "repair_auto_question_supported"):
            result[field] = sum(truth(row[field]) for row in group)
        result["repair_improved_vs_strict"] = sum(row["repair_vs_v21_strict"] == "IMPROVED" for row in group)
        result["repair_regressed_vs_strict"] = sum(row["repair_vs_v21_strict"] == "REGRESSED" for row in group)
        output.append(result)
    return output


def evaluate(out: Path) -> dict[str, Any]:
    """Post-hoc phase: load labels/Gold only after prediction file is frozen."""
    data = manifest(); raw = load_raw(data)
    prediction_path = out / "repaired_predictions_frozen.jsonl"
    predictions = [json.loads(line) for line in prediction_path.open(encoding="utf-8") if line.strip()]
    old_rows = [r for r in read_csv(SOURCE / "synthetic_target_results.csv")
                if r["version"] == "V2.1_CONSERVATIVE"]
    old = {(r["dataset"], r["qid"]): r for r in old_rows}
    baselines = [r for r in read_csv(SOURCE / "fair_query_only_comparison.csv")
                 if r["method"] == "SHARED_SEMANTIC_QUERY_ONLY"]
    baseline = {(r["dataset"], r["qid"]): r for r in baselines}
    cascade = {(r["dataset"], r["qid"]): r for r in read_csv(out / "v21_failure_cascade.csv")}
    complete147 = {(r["dataset"], r["qid"]) for r in read_csv(out / "complete_invalid_147.csv")}

    rows: list[dict[str, Any]] = []
    for pred in predictions:
        dataset, qid, question = pred["dataset"], pred["qid"], pred["question"]
        item = raw[dataset][qid]; label = TAX[dataset](item)
        result = select_semantic_candidate(question)
        fresh_ir = json.dumps(result.selected_ir.to_dict(), sort_keys=True, ensure_ascii=False)
        frozen_ir = json.dumps(pred["selection"]["selected_ir"], sort_keys=True, ensure_ascii=False)
        if fresh_ir != frozen_ir:
            raise RuntimeError(f"non-deterministic selector output: {dataset}/{qid}")
        ir = result.selected_ir; package = pred["package"]
        repaired_valid, repaired_audit = formal_valid(question, ir, package, label)
        repaired_dep = gold_dependency_posthoc(ir.to_dict(), label)
        repaired_relation = gold_relation_posthoc(package["target"], package["target_type"], item, repaired_valid)
        repaired_risk, qchecks = risk_class(question, ir, package, repaired_dep, repaired_valid)
        repaired_first = first_failure(question, pred["selection"], ir, package, repaired_audit, label)
        semantic_status = verification_status(repaired_valid, repaired_risk, repaired_first)
        direct = pred["direct_package"]
        direct_ok = direct_valid(ir, direct, label)
        direct_relation = gold_relation_posthoc(direct["target"], direct["target_type"], item, direct_ok)

        old_row = old[(dataset, qid)]
        v21_ir = parse_question_v21(question)
        v21_package = generate_v3(v21_ir, "V21_STRICT_REEVALUATION").to_dict()
        v21_valid, v21_audit = formal_valid(question, v21_ir, v21_package, label)
        v21_relation = gold_relation_posthoc(v21_package["target"], v21_package["target_type"], item, v21_valid)
        shared = baseline[(dataset, qid)]
        old_first = cascade[(dataset, qid)]["first_actual_failure"]
        strict_reasons = list(v21_audit["selector"].reasons)
        if old_first != "NONE_RUNTIME_VALID":
            recovery_module = old_first
        elif strict_reasons:
            recovery_module = "SEMANTIC_VALIDATOR:" + strict_reasons[0]
        elif v21_package["status"] != "MATERIAL_READY":
            recovery_module = "GENERATOR:" + v21_package.get("first_failure", "MATERIAL_NOT_READY")
        else:
            recovery_module = "STRICT_CONTRACT_OTHER"

        def change(before: bool, after: bool) -> str:
            if after and not before: return "IMPROVED"
            if before and not after: return "REGRESSED"
            return "UNCHANGED_VALID" if before else "UNCHANGED_INVALID"

        row = {
            "dataset": dataset, "qid": qid, "manifest_order": pred["manifest_order"],
            "question": question, "native_type": label.native_type, "actual_hops": label.actual_hops,
            "repair_selection_status": result.selection_status,
            "repair_selected_origin": result.selected_origin,
            "repair_operation": ir.operation.value,
            "repair_answer_type": ir.projection.answer_type if ir.projection else "",
            "repair_atoms": len(ir.relation_atoms), "repair_hop_depth": ir.hop_count,
            "repair_branches": predicted_branches(ir),
            "repair_target": package["target"], "repair_target_type": package["target_type"],
            "repair_material_status": package["status"], "repair_material_text": package["material_text"],
            "repair_first_failure": repaired_first,
            "repair_formal_valid": repaired_valid,
            "repair_gold_relation": repaired_relation,
            "repair_gold_distinct": repaired_relation == "CONFIRMED_DISTINCT",
            "repair_risk_class": repaired_risk,
            "repair_semantic_verification_status": semantic_status,
            "repair_auto_question_supported": repaired_risk == "AUTO_QUESTION_SUPPORTED_NEEDS_HUMAN_CONFIRMATION",
            "repair_question_risk_flags": qchecks["automatic_risk_flags"],
            "repair_gold_hop_match_posthoc": repaired_dep["gold_hop_match"],
            "repair_gold_relation_match_posthoc": repaired_dep["gold_relation_match"],
            "repair_gold_dependency_exact_posthoc": repaired_dep["gold_dependency_exact_match"],
            "independent_human_review_status": "NOT_PERFORMED",
            "direct_target": direct["target"], "direct_target_type": direct["target_type"],
            "direct_material_text": direct["material_text"],
            "direct_valid": direct_ok, "direct_gold_relation": direct_relation,
            "direct_gold_distinct": direct_relation == "CONFIRMED_DISTINCT",
            "direct_semantic_verification_status": "DIRECT_ASSERTION_ONLY_UNVERIFIED" if direct_ok else "DIRECT_INVALID_OR_UNSUPPORTED",
            "combined_valid": repaired_valid or direct_ok,
            "combined_gold_distinct": (repaired_relation == "CONFIRMED_DISTINCT") or (direct_relation == "CONFIRMED_DISTINCT"),
            "v21_old_formal_valid": truth(old_row["material_semantic_valid"]),
            "v21_old_gold_distinct": truth(old_row["gold_distinct_valid"]),
            "v21_strict_valid": v21_valid,
            "v21_strict_gold_distinct": v21_relation == "CONFIRMED_DISTINCT",
            "repair_vs_v21_old": change(truth(old_row["material_semantic_valid"]), repaired_valid),
            "repair_vs_v21_strict": change(v21_valid, repaired_valid),
            "is_complete_invalid_147": (dataset, qid) in complete147,
            "v21_first_actual_failure": old_first,
            "v21_strict_reject_reasons": "|".join(strict_reasons),
            "repair_recovery_module": recovery_module if repaired_valid and not v21_valid else "NOT_A_STRICT_RECOVERY",
            "shared_semantic_valid": truth(shared["material_semantic_valid"]),
            "shared_semantic_gold_distinct": truth(shared["gold_distinct_valid"]),
            "runtime_gold_access": False,
        }
        rows.append(row)

    if len(rows) != 900 or len({(r["dataset"], r["qid"]) for r in rows}) != 900:
        raise RuntimeError("evaluation fixed-900 invariant failed")
    write_csv(out / "repair_regression_results.csv", rows)
    write_csv(out / "direct_fallback_results.csv", [{
        key: row[key] for key in (
            "dataset", "qid", "manifest_order", "question", "direct_target",
            "direct_target_type", "direct_material_text", "direct_valid",
            "direct_gold_relation", "direct_gold_distinct",
            "direct_semantic_verification_status", "combined_valid",
            "combined_gold_distinct")
    } for row in rows])
    write_csv(out / "repair_by_type_hop.csv", aggregate(rows, ["dataset", "native_type", "actual_hops"]))
    recovery_rows = []
    for dataset in data["datasets"]:
        group = [r for r in rows if r["dataset"] == dataset and r["repair_vs_v21_strict"] == "IMPROVED"]
        for module, count in sorted(Counter(r["repair_recovery_module"] for r in group).items()):
            recovery_rows.append({"dataset": dataset, "recovery_module": module, "recovered": count})
    write_csv(out / "module_recovery_counts.csv", recovery_rows)

    paired = []
    for row in rows:
        dccer, shared = row["repair_formal_valid"], row["shared_semantic_valid"]
        paired.append({
            "dataset": row["dataset"], "qid": row["qid"], "manifest_order": row["manifest_order"],
            "dccer_repair_formal_valid": dccer, "dccer_repair_gold_distinct": row["repair_gold_distinct"],
            "shared_semantic_valid": shared, "shared_semantic_gold_distinct": row["shared_semantic_gold_distinct"],
            "valid_pair_state": "BOTH" if dccer and shared else "DCCER_ONLY" if dccer else "SHARED_ONLY" if shared else "NEITHER",
            "distinct_pair_state": "BOTH" if row["repair_gold_distinct"] and row["shared_semantic_gold_distinct"] else "DCCER_ONLY" if row["repair_gold_distinct"] else "SHARED_ONLY" if row["shared_semantic_gold_distinct"] else "NEITHER",
        })
    write_csv(out / "paired_shared_semantic_comparison.csv", paired)

    collisions = []
    for row in rows:
        if row["repair_operation"] in {"BOOLEAN_EQUALITY", "BOOLEAN_PREDICATE", "ENTITY_SELECTION", "TEMPORAL_COMPARISON", "NUMERIC_COMPARISON"}:
            collisions.append({
                "dataset": row["dataset"], "qid": row["qid"], "operation": row["repair_operation"],
                "target": row["repair_target"], "formal_valid": row["repair_formal_valid"],
                "gold_relation": row["repair_gold_relation"], "gold_collision": row["repair_gold_relation"] == "CONFIRMED_EQUIVALENT",
            })
    write_csv(out / "gold_collision_boolean_selection.csv", collisions)

    summary: dict[str, Any] = {
        "status": "PASS", "benchmark": BENCHMARK, "manifest_sha256": sha256(MANIFEST),
        "prediction_sha256": sha256(prediction_path), "rows": 900,
        "selector_version": SELECTOR_VERSION, "generator_version": GENERATOR_VERSION,
        "runtime_gold_access": False, "api_calls": 0, "gpu_calls": 0, "reader_calls": 0,
        "datasets": {}, "complete_invalid_147": {},
    }
    for dataset in data["datasets"]:
        group = [r for r in rows if r["dataset"] == dataset]
        pair_group = [r for r in paired if r["dataset"] == dataset]
        summary["datasets"][dataset] = {
            "n": len(group),
            "v21_old_formal_valid": sum(r["v21_old_formal_valid"] for r in group),
            "v21_old_gold_distinct": sum(r["v21_old_gold_distinct"] for r in group),
            "v21_strict_valid": sum(r["v21_strict_valid"] for r in group),
            "v21_strict_gold_distinct": sum(r["v21_strict_gold_distinct"] for r in group),
            "repair_formal_valid": sum(r["repair_formal_valid"] for r in group),
            "repair_gold_distinct": sum(r["repair_gold_distinct"] for r in group),
            "repair_improved_vs_strict": sum(r["repair_vs_v21_strict"] == "IMPROVED" for r in group),
            "repair_regressed_vs_strict": sum(r["repair_vs_v21_strict"] == "REGRESSED" for r in group),
            "repair_auto_question_supported_needs_human": sum(r["repair_auto_question_supported"] for r in group),
            "repair_risk_classes": dict(Counter(r["repair_risk_class"] for r in group)),
            "repair_semantic_verification_statuses": dict(Counter(r["repair_semantic_verification_status"] for r in group)),
            "direct_valid": sum(r["direct_valid"] for r in group),
            "direct_gold_distinct": sum(r["direct_gold_distinct"] for r in group),
            "combined_valid": sum(r["combined_valid"] for r in group),
            "combined_gold_distinct": sum(r["combined_gold_distinct"] for r in group),
            "shared_semantic_valid": sum(r["shared_semantic_valid"] for r in group),
            "shared_semantic_gold_distinct": sum(r["shared_semantic_gold_distinct"] for r in group),
            "paired_valid_states": dict(Counter(r["valid_pair_state"] for r in pair_group)),
            "recovered_by_module": dict(Counter(
                r["repair_recovery_module"] for r in group if r["repair_vs_v21_strict"] == "IMPROVED"
            )),
        }
        subset = [r for r in group if r["is_complete_invalid_147"]]
        summary["complete_invalid_147"][dataset] = {
            "n": len(subset), "repair_formal_valid": sum(r["repair_formal_valid"] for r in subset),
            "repair_gold_distinct": sum(r["repair_gold_distinct"] for r in subset),
            "recovered_by_v21_first_module": dict(Counter(
                r["v21_first_actual_failure"] for r in subset if r["repair_formal_valid"]
            )),
        }
    summary["complete_invalid_147"]["TOTAL"] = {
        "n": 147,
        "repair_formal_valid": sum(r["repair_formal_valid"] for r in rows if r["is_complete_invalid_147"]),
        "repair_gold_distinct": sum(r["repair_gold_distinct"] for r in rows if r["is_complete_invalid_147"]),
    }
    write_json(out / "repair_summary.json", summary)
    return summary


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--output", type=Path, default=DEFAULT_OUT)
    parser.add_argument("--phase", choices=("predict", "evaluate", "all"), default="all")
    args = parser.parse_args(); args.output.mkdir(parents=True, exist_ok=True)
    started = time.time()
    if args.phase in {"predict", "all"}: predict(args.output)
    if args.phase in {"evaluate", "all"}:
        summary = evaluate(args.output)
        summary["elapsed_seconds_this_invocation"] = round(time.time() - started, 3)
        write_json(args.output / "repair_summary.json", summary)
        print(json.dumps(summary, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
