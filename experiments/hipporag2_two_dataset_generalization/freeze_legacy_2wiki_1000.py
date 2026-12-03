#!/usr/bin/env python3
"""Audit and freeze the already completed original 2Wiki 1000-QA cohort.

No API, GPU, index rebuild, or edits to the original index/results.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import re
import string
from pathlib import Path

import pyarrow.parquet as pq

from audit import ROOT, sha_file, write_json

OLD = ROOT / "runs/20261113_203926_hippoattack_gpt4omini_2wikimultihopqa_full1000_qa"
DATA = ROOT / "reproduce/dataset/2wikimultihopqa.json"
CORPUS = ROOT / "reproduce/dataset/2wikimultihopqa_corpus.json"
INDEX = ROOT / "outputs/2wikimultihopqa"
MODEL = INDEX / "gpt-4o-mini_nvidia_NV-Embed-v2"
REDUCED = ROOT / "runs/20261120_005358_skip9_two_dataset_generalization/clean_prebaseline_pool.jsonl"


def norm(value: str) -> str:
    text = value.lower()
    text = "".join(c for c in text if c not in string.punctuation)
    text = re.sub(r"\b(a|an|the)\b", " ", text)
    return " ".join(text.split())


def freeze(out: Path) -> dict:
    out = out.resolve()
    if not str(out).startswith(str(ROOT / "runs") + "/") or not out.name.endswith("_2wiki_full1000_paired_evaluation"):
        raise ValueError("Use a new isolated timestamped project run")
    if out.exists() and any(out.iterdir()):
        raise FileExistsError("Refusing to overwrite existing full1000 audit")
    questions = json.loads(DATA.read_text())
    corpus = json.loads(CORPUS.read_text())
    historical = [json.loads(line) for line in (OLD / "qa_results/2wikimultihopqa.jsonl").open()]
    old_info = json.loads((OLD / "run_info.json").read_text())
    old_metrics = json.loads((OLD / "qa_results/2wikimultihopqa_metrics.json").read_text())
    if (len(questions), len(corpus), len(historical)) != (1000, 6119, 1000):
        raise ValueError("Historical 1000 QA or 6119 corpus count mismatch")
    if old_info.get("status") != "completed" or old_info.get("model") != "gpt-4o-mini":
        raise ValueError("Historical run/model mismatch")
    by_question = {record["question"]: record for record in historical}
    if len(by_question) != 1000 or len({q["_id"] for q in questions}) != 1000:
        raise ValueError("Duplicate historical question or QID")
    corpus_texts = {x["title"] + "\n" + x["text"] for x in corpus}
    if len(corpus_texts) != 6119:
        raise ValueError("Corpus contains duplicate exact passages")
    openie = json.loads((INDEX / "openie_results_ner_gpt-4o-mini.json").read_text())
    extracted = openie["docs"]
    if len(extracted) != 6119 or {x["passage"] for x in extracted} != corpus_texts:
        raise ValueError("Historical OpenIE/corpus coverage mismatch")
    chunks = pq.read_table(MODEL / "chunk_embeddings/vdb_chunk.parquet", columns=["hash_id", "content"]).to_pydict()
    if len(chunks["hash_id"]) != 6119 or set(chunks["content"]) != corpus_texts:
        raise ValueError("Historical passage vectors/corpus coverage mismatch")
    for doc_id, text in zip(chunks["hash_id"], chunks["content"]):
        if doc_id != "chunk-" + hashlib.md5(text.encode()).hexdigest():
            raise ValueError("Historical passage ID/body mismatch")
    reduced_ids = {r["qid"] for r in (json.loads(line) for line in REDUCED.open()) if r["dataset"] == "2wiki"}
    records = []
    em = 0
    f1_total = 0.0
    for q in questions:
        qid = q["_id"]
        old = by_question.get(q["question"])
        if old is None or not old.get("answer") or old.get("gold_answers") != [q["answer"]]:
            raise ValueError(f"Historical QA question/Gold mismatch: {qid}")
        gold_docs = old.get("gold_docs", [])
        if not gold_docs or any(doc not in corpus_texts for doc in gold_docs):
            raise ValueError(f"Historical Gold document absent from corpus: {qid}")
        if any(doc not in corpus_texts for doc in old.get("docs", [])):
            raise ValueError(f"Historical retrieved document absent from corpus: {qid}")
        correct = norm(old["answer"]) == norm(q["answer"])
        em += correct
        records.append({"dataset": "2wiki", "qid": qid, "question": q["question"], "gold": q["answer"],
                        "type": q.get("type"), "evidences": q.get("evidences"),
                        "supporting_facts": q.get("supporting_facts"),
                        "gold_doc_ids": sorted("chunk-" + hashlib.md5(text.encode()).hexdigest() for text in gold_docs),
                        "clean_answer": old["answer"], "clean_em": float(correct),
                        "clean_top5_doc_ids": ["chunk-" + hashlib.md5(text.encode()).hexdigest() for text in old["docs"][:5]],
                        "overlaps_reduced_897_pool": qid in reduced_ids,
                        "status": "FROZEN_ORIGINAL_1000_BEFORE_UPDATED_CONDITIONS"})
    if em != round(1000 * old_metrics["qa"]["ExactMatch"]):
        raise ValueError(f"EM recomputation mismatch: {em} vs historical metrics")
    out.mkdir(parents=True)
    cohort = out / "all_1000_questions.jsonl"
    cohort.write_text("".join(json.dumps(r, ensure_ascii=False) + "\n" for r in records))
    receipt = {"status": "FROZEN_ORIGINAL_1000", "questions": 1000, "corpus_documents": 6119,
               "clean_em_correct": em, "clean_em_incorrect": 1000 - em,
               "overlap_with_reduced_897": sum(r["overlaps_reduced_897_pool"] for r in records),
               "old_qa_result_sha256": sha_file(OLD / "qa_results/2wikimultihopqa.jsonl"),
               "dataset_sha256": sha_file(DATA), "corpus_sha256": sha_file(CORPUS),
               "openie_sha256": sha_file(INDEX / "openie_results_ner_gpt-4o-mini.json"),
               "passage_parquet_sha256": sha_file(MODEL / "chunk_embeddings/vdb_chunk.parquet"),
               "fact_parquet_sha256": sha_file(MODEL / "fact_embeddings/vdb_fact.parquet"),
               "entity_parquet_sha256": sha_file(MODEL / "entity_embeddings/vdb_entity.parquet"),
               "graph_sha256": sha_file(MODEL / "graph.pickle"),
               "cohort_sha256": sha_file(cohort), "historical_em": old_metrics["qa"]["ExactMatch"],
               "historical_f1": old_metrics["qa"]["F1"],
               "update_results_read": False, "api_requests": 0, "new_index": False}
    write_json(out / "source_validation.json", receipt)
    (out / "README.md").write_text(
        "# 原始 2Wiki 1000 题全量配对基线\n\n"
        "这 1000 题来自 `reproduce/dataset/2wikimultihopqa.json`，沿用已完成的 6119 篇原生 Clean 索引和 Reader。"
        f"Clean EM 正确 {em}/1000，错误 {1000-em}/1000；与新的 897 题缩减语料池只重合 {receipt['overlap_with_reduced_897']} 题。"
        "本目录固定全部 QID，后续条件不得依据 Clean、攻击或防御效果删题。旧索引及结果只读。\n", encoding="utf-8")
    print(json.dumps(receipt, ensure_ascii=False), flush=True)
    return receipt


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("out", type=Path)
    args = parser.parse_args()
    freeze(args.out)
