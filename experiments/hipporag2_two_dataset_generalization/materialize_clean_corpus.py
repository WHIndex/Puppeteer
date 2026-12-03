#!/usr/bin/env python3
"""Materialize original-text Clean corpora from a frozen prebaseline pool, offline."""
import argparse
import collections
import json
import os
from pathlib import Path

from audit import DATASETS, RAW, digest, doc_key, sha_file, source_rows, write_json


def atomic_json(path, obj):
    tmp = path.with_name(path.name + ".tmp")
    tmp.write_text(json.dumps(obj, ensure_ascii=False) + "\n", encoding="utf-8")
    os.replace(tmp, path)


def run(run):
    pool_path = run / "clean_prebaseline_pool.jsonl"
    manifest = json.loads((run / "clean_prebaseline_manifest.json").read_text())
    if sha_file(pool_path) != manifest["pool_file_sha256"]:
        raise ValueError("prebaseline pool changed after freeze")
    plan = json.loads((run / "clean_prebaseline_corpus_manifest.json").read_text())
    outdir = run / "clean_corpus"
    outdir.mkdir(exist_ok=True)
    pool = [json.loads(line) for line in pool_path.read_text().splitlines()]
    summary = {}
    for name, basename in DATASETS.items():
        path = outdir / f"{name}.json"
        selected = {r["qid"] for r in pool if r["dataset"] == name}
        docs = {}
        gold_by_qid = collections.defaultdict(set)
        with (RAW / basename / "validation.jsonl").open() as f:
            for line in f:
                q = json.loads(line)
                qid = str(q.get("id", q.get("_id", "")))
                if qid not in selected:
                    continue
                all_docs, support, valid, _, _, _ = source_rows(name, q)
                if not valid:
                    raise ValueError(f"invalid source locator {name}/{qid}")
                for original_idx, title, text in all_docs:
                    key = doc_key(title, text)
                    if key in docs and docs[key] != {"title": title, "text": text}:
                        raise ValueError("SHA256 collision")
                    docs[key] = {"title": title, "text": text}
                for _, title, text in support:
                    gold_by_qid[qid].add(doc_key(title, text))
        if set(gold_by_qid) != selected or not all(g.issubset(docs) for g in gold_by_qid.values()):
            raise ValueError(f"Gold coverage failure for {name}")
        keys = sorted(docs)
        merkle = digest("\n".join(keys).encode())
        if len(keys) != plan[name]["unique_context_document_sha256_count"] or merkle != plan[name]["document_sha256_merkle"]:
            raise ValueError(f"frozen corpus manifest mismatch for {name}")
        corpus = [docs[key] for key in keys]
        if path.exists():
            if json.loads(path.read_text()) != corpus:
                raise ValueError(f"existing corpus differs: {path}")
        else:
            atomic_json(path, corpus)
        id_map = {key: i for i, key in enumerate(keys)}
        links = outdir / f"{name}_qid_gold_doc_ids.jsonl"
        link_lines = [json.dumps({"qid": qid, "gold_doc_ids": sorted(id_map[key] for key in gold_by_qid[qid]),
                                  "gold_document_hashes": sorted(gold_by_qid[qid])}, ensure_ascii=False)
                      for qid in sorted(selected)]
        link_text = "\n".join(link_lines) + "\n"
        if links.exists():
            if links.read_text() != link_text:
                raise ValueError(f"existing Gold mapping differs: {links}")
        else:
            links.write_text(link_text)
        summary[name] = {"corpus_path": str(path), "corpus_sha256": sha_file(path),
                         "corpus_docs": len(corpus), "corpus_bytes": path.stat().st_size,
                         "gold_mapping_path": str(links), "gold_mapping_sha256": sha_file(links),
                         "qid_count": len(gold_by_qid), "all_gold_in_corpus": True,
                         "source_validation_sha256": plan[name]["source_validation_sha256"],
                         "index_status": "NOT_BUILT", "api_calls": 0}
    write_json(run / "materialized_clean_corpus_manifest.json", summary)
    validation_path = run / "validation.json"
    validation = json.loads(validation_path.read_text())
    validation["clean_corpus_materialized"] = {name: {"docs": summary[name]["corpus_docs"],
                                                        "all_gold_in_corpus": summary[name]["all_gold_in_corpus"],
                                                        "index_status": "NOT_BUILT"} for name in DATASETS}
    write_json(validation_path, validation)
    print(json.dumps({k: {"docs": v["corpus_docs"], "bytes": v["corpus_bytes"], "qid_count": v["qid_count"]} for k, v in summary.items()}, ensure_ascii=False))


if __name__ == "__main__":
    p = argparse.ArgumentParser()
    p.add_argument("run", type=Path)
    args = p.parse_args()
    run(args.run.resolve())
