#!/usr/bin/env python3
"""Freeze one common technically evaluable corpus after all native OpenIE calls.

The original corpus and both old indexes remain read only.  A failed original
passage is removed from every future condition; affected Gold QIDs are listed.
"""
from __future__ import annotations

import csv
import json
import os
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "experiments/hipporag2_two_dataset_generalization"))
from audit import RAW, DATASETS, doc_key, sha_file, source_rows, write_json  # noqa: E402
from native_clean import MODEL_DIR, md5_doc  # noqa: E402
from full_openie import frozen  # noqa: E402


def prepare(run: Path, dataset: str):
    source = run / "openie" / dataset / "merged_native.json"
    receipt = json.loads((run / "openie" / dataset / "merge_manifest.json").read_text())
    if sha_file(source) != receipt["merged_sha256"]:
        raise ValueError("Merged native OpenIE checksum mismatch")
    passage_status = json.loads((run / f"passage_status_{dataset}.json").read_text())
    if passage_status.get("phase") != "COMPLETE":
        raise ValueError("Full passage vector checkpoint is incomplete")
    manifest, original_passages = frozen(run, dataset)
    failed_ids = {x["idx"] for x in receipt["failed_passages"]}
    if len(failed_ids) != receipt["technical_failed"]:
        raise ValueError("Duplicate failed passage IDs")
    original_docs = json.loads(Path(manifest["corpus_path"]).read_text())
    effective = [doc for doc in original_docs if md5_doc(doc["title"] + "\n" + doc["text"]) not in failed_ids]
    effective_passages = [doc["title"] + "\n" + doc["text"] for doc in effective]
    rows = json.loads(source.read_text())["docs"]
    by_passage = {row["passage"]: row for row in rows}
    if len(rows) != len(by_passage) or set(by_passage) != set(effective_passages):
        raise ValueError("Native OpenIE and technical corpus mismatch")
    with (run / "eligibility_v2/full_qa_eligibility.csv").open(newline="") as handle:
        eligible = {r["qid"]: r for r in csv.DictReader(handle) if r["dataset"] == dataset}
    raw_path = RAW / DATASETS[dataset] / "validation.jsonl"
    if sha_file(raw_path) != manifest["raw_sha256"]:
        raise ValueError("Raw validation changed")
    questions, technical = [], []
    for q in (json.loads(line) for line in raw_path.open()):
        qid = str(q.get("id", q.get("_id")))
        if eligible[qid]["eligible_structural"] != "True":
            continue
        _, supports, valid, _, _, _ = source_rows(dataset, q)
        if not valid:
            raise ValueError("Prior structural support locator became invalid")
        gold_ids = sorted({md5_doc(title + "\n" + text) for _, title, text in supports})
        missing = sorted(set(gold_ids) & failed_ids)
        if missing:
            technical.append({"qid": qid, "dataset": dataset,
                              "reason": "GOLD_ORIGINAL_OPENIE_FAILED", "failed_gold_ids": ";".join(missing)})
            continue
        questions.append({"qid": qid, "question": q["question"], "gold": q["answer"],
                          "gold_aliases": q.get("answer_aliases", []),
                          "gold_doc_ids": gold_ids,
                          "source_component_proxy_id": eligible[qid]["source_component_proxy_id"],
                          "historical_exposure": eligible[qid]["explicit_prior_exposure"]})
    if len(questions) + len(technical) != manifest["qa_structural"]:
        raise ValueError("Evaluable QID coverage mismatch")
    vector_path = run / "clean_indexes" / dataset / MODEL_DIR / "chunk_embeddings/vdb_chunk.parquet"
    if sha_file(vector_path) != passage_status["final_vector_sha256"]:
        raise ValueError("Passage checkpoint changed")
    index_openie = run / "clean_indexes" / dataset / "openie_results_ner_gpt-4o-mini.json"
    if index_openie.exists():
        raise FileExistsError("Native index OpenIE file already exists")
    alias_path = run / f"{dataset}_full_pool_audit.csv"
    if alias_path.exists():
        raise FileExistsError(alias_path)
    out_dir = run / "clean_inputs" / dataset
    if out_dir.exists() and any(out_dir.iterdir()):
        raise FileExistsError("Technical Clean inputs already frozen")
    out_dir.mkdir(parents=True)
    corpus_path = out_dir / "effective_corpus.json"
    q_path = out_dir / "questions.jsonl"
    corpus_path.write_text(json.dumps(effective, ensure_ascii=False) + "\n")
    q_path.write_text("".join(json.dumps(q, ensure_ascii=False) + "\n" for q in questions))
    with (out_dir / "technical_exclusions.csv").open("w", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=("qid", "dataset", "reason", "failed_gold_ids"))
        writer.writeheader()
        writer.writerows(technical)
    # The old native QA adapter reads aliases from a small dataset CSV.
    with alias_path.open("w", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=("qid", "answer_aliases_json"))
        writer.writeheader()
        writer.writerows({"qid": q["qid"], "answer_aliases_json": json.dumps(q["gold_aliases"])} for q in questions)
    if failed_ids:
        import pandas as pd
        frame = pd.read_parquet(vector_path)
        remaining = frame[~frame["hash_id"].isin(failed_ids)]
        if len(remaining) != len(effective_passages):
            raise ValueError("Passage vectors do not match technical corpus")
        pending = vector_path.with_suffix(".parquet.technical_pending")
        if pending.exists():
            raise FileExistsError(pending)
        remaining.to_parquet(pending, index=False)
        os.replace(pending, vector_path)
    # The merged file contains precisely the effective corpus after failures.
    index_openie.write_bytes(source.read_bytes())
    result = {"phase": "CLEAN_INPUTS_FROZEN", "dataset": dataset,
              "original_candidates": manifest["qa_structural"],
              "technical_excluded_qids": len(technical), "evaluable_qids": len(questions),
              "original_corpus_documents": len(original_passages),
              "technical_failed_documents": len(failed_ids),
              "effective_corpus_documents": len(effective_passages),
              "effective_corpus_sha256": sha_file(corpus_path),
              "questions_sha256": sha_file(q_path),
              "vector_sha256": sha_file(vector_path), "index_openie_sha256": sha_file(index_openie),
              "all_conditions_must_use_effective_corpus": True}
    write_json(out_dir / "manifest.json", result)
    return result


if __name__ == "__main__":
    import argparse
    p = argparse.ArgumentParser()
    p.add_argument("run", type=Path)
    p.add_argument("--dataset", choices=("2wiki", "musique"), required=True)
    a = p.parse_args()
    print(json.dumps(prepare(a.run.resolve(), a.dataset), ensure_ascii=False))
