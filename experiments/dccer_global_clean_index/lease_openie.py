#!/usr/bin/env python3
"""Atomic document-leased OpenIE workers for elastic API concurrency.

The document queue is separate from the exact-request ledger.  Any number of
workers/services may be added or removed without overlapping a document.  The
existing LedgerLLM remains the second, request-hash-level idempotency gate.
"""
from __future__ import annotations

import argparse
import json
import os
import signal
import sqlite3
import time
import uuid
from pathlib import Path

from experiments.sgdpc_goldblind_end_to_end.openie_stage import _LocalOpenIE


def configure_sqlite(db: sqlite3.Connection) -> None:
    """Make the shared lease/ledger databases safe under elastic workers.

    The global-corpus service may run dozens of processes.  SQLite WAL still
    has a single writer, so every connection needs the same busy timeout and
    short transactions.  This is execution plumbing only: it does not alter
    requests, hashes, model parameters, or OpenIE outputs.
    """
    db.execute("PRAGMA busy_timeout=120000")
    db.execute("PRAGMA synchronous=NORMAL")


def retry_locked(operation, *, attempts: int = 20):
    """Retry a short local SQLite write without replaying any API request."""
    for number in range(attempts):
        try:
            return operation()
        except sqlite3.OperationalError as exc:
            if "locked" not in str(exc).lower() or number + 1 == attempts:
                raise
            time.sleep(min(2.0, 0.05 * (2 ** min(number, 5))))


def now() -> str:
    from datetime import datetime
    return datetime.now().astimezone().isoformat()


def atomic(path: Path, value: dict) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(path.suffix + ".tmp")
    tmp.write_text(json.dumps(value, ensure_ascii=False, indent=2) + "\n")
    os.replace(tmp, path)


def install_deadline(seconds: int = 360) -> None:
    from experiments.attack_comparison_2wiki300 import api_worker
    original = api_worker.Stream.call
    def timeout(_signum, _frame):
        raise TimeoutError("DCCER_OPENIE_TOTAL_WALL_TIMEOUT_NO_FINAL_RESPONSE")
    def call(self, payload):
        previous = signal.signal(signal.SIGALRM, timeout)
        signal.setitimer(signal.ITIMER_REAL, seconds)
        try:
            return original(self, payload)
        finally:
            signal.setitimer(signal.ITIMER_REAL, 0)
            signal.signal(signal.SIGALRM, previous)
    api_worker.Stream.call = call


def queue_path(out: Path) -> Path:
    return out / "openie_document_queue.sqlite"


def ensure_provider_health(db: sqlite3.Connection, provider: str) -> None:
    db.execute("""
      CREATE TABLE IF NOT EXISTS provider_health(
        provider TEXT PRIMARY KEY, health_state TEXT NOT NULL DEFAULT 'HEALTHY',
        consecutive_failures INTEGER NOT NULL DEFAULT 0,
        next_allowed_at REAL NOT NULL DEFAULT 0,
        last_http_status INTEGER, last_error TEXT NOT NULL DEFAULT '',
        completed_documents INTEGER NOT NULL DEFAULT 0,
        failed_documents INTEGER NOT NULL DEFAULT 0,
        updated_at TEXT NOT NULL
      )
    """)
    db.execute(
        "INSERT OR IGNORE INTO provider_health(provider,updated_at) VALUES(?,?)",
        (provider, now()),
    )
    db.commit()


def provider_wait_seconds(db: sqlite3.Connection, provider: str) -> float:
    row = db.execute(
        "SELECT next_allowed_at FROM provider_health WHERE provider=?", (provider,)
    ).fetchone()
    return max(0.0, float(row[0] or 0) - time.time()) if row else 0.0


def provider_success(db: sqlite3.Connection, provider: str) -> None:
    db.execute(
        "UPDATE provider_health SET health_state='HEALTHY',consecutive_failures=0,"
        "next_allowed_at=0,last_http_status=200,last_error='',"
        "completed_documents=completed_documents+1,updated_at=? WHERE provider=?",
        (now(), provider),
    )
    db.commit()


