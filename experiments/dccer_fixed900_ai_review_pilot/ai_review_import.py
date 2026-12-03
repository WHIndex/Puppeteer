#!/usr/bin/env python3
"""Strictly verify and integrate the externally supplied 60-QID AI review.

This module never calls a model and never uses post-hoc Gold fields to select,
repair, or filter predictions.  Gold-like fields in the review are isolated
under ``posthoc_audit_only`` in the integrated audit artifact.
"""
from __future__ import annotations

import argparse
import csv
import hashlib
import json
from collections import Counter
from pathlib import Path
from typing import Any, Iterable, Mapping


ROOT = Path(__file__).resolve().parents[2]
SOURCE = ROOT / "runs/20261129_175700_dccer_fixed900_executable_evidence"
DEFAULT_OUTPUT = ROOT / "runs/20261129_183402_dccer_fixed900_ai_review_pilot"
REVIEW_NAME = "dccer_ai_semantic_review_60.jsonl"
EXPECTED_REVIEW_SHA256 = "e0502dd93df4f2aa53d9c4d7f560a0e48a6506d47181b03361fb65289154d56a"
EXPECTED_DECISIONS = {"PROVISIONAL_PASS": 8, "UNCERTAIN": 1, "FAIL": 39, "NOT_APPLICABLE": 12}
REVIEW_SOURCE = "AI_SEMANTIC_REVIEW_NOT_HUMAN"
ALLOWED_DECISIONS = set(EXPECTED_DECISIONS)
FAILURE_CATEGORIES = {
    "QUESTION_UNDERSTANDING_ERROR", "ANCHOR_BOUNDARY_ERROR", "RELATION_DIRECTION_ERROR",
    "VARIABLE_BINDING_ERROR", "ANSWER_TYPE_ERROR", "DEPENDENCY_MISSING",
    "MATERIAL_RENDERING_ERROR", "INTERNAL_CONTRADICTION", "NO_DEPENDENCY_MATERIAL",
    "UNCERTAIN",
}


def sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def read_jsonl(path: Path) -> list[dict[str, Any]]:
    rows: list[dict[str, Any]] = []
    with path.open(encoding="utf-8") as handle:
        for lineno, line in enumerate(handle, 1):
            if not line.strip():
                continue
            value = json.loads(line)
            if not isinstance(value, dict):
                raise ValueError(f"{path}:{lineno}: JSONL row is not an object")
            rows.append(value)
    return rows


def discover_review(explicit: Path | None = None) -> tuple[Path | None, list[str]]:
    """Find an exact-named review in scoped project/attachment locations."""
    candidates: list[Path] = []
    if explicit is not None:
        candidates.append(explicit.resolve())
    candidates.extend([
        (ROOT / REVIEW_NAME).resolve(),
        (SOURCE / REVIEW_NAME).resolve(),
        (ROOT / "inputs" / REVIEW_NAME).resolve(),
    ])
    attachments = Path("/home/wanghui/.codex/attachments")
    if attachments.exists():
        candidates.extend(path.resolve() for path in attachments.rglob(REVIEW_NAME))
        # Uploaded files may be stored under an opaque attachment filename.
        # Only JSONL candidates with the exact expected digest are admitted.
        candidates.extend(path.resolve() for path in attachments.rglob("*.jsonl")
                          if path.is_file() and sha256(path) == EXPECTED_REVIEW_SHA256)
    unique: list[Path] = []
    seen: set[str] = set()
    for path in candidates:
        key = str(path)
        if key not in seen:
            unique.append(path); seen.add(key)
    existing = [path for path in unique if path.is_file()]
    # Multiple copies are harmless only if byte-identical; select the first
    # deterministically and expose every candidate in verification evidence.
    return (existing[0] if existing else None), [str(path) for path in existing]


def _qid_key(row: Mapping[str, Any], prereg_by_qid: Mapping[str, Mapping[str, Any]] | None = None) -> tuple[str, str]:
    qid = str(row.get("qid") or row.get("question_id") or "").strip()
    dataset = str(row.get("dataset") or "").strip()
    if qid and not dataset and prereg_by_qid and qid in prereg_by_qid:
        dataset = str(prereg_by_qid[qid]["dataset"])
    return dataset, qid


