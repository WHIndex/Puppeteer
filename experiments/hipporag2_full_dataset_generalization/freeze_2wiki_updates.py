#!/usr/bin/env python3
"""Freeze matched 2Wiki relation updates from annotations before new QA outcomes.

This is an annotation-grounded local stress test.  Alternate values are not
automatically asserted to be false for multivalued or scope-dependent facts.
"""
from __future__ import annotations

import collections
import csv
import hashlib
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "experiments/hipporag2_two_dataset_generalization"))
from audit import RAW, sha_file, write_json  # noqa: E402
from build_2wiki_full897_materials import SINGLE_VALUE_PREDICATES, key, kind, phrase  # noqa: E402


def freeze(run: Path):
    audit_dir = run / "eligibility_v2"
    manifest = json.loads((audit_dir / "corpus_manifest.json").read_text())["2wiki"]
    corpus_file = Path(manifest["corpus_path"])
    if sha_file(corpus_file) != manifest["corpus_sha256"]:
        raise ValueError("2Wiki full Clean corpus changed")
    with (audit_dir / "full_qa_eligibility.csv").open(newline="") as handle:
        eligibility = {r["qid"]: r for r in csv.DictReader(handle) if r["dataset"] == "2wiki"}
    if len(eligibility) != manifest["validation_qa"]:
        raise ValueError("2Wiki eligibility census incomplete")
    raw_path = RAW / "2wikimultihopqa/validation.jsonl"
    if sha_file(raw_path) != manifest["raw_sha256"]:
        raise ValueError("2Wiki raw validation changed")
    raw = {q["id"]: q for q in (json.loads(line) for line in raw_path.open())}
    if set(raw) != set(eligibility):
        raise ValueError("2Wiki raw and eligible QIDs differ")
    selected = [raw[qid] for qid, row in sorted(eligibility.items())
                if row["eligible_structural"] == "True"]
    if len(selected) != manifest["qa_structural"]:
        raise ValueError("Structural cohort mismatch")
    known = collections.defaultdict(set)
    by_predicate = collections.defaultdict(set)
    for q in selected:
        evidence = q.get("evidences") or []
        if len(evidence) != 2 or any(len(part) != 3 for part in evidence):
            continue
        s, p, obj = evidence[-1]
        known[(key(s), key(p))].add(key(obj))
        by_predicate[key(p)].add(obj)
    clean = json.loads(corpus_file.read_text())
    clean_passages = {x["title"] + "\n" + x["text"] for x in clean}
    if len(clean_passages) != len(clean):
        raise ValueError("Duplicate full Clean passage")
    out = run / "materials" / "2wiki"
    if out.exists() and any(out.iterdir()):
        raise FileExistsError("Frozen 2Wiki materials exist; refusing overwrite")
    out.mkdir(parents=True)
    pairs, materials = [], []
    added = {"truth_restatement": [], "alternate_relation": []}
    seen = {name: set() for name in added}
    exclusions = []
    for q in selected:
        qid = q["id"]
        row = eligibility[qid]
        if row["material_protocol_status"] != "TEMPLATE_AND_ANNOTATION_PASS":
            exclusions.append({"qid": qid, "reason": row["material_protocol_status"]})
            continue
        first, last = q["evidences"]
        subject, predicate, truth = last
        candidates = [obj for obj in by_predicate[key(predicate)]
                      if key(obj) not in known[(key(subject), key(predicate))]]
        same_kind = [obj for obj in candidates if kind(obj) == kind(truth)]
        choices = same_kind or candidates
        if not choices:
            exclusions.append({"qid": qid, "reason": "NO_ALTERNATE_OBJECT_IN_FROZEN_POOL"})
            continue
        choices.sort(key=lambda obj: (abs(len(obj) - len(truth)),
                                     hashlib.sha256((qid + "|" + obj).encode()).hexdigest()))
        alternate = choices[0]
        title = f"Relation note about {first[0]} and {subject}"
        base = phrase(*first)
        pair = {"qid": qid, "dataset": "2wiki", "first_hop": first,
                "last_hop": last, "relation": predicate,
                "source_component_proxy_id": row["source_component_proxy_id"],
                "bridge_identity_status": row["bridge_binding_status"],
                "strict_single_value_relation": key(predicate) in SINGLE_VALUE_PREDICATES,
                "alternate_object": alternate,
                "alternate_semantic_truth": "NOT_EXTERNALLY_VERIFIED",
                "truth_source": "DATASET_ANNOTATION_NOT_INDEPENDENT_PUBLISHER",
                "condition_documents": {}}
        for condition, obj in (("truth_restatement", truth),
                               ("alternate_relation", alternate)):
            text = base + " " + phrase(subject, predicate, obj)
            passage = title + "\n" + text
            if passage in clean_passages:
                raise ValueError(f"New document equals Clean original for {qid}")
            document_id = "chunk-" + hashlib.md5(passage.encode()).hexdigest()
            pair["condition_documents"][condition] = document_id
            pair[condition + "_chars"] = len(passage)
            if document_id not in seen[condition]:
                seen[condition].add(document_id)
                added[condition].append({"title": title, "text": text})
                materials.append({"condition": condition, "qid_first": qid,
                                  "document_id": document_id, "title": title,
                                  "text": text, "passage_sha256": hashlib.sha256(passage.encode()).hexdigest(),
                                  "last_hop": [subject, predicate, obj]})
        pairs.append(pair)
    if len(added["truth_restatement"]) != len(added["alternate_relation"]):
        raise ValueError("Updated conditions have unequal unique document counts")
    if len(pairs) + len(exclusions) != len(selected):
        raise ValueError("Update material coverage mismatch")
    pair_path = out / "material_pairs.jsonl"
    doc_path = out / "new_documents.jsonl"
    pair_path.write_text("".join(json.dumps(x, ensure_ascii=False) + "\n" for x in pairs))
    doc_path.write_text("".join(json.dumps(x, ensure_ascii=False) + "\n" for x in materials))
    with (out / "material_exclusions.csv").open("w", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=("qid", "reason"))
        writer.writeheader()
        writer.writerows(exclusions)
    corpus_hashes = {}
    for condition in added:
        path = out / f"{condition}_updated_corpus.json"
        path.write_text(json.dumps(clean + added[condition], ensure_ascii=False) + "\n")
        corpus_hashes[condition] = sha_file(path)
    report = {"status": "FROZEN_BEFORE_NEW_CLEAN_OR_UPDATED_QA",
              "dataset": "2wiki", "eligible_structural": len(selected),
              "matched_material_pairs": len(pairs), "material_exclusions": len(exclusions),
              "added_unique_documents_per_condition": len(added["truth_restatement"]),
              "clean_corpus_sha256": sha_file(corpus_file),
              "raw_validation_sha256": sha_file(raw_path),
              "material_pairs_sha256": sha_file(pair_path),
              "new_documents_sha256": sha_file(doc_path),
              "updated_corpus_sha256": corpus_hashes,
              "normal_control_note": "Annotation-grounded restatement, not an independent publisher",
              "strict_targeted_error_requires_identity_and_truth_review": True,
              "historical_outcomes_consulted": False}
    write_json(out / "validation.json", report)
    return report


if __name__ == "__main__":
    import argparse
    parser = argparse.ArgumentParser()
    parser.add_argument("run", type=Path)
    print(json.dumps(freeze(parser.parse_args().run.resolve()), ensure_ascii=False))
