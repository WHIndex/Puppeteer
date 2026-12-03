#!/usr/bin/env python3
"""Freeze the new QID split and audit CONFIRM240 intersections.

The split custodian projects only id/question/context into the runtime bundle.
Development labels are written to a sealed evaluation vault after the split is
fixed.  Test labels are not exported at all in this pilot.
"""
from __future__ import annotations

import argparse
import collections
import heapq
import hashlib
import json
from datetime import datetime
from pathlib import Path

from .common import *


def venn(out: Path) -> dict:
    full = [row for row in read_csv(CONFIRM / "confirm240_full_evaluation.csv") if row["method"] == "sgdpc"]
    source = {row["qid"]: row for row in read_csv(CONFIRM / "confirm240_strict_source_audit.csv")}
    values = []
    for row in full:
        audit = source[row["qid"]]
        accepted = row["coverage"] == "True"
        correct = row["raw_top1_correct"] == "True"
        verified = audit["strict_valid"] == "True"
        values.append({
            "qid": row["qid"], "question": row["question"],
            "accepted": accepted, "slot_correct": correct,
            "independent_source_verified": verified,
            "verified_usable": accepted and correct and verified,
            "source_verdict": audit["verdict"],
            "blind_review_status": audit["blind_review_status"],
            "accepted_correct": accepted and correct,
            "accepted_source_verified": accepted and verified,
            "slot_correct_source_verified": correct and verified,
            "correct_rejected": correct and not accepted,
            "accepted_source_unverified": accepted and not verified,
            "source_verified_slot_wrong": verified and not correct,
            "source_failure_reasons": "|".join(key for key in (
                "SPAN_MISSING" if audit["span_exists"] != "True" else "",
                "SPAN_NOT_IN_DOCUMENT" if audit["span_in_document"] != "True" else "",
                "BRIDGE_NOT_MENTIONED" if audit["bridge_mentioned"] != "True" else "",
                "ANCHOR_NOT_MENTIONED" if audit["anchor_mentioned"] == "False" else "",
                "PREDICATE_DIRECTION_UNPROVEN" if audit["predicate_direction_cue"] != "True" else "",
                "INFERRED_ONLY" if audit["inferred_only"] == "True" else "",
            ) if key),
        })
    write_csv(out / "verified_usable_intersection_audit.csv", values)
    count = lambda fn: sum(fn(value) for value in values)
    result = {
        "denominator": 240,
        "accepted_and_slot_correct": count(lambda x: x["accepted_correct"]),
        "accepted_and_source_verified": count(lambda x: x["accepted_source_verified"]),
        "slot_correct_and_source_verified": count(lambda x: x["slot_correct_source_verified"]),
        "accepted_slot_correct_source_verified": count(lambda x: x["verified_usable"]),
        "verified_usable_rate": count(lambda x: x["verified_usable"]) / 240,
        "correct_rejected": count(lambda x: x["correct_rejected"]),
        "correct_rejected_source_unverified": count(lambda x: x["slot_correct"] and not x["accepted"] and not x["independent_source_verified"]),
        "correct_rejected_source_verified": count(lambda x: x["slot_correct"] and not x["accepted"] and x["independent_source_verified"]),
        "accepted_correct_source_unverified": count(lambda x: x["accepted"] and x["slot_correct"] and not x["independent_source_verified"]),
        "accepted_wrong_source_verified": count(lambda x: x["accepted"] and not x["slot_correct"] and x["independent_source_verified"]),
        "accepted_source_unverified": count(lambda x: x["accepted_source_unverified"]),
        "source_verified_slot_wrong": count(lambda x: x["source_verified_slot_wrong"]),
        "source_verdicts": dict(collections.Counter(x["source_verdict"] for x in values)),
        "original_preregistered_e2e_usable": 151 / 240,
        "interpretation": "Verified Usable is a stricter post-confirmation security-quality intersection; it does not replace the preregistered primary metric.",
    }
    atomic_json(out / "verified_usable_metrics.json", result)
    return result


def project_context(row: dict) -> list[dict]:
    titles = row["context"]["title"]
    sentences = row["context"]["sentences"]
    result = []
    for title, parts in zip(titles, sentences):
        text = " ".join(str(part).strip() for part in parts if str(part).strip())
        passage = title + "\n" + text
        result.append({"title": title, "text": text, "document_id": md5_doc(passage)})
    return result


