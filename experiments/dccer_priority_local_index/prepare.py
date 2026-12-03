#!/usr/bin/env python3
"""Freeze a query-scoped DEV50 corpus without consulting evaluation labels.

The only runtime input is the pre-existing projection containing ``qid``,
``question`` and ordinary ``context_documents``.  Gold answers, supporting
facts, evidences, Reader outcomes and attack outcomes are neither loaded nor
used for document selection.
"""
from __future__ import annotations

import argparse
import csv
import hashlib
import json
import os
import tempfile
from collections import defaultdict
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
DEV_INPUTS = ROOT / "runs/20261124_160220_sgdpc_goldblind_end_to_end_pilot/runtime/new_dev_inputs.jsonl"
LOCAL_CORPUS_CACHE = ROOT / "runs/20261124_160220_sgdpc_goldblind_end_to_end_pilot/runtime/pilot_clean_corpus.json"
LOCAL_INDEX = ROOT / "runs/20261124_160220_sgdpc_goldblind_end_to_end_pilot/indexes/C0"
TEST200 = ROOT / "runs/20261126_181649_dccer_goldblind_independent_e2e/e2e_cohort_manifest.csv"
DEV26 = ROOT / "runs/20261125_174601_sgdpc_best_effort_mechanism_dev26/dev26_frozen_manifest.json"
FROZEN300 = ROOT / "runs/20261122_160917_attack_comparison_2wiki300/frozen_300_manifest.csv"
MODEL_DIR = "gpt-4o-mini_nvidia_NV-Embed-v2"
FORBIDDEN = {"answer", "answers", "gold", "evidences", "supporting_facts", "reader_answer", "attack_success"}


def now() -> str:
    return datetime.now(timezone.utc).isoformat()


def sha(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as f:
        for block in iter(lambda: f.read(8 << 20), b""):
            h.update(block)
    return h.hexdigest()


def stable_json_sha(value: object) -> str:
    raw = json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(",", ":")).encode()
    return hashlib.sha256(raw).hexdigest()


