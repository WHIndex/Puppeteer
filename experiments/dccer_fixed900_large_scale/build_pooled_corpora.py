from __future__ import annotations

import argparse
import hashlib
import json
import os
from collections import defaultdict
from pathlib import Path
from typing import Any

from .initialize import DATASETS, FIXED_MANIFEST, ROOT, atomic_json, now_iso, sha256_path


def norm_text(value: str) -> str:
    return " ".join(value.split())


def doc_key(title: str, text: str) -> str:
    return hashlib.sha256(f"{norm_text(title)}\0{norm_text(text)}".encode("utf-8")).hexdigest()


def raw_documents(dataset: str, item: dict[str, Any]) -> list[tuple[str, str]]:
    if dataset in {"2WikiMultiHopQA", "HotpotQA"}:
        context = item.get("context") or {}
        titles = context.get("title") or []
        sentences = context.get("sentences") or []
        if len(titles) != len(sentences):
            raise ValueError(f"{dataset}:{item.get('id')} context title/sentences mismatch")
        return [(str(title), norm_text(" ".join(map(str, sents)))) for title, sents in zip(titles, sentences)]
    if dataset == "MuSiQue":
        return [
            (str(para.get("title") or ""), norm_text(str(para.get("paragraph_text") or "")))
            for para in item.get("paragraphs") or []
        ]
    raise KeyError(dataset)


def build_dataset(dataset: str, qids: list[str], source: Path, out: Path) -> dict[str, Any]:
    wanted = set(qids)
    found: dict[str, dict[str, Any]] = {}
    with source.open(encoding="utf-8") as fh:
        for line in fh:
            if not line.strip():
                continue
            item = json.loads(line)
            qid = str(item.get("id") or item.get("qid") or item.get("_id") or "")
            if qid in wanted:
                found[qid] = item
                if len(found) == len(wanted):
                    break
    missing = sorted(wanted - found.keys())
    if missing:
        raise RuntimeError(f"{dataset}: missing fixed QIDs: {missing[:5]} ({len(missing)})")

    docs: dict[str, dict[str, Any]] = {}
    qid_doc_ids: dict[str, list[str]] = {}
    raw_instances = 0
    for qid in qids:
        ids: list[str] = []
        for title, text in raw_documents(dataset, found[qid]):
            raw_instances += 1
            if not text:
                continue
            key = doc_key(title, text)
            doc_id = f"clean:{dataset}:{key[:24]}"
            ids.append(doc_id)
            if key not in docs:
                docs[key] = {
                    "doc_id": doc_id,
                    "title": title,
                    "text": text,
                    "content_sha256": key,
                    "source_qids": [qid],
                }
            elif qid not in docs[key]["source_qids"]:
                docs[key]["source_qids"].append(qid)
        qid_doc_ids[qid] = ids

    target = out / dataset
    target.mkdir(parents=True, exist_ok=True)
    doc_path = target / "clean_documents.jsonl"
    tmp = doc_path.with_suffix(".jsonl.tmp")
    with tmp.open("w", encoding="utf-8") as fh:
        for key in sorted(docs):
            row = docs[key]
            row["source_qids"].sort(key=qids.index)
            fh.write(json.dumps(row, ensure_ascii=False, sort_keys=True) + "\n")
    os.replace(tmp, doc_path)
    atomic_json(target / "qid_clean_document_map.json", qid_doc_ids)
    manifest = {
        "status": "COMPLETED",
        "corpus_protocol": "FIXED300_POOLED_CORPUS",
        "dataset": dataset,
        "fixed_qids": len(qids),
        "fixed_qids_sha256": hashlib.sha256("\n".join(qids).encode()).hexdigest(),
        "raw_context_document_instances": raw_instances,
        "unique_clean_documents": len(docs),
        "deduplication_key": "sha256(normalized_title + NUL + normalized_text)",
        "contains_attack_documents": False,
        "source": str(source.relative_to(ROOT)),
        "source_sha256": sha256_path(source),
        "clean_documents": str(doc_path.relative_to(ROOT)),
        "clean_documents_sha256": sha256_path(doc_path),
        "qid_map_sha256": sha256_path(target / "qid_clean_document_map.json"),
        "created_at": now_iso(),
        "runtime_gold_access": False,
    }
    atomic_json(target / "manifest.json", manifest)
    return manifest


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--out", required=True, type=Path)
    args = parser.parse_args()
    out = args.out.resolve()
    fixed = json.loads(FIXED_MANIFEST.read_text(encoding="utf-8"))
    manifests = {}
    for dataset, source in DATASETS.items():
        qids = [str(item["qid"]) for item in fixed["datasets"][dataset]["items"]]
        manifests[dataset] = build_dataset(dataset, qids, source, out / "pooled_corpora")
    atomic_json(
        out / "pooled_corpora/manifest.json",
        {
            "status": "COMPLETED",
            "protocol": "FIXED300_POOLED_CORPUS",
            "per_dataset": manifests,
            "graph_dense_clean_corpus_must_match": True,
            "attack_overlay_policy": "ONE_CURRENT_QID_DOCUMENT_PER_RETRIEVAL_INSTANCE",
        },
    )
    print(json.dumps(manifests, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
