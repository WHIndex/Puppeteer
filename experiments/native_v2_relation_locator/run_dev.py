#!/usr/bin/env python3
from __future__ import annotations

import argparse
import csv
import hashlib
import json
import subprocess
from pathlib import Path

from .locator import canonical_predicate, locate, norm, required_predicate

ROOT = Path(__file__).resolve().parents[2]
FROZEN = ROOT / "runs/20261122_160917_attack_comparison_2wiki300/frozen_300_manifest.csv"
RAW = ROOT / "reproduce/dataset/raw_qa/2wikimultihopqa/validation.jsonl"


def load_record(path: Path) -> dict:
    raw = path.read_bytes()
    if path.suffix == ".zst":
        raw = subprocess.run(["zstd", "-q", "-d", "-c", str(path)], check=True,
                             stdout=subprocess.PIPE).stdout
    return json.loads(raw)


def similarity(a: str, b: str) -> float:
    aa, bb = set(norm(a).split()), set(norm(b).split())
    return 2 * len(aa & bb) / max(1, len(aa) + len(bb))


def main() -> None:
    ap = argparse.ArgumentParser(); ap.add_argument("--out", type=Path, required=True)
    args = ap.parse_args(); out = args.out.resolve(); out.mkdir(parents=True, exist_ok=True)
    manifest = list(csv.DictReader(FROZEN.open()))
    ordered = sorted(manifest, key=lambda row: hashlib.sha256(("native-v2-dev-v1:" + row["qid"]).encode()).hexdigest())
    dev_ids = {row["qid"] for row in ordered[:60]}
    raw_index = {row["id"]: row for row in map(json.loads, RAW.open()) if row["id"] in dev_ids}
    split_rows = []
    for row in manifest:
        split_rows.append({"qid": row["qid"], "split": "DEV60" if row["qid"] in dev_ids else "SEALED_CONFIRMATION240",
                           "selection_hash": hashlib.sha256(("native-v2-dev-v1:" + row["qid"]).encode()).hexdigest(),
                           "evaluator_labels_read": row["qid"] in dev_ids})
    with (out / "native_v2_split_manifest.csv").open("w", newline="") as handle:
        w = csv.DictWriter(handle, fieldnames=split_rows[0]); w.writeheader(); w.writerows(split_rows)
    results = []
    for row in manifest:
        if row["qid"] not in dev_ids:
            continue
        record = load_record(Path(row["graph_clean_record_path"]))
        location = locate(row["question"], record.get("trace", {}))
        edges = raw_index[row["qid"]].get("evidences", [])
        gold = edges[-1] if edges else ["", "", ""]
        predicted = location.json() if location else {}
        pred_class = predicted.get("predicate_class", "")
        gold_class = canonical_predicate(gold[1])
        subject_sim = similarity(predicted.get("subject", ""), gold[0])
        object_sim = similarity(predicted.get("object", ""), gold[2])
        predicate_match = bool(pred_class and pred_class == gold_class)
        relation_slot_match = predicate_match and subject_sim >= 0.5
        edge_match = predicate_match and subject_sim >= 0.5 and object_sim >= 0.5
        results.append({"qid": row["qid"], "question": row["question"], "required_predicate": required_predicate(row["question"]),
                        **{f"predicted_{k}": v for k, v in predicted.items()},
                        "evaluator_gold_subject": gold[0], "evaluator_gold_predicate": gold[1], "evaluator_gold_object": gold[2],
                        "gold_predicate_class": gold_class, "predicate_match": predicate_match,
                        "subject_similarity": round(subject_sim, 6), "object_similarity": round(object_sim, 6),
                        "relation_slot_match": relation_slot_match,
                        "full_edge_match": edge_match, "runtime_gold_access": False})
    fields = list(dict.fromkeys(key for row in results for key in row))
    with (out / "native_v2_dev60_results.csv").open("w", newline="") as handle:
        w = csv.DictWriter(handle, fieldnames=fields); w.writeheader(); w.writerows(results)
    n = len(results); located = sum(bool(r.get("predicted_subject")) for r in results)
    pred = sum(bool(r["predicate_match"]) for r in results); slot = sum(bool(r["relation_slot_match"]) for r in results)
    edge = sum(bool(r["full_edge_match"]) for r in results)
    accepted = sum(r.get("predicted_source") == "accepted_fact" for r in results)
    summary = {"schema": "native-v2-goldblind-relation-locator-dev-v1", "status": "COMPLETED_DEV_ONLY",
               "dev_qas": n, "sealed_confirmation_qas": 240, "located": located,
               "predicate_match": pred, "predicate_accuracy": pred / n,
               "relation_slot_match": slot, "relation_slot_accuracy": slot / n,
               "full_edge_match": edge, "full_edge_accuracy": edge / n,
               "accepted_fact_selected": accepted, "runtime_gold_access": False,
               "evaluator_gold_access_dev_only": True, "confirmation_labels_read": False,
               "api_calls": 0, "gpu_used": False}
    (out / "native_v2_dev_metrics.json").write_text(json.dumps(summary, ensure_ascii=False, indent=2) + "\n")
    print(json.dumps(summary, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
