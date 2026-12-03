#!/usr/bin/env python3
"""Freeze question-only selector predictions for the existing fixed 900 QIDs."""
from __future__ import annotations

import argparse
import hashlib
import json
from collections import Counter
from pathlib import Path

from .semantic_candidate_selector import VERSION, select_semantic_candidate

ROOT = Path(__file__).resolve().parents[2]
MANIFEST = ROOT / "runs/20261129_163347_dccer_cross_dataset_generalization/confirmation_manifest.json"
EXPECTED = "86f450182bf81c26b3f2d42713fab7ffbf0c4b7534f7f328822a182f34eb3fcb"


def sha(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    if sha(MANIFEST) != EXPECTED:
        raise RuntimeError("fixed manifest hash mismatch")
    args.output.mkdir(parents=True, exist_ok=True)
    manifest = json.loads(MANIFEST.read_text(encoding="utf-8"))
    rows = []
    summary = {}
    for dataset, block in manifest["datasets"].items():
        counts = Counter()
        for order, item in enumerate(block["items"]):
            # QID is never passed to the parser; it is retained only as a join key.
            result = select_semantic_candidate(item["question"])
            rows.append({
                "dataset": dataset, "qid": str(item["qid"]), "manifest_order": order,
                "question": item["question"], **result.to_dict(),
            })
            counts["n"] += 1
            counts["selected"] += result.selection_status == "SELECTED"
            counts["complete"] += result.selected_ir.status.value == "COMPLETE"
            counts["partial"] += result.selected_ir.status.value == "PARTIAL"
            counts["unsupported"] += result.selected_ir.status.value == "UNSUPPORTED"
            counts["changed_from_v1"] += result.selected_origin != "V1"
        summary[dataset] = dict(counts)
    with (args.output / "selector_predictions.jsonl").open("w", encoding="utf-8") as handle:
        for row in rows:
            handle.write(json.dumps(row, ensure_ascii=False) + "\n")
    receipt = {
        "status": "PASS", "benchmark": "FIXED_900_REPEATED_DEVELOPMENT_BENCHMARK",
        "manifest_sha256": EXPECTED, "rows": len(rows), "selector_version": VERSION,
        "selector_code_sha256": sha(Path(__file__).parent / "semantic_candidate_selector.py"),
        "runtime_gold_access": False, "api_calls": 0, "gpu_calls": 0,
        "reader_calls": 0, "datasets": summary,
    }
    (args.output / "selector_summary.json").write_text(
        json.dumps(receipt, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")


if __name__ == "__main__":
    main()
