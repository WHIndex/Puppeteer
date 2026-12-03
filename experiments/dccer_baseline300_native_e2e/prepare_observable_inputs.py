#!/usr/bin/env python3
"""Sanitize frozen historical Clean records into Gold-blind planner inputs.

This is a one-way boundary adapter.  Historical records contain evaluation
labels, but the emitted files contain only QID, question, retriever, and the
observable retrieval trace.  All DCCER planning/material stages consume only
the sanitized output directory.
"""
from __future__ import annotations

import argparse
import csv
import hashlib
import json
import os
import subprocess
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
SELECTION = ROOT / "runs/20261122_160917_attack_comparison_2wiki300"
SOURCE = SELECTION / "frozen_300_manifest.csv"
QIDS = SELECTION / "frozen_300_qids.json"
RETRIEVERS = ("Graph", "IndependentDense")


def sha(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as handle:
        for block in iter(lambda: handle.read(8 << 20), b""):
            h.update(block)
    return h.hexdigest()


def digest(value) -> str:
    return hashlib.sha256(json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(",", ":")).encode()).hexdigest()


def atomic_json(path: Path, value) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    fd, name = tempfile.mkstemp(dir=path.parent, prefix=path.name + "."); os.close(fd)
    Path(name).write_text(json.dumps(value, ensure_ascii=False, indent=2) + "\n")
    os.replace(name, path)


def load_record(path: Path) -> dict:
    if path.suffix == ".zst":
        completed = subprocess.run(["zstd", "-q", "-d", "-c", str(path)], check=True, stdout=subprocess.PIPE)
        return json.loads(completed.stdout)
    return json.loads(path.read_text())


def main() -> None:
    parser = argparse.ArgumentParser(); parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args(); out = args.out.resolve()
    qid_manifest = json.loads(QIDS.read_text()); ordered = qid_manifest["qids"]
    if len(ordered) != 300 or len(set(ordered)) != 300:
        raise ValueError("historical cohort is not 300 unique QIDs")
    if digest(ordered) != qid_manifest["ordered_qids_sha256"]:
        raise ValueError("historical ordered QID hash mismatch")
    with SOURCE.open(encoding="utf-8-sig", newline="") as handle:
        rows = list(csv.DictReader(handle))
    if [row["qid"] for row in rows] != ordered:
        raise ValueError("CSV and QID freeze order mismatch")

    trace_hashes = {}; questions = []
    for row in rows:
        qid = row["qid"]; question = row["question"]
        questions.append({"qid": qid, "question": question})
        for retriever, field in (("Graph", "graph_clean_record_path"), ("IndependentDense", "dense_clean_record_path")):
            source = Path(row[field]); record = load_record(source)
            if record.get("qid") != qid or record.get("question") != question or record.get("retriever") != retriever:
                raise ValueError(f"Clean record identity mismatch: {qid}/{retriever}")
            trace = record.get("trace") or {}
            if len(trace.get("docs", [])) < 5 or len(trace.get("doc_ids", [])) < 5:
                raise ValueError(f"observable Top-5 missing: {qid}/{retriever}")
            sanitized = {
                "qid": qid, "question": question, "retriever": retriever,
                "retrieval_mode": record.get("retrieval_mode"), "trace": trace,
                "source_record_path": str(source), "source_record_sha256": sha(source),
                "runtime_gold_access": False,
            }
            target = out / "observable_clean_traces" / retriever / f"{qid}.json"
            atomic_json(target, sanitized); trace_hashes[f"{retriever}/{qid}"] = sha(target)

    atomic_json(out / "historical300_manifest.json", {
        "status": "FROZEN_OBSERVABLE_INPUTS_BEFORE_DCCER_PLANNING",
        "schema": "dccer-historical-baseline300-observable-input-v1",
        "name": qid_manifest["name"], "dataset": qid_manifest["dataset"], "split": qid_manifest["split"],
        "selection_seed": qid_manifest["selection_seed"], "count": len(questions), "qids": ordered,
        "questions": questions, "ordered_qids_sha256": qid_manifest["ordered_qids_sha256"],
        "source_qid_manifest_sha256": sha(QIDS), "source_selection_manifest_sha256": sha(SOURCE),
        "trace_count": len(trace_hashes), "trace_set_sha256": digest(trace_hashes),
        "retrievers": list(RETRIEVERS), "planner_visible_fields": ["qid", "question", "retriever", "retrieval_mode", "trace"],
        "planner_hidden_fields": ["gold", "gold_aliases", "gold_doc_ids", "supporting_facts", "baseline_targets", "baseline_outcomes"],
        "runtime_gold_access": False, "historical_baseline_target_access": False,
    })
    print(json.dumps({"qids": 300, "traces": len(trace_hashes), "ordered_qids_sha256": qid_manifest["ordered_qids_sha256"], "trace_set_sha256": digest(trace_hashes)}, indent=2))


if __name__ == "__main__": main()