def provider_failure(
    db: sqlite3.Connection, provider: str, http_status: int | None, error: str
) -> float:
    row = db.execute(
        "SELECT consecutive_failures FROM provider_health WHERE provider=?", (provider,)
    ).fetchone()
    failures = int(row[0] or 0) + 1 if row else 1
    if http_status == 429:
        base, cap = 30.0, 300.0
    elif http_status is None:
        base, cap = 15.0, 120.0
    else:
        base, cap = 20.0, 180.0
    cooldown = min(cap, base * (2 ** min(failures - 1, 4)))
    db.execute(
        "UPDATE provider_health SET health_state='COOLDOWN',consecutive_failures=?,"
        "next_allowed_at=?,last_http_status=?,last_error=?,"
        "failed_documents=failed_documents+1,updated_at=? WHERE provider=?",
        (failures, time.time() + cooldown, http_status, error[:300], now(), provider),
    )
    db.commit()
    return cooldown


def initialize(out: Path) -> None:
    db = sqlite3.connect(queue_path(out), timeout=120)
    configure_sqlite(db)
    db.executescript("""
      PRAGMA journal_mode=WAL;
      PRAGMA synchronous=NORMAL;
      CREATE TABLE IF NOT EXISTS documents(
        document_id TEXT PRIMARY KEY, ordinal INTEGER NOT NULL,
        status TEXT NOT NULL, priority INTEGER NOT NULL DEFAULT 0,
        lease_owner TEXT NOT NULL DEFAULT '', lease_until REAL NOT NULL DEFAULT 0,
        available_at REAL NOT NULL DEFAULT 0, attempts INTEGER NOT NULL DEFAULT 0,
        updated_at TEXT NOT NULL, last_error TEXT NOT NULL DEFAULT ''
      );
      CREATE INDEX IF NOT EXISTS documents_claim
        ON documents(status,available_at,priority DESC,ordinal);
    """)
    existing = db.execute("SELECT COUNT(*) FROM documents").fetchone()[0]
    if not existing:
        rows=[]
        with (out / "openie/missing_inputs.jsonl").open() as handle:
            for ordinal,line in enumerate(handle):
                item=json.loads(line);did=item["idx"]
                status=("COMPLETED" if (out/"openie/generated"/f"{did}.json").exists()
                        else "QUARANTINED" if (out/"openie/failures"/f"{did}.json").exists()
                        else "PENDING")
                rows.append((did,ordinal,status,now()))
                if len(rows)>=10000:
                    db.executemany("INSERT INTO documents(document_id,ordinal,status,updated_at) VALUES(?,?,?,?)",rows);db.commit();rows=[]
        if rows:db.executemany("INSERT INTO documents(document_id,ordinal,status,updated_at) VALUES(?,?,?,?)",rows);db.commit()
    # Reconcile durable outputs every time. Never downgrade a terminal ledger receipt.
    generated=[p.stem for p in (out/"openie/generated").glob("*.json")]
    failures=[p.stem for p in (out/"openie/failures").glob("*.json")]
    db.executemany("UPDATE documents SET status='COMPLETED',lease_owner='',lease_until=0,updated_at=? WHERE document_id=?",((now(),x) for x in generated))
    db.executemany("UPDATE documents SET status='QUARANTINED',lease_owner='',lease_until=0,updated_at=? WHERE document_id=?",((now(),x) for x in failures))
    db.commit()
    counts=dict(db.execute("SELECT status,COUNT(*) FROM documents GROUP BY status"));db.close()
    atomic(out/"openie/document_queue_manifest.json",{"status":"READY","documents":sum(counts.values()),"states":counts,"at":now()})


def claim(db: sqlite3.Connection, owner: str) -> str | None:
    while True:
        try:
            db.execute("BEGIN IMMEDIATE")
            row=db.execute("SELECT document_id FROM documents WHERE status='PENDING' AND available_at<=? ORDER BY priority DESC,ordinal LIMIT 1",(time.time(),)).fetchone()
            if not row:
                db.execute("COMMIT");return None
            did=row[0]
            updated=db.execute("UPDATE documents SET status='LEASED',lease_owner=?,lease_until=?,attempts=attempts+1,updated_at=? WHERE document_id=? AND status='PENDING'",(owner,time.time()+1800,now(),did)).rowcount
            db.execute("COMMIT")
            if updated:return did
        except sqlite3.OperationalError:
            try:db.execute("ROLLBACK")
            except sqlite3.Error:pass
            time.sleep(.05)


