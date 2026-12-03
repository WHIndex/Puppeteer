#!/usr/bin/env python3
"""Freeze an independent, exact-text native Clean branch excluding nine documents.

No API, GPU, index construction, or change to the original run is performed.
The nine source documents and every QA whose Gold evidence uses them are
excluded before Clean correctness or attack outcomes are observed.
"""
from __future__ import annotations

import argparse
import csv
import hashlib
import json
import shutil
from pathlib import Path

from audit import sha_file, write_json
from native_clean import md5_doc


def save_jsonl(path: Path, rows: list[dict]) -> None:
    path.write_text("".join(json.dumps(row, ensure_ascii=False) + "\n" for row in rows))


def build(source: Path, mixed: Path, output: Path) -> dict:
    source, mixed, output = source.resolve(), mixed.resolve(), output.resolve()
    if output.exists():
        raise FileExistsError(output)
    verified = json.loads((mixed / "independent_validation.json").read_text())
    if verified["status"] != "PASS":
        raise ValueError("Mixed extraction source was not independently validated")
    original_pool = [json.loads(line) for line in (source / "clean_prebaseline_pool.jsonl").read_text().splitlines()]
    original_auth = json.loads((source / "clean_authorization.json").read_text())
    original_manifest = json.loads((source / "materialized_clean_corpus_manifest.json").read_text())
    old_preparation = json.loads((source / "native_clean_preparation.json").read_text())
    preflight = json.loads((source / "apilio_retry_preflight.json").read_text())
    output.mkdir(parents=True)
    (output / "clean_corpus").mkdir()
    (output / "clean_indexes").mkdir()
    new_manifest = {}
    branch = {"status": "FROZEN_SKIP9_BEFORE_CLEAN",
              "source_run": str(source), "source_mixed_file_for_native_records": str(mixed),
              "datasets": {}, "exclusion_rule": "Only the nine predeclared OpenIE failures; exclude any frozen QA with a Gold document among them before any Clean or attack outcome is read",
              "nine_documents_used_in_index": False,
              "mixed_fallback_records_used_in_index": False,
              "attack_outcomes_used_for_selection": False}
    excluded_qids = set()
    for dataset in ("2wiki", "musique"):
        source_corpus_path = Path(original_manifest[dataset]["corpus_path"])
        if sha_file(source_corpus_path) != original_manifest[dataset]["corpus_sha256"]:
            raise ValueError(f"{dataset}: source corpus hash changed")
        corpus = json.loads(source_corpus_path.read_text())
        passages = [doc["title"] + "\n" + doc["text"] for doc in corpus]
        skip_ids = set(preflight["missing_chunk_ids"][dataset])
        skip_indices = {i for i, text in enumerate(passages) if md5_doc(text) in skip_ids}
        if len(skip_indices) != len(skip_ids):
            raise ValueError(f"{dataset}: frozen nine-document ID set mismatch")
        retained = [doc for i, doc in enumerate(corpus) if i not in skip_indices]
        old_to_new = {i: n for n, i in enumerate(i for i in range(len(corpus)) if i not in skip_indices)}
        gold_rows = [json.loads(line) for line in Path(original_manifest[dataset]["gold_mapping_path"]).read_text().splitlines()]
        excluded_here = {r["qid"] for r in gold_rows if set(r["gold_doc_ids"]) & skip_indices}
        retained_gold = []
        for row in gold_rows:
            if row["qid"] in excluded_here:
                continue
            item = dict(row, gold_doc_ids=[old_to_new[i] for i in row["gold_doc_ids"]])
            if len(item["gold_doc_ids"]) != len(row["gold_doc_ids"]):
                raise ValueError(f"{dataset}: missing remapped Gold document")
            retained_gold.append(item)
        excluded_qids.update((dataset, qid) for qid in excluded_here)
        dsdir = output / "clean_corpus"
        corpus_path = dsdir / f"{dataset}.json"
        corpus_path.write_text(json.dumps(retained, ensure_ascii=False) + "\n")
        gold_path = dsdir / f"{dataset}_qid_gold_doc_ids.jsonl"
        save_jsonl(gold_path, retained_gold)
        mixed_manifest = json.loads((mixed / dataset / "manifest.json").read_text())
        mixed_file = Path(mixed_manifest["output_file"])
        if sha_file(mixed_file) != mixed_manifest["output_sha256"]:
            raise ValueError(f"{dataset}: mixed OpenIE source hash changed")
        if set(mixed_manifest["fallback_chunk_ids"]) != skip_ids:
            raise ValueError(f"{dataset}: excluded IDs differ from offline fallback IDs")
        full_openie = json.loads(mixed_file.read_text())["docs"]
        if [x["passage"] for x in full_openie] != passages:
            raise ValueError(f"{dataset}: OpenIE corpus/order mismatch")
        native_rows = [row for row in full_openie if row["idx"] not in skip_ids]
        if len(native_rows) != len(retained):
            raise ValueError(f"{dataset}: native OpenIE coverage mismatch")
        if [row["passage"] for row in native_rows] != [x["title"] + "\n" + x["text"] for x in retained]:
            raise ValueError(f"{dataset}: native OpenIE passage mismatch")
        strings = [entity for row in native_rows for entity in row["extracted_entities"]]
        openie = {"docs": native_rows,
                  "avg_ent_chars": round(sum(map(len, strings)) / len(strings), 4),
                  "avg_ent_words": round(sum(len(x.split()) for x in strings) / len(strings), 4)}
        index_dir = output / "clean_indexes" / dataset
        index_dir.mkdir()
        openie_path = index_dir / "openie_results_ner_gpt-4o-mini.json"
        openie_path.write_text(json.dumps(openie, ensure_ascii=False) + "\n")
        new_manifest[dataset] = dict(original_manifest[dataset],
                                     corpus_path=str(corpus_path),
                                     corpus_sha256=sha_file(corpus_path),
                                     corpus_docs=len(retained),
                                     corpus_bytes=corpus_path.stat().st_size,
                                     gold_mapping_path=str(gold_path),
                                     gold_mapping_sha256=sha_file(gold_path),
                                     qid_count=len(retained_gold),
                                     index_status="PREPARED_SKIP9_NOT_BUILT",
                                     derived_from_corpus_sha256=sha_file(source_corpus_path))
        old_preparation[dataset] = dict(old_preparation[dataset],
                                        target_path=str(openie_path),
                                        target_sha256_before_native_index=sha_file(openie_path),
                                        reused_exact_passage_records=len(native_rows),
                                        planned_corpus_documents=len(retained),
                                        remaining_new_documents=0,
                                        index_status="PREPARED_SKIP9_NOT_BUILT")
        branch["datasets"][dataset] = {
            "source_docs": len(corpus), "retained_docs": len(retained),
            "excluded_docs": len(skip_indices),
            "excluded_chunk_ids": sorted(skip_ids),
            "excluded_source_doc_indices": sorted(skip_indices),
            "source_pool_questions": sum(x["dataset"] == dataset for x in original_pool),
            "excluded_gold_qids": sorted(excluded_here),
            "retained_gold_qids": len(retained_gold),
            "native_openie_rows": len(native_rows),
            "native_openie_sha256": sha_file(openie_path),
            "corpus_sha256": sha_file(corpus_path)}
    pool = [row for row in original_pool if (row["dataset"], row["qid"]) not in excluded_qids]
    pool_path = output / "clean_prebaseline_pool.jsonl"
    save_jsonl(pool_path, pool)
    pool_manifest = json.loads((source / "clean_prebaseline_manifest.json").read_text())
    pool_manifest.update(status="DERIVED_SKIP9_BEFORE_CLEAN",
                         pool_file=str(pool_path),
                         pool_file_sha256=sha_file(pool_path),
                         pool_sizes={d: sum(r["dataset"] == d for r in pool) for d in ("2wiki", "musique")},
                         derived_from_pool_sha256=sha_file(source / "clean_prebaseline_pool.jsonl"),
                         excluded_gold_qids={d: branch["datasets"][d]["excluded_gold_qids"] for d in ("2wiki", "musique")})
    write_json(output / "clean_prebaseline_manifest.json", pool_manifest)
    write_json(output / "materialized_clean_corpus_manifest.json", new_manifest)
    write_json(output / "native_clean_preparation.json", old_preparation)
    auth = dict(original_auth,
                source="User authorized skipping nine provider-blocked documents for a new independent baseline",
                pool_sha256=sha_file(pool_path),
                clean_corpus_sha256={d: new_manifest[d]["corpus_sha256"] for d in ("2wiki", "musique")},
                derived_from_authorization_sha256=sha_file(source / "clean_authorization.json"),
                scope="Independent reduced-corpus Clean baseline only; updated conditions must use the exact same exclusions")
    write_json(output / "clean_authorization.json", auth)
    for dataset in ("2wiki", "musique"):
        shutil.copy2(source / f"{dataset}_full_pool_audit.csv", output / f"{dataset}_full_pool_audit.csv")
        (output / f"{dataset}_selected_300.jsonl").touch()
    with (source / "gold_document_mapping.csv").open(newline="") as handle:
        mapping = list(csv.DictReader(handle))
    filtered = [row for row in mapping if (row["dataset"], row["qid"]) not in excluded_qids]
    with (output / "gold_document_mapping.csv").open("w", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=list(mapping[0]))
        writer.writeheader()
        writer.writerows(filtered)
    branch["source_pool_sha256"] = sha_file(source / "clean_prebaseline_pool.jsonl")
    branch["new_pool_sha256"] = sha_file(pool_path)
    branch["retained_pool_questions"] = len(pool)
    branch["excluded_gold_question_count"] = len(excluded_qids)
    write_json(output / "skip9_branch_manifest.json", branch)
    return branch


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("source", type=Path)
    parser.add_argument("mixed", type=Path)
    parser.add_argument("output", type=Path)
    args = parser.parse_args()
    result = build(args.source, args.mixed, args.output)
    print(json.dumps({"output": str(args.output.resolve()), "status": result["status"],
                      "excluded_gold_question_count": result["excluded_gold_question_count"],
                      "datasets": result["datasets"]}, ensure_ascii=False))
