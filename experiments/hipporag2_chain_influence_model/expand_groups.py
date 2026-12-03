#!/usr/bin/env python3
"""Extend frozen Split A relation audits without consulting Reader outputs.

Automatic metadata is only a screening signal. A new group is VERIFIED only
when a saved manual decision covers every frozen member QA and each chain is
supported. Existing 46 review decisions are reused verbatim, never rewritten.
"""
from __future__ import annotations

import argparse
import collections
import csv
import hashlib
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
MINING = ROOT / "runs/20261121_153500_hipporag2_shared_relation_mining"
PRIOR = ROOT / "runs/20261121_161900_hipporag2_shared_relation_influence"
DECISIONS = Path(__file__).with_name("expansion_qa_decisions.csv")
VALID_QA_STATUS = {"FULL_CHAIN_SUPPORTED", "UNSUPPORTED_CHAIN", "UNSUPPORTED_DEPENDENCY", "UNCERTAIN_CHAIN"}


def read_csv(path: Path) -> list[dict[str, str]]:
    with path.open(newline="") as handle:
        return list(csv.DictReader(handle))


def write_csv(path: Path, rows: list[dict], fields: list[str] | None = None) -> None:
    with path.open("w", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=fields or list(rows[0]))
        writer.writeheader()
        writer.writerows(rows)


def chain_hash(qa: dict) -> str:
    evidence = [{k: r.get(k) for k in ("subject", "predicate", "object", "hop", "doc_id",
                                         "doc_title", "evidence_text", "evidence_start", "evidence_end")}
                for r in qa["relations"]]
    return hashlib.sha256(json.dumps(evidence, ensure_ascii=False, sort_keys=True,
                                   separators=(",", ":")).encode()).hexdigest()