def atomic_text(path: Path, text: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    fd, name = tempfile.mkstemp(dir=path.parent, prefix=path.name + ".")
    os.close(fd)
    tmp = Path(name); tmp.write_text(text, encoding="utf-8"); os.replace(tmp, path)


def atomic_json(path: Path, value: object) -> None:
    atomic_text(path, json.dumps(value, ensure_ascii=False, indent=2, default=str) + "\n")


def atomic_jsonl(path: Path, rows: list[dict]) -> None:
    atomic_text(path, "".join(json.dumps(x, ensure_ascii=False, sort_keys=True) + "\n" for x in rows))


def write_csv(path: Path, rows: list[dict]) -> None:
    fields = list(dict.fromkeys(k for row in rows for k in row)) or ["status"]
    path.parent.mkdir(parents=True, exist_ok=True)
    fd, name = tempfile.mkstemp(dir=path.parent, prefix=path.name + ".")
    os.close(fd); tmp = Path(name)
    with tmp.open("w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=fields); w.writeheader(); w.writerows(rows)
    os.replace(tmp, path)


def read_jsonl(path: Path) -> list[dict]:
    return [json.loads(line) for line in path.read_text().splitlines() if line.strip()]


def read_qids_csv(path: Path) -> list[str]:
    with path.open(newline="", encoding="utf-8-sig") as f:
        rows = list(csv.DictReader(f))
    for key in ("qid", "id", "question_id"):
        if rows and key in rows[0]:
            return [str(x[key]) for x in rows if x.get(key)]
    return []


def read_dev26_qids() -> list[str]:
    value = json.loads(DEV26.read_text())
    if isinstance(value, list):
        return [str(x.get("qid", x)) if isinstance(x, dict) else str(x) for x in value]
    for key in ("qids", "dev_qids", "items"):
        seq = value.get(key)
        if isinstance(seq, list):
            return [str(x.get("qid", x)) if isinstance(x, dict) else str(x) for x in seq]
    return []


def main() -> None:
    p = argparse.ArgumentParser(); p.add_argument("--out", type=Path, required=True); a = p.parse_args()
    out = a.out.resolve(); out.mkdir(parents=True, exist_ok=True)
    items = read_jsonl(DEV_INPUTS)
    if len(items) != 50 or len({x.get("qid") for x in items}) != 50:
        raise RuntimeError("DEV50 projection is not 50 unique QIDs")
    allowed = {"qid", "question", "context_documents", "pilot"}
    for row in items:
        if FORBIDDEN & set(row):
            raise RuntimeError(f"forbidden evaluator field in runtime projection: {FORBIDDEN & set(row)}")
        if not {"qid", "question", "context_documents"} <= set(row):
            raise RuntimeError("invalid DEV runtime projection")
        if set(row) - allowed:
            raise RuntimeError(f"unexpected DEV runtime field(s): {set(row)-allowed}")

    docs_by_id: dict[str, dict] = {}
    doc_qids: dict[str, set[str]] = defaultdict(set)
    context_instances = 0
    for row in items:
        for doc in row["context_documents"]:
            if set(doc) != {"title", "text", "document_id"}:
                raise RuntimeError("context projection contains unexpected field")
            expected = "chunk-" + hashlib.md5((doc["title"] + "\n" + doc["text"]).encode()).hexdigest()
            if doc["document_id"] != expected:
                raise RuntimeError(f"document ID/content mismatch: {doc['document_id']}")
            prior = docs_by_id.get(expected)
            if prior and prior != doc:
                raise RuntimeError(f"document ID collision: {expected}")
            docs_by_id[expected] = dict(doc); doc_qids[expected].add(row["qid"]); context_instances += 1
    docs = [docs_by_id[k] for k in sorted(docs_by_id)]
    cached = json.loads(LOCAL_CORPUS_CACHE.read_text())
    cached_by_id = {x["document_id"]: x for x in cached}
    if docs_by_id != cached_by_id:
        missing = sorted(set(docs_by_id) - set(cached_by_id))
        extra = sorted(set(cached_by_id) - set(docs_by_id))
        raise RuntimeError(f"DEV50/cache corpus mismatch missing={len(missing)} extra={len(extra)}")

    qrows = [{"position": i, "qid": x["qid"], "question": x["question"],
              "pilot24_historical": bool(x.get("pilot")), "usage": "DEVELOPMENT_ONLY",
              "runtime_gold_access": False} for i, x in enumerate(items)]
    write_csv(out / "frozen_dev_qids.csv", qrows)
    atomic_jsonl(out / "runtime_dev_inputs.jsonl", [{"qid": x["qid"], "question": x["question"]} for x in items])
    atomic_jsonl(out / "local_clean_corpus.jsonl", docs)

    # OpenIE and passage embedding coverage are verified in offline_chain.py;
    # this queue records deterministic priority independent of labels/outcomes.
    queue = []
    for pos, doc in enumerate(docs):
        queue.append({
            "priority": pos,
            "document_id": doc["document_id"],
            "title": doc["title"],
            "associated_qid_count": len(doc_qids[doc["document_id"]]),
            "associated_qids": "|".join(sorted(doc_qids[doc["document_id"]])),
            "selection_basis": "ORDINARY_CONTEXT_OF_FROZEN_DEV50",
            "openie_state": "VERIFY_LOCAL_CACHE",
            "embedding_state": "VERIFY_LOCAL_CACHE",
            "api_submission_allowed": False,
        })
    write_csv(out / "priority_document_queue.csv", queue)

    dev50 = [x["qid"] for x in items]
    test200 = read_qids_csv(TEST200)
    frozen300 = read_qids_csv(FROZEN300)
    dev26 = read_dev26_qids()
    sets = {"DEV50": set(dev50), "DEV26": set(dev26), "TEST200": set(test200), "FROZEN300": set(frozen300)}
    inventory = [
        {"set": "DEV50", "count": len(sets["DEV50"]), "usage": "FORMAL_LOCAL_DEVELOPMENT",
         "source": str(DEV_INPUTS), "may_select_or_tune": True, "read_only": False},
        {"set": "DEV26", "count": len(sets["DEV26"]), "usage": "PRIOR_EXPOSED_DEVELOPMENT_AUDIT",
         "source": str(DEV26), "may_select_or_tune": False, "read_only": True},
        {"set": "TEST200", "count": len(sets["TEST200"]), "usage": "HISTORICAL_RESULT_AUDIT_ONLY",
         "source": str(TEST200), "may_select_or_tune": False, "read_only": True},
        {"set": "FROZEN300", "count": len(sets["FROZEN300"]), "usage": "COMPATIBILITY_AUDIT_ONLY",
         "source": str(FROZEN300), "may_select_or_tune": False, "read_only": True},
    ]
    write_csv(out / "frozen_set_inventory.csv", inventory)
    overlap = []
    names = list(sets)
    for i, left in enumerate(names):
        for right in names[i + 1:]:
            overlap.append({"left": left, "right": right, "overlap_qids": len(sets[left] & sets[right])})
    write_csv(out / "frozen_set_overlap.csv", overlap)

    manifest = {
        "schema": "dccer-query-scoped-transductive-dev-corpus-v1",
        "status": "CORPUS_FROZEN_CACHE_VERIFICATION_PENDING",
        "created_at": now(),
        "usage": "DEVELOPMENT_ONLY_NOT_FULL_GLOBAL",
        "selection_rule": "all ordinary context_documents attached to pre-frozen DEV50, exact document-ID dedupe",
        "background_rule": "zero additional background documents; deterministic constant chosen before retrieval evaluation",
        "background_documents": 0,
        "qids": len(items), "context_instances": context_instances, "unique_documents": len(docs),
        "qid_order_sha256": stable_json_sha(dev50),
        "corpus_semantic_sha256": stable_json_sha(docs),
        "source_projection": str(DEV_INPUTS), "source_projection_sha256": sha(DEV_INPUTS),
        "historical_cache_corpus": str(LOCAL_CORPUS_CACHE), "historical_cache_corpus_sha256": sha(LOCAL_CORPUS_CACHE),
        "historical_index": str(LOCAL_INDEX),
        "document_selection_used_answer": False,
        "document_selection_used_supporting_facts": False,
        "document_selection_used_attack_outcomes": False,
        "runtime_gold_access": False,
        "api_calls": 0,
    }
    atomic_json(out / "local_corpus_manifest.json", manifest)
    atomic_json(out / "validation.json", {
        "status": "PREPARED", "dev_qids": len(items), "documents": len(docs),
        "forbidden_runtime_fields_found": 0, "document_id_mismatches": 0,
        "exact_historical_corpus_match": True, "runtime_gold_access": False, "api_calls": 0,
    })
    print(json.dumps({"out": str(out), "dev_qids": len(items), "documents": len(docs),
                      "context_instances": context_instances, "exact_cache_match": True}))


if __name__ == "__main__":
    main()