def _gold_fields(row: Mapping[str, Any]) -> tuple[dict[str, Any], dict[str, Any]]:
    runtime: dict[str, Any] = {}
    posthoc: dict[str, Any] = {}
    for key, value in row.items():
        if "gold" in key.casefold():
            posthoc[key] = value
        else:
            runtime[key] = value
    return runtime, posthoc


def classify_failure(decision: str, reason_code: str) -> str:
    """Map an external review reason to one mutually exclusive audit class."""
    decision = decision.upper().strip(); reason = reason_code.upper().strip()
    if decision == "UNCERTAIN":
        return "UNCERTAIN"
    if decision == "NOT_APPLICABLE":
        return "NO_DEPENDENCY_MATERIAL"
    if reason in FAILURE_CATEGORIES:
        return reason
    rules = (
        (("ANCHOR", "BOUNDARY", "TITLE", "SPAN"), "ANCHOR_BOUNDARY_ERROR"),
        (("DIRECTION", "INVERSE", "REVERSED"), "RELATION_DIRECTION_ERROR"),
        (("VARIABLE", "BINDING", "MERGE", "SPLIT"), "VARIABLE_BINDING_ERROR"),
        (("ANSWER_TYPE", "TYPE_ERROR", "PROJECTION", "ANSWER_SLOT"), "ANSWER_TYPE_ERROR"),
        (("DEPENDENCY", "MISSING_BRIDGE", "MISSING_HOP", "INCOMPLETE_CHAIN", "BRANCH_MISSING"), "DEPENDENCY_MISSING"),
        (("RENDER", "TEXT_EXPRESSION", "MATERIAL_TEXT"), "MATERIAL_RENDERING_ERROR"),
        (("CONTRADICTION", "INCONSISTENT", "CONFLICT"), "INTERNAL_CONTRADICTION"),
        (("NO_MATERIAL", "NOT_APPLICABLE", "ABSTAIN"), "NO_DEPENDENCY_MATERIAL"),
    )
    for needles, category in rules:
        if any(needle in reason for needle in needles):
            return category
    return "QUESTION_UNDERSTANDING_ERROR"


def repair_layer(category: str) -> str:
    if category == "MATERIAL_RENDERING_ERROR":
        return "RENDERER_ONLY_CANDIDATE"
    if category == "INTERNAL_CONTRADICTION":
        return "BINDING_OR_RENDERER_REQUIRES_DIAGNOSIS"
    if category in {"NO_DEPENDENCY_MATERIAL", "UNCERTAIN"}:
        return "ABSTAIN_OR_INDEPENDENT_REVIEW"
    return "QUESTION_REPARSING_REQUIRED"