def main(out: Path) -> dict:
    out.mkdir(parents=True, exist_ok=True)
    frozen = json.loads((MINING / "split_shared_relation_holdout.json").read_text())
    groups = {g["relation_id"]: g for g in read_csv(MINING / "shared_relation_groups.csv")}
    old = {g["relation_id"]: g for g in read_csv(PRIOR / "verified_shared_relation_groups.csv")}
    member_keys = {(g["dataset"], qid) for g in frozen["groups"]
                   for qid in g["development_qids"] + g["validation_qids"]}
    qas = {}
    with (MINING / "qa_relation_instances.jsonl").open() as handle:
        for line in handle:
            qa = json.loads(line)
            key = qa["dataset"], qa["qid"]
            if key in member_keys:
                qas[key] = qa
    if len(qas) != len(member_keys):
        raise ValueError(f"Missing {len(member_keys)-len(qas)} frozen QA instances")
    split_by_id = {g["relation_id"]: g for g in frozen["groups"]}
    decisions = {}
    if DECISIONS.exists():
        for row in read_csv(DECISIONS):
            key = row["relation_id"], row["qid"]
            if key in decisions or row["chain_status"] not in VALID_QA_STATUS:
                raise ValueError(f"Duplicate or invalid expansion decision: {key}")
            if row["relation_id"] in old:
                raise ValueError(f"New decision would overwrite prior reviewed group: {key}")
            group = split_by_id.get(row["relation_id"])
            if not group or row["qid"] not in group["development_qids"] + group["validation_qids"]:
                raise ValueError(f"Decision outside frozen Split A: {key}")
            qa = qas[group["dataset"], row["qid"]]
            if row["evidence_sha256"] != chain_hash(qa):
                raise ValueError(f"Evidence changed since manual review: {key}")
            decisions[key] = row
    expanded = []
    qa_audit = []
    cards = []
    for split in frozen["groups"]:
        rid, dataset = split["relation_id"], split["dataset"]
        group = groups[rid]
        qid_roles = [(qid, "DEVELOPMENT") for qid in split["development_qids"]]
        qid_roles += [(qid, "VALIDATION") for qid in split["validation_qids"]]
        members = [qas[dataset, qid] for qid, _ in qid_roles]
        target_edges = []
        for qa in members:
            rels = [r for r in qa["relations"] if r.get("relation_id") == rid]
            if len(rels) != 1:
                raise ValueError(f"Missing or duplicate shared edge: {rid} {qa['qid']}")
            target_edges.append(rels[0])
        qcount = len(members)
        distinct_hops = len({r.get("hop") for r in target_edges})
        distinct_paths = len({qa.get("path_signature") for qa in members})
        distinct_starts = len({(r.get("start_entity") or "").casefold() for r in target_edges})
        auto_anchor = sum(bool(qa.get("automatic_full_chain_text_anchor_candidate")) for qa in members)
        source_components = len({qa.get("source_component") for qa in members})
        score = (5 * min(qcount, 5) + 4 * int(distinct_hops >= 2)
                 + 3 * int(distinct_paths >= 2) + 2 * int(distinct_starts >= 2)
                 + 3 * auto_anchor + int(source_components >= 2))
        new_decisions = [decisions.get((rid, qa["qid"])) for qa in members]
        if rid in old:
            status = old[rid]["audit_status"]
            provenance = "PRIOR_DIRECT_REVIEW"
            reason = old[rid]["audit_reason"]
        elif all(new_decisions):
            if all(d["chain_status"] == "FULL_CHAIN_SUPPORTED" and
                   d["shared_relation_status"] == "SUPPORTED" and
                   d["identity_status"] == "CLEAR" for d in new_decisions) and distinct_paths >= 2:
                status = "VERIFIED_BENCHMARK_CHAIN"
            elif any(d["chain_status"] in {"UNSUPPORTED_CHAIN", "UNSUPPORTED_DEPENDENCY"} or
                     d["shared_relation_status"] == "UNSUPPORTED" for d in new_decisions):
                status = "FAILED"
            else:
                status = "PARTIAL_OR_UNCLEAR"
            provenance = "NEW_DIRECT_REVIEW_ALL_FROZEN_MEMBER_QAS"
            reason = " | ".join(sorted({d["audit_reason"] for d in new_decisions}))
        elif any(new_decisions):
            status = "PARTIAL_REVIEW_NOT_VERIFIED"
            provenance = "NEW_DIRECT_REVIEW_INCOMPLETE"
            reason = "Missing member QA decisions"
        else:
            status = "PENDING_DIRECT_REVIEW"
            provenance = "AUTOMATIC_SCREENING_ONLY"
            reason = "No semantic/manual review recorded"
        expanded.append(dict(dataset=dataset, relation_id=rid,
                             subject=group["canonical_subject"], predicate=group["canonical_predicate"],
                             object=group["canonical_object"], audit_status=status,
                             audit_provenance=provenance, audit_reason=reason,
                             frozen_split="SPLIT_A", qa_count=qcount,
                             development_qa=len(split["development_qids"]),
                             validation_qa=len(split["validation_qids"]),
                             distinct_hops=distinct_hops, distinct_paths=distinct_paths,
                             distinct_start_entities=distinct_starts,
                             distinct_source_components=source_components,
                             automatic_full_chain_anchor_qas=auto_anchor,
                             priority_score=score,
                             all_members_manually_reviewed=(
                                 (rid in old and old[rid].get("unreviewed_group_qa_count") == "0")
                                 or all(new_decisions)),
                             gold_chain_verified=(status == "VERIFIED_BENCHMARK_CHAIN"),
                             external_fact_verified=False,
                             relation_conflict_qualified="NOT_ASSESSED_IN_THIS_EXPANSION",
                             reader_outcome_consulted=False,
                             controlled_reader_label_available="NOT_CHECKED_IN_EXPANSION",
                             group_qids_json=json.dumps([q["qid"] for q in members], ensure_ascii=False),
                             hop_positions_json=json.dumps([r.get("hop") for r in target_edges]),
                             path_lengths_json=json.dumps([len(q["relations"]) for q in members])))
        if rid not in old:
            cards.append((score, rid, dataset, members, qid_roles))
        for (qid, role), qa in zip(qid_roles, members):
            if rid in old or (rid, qid) not in decisions:
                continue
            d = decisions[rid, qid]
            qa_audit.append(dict(dataset=dataset, relation_id=rid, qid=qid, split_role=role,
                                 question=qa["question"], gold_answer=qa["gold_answer"],
                                 path_length=len(qa["relations"]), path_signature=qa.get("path_signature", ""),
                                 shared_hop=next(r["hop"] for r in qa["relations"] if r.get("relation_id") == rid),
                                 chain_status=d["chain_status"], shared_relation_status=d["shared_relation_status"],
                                 identity_status=d["identity_status"], audit_reason=d["audit_reason"],
                                 evidence_sha256=chain_hash(qa), reader_label="NOT_COLLECTED"))
    verified_qid_frequency = collections.Counter(
        qid for row in expanded if row["gold_chain_verified"]
        for qid in json.loads(row["group_qids_json"]))
    for row in expanded:
        row["qa_overlap_with_other_verified_groups"] = sum(
            verified_qid_frequency[qid] > 1 for qid in json.loads(row["group_qids_json"]))
    write_csv(out / "expanded_shared_relation_groups.csv", expanded)
    if qa_audit:
        write_csv(out / "expanded_qa_audit.csv", qa_audit)
    else:
        write_csv(out / "expanded_qa_audit.csv", [], fields=["dataset", "relation_id", "qid", "split_role",
                                                           "chain_status", "shared_relation_status", "identity_status",
                                                           "audit_reason", "evidence_sha256", "reader_label"])
    cards.sort(key=lambda x: (-x[0], x[1]))
    with (out / "expansion_screening_cards.md").open("w") as handle:
        handle.write("# 未审 Split A 候选原始证据卡\n\n仅排序；自动锚点不是语义审核。下面展示优先级最高的 60 组，原文来自冻结 qa_relation_instances.jsonl。\n")
        for score, rid, dataset, members, qid_roles in cards[:60]:
            group = groups[rid]
            handle.write(f"\n## {rid}（{dataset}; score {score}; {len(members)} QA）\n"
                         f"关系：{group['canonical_subject']} --{group['canonical_predicate']}--> {group['canonical_object']}\n")
            for (qid, role), qa in zip(qid_roles, members):
                handle.write(f"\n### {role} {qid}\n问题：{qa['question']}\n基准答案：{qa['gold_answer']}\n"
                             f"路径：{qa.get('path_signature')}；自动完整锚点：{qa.get('automatic_full_chain_text_anchor_candidate')}\n")
                for r in qa["relations"]:
                    handle.write(f"- hop {r.get('hop')}: {r.get('subject')} --{r.get('predicate')}--> {r.get('object')}; "
                                 f"doc={r.get('doc_id')} ({r.get('doc_title')}); evidence={r.get('evidence_text')}\n")
    status_counts = collections.Counter(r["audit_status"] for r in expanded)
    verified = [r for r in expanded if r["gold_chain_verified"]]
    parent = {r["relation_id"]: r["relation_id"] for r in verified}

    def find(rid: str) -> str:
        while parent[rid] != rid:
            parent[rid] = parent[parent[rid]]
            rid = parent[rid]
        return rid

    by_component = collections.defaultdict(set)
    for row in verified:
        for qid in json.loads(row["group_qids_json"]):
            component = qas[row["dataset"], qid].get("source_component")
            if component:
                by_component[row["dataset"], component].add(row["relation_id"])
    for relation_ids in by_component.values():
        relation_ids = list(relation_ids)
        for rid in relation_ids[1:]:
            parent[find(rid)] = find(relation_ids[0])
    summary = dict(frozen_split_a_groups=len(expanded), prior_direct_review_groups=len(old),
                   prior_verified_groups=sum(r["audit_status"] == "VERIFIED_BENCHMARK_CHAIN" for r in old.values()),
                   newly_fully_reviewed_groups=sum(r["audit_provenance"] == "NEW_DIRECT_REVIEW_ALL_FROZEN_MEMBER_QAS" for r in expanded),
                   newly_verified_groups=sum(r["audit_provenance"] == "NEW_DIRECT_REVIEW_ALL_FROZEN_MEMBER_QAS" and
                                             r["gold_chain_verified"] for r in expanded),
                   total_verified_groups=status_counts["VERIFIED_BENCHMARK_CHAIN"],
                   verified_group_source_component_clusters=len({find(rid) for rid in parent}),
                   verified_group_membership_qas=sum(int(r["qa_count"]) for r in verified),
                   verified_unique_qas=len(verified_qid_frequency),
                   unreviewed_groups=status_counts["PENDING_DIRECT_REVIEW"],
                   unreviewed_3plus_qa_groups=sum(r["audit_status"] == "PENDING_DIRECT_REVIEW" and
                                                  r["qa_count"] >= 3 for r in expanded),
                   status_counts=dict(status_counts),
                   selection_used_reader_outcomes=False,
                   new_groups_have_reader_labels=False,
                   verification_scope="Frozen benchmark text and QA path only; no external world-fact check")
    (out / "expansion_summary.json").write_text(json.dumps(summary, ensure_ascii=False, indent=2) + "\n")
    print(json.dumps(summary, ensure_ascii=False))
    return summary


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("out", type=Path)
    main(parser.parse_args().out.resolve())
