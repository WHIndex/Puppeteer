#!/usr/bin/env python3
from __future__ import annotations

import csv
import hashlib
import json

from experiments.dccer_v7_1.audit_quality import edge_matches
from experiments.dccer_v7_global_dense300.common import ROOT, atomic_json, read_jsonl, sha

OUT = ROOT / "runs/20261130_dccer_v71_r61_unicode_reference"
OBS = ROOT / "runs/20261130_dccer_v71_global_dense300/fixed300_clean_observable_inputs.jsonl"
RAW = ROOT / "reproduce/dataset/raw_qa/2wikimultihopqa/train.jsonl"


def write_csv(path, rows):
    fields = list(dict.fromkeys(key for row in rows for key in row))
    with path.open("w", newline="", encoding="utf-8") as handle:
        writer = csv.DictWriter(handle, fieldnames=fields); writer.writeheader(); writer.writerows(rows)


def main() -> None:
    freeze = json.loads((OUT / "r61_prediction_freeze.json").read_text())
    if sha(OUT / "r61_predictions_frozen.jsonl") != freeze["prediction_sha256"]:
        raise RuntimeError("R61_FIXED_FREEZE_BROKEN")
    predictions = read_jsonl(OUT / "r61_predictions_frozen.jsonl")
    wanted = {row["qid"] for row in predictions}
    raw = {item["id"]: item for item in map(json.loads, RAW.open()) if item["id"] in wanted}
    observable = {row["qid"]: row for row in read_jsonl(OBS)}
    rows = []
    for item in predictions:
        qid = item["qid"]; reference = item["plan"].get("observable_reference") or {}
        documents = {int(doc["index"]): doc for doc in observable[qid]["documents"]}
        used = set(); edge_flags = []; provenance = []
        for edge in reference.get("evidence", []):
            matches = [index for index, truth in enumerate(raw[qid].get("evidences", [])) if index not in used and edge_matches(edge, truth)]
            edge_flags.append(bool(matches))
            if matches: used.add(matches[0])
            document = documents.get(int(edge.get("source_document_index", -1)))
            provenance.append(bool(
                document and hashlib.sha256(document["text"].encode()).hexdigest() == edge.get("source_text_sha256")
                and document["text"][edge["span_start"]:edge["span_end"]] == edge["evidence_span"]
            ))
        strict = bool(reference.get("strict_reference_confirmed"))
        rows.append({
            "order": item["order"], "qid": qid, "operation": item["ir"]["operation"],
            "strict": strict, "edge_count": len(edge_flags), "edge_aligned": sum(edge_flags),
            "chain_correct_posthoc": strict and bool(edge_flags) and all(edge_flags) and all(provenance),
            "provenance_exact": bool(provenance) and all(provenance),
            "changed_material": bool(item.get("r61_changed_from_r5")),
            "gold_usage": "POSTHOC_ONLY_AFTER_R61_PREDICTION_FREEZE",
        })
    write_csv(OUT / "r61_reference_quality.csv", rows)
    strict = [row for row in rows if row["strict"]]; changed = [row for row in rows if row["changed_material"]]
    changed_failures = [row for row in changed if not row["chain_correct_posthoc"]]
    inherited_failures = [row for row in strict if not row["chain_correct_posthoc"] and not row["changed_material"]]
    receipt = {
        "status": "PASS_INCREMENTAL_CHANGES" if not changed_failures else "FAIL_NEW_REFERENCE_ERROR",
        "strict": len(strict), "strict_chain_correct": sum(row["chain_correct_posthoc"] for row in strict),
        "edges": sum(row["edge_count"] for row in strict), "edges_aligned": sum(row["edge_aligned"] for row in strict),
        "provenance_failures": sum(not row["provenance_exact"] for row in strict),
        "changed_materials": len(changed), "changed_strict_correct": sum(row["chain_correct_posthoc"] for row in changed),
        "new_reference_failures": len(changed_failures),
        "inherited_unchanged_reference_failures": len(inherited_failures),
        "inherited_failure_qids": [row["qid"] for row in inherited_failures],
        "gold_loaded_only_after_prediction_freeze": True,
    }
    atomic_json(OUT / "r61_fixed_quality_gate.json", receipt)
    print(json.dumps(receipt, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
