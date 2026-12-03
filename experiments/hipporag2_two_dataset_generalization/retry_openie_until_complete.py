#!/usr/bin/env python3
"""Retry only missing native OpenIE documents on transient relay failures.

The loop is intentionally persistent for 503/504/429/connection errors, paced
with exponential backoff. A known permanent 400 stops that document. The
original frozen corpus, old successful checkpoints, and authorization file
are not changed. All new attempts have a separate durable ledger.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import os
import sys
from concurrent.futures import FIRST_COMPLETED, ThreadPoolExecutor, wait
from datetime import datetime
from pathlib import Path
from urllib.parse import urlsplit
from zoneinfo import ZoneInfo

from audit import ROOT, write_json
from budget_client import BudgetClient, BudgetStop
from native_clean import frozen_inputs, md5_doc
from preextract_clean import sha, validated_checkpoint


def stamp() -> str:
    return datetime.now(ZoneInfo("Asia/Shanghai")).isoformat()


def atomic_json(path: Path, obj: dict) -> None:
    temporary = path.with_suffix(".json.tmp")
    write_json(temporary, obj)
    temporary.replace(path)


def extract(extractor, client: BudgetClient, chunk_id: str, passage: str, destination: Path) -> dict:
    try:
        ner = extractor.ner(chunk_key=chunk_id, passage=passage)
        if ner.metadata.get("error") or not ner.unique_entities:
            raise ValueError("NER response error or empty entity list")
        triples = extractor.triple_extraction(chunk_key=chunk_id, passage=passage,
                                               named_entities=ner.unique_entities)
        if triples.metadata.get("error") or not triples.triples:
            raise ValueError("Triple response error or empty triple list")
        record = {"status": "COMPLETED", "idx": chunk_id, "passage_sha256": sha(passage),
                  "method": "native_gpt-4o-mini", "at": stamp(),
                  "api_endpoint_host": urlsplit(client.endpoint).hostname,
                  "api_endpoint_sha256": client.endpoint_hash,
                  "extracted_entities": ner.unique_entities, "extracted_triples": triples.triples,
                  "ner_response_sha256": sha(ner.response),
                  "triple_response_sha256": sha(triples.response),
                  "ner_metadata": ner.metadata, "triple_metadata": triples.metadata}
        with destination.open("x") as stream:
            stream.write(json.dumps(record, ensure_ascii=False) + "\n")
        return {"idx": chunk_id, "status": "COMPLETED", "entities": len(ner.unique_entities),
                "triples": len(triples.triples)}
    except BaseException as exc:
        return {"idx": chunk_id, "status": "FAILED", "error_type": type(exc).__name__,
                "reason": str(exc)[:200]}


def run(source_run: Path, recovery_dir: Path, dataset: str, workers: int) -> dict:
    source_run = source_run.resolve()
    recovery_dir = recovery_dir.resolve()
    if workers < 1 or workers > 4:
        raise ValueError("Workers must be 1..4")
    endpoint = os.getenv("OPENAI_BASE_URL", "").rstrip("/")
    if urlsplit(endpoint).hostname != "api.key77qiqi.xyz":
        raise ValueError("This persistent retry is restricted to the original project relay")
    if not os.getenv("OPENAI_API_KEY"):
        raise ValueError("Project relay key missing")
    if (source_run / "STOP_REQUESTED").exists() or (recovery_dir / "STOP_REQUESTED").exists():
        raise ValueError("Safe pause marker already exists")
    authorization, _corpus, docs, _questions, _gold = frozen_inputs(source_run, dataset, "clean")
    preflight = json.loads((source_run / "apilio_retry_preflight.json").read_text())
    frozen_missing = set(preflight["missing_chunk_ids"][dataset])
    old_rows = json.loads((source_run / "clean_indexes" / dataset /
                           "openie_results_ner_gpt-4o-mini.json").read_text())["docs"]
    old_texts = {r["passage"] for r in old_rows}
    directory = source_run / "clean_openie_per_doc" / dataset
    pending = []
    for passage in docs:
        key = md5_doc(passage)
        if passage in old_texts:
            continue
        checkpoint = directory / f"{key}.json"
        if validated_checkpoint(checkpoint, key, sha(passage)):
            continue
        if key not in frozen_missing:
            raise ValueError(f"Unexpected missing document {key}")
        pending.append((key, passage, checkpoint))
    if not pending:
        raise ValueError("No missing frozen documents to retry")
    recovery_dir.mkdir(parents=True, exist_ok=False)
    # This is a separate operational authorization, not a change to the
    # frozen Clean campaign's original HTTP/Token caps.
    retry_policy = dict(authorization, HTTP_cap=1_000_000_000,
                        token_cap=10**15, max_attempts_per_key=1_000_000_000,
                        retry_sleep_initial_seconds=30,
                        retry_sleep_cap_seconds=300)
    write_json(recovery_dir / "recovery_policy.json", {
        "status": "USER_AUTHORIZED_PERSISTENT_TRANSIENT_RETRIES",
        "dataset": dataset, "source_run": str(source_run),
        "model": "gpt-4o-mini", "endpoint_host": "api.key77qiqi.xyz",
        "frozen_missing_ids": sorted(frozen_missing),
        "start_missing_ids": [x[0] for x in pending],
        "workers": workers, "retry_sleep_initial_seconds": 30,
        "retry_sleep_cap_seconds": 300,
        "permanent_400_retry": False,
        "practical_internal_attempt_limit": retry_policy["max_attempts_per_key"],
        "practical_internal_http_limit": retry_policy["HTTP_cap"],
        "original_clean_authorization_unchanged": True})
    client = BudgetClient(recovery_dir, retry_policy)
    client.stage = "clean_openie_recovery"
    client.condition = f"clean:{dataset}"
    sys.path.insert(0, str(ROOT))
    from src.hipporag.information_extraction.openie_openai import OpenIE
    extractor = OpenIE(client)
    status_path = source_run / f"preextract_status_{dataset}.json"
    previous = status_path.read_text()
    (recovery_dir / "preextract_status_before_recovery.json").write_text(previous)
    completed = []
    failures = []
    status = {"dataset": dataset, "phase": "RUNNING_PERSISTENT_NATIVE_RETRY",
              "corpus_docs": len(docs), "historical_openie_docs": len(old_rows),
              "recovery_started_missing": len(pending), "recovery_completed": 0,
              "recovery_failed_permanent": 0, "all_documents_extracted": False,
              "recovery_ledger": str(client.db_path), "recovery_dir": str(recovery_dir),
              "log_file": os.getenv("OPENIE_RECOVERY_LOG"),
              "api_endpoint_host": "api.key77qiqi.xyz", "method": "native_gpt-4o-mini",
              "at": stamp()}
    atomic_json(status_path, status)
    work = iter(pending)
    with ThreadPoolExecutor(max_workers=workers) as pool:
        futures = {}
        def submit():
            if (source_run / "STOP_REQUESTED").exists() or (recovery_dir / "STOP_REQUESTED").exists():
                return
            try:
                key, passage, path = next(work)
            except StopIteration:
                return
            futures[pool.submit(extract, extractor, client, key, passage, path)] = key
        for _ in range(min(workers, len(pending))):
            submit()
        while futures:
            done, _ = wait(futures, timeout=60, return_when=FIRST_COMPLETED)
            for future in done:
                futures.pop(future)
                outcome = future.result()
                if outcome["status"] == "COMPLETED":
                    completed.append(outcome)
                else:
                    failures.append(outcome)
                print("OPENIE_RECOVERY_DOCUMENT", json.dumps(outcome, ensure_ascii=False), flush=True)
                submit()
            status.update(recovery_completed=len(completed),
                          recovery_failed_permanent=len(failures),
                          in_flight=len(futures),
                          http_attempts=client.summary()["HTTP_attempts"],
                          at=stamp())
            atomic_json(status_path, status)
            print("OPENIE_RECOVERY_PROGRESS", json.dumps({
                "dataset": dataset, "completed": len(completed), "failed": len(failures),
                "total": len(pending), "in_flight": len(futures),
                "http_attempts": status["http_attempts"], "at": status["at"]}), flush=True)
    all_done = all(p in old_texts or validated_checkpoint(directory / f"{md5_doc(p)}.json", md5_doc(p), sha(p))
                   for p in docs)
    status.update(phase="COMPLETE" if all_done else "INCOMPLETE",
                  all_documents_extracted=all_done,
                  failed_documents=failures, in_flight=0, at=stamp())
    atomic_json(status_path, status)
    write_json(recovery_dir / "final_status.json", status)
    return status


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("source_run", type=Path)
    parser.add_argument("recovery_dir", type=Path)
    parser.add_argument("--dataset", choices=("2wiki", "musique"), required=True)
    parser.add_argument("--workers", type=int, default=2)
    args = parser.parse_args()
    result = run(args.source_run, args.recovery_dir, args.dataset, args.workers)
    print("OPENIE_RECOVERY_RESULT", json.dumps({
        "dataset": args.dataset, "phase": result["phase"],
        "all_documents_extracted": result["all_documents_extracted"]}), flush=True)
    if not result["all_documents_extracted"]:
        raise SystemExit(2)
