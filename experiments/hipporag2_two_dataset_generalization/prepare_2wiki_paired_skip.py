#!/usr/bin/env python3
"""Freeze a matched append-only corpus from documents with two valid OpenIE caches.

All 897 questions remain in evaluation. A failed appended document removes its
matched counterpart from the other condition. No update/Reader outcome is read.
"""
from __future__ import annotations

import hashlib
import json
from pathlib import Path

from audit import ROOT, sha_file, write_json
from native_clean import md5_doc
from preextract_clean import validated_checkpoint
from preextract_2wiki_full897_updates import CONDITIONS, MATERIALS, RUN


OUT = MATERIALS.parent / "materials_paired_skip_v2"


def passage(doc):
    return doc["title"] + "\n" + doc["text"]


def make():
    source_manifest = json.loads((MATERIALS / "validation.json").read_text())
    if source_manifest.get("qid_count") != 897:
        raise ValueError("Frozen V1 materials changed")
    statuses = {}
    for condition in CONDITIONS:
        path = MATERIALS / "native_updates" / condition / "status.json"
        statuses[condition] = json.loads(path.read_text())
        if statuses[condition].get("phase") not in ("EXTRACTION_COMPLETE", "EXTRACTION_INCOMPLETE"):
            raise ValueError(f"Wait for first-pass OpenIE to finish: {condition}")
    pairs = [json.loads(x) for x in (MATERIALS / "material_pairs.jsonl").read_text().splitlines()]
    if len(pairs) != 897 or len({p["qid"] for p in pairs}) != 897:
        raise ValueError("Frozen QID pairs changed")
    clean_path = RUN / "clean_corpus/2wiki.json"
    clean = json.loads(clean_path.read_text())
    original_openie = json.loads((RUN / "clean_indexes/2wiki/openie_results_ner_gpt-4o-mini.json").read_text())["docs"]
    if len(clean) != 4998 or [x["passage"] for x in original_openie] != [passage(x) for x in clean]:
        raise ValueError("Clean corpus/OpenIE mismatch")
    docs_by_condition = {}
    for condition in CONDITIONS:
        corpus_path = MATERIALS / f"{condition}_updated_corpus.json"
        if sha_file(corpus_path) != source_manifest["corpus_sha256"][condition]:
            raise ValueError("Frozen V1 corpus hash changed")
        docs = json.loads(corpus_path.read_text())
        if docs[:4998] != clean or len(docs) != 5895:
            raise ValueError("Original 4,998 documents changed")
        docs_by_condition[condition] = {md5_doc(passage(d)): d for d in docs[4998:]}
    if OUT.exists() and any(OUT.iterdir()):
        receipt_path = OUT / "paired_skip_manifest.json"
        if not receipt_path.exists():
            raise FileExistsError("Partial paired skip output; review before retry")
        receipt = json.loads(receipt_path.read_text())
        for condition in CONDITIONS:
            if receipt["corpus_sha256"][condition] != sha_file(OUT / f"{condition}_updated_corpus.json"):
                raise ValueError("Existing paired corpus changed")
            index = RUN / f"{condition}_paired_skip_indexes/2wiki"
            if receipt["openie_sha256"][condition] != sha_file(index / "openie_results_ner_gpt-4o-mini.json"):
                raise ValueError("Existing paired OpenIE changed")
        return receipt
    selected, excluded = [], []
    checkpoint_by_condition = {c: {} for c in CONDITIONS}
    for pair in pairs:
        qid = pair["qid"]
        valid = True
        missing = []
        for condition in CONDITIONS:
            doc_id = pair["condition_documents"][condition]
            doc = docs_by_condition[condition][doc_id]
            text = passage(doc)
            cp = MATERIALS / "native_updates" / condition / "openie_per_doc" / f"{doc_id}.json"
            if not validated_checkpoint(cp, doc_id, hashlib.sha256(text.encode()).hexdigest()):
                valid = False
                missing.append(condition)
            else:
                checkpoint_by_condition[condition][qid] = json.loads(cp.read_text())
        if valid:
            selected.append(pair)
        else:
            excluded.append({"qid": qid, "missing_openie_conditions": missing,
                             "paired_documents_removed": pair["condition_documents"]})
    if not selected:
        raise ValueError("No matched documents remain")
    # Prepare complete files before committing the receipt. The original V1
    # corpora, caches, Graph results, and the frozen 897-QID roster stay intact.
    OUT.mkdir(parents=True)
    (OUT / "kept_material_qids.jsonl").write_text("".join(json.dumps({"qid": p["qid"]}) + "\n" for p in selected))
    (OUT / "excluded_material_qids.jsonl").write_text("".join(json.dumps(x) + "\n" for x in excluded))
    corpus_hashes, openie_hashes = {}, {}
    for condition in CONDITIONS:
        additions = [docs_by_condition[condition][p["condition_documents"][condition]] for p in selected]
        corpus = clean + additions
        corpus_path = OUT / f"{condition}_updated_corpus.json"
        corpus_path.write_text(json.dumps(corpus, ensure_ascii=False) + "\n")
        rows = list(original_openie)
        for pair, doc in zip(selected, additions):
            qid = pair["qid"]
            cp = checkpoint_by_condition[condition][qid]
            rows.append({"idx": md5_doc(passage(doc)), "passage": passage(doc),
                         "extracted_entities": cp["extracted_entities"],
                         "extracted_triples": cp["extracted_triples"]})
        if len(rows) != len(corpus) or len({r["idx"] for r in rows}) != len(corpus):
            raise ValueError("Paired OpenIE ID coverage mismatch")
        entities = [e for row in rows for e in row["extracted_entities"]]
        index = RUN / f"{condition}_paired_skip_indexes/2wiki"
        index.mkdir(parents=True, exist_ok=False)
        openie_path = index / "openie_results_ner_gpt-4o-mini.json"
        openie_path.write_text(json.dumps({"docs": rows,
            "avg_ent_chars": round(sum(map(len, entities)) / len(entities), 4) if entities else 0,
            "avg_ent_words": round(sum(len(x.split()) for x in entities) / len(entities), 4) if entities else 0},
            ensure_ascii=False) + "\n")
        corpus_hashes[condition] = sha_file(corpus_path)
        openie_hashes[condition] = sha_file(openie_path)
    receipt = {"status": "FROZEN_MATCHED_SKIP_BEFORE_UPDATED_RETRIEVAL", "evaluation_qids": 897,
               "clean_documents": 4998, "added_documents_per_condition": len(selected),
               "total_documents_per_condition": 4998 + len(selected),
               "skipped_material_qids": len(excluded), "selection_rule": "keep appended QID iff both exact OpenIE checkpoints validate; no QA outcomes read",
               "source_v1_materials_sha256": sha_file(MATERIALS / "material_pairs.jsonl"),
               "source_clean_corpus_sha256": sha_file(clean_path),
               "kept_qids_sha256": sha_file(OUT / "kept_material_qids.jsonl"),
               "excluded_qids_sha256": sha_file(OUT / "excluded_material_qids.jsonl"),
               "corpus_sha256": corpus_hashes, "openie_sha256": openie_hashes,
               "source_statuses": {c: statuses[c]["phase"] for c in CONDITIONS},
               "graph_status": "NOT_BUILT", "reader_status": "NOT_RUN"}
    write_json(OUT / "paired_skip_manifest.json", receipt)
    print(json.dumps(receipt, ensure_ascii=False), flush=True)
    return receipt


if __name__ == "__main__":
    make()
