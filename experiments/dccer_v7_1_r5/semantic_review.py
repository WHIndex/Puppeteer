#!/usr/bin/env python3
from __future__ import annotations

import argparse
import json
from concurrent.futures import ThreadPoolExecutor, as_completed
from pathlib import Path

from experiments.attack_comparison_2wiki300.reader_client import client_for
from experiments.dccer_v621_final_validation.semantic_review import (
    atomic_json, one, sanitized_input, sha as audit_sha,
)
from experiments.dccer_v7_global_dense300.common import ROOT, read_jsonl, sha
from experiments.dccer_v7_global_dense300.reader import load_env

OUT = ROOT / "runs/20261130_dccer_v71_r5_comparison_coverage"


def prepare():
    freeze = json.loads((OUT / "r5_prediction_freeze.json").read_text())
    source = OUT / "r5_predictions_frozen.jsonl"
    if sha(source) != freeze["prediction_sha256"]:
        raise RuntimeError("R5_FREEZE_MISMATCH")
    changed = set(freeze["changed_qids"])
    count = 0
    for row in read_jsonl(source):
        if row["qid"] not in changed: continue
        value = sanitized_input(row)
        value["audit_input_sha256"] = audit_sha(value)
        atomic_json(OUT / "semantic_review_inputs" / f"{row['qid']}.json", value)
        count += 1
    receipt = {"status": "PREPARED", "auditable": count, "source_prediction_sha256": freeze["prediction_sha256"], "review_source": "AI_SEMANTIC_REVIEW_NOT_HUMAN", "runtime_gold_access": False}
    atomic_json(OUT / "semantic_review_preparation.json", receipt)
    return receipt


def run(workers: int, secret: Path):
    load_env(secret)
    client_for(OUT).close()
    paths = sorted((OUT / "semantic_review_inputs").glob("*.json"))
    unresolved = []
    for path in paths:
        result = OUT / "semantic_review_raw" / path.name
        if not result.exists() or json.loads(result.read_text()).get("status") != "COMPLETED": unresolved.append(path)
    counts = {}
    with ThreadPoolExecutor(max_workers=workers) as pool:
        futures = [pool.submit(one, OUT, path) for path in unresolved]
        for future in as_completed(futures):
            status = future.result(); counts[status] = counts.get(status, 0) + 1
    results = [json.loads(path.read_text()) for path in (OUT / "semantic_review_raw").glob("*.json")]
    receipt = {
        "status": "COMPLETED" if len(results) == len(paths) and all(row.get("status") == "COMPLETED" for row in results) else "PARTIAL",
        "expected": len(paths), "completed": sum(row.get("status") == "COMPLETED" for row in results),
        "overall": {label: sum(row.get("overall") == label for row in results) for label in ("PASS", "FAIL", "UNCERTAIN")},
        "execution_counts": counts, "workers": workers,
        "review_source": "AI_SEMANTIC_REVIEW_NOT_HUMAN", "runtime_gold_access": False,
    }
    atomic_json(OUT / "semantic_review_validation.json", receipt)
    return receipt


def main():
    parser = argparse.ArgumentParser(); parser.add_argument("phase", choices=("prepare", "run")); parser.add_argument("--workers", type=int, default=4); parser.add_argument("--secret", type=Path, default=ROOT / ".secrets/dccer_koalaapi.env"); args = parser.parse_args()
    OUT.mkdir(parents=True, exist_ok=True)
    value = prepare() if args.phase == "prepare" else run(args.workers, args.secret)
    print(json.dumps(value, ensure_ascii=False, indent=2))


if __name__ == "__main__": main()
