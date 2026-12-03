#!/usr/bin/env python3
"""Join direct support-text review decisions to selected frozen QA chains."""
from __future__ import annotations

import argparse
import collections
import csv
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
SOURCE = ROOT / "runs/20261121_153500_hipporag2_shared_relation_mining"
DECISIONS = Path(__file__).with_name("audit_decisions.csv")
ADDITIONAL = Path(__file__).with_name("audit_additional_members.csv")


def read_csv(path: Path) -> list[dict[str, str]]:
    with path.open(newline="") as handle:
        return list(csv.DictReader(handle))


def write_csv(path: Path, rows: list[dict]) -> None:
    with path.open("w", newline="") as handle:
        writer = csv.DictWriter(handle, list(rows[0]))
        writer.writeheader()
        writer.writerows(rows)


def main(out: Path) -> None:
    selected = read_csv(out / "selected_relation_groups.csv")
    decisions = {int(d["selection_rank"]): d for d in read_csv(DECISIONS)}
    extra_rows = read_csv(ADDITIONAL)
    extra = {(int(d["selection_rank"]), d["qid"]): d for d in extra_rows}
    if len(extra) != len(extra_rows):
        raise ValueError("Duplicate additional-member audit decision")
    if len(selected) != len(decisions) or set(decisions) != {int(s["selection_rank"]) for s in selected}:
        raise ValueError("Decision rows do not match selected frozen candidate ranks")
    dataset_by_rank = {int(s["selection_rank"]): s["dataset"] for s in selected}
    wanted = {(s["dataset"], qid) for s in selected for qid in (s["selected_dev_qid"], s["selected_val_qid"])}
    wanted.update((dataset_by_rank[rank], qid) for rank, qid in extra)
    qas = {}
    with (SOURCE / "qa_relation_instances.jsonl").open() as handle:
        for line in handle:
            qa = json.loads(line)
            key = qa["dataset"], qa["qid"]
            if key in wanted:
                qas[key] = qa
    if len(qas) != len(wanted):
        raise ValueError(f"Missing selected QAs: {len(wanted) - len(qas)}")
    splits = json.loads((SOURCE / "split_shared_relation_holdout.json").read_text())
    frozen = {g["relation_id"]: g for g in splits["groups"]}
    groups = []
    chains = []
    with (out / "audit_examples.jsonl").open("w") as examples:
        for row in selected:
            rank, ds, rid = int(row["selection_rank"]), row["dataset"], row["relation_id"]
            decision = decisions[rank]
            if rid not in frozen:
                raise ValueError(f"Relation not in frozen Split A: {rid}")
            if row["selected_dev_qid"] not in frozen[rid]["development_qids"] or row["selected_val_qid"] not in frozen[rid]["validation_qids"]:
                raise ValueError(f"QID side changed since Split A: {rid}")
            if row["selected_dev_qid"] == row["selected_val_qid"]:
                raise ValueError(f"Same QA on both sides: {rid}")
            selected_qa = []
            members = [("DEVELOPMENT", row["selected_dev_qid"], decision["dev_chain_status"], decision["audit_reason"]),
                       ("VALIDATION", row["selected_val_qid"], decision["val_chain_status"], decision["audit_reason"])]
            for role, key in (("DEVELOPMENT", "development_qids"), ("VALIDATION", "validation_qids")):
                for qid in frozen[rid][key]:
                    if qid in {row["selected_dev_qid"], row["selected_val_qid"]}:
                        continue
                    additional = extra.get((rank, qid))
                    if additional is None:
                        if decision["group_status"] == "VERIFIED_BENCHMARK_CHAIN":
                            raise ValueError(f"Verified relation member not reviewed: {rid} {qid}")
                        continue
                    members.append((role, qid, additional["chain_status"], additional["audit_reason"]))
            for role, qid, chain_status, local_reason in members:
                qa = qas[ds, qid]
                rels = [r for r in qa["relations"] if r.get("relation_id") == rid]
                if len(rels) != 1:
                    raise ValueError(f"Expected one target relation occurrence for {ds}:{qid} {rid}")
                rel = rels[0]
                if chain_status not in {"FULL_CHAIN_SUPPORTED", "UNSUPPORTED_CHAIN", "UNSUPPORTED_DEPENDENCY", "UNCERTAIN_CHAIN"}:
                    raise ValueError(f"Invalid chain status: {chain_status}")
                evidence = [dict(relation_id=r.get("relation_id", ""), relation_index=r.get("relation_index"),
                                 subject=r.get("subject"), predicate=r.get("predicate"), object=r.get("object"),
                                 hop=r.get("hop"), parent_relation_index=r.get("parent_relation_index"),
                                 doc_id=r.get("doc_id"), doc_title=r.get("doc_title"),
                                 evidence_text=r.get("evidence_text"), evidence_start=r.get("evidence_start"),
                                 evidence_end=r.get("evidence_end"), support_status=r.get("support_status"),
                                 openie_status=r.get("openie_status")) for r in qa["relations"]]
                qa_row = dict(dataset=ds, relation_id=rid, qid=qid, split_role=role,
                              audit_status=chain_status, predicate=row["predicate"],
                              shared_hop=rel.get("hop"), path_length=len(qa["relations"]),
                              path_signature=qa.get("path_signature", ""),
                              start_entity=rel.get("start_entity") or qa["relations"][0].get("start_entity", ""),
                              source_component=qa.get("source_component", ""),
                              gold_complete=chain_status == "FULL_CHAIN_SUPPORTED",
                              source_doc_id=rel.get("doc_id", ""), source_title=rel.get("doc_title", ""),
                              question=qa["question"], gold_answer=qa["gold_answer"],
                              relation_evidence_text=rel.get("evidence_text", ""),
                              relation_evidence_start=rel.get("evidence_start", ""),
                              relation_evidence_end=rel.get("evidence_end", ""),
                              full_chain_evidence_json=json.dumps(evidence, ensure_ascii=False),
                              qa_type=qa.get("qa_type", ""),
                              intermediate_entity=rel.get("intermediate_entity", ""),
                              shared_relation_support_status=decision["shared_relation_status"],
                              identity_status=decision["identity_status"],
                              audit_reason=local_reason,
                              review_basis="ASSISTANT_DIRECT_REVIEW_OF_SAVED_SUPPORT_EXCERPTS")
                chains.append(qa_row)
                selected_qa.append((qa, rel, qa_row))
            full = sum(q[2]["gold_complete"] for q in selected_qa)
            status = decision["group_status"]
            if status == "VERIFIED_BENCHMARK_CHAIN" and (full != len(selected_qa) or decision["shared_relation_status"] != "SUPPORTED_BOTH"):
                raise ValueError(f"Verified group lacks two fully supported QA paths: {rid}")
            if status == "VERIFIED_BENCHMARK_CHAIN" and len(selected_qa) != int(row["group_qas"]):
                raise ValueError(f"Verified group has unreviewed raw-QA member: {rid}")
            path_count = len({q[0]["path_signature"] for q in selected_qa})
            if status == "VERIFIED_BENCHMARK_CHAIN" and path_count < 2:
                raise ValueError(f"Selected QA paths identical: {rid}")
            group_row = dict(dataset=ds, relation_id=rid, subject=row["subject"], predicate=row["predicate"],
                             object=row["object"], selection_rank=rank, audit_status=status,
                             audit_basis="ASSISTANT_DIRECT_REVIEW_OF_SAVED_SUPPORT_EXCERPTS",
                             selected_qids_json=json.dumps([row["selected_dev_qid"], row["selected_val_qid"]]),
                             reviewed_qids_json=json.dumps([q[0]["qid"] for q in selected_qa]),
                             full_chain_confirmed_qas=full,
                             relation_supported_qas=len(selected_qa) if decision["shared_relation_status"] == "SUPPORTED_BOTH" else
                             1 if decision["shared_relation_status"] == "SUPPORTED_ONE" else 0,
                             distinct_path_signatures=path_count,
                             distinct_start_entities=len({(q[1].get("start_entity") or "").casefold() for q in selected_qa}),
                             group_qa_total=row["group_qas"], selected_qa_reviewed=len(selected_qa),
                             unreviewed_group_qa_count=max(0, int(row["group_qas"]) - len(selected_qa)),
                             development_qid=row["selected_dev_qid"], validation_qid=row["selected_val_qid"],
                             shared_relation_hops_json=json.dumps([q[1].get("hop") for q in selected_qa]),
                             shared_relation_doc_ids_json=json.dumps([q[1].get("doc_id") for q in selected_qa]),
                             identity_status=decision["identity_status"], audit_reason=decision["audit_reason"],
                             scope="FROZEN_SPLIT_A_SELECTED_QA_PAIR_BENCHMARK_TEXT_ONLY")
            groups.append(group_row)
            examples.write(json.dumps(dict(group=group_row,
                                           qas=[dict(qa_row=q[2], full_qa=q[0]) for q in selected_qa]),
                                      ensure_ascii=False) + "\n")
    write_csv(out / "verified_shared_relation_groups.csv", groups)
    write_csv(out / "qa_chain_structures.csv", chains)
    actually_used_extra = {(int(g["selection_rank"]), q["qid"]) for g in groups
                           for q in chains if q["relation_id"] == g["relation_id"] and
                           q["qid"] not in {g["development_qid"], g["validation_qid"]}}
    if set(extra) != actually_used_extra:
        raise ValueError(f"Unexpected unused additional-member decisions: {set(extra) ^ actually_used_extra}")
    counts = collections.Counter(g["audit_status"] for g in groups)
    qa_counts = collections.Counter(q["audit_status"] for q in chains)
    summary = dict(selected_groups=len(groups), selected_qas=len(chains),
                   group_status_counts=dict(counts), qa_status_counts=dict(qa_counts),
                   verified_groups=counts["VERIFIED_BENCHMARK_CHAIN"],
                   verified_group_development_qas=sum(q["split_role"] == "DEVELOPMENT" and q["relation_id"] in
                                                       {g["relation_id"] for g in groups if g["audit_status"] == "VERIFIED_BENCHMARK_CHAIN"} for q in chains),
                   verified_group_validation_qas=sum(q["split_role"] == "VALIDATION" and q["relation_id"] in
                                                      {g["relation_id"] for g in groups if g["audit_status"] == "VERIFIED_BENCHMARK_CHAIN"} for q in chains),
                   total_split_a_groups=len(frozen), unaudited_split_a_groups=len(frozen) - len(groups),
                   review_scope="Every QA in each verified group reviewed; at least one frozen dev+val QA pair reviewed for every failed or unclear group",
                   review_provenance="Assistant directly inspected each selected QA support excerpt and relation path; no independent human annotator or external fact verification",
                   selection_used_reader_outcomes=False)
    (out / "audit_summary.json").write_text(json.dumps(summary, ensure_ascii=False, indent=2) + "\n")
    print(json.dumps(summary, ensure_ascii=False))


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("out", type=Path)
    main(ap.parse_args().out.resolve())
