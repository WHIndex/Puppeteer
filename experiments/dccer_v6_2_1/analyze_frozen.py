"""Post-freeze, same-QID V6/V6.2/V6.2.1 analysis for Test-F.

This module is deliberately outside the algorithm freeze.  It does not alter
or select predictions; it only reruns the two historical frozen algorithms on
the already frozen Test-F QIDs and computes paired descriptive statistics.
"""
from __future__ import annotations

import csv
import json
from collections import Counter
from pathlib import Path

from experiments.dccer_v6_2.run_v6_2 import predict_v6, predict_v62
from .run_v6_2_1 import raw_for, read_jsonl, version_metrics, write_csv, write_json


def main() -> None:
    root = Path(__file__).resolve().parents[2]
    out = root / "runs/20261130_153500_dccer_v6_2_1"
    manifest = json.loads((out / "v621_testf_manifest.json").read_text(encoding="utf-8"))
    qids = set(map(str, manifest["qids"])); raw = raw_for(qids)
    frozen_new = read_jsonl(out / "v621_testf_results.jsonl")
    if [row["qid"] for row in frozen_new] != manifest["qids"]:
        raise RuntimeError("TEST_F_PREDICTION_ORDER_MISMATCH")
    old6 = [predict_v6(raw[qid], "INDEPENDENT_TEST_F", i) for i, qid in enumerate(manifest["qids"])]
    old62 = [predict_v62(raw[qid], "INDEPENDENT_TEST_F", i) for i, qid in enumerate(manifest["qids"])]
    rows = []
    for triples in zip(old6, old62, frozen_new):
        qid = triples[2]["qid"]
        for version, prediction in zip(("V6", "V6.2", "V6.2.1"), triples):
            rows.append({"qid": qid, "question": raw[qid]["question"], "version": version,
                         **version_metrics(prediction, raw[qid])})
    write_csv(out / "v621_testf_paired_metrics.csv", rows)
    summary = {}
    metrics = ("ir_semantic_pass", "material_hard_pass", "reference_confirmed",
               "strict_reference_confirmed", "reference_error_posthoc",
               "target_collision_posthoc", "target_distinct_posthoc")
    for version in ("V6", "V6.2", "V6.2.1"):
        selected = [row for row in rows if row["version"] == version]
        summary[version] = {key: sum(int(row[key]) for row in selected) for key in metrics}
    transitions = Counter()
    by = {(row["qid"], row["version"]): row for row in rows}
    for qid in manifest["qids"]:
        a, b = by[(qid, "V6.2")], by[(qid, "V6.2.1")]
        transitions[(a["strict_reference_confirmed"], b["strict_reference_confirmed"])] += 1
    result = {"status": "POST_FREEZE_ANALYSIS_COMPLETE", "testf_n": len(qids),
              "algorithm_modified_after_testf_open": False, "summary": summary,
              "v62_to_v621_strict_reference_transitions": {
                  f"{a}_to_{b}": n for (a, b), n in sorted(transitions.items())},
              "note": "analysis code is not part of the frozen predictor"}
    write_json(out / "v621_testf_paired_summary.json", result)
    print(json.dumps(result, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
