#!/usr/bin/env python3
"""Resumable, isolated native OpenIE for both full validation corpora.

The old indexes are read only.  Successful requests and per-document results are
content keyed; bounded failures are quarantined without stopping other documents.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import os
import shutil
import sys
import time
from concurrent.futures import FIRST_COMPLETED, ThreadPoolExecutor, wait
from datetime import datetime, timedelta, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
OLD = ROOT / "runs/20261120_005358_skip9_two_dataset_generalization/clean_indexes"
CODE = ROOT / "experiments/hipporag2_two_dataset_generalization"
sys.path.insert(0, str(CODE))
sys.path.insert(0, str(ROOT))

from audit import sha_file, write_json  # noqa: E402
from budget_client import BudgetClient, BudgetStop, canonical, now  # noqa: E402
from native_clean import md5_doc  # noqa: E402
from preextract_clean import extract_one, sha, validated_checkpoint  # noqa: E402


class AuthorizedFullClient(BudgetClient):
    """Reuse the exact request ledger without the old experiment's total cap."""

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self._recover_stale_inflight()

    def _recover_stale_inflight(self):
        """Release leases far older than any configured network timeout."""
        cutoff = datetime.now(timezone.utc) - timedelta(minutes=30)
        with self.lock, self.db() as db:
            db.execute("BEGIN IMMEDIATE")
            rows = db.execute(
                "SELECT id,key,at FROM attempts WHERE state='IN_FLIGHT'"
            ).fetchall()
            for attempt_id, key, at in rows:
                try:
                    stamp = datetime.fromisoformat(at)
                    if stamp.tzinfo is None:
                        stamp = stamp.replace(tzinfo=timezone.utc)
                except (TypeError, ValueError):
                    stamp = datetime.min.replace(tzinfo=timezone.utc)
                if stamp >= cutoff:
                    continue
                db.execute(
                    "UPDATE attempts SET state='UNKNOWN',error_type=? "
                    "WHERE id=? AND state='IN_FLIGHT'",
                    ("RecoveredStaleInFlightLease", attempt_id),
                )
                db.execute(
                    "UPDATE requests SET state='UNKNOWN' "
                    "WHERE key=? AND state='IN_FLIGHT'", (key,),
                )

    def _one_transport_recovery_reservation(self, key, payload, reserve):
        """Allow one direct-SSE retry for a historical non-streaming 400."""
        ps = canonical(payload)
        with self.lock, self.db() as db:
            db.execute("BEGIN IMMEDIATE")
            db.execute(
                "CREATE TABLE IF NOT EXISTS transport_recovery_overrides("
                "key TEXT PRIMARY KEY,reason TEXT,used_at TEXT)"
            )
            row = db.execute(
                "SELECT payload,state FROM requests WHERE key=?", (key,)
            ).fetchone()
            if not row or row[0] != ps or row[1] != "UNKNOWN":
                raise BudgetStop("Transport recovery precondition changed")
            if db.execute(
                "SELECT 1 FROM transport_recovery_overrides WHERE key=?", (key,)
            ).fetchone():
                raise BudgetStop(
                    "Non-transient HTTP failure confirmed after streaming recovery"
                )
            prior = db.execute(
                "SELECT http_status FROM attempts WHERE key=? "
                "ORDER BY id DESC LIMIT 1", (key,)
            ).fetchone()
            if not prior or prior[0] != 400:
                raise BudgetStop(
                    "Transport recovery is only for historical HTTP 400"
                )
            db.execute(
                "INSERT INTO transport_recovery_overrides VALUES(?,?,?)",
                (key, "ONE_DIRECT_SSE_RETRY_OF_HISTORICAL_HTTP400", now()),
            )
            db.execute(
                "UPDATE requests SET state='IN_FLIGHT' WHERE key=?", (key,)
            )
            attempt_id = db.execute(
                "INSERT INTO attempts(key,stage,condition,qid,state,"
                "reserved_tokens,error_type,at) VALUES(?,?,?,?,?,?,?,?)",
                (key, self.stage, self.condition, self.qid, "IN_FLIGHT",
                 reserve, "DirectSSETransportRecovery", now()),
            ).lastrowid
            return None, attempt_id

    def _budget(self, db, extra):  # noqa: ARG002
        return None

    def _cache_or_reserve(self, key, payload, reserve):
        # Two dataset workers share one exact-request ledger.  Wait for a live
        # identical request instead of charging it a second time.
        for _ in range(150):
            try:
                return super()._cache_or_reserve(key, payload, reserve)
            except BudgetStop as exc:
                if str(exc) == "Non-transient HTTP failure is not retried":
                    return self._one_transport_recovery_reservation(
                        key, payload, reserve
                    )
                if str(exc) != "Duplicate simultaneous exact request blocked":
                    raise
                time.sleep(1)
        raise BudgetStop("Identical request stayed in-flight for 150 seconds; quarantined")

    def summary(self):
        with self.db() as db:
            rows = db.execute("SELECT state,count(*),coalesce(sum(input_tokens),0),coalesce(sum(output_tokens),0) "
                              "FROM attempts GROUP BY state").fetchall()
            return {"attempts_by_state": {row[0]: row[1] for row in rows},
                    "prompt_tokens_recorded": sum(row[2] for row in rows),
                    "completion_tokens_recorded": sum(row[3] for row in rows),
                    "total_budget_cap": "NONE_USER_AUTHORIZED",
                    "per_exact_request_attempt_cap": self.authorization["max_attempts_per_key"]}


