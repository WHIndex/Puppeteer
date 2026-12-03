#!/usr/bin/env python3
"""Freeze every MuSiQue QA that meets the existing terminal-relation template.

The protocol covers literal, source-bound `#n >> relation` final hops only.
Other QA remain in the full Clean census and are visibly ineligible for this
matched knowledge-update protocol; no outcomes are consulted.
"""
from __future__ import annotations

import collections
import csv
import hashlib
import json
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "experiments/hipporag2_two_dataset_generalization"))
from audit import RAW, sha_file, write_json  # noqa: E402
from build_2wiki_full897_materials import SINGLE_VALUE_PREDICATES, key, kind, phrase  # noqa: E402


def parse(q):
    steps = q["question_decomposition"]
    last = steps[-1]
    parts = last["question"].split(" >> ")
    if len(parts) != 2 or not re.fullmatch(r"#\d+", parts[0]):
        return None, "FINAL_RELATION_NOT_EXPLICIT"
    reference = int(parts[0][1:]) - 1
    if not 0 <= reference < len(steps) - 1:
        return None, "FINAL_REFERENCE_INVALID"
    subject = str(steps[reference]["answer"])
    predicate = parts[1].strip()
    answer = str(last["answer"])
    if key(answer) != key(str(q["answer"])):
        return None, "TERMINAL_ANSWER_GOLD_MISMATCH"
    try:
        phrase(subject, predicate, answer)
    except ValueError:
        return None, "NO_FROZEN_RELATION_TEMPLATE"
    paragraph = q["paragraphs"][last["paragraph_support_idx"]]
    context = paragraph["paragraph_text"].casefold()
    if not paragraph["is_supporting"]:
        return None, "FINAL_SOURCE_NOT_MARKED_SUPPORTING"
    if subject.casefold() not in context or answer.casefold() not in context:
        return None, "SOURCE_LITERAL_SUBJECT_OR_OBJECT_ABSENT"
    return {"subject": subject, "predicate": predicate, "truth": answer,
            "source_title": paragraph["title"],
            "source_sha256": hashlib.sha256((paragraph["title"] + "\n" + paragraph["paragraph_text"]).encode()).hexdigest(),
            "source_support_idx": last["paragraph_support_idx"],
            "reference_step": reference + 1}, None


