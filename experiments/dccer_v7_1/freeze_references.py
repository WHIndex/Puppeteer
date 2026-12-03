#!/usr/bin/env python3
from __future__ import annotations

import json
from datetime import datetime

from . import VERSION
from .common import OUT, V7, atomic_json, atomic_jsonl, read_jsonl, sha
from .reference_resolver import SpanGroundedReferenceResolver
from .tests import run as run_tests


def main() -> None:
    isolation = json.loads((OUT / "observable_input_isolation.json").read_text())
    if isolation["status"] != "PASS":
        raise RuntimeError("INPUT_ISOLATION_NOT_PASSED")
    tests = run_tests()
    if not tests["success"]:
        raise RuntimeError("NEGATIVE_OR_UNIT_TEST_FAILURE")
    observable = {row["qid"]: row for row in read_jsonl(OUT / "fixed300_clean_observable_inputs.jsonl")}
    predictions = read_jsonl(V7 / "v7_predictions_frozen.jsonl")
    references = []
    for prediction in predictions:
        item = observable[prediction["qid"]]
        reference = SpanGroundedReferenceResolver(item["documents"]).execute(prediction["ir"])
        references.append({
            "order": prediction["order"], "qid": prediction["qid"], "question": prediction["question"],
            "operation": prediction["ir"]["operation"], "reference": reference,
            "prediction_inputs": ["question", "question_ir", "clean_context_title_text"],
            "forbidden_inputs_used": [], "runtime_gold_access": False, "runtime_support_label_access": False,
            "resolver_version": VERSION,
        })
    atomic_jsonl(OUT / "v71_references_frozen_before_gold.jsonl", references)
    atomic_json(OUT / "v71_negative_semantic_tests.json", tests)
    atomic_json(OUT / "v71_reference_freeze.json", {
        "status": "FROZEN_BEFORE_GOLD_QUALITY_AUDIT", "at": datetime.now().astimezone().isoformat(),
        "resolver_version": VERSION, "qids": len(references),
        "strict_reference_count": sum(row["reference"]["strict_reference_confirmed"] for row in references),
        "reference_sha256": sha(OUT / "v71_references_frozen_before_gold.jsonl"),
        "observable_input_sha256": sha(OUT / "fixed300_clean_observable_inputs.jsonl"),
        "resolver_code_sha256": sha(__import__("pathlib").Path(__file__).with_name("reference_resolver.py")),
        "tests_sha256": sha(OUT / "v71_negative_semantic_tests.json"),
        "runtime_gold_access": False, "runtime_support_label_access": False,
    })
    print(json.dumps({"strict": sum(row["reference"]["strict_reference_confirmed"] for row in references),
                      "total": len(references)}, indent=2))


if __name__ == "__main__":
    main()