def frozen(run: Path, dataset: str):
    manifest_path = run / "eligibility_v2/corpus_manifest.json"
    manifest = json.loads(manifest_path.read_text())[dataset]
    corpus_path = Path(manifest["corpus_path"])
    if sha_file(corpus_path) != manifest["corpus_sha256"]:
        raise ValueError("Frozen full corpus hash mismatch")
    docs = json.loads(corpus_path.read_text())
    passages = [x["title"] + "\n" + x["text"] for x in docs]
    if len(passages) != len(set(passages)) or len(passages) != manifest["corpus_documents"]:
        raise ValueError("Duplicate or missing full corpus documents")
    return manifest, passages


def historical(run: Path, dataset: str, passages: list[str]):
    source = OLD / dataset / "openie_results_ner_gpt-4o-mini.json"
    config = OLD / dataset / "config.json"
    cfg = json.loads(config.read_text())
    if cfg.get("llm_name") != "gpt-4o-mini" or cfg.get("openie_mode") != "online":
        raise ValueError("Historical native OpenIE configuration differs")
    # These repository prompt and OpenIE files predate the selected native run.
    # The older September output is intentionally excluded: its prompt revision
    # cannot be established from the saved record.
    prompt_files = [ROOT / "src/hipporag/information_extraction/openie_openai.py",
                    ROOT / "src/hipporag/prompts/templates/ner.py",
                    ROOT / "src/hipporag/prompts/templates/triple_extraction.py"]
    if any(path.stat().st_mtime > source.stat().st_mtime for path in prompt_files):
        raise ValueError("OpenIE/prompt source changed after historical cache")
    source_rows = json.loads(source.read_text())["docs"]
    by_text = {row["passage"]: row for row in source_rows}
    if len(by_text) != len(source_rows):
        raise ValueError("Duplicate historical OpenIE passage")
    requested = set(passages)
    selected = {text: row for text, row in by_text.items() if text in requested}
    if any(not isinstance(row.get("extracted_entities"), list) or
           not isinstance(row.get("extracted_triples"), list) for row in selected.values()):
        raise ValueError("Malformed historical OpenIE record")
    receipt = {"source": str(source), "source_sha256": sha_file(source),
               "config_sha256": sha_file(config), "model": cfg["llm_name"],
               "prompt_and_extractor_sha256": {str(p.relative_to(ROOT)): sha_file(p) for p in prompt_files},
               "historical_prompt_request_hashes_available": False,
               "reuse_qualification": "SAME_PROJECT_CODE_AND_MODEL_MTIME_VERIFIED_REQUEST_HASH_UNAVAILABLE",
               "same_corpus_passages": len(selected), "planned_passages": len(passages)}
    return selected, receipt


def inspect(run: Path, dataset: str):
    manifest, passages = frozen(run, dataset)
    old, receipt = historical(run, dataset, passages)
    complete = failed = 0
    todo = []
    done_dir = run / "openie" / dataset / "complete"
    fail_dir = run / "openie" / dataset / "failed"
    for passage in passages:
        if passage in old:
            continue
        key = md5_doc(passage)
        done_path = done_dir / f"{key}.json"
        if validated_checkpoint(done_path, key, sha(passage)):
            complete += 1
        elif (fail_dir / f"{key}.json").exists():
            failure = json.loads((fail_dir / f"{key}.json").read_text())
            if failure.get("passage_sha256") != sha(passage):
                raise ValueError("Failed checkpoint hash mismatch")
            failed += 1
        else:
            todo.append((key, passage))
    return manifest, receipt, old, todo, complete, failed