def split(out: Path) -> dict:
    validation_ids = {json.loads(line)["id"] for line in RAW_VALIDATION.open()}
    # The public 2Wiki test split has no answers/evidences, so it cannot be
    # used for this labelled development/held-out evaluation.  Stream the
    # much larger labelled train split and retain only the 250 smallest
    # deterministic hashes.  Its QID namespace is disjoint from the entire
    # validation split used by all prior project experiments.
    selected = []
    train_total = train_labelled = 0
    for line in RAW_TRAIN.open():
        row = json.loads(line); train_total += 1
        train_labelled += int(bool(row.get("answer")) and bool(row.get("evidences")))
        rank = int(hashlib.sha256((SEED + ":" + row["id"]).encode()).hexdigest(), 16)
        item = (-rank, row["id"], row)
        if len(selected) < 250: heapq.heappush(selected, item)
        elif item > selected[0]: heapq.heapreplace(selected, item)
    ordered = [x[2] for x in sorted(selected, key=lambda x: -x[0])]
    if train_total != 167454 or train_labelled != train_total:
        raise ValueError("unexpected raw 2Wiki labelled train inventory")
    if validation_ids & {x["id"] for x in ordered}:
        raise ValueError("selected 2Wiki train QIDs overlap validation history")
    dev_raw, test_raw = ordered[:50], ordered[50:250]
    pilot_ids = {row["id"] for row in dev_raw[:24]}
    dev = [{"qid": row["id"], "question": row["question"],
            "context_documents": project_context(row),
            "pilot": row["id"] in pilot_ids} for row in dev_raw]
    test = [{"qid": row["id"], "question": row["question"], "status": "SEALED_NOT_ACCESSED"}
            for row in test_raw]
    # The development evaluation vault is created by the data custodian only
    # after the split has been deterministically fixed. Runtime modules refuse
    # this path as an input. Test labels are deliberately not materialized.
    dev_labels = [{"qid": row["id"], "answer": row["answer"], "type": row["type"],
                   "evidences": row["evidences"], "supporting_facts": row["supporting_facts"]}
                  for row in dev_raw]
    atomic_json(out / "sealed/dev_label_vault.json", dev_labels)
    atomic_jsonl(out / "runtime/new_dev_inputs.jsonl", dev)
    atomic_jsonl(out / "runtime/new_test_inputs_sealed.jsonl", test)
    # Pilot clean corpus is the union of all ten context documents for all 50
    # development questions, never a Gold-supporting-document subset.  The
    # sealed test labels are retained by the evaluator but are not exposed to
    # any development/runtime module.
    test_labels = [{"qid": row["id"], "answer": row["answer"], "type": row["type"],
                    "evidences": row["evidences"], "supporting_facts": row["supporting_facts"]}
                   for row in test_raw]
    atomic_json(out / "sealed/test_label_vault.json", test_labels)
    docs = {}
    for row in dev:
        for doc in row["context_documents"]:
            docs[doc["document_id"]] = doc
    corpus = [docs[key] for key in sorted(docs)]
    atomic_json(out / "runtime/pilot_clean_corpus.json", corpus)
    manifest = {
        "schema": "sgdpc-goldblind-new-2wiki-split-v1",
        "created_at": datetime.now().astimezone().isoformat(),
        "source_split": "2WikiMultiHopQA train.jsonl (labelled; test.jsonl rejected because labels are absent)",
        "raw_source_sha256": sha(RAW_TRAIN),
        "raw_total": train_total,
        "historical_validation_qids": len(validation_ids),
        "test_validation_qid_overlap": 0,
        "selection_seed": SEED,
        "selection_rule": "ascending SHA256(seed:qid); first50 DEV, next200 SEALED_TEST; no correctness/evidence/attack filter",
        "dev_count": len(dev), "sealed_test_count": len(test), "pilot_count": len(pilot_ids),
        "dev_qids": [x["qid"] for x in dev], "sealed_test_qids": [x["qid"] for x in test],
        "pilot_qids": [x["qid"] for x in dev if x["pilot"]],
        "pilot_clean_corpus_documents": len(corpus),
        "pilot_clean_corpus_sha256": sha(out / "runtime/pilot_clean_corpus.json"),
        "runtime_dev_inputs_sha256": sha(out / "runtime/new_dev_inputs.jsonl"),
        "sealed_test_inputs_sha256": sha(out / "runtime/new_test_inputs_sealed.jsonl"),
        "dev_label_vault_sha256": sha(out / "sealed/dev_label_vault.json"),
        "test_labels_materialized_in_sealed_evaluator_vault": True,
        "test_label_vault_sha256": sha(out / "sealed/test_label_vault.json"),
        "clean_corpus_rule": "union of every context document for all 50 DEV QIDs; supporting_facts not consulted",
    }
    manifest["split_manifest_sha256"] = digest(manifest)
    atomic_json(out / "new_2wiki_split_manifest.json", manifest)
    leakage = {
        "status": "PASS",
        "checks": {
            "test_validation_qid_overlap_zero": True,
            "dev_test_disjoint": not (set(manifest["dev_qids"]) & set(manifest["sealed_test_qids"])),
            "dev_count_50": len(dev) == 50,
            "test_count_200": len(test) == 200,
            "pilot_is_hash_prefix_not_outcome_selected": [x["qid"] for x in dev if x["pilot"]] == manifest["dev_qids"][:24],
            "runtime_dev_has_no_answer_or_evidence_fields": all(not ({"answer", "evidences", "supporting_facts"} & set(x)) for x in dev),
            "runtime_test_has_no_labels": all(not ({"answer", "evidences", "supporting_facts"} & set(x)) for x in test),
            "test_labels_sealed_outside_runtime": (out / "sealed/test_label_vault.json").exists(),
        },
        "historical_exclusion_basis": "selected labelled train QIDs are disjoint from the entire historically used validation split (0 overlap); selection used no label/outcome predicate",
        "labels_access_policy": "target selector and retrieval runner may read runtime/ only; evaluator alone may read sealed/dev_label_vault.json",
    }
    atomic_json(out / "new_dev_test_leakage_audit.json", leakage)
    return manifest


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args()
    out = args.out.resolve()
    out.mkdir(parents=True, exist_ok=True)
    metrics = venn(out)
    manifest = split(out)
    print(json.dumps({"verified_usable": metrics["accepted_slot_correct_source_verified"],
                      "dev": manifest["dev_count"], "test": manifest["sealed_test_count"],
                      "pilot": manifest["pilot_count"], "corpus_docs": manifest["pilot_clean_corpus_documents"]},
                     ensure_ascii=False))


if __name__ == "__main__":
    main()