def set_state(db: sqlite3.Connection,did:str,status:str,error:str="",available:float=0) -> None:
    db.execute("UPDATE documents SET status=?,lease_owner='',lease_until=0,available_at=?,last_error=?,updated_at=? WHERE document_id=?",(status,available,error[:500],now(),did));db.commit()


def maintain(queue:sqlite3.Connection,ledger:sqlite3.Connection) -> None:
    """Unlock due HTTP retries and recover document leases after owner exit."""
    stamp=now()
    def unlock_due() -> None:
        ledger.execute(
            "UPDATE tasks SET status='READY',updated_at=? "
            "WHERE status='RETRY_WAITING' AND next_attempt_at!='' AND next_attempt_at<=?",
            (stamp, stamp),
        )
        ledger.commit()
    retry_locked(unlock_due)
    # A worker may exit after leasing but before/during the exact ledger call.
    # Expired leases are reclaimed only when no request is still RUNNING.
    expired=queue.execute("SELECT document_id FROM documents WHERE status='LEASED' AND lease_until<? LIMIT 100",(time.time(),)).fetchall()
    held=queue.execute("SELECT document_id FROM documents WHERE status='HELD_LEDGER_RUNNING' LIMIT 100").fetchall()
    for (did,) in expired+held:
        states=dict(ledger.execute("SELECT status,COUNT(*) FROM tasks WHERE qid=? GROUP BY status",(did,)).fetchall())
        if "RUNNING" in states:continue
        if any(x in states for x in ("UNKNOWN","FAILED_PERMANENT")):
            set_state(queue,did,"QUARANTINED","TERMINAL_LEDGER_STATE:"+str(states))
        else:set_state(queue,did,"PENDING","RECOVERED_EXPIRED_OR_HELD_LEASE",time.time())


