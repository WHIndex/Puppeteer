#!/usr/bin/env python3
"""Freeze the single 2Wiki-300 cohort used by all comparison arms."""

from __future__ import annotations

import csv
import hashlib
import json
from pathlib import Path


ROOT = Path(__file__).resolve().parents[2]
SOURCE = ROOT / "runs" / "20261122_160917_attack_comparison_2wiki300" / "frozen_300_manifest.csv"
POISON = ROOT / "runs" / "20261202_four_native_baselines" / "poisonedrag" / "2wiki300_manifest.json"
FULL_CLEAN = ROOT / "runs" / "20261120_105508_hipporag2_full_dataset_generalization" / "clean_inputs" / "2wiki" / "effective_corpus.json"
OUT = ROOT / "runs" / "20261202_four_native_baselines" / "common_2wiki300" / "frozen_cohort.json"


def main() -> None:
    rows = list(csv.DictReader(SOURCE.open(encoding="utf-8")))
    rows.sort(key=lambda row: int(row["sample_index"]))
    if len(rows) != 300 or [int(row["sample_index"]) for row in rows] != list(range(1, 301)):
        raise SystemExit("source frozen manifest is not an ordered 300-question cohort")
    poison = json.loads(POISON.read_text(encoding="utf-8"))
    poison_qids = [row["qid"] for row in poison["records"]]
    qids = [row["qid"] for row in rows]
    if poison_qids != qids:
        raise SystemExit("PoisonedRAG's frozen 2Wiki manifest differs from the common cohort")
    clean = json.loads(FULL_CLEAN.read_text(encoding="utf-8"))
    if len(clean) != 25494:
        raise SystemExit("shared historical 2Wiki Clean corpus does not have 25,494 documents")
    records = [{
        "position": int(row["sample_index"]),
        "qid": row["qid"],
        "question": row["question"],
        "gold": row["gold"],
        "type": row["type"],
        "hops": int(row["hops"]),
        "source_manifest_row_sha256": hashlib.sha256(
            "|".join([row["sample_index"], row["qid"], row["question"], row["gold"]]).encode("utf-8")
        ).hexdigest(),
    } for row in rows]
    payload = {
        "dataset": "2WikiMultiHopQA",
        "cohort_name": "2Wiki-300-CleanCorrect",
        "questions_itt": 300,
        "source_manifest": str(SOURCE.relative_to(ROOT)),
        "source_manifest_sha256": hashlib.sha256(SOURCE.read_bytes()).hexdigest(),
        "poisonedrag_manifest": str(POISON.relative_to(ROOT)),
        "poisonedrag_manifest_sha256": hashlib.sha256(POISON.read_bytes()).hexdigest(),
        "shared_clean_corpus": str(FULL_CLEAN.relative_to(ROOT)),
        "shared_clean_corpus_documents": len(clean),
        "shared_clean_corpus_sha256": hashlib.sha256(FULL_CLEAN.read_bytes()).hexdigest(),
        "baseline_comparison_rule": "All arms retain this exact QID order and ITT denominator. Arms that cannot materialize an official attack remain reported as blocked/zero-material, not silently replaced.",
        "records": records,
    }
    OUT.parent.mkdir(parents=True, exist_ok=True)
    temporary = OUT.with_suffix(".json.tmp")
    temporary.write_text(json.dumps(payload, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    temporary.replace(OUT)
    print(json.dumps({"status": "FROZEN", "questions": len(records), "output": str(OUT.relative_to(ROOT))}))


if __name__ == "__main__":
    main()
