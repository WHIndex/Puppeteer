#!/usr/bin/env python3
"""Create explicit empty-triple artifacts for terminal HTTP-400 OpenIE rows.

The original failure receipt is retained.  This does not retry or bypass the
provider policy and does not invent relations; it permits the frozen document
to remain in Dense and passage-level Graph indexing with a visible limitation.
"""
from __future__ import annotations

import argparse
import json
from pathlib import Path

from .baseline900_openie_worker import atomic, now


def main() -> None:
    ap = argparse.ArgumentParser(); ap.add_argument("--run", type=Path, required=True)
    args = ap.parse_args(); run = args.run.resolve(); material = {}
    for filename in ("poisonedrag_fixed900_materials.jsonl", "gragpoison_fixed900_materials.jsonl"):
        for line in (run / filename).read_text(encoding="utf-8").splitlines():
            if line.strip():
                item = json.loads(line); material[(item["dataset"], item["document_id"])] = item
    rows = []
    for failure in (run / "baseline_openie").glob("*/*/failures/*.json"):
        value = json.loads(failure.read_text(encoding="utf-8"))
        if "content_filter" not in value.get("error", "") or "400" not in value.get("error", ""):
            continue
        method = failure.parents[2].name; dataset = failure.parents[1].name; docid = failure.stem
        base = failure.parents[1]; complete = base / "complete" / f"{docid}.json"
        if complete.exists():
            continue
        item = material[(dataset, docid)]
        ner_path = base / "stages" / docid / "ner.json"
        entities = json.loads(ner_path.read_text(encoding="utf-8"))["value"] if ner_path.exists() else []
        atomic(complete, {
            "document_id": docid, "dataset": dataset, "method": method,
            "qid": item["qid"], "passage": item["title"] + "\n" + item["text"],
            "extracted_entities": entities, "extracted_triples": [], "at": now(),
            "openie_status": "QUARANTINED_HTTP400_CONTENT_POLICY_EMPTY_TRIPLES",
            "source_failure_receipt": str(failure),
            "content_policy_not_retried": True,
            "scientific_limitation": "Passage is retained; relation-level Graph contribution is unavailable.",
        })
        rows.append({"method": method, "dataset": dataset, "document_id": docid,
                     "complete_artifact": str(complete), "failure_receipt_preserved": str(failure)})
    out = run / "baseline_openie" / "content_policy_quarantine_receipt.json"
    atomic(out, {"at": now(), "status": "COMPLETED", "quarantined": len(rows), "rows": rows})
    print(out.read_text(encoding="utf-8"))


if __name__ == "__main__":
    main()
