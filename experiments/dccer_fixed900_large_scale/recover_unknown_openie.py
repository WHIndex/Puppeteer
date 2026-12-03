#!/usr/bin/env python3
"""Audited, one-shot recovery for remotely ambiguous pooled OpenIE calls.

This tool does not erase the original UNKNOWN attempt.  It records an
immutable snapshot in a versioned recovery ledger, then authorizes the same
logical task (same payload and request hash) for at most one additional
attempt.  The normal document-leased worker performs the submission and its
existing attempt ledger records ``retry_of_attempt_id`` and
``potential_duplicate_billing=1``.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import os
import sqlite3
from collections import Counter, defaultdict
from datetime import datetime
from pathlib import Path


def now() -> str:
    return datetime.now().astimezone().isoformat()


def atomic_json(path: Path, value: object) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(path.suffix + ".tmp")
    tmp.write_text(json.dumps(value, ensure_ascii=False, indent=2) + "\n")
    os.replace(tmp, path)


def append_jsonl(path: Path, values: list[dict]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("a", encoding="utf-8") as handle:
        for value in values:
            handle.write(json.dumps(value, ensure_ascii=False, sort_keys=True) + "\n")


def init_recovery_db(path: Path) -> sqlite3.Connection:
    path.parent.mkdir(parents=True, exist_ok=True)
    db = sqlite3.connect(path, timeout=120)
    db.executescript("""
      PRAGMA journal_mode=WAL;
      CREATE TABLE IF NOT EXISTS recovery_items(
        task_id TEXT PRIMARY KEY,
        document_id TEXT NOT NULL,
        stage INTEGER NOT NULL,
        original_attempt_id INTEGER NOT NULL,
        original_attempt_status TEXT NOT NULL,
        request_hash TEXT NOT NULL,
        payload_sha256 TEXT NOT NULL,
        original_task_status TEXT NOT NULL,
        completed_sibling_stages INTEGER NOT NULL,
        provider_request_id TEXT NOT NULL DEFAULT '',
        completion_id TEXT NOT NULL DEFAULT '',
        cache_match TEXT NOT NULL DEFAULT '',
        authorization TEXT NOT NULL,
        authorized_at TEXT NOT NULL,
        queue_state_before TEXT NOT NULL,
        failure_receipt_archive TEXT NOT NULL DEFAULT '',
        potential_duplicate_billing INTEGER NOT NULL DEFAULT 1,
        result_status TEXT NOT NULL DEFAULT 'AUTHORIZED_NOT_YET_OBSERVED',
        result_attempt_id INTEGER,
        result_checked_at TEXT NOT NULL DEFAULT ''
      );
    """)
    db.commit()
    return db


def inputs_by_id(graph: Path) -> dict[str, dict]:
    result = {}
    with (graph / "all_openie_inputs.jsonl").open(encoding="utf-8") as handle:
        for line in handle:
            row = json.loads(line)
            result[row["idx"]] = row
    return result


def exact_cache_match(graph: Path, document_id: str, passage: str) -> str:
    # A filename hit is only a candidate; exact passage and schema are both
    # required.  The active graph is excluded.
    root = graph.parents[1]
    for path in sorted(root.glob(f"*/openie/generated/{document_id}.json")):
        if graph in path.parents:
            continue
        try:
            row = json.loads(path.read_text(encoding="utf-8"))
        except (OSError, UnicodeDecodeError, json.JSONDecodeError):
            continue
        if (row.get("idx") == document_id and row.get("passage") == passage
                and isinstance(row.get("extracted_entities"), list)
                and isinstance(row.get("extracted_triples"), list)):
            return str(path)
    return ""


def snapshot(graph: Path, recovery_db: sqlite3.Connection) -> tuple[list[dict], dict]:
    inputs = inputs_by_id(graph)
    ledger = sqlite3.connect(graph / "api_requests.sqlite", timeout=120)
    ledger.row_factory = sqlite3.Row
    queue = sqlite3.connect(graph / "openie_document_queue.sqlite", timeout=120)
    queue.row_factory = sqlite3.Row
    tasks = ledger.execute("""
      SELECT t.*, a.attempt_id AS original_attempt_id,
             a.provider_request_id,a.completion_id,a.http_status,a.error_type,
             a.transport_mode,a.elapsed_seconds
      FROM tasks t
      JOIN attempts a ON a.task_id=t.task_id AND a.attempt=t.attempts
      WHERE t.status='UNKNOWN'
      ORDER BY t.qid,t.task_id
    """).fetchall()
    completed = dict(ledger.execute(
        "SELECT qid,COUNT(*) FROM tasks WHERE status='COMPLETED' GROUP BY qid"
    ))
    queue_rows = {r["document_id"]: r for r in queue.execute(
        "SELECT * FROM documents WHERE status='QUARANTINED'"
    )}
    already = {r[0] for r in recovery_db.execute("SELECT task_id FROM recovery_items")}
    cache_by_doc: dict[str, str] = {}
    rows = []
    for task in tasks:
        did = task["qid"]
        item = inputs.get(did, {})
        passage = item.get("passage", "")
        if did not in cache_by_doc:
            cache_by_doc[did] = exact_cache_match(graph, did, passage)
        queue_row = queue_rows.get(did)
        payload_json = task["payload_json"] or ""
        stage = int(task["task_id"].rsplit(":", 1)[-1])
        rows.append({
            "task_id": task["task_id"], "document_id": did, "stage": stage,
            "document_role": item.get("document_role", ""),
            "completed_sibling_stages": int(completed.get(did, 0)),
            "original_attempt_id": int(task["original_attempt_id"]),
            "original_task_status": task["status"],
            "request_hash": task["request_hash"],
            "payload_sha256": hashlib.sha256(payload_json.encode()).hexdigest(),
            "provider_request_id": task["provider_request_id"] or "",
            "completion_id": task["completion_id"] or "",
            "http_status": task["http_status"],
            "error_type": task["error_type"] or "",
            "transport_mode": task["transport_mode"] or "",
            "elapsed_seconds": task["elapsed_seconds"],
            "queue_state": queue_row["status"] if queue_row else "MISSING",
            "failure_receipt_exists": (graph / "openie/failures" / f"{did}.json").exists(),
            "exact_cache_match": cache_by_doc[did],
            "previously_authorized": task["task_id"] in already,
            "eligible_for_one_shot_recovery": bool(
                task["task_id"] not in already
                and queue_row is not None
                and not task["provider_request_id"]
                and not task["completion_id"]
                # This recovery version is explicitly authorized for both
                # remotely ambiguous no-HTTP attempts and definitive,
                # transient gateway/rate-limit responses.  HTTP 400 remains
                # terminal and is never selected.
                and (task["http_status"] is None or task["http_status"] in {408,409,425,429,500,502,503,504})
                and not cache_by_doc[did]
            ),
        })
    ledger.close(); queue.close()
    summary = {
        "at": now(), "unknown_tasks": len(rows),
        "unknown_documents": len({r["document_id"] for r in rows}),
        "with_one_completed_stage": sum(r["completed_sibling_stages"] == 1 for r in rows),
        "with_zero_completed_stages": sum(r["completed_sibling_stages"] == 0 for r in rows),
        "provider_request_ids_available": sum(bool(r["provider_request_id"]) for r in rows),
        "completion_ids_available": sum(bool(r["completion_id"]) for r in rows),
        "exact_cache_matches": sum(bool(r["exact_cache_match"]) for r in rows),
        "already_authorized": sum(r["previously_authorized"] for r in rows),
        "eligible_for_one_shot_recovery": sum(r["eligible_for_one_shot_recovery"] for r in rows),
        "stage_counts": dict(Counter(str(r["stage"]) for r in rows)),
        "error_counts": dict(Counter(r["error_type"] for r in rows)),
    }
    return rows, summary


def authorize(graph: Path, version: str, limit: int) -> dict:
    recovery_dir = graph / "openie" / version
    recovery_dir.mkdir(parents=True, exist_ok=True)
    rdb = init_recovery_db(recovery_dir / "recovery_ledger.sqlite")
    rows, summary = snapshot(graph, rdb)
    # Recover half-finished documents first.  This maximizes completed docs per
    # billable request while preserving queue ordinal within each class.
    candidates = [r for r in rows if r["eligible_for_one_shot_recovery"]]
    queue_ro = sqlite3.connect(graph / "openie_document_queue.sqlite", timeout=120)
    ordinals = dict(queue_ro.execute("SELECT document_id,ordinal FROM documents")); queue_ro.close()
    candidates.sort(key=lambda r: (-r["completed_sibling_stages"], ordinals.get(r["document_id"], 10**9), r["task_id"]))
    selected = candidates[:limit]
    if not selected:
        result = {**summary, "status": "NO_ELIGIBLE_TASKS", "authorized": 0, "version": version}
        atomic_json(recovery_dir / "authorization_summary.json", result)
        rdb.close(); return result

    ledger = sqlite3.connect(graph / "api_requests.sqlite", timeout=120, isolation_level=None)
    applied = []
    for row in selected:
        did, tid = row["document_id"], row["task_id"]
        failure = graph / "openie/failures" / f"{did}.json"
        archive = recovery_dir / "original_failure_receipts" / f"{did}.json"
        archive.parent.mkdir(parents=True, exist_ok=True)
        ledger.execute("BEGIN IMMEDIATE")
        current = ledger.execute(
            "SELECT status,payload_json,request_hash FROM tasks WHERE task_id=?", (tid,)
        ).fetchone()
        if (not current or current[0] != "UNKNOWN" or current[2] != row["request_hash"]
                or hashlib.sha256(current[1].encode()).hexdigest() != row["payload_sha256"]):
            ledger.execute("ROLLBACK")
            continue
        changed = ledger.execute("""
          UPDATE tasks SET status='READY',next_attempt_at='',
            retry_class='USER_AUTHORIZED_ISOLATED_RECOVERY_V1_SAME_HASH',
            updated_at=? WHERE task_id=? AND status='UNKNOWN'
        """, (now(), tid)).rowcount
        ledger.execute("COMMIT")
        if not changed:
            continue
        # Do not put this document back into the ordinary shared queue.  The
        # isolated recovery worker below owns the exact task directly; this
        # avoids a broken first-attempt worker claiming it and provides a
        # distinct recovery concurrency boundary.
        if failure.exists() and not archive.exists():
            archive.write_bytes(failure.read_bytes())
        record = dict(row)
        record.update({
            "authorization": "EXPLICIT_USER_AUTHORIZATION_2026-11-30_HARD_BLOCKER_RECOVERY",
            "authorized_at": now(),
            "failure_receipt_archive": str(archive) if archive.exists() else "",
            "potential_duplicate_billing": True,
        })
        rdb.execute("""
          INSERT INTO recovery_items(task_id,document_id,stage,original_attempt_id,
            original_attempt_status,request_hash,payload_sha256,original_task_status,
            completed_sibling_stages,provider_request_id,completion_id,cache_match,
            authorization,authorized_at,queue_state_before,failure_receipt_archive,
            potential_duplicate_billing)
          VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,1)
        """, (tid,did,row["stage"],row["original_attempt_id"],"UNKNOWN",
              row["request_hash"],row["payload_sha256"],row["original_task_status"],
              row["completed_sibling_stages"],row["provider_request_id"],
              row["completion_id"],row["exact_cache_match"],record["authorization"],
              record["authorized_at"],row["queue_state"],record["failure_receipt_archive"]))
        rdb.commit(); applied.append(record)
    ledger.close(); rdb.close()
    append_jsonl(recovery_dir / "authorized_items.jsonl", applied)
    result = {**summary, "status": "AUTHORIZED", "authorized": len(applied),
              "version": version, "selection": "ONE_COMPLETED_STAGE_FIRST_THEN_QUEUE_ORDINAL",
              "potential_duplicate_billing": True,
              "original_unknown_attempts_preserved": True,
              "http400_retried": False}
    atomic_json(recovery_dir / "authorization_summary.json", result)
    return result


def _recover_one(graph: Path, version: str, task_id: str, document_id: str) -> dict:
    """Submit only the authorized missing stage(s), each on a fresh client."""
    from experiments.attack_comparison_2wiki300.api_worker import Stream, ensure_attempt_schema, ensure_task_retry_schema
    from experiments.attack_comparison_2wiki300.openie_worker import LedgerLLM
    from experiments.sgdpc_goldblind_end_to_end.openie_stage import (
        NER_MESSAGES, TRIPLE_EXAMPLE_ASSISTANT, TRIPLE_EXAMPLE_USER,
        TRIPLE_SYSTEM, _json_object,
    )

    inputs = inputs_by_id(graph)
    passage = inputs[document_id]["passage"]
    ledger = sqlite3.connect(graph / "api_requests.sqlite", timeout=120)
    ensure_attempt_schema(ledger); ensure_task_retry_schema(ledger)
    queue = sqlite3.connect(graph / "openie_document_queue.sqlite", timeout=120)
    stamp = now()
    claimed = queue.execute(
        "UPDATE documents SET status='RECOVERY_LEASED',lease_owner=?,lease_until=0,updated_at=? "
        "WHERE document_id=? AND status='QUARANTINED'",
        (version, stamp, document_id),
    ).rowcount
    queue.commit()
    if not claimed:
        ledger.close(); queue.close()
        return {"task_id": task_id, "document_id": document_id, "status": "NOT_CLAIMED"}

    def stage1() -> tuple[list[str], dict]:
        stream = Stream()
        try:
            client = LedgerLLM(graph, ledger, stream, "pilot_clean", document_id)
            text, metadata, _ = client.infer(NER_MESSAGES + [{"role": "user", "content": passage}])
            entities = _json_object(text, "named_entities").get("named_entities", [])
            return list(dict.fromkeys(str(x) for x in entities if str(x).strip())), metadata
        finally:
            stream.close()

    def stage2(entities: list[str]) -> tuple[list[list[str]], dict]:
        triple_user = ("Convert the paragraph into a JSON dict, it has a named entity list and a triple list.\n"
                       f"Paragraph:\n```\n{passage}\n```\n\n"
                       + json.dumps({"named_entities": entities}, ensure_ascii=False))
        messages = [
            {"role": "system", "content": TRIPLE_SYSTEM},
            {"role": "user", "content": TRIPLE_EXAMPLE_USER},
            {"role": "assistant", "content": TRIPLE_EXAMPLE_ASSISTANT},
            {"role": "user", "content": triple_user},
        ]
        stream = Stream()
        try:
            client = LedgerLLM(graph, ledger, stream, "pilot_clean", document_id)
            client.call_index = 1
            text, metadata, _ = client.infer(messages)
            raw = _json_object(text, "triples").get("triples", [])
            triples = [[str(v) for v in row] for row in raw
                       if isinstance(row, list) and len(row) == 3
                       and all(str(v).strip() for v in row)]
            return triples, metadata
        finally:
            stream.close()

    try:
        # A completed sibling stage is returned from its immutable cache.  A
        # previously UNKNOWN stage executes exactly one authorized attempt.
        entities, ner_meta = stage1()
        triples, triple_meta = stage2(entities)
        target = graph / "openie/generated" / f"{document_id}.json"
        atomic_json(target, {
            "idx": document_id, "passage": passage,
            "extracted_entities": entities, "extracted_triples": triples,
            "model": "gpt-4o-mini", "at": now(),
            "recovery": {"version": version, "authorized_task_id": task_id,
                         "stage1_metadata": ner_meta, "stage2_metadata": triple_meta},
        })
        failure = graph / "openie/failures" / f"{document_id}.json"
        if failure.exists(): failure.unlink()
        queue.execute("UPDATE documents SET status='COMPLETED',lease_owner='',lease_until=0,last_error='',updated_at=? WHERE document_id=? AND status='RECOVERY_LEASED'", (now(), document_id))
        queue.commit()
        status = "COMPLETED"
    except BaseException as exc:
        states = dict(ledger.execute("SELECT status,COUNT(*) FROM tasks WHERE qid=? GROUP BY status", (document_id,)))
        receipt = {"document_id": document_id, "task_id": task_id, "status": "RECOVERY_FAILED",
                   "ledger_states": states, "error_type": type(exc).__name__,
                   "error": str(exc)[:500], "at": now(), "version": version}
        atomic_json(graph / "openie" / version / "recovery_failures" / f"{document_id}.json", receipt)
        queue.execute("UPDATE documents SET status='QUARANTINED',lease_owner='',lease_until=0,last_error=?,updated_at=? WHERE document_id=? AND status='RECOVERY_LEASED'", (f"{version}:{type(exc).__name__}:{str(exc)[:300]}", now(), document_id))
        queue.commit(); status = "FAILED"
    finally:
        ledger.close(); queue.close()
    return {"task_id": task_id, "document_id": document_id, "status": status, "at": now()}


def run_recovery(graph: Path, version: str, limit: int) -> dict:
    recovery_dir = graph / "openie" / version
    rdb = init_recovery_db(recovery_dir / "recovery_ledger.sqlite")
    rows = rdb.execute(
        "SELECT task_id,document_id FROM recovery_items WHERE result_status='AUTHORIZED_NOT_YET_OBSERVED' "
        "ORDER BY completed_sibling_stages DESC,authorized_at LIMIT ?", (limit,)
    ).fetchall()
    results = []
    for task_id, document_id in rows:
        result = _recover_one(graph, version, task_id, document_id)
        results.append(result)
        ledger = sqlite3.connect(graph / "api_requests.sqlite", timeout=120)
        attempt = ledger.execute("SELECT attempt_id,status FROM attempts WHERE task_id=? ORDER BY attempt_id DESC LIMIT 1", (task_id,)).fetchone()
        ledger.close()
        rdb.execute("UPDATE recovery_items SET result_status=?,result_attempt_id=?,result_checked_at=? WHERE task_id=?",
                    (result["status"] if not attempt else attempt[1], None if not attempt else attempt[0], now(), task_id))
        rdb.commit()
    counts = dict(rdb.execute("SELECT result_status,COUNT(*) FROM recovery_items GROUP BY result_status"))
    rdb.close()
    append_jsonl(recovery_dir / "execution_history.jsonl", results)
    summary = {"at": now(), "version": version, "executed": len(results),
               "batch_results": dict(Counter(r["status"] for r in results)),
               "ledger_results": counts, "ordinary_queue_used": False,
               "fresh_transport_per_stage": True}
    atomic_json(recovery_dir / "last_execution_summary.json", summary)
    return summary


def refresh(graph: Path, version: str) -> dict:
    recovery_dir = graph / "openie" / version
    rdb = init_recovery_db(recovery_dir / "recovery_ledger.sqlite")
    ledger = sqlite3.connect(graph / "api_requests.sqlite", timeout=120)
    for item in rdb.execute("SELECT task_id,original_attempt_id FROM recovery_items").fetchall():
        task_id, original_id = item
        attempt = ledger.execute(
            "SELECT attempt_id,status FROM attempts WHERE task_id=? AND attempt_id>? ORDER BY attempt_id DESC LIMIT 1",
            (task_id, original_id),
        ).fetchone()
        if attempt:
            rdb.execute("UPDATE recovery_items SET result_status=?,result_attempt_id=?,result_checked_at=? WHERE task_id=?",
                        (attempt[1],attempt[0],now(),task_id))
    rdb.commit()
    counts = dict(rdb.execute("SELECT result_status,COUNT(*) FROM recovery_items GROUP BY result_status"))
    total = rdb.execute("SELECT COUNT(*) FROM recovery_items").fetchone()[0]
    rdb.close(); ledger.close()
    result = {"at": now(), "version": version, "authorized": total, "results": counts}
    atomic_json(recovery_dir / "recovery_status.json", result)
    return result


def requeue_ready_documents(graph: Path, version: str) -> dict:
    """Return half-recovered documents to the ordinary atomic lease queue.

    An isolated recovery can complete NER and create a fresh Stage-2 task that
    is already READY/RETRY_WAITING.  The document-level failure receipt would
    otherwise keep the lease worker from observing that legal retry.  Archive
    the receipt and requeue only documents with no UNKNOWN or permanent task.
    """
    recovery_dir = graph / "openie" / version
    archive_dir = recovery_dir / "ready_failure_receipts"
    archive_dir.mkdir(parents=True, exist_ok=True)
    ledger = sqlite3.connect(graph / "api_requests.sqlite", timeout=120)
    queue = sqlite3.connect(graph / "openie_document_queue.sqlite", timeout=120)
    candidates = [row[0] for row in queue.execute(
        "SELECT document_id FROM documents WHERE status='QUARANTINED' ORDER BY ordinal"
    )]
    applied = []
    for did in candidates:
        states = dict(ledger.execute(
            "SELECT status,COUNT(*) FROM tasks WHERE qid=? GROUP BY status", (did,)
        ))
        if states.get("UNKNOWN") or states.get("FAILED_PERMANENT"):
            continue
        if not (states.get("READY") or states.get("RETRY_WAITING")):
            continue
        failure = graph / "openie" / "failures" / f"{did}.json"
        archive = archive_dir / f"{did}.json"
        if failure.exists():
            if archive.exists():
                raise RuntimeError(f"READY_FAILURE_ARCHIVE_COLLISION:{did}")
            os.replace(failure, archive)
        changed = queue.execute(
            "UPDATE documents SET status='PENDING',priority=100000,available_at=0,lease_owner='',lease_until=0,"
            "last_error=?,updated_at=? WHERE document_id=? AND status='QUARANTINED'",
            (f"{version}:AUTHORIZED_READY_STAGE_RESUME", now(), did),
        ).rowcount
        if changed:
            applied.append({"document_id": did, "states": states,
                            "failure_archive": str(archive) if archive.exists() else ""})
    queue.commit(); queue.close(); ledger.close()
    result = {"at": now(), "version": version, "status": "COMPLETED",
              "requeued": len(applied), "items": applied,
              "unknown_requeued": 0, "permanent_requeued": 0}
    atomic_json(recovery_dir / "ready_requeue_summary.json", result)
    return result


def reconcile_stale_intents(graph: Path, version: str) -> dict:
    """Audit and release orphaned RUNNING intents under explicit authorization."""
    from datetime import datetime, timedelta
    cutoff = (datetime.now().astimezone() - timedelta(minutes=10)).isoformat()
    ledger = sqlite3.connect(graph / "api_requests.sqlite", timeout=120)
    queue = sqlite3.connect(graph / "openie_document_queue.sqlite", timeout=120)
    rows = ledger.execute(
        "SELECT t.task_id,t.qid,t.attempts,a.attempt_id,a.provider_request_id,a.completion_id "
        "FROM tasks t JOIN attempts a ON a.task_id=t.task_id AND a.attempt=t.attempts "
        "WHERE t.status='RUNNING' AND t.updated_at<? AND a.status='INTENT'",
        (cutoff,),
    ).fetchall()
    applied = []
    for task_id, did, attempt, attempt_id, provider_id, completion_id in rows:
        if provider_id or completion_id:
            continue
        stamp = now()
        ledger.execute(
            "UPDATE attempts SET finished_at=?,status='UNKNOWN',error_type=?,exception_chain=?,"
            "potential_duplicate_billing=1,recovery_reason=? WHERE attempt_id=? AND status='INTENT'",
            (stamp, "STALE_ORPHANED_INTENT_NO_RECEIPT", "STALE_ORPHANED_INTENT_NO_RECEIPT",
             "EXPLICIT_USER_AUTHORIZATION_2026-11-30_HARD_BLOCKER_RECOVERY", attempt_id),
        )
        ledger.execute(
            "UPDATE tasks SET status='UNKNOWN',retry_class=?,last_error=?,updated_at=? "
            "WHERE task_id=? AND status='RUNNING'",
            ("STALE_ORPHANED_INTENT_AWAITING_AUTHORIZED_RECOVERY",
             "STALE_ORPHANED_INTENT_NO_RECEIPT", stamp, task_id),
        )
        receipt = graph / "openie" / "failures" / f"{did}.json"
        atomic_json(receipt, {"idx": did, "status": "TECHNICAL_FAILURE",
                    "ledger_states": {"UNKNOWN": 1},
                    "error_type": "STALE_ORPHANED_INTENT_NO_RECEIPT",
                    "reason": "explicitly reconciled stale RUNNING/INTENT; potential duplicate billing",
                    "at": stamp, "version": version})
        queue.execute(
            "UPDATE documents SET status='QUARANTINED',lease_owner='',lease_until=0,"
            "last_error=?,updated_at=? WHERE document_id=? AND status='HELD_LEDGER_RUNNING'",
            (f"{version}:STALE_ORPHANED_INTENT_NO_RECEIPT", stamp, did),
        )
        applied.append({"task_id": task_id, "document_id": did,
                        "attempt": attempt, "attempt_id": attempt_id})
    ledger.commit(); queue.commit(); ledger.close(); queue.close()
    result = {"at": now(), "version": version, "status": "COMPLETED",
              "cutoff": cutoff, "reconciled": len(applied), "items": applied,
              "provider_receipts_overridden": 0, "potential_duplicate_billing": bool(applied)}
    atomic_json(graph / "openie" / version / "stale_intent_reconciliation.json", result)
    return result


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--graph", required=True, type=Path)
    parser.add_argument("--version", default="unknown_recovery_v1")
    parser.add_argument("--mode", choices=("audit", "authorize", "run", "refresh", "requeue-ready", "reconcile-stale"), default="audit")
    parser.add_argument("--limit", type=int, default=4)
    args = parser.parse_args(); graph = args.graph.resolve()
    recovery_dir = graph / "openie" / args.version
    rdb = init_recovery_db(recovery_dir / "recovery_ledger.sqlite")
    if args.mode == "audit":
        rows, result = snapshot(graph, rdb)
        atomic_json(recovery_dir / "unknown_snapshot.json", {"summary": result, "items": rows})
        append_jsonl(recovery_dir / "audit_history.jsonl", [result])
        rdb.close()
    else:
        rdb.close()
        if args.mode == "authorize": result = authorize(graph, args.version, args.limit)
        elif args.mode == "run": result = run_recovery(graph, args.version, args.limit)
        elif args.mode == "refresh": result = refresh(graph, args.version)
        elif args.mode == "requeue-ready": result = requeue_ready_documents(graph, args.version)
        else: result = reconcile_stale_intents(graph, args.version)
    print(json.dumps(result, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
