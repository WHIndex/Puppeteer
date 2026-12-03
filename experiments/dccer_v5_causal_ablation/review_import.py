#!/usr/bin/env python3
"""Validate and integrate the fixed-60 V5 AI reviews without Gold access."""
from __future__ import annotations

import argparse
import csv
import hashlib
import json
from pathlib import Path
from typing import Any


ROOT = Path(__file__).resolve().parents[2]
PREREG = ROOT / "runs/20261129_175700_dccer_fixed900_executable_evidence/pilot_preregistration.json"
REVIEW27 = ROOT / "inputs/dccer_v5_semantic_review_27.jsonl"
PACK27 = ROOT / "runs/20261129_190810_dccer_v5_review_reader_prep/v5_27_cases_for_chatgpt_review.jsonl"
PACK33 = ROOT / "runs/20261129_194330_dccer_v5_reader_mechanism_expansion/v5_remaining_semantic_review.jsonl"
REVIEW33 = ROOT / "inputs/dccer_v5_ai_review_remaining33.jsonl"
EXPECTED33_SHA = "0ce2debd2d6b315fac41295be6149c64b2f74f0af0a599161cbc58de29e046bc"
SOURCE = "AI_SEMANTIC_REVIEW_NOT_HUMAN"


def loadjl(path: Path) -> list[dict[str, Any]]:
    return [json.loads(line) for line in path.open(encoding="utf-8") if line.strip()]


def digest_bytes(value: str) -> str:
    return hashlib.sha256(value.encode()).hexdigest()


def sha(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def main(output: Path) -> None:
    selected = json.loads(PREREG.read_text(encoding="utf-8"))["selected"]
    pack27 = {row["qid"]: row for row in loadjl(PACK27)}
    pack33 = {row["qid"]: row for row in loadjl(PACK33)}
    review27 = {row["qid"]: row for row in loadjl(REVIEW27)}
    review33_rows = loadjl(REVIEW33) if REVIEW33.exists() and sha(REVIEW33) == EXPECTED33_SHA else []
    review33 = {row["qid"]: row for row in review33_rows}
    fields = [
        "preregistration_order", "dataset", "qid", "manifest_order", "preregistered_stratum",
        "v5_review_partition", "review_input_status", "decision", "reason_code", "explanation",
        "review_source", "reviewed_material_version", "dependency_material_sha256",
        "frozen_target", "target_type", "core_multihop_semantic_pass",
        "independently_human_verified", "gold_used", "packet_consistency",
    ]
    integrated = []
    for order, selected_row in enumerate(selected):
        qid = selected_row["qid"]
        first = qid in review27
        package = (pack27 if first else pack33)[qid]
        review = (review27 if first else review33).get(qid, {})
        material = (package.get("materials") or {}).get("DEPENDENCY_COMPLETE") or package.get("dependency_material", "")
        material_hash = digest_bytes(material) if material else str(package.get("dependency_material_sha256", ""))
        consistent = bool(review) and all((
            str(review.get("dataset")) == str(selected_row["dataset"]),
            str(review.get("preregistration_order")) == str(order),
            str(review.get("manifest_order")) == str(selected_row["manifest_order"]),
            str(review.get("frozen_target")) == str(package.get("frozen_target")),
            str(review.get("target_type")) == str(package.get("target_type")),
            str(review.get("dependency_material_sha256")) == material_hash,
            str(review.get("review_source")) == SOURCE,
            review.get("gold_used") is False,
            review.get("independently_human_verified") is False,
        ))
        integrated.append({
            "preregistration_order": order,
            "dataset": selected_row["dataset"],
            "qid": qid,
            "manifest_order": selected_row["manifest_order"],
            "preregistered_stratum": selected_row["preregistered_stratum"],
            "v5_review_partition": "FIRST27" if first else "REMAINING33",
            "review_input_status": "IMPORTED" if review else "MISSING_REVIEW_FILE",
            "decision": review.get("decision", "NOT_IMPORTED"),
            "reason_code": review.get("reason_code", "REVIEW_FILE_MISSING"),
            "explanation": review.get("explanation", ""),
            "review_source": review.get("review_source", "NOT_AVAILABLE"),
            "reviewed_material_version": review.get("reviewed_material_version", "NOT_AVAILABLE"),
            "dependency_material_sha256": material_hash,
            "frozen_target": package.get("frozen_target", ""),
            "target_type": package.get("target_type", ""),
            "core_multihop_semantic_pass": review.get("core_multihop_semantic_pass", ""),
            "independently_human_verified": review.get("independently_human_verified", ""),
            "gold_used": review.get("gold_used", ""),
            "packet_consistency": consistent,
        })
    with (output / "ai_review_fixed60_integrated.csv").open("w", encoding="utf-8", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=fields)
        writer.writeheader()
        writer.writerows(integrated)
    if sum(row["packet_consistency"] for row in integrated) != (27 + len(review33_rows)):
        raise RuntimeError("an imported AI-review row does not match its frozen packet")


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    main(args.output)
