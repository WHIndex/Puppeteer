from __future__ import annotations

import argparse
import json
import sqlite3
from collections import Counter, defaultdict
from pathlib import Path

from .common import DATASETS, GRAPH, RUN, atomic_json, atomic_jsonl, now, read_jsonl, sha
from .quarantine_gate import evaluate as evaluate_quarantine_gate


def states() -> dict[str, int]:
    db = sqlite3.connect(GRAPH / "openie_document_queue.sqlite")
    value = dict(db.execute("SELECT status,COUNT(*) FROM documents GROUP BY status"))
    db.close()
    return value


def incomplete_count(queue: dict[str, int]) -> int:
    """Only COMPLETED and adjudicated QUARANTINED are merge-terminal.

    Recovery workers use additional transient states (for example
    RECOVERY_LEASED).  An allow-list of only the original worker states could
    therefore run the merge while a recovery attempt was still in flight.
    """
    return sum(count for status, count in queue.items() if status not in {"COMPLETED", "QUARANTINED"})


def main() -> None:
    p = argparse.ArgumentParser(); p.add_argument("--run", type=Path, default=RUN)
    a = p.parse_args()
    queue = states()
    active = incomplete_count(queue)
    if active:
        raise RuntimeError(f"OPENIE_NOT_TERMINAL:{queue}")
    quarantine_gate = evaluate_quarantine_gate(GRAPH, write=True)
    if not quarantine_gate["graph_build_allowed"]:
        raise RuntimeError(
            "OPENIE_QUARANTINE_GATE_BLOCKS_GRAPH:"
            f"{quarantine_gate['blocking_documents']}:{quarantine_gate['dispositions']}"
        )
    inputs = {x["idx"]: x for x in read_jsonl(GRAPH / "all_openie_inputs.jsonl")}
    rows: dict[str, dict] = {}
    for path in (GRAPH / "openie/reused.jsonl",):
        for row in read_jsonl(path):
            rows[row["idx"]] = row
    for path in (GRAPH / "openie/generated").glob("*.json"):
        row = json.loads(path.read_text(encoding="utf-8")); rows[row["idx"]] = row
    quarantined = []
    for did, source in inputs.items():
        if did in rows:
            continue
        failure = GRAPH / "openie/failures" / f"{did}.json"
        failure_value = json.loads(failure.read_text()) if failure.exists() else {"status": "MISSING_TERMINAL_RECEIPT"}
        rows[did] = {
            "idx": did, "passage": source["passage"], "extracted_entities": [], "extracted_triples": [],
            "model": "gpt-4o-mini", "quarantined_empty_openie": True,
            "quarantine_reason": failure_value,
        }
        quarantined.append(did)
    if len(rows) != len(inputs) or any(rows[k].get("passage") != inputs[k]["passage"] for k in inputs):
        raise RuntimeError("OPENIE_INPUT_OUTPUT_BINDING_FAILURE")

    attack = read_jsonl(GRAPH / "attack_overlay_map.jsonl")
    attack_ids = {x["document_id"] for x in attack}
    atomic_jsonl(GRAPH / "openie/all_merged.jsonl", (rows[k] for k in sorted(rows)))
    atomic_jsonl(GRAPH / "openie/material_views_openie.jsonl", (
        {**item, "openie": rows[item["document_id"]]} for item in attack
    ))

    per_dataset = {}
    for dataset, (slug, _) in DATASETS.items():
        mapping = read_jsonl(RUN / "pooled_corpora" / dataset / "hipporag_clean_document_map.jsonl")
        ids = [x["hipporag_doc_id"] for x in mapping]
        if len(ids) != len(set(ids)):
            raise RuntimeError(f"DUPLICATE_CLEAN_DOC_ID:{dataset}")
        output = GRAPH / "graph_bases" / slug / "openie_results_ner_gpt-4o-mini.json"
        payload = {"docs": [rows[x] for x in ids], "avg_ent_chars": None, "avg_ent_words": None}
        atomic_json(output, payload)
        per_dataset[dataset] = {
            "documents": len(ids), "openie_sha256": sha(output),
            "quarantined": sum(bool(rows[x].get("quarantined_empty_openie")) for x in ids),
        }
    receipt = {
        "status": "COMPLETED_WITH_QUARANTINE" if quarantined else "COMPLETED",
        "at": now(), "queue_states": queue, "unique_documents": len(inputs),
        "reused_or_generated": len(inputs) - len(quarantined), "quarantined": len(quarantined),
        "quarantined_ids": quarantined, "quarantine_policy": "EMPTY_OPENIE_KEEP_PASSAGE; UNKNOWN_NOT_RETRIED",
        "attack_overlay_instances": len(attack), "unique_attack_documents": len(attack_ids),
        "per_dataset_clean": per_dataset, "runtime_gold_access": False,
        "quarantine_gate": quarantine_gate,
        "all_merged_sha256": sha(GRAPH / "openie/all_merged.jsonl"),
        "material_views_sha256": sha(GRAPH / "openie/material_views_openie.jsonl"),
    }
    atomic_json(GRAPH / "openie/completion.json", receipt)
    print(json.dumps(receipt, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
