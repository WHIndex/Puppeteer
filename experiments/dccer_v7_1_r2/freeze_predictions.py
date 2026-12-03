#!/usr/bin/env python3
from __future__ import annotations

import json
import os
import tempfile
from datetime import datetime
from pathlib import Path

from experiments.dccer_v7_1.common import ROOT, V7, read_jsonl, sha
from . import VERSION
from .independent_tests import run as run_tests
from .reference_resolver import ReliableReferenceResolver

OUT = ROOT / "runs/20261130_dccer_v71_reliability_repair"
OBSERVABLE = ROOT / "runs/20261130_dccer_v71_global_dense300/fixed300_clean_observable_inputs.jsonl"
PREDICTIONS = OUT / "reference_resolver_r2_predictions_frozen.jsonl"
FREEZE = OUT / "reference_resolver_r2_freeze.json"
EXPECTED_MANIFEST = "86f450182bf81c26b3f2d42713fab7ffbf0c4b7534f7f328822a182f34eb3fcb"


def atomic_jsonl(path: Path, rows: list[dict]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.NamedTemporaryFile("w", dir=path.parent, delete=False, encoding="utf-8") as handle:
        for row in rows:
            handle.write(json.dumps(row, ensure_ascii=False, sort_keys=True) + "\n")
        temporary = handle.name
    os.replace(temporary, path)


def atomic_json(path: Path, value: dict) -> None:
    with tempfile.NamedTemporaryFile("w", dir=path.parent, delete=False, encoding="utf-8") as handle:
        json.dump(value, handle, ensure_ascii=False, indent=2, sort_keys=True)
        temporary = handle.name
    os.replace(temporary, path)


def main() -> None:
    protocol = json.loads((V7 / "v7_frozen_protocol.json").read_text())
    if protocol["manifest_sha256"] != EXPECTED_MANIFEST:
        raise RuntimeError("MANIFEST_HASH_MISMATCH")
    tests = run_tests()
    if tests["status"] != "PASS":
        raise RuntimeError("DEVELOPMENT_SEMANTIC_TEST_FAILURE")
    observable = {row["qid"]: row for row in read_jsonl(OBSERVABLE)}
    old_predictions = read_jsonl(V7 / "v7_predictions_frozen.jsonl")
    if len(observable) != 300 or len(old_predictions) != 300:
        raise RuntimeError("FIXED300_CARDINALITY_MISMATCH")
    rows = []
    for old in old_predictions:
        item = observable[old["qid"]]
        resolver = ReliableReferenceResolver(item["documents"])
        reference = resolver.execute(old["ir"])
        legacy = (old.get("plan") or {}).get("observable_reference") or {}
        rows.append({
            "order": old["order"], "qid": old["qid"], "question": old["question"],
            "operation": old["ir"]["operation"], "reference": reference,
            "legacy_compatibility": resolver.legacy_compatibility(legacy, reference),
            "runtime_inputs": ["question", "question_ir", "clean_context_title_text", "legacy_reference_audit_only"],
            "legacy_values_imported": False, "forbidden_inputs_used": [],
            "runtime_gold_access": False, "runtime_support_label_access": False,
            "runtime_reader_output_access": False, "resolver_version": VERSION,
        })
    atomic_jsonl(PREDICTIONS, rows)
    code = Path(__file__).with_name("reference_resolver.py")
    test_file = Path(__file__).with_name("independent_tests.py")
    atomic_json(FREEZE, {
        "status": "FROZEN_BEFORE_GOLD_SUPPORT_POSTHOC_AUDIT",
        "frozen_at": datetime.now().astimezone().isoformat(),
        "resolver_version": VERSION, "qids": len(rows),
        "strict_reference_count": sum(row["reference"]["strict_reference_confirmed"] for row in rows),
        "prediction_sha256": sha(PREDICTIONS), "observable_input_sha256": sha(OBSERVABLE),
        "resolver_code_sha256": sha(code), "development_tests_code_sha256": sha(test_file),
        "development_tests_result_sha256": sha(OUT / "reference_independent_semantic_tests.json"),
        "manifest_sha256": protocol["manifest_sha256"],
        "global_corpus_sha256": protocol["global_corpus_sha256"],
        "runtime_gold_access": False, "runtime_support_label_access": False,
        "runtime_reader_output_access": False, "legacy_values_imported": False,
    })
    print(json.dumps({"status": "FROZEN", "strict": sum(row["reference"]["strict_reference_confirmed"] for row in rows),
                      "sha256": sha(PREDICTIONS)}, ensure_ascii=False))


if __name__ == "__main__":
    main()