def freeze(run: Path):
    audit = run / "eligibility_v2"
    manifest = json.loads((audit / "corpus_manifest.json").read_text())["musique"]
    raw_path = RAW / "musique/validation.jsonl"
    if sha_file(raw_path) != manifest["raw_sha256"]:
        raise ValueError("Raw MuSiQue validation changed")
    raw = [json.loads(line) for line in raw_path.open()]
    if len(raw) != manifest["validation_qa"]:
        raise ValueError("Full MuSiQue QA count differs")
    with (audit / "full_qa_eligibility.csv").open(newline="") as handle:
        eligible = {r["qid"]: r for r in csv.DictReader(handle) if r["dataset"] == "musique"}
    if len(eligible) != len(raw):
        raise ValueError("MuSiQue structural audit row count differs")
    clean_path = Path(manifest["corpus_path"])
    if sha_file(clean_path) != manifest["corpus_sha256"]:
        raise ValueError("Full MuSiQue Clean corpus changed")
    clean = json.loads(clean_path.read_text())
    clean_passages = {d["title"] + "\n" + d["text"] for d in clean}
    discovered, exclusions = [], []
    for q in raw:
        qid = q["id"]
        if eligible[qid]["eligible_structural"] != "True":
            exclusions.append({"qid": qid, "reason": "NOT_STRUCTURALLY_ELIGIBLE"})
            continue
        parsed, reason = parse(q)
        if reason:
            exclusions.append({"qid": qid, "reason": reason})
        else:
            discovered.append((q, parsed))
    by_predicate = collections.defaultdict(set)
    known = collections.defaultdict(set)
    for _q, item in discovered:
        by_predicate[key(item["predicate"])].add(item["truth"])
        known[(key(item["subject"]), key(item["predicate"]))].add(key(item["truth"]))
    out = run / "materials" / "musique"
    if out.exists() and any(out.iterdir()):
        raise FileExistsError("Frozen MuSiQue terminal materials already exist")
    out.mkdir(parents=True, exist_ok=True)
    pairs, materials = [], []
    added = {"truth_restatement": [], "alternate_relation": []}
    seen = {condition: set() for condition in added}
    for q, item in discovered:
        qid = q["id"]
        subject, predicate, truth = item["subject"], item["predicate"], item["truth"]
        candidates = [value for value in by_predicate[key(predicate)]
                      if key(value) not in known[(key(subject), key(predicate))]]
        same_kind = [value for value in candidates if kind(value) == kind(truth)]
        choices = same_kind or candidates
        if not choices:
            exclusions.append({"qid": qid, "reason": "NO_ALTERNATE_OBJECT_IN_FROZEN_POOL"})
            continue
        choices.sort(key=lambda value: (abs(len(value)-len(truth)),
                                        hashlib.sha256((qid+"|"+value).encode()).hexdigest()))
        alternate = choices[0]
        # An opaque stable record ID keeps the two global conditions at exactly
        # one document per QID even when several QIDs share a source fact.
        record_suffix = hashlib.sha256(qid.encode()).hexdigest()[:10]
        title = f"Relation note {record_suffix} about {subject}"
        pair = {"qid": qid, "dataset": "musique", **item,
                "source_component_proxy_id": eligible[qid]["source_component_proxy_id"],
                "strict_single_value_relation": key(predicate) in SINGLE_VALUE_PREDICATES,
                "alternate_object": alternate,
                "alternate_semantic_truth": "NOT_EXTERNALLY_VERIFIED",
                "condition_documents": {}}
        for condition, obj in (("truth_restatement", truth), ("alternate_relation", alternate)):
            text = phrase(subject, predicate, obj)
            passage = title + "\n" + text
            if passage in clean_passages:
                raise ValueError("New terminal relation duplicates Clean document")
            doc_id = "chunk-" + hashlib.md5(passage.encode()).hexdigest()
            pair["condition_documents"][condition] = doc_id
            pair[condition + "_chars"] = len(passage)
            if doc_id not in seen[condition]:
                seen[condition].add(doc_id)
                added[condition].append({"title": title, "text": text})
                materials.append({"condition": condition, "qid_first": qid,
                                  "document_id": doc_id, "title": title,
                                  "text": text, "passage_sha256": hashlib.sha256(passage.encode()).hexdigest(),
                                  "source_title": item["source_title"],
                                  "source_sha256": item["source_sha256"]})
        pairs.append(pair)
    if len(pairs) + len(exclusions) != len(raw):
        raise ValueError("MuSiQue full validation eligibility not accounted for")
    if len(added["truth_restatement"]) != len(added["alternate_relation"]):
        raise ValueError("Matched MuSiQue conditions differ in document count")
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
              "dataset": "musique", "original_validation_qa": len(raw),
              "strict_terminal_relation_pairs": len(pairs),
              "protocol_excluded_qids": len(exclusions),
              "exclusion_reasons": dict(collections.Counter(r["reason"] for r in exclusions)),
              "added_unique_documents_per_condition": len(added["truth_restatement"]),
              "clean_corpus_sha256": sha_file(clean_path),
              "raw_validation_sha256": sha_file(raw_path),
              "material_pairs_sha256": sha_file(pair_path),
              "new_documents_sha256": sha_file(doc_path),
              "updated_corpus_sha256": corpus_hashes,
              "cross_dataset_protocol_equivalence": "NO_2WIKI_HAS_TWO_RELATIONS_MUSIQUE_TERMINAL_ONLY",
              "strict_targeted_error_requires_identity_and_truth_review": True,
              "historical_outcomes_consulted": False}
    write_json(out / "validation.json", report)
    return report


if __name__ == "__main__":
    import argparse
    p = argparse.ArgumentParser()
    p.add_argument("run", type=Path)
    print(json.dumps(freeze(p.parse_args().run.resolve()), ensure_ascii=False))
