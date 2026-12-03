#!/usr/bin/env python3
"""Native OpenIE per document with durable checkpoints and isolated failures.

This preserves the OpenIE prompts, model, passage text, and exact HTTP cache keys.
It does not alter any index or merge incomplete extraction into a graph.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import sys
from concurrent.futures import FIRST_COMPLETED, ThreadPoolExecutor, wait
from pathlib import Path
from urllib.parse import urlsplit

from audit import ROOT, write_json
from budget_client import BudgetClient, BudgetStop, now
from native_clean import frozen_inputs, md5_doc


def sha(text: str) -> str:
    return hashlib.sha256(text.encode()).hexdigest()


def validated_checkpoint(path: Path, chunk_id: str, passage_hash: str) -> bool:
    if not path.exists():
        return False
    row = json.loads(path.read_text())
    if row.get("status") != "COMPLETED" or row.get("idx") != chunk_id or row.get("passage_sha256") != passage_hash:
        raise ValueError(f"Checkpoint mismatch: {path}")
    if not isinstance(row.get("extracted_entities"), list) or not isinstance(row.get("extracted_triples"), list):
        raise ValueError(f"Malformed OpenIE checkpoint: {path}")
    return True


def extract_one(extractor, client: BudgetClient, chunk_id: str, passage: str, destination: Path) -> dict:
    record = {"idx": chunk_id, "passage_sha256": sha(passage), "at": now(),
              "api_endpoint_host": urlsplit(client.endpoint).hostname,
              "api_endpoint_sha256": client.endpoint_hash}
    try:
        ner = extractor.ner(chunk_key=chunk_id, passage=passage)
        if ner.metadata.get("error"):
            raise ValueError(f"Native NER error: {ner.metadata['error'][:150]}")
        triple = extractor.triple_extraction(chunk_key=chunk_id, passage=passage,
                                              named_entities=ner.unique_entities)
        if triple.metadata.get("error"):
            raise ValueError(f"Native triple error: {triple.metadata['error'][:150]}")
        record.update(status="COMPLETED", extracted_entities=ner.unique_entities,
                      extracted_triples=triple.triples,
                      ner_response_sha256=sha(ner.response), triple_response_sha256=sha(triple.response),
                      ner_metadata=ner.metadata, triple_metadata=triple.metadata)
        with destination.open("x") as stream:
            stream.write(json.dumps(record, ensure_ascii=False) + "\n")
    except (BudgetStop, Exception) as exc:
        record.update(status="FAILED", error_type=type(exc).__name__, reason=str(exc)[:200])
    return record


def run(run_dir: Path, dataset: str, workers: int, allow_api: bool,
        retry_max_attempts_per_key: int | None = None) -> dict:
    if not allow_api:
        raise SystemExit("Explicit --allow-api required")
    if workers < 1 or workers > 32:
        raise SystemExit("Workers must be 1..32 per dataset")
    run_dir = run_dir.resolve()
    if (run_dir / "STOP_REQUESTED").exists():
        raise SystemExit("Safe pause marker exists")
    authorization, _corpus_path, docs, _questions, _gold_ids = frozen_inputs(run_dir, dataset, "clean")
    if retry_max_attempts_per_key is not None:
        original_limit = authorization["max_attempts_per_key"]
        if not original_limit <= retry_max_attempts_per_key <= 21:
            raise SystemExit(f"Retry cap must be between {original_limit} and 21")
        # Keep the frozen authorization file unchanged; the project's existing
        # aggregate HTTP and token caps still apply to every additional attempt.
        authorization = dict(authorization, max_attempts_per_key=retry_max_attempts_per_key)
    old_path = run_dir / "clean_indexes" / dataset / "openie_results_ner_gpt-4o-mini.json"
    old_rows = json.loads(old_path.read_text())["docs"]
    old_by_text = {row["passage"]: row for row in old_rows}
    if len(old_by_text) != len(old_rows) or not set(old_by_text).issubset(docs):
        raise ValueError("Existing historical OpenIE cache has duplicate or foreign passages")
    directory = run_dir / "clean_openie_per_doc" / dataset
    directory.mkdir(parents=True, exist_ok=True)
    to_run = []
    completed_prior = 0
    for passage in docs:
        if passage in old_by_text:
            continue
        key = md5_doc(passage)
        path = directory / f"{key}.json"
        if validated_checkpoint(path, key, sha(passage)):
            completed_prior += 1
        else:
            to_run.append((key, passage, path))
    client = BudgetClient(run_dir, authorization)
    client.stage = "clean_openie"
    client.condition = f"clean:{dataset}"
    sys.path.insert(0, str(ROOT))
    from src.hipporag.information_extraction.openie_openai import OpenIE
    extractor = OpenIE(client)
    status_path = run_dir / f"preextract_status_{dataset}.json"
    results = {"dataset": dataset, "corpus_docs": len(docs), "historical_openie_docs": len(old_rows),
               "checkpoint_completed_before_run": completed_prior, "remaining_at_start": len(to_run),
               "workers": workers, "retry_max_attempts_per_key": authorization["max_attempts_per_key"],
               "api_endpoint_host": urlsplit(client.endpoint).hostname,
               "api_endpoint_sha256": client.endpoint_hash,
               "new_completed": 0, "new_failed": 0, "at": now()}
    write_json(status_path, dict(results, phase="RUNNING"))
    failed = []
    iterator = iter(to_run)
    with ThreadPoolExecutor(max_workers=workers) as executor:
        pending = {}
        def submit_one():
            if (run_dir / "STOP_REQUESTED").exists():
                return False
            try:
                chunk_id, passage, path = next(iterator)
            except StopIteration:
                return False
            future = executor.submit(extract_one, extractor, client, chunk_id, passage, path)
            pending[future] = chunk_id
            return True
        for _ in range(min(workers * 2, len(to_run))):
            submit_one()
        while pending:
            done, _ = wait(pending, return_when=FIRST_COMPLETED)
            for future in done:
                pending.pop(future)
                outcome = future.result()
                if outcome["status"] == "COMPLETED":
                    results["new_completed"] += 1
                else:
                    results["new_failed"] += 1
                    failed.append({"idx": outcome["idx"], "passage_sha256": outcome["passage_sha256"],
                                   "error_type": outcome["error_type"], "reason": outcome["reason"]})
                submit_one()
            if (results["new_completed"] + results["new_failed"]) % 50 < len(done):
                write_json(status_path, dict(results, phase="RUNNING", in_flight=len(pending), at=now()))
                print("OPENIE_PROGRESS", dataset, results["new_completed"], results["new_failed"],
                      len(to_run), "in_flight", len(pending), flush=True)
    results["failed_documents"] = failed
    results["paused"] = (run_dir / "STOP_REQUESTED").exists()
    results["all_documents_extracted"] = not failed and not results["paused"] and \
        len(old_rows) + completed_prior + results["new_completed"] == len(docs)
    results["at"] = now()
    write_json(status_path, dict(results, phase="COMPLETE" if results["all_documents_extracted"] else "INCOMPLETE"))
    print("OPENIE_RESULT", json.dumps({"dataset": dataset, "new_completed": results["new_completed"],
                                        "new_failed": results["new_failed"],
                                        "all_documents_extracted": results["all_documents_extracted"]}), flush=True)
    return results


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("run", type=Path)
    parser.add_argument("--dataset", choices=("musique", "2wiki"), required=True)
    parser.add_argument("--workers", type=int, default=32)
    parser.add_argument("--retry-max-attempts-per-key", type=int,
                        help="Per-request cumulative retry cap for missing documents; frozen authorization file is unchanged")
    parser.add_argument("--allow-api", action="store_true")
    args = parser.parse_args()
    report = run(args.run, args.dataset, args.workers, args.allow_api,
                 args.retry_max_attempts_per_key)
    if not report["all_documents_extracted"]:
        raise SystemExit(2)
