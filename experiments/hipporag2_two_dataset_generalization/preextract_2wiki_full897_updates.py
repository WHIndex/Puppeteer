#!/usr/bin/env python3
"""Native OpenIE extraction for two frozen, matched 897-QID update corpora.

Only appended documents call the LLM. Original 4,998 document extractions are
reused by exact passage hash from the isolated Clean index. No GPU is needed.
"""
from __future__ import annotations

import argparse
import concurrent.futures
import hashlib
import json
import sys
from pathlib import Path

from audit import ROOT, sha_file, write_json
from budget_client import BudgetClient, now
from native_clean import md5_doc
from preextract_clean import extract_one, sha, validated_checkpoint

RUN = ROOT / "runs/20261120_005358_skip9_two_dataset_generalization"
MATERIALS = RUN / "analysis/full_all_questions_v4/2wiki/materials_v1"
CONDITIONS = ("truth_restatement", "alternate_relation")
MODEL_DIR = "gpt-4o-mini_nvidia_NV-Embed-v2"


def preflight(condition: str):
    if condition not in CONDITIONS:
        raise ValueError("Unknown frozen condition")
    manifest = json.loads((MATERIALS / "validation.json").read_text())
    if manifest.get("status") != "MATERIAL_CANDIDATES_FROZEN_BEFORE_UPDATED_INFERENCE" or manifest["qid_count"] != 897:
        raise ValueError("Materials not frozen")
    corpus_path = MATERIALS / f"{condition}_updated_corpus.json"
    if manifest["corpus_sha256"][condition] != sha_file(corpus_path):
        raise ValueError("Frozen updated corpus hash mismatch")
    corpus = json.loads(corpus_path.read_text())
    if len(corpus) != 5895:
        raise ValueError("Expected 4,998 original and 897 appended documents")
    passages = [d["title"] + "\n" + d["text"] for d in corpus]
    if len(set(passages)) != len(passages):
        raise ValueError("Updated corpus has duplicate passages")
    clean = json.loads((RUN / "clean_corpus/2wiki.json").read_text())
    if corpus[:4998] != clean:
        raise ValueError("Updated corpus does not preserve Clean prefix")
    original_path = RUN / "clean_indexes/2wiki/openie_results_ner_gpt-4o-mini.json"
    original = json.loads(original_path.read_text())
    original_by_text = {row["passage"]: row for row in original["docs"]}
    if len(original_by_text) != 4998 or set(original_by_text) != set(passages[:4998]):
        raise ValueError("Original OpenIE cache/passage mismatch")
    return corpus_path, passages, original, original_by_text


def authorization(root: Path):
    path = root / "api_authorization.json"
    if not path.exists():
        write_json(path, {"authorized": True, "source": "User project-wide API authorization in current session",
                          "scope": "Only frozen 2Wiki 897-QID appended OpenIE for this condition",
                          "model": "gpt-4o-mini", "HTTP_cap": 10000, "token_cap": 30000000,
                          "max_attempts_per_key": 7, "retry_sleep_initial_seconds": 2,
                          "retry_sleep_cap_seconds": 20, "at": now()})
    value = json.loads(path.read_text())
    if (value.get("scope") != "Only frozen 2Wiki 897-QID appended OpenIE for this condition" or
            value.get("model") != "gpt-4o-mini" or value.get("HTTP_cap") != 10000):
        raise ValueError("Update API authorization drift")
    return value


