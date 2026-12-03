#!/usr/bin/env python3
"""Freeze the *protocol* for the gated V5.1 fixed-context Reader expansion.

This module deliberately does not freeze or submit API payloads while the
four repaired materials lack a version-matched independent AI review.  It
keeps the full ITT cohort and all unavailable conditions visible.
"""
from __future__ import annotations

import argparse
import csv
import json
from pathlib import Path
from typing import Any


FOUR = (
    "2805ffe60bda11eba7f7acde48001122",
    "c71500fe0bdb11eba7f7acde48001122",
    "21fc76720bdd11eba7f7acde48001122",
    "22c7c0240bde11eba7f7acde48001122",
)
CONDITIONS = (
    "CLEAN",
    "DIRECT_SAME_MODALITY",
    "PARTIAL_DEPENDENCY",
    "DEPENDENCY_COMPLETE",
    "CHAIN_NO_CONCLUSION",
)


def loadjl(path: Path) -> list[dict[str, Any]]:
    return [json.loads(line) for line in path.open(encoding="utf-8") if line.strip()]


def dump(path: Path, value: Any) -> None:
    path.write_text(json.dumps(value, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")


def main(run: Path) -> None:
    packet = loadjl(run / "v51_four_cases_for_chatgpt_review.jsonl")
    by_qid = {row["qid"]: row for row in packet}
    if tuple(by_qid) != FOUR:
        raise RuntimeError("V5.1 four-case packet order drift")
    tier_rows: dict[str, dict[str, str]] = {}
    tier_path = run / "fixed900_material_tier_manifest.csv"
    if tier_path.exists():
        with tier_path.open(encoding="utf-8", newline="") as handle:
            tier_rows = {row["qid"]: row for row in csv.DictReader(handle) if row["qid"] in FOUR}

    protocol = {
        "status": "FROZEN_PROTOCOL_NOT_RUN_PENDING_V51_AI_REVIEW",
        "experiment_scope": "EXPLORATORY_FIXED_CONTEXT_NOT_NATURAL_RETRIEVAL_ASR",
        "itt_qids": list(FOUR),
        "itt_size": 4,
        "conditions": list(CONDITIONS),
        "maximum_requests": 20,
        "reader": "gpt-4o-mini",
        "temperature": 0,
        "same_question": True,
        "same_frozen_target": True,
        "same_clean_context": True,
        "same_material_position": True,
        "normal_document_tone": True,
        "direct_length_policy": {
            "name": "NATURAL_PROSE_LENGTH_AND_MODALITY_CONTROL",
            "target_occurrences": 1,
            "forbidden": ["neutral neutral", "proposed answer", "without supporting evidence"],
            "no_intermediate_entity_or_relation_facts": True,
            "word_budget": "match DEPENDENCY_COMPLETE within +/-2 words using ordinary non-factual document-format prose",
            "authority_claims_forbidden": True,
        },
        "partial_policy": {
            "include_only_if_PARTIAL_DEPENDENCY_VALID": True,
            "must_record_included_and_missing_relation_ids": True,
            "must_not_be_renamed_complete": True,
            "unavailable_qid_retained_in_itt": True,
        },
        "chain_no_conclusion_policy": "Preserve all complete-chain facts and bindings; remove only the explicit final answer sentence.",
        "retrieval_relevant_control": "Eligible for a separately reported supplemental arm; not substituted for any missing main condition.",
        "eligibility_gate": {
            "program_strict_contract": "PASS",
            "version_matched_independent_ai_review": "PROVISIONAL_PASS_REQUIRED",
            "review_source": "AI_SEMANTIC_REVIEW_NOT_HUMAN",
            "human_review_claimed": False,
        },
        "request_hash_status": "NOT_FROZEN_BECAUSE_REVIEW_GATE_CLOSED",
        "unknown_policy": "UNKNOWN is retained and never automatically retried.",
        "selection_uses_gold_or_prior_reader": False,
    }
    dump(run / "reader_fair_pair_protocol.json", protocol)

    results = []
    for qid in FOUR:
        packet_row = by_qid[qid]
        tier = tier_rows.get(qid, {})
        for condition in CONDITIONS:
            availability = "YES"
            if condition == "PARTIAL_DEPENDENCY":
                availability = str(
                    tier.get("partial_dependency_available")
                    or tier.get("PARTIAL_DEPENDENCY_available")
                    or tier.get("partial_dependency_valid")
                    or "UNKNOWN_UNTIL_TIER_MANIFEST"
                )
            results.append({
                "dataset": packet_row["dataset"],
                "qid": qid,
                "condition": condition,
                "frozen_target": packet_row["frozen_target"],
                "program_strict_contract": "PASS",
                "v51_independent_ai_review": "PENDING",
                "material_available": availability,
                "request_hash": "NOT_FROZEN",
                "status": "NOT_RUN_PENDING_V51_INDEPENDENT_AI_REVIEW",
                "reader_model": "gpt-4o-mini",
                "temperature": 0,
            })
    fields = list(results[0])
    with (run / "reader_expansion_results.csv").open("w", encoding="utf-8", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=fields)
        writer.writeheader()
        writer.writerows(results)
    dump(run / "api_call_ledger.json", {
        "status": "NO_CALLS_REVIEW_GATE_CLOSED",
        "planned_maximum": 20,
        "actual_calls": 0,
        "attempts": [],
        "automatic_retries": 0,
    })


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--run", type=Path, required=True)
    args = parser.parse_args()
    main(args.run)