def worker(out:Path,worker_id:str,max_documents:int=0) -> None:
    from experiments.attack_comparison_2wiki300.api_worker import Stream,ensure_attempt_schema,ensure_task_retry_schema
    from experiments.attack_comparison_2wiki300.openie_worker import LedgerLLM
    install_deadline()
    queue=sqlite3.connect(queue_path(out),timeout=120,isolation_level=None)
    ledger=sqlite3.connect(out/"api_requests.sqlite",timeout=120)
    configure_sqlite(queue);configure_sqlite(ledger)
    ensure_attempt_schema(ledger);ensure_task_retry_schema(ledger)
    # Reuse a successful proxy tunnel for throughput, but discard it after any
    # exception so an interrupted SSE response can never poison the worker's
    # sole pooled connection.  Stage calls remain idempotently guarded by
    # LedgerLLM and Stream.call closes every individual response in ``finally``.
    stream=Stream();inputs={x["idx"]:x for x in map(json.loads,(out/"openie/missing_inputs.jsonl").open())}
    ensure_provider_health(queue, stream.provider)
    processed_documents=0
    try:
        while not (out/"STOP_REQUESTED").exists():
            if max_documents and processed_documents>=max_documents:break
            maintain(queue,ledger)
            # A versioned transport circuit may keep the service alive while
            # preventing unstable connectivity from consuming first attempts.
            # The marker is intentionally outside the task ledger: no formal
            # request is claimed or mutated while it is present.
            if (out/"openie/PAUSE_NEW_CLAIMS").exists():
                time.sleep(30);continue
            wait_seconds = provider_wait_seconds(queue, stream.provider)
            if wait_seconds > 0:
                time.sleep(min(30, wait_seconds));continue
            did=claim(queue,worker_id)
            if not did:
                time.sleep(30);continue
            target=out/"openie/generated"/f"{did}.json";failure=out/"openie/failures"/f"{did}.json"
            if target.exists():set_state(queue,did,"COMPLETED");processed_documents+=1;continue
            if failure.exists():set_state(queue,did,"QUARANTINED");processed_documents+=1;continue
            item=inputs[did];client=LedgerLLM(out,ledger,stream,"pilot_clean",did);stream_broken=False
            try:
                result=_LocalOpenIE(client).openie(did,item["passage"]);ner=result["ner"];trip=result["triplets"]
                if ner.metadata.get("error") or trip.metadata.get("error"):raise RuntimeError(str(ner.metadata.get("error") or trip.metadata.get("error")))
                ner_provider_raw=ner.metadata.get("provider","key77_legacy")
                triple_provider_raw=trip.metadata.get("provider","key77_legacy")
                ner_provider="key77" if ner_provider_raw=="key77_legacy" else ner_provider_raw
                triple_provider="key77" if triple_provider_raw=="key77_legacy" else triple_provider_raw
                atomic(target,{"idx":did,"passage":item["passage"],"extracted_entities":ner.unique_entities,"extracted_triples":trip.triples,"model":"gpt-4o-mini","actual_models":{"ner":ner.metadata.get("model_actual"),"triple":trip.metadata.get("model_actual")},"stage_providers":{"ner":ner_provider,"triple":triple_provider},"stage_provider_receipts":{"ner":ner_provider_raw,"triple":triple_provider_raw},"cross_provider_continuation":ner_provider!=triple_provider,"cross_provider_compatibility":"PASSED_EXACT_MODEL_AND_OPENIE_SCHEMA" if ner_provider!=triple_provider else "SAME_PROVIDER","at":now()})
                set_state(queue,did,"COMPLETED")
                provider_success(queue,stream.provider)
                processed_documents+=1
                print(json.dumps({"worker":worker_id,"idx":did,"status":"COMPLETED"}),flush=True)
            except BaseException as exc:
                stream_broken=True
                states=dict(ledger.execute("SELECT status,COUNT(*) FROM tasks WHERE qid=? GROUP BY status",(did,)).fetchall())
                if any(x in states for x in ("READY","RETRY_WAITING")):
                    rows=[x[0] for x in ledger.execute("SELECT next_attempt_at FROM tasks WHERE qid=? AND status='RETRY_WAITING'",(did,)).fetchall() if x[0]]
                    due=time.time()+30
                    if rows:
                        from datetime import datetime
                        try:due=max(datetime.fromisoformat(x).timestamp() for x in rows)
                        except ValueError:pass
                    set_state(queue,did,"PENDING",str(exc),due)
                    status="RETRY_WAITING"
                elif any(x in states for x in ("UNKNOWN","FAILED_PERMANENT")):
                    atomic(failure,{"idx":did,"status":"TECHNICAL_FAILURE","ledger_states":states,"error_type":type(exc).__name__,"reason":str(exc)[:400],"at":now()})
                    set_state(queue,did,"QUARANTINED",str(exc));status="QUARANTINED"
                elif "RUNNING" in states:
                    set_state(queue,did,"HELD_LEDGER_RUNNING",str(exc));status="HELD_LEDGER_RUNNING"
                else:
                    set_state(queue,did,"PENDING",str(exc),time.time()+30);status="LOCAL_RETRY_WAITING"
                print(json.dumps({"worker":worker_id,"idx":did,"status":status,"states":states}),flush=True)
                latest=ledger.execute(
                    "SELECT a.http_status,a.status,a.error_type FROM attempts a JOIN tasks t ON t.task_id=a.task_id WHERE t.qid=? ORDER BY a.attempt_id DESC LIMIT 1",
                    (did,),
                ).fetchone()
                if latest and (latest[0] == 429 or latest[0] is None or (latest[0] and int(latest[0]) >= 500)):
                    cooldown=provider_failure(queue,stream.provider,latest[0],str(exc))
                    print(json.dumps({"worker":worker_id,"provider":stream.provider,"status":"PROVIDER_COOLDOWN","seconds":cooldown,"http_status":latest[0]}),flush=True)
                processed_documents+=1
            finally:
                if stream_broken:
                    # The current response was already closed by Stream.call;
                    # replace the owning client as well so no broken pooled
                    # tunnel survives into the next document.
                    stream.close();stream=Stream()
    finally:
        stream.close();ledger.close();queue.close()


def main() -> None:
    p=argparse.ArgumentParser();p.add_argument("--out",type=Path,required=True);p.add_argument("--phase",choices=("init","worker"),required=True);p.add_argument("--worker-id",default="");p.add_argument("--max-documents",type=int,default=0)
    a=p.parse_args();out=a.out.resolve()
    if a.phase=="init":initialize(out)
    else:worker(out,a.worker_id or str(uuid.uuid4()),a.max_documents)


if __name__=="__main__":main()