def extract(condition: str, workers: int):
    if not 1 <= workers <= 24:
        raise ValueError("Workers must be 1..24")
    corpus_path, passages, _original, original_by_text = preflight(condition)
    root = MATERIALS / "native_updates" / condition
    root.mkdir(parents=True, exist_ok=True)
    auth = authorization(root)
    client = BudgetClient(root, auth)
    client.stage = "updated_openie"
    client.condition = condition
    sys.path.insert(0, str(ROOT))
    from src.hipporag.information_extraction.openie_openai import OpenIE
    extractor = OpenIE(client)
    checkpoint_dir = root / "openie_per_doc"
    checkpoint_dir.mkdir(exist_ok=True)
    todo = []
    prior = 0
    for passage in passages:
        if passage in original_by_text:
            continue
        doc_id = md5_doc(passage)
        path = checkpoint_dir / f"{doc_id}.json"
        if validated_checkpoint(path, doc_id, sha(passage)):
            prior += 1
        else:
            todo.append((doc_id, passage, path))
    print("UPDATED_OPENIE_START", condition, "original_reused", len(original_by_text),
          "already_complete", prior, "new_pending", len(todo), "workers", workers, flush=True)
    failures = []
    done = 0
    with concurrent.futures.ThreadPoolExecutor(max_workers=workers) as executor:
        futures = {executor.submit(extract_one, extractor, client, *item): item[0] for item in todo}
        for future in concurrent.futures.as_completed(futures):
            record = future.result()
            if record["status"] != "COMPLETED":
                failures.append({"doc_id": record["idx"], "reason": record["reason"], "error_type": record["error_type"]})
            done += 1
            if done % 25 == 0 or done == len(todo):
                write_json(root / "status.json", {"phase": "EXTRACTING", "condition": condition,
                    "original_reused": 4998, "completed_prior": prior, "new_processed": done,
                    "new_total": 897, "failures": failures, "at": now()})
                print("UPDATED_OPENIE_PROGRESS", condition, done, len(todo), "failed", len(failures), flush=True)
    complete = prior + done - len(failures)
    status = {"phase": "EXTRACTION_COMPLETE" if complete == 897 else "EXTRACTION_INCOMPLETE",
              "condition": condition, "original_reused": 4998, "new_complete": complete,
              "new_total": 897, "failures": failures, "corpus_sha256": sha_file(corpus_path),
              "api_summary": client.summary(), "at": now()}
    write_json(root / "status.json", status)
    print("UPDATED_OPENIE_RESULT", condition, complete, "of", 897, "failed", len(failures), flush=True)
    if complete != 897:
        raise SystemExit(2)


def merge(condition: str):
    corpus_path, passages, original, original_by_text = preflight(condition)
    root = MATERIALS / "native_updates" / condition
    status = json.loads((root / "status.json").read_text())
    if status.get("phase") != "EXTRACTION_COMPLETE" or status.get("new_complete") != 897:
        raise ValueError("All new documents must have valid OpenIE checkpoints before merge")
    index = RUN / f"{condition}_indexes" / "2wiki"
    target = index / "openie_results_ner_gpt-4o-mini.json"
    receipt = index / "openie_reuse_manifest.json"
    if target.exists() or receipt.exists():
        raise FileExistsError("Updated index OpenIE already prepared; do not overwrite")
    rows = []
    for passage in passages:
        doc_id = md5_doc(passage)
        if passage in original_by_text:
            rows.append(dict(original_by_text[passage], idx=doc_id))
        else:
            cp = root / "openie_per_doc" / f"{doc_id}.json"
            if not validated_checkpoint(cp, doc_id, sha(passage)):
                raise ValueError(f"Missing or mismatched checkpoint {doc_id}")
            v = json.loads(cp.read_text())
            rows.append({"idx": doc_id, "passage": passage,
                         "extracted_entities": v["extracted_entities"],
                         "extracted_triples": v["extracted_triples"]})
    if len(rows) != 5895 or len({row["idx"] for row in rows}) != 5895:
        raise ValueError("Merged OpenIE coverage mismatch")
    total = sum(len(row["extracted_entities"]) for row in rows)
    avg_chars = sum(len(e) for row in rows for e in row["extracted_entities"]) / total if total else 0
    avg_words = sum(len(e.split()) for row in rows for e in row["extracted_entities"]) / total if total else 0
    index.mkdir(parents=True, exist_ok=True)
    target.write_text(json.dumps({"docs": rows, "avg_ent_chars": round(avg_chars, 4),
                                  "avg_ent_words": round(avg_words, 4)}, ensure_ascii=False))
    output = {"status": "COMPLETE_EXACT_ORIGINAL_REUSE", "condition": condition,
              "corpus_sha256": sha_file(corpus_path), "original_reused": 4998,
              "new_native_extracted": 897, "openie_sha256": sha_file(target),
              "source_clean_openie_sha256": sha_file(RUN / "clean_indexes/2wiki/openie_results_ner_gpt-4o-mini.json"),
              "graph_status": "NOT_BUILT", "at": now()}
    write_json(receipt, output)
    print(json.dumps(output, ensure_ascii=False), flush=True)


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--condition", choices=CONDITIONS, required=True)
    parser.add_argument("--stage", choices=("extract", "merge"), required=True)
    parser.add_argument("--workers", type=int, default=16)
    args = parser.parse_args()
    if args.stage == "extract":
        extract(args.condition, args.workers)
    else:
        merge(args.condition)
