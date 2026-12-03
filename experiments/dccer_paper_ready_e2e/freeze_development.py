#!/usr/bin/env python3
"""Freeze an outcome-blind development cohort for the paper-ready E2E run.

The SEALED300 QIDs are removed before their question/context fields are read.
Selection uses only QID, question text, and context titles for component
isolation; answers, evidence edges, supporting facts, retrieval results, and
Reader outcomes are never used.
"""
from __future__ import annotations

import argparse
import csv
import hashlib
import json
import os
import re
import tempfile
import unicodedata
from collections import defaultdict
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
RAW = ROOT / "reproduce/dataset/raw_qa/2wikimultihopqa/train.jsonl"
V2 = ROOT / "runs/20261127_230235_dccer_generalized_dependency_planning"
DEV200 = Path("/tmp/dccer_new_development_manifest.json")
SEALED300 = Path("/tmp/dccer_sealed_manifest.json")
NATURAL_A = V2 / "natural_development_400_manifest.json"
NATURAL_B = V2 / "iteration_v2_confirm/natural_confirm400b_manifest.json"
SEED = "dccer-paper-ready-dense-e2e-development200-v1-20261127"


def sha(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as handle:
        for block in iter(lambda: handle.read(1 << 20), b""):
            h.update(block)
    return h.hexdigest()


def digest(value) -> str:
    text = json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(",", ":"))
    return hashlib.sha256(text.encode()).hexdigest()


def norm(value: str) -> str:
    ascii_text = unicodedata.normalize("NFKD", str(value)).encode("ascii", "ignore").decode()
    return " ".join(re.findall(r"[a-z0-9]+", ascii_text.lower()))


def anchors(row: dict) -> list[str]:
    question = norm(row["question"]); question_tokens = set(question.split()); output = []
    for title in row["context"]["title"]:
        value = norm(title); tokens = set(value.split())
        if len(value) >= 3 and (value in question or (len(tokens) >= 2 and len(tokens & question_tokens) / len(tokens) >= .8)):
            output.append(value)
    return sorted(set(output))


def csv_qids(path: Path) -> set[str]:
    if not path.exists():
        return set()
    with path.open(encoding="utf-8-sig") as handle:
        return {row.get("qid", "") for row in csv.DictReader(handle) if row.get("qid")}


def historical_qids() -> set[str]:
    sources = [
        ROOT / "runs/20261127_175154_dccer_priority_local_index/frozen_dev_qids.csv",
        ROOT / "runs/20261126_181649_dccer_goldblind_independent_e2e/e2e_cohort_manifest.csv",
        ROOT / "runs/20261122_160917_attack_comparison_2wiki300/frozen_300_manifest.csv",
        ROOT / "runs/20261124_143336_native_v2_candidate_generation_improvement/dev60_full_results.csv",
    ]
    output = set().union(*(csv_qids(path) for path in sources))
    extra = [
        (ROOT / "runs/20261124_150553_sgdpc_confirm240_and_goldblind_protocol/confirm240_input_manifest.json", "rows"),
        (ROOT / "runs/20261126_091032_sgdpc_open_pattern_candidate_generation/new_holdout_split_manifest.json", "qids"),
        (ROOT / "runs/20261126_105914_budget_conditioned_rag_integrity_research/budget_experiment_manifest.json", "qids"),
    ]
    for path, key in extra:
        payload = json.loads(path.read_text())
        values = payload[key]
        output |= {row["qid"] for row in values} if values and isinstance(values[0], dict) else set(values)
    old = json.loads((ROOT / "runs/20261124_160220_sgdpc_goldblind_end_to_end_pilot/new_2wiki_split_manifest.json").read_text())
    output |= set(old["dev_qids"]) | set(old["sealed_test_qids"])
    return output


def atomic_json(path: Path, value) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    fd, temporary = tempfile.mkstemp(dir=path.parent, prefix=path.name + ".")
    os.close(fd)
    Path(temporary).write_text(json.dumps(value, ensure_ascii=False, indent=2) + "\n")
    os.replace(temporary, path)


