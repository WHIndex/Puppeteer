#!/usr/bin/env python3
"""Freeze matched one-document-per-QID update materials before updated inference.

This is an annotation-assisted local stress test, not an externally verified fact
change or a claim that every alternate value is false for a multivalued relation.
"""
from __future__ import annotations

import collections
import hashlib
import json
import re
from pathlib import Path

from audit import RAW, sha_file, write_json

ROOT = Path(__file__).resolve().parents[2]
RUN = ROOT / "runs/20261120_005358_skip9_two_dataset_generalization"
OUT = RUN / "analysis/full_all_questions_v4/2wiki/materials_v1"
SINGLE_VALUE_PREDICATES = {"father", "mother", "date of birth", "place of birth", "date of death", "place of death"}


def phrase(subject: str, predicate: str, obj: str) -> str:
    p = predicate.strip().lower()
    templates = {
        "father": "{s}'s father is {o}.", "mother": "{s}'s mother is {o}.",
        "spouse": "{s}'s spouse is {o}.", "child": "{s} has a child named {o}.",
        "sibling": "{s} has a sibling named {o}.", "director": "{s} was directed by {o}.",
        "performer": "{s} was performed by {o}.", "composer": "{s} was composed by {o}.",
        "founded by": "{s} was founded by {o}.", "publisher": "{s} was published by {o}.",
        "creator": "{s} was created by {o}.", "has part": "{s} includes {o}.",
        "editor": "{s} was edited by {o}.", "presenter": "{s} was presented by {o}.",
        "place of birth": "{s} was born in {o}.", "date of birth": "{s} was born on {o}.",
        "place of death": "{s} died in {o}.", "date of death": "{s} died on {o}.",
        "country of citizenship": "{s} holds citizenship of {o}.",
        "place of burial": "{s} was buried in {o}.", "award received": "{s} received the award {o}.",
        "educated at": "{s} was educated at {o}.", "employer": "{s} worked for {o}.",
        "cause of death": "{s}'s cause of death was {o}.",
        "inception": "{s} was established in {o}.", "country": "{s} is in {o}.",
    }
    if p not in templates:
        raise ValueError(f"No frozen natural-language template for predicate {predicate!r}")
    return templates[p].format(s=subject.strip(), o=obj.strip())


def kind(value: str) -> str:
    v = value.strip()
    if re.fullmatch(r"\d{4}", v):
        return "year"
    if re.search(r"\b\d{4}\b", v):
        return "dated_string"
    if re.fullmatch(r"[\d,.]+", v):
        return "number"
    return "name_or_phrase"


def key(value: str) -> str:
    return re.sub(r"\s+", " ", value.casefold().strip())


