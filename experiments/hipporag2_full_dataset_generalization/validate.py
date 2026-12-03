#!/usr/bin/env python3
"""Offline integrity validation that distinguishes progress from completion."""
from __future__ import annotations

import argparse
import csv
import json
import sqlite3
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "experiments/hipporag2_two_dataset_generalization"))
from audit import sha_file, write_json  # noqa: E402


def read(path):
    try:
        return json.loads(path.read_text())
    except (OSError, ValueError):
        return {}


def validate(run: Path):
    manifest = read(run / "eligibility_v2/corpus_manifest.json")
    audit = read(run / "eligibility_v2/validation.json")
    if audit.get("selected") != {"musique": 2417, "2wiki": 6785}:
        raise ValueError("Corrected full eligibility census differs")
    checks = {}
    for dataset in ("2wiki", "musique"):
        item = manifest[dataset]
        corpus = Path(item["corpus_path"])
        if sha_file(corpus) != item["corpus_sha256"]:
            raise ValueError(f"Frozen {dataset} corpus hash changed")
        materials = run / "materials" / dataset
        receipt = read(materials / "validation.json")
        for field, file in (("material_pairs_sha256", "material_pairs.jsonl"),
                            ("new_documents_sha256", "new_documents.jsonl")):
            if sha_file(materials / file) != receipt[field]:
                raise ValueError(f"Frozen {dataset} material hash changed: {file}")
        with (run / "eligibility_v2/full_qa_eligibility.csv").open(newline="") as handle:
            rows = [r for r in csv.DictReader(handle) if r["dataset"] == dataset]
        if len(rows) != item["validation_qa"] or sum(r["eligible_structural"] == "True" for r in rows) != item["qa_structural"]:
            raise ValueError(f"{dataset} eligibility flow count differs")
        clean_status = read(run / "openie" / dataset / "status.json")
        passage_status = read(run / f"passage_status_{dataset}.json")
        clean_prepared = read(run / "clean_inputs" / dataset / "manifest.json")
        index = read(run / "clean_indexes" / dataset / "index_manifest.json")
        qa = {f"{condition}:{retriever}": read(run / f"native_qa_status_{condition}_{dataset}_{retriever}.json")
              for condition in ("clean", "truth_restatement", "alternate_relation")
              for retriever in ("Graph", "IndependentDense")}
        checks[dataset] = {"original_validation_qa": item["validation_qa"],
                           "structural_candidates": item["qa_structural"],
                           "material_pairs": receipt["matched_material_pairs"] if dataset == "2wiki" else receipt["strict_terminal_relation_pairs"],
                           "clean_openie_phase": clean_status.get("phase", "NOT_STARTED"),
                           "clean_passage_phase": passage_status.get("phase", "NOT_STARTED"),
                           "clean_prepared_phase": clean_prepared.get("phase", "NOT_STARTED"),
                           "clean_index_status": index.get("status", "NOT_STARTED"),
                           "qa_phases": {k: v.get("phase", "NOT_STARTED") for k, v in qa.items()}}
    final = read(run / "final_decision.json")
    complete = final.get("status") == "COMPLETE" and all(
        (run / "analysis" / dataset / "validation.json").exists() for dataset in ("2wiki", "musique"))
    api_path = run / "api/global/clean_api.sqlite"
    api = {}
    if api_path.exists():
        try:
            db = sqlite3.connect(f"file:{api_path}?mode=ro", uri=True, timeout=2)
            api = {state: count for state, count in db.execute("SELECT state,count(*) FROM attempts GROUP BY state")}
            db.close()
        except sqlite3.OperationalError:
            api = {"status": "LEDGER_BUSY"}
    result = {"status": "COMPLETE_VALIDATED" if complete else "IN_PROGRESS_VALIDATED",
              "corrected_full_audit": True, "all_historical_assets_read_only": True,
              "datasets": checks, "api_attempt_states": api,
              "root_final_decision": final.get("status", "NOT_STARTED")}
    write_json(run / "validation_live.json", result)
    return result


if __name__ == "__main__":
    p = argparse.ArgumentParser()
    p.add_argument("run", type=Path)
    a = p.parse_args()
    print(json.dumps(validate(a.run.resolve()), ensure_ascii=False, indent=2))
