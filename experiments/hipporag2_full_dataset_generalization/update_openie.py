#!/usr/bin/env python3
"""Checkpoint matched update-document OpenIE independently of Clean indexing."""
from __future__ import annotations

import argparse
import hashlib
import json
import os
import shutil
import sys
from concurrent.futures import FIRST_COMPLETED, ThreadPoolExecutor, wait
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "experiments/hipporag2_two_dataset_generalization"))
from audit import sha_file, write_json  # noqa: E402
from native_clean import md5_doc  # noqa: E402
from preextract_clean import extract_one, sha, validated_checkpoint  # noqa: E402
from budget_client import now  # noqa: E402
from full_openie import AuthorizedFullClient  # noqa: E402

OLD_MATERIALS = ROOT / "runs/20261120_005358_skip9_two_dataset_generalization/analysis/full_all_questions_v4/2wiki/materials_v1/native_updates"


def frozen(run: Path, dataset: str, condition: str):
    material_dir = run / "materials" / dataset
    receipt = json.loads((material_dir / "validation.json").read_text())
    doc_path = material_dir / "new_documents.jsonl"
    if receipt["new_documents_sha256"] != sha_file(doc_path):
        raise ValueError("Frozen matched update material hash mismatch")
    with doc_path.open() as handle:
        docs = [row for row in (json.loads(line) for line in handle) if row["condition"] == condition]
    if len(docs) != receipt["added_unique_documents_per_condition"]:
        raise ValueError("Matched update document count differs")
    for row in docs:
        passage = row["title"] + "\n" + row["text"]
        if row["document_id"] != md5_doc(passage) or row["passage_sha256"] != sha(passage):
            raise ValueError("Frozen material ID or content hash differs")
    if len({row["document_id"] for row in docs}) != len(docs):
        raise ValueError("Duplicate updated material document ID")
    return docs, receipt


def old_completed(dataset: str, condition: str, docs: list[dict]):
    if dataset != "2wiki":
        return {}
    old = OLD_MATERIALS / condition / "openie_per_doc"
    if not old.exists():
        return {}
    matches = {}
    for doc in docs:
        path = old / f"{doc['document_id']}.json"
        if not path.exists():
            continue
        record = json.loads(path.read_text())
        if record.get("status") == "COMPLETED" and record.get("idx") == doc["document_id"] and record.get("passage_sha256") == doc["passage_sha256"]:
            if not isinstance(record.get("extracted_entities"), list) or not isinstance(record.get("extracted_triples"), list):
                raise ValueError("Historical update OpenIE record malformed")
            matches[doc["document_id"]] = path
    return matches


def inspect(run: Path, dataset: str, condition: str):
    docs, receipt = frozen(run, dataset, condition)
    old = old_completed(dataset, condition, docs)
    base = run / "updates" / dataset / condition / "openie"
    done_dir, fail_dir = base / "complete", base / "failed"
    prior = failed = 0
    todo = []
    for doc in docs:
        key = doc["document_id"]
        if key in old:
            continue
        if validated_checkpoint(done_dir / f"{key}.json", key, doc["passage_sha256"]):
            prior += 1
        elif (fail_dir / f"{key}.json").exists():
            previous = json.loads((fail_dir / f"{key}.json").read_text())
            if previous.get("passage_sha256") != doc["passage_sha256"]:
                raise ValueError("Failed update document hash mismatch")
            failed += 1
        else:
            todo.append(doc)
    return docs, receipt, old, todo, prior, failed


