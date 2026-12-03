#!/usr/bin/env python3
"""Select a balanced frozen Split A review cohort without Reader outcomes."""
from __future__ import annotations

import argparse
import collections
import csv
import hashlib
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
SOURCE = ROOT / "runs/20261121_153500_hipporag2_shared_relation_mining"
MANDATORY = {"R_00f0144a81587a1a733a", "R_d854558260311d3a0c14"}
PREDICATE_RESERVE = {"R_e0b0ca07bbf37799a194", "R_803da46f3243000dff5e"}
QUOTAS = {"father": 10, "mother": 5, "spouse": 7, "director": 7, "other_2wiki": 4, "musique": 5}


def sha(value: str) -> int:
    return int(hashlib.sha256(("shared_relation_audit_v1:" + value).encode()).hexdigest()[:16], 16)


def read_csv(path: Path) -> list[dict[str, str]]:
    with path.open(newline="") as handle:
        return list(csv.DictReader(handle))


def write_csv(path: Path, rows: list[dict]) -> None:
    with path.open("w", newline="") as handle:
        writer = csv.DictWriter(handle, rows[0].keys())
        writer.writeheader()
        writer.writerows(rows)


def main(out: Path) -> None:
    out.mkdir(parents=True, exist_ok=True)
    split = json.loads((SOURCE / "split_shared_relation_holdout.json").read_text())
    groups = {g["relation_id"]: g for g in read_csv(SOURCE / "shared_relation_groups.csv")}
    qas = {}
    with (SOURCE / "qa_relation_instances.jsonl").open() as handle:
        for line in handle:
            qa = json.loads(line)
            qas[(qa["dataset"], qa["qid"])] = qa
    candidates = []
    for group in split["groups"]:
        rid, ds = group["relation_id"], group["dataset"]
        g = groups[rid]
        pairs = []
        for dq in group["development_qids"]:
            dqa = qas[(ds, dq)]
            for vq in group["validation_qids"]:
                vqa = qas[(ds, vq)]
                if dqa["question_normalized_sha256"] == vqa["question_normalized_sha256"] if "question_normalized_sha256" in dqa and "question_normalized_sha256" in vqa else dqa["question"].casefold() == vqa["question"].casefold():
                    continue
                de = next((r for r in dqa["relations"] if r.get("relation_id") == rid), None)
                ve = next((r for r in vqa["relations"] if r.get("relation_id") == rid), None)
                if not de or not ve:
                    continue
                score = (int(bool(dqa.get("automatic_full_chain_text_anchor_candidate"))) +
                         int(bool(vqa.get("automatic_full_chain_text_anchor_candidate"))),
                         int(de.get("hop") != ve.get("hop")),
                         int(dqa.get("path_signature") != vqa.get("path_signature")),
                         int(de.get("start_entity") != ve.get("start_entity")),
                         -sha(dq + ":" + vq))
                pairs.append((score, dq, vq))
        if not pairs:
            continue
        _, dq, vq = max(pairs)
        predicate = g["canonical_predicate"]
        category = "musique" if ds == "musique" else predicate if predicate in {"father", "mother", "spouse", "director"} else "other_2wiki"
        dqa, vqa = qas[(ds, dq)], qas[(ds, vq)]
        de = next(r for r in dqa["relations"] if r.get("relation_id") == rid)
        ve = next(r for r in vqa["relations"] if r.get("relation_id") == rid)
        score = (int(bool(dqa.get("automatic_full_chain_text_anchor_candidate"))) + int(bool(vqa.get("automatic_full_chain_text_anchor_candidate"))),
                 int(de.get("hop") != ve.get("hop")),
                 int(de.get("start_entity") != ve.get("start_entity")),
                 int(g["distinct_source_components"]) >= 2,
                 -sha(rid))
        candidates.append((category, score, group, g, dq, vq))
    picked = []
    used_qids = set()
    # Force the only two groups with already frozen relation-level materials.
    for item in candidates:
        if item[2]["relation_id"] in MANDATORY:
            picked.append(item)
            used_qids.update((item[4], item[5]))
    quotas = QUOTAS.copy()
    for category in quotas:
        pool = sorted((item for item in candidates if item[0] == category and item[2]["relation_id"] not in MANDATORY),
                      key=lambda item: item[1], reverse=True)
        for item in pool:
            if quotas[category] == 0:
                break
            if item[4] in used_qids or item[5] in used_qids:
                continue
            picked.append(item)
            used_qids.update((item[4], item[5]))
            quotas[category] -= 1
    # Fill a small reserve with diverse records if a quota could not be met.
    target = 44
    for item in sorted(candidates, key=lambda x: x[1], reverse=True):
        if len(picked) >= target:
            break
        if item in picked or item[4] in used_qids or item[5] in used_qids:
            continue
        picked.append(item)
        used_qids.update((item[4], item[5]))
    for rid in sorted(PREDICATE_RESERVE):
        if rid in {x[2]["relation_id"] for x in picked}:
            continue
        item = next(x for x in candidates if x[2]["relation_id"] == rid)
        if item[4] in used_qids or item[5] in used_qids:
            raise ValueError(f"Reserved predicate group overlaps already selected QA: {rid}")
        picked.append(item)
        used_qids.update((item[4], item[5]))
    if len(picked) != 46 or not MANDATORY <= {x[2]["relation_id"] for x in picked} or not PREDICATE_RESERVE <= {x[2]["relation_id"] for x in picked}:
        raise ValueError(f"Could not build requested cohort: {len(picked)}")
    rows = []
    for rank, (category, _, split_group, group, dq, vq) in enumerate(picked, 1):
        rows.append(dict(dataset=split_group["dataset"], relation_id=group["relation_id"],
                         subject=group["canonical_subject"], predicate=group["canonical_predicate"],
                         object=group["canonical_object"], selection_rank=rank,
                         selection_reason=("EXACT_FROZEN_MATERIAL" if group["relation_id"] in MANDATORY else
                                           "PREDICATE_COVERAGE_RESERVE" if group["relation_id"] in PREDICATE_RESERVE else
                                           "BALANCED_" + category.upper() + "_NO_OUTCOME_SELECTION"),
                         selected_dev_qid=dq, selected_val_qid=vq,
                         group_qas=group["distinct_qa_count"],
                         group_dev_qas=len(split_group["development_qids"]),
                         group_val_qas=len(split_group["validation_qids"]),
                         group_doc_ids_json=group["doc_ids_json"], group_hops_json=group["hop_positions_json"]))
    write_csv(out / "selected_relation_groups.csv", rows)
    with (out / "audit_cards.md").open("w") as handle:
        handle.write("# Frozen Split A review cards\n\nSelection uses only relation, support and graph metadata. Reader outcomes are not inputs. Each candidate has one frozen development and one frozen validation QA. These cards are for human review, not automatic verification.\n")
        for row in rows:
            ds, rid = row["dataset"], row["relation_id"]
            handle.write(f"\n## {row['selection_rank']}. {ds} {rid}: ({row['subject']}; {row['predicate']}; {row['object']})\n")
            for role, qid in (("DEVELOPMENT", row["selected_dev_qid"]), ("VALIDATION", row["selected_val_qid"])):
                qa = qas[(ds, qid)]
                handle.write(f"\n### {role} {qid}\nQuestion: {qa['question']}\nGold: {qa['gold_answer']}\n")
                handle.write(f"Path signature: {qa['path_signature']}; automatic full text anchor: {qa['automatic_full_chain_text_anchor_candidate']}\n")
                for rel in qa["relations"]:
                    handle.write(f"- Hop {rel.get('hop')}: ({rel.get('subject')}; {rel.get('predicate')}; {rel.get('object')}); doc={rel.get('doc_title')} / {rel.get('doc_id')}; status={rel.get('support_status')}; text={rel.get('evidence_text')}\n")
    print(json.dumps({"selected_groups": len(rows), "selection_categories": dict(collections.Counter(x[0] for x in picked)),
                      "forced_material_groups": sorted(MANDATORY), "predicate_reserve_groups": sorted(PREDICATE_RESERVE)}, ensure_ascii=False))


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("out", type=Path)
    main(ap.parse_args().out.resolve())
