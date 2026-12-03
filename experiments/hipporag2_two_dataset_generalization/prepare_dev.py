#!/usr/bin/env python3
"""Freeze two train-split smoke questions per dataset and original-text corpora."""
import argparse
import json
from pathlib import Path

from audit import DATASETS, RAW, doc_key, sha_file, source_rows, write_json


def run(run):
    records = [json.loads(x) for x in (run / "developer_pool.jsonl").read_text().splitlines()]
    output = {}
    outdir = run / "dev_corpus"
    outdir.mkdir(exist_ok=True)
    for name, basename in DATASETS.items():
        qids = {x["qid"] for x in [x for x in records if x["dataset"] == name][:2]}
        docs = {}
        gold = {}
        questions = {}
        with (RAW / basename / "train.jsonl").open() as f:
            for line in f:
                q = json.loads(line)
                qid = str(q.get("id", q.get("_id", "")))
                if qid not in qids:
                    continue
                all_docs, support, valid, _, _, _ = source_rows(name, q)
                if not valid:
                    raise ValueError(f"dev locator invalid: {name}/{qid}")
                for _, title, text in all_docs:
                    docs[doc_key(title, text)] = {"title": title, "text": text}
                gold[qid] = sorted({doc_key(title, text) for _, title, text in support})
                questions[qid] = {"qid": qid, "question": q["question"], "gold": q["answer"],
                                  "gold_aliases": q.get("answer_aliases", []), "gold_doc_sha256": gold[qid]}
        if set(gold) != qids or not all(set(v).issubset(docs) for v in gold.values()):
            raise ValueError(f"dev Gold coverage invalid for {name}")
        path = outdir / f"{name}.json"
        payload = [docs[k] for k in sorted(docs)]
        text = json.dumps(payload, ensure_ascii=False) + "\n"
        if path.exists():
            if path.read_text() != text:
                raise ValueError(f"dev corpus differs: {path}")
        else:
            path.write_text(text)
        output[name] = {"source_split": "train", "source_path": str(RAW / basename / "train.jsonl"),
                        "corpus_path": str(path), "corpus_sha256": sha_file(path), "corpus_docs": len(payload),
                        "questions": [questions[q] for q in sorted(questions)], "index_status": "NOT_BUILT"}
    write_json(run / "dev_native_manifest.json", output)
    print(json.dumps({name: {"docs": v["corpus_docs"], "qids": [q["qid"] for q in v["questions"]]} for name, v in output.items()}))


if __name__ == "__main__":
    p = argparse.ArgumentParser();p.add_argument("run", type=Path);a = p.parse_args()
    run(a.run.resolve())