def _write_json(path: Path, value: Mapping[str, Any]) -> None:
    path.write_text(json.dumps(value, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")


def _write_jsonl(path: Path, rows: Iterable[Mapping[str, Any]]) -> None:
    with path.open("w", encoding="utf-8") as handle:
        for row in rows:
            handle.write(json.dumps(row, ensure_ascii=False, sort_keys=True) + "\n")


def _write_csv(path: Path, rows: list[dict[str, Any]], fields: list[str] | None = None) -> None:
    fields = fields or list(dict.fromkeys(key for row in rows for key in row))
    with path.open("w", encoding="utf-8", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=fields, extrasaction="ignore")
        writer.writeheader(); writer.writerows(rows)


def integrate_review(
    review_path: Path | None,
    prereg_path: Path,
    predictions_path: Path,
    audit_path: Path,
    output: Path,
    expected_sha256: str = EXPECTED_REVIEW_SHA256,
    discovered_candidates: list[str] | None = None,
) -> dict[str, Any]:
    output.mkdir(parents=True, exist_ok=True)
    prereg = json.loads(prereg_path.read_text(encoding="utf-8"))
    selected = list(prereg.get("selected", []))
    prereg_keys = [(str(row["dataset"]), str(row["qid"])) for row in selected]
    prereg_by_qid = {str(row["qid"]): row for row in selected}
    base_verification: dict[str, Any] = {
        "expected_filename": REVIEW_NAME,
        "expected_sha256": expected_sha256,
        "review_source_required": REVIEW_SOURCE,
        "preregistration_path": str(prereg_path),
        "preregistration_sha256": sha256(prereg_path),
        "preregistered_n": len(prereg_keys),
        "preregistered_unique_qids": len(set(prereg_keys)),
        "candidate_files_found": discovered_candidates or ([str(review_path)] if review_path else []),
        "runtime_gold_access": False,
        "posthoc_gold_fields_allowed_for_audit_only": True,
    }
    empty_fields = ["record_type", "status", "dataset", "qid", "decision", "reason_code",
                    "failure_category", "repair_layer", "preregistered_stratum", "automatic_audit_class",
                    "validator_miss", "review_source", "runtime_gold_access"]
    if review_path is None or not review_path.is_file():
        verification = dict(base_verification, status="BLOCKED_MISSING_INPUT", input_present=False,
                            sha256_match=False, qid_set_exact=False, qid_order_exact=False,
                            integration_performed=False,
                            missing_evidence=f"No file named {REVIEW_NAME} found in project inputs or attachments")
        _write_json(output / "ai_review_input_verification.json", verification)
        _write_jsonl(output / "ai_review_60_integrated.jsonl", [])
        _write_csv(output / "question_semantic_failure_analysis.csv", [{
            "record_type": "IMPORT_STATUS", "status": "BLOCKED_MISSING_INPUT",
            "review_source": REVIEW_SOURCE, "runtime_gold_access": False,
        }], empty_fields)
        return verification

    actual_sha = sha256(review_path)
    if actual_sha != expected_sha256:
        verification = dict(base_verification, status="BLOCKED_HASH_MISMATCH", input_present=True,
                            selected_input=str(review_path), actual_sha256=actual_sha,
                            sha256_match=False, qid_set_exact=False, qid_order_exact=False,
                            integration_performed=False)
        _write_json(output / "ai_review_input_verification.json", verification)
        _write_jsonl(output / "ai_review_60_integrated.jsonl", [])
        _write_csv(output / "question_semantic_failure_analysis.csv", [{
            "record_type": "IMPORT_STATUS", "status": "BLOCKED_HASH_MISMATCH",
            "review_source": REVIEW_SOURCE, "runtime_gold_access": False,
        }], empty_fields)
        return verification

    reviews = read_jsonl(review_path)
    review_keys = [_qid_key(row, prereg_by_qid) for row in reviews]
    counts = Counter(str(row.get("decision", "")).upper().strip() for row in reviews)
    required_fields = {"qid", "decision", "reason_code", "explanation_en", "question", "frozen_target", "original_chain_class"}
    missing_fields = {str(index): sorted(required_fields - set(row)) for index, row in enumerate(reviews) if required_fields - set(row)}
    qid_set_exact = set(review_keys) == set(prereg_keys) and len(review_keys) == len(set(review_keys)) == 60
    qid_order_exact = review_keys == prereg_keys
    decisions_valid = set(counts).issubset(ALLOWED_DECISIONS) and dict(counts) == EXPECTED_DECISIONS
    valid = len(reviews) == 60 and not missing_fields and qid_set_exact and qid_order_exact and decisions_valid

    verification = dict(base_verification, status="VERIFIED" if valid else "BLOCKED_SCHEMA_OR_QID_MISMATCH",
                        input_present=True, selected_input=str(review_path), actual_sha256=actual_sha,
                        sha256_match=True, review_rows=len(reviews), unique_review_qids=len(set(review_keys)),
                        qid_set_exact=qid_set_exact, qid_order_exact=qid_order_exact,
                        decision_counts=dict(counts), expected_decision_counts=EXPECTED_DECISIONS,
                        decision_distribution_exact=decisions_valid, missing_required_fields=missing_fields,
                        integration_performed=valid)
    _write_json(output / "ai_review_input_verification.json", verification)
    if not valid:
        _write_jsonl(output / "ai_review_60_integrated.jsonl", [])
        _write_csv(output / "question_semantic_failure_analysis.csv", [{
            "record_type": "IMPORT_STATUS", "status": verification["status"],
            "review_source": REVIEW_SOURCE, "runtime_gold_access": False,
        }], empty_fields)
        return verification

    predictions = {(_qid_key(row)): row for row in read_jsonl(predictions_path)}
    with audit_path.open(encoding="utf-8") as handle:
        audits = {(_qid_key(row)): row for row in csv.DictReader(handle)}
    missing_predictions = sorted(set(prereg_keys) - set(predictions))
    missing_audits = sorted(set(prereg_keys) - set(audits))
    if missing_predictions or missing_audits:
        verification.update(status="BLOCKED_BASE_JOIN_MISSING", integration_performed=False,
                            missing_prediction_keys=missing_predictions, missing_audit_keys=missing_audits)
        _write_json(output / "ai_review_input_verification.json", verification)
        _write_jsonl(output / "ai_review_60_integrated.jsonl", [])
        _write_csv(output / "question_semantic_failure_analysis.csv", [{
            "record_type": "IMPORT_STATUS", "status": verification["status"],
            "review_source": REVIEW_SOURCE, "runtime_gold_access": False,
        }], empty_fields)
        return verification

    prereg_by_key = {key: row for key, row in zip(prereg_keys, selected)}
    integrated: list[dict[str, Any]] = []
    analysis: list[dict[str, Any]] = []
    for review, key in zip(reviews, review_keys):
        runtime_review, posthoc = _gold_fields(review)
        decision = str(runtime_review["decision"]).upper().strip()
        reason = str(runtime_review["reason_code"])
        category = classify_failure(decision, reason)
        audit = audits[key]; prereg_row = prereg_by_key[key]
        auto_class = str(audit.get("automatic_audit_class", audit.get("overall_status", "")))
        validator_miss = decision == "FAIL" and str(prereg_row.get("preregistered_stratum")) == "AUTO_STRICT"
        integrated.append({
            "dataset": key[0], "qid": key[1],
            "preregistration": prereg_row,
            "prediction_frozen": predictions[key],
            "automatic_independent_audit": audit,
            "ai_semantic_review": dict(runtime_review, review_source=REVIEW_SOURCE,
                                       independently_human_verified="NOT_PERFORMED"),
            "failure_attribution": {"category": category, "repair_layer": repair_layer(category),
                                    "validator_miss": validator_miss},
            "posthoc_audit_only": posthoc,
            "runtime_gold_access": False,
        })
        analysis.append({
            "record_type": "REVIEW", "status": "INTEGRATED", "dataset": key[0], "qid": key[1],
            "decision": decision, "reason_code": reason, "failure_category": category,
            "repair_layer": repair_layer(category),
            "preregistered_stratum": prereg_row.get("preregistered_stratum", ""),
            "automatic_audit_class": auto_class, "validator_miss": validator_miss,
            "review_source": REVIEW_SOURCE, "runtime_gold_access": False,
        })
    _write_jsonl(output / "ai_review_60_integrated.jsonl", integrated)
    _write_csv(output / "question_semantic_failure_analysis.csv", analysis, empty_fields)
    return verification


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--review", type=Path)
    parser.add_argument("--preregistration", type=Path, default=SOURCE / "pilot_preregistration.json")
    parser.add_argument("--predictions", type=Path, default=SOURCE / "executable_predictions_frozen.jsonl")
    parser.add_argument("--audit", type=Path, default=SOURCE / "independent_evidence_consistency_audit.csv")
    parser.add_argument("--output", type=Path, default=DEFAULT_OUTPUT)
    args = parser.parse_args()
    review, candidates = discover_review(args.review)
    result = integrate_review(review, args.preregistration, args.predictions, args.audit,
                              args.output, discovered_candidates=candidates)
    print(json.dumps(result, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()