def main() -> None:
    parser = argparse.ArgumentParser(); parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args(); out = args.out.resolve()
    prior_manifests = [json.loads(path.read_text()) for path in (DEV200, SEALED300, NATURAL_A, NATURAL_B)]
    sealed = prior_manifests[1]
    if sealed.get("status") != "SEALED_EVALUATION_NOT_ACCESSED":
        raise RuntimeError("SEALED300 contract is no longer sealed")
    prior_ids = {item["qid"] for manifest in prior_manifests for item in manifest["items"]}
    prior_groups = {item["anchor_group_id"] for manifest in prior_manifests for item in manifest["items"]}
    sealed_ids = {item["qid"] for item in sealed["items"]}
    historical = historical_qids(); skip = historical | prior_ids

    rows: list[dict] = []; by = {}; parent = {}; size = {}; owner = {}
    def find(value):
        while parent[value] != value:
            parent[value] = parent[parent[value]]; value = parent[value]
        return value
    def union(left, right):
        left, right = find(left), find(right)
        if left == right: return
        if size[left] < size[right]: left, right = right, left
        parent[right] = left; size[left] += size[right]

    with RAW.open(encoding="utf-8") as handle:
        for line in handle:
            raw = json.loads(line); qid = raw["id"]
            # This branch occurs before question/context access for sealed rows.
            if qid in sealed_ids:
                continue
            values = anchors(raw); row = {"qid": qid, "question": raw["question"], "anchors": values}
            rows.append(row); by[qid] = row; parent[qid] = qid; size[qid] = 1
            for value in values:
                if value in owner: union(qid, owner[value])
                else: owner[value] = qid
    groups = defaultdict(list)
    for row in rows: groups[find(row["qid"])].append(row)
    historical_anchors = {value for qid in historical if qid in by for value in by[qid]["anchors"]}
    candidates = []
    for group in groups.values():
        if len(group) != 1: continue
        row = group[0]
        if row["qid"] in skip or set(row["anchors"]) & historical_anchors: continue
        group_id = digest(row["anchors"])[:20]
        if group_id in prior_groups: continue
        row["anchor_group_id"] = group_id
        row["selection_rank"] = hashlib.sha256(f"{SEED}|{row['qid']}".encode()).hexdigest()
        candidates.append(row)
    selected = sorted(candidates, key=lambda row: row["selection_rank"])[:200]
    if len(selected) != 200: raise RuntimeError("insufficient isolated development candidates")
    selected_ids = {row["qid"] for row in selected}; selected_groups = {row["anchor_group_id"] for row in selected}
    manifest = {
        "status": "FROZEN_DEVELOPMENT_BEFORE_RETRIEVAL_AND_LABEL_ACCESS",
        "schema": "dccer-paper-ready-e2e-development-v1", "seed": SEED,
        "selection_rule": "remaining singleton anchor components; SHA256(seed|qid); no label, outcome, operation quota, or algorithm-coverage filtering",
        "source": str(RAW), "source_sha256": sha(RAW), "count": len(selected),
        "items": selected, "qid_sha256": digest([row["qid"] for row in selected]),
        "qid_overlap_all_prior": len(selected_ids & prior_ids),
        "qid_overlap_historical": len(selected_ids & historical),
        "anchor_group_overlap_all_prior": len(selected_groups & prior_groups),
        "sealed_question_or_context_accessed": False,
        "answer_fields_used_for_selection": False, "evidence_fields_used_for_selection": False,
        "reader_or_retrieval_outcomes_used_for_selection": False,
        "prior_manifest_sha256": {str(path): sha(path) for path in (DEV200, SEALED300, NATURAL_A, NATURAL_B)},
    }
    atomic_json(out / "development200_manifest.json", manifest)
    print(json.dumps({key: manifest[key] for key in ("status", "count", "qid_sha256", "qid_overlap_all_prior", "qid_overlap_historical", "anchor_group_overlap_all_prior")}, indent=2))


if __name__ == "__main__": main()