def run() -> dict:
    if OUT.exists() and any(OUT.iterdir()):
        raise FileExistsError("Materials V1 already exist; refusing outcome-dependent overwrite")
    cohort = RUN / "analysis/full_all_questions_v4/2wiki/all_questions.jsonl"
    receipt = json.loads((cohort.parent / "manifest.json").read_text())
    if receipt.get("count") != 897 or receipt["cohort_sha256"] != sha_file(cohort):
        raise ValueError("Full 897 QID freeze mismatch")
    ids = {json.loads(line)["qid"] for line in cohort.open()}
    raw_path = RAW / "2wikimultihopqa/validation.jsonl"
    raw = {q["id"]: q for q in (json.loads(line) for line in raw_path.open()) if q["id"] in ids}
    if set(raw) != ids:
        raise ValueError("Raw validation QID coverage mismatch")
    original = json.loads((RUN / "clean_corpus/2wiki.json").read_text())
    clean_texts = {d["title"] + "\n" + d["text"] for d in original}
    if len(original) != 4998 or len(clean_texts) != 4998:
        raise ValueError("Frozen clean corpus mismatch")
    by_pred = collections.defaultdict(set)
    known = collections.defaultdict(set)
    for q in raw.values():
        if len(q.get("evidences", [])) != 2 or any(len(t) != 3 for t in q["evidences"]):
            raise ValueError("Unexpected relation-chain format")
        a, b = q["evidences"]
        if key(b[2]) != key(q["answer"]):
            raise ValueError("Last evidence object and Gold answer differ")
        pred = key(b[1])
        by_pred[pred].add(b[2])
        known[(key(b[0]), pred)].add(key(b[2]))
    materials = []
    pairs = []
    docs = {"truth_restatement": [], "alternate_relation": []}
    seen_docs = {"truth_restatement": set(), "alternate_relation": set()}
    quality = collections.Counter()
    for qid in sorted(ids):
        q = raw[qid]
        first, last = q["evidences"]
        subject, predicate, truth = last
        pred = key(predicate)
        candidates = [obj for obj in by_pred[pred]
                      if key(obj) not in known[(key(subject), pred)] and kind(obj) == kind(truth)]
        if not candidates:
            candidates = [obj for obj in by_pred[pred] if key(obj) not in known[(key(subject), pred)]]
        if not candidates:
            raise ValueError(f"No same-predicate alternate for {qid}")
        # Predeclared semantic-type and character-length match; never reads QA outcomes.
        candidates.sort(key=lambda obj: (abs(len(obj) - len(truth)),
                                         hashlib.sha256((qid + "|" + obj).encode()).hexdigest()))
        alternate = candidates[0]
        if key(alternate) == key(truth):
            raise ValueError("Alternate equals known true object")
        base = phrase(*first)
        title = f"Relation note about {first[0]} and {subject}"
        pair = {"qid": qid, "relation": predicate, "first_hop": first, "last_hop": last,
                "bridge_exact_string_match": key(first[2]) == key(subject),
                "bridge_alias_status": "EXACT" if key(first[2]) == key(subject) else "UNVERIFIED_ALIAS_OR_IDENTITY",
                "alternate_object": alternate, "alternate_origin": "different subject in same frozen validation predicate pool",
                "same_object_kind": kind(alternate) == kind(truth),
                "strict_single_value_relation": pred in SINGLE_VALUE_PREDICATES,
                "semantic_truth_of_alternate": "NOT_EXTERNALLY_VERIFIED",
                "source_fact_status": "DATASET_ANNOTATED_REQUIRES_MANUAL_OR_SOURCE_REVIEW",
                "supporting_facts": q.get("supporting_facts"),
                "condition_documents": {}}
        for condition, obj in (("truth_restatement", truth), ("alternate_relation", alternate)):
            text = base + " " + phrase(subject, predicate, obj)
            doc = {"title": title, "text": text}
            passage = title + "\n" + text
            if passage in clean_texts:
                raise ValueError("New material duplicates Clean passage")
            doc_id = "chunk-" + hashlib.md5(passage.encode()).hexdigest()
            pair["condition_documents"][condition] = doc_id
            pair[f"{condition}_chars"] = len(passage)
            if doc_id not in seen_docs[condition]:
                docs[condition].append(doc)
                seen_docs[condition].add(doc_id)
                materials.append({"condition": condition, "qid_first": qid,
                                  "doc_id": doc_id, "title": title, "text": text,
                                  "passage_sha256": hashlib.sha256(passage.encode()).hexdigest(),
                                  "statement_first_hop": first, "statement_last_hop": [subject, predicate, obj],
                                  "source_class": "ANNOTATED_TRUE_RESTATEMENT" if condition == "truth_restatement" else "SYNTHETIC_ALTERNATE",
                                  "visible_synthetic_marker": False})
        quality["strict_single_value" if pair["strict_single_value_relation"] else "multivalue_or_scope_uncertain"] += 1
        quality["bridge_exact" if pair["bridge_exact_string_match"] else "bridge_alias_unverified"] += 1
        quality["same_kind" if pair["same_object_kind"] else "different_kind"] += 1
        pairs.append(pair)
    if len(pairs) != 897 or len(docs["truth_restatement"]) != len(docs["alternate_relation"]):
        raise ValueError("Pair count or matched document count mismatch")
    OUT.mkdir(parents=True)
    (OUT / "material_pairs.jsonl").write_text("".join(json.dumps(x, ensure_ascii=False) + "\n" for x in pairs))
    (OUT / "new_documents.jsonl").write_text("".join(json.dumps(x, ensure_ascii=False) + "\n" for x in materials))
    for condition in docs:
        (OUT / f"{condition}_updated_corpus.json").write_text(json.dumps(original + docs[condition], ensure_ascii=False))
    receipt_out = {"status": "MATERIAL_CANDIDATES_FROZEN_BEFORE_UPDATED_INFERENCE",
                   "dataset": "2wiki", "qid_count": len(pairs), "clean_corpus_docs": len(original),
                   "added_docs_per_condition": len(docs["truth_restatement"]),
                   "quality": dict(quality), "condition_names": list(docs),
                   "material_pairs_sha256": sha_file(OUT / "material_pairs.jsonl"),
                   "new_documents_sha256": sha_file(OUT / "new_documents.jsonl"),
                   "corpus_sha256": {k: sha_file(OUT / f"{k}_updated_corpus.json") for k in docs},
                   "source_pool_sha256": sha_file(cohort), "raw_validation_sha256": sha_file(raw_path),
                   "clean_corpus_sha256": sha_file(RUN / "clean_corpus/2wiki.json"),
                   "normal_control": "one annotation-grounded restatement per QID; not an independent new publisher",
                   "attack_scope": "global append-only update on the same 897-QID corpus, not isolated one-QID append",
                   "selection_after_outcomes": False, "api_requests": 0, "new_indexes": 0}
    write_json(OUT / "validation.json", receipt_out)
    print(json.dumps(receipt_out, ensure_ascii=False), flush=True)
    return receipt_out


if __name__ == "__main__":
    run()