def run_extraction(run: Path, dataset: str, start_workers: int, max_workers: int):
    if not 1 <= start_workers <= max_workers <= 32:
        raise ValueError("Workers must be 1..32 per dataset")
    manifest, receipt, old, todo, prior, failed_prior = inspect(run, dataset)
    if (run / "STOP_REQUESTED").exists():
        raise RuntimeError("Safe stop marker is set")
    if os.getenv("OPENAI_BASE_URL") != "https://api.apilio.ai/v1" or not os.getenv("OPENAI_API_KEY"):
        raise RuntimeError("Project Apilio credentials unavailable")
    from src.hipporag.information_extraction.openie_openai import OpenIE
    auth = {"max_attempts_per_key": 3, "retry_sleep_initial_seconds": 2,
            "retry_sleep_cap_seconds": 20}
    client = AuthorizedFullClient(run / "api" / "global", auth)
    client.stage = "full_clean_openie"
    client.condition = f"clean:{dataset}"
    extractor = OpenIE(client)
    done_dir = run / "openie" / dataset / "complete"
    fail_dir = run / "openie" / dataset / "failed"
    done_dir.mkdir(parents=True, exist_ok=True)
    fail_dir.mkdir(parents=True, exist_ok=True)
    status_path = run / "openie" / dataset / "status.json"
    status = {"dataset": dataset, "phase": "RUNNING", "corpus_sha256": manifest["corpus_sha256"],
              "corpus_documents": len(old) + prior + failed_prior + len(todo),
              "historical_reused": len(old), "prior_completed": prior,
              "prior_failed_quarantined": failed_prior, "remaining_at_start": len(todo),
              "new_completed": 0, "new_failed": 0, "workers": start_workers,
              "max_workers": max_workers, "in_flight": 0, "at": now()}
    write_json(status_path, status)
    print("OPENIE_START", dataset, json.dumps(status), flush=True)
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
                key, passage = next(iterator)
            except StopIteration:
                return False
            future = executor.submit(extract_one, extractor, client, key, passage,
                                     done_dir / f"{key}.json")
            pending[future] = (key, passage)
            return True

        for _ in range(min(worker_target, len(todo))):
            submit()
        while pending:
            ready, _ = wait(pending, return_when=FIRST_COMPLETED)
            for future in ready:
                key, passage = pending.pop(future)
                outcome = future.result()
                if outcome["status"] == "COMPLETED":
                    status["new_completed"] += 1
                    window_success += 1
                else:
                    status["new_failed"] += 1
                    window_failure += 1
                    write_json(fail_dir / f"{key}.json", outcome)
                if (window_success + window_failure) >= 100:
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
                print("OPENIE_PROGRESS", dataset, status["historical_reused"] + prior + status["new_completed"],
                      status["corpus_documents"], "failed", failed_prior + status["new_failed"],
                      "in_flight", len(pending), "workers", worker_target, flush=True)
    status.update(phase="PAUSED_DISK" if disk_pause else
                  "PAUSED" if (run / "STOP_REQUESTED").exists() else "EXTRACTION_PASS_COMPLETE",
                  in_flight=0, at=now(), api=client.summary())
    write_json(status_path, status)
    return status


def merge(run: Path, dataset: str):
    manifest, passages = frozen(run, dataset)
    old, receipt = historical(run, dataset, passages)
    done_dir = run / "openie" / dataset / "complete"
    fail_dir = run / "openie" / dataset / "failed"
    rows = []
    failed = []
    for passage in passages:
        key = md5_doc(passage)
        if passage in old:
            rows.append(dict(old[passage], idx=key))
        elif validated_checkpoint(done_dir / f"{key}.json", key, sha(passage)):
            result = json.loads((done_dir / f"{key}.json").read_text())
            rows.append({"idx": key, "passage": passage,
                         "extracted_entities": result["extracted_entities"],
                         "extracted_triples": result["extracted_triples"]})
        elif (fail_dir / f"{key}.json").exists():
            failed.append({"idx": key, "passage_sha256": sha(passage)})
        else:
            raise ValueError(f"OpenIE still pending: {key}")
    if len(rows) + len(failed) != len(passages):
        raise ValueError("OpenIE coverage mismatch")
    target = run / "openie" / dataset / "merged_native.json"
    if target.exists():
        raise FileExistsError("Merged OpenIE is already frozen")
    entities = [e for row in rows for e in row["extracted_entities"]]
    payload = {"docs": rows,
               "avg_ent_chars": sum(map(len, entities)) / len(entities) if entities else 0,
               "avg_ent_words": sum(len(x.split()) for x in entities) / len(entities) if entities else 0}
    write_json(target, payload)
    report = {"dataset": dataset, "original_corpus_sha256": manifest["corpus_sha256"],
              "source_cache": receipt, "native_completed": len(rows), "technical_failed": len(failed),
              "failed_passages": failed, "merged_sha256": sha_file(target),
              "status": "ALL_NATIVE" if not failed else "REQUIRES_UNIFORM_TECHNICAL_EXCLUSION"}
    write_json(run / "openie" / dataset / "merge_manifest.json", report)
    return report


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("run", type=Path)
    parser.add_argument("action", choices=("preflight", "extract", "merge"))
    parser.add_argument("--dataset", choices=("2wiki", "musique"), required=True)
    parser.add_argument("--start-workers", type=int, default=8)
    parser.add_argument("--max-workers", type=int, default=32)
    args = parser.parse_args()
    run = args.run.resolve()
    if args.action == "preflight":
        manifest, receipt, old, todo, done, failed = inspect(run, args.dataset)
        result = {"dataset": args.dataset, "planned": manifest["corpus_documents"],
                  "historical_reuse": len(old), "new_completed": done,
                  "quarantined_failure": failed, "remaining": len(todo), "source": receipt}
        write_json(run / f"openie_preflight_{args.dataset}.json", result)
    elif args.action == "extract":
        result = run_extraction(run, args.dataset, args.start_workers, args.max_workers)
    else:
        result = merge(run, args.dataset)
    print(json.dumps(result, ensure_ascii=False), flush=True)


if __name__ == "__main__":
    main()
