#!/usr/bin/env python3
"""Bind explicit human group reviews to each frozen QA and evidence hash.

This script does not decide whether a chain is supported. That judgment is
recorded in expansion_review_decisions.json after inspecting each member QA.
"""
from __future__ import annotations

import json
from pathlib import Path

from expand_groups import DECISIONS, MINING, PRIOR, chain_hash, read_csv, write_csv


def main() -> None:
    review_path = Path(__file__).with_name("expansion_review_decisions.json")
    reviews = json.loads(review_path.read_text())
    frozen = json.loads((MINING / "split_shared_relation_holdout.json").read_text())
    groups = {g["relation_id"]: g for g in frozen["groups"]}
    prior = {g["relation_id"] for g in read_csv(PRIOR / "verified_shared_relation_groups.csv")}
    decisions = reviews["verified_groups"]
    if not decisions or set(decisions) - set(groups) or set(decisions) & prior:
        raise ValueError("Reviewed groups must be new frozen Split A groups")
    member_keys = {(groups[rid]["dataset"], qid) for rid in decisions
                   for qid in groups[rid]["development_qids"] + groups[rid]["validation_qids"]}
    qas = {}
    with (MINING / "qa_relation_instances.jsonl").open() as handle:
        for line in handle:
            qa = json.loads(line)
            key = qa["dataset"], qa["qid"]
            if key in member_keys:
                qas[key] = qa
    if set(qas) != member_keys:
        raise ValueError("A reviewed member QA is missing from frozen QA evidence")
    rows = []
    for rid, reason in decisions.items():
        group = groups[rid]
        members = [qas[group["dataset"], qid] for qid in
                   group["development_qids"] + group["validation_qids"]]
        if len({qa.get("path_signature") for qa in members}) < 2:
            raise ValueError(f"Group has no path variation: {rid}")
        if not reason.strip():
            raise ValueError(f"Missing group review rationale: {rid}")
        for qa in members:
            if sum(r.get("relation_id") == rid for r in qa["relations"]) != 1:
                raise ValueError(f"Shared relation is missing or duplicated: {rid} {qa['qid']}")
            rows.append(dict(relation_id=rid, qid=qa["qid"],
                             chain_status="FULL_CHAIN_SUPPORTED",
                             shared_relation_status="SUPPORTED", identity_status="CLEAR",
                             audit_reason=reason, evidence_sha256=chain_hash(qa)))
    write_csv(DECISIONS, rows)
    print(json.dumps(dict(reviewed_groups=len(decisions), reviewed_qas=len(rows),
                          decision_file=str(DECISIONS)), ensure_ascii=False))


if __name__ == "__main__":
    main()