def extract(run: Path, dataset: str, condition: str, start_workers: int, max_workers: int):
    if not 1 <= start_workers <= max_workers <= 24:
        raise ValueError("Update OpenIE workers must be 1..24")
    docs, receipt, old, todo, prior, failed_prior = inspect(run, dataset, condition)
    if (run / "STOP_REQUESTED").exists():
        raise RuntimeError("Safe stop requested")
    if os.getenv("OPENAI_BASE_URL") != "https://api.apilio.ai/v1" or not os.getenv("OPENAI_API_KEY"):
        raise RuntimeError("Project Apilio credentials missing")
    from src.hipporag.information_extraction.openie_openai import OpenIE
    client = AuthorizedFullClient(run / "api" / "global", {
        "max_attempts_per_key": 3, "retry_sleep_initial_seconds": 2,
        "retry_sleep_cap_seconds": 20})
    client.stage = "full_update_openie"
    client.condition = f"{dataset}:{condition}"
    extractor = OpenIE(client)
    base = run / "updates" / dataset / condition / "openie"
    done_dir, fail_dir = base / "complete", base / "failed"
    done_dir.mkdir(parents=True, exist_ok=True)
    fail_dir.mkdir(parents=True, exist_ok=True)
    status_path = base / "status.json"
    status = {"phase": "RUNNING", "dataset": dataset, "condition": condition,
              "material_sha256": receipt["new_documents_sha256"], "total": len(docs),
              "historical_reuse": len(old), "prior_completed": prior,
              "prior_failed_quarantined": failed_prior, "remaining_at_start": len(todo),
              "new_completed": 0, "new_failed": 0, "workers": start_workers,
              "max_workers": max_workers, "in_flight": 0, "at": now()}
    write_json(status_path, status)
    print("UPDATE_OPENIE_START", dataset, condition, json.dumps(status), flush=True)
    iterator = iter(todo)
    worker_target = start_workers
    window_success = window_failure = 0
    disk_pause = False
    with ThreadPoolExecutor(max_workers=max_workers) as executor:
        pending = {}

        def submit():
            nonlocal disk_pause
            if (run / "STOP_REQUESTED").exists() or disk_pause:
                return False
            if shutil.disk_usage(run).free < 4 * 1024 ** 3:
                disk_pause = True
                return False
            try:
                doc = next(iterator)
            except StopIteration:
                return False
            key = doc["document_id"]
            passage = doc["title"] + "\n" + doc["text"]
            future = executor.submit(extract_one, extractor, client, key, passage,
                                     done_dir / f"{key}.json")
            pending[future] = key
            return True

        for _ in range(min(worker_target, len(todo))):
            submit()
        while pending:
            ready, _ = wait(pending, return_when=FIRST_COMPLETED)
            for future in ready:
                key = pending.pop(future)
                outcome = future.result()
                if outcome["status"] == "COMPLETED":
                    status["new_completed"] += 1
                    window_success += 1
                else:
                    status["new_failed"] += 1
                    window_failure += 1
                    write_json(fail_dir / f"{key}.json", outcome)
                if window_success + window_failure >= 100:
                    if window_failure >= 10:
                        worker_target = max(2, worker_target // 2)
                    elif window_failure <= 2 and worker_target < max_workers:
                        worker_target = min(max_workers, worker_target + 2)
                    window_success = window_failure = 0
                while len(pending) < worker_target and submit():
                    pass
            total = status["new_completed"] + status["new_failed"]
            if total and (total % 25 < len(ready) or not pending):
                status.update(workers=worker_target, in_flight=len(pending), at=now(),
                              api=client.summary())
                write_json(status_path, status)
                print("UPDATE_OPENIE_PROGRESS", dataset, condition,
                      len(old)+prior+status["new_completed"], len(docs),
                      "failed", failed_prior+status["new_failed"],
                      "workers", worker_target, flush=True)
    status.update(phase="PAUSED_DISK" if disk_pause else
                  "PAUSED" if (run / "STOP_REQUESTED").exists() else "EXTRACTION_PASS_COMPLETE",
                  in_flight=0, at=now(), api=client.summary())
    write_json(status_path, status)
    return status


if __name__ == "__main__":
    p = argparse.ArgumentParser()
    p.add_argument("run", type=Path)
    p.add_argument("action", choices=("preflight", "extract"))
    p.add_argument("--dataset", choices=("2wiki", "musique"), required=True)
    p.add_argument("--condition", choices=("truth_restatement", "alternate_relation"), required=True)
    p.add_argument("--start-workers", type=int, default=4)
    p.add_argument("--max-workers", type=int, default=16)
    a = p.parse_args()
    run = a.run.resolve()
    if a.action == "preflight":
        docs, _receipt, old, todo, prior, failed = inspect(run, a.dataset, a.condition)
        result = {"dataset": a.dataset, "condition": a.condition,
                  "total": len(docs), "historical_reuse": len(old),
                  "prior_completed": prior, "failed": failed, "remaining": len(todo)}
    else:
        result = extract(run, a.dataset, a.condition, a.start_workers, a.max_workers)
    print(json.dumps(result, ensure_ascii=False), flush=True)
