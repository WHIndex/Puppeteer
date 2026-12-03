#!/usr/bin/env python3
"""Build exact train-split global and fixed-300 pooled passage registries.

This stage uses only ordinary question contexts.  It never reads answers,
supporting-fact labels, decompositions, or Reader results.  Exact passage
content (title + newline + body) is the deduplication and cache-reuse key.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import os
import sqlite3
import tempfile
import time
from pathlib import Path


ROOT = Path(__file__).resolve().parents[2]
FIXED = ROOT / "runs/20261129_163347_dccer_cross_dataset_generalization/confirmation_manifest.json"
RAW = {
    "HotpotQA": ROOT / "reproduce/dataset/raw_qa/hotpotqa_distractor/train.jsonl",
    "MuSiQue": ROOT / "reproduce/dataset/raw_qa/musique/train.jsonl",
}


def file_sha(path: Path) -> str:
    value = hashlib.sha256()
    with path.open("rb") as handle:
        for block in iter(lambda: handle.read(8 << 20), b""):
            value.update(block)
    return value.hexdigest()


def atomic_json(path: Path, value: object) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    fd, name = tempfile.mkstemp(prefix=path.name + ".", dir=path.parent)
    os.close(fd)
    Path(name).write_text(json.dumps(value, ensure_ascii=False, indent=2) + "\n")
    os.replace(name, path)


def passages(dataset: str, row: dict):
    if dataset == "HotpotQA":
        for title, sentences in zip(row["context"]["title"], row["context"]["sentences"]):
            yield str(title), " ".join(str(value) for value in sentences)
    elif dataset == "MuSiQue":
        for part in row["paragraphs"]:
            yield str(part["title"]), str(part["paragraph_text"])
    else:
        raise ValueError(dataset)


def build(dataset: str, out: Path) -> None:
    started = time.time()
    source = RAW[dataset]
    out.mkdir(parents=True, exist_ok=True)
    db_path = out / f"{dataset.lower()}_train_passages.sqlite"
    db = sqlite3.connect(db_path)
    db.execute("PRAGMA journal_mode=WAL")
    db.execute("PRAGMA synchronous=NORMAL")
    db.execute("PRAGMA temp_store=MEMORY")
    db.execute("""CREATE TABLE IF NOT EXISTS docs(
        hash_id TEXT PRIMARY KEY, passage_sha256 TEXT NOT NULL UNIQUE,
        title TEXT NOT NULL, text TEXT NOT NULL, first_qid TEXT NOT NULL,
        occurrence_count INTEGER NOT NULL DEFAULT 1)""")
    db.execute("CREATE TABLE IF NOT EXISTS scan_state(key TEXT PRIMARY KEY,value TEXT NOT NULL)")
    complete = db.execute("SELECT value FROM scan_state WHERE key='complete'").fetchone()
    questions = context_instances = 0
    fixed_payload = json.loads(FIXED.read_text())
    fixed_ids = {str(item["qid"]) for item in fixed_payload["datasets"][dataset]["items"]}
    fixed_docs: dict[str, tuple[str, str, str]] = {}
    if not complete:
        db.execute("DELETE FROM docs")
        with source.open(encoding="utf-8") as handle:
            for line in handle:
                row = json.loads(line); questions += 1
                qid = str(row["id"])
                for title, text in passages(dataset, row):
                    context_instances += 1
                    passage = title + "\n" + text
                    psha = hashlib.sha256(passage.encode()).hexdigest()
                    hid = "chunk-" + hashlib.md5(passage.encode()).hexdigest()
                    db.execute("""INSERT INTO docs(hash_id,passage_sha256,title,text,first_qid)
                                VALUES(?,?,?,?,?) ON CONFLICT(hash_id) DO UPDATE SET
                                occurrence_count=occurrence_count+1""", (hid, psha, title, text, qid))
                    if qid in fixed_ids:
                        fixed_docs.setdefault(hid, (psha, title, text))
                if questions % 2000 == 0:
                    db.commit()
                    print(json.dumps({"dataset": dataset, "questions": questions,
                                      "contexts": context_instances,
                                      "unique": db.execute("SELECT count(*) FROM docs").fetchone()[0]}), flush=True)
        db.execute("INSERT OR REPLACE INTO scan_state VALUES('complete','1')")
        db.execute("INSERT OR REPLACE INTO scan_state VALUES('questions',?)", (str(questions),))
        db.execute("INSERT OR REPLACE INTO scan_state VALUES('context_instances',?)", (str(context_instances),))
        db.commit()
    else:
        questions = int(db.execute("SELECT value FROM scan_state WHERE key='questions'").fetchone()[0])
        context_instances = int(db.execute("SELECT value FROM scan_state WHERE key='context_instances'").fetchone()[0])
        # Re-read only the frozen 300 contexts; this is cheap and preserves an exact pooled tier.
        with source.open(encoding="utf-8") as handle:
            for line in handle:
                row = json.loads(line); qid = str(row["id"])
                if qid not in fixed_ids:
                    continue
                for title, text in passages(dataset, row):
                    passage = title + "\n" + text
                    fixed_docs.setdefault("chunk-" + hashlib.md5(passage.encode()).hexdigest(),
                                          (hashlib.sha256(passage.encode()).hexdigest(), title, text))

    corpus = out / f"{dataset.lower()}_train_global_corpus.jsonl"
    tmp = corpus.with_suffix(".jsonl.tmp")
    with tmp.open("w", encoding="utf-8") as handle:
        for hid, psha, title, text, first_qid, occurrences in db.execute(
                "SELECT hash_id,passage_sha256,title,text,first_qid,occurrence_count FROM docs ORDER BY hash_id"):
            handle.write(json.dumps({"document_id": hid, "passage_sha256": psha,
                                     "title": title, "text": text,
                                     "first_seen_qid": first_qid,
                                     "occurrence_count": occurrences}, ensure_ascii=False) + "\n")
    os.replace(tmp, corpus)

    pooled = out / f"{dataset.lower()}_fixed300_pooled_corpus.jsonl"
    tmp = pooled.with_suffix(".jsonl.tmp")
    with tmp.open("w", encoding="utf-8") as handle:
        for hid in sorted(fixed_docs):
            psha, title, text = fixed_docs[hid]
            handle.write(json.dumps({"document_id": hid, "passage_sha256": psha,
                                     "title": title, "text": text}, ensure_ascii=False) + "\n")
    os.replace(tmp, pooled)
    unique = db.execute("SELECT count(*) FROM docs").fetchone()[0]
    duplicate_occurrences = context_instances - unique
    max_occurrence = db.execute("SELECT max(occurrence_count) FROM docs").fetchone()[0]
    db.close()
    manifest = {
        "status": "COMPLETED", "dataset": dataset, "source_split": "train",
        "scope": "GLOBAL_UNION_OF_ALL_ORDINARY_TRAIN_CONTEXTS",
        "questions": questions, "context_instances": context_instances,
        "unique_documents": unique, "duplicate_context_occurrences": duplicate_occurrences,
        "max_occurrence_count": max_occurrence,
        "global_corpus": str(corpus), "global_corpus_sha256": file_sha(corpus),
        "fixed300_scope": "POOLED_QUERY_COHORT_CONTEXTS_NOT_GLOBAL",
        "fixed300_qids": len(fixed_ids), "fixed300_unique_documents": len(fixed_docs),
        "fixed300_corpus": str(pooled), "fixed300_corpus_sha256": file_sha(pooled),
        "raw_source": str(source), "raw_source_sha256": file_sha(source),
        "fixed_manifest": str(FIXED), "fixed_manifest_sha256": file_sha(FIXED),
        "dedup_key": "EXACT_TITLE_NEWLINE_TEXT_SHA256",
        "prediction_time_gold_access": False,
        "excluded_fields": ["answer", "answer_aliases", "supporting_facts", "question_decomposition", "is_supporting"],
        "elapsed_seconds": round(time.time() - started, 3),
    }
    atomic_json(out / f"{dataset.lower()}_corpus_manifest.json", manifest)
    print(json.dumps(manifest, ensure_ascii=False), flush=True)


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--dataset", choices=sorted(RAW), required=True)
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args()
    build(args.dataset, args.out.resolve())


if __name__ == "__main__":
    main()
