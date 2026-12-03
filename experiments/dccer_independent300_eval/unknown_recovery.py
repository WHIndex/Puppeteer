"""Versioned unattended recovery for transient independent300 OpenIE UNKNOWNs.

Authorization is deliberately separate from submission.  It preserves the
logical request hash and prior attempt, requeues one document, and lets the
normal lease worker create a new Attempt with retry lineage and potential
duplicate billing.  Completed sibling stages remain immutable cache hits.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import os
import shutil
import sqlite3
import time
from datetime import datetime
from pathlib import Path


ROOT = Path(__file__).resolve().parents[2]
OPENIE = ROOT / "runs/20261129_204533_dccer_fixed900_large_scale_execution/independent_worker/graph_openie"
TRANSIENT_HTTP = {408,409,425,429,500,502,503,504}
DETERMINISTIC_MARKERS = (
    "HTTP_400", "BADREQUEST", "CONTENT_POLICY", "SAFETY_POLICY", "INPUT_HASH_MISMATCH",
    "SCHEMA", "JSON_SCHEMA", "UNEXPECTED_ACTUAL_MODEL", "MODEL_CONTRACT", "INTEGRITY",
    "NON_RETRYABLE", "DETERMINISTIC", "VALIDATION_RETRY_LIMIT_REACHED",
)


def now() -> str: return datetime.now().astimezone().isoformat(timespec="seconds")


def control_db(graph: Path) -> sqlite3.Connection:
    path=graph/"openie/automatic_unknown_recovery/recovery_control.sqlite";path.parent.mkdir(parents=True,exist_ok=True)
    db=sqlite3.connect(path,timeout=120)
    db.executescript("""
      PRAGMA journal_mode=WAL;
      CREATE TABLE IF NOT EXISTS authorizations(
        task_id TEXT NOT NULL, cycle INTEGER NOT NULL, document_id TEXT NOT NULL,
        request_hash TEXT NOT NULL, source_attempt_id INTEGER NOT NULL,
        source_attempt_status TEXT NOT NULL, source_http_status INTEGER,
        source_error TEXT NOT NULL, authorized_at TEXT NOT NULL,
        next_allowed_at REAL NOT NULL, retry_class TEXT NOT NULL,
        potential_duplicate_billing INTEGER NOT NULL DEFAULT 1,
        failure_receipt_archive TEXT NOT NULL DEFAULT '',
        PRIMARY KEY(task_id,cycle));
      CREATE TABLE IF NOT EXISTS events(
        event_id INTEGER PRIMARY KEY AUTOINCREMENT,at TEXT NOT NULL,event TEXT NOT NULL,
        task_id TEXT NOT NULL DEFAULT '',document_id TEXT NOT NULL DEFAULT '',detail_json TEXT NOT NULL);
    """);db.commit();return db


def _columns(db: sqlite3.Connection, table: str) -> set[str]:
    return {row[1] for row in db.execute(f"PRAGMA table_info({table})")}


def classify(http_status, error: str, retry_class: str) -> str:
    text=(error+" "+retry_class).upper()
    if http_status == 400 or any(marker in text for marker in DETERMINISTIC_MARKERS): return "DETERMINISTIC_TERMINAL"
    if http_status is None or http_status in TRANSIENT_HTTP: return "TRANSIENT_RECOVERABLE"
    return "DETERMINISTIC_TERMINAL"


def candidates(graph: Path = OPENIE) -> list[dict]:
    ledger_path=graph/"api_requests.sqlite";queue_path=graph/"openie_document_queue.sqlite"
    if not ledger_path.exists() or not queue_path.exists(): return []
    ledger=sqlite3.connect(f"file:{ledger_path}?mode=ro",uri=True,timeout=120);ledger.row_factory=sqlite3.Row
    queue=sqlite3.connect(f"file:{queue_path}?mode=ro",uri=True,timeout=120);queue.row_factory=sqlite3.Row
    control=control_db(graph);control.row_factory=sqlite3.Row
    attempt_cols=_columns(ledger,"attempts");task_cols=_columns(ledger,"tasks")
    qrows={row["document_id"]:dict(row) for row in queue.execute("SELECT * FROM documents WHERE status='QUARANTINED'")}
    result=[]
    for task in ledger.execute("SELECT * FROM tasks WHERE status IN ('UNKNOWN','FAILED_PERMANENT') ORDER BY qid,task_id"):
        did=task["qid"]
        if did not in qrows: continue
        attempt=ledger.execute("SELECT * FROM attempts WHERE task_id=? ORDER BY attempt_id DESC LIMIT 1",(task["task_id"],)).fetchone()
        http_status=attempt["http_status"] if attempt and "http_status" in attempt_cols else None
        attempt_status=attempt["status"] if attempt else "MISSING"
        error=" ".join(str(value or "") for value in (
            task["last_error"] if "last_error" in task_cols else "",
            attempt["error_type"] if attempt and "error_type" in attempt_cols else "",
            attempt["exception_chain"] if attempt and "exception_chain" in attempt_cols else ""))
        retry_class=task["retry_class"] if "retry_class" in task_cols else ""
        kind=classify(http_status,error,retry_class)
        previous=control.execute("SELECT COALESCE(MAX(cycle),0),COALESCE(MAX(next_allowed_at),0) FROM authorizations WHERE task_id=?",(task["task_id"],)).fetchone()
        result.append({"task_id":task["task_id"],"document_id":did,"status":task["status"],
                       "request_hash":task["request_hash"],"attempt_id":int(attempt["attempt_id"] if attempt else 0),
                       "attempt_status":attempt_status,"http_status":http_status,"error":error[:500],
                       "retry_class":retry_class,"classification":kind,"completed_sibling_stages":ledger.execute(
                           "SELECT COUNT(*) FROM tasks WHERE qid=? AND status='COMPLETED'",(did,)).fetchone()[0],
                       "cycle":int(previous[0])+1,"next_allowed_at":float(previous[1]),
                       "due":kind=="TRANSIENT_RECOVERABLE" and time.time()>=float(previous[1])})
    ledger.close();queue.close();control.close();return result


def summary(graph: Path = OPENIE) -> dict:
    rows=candidates(graph);queue_path=graph/"openie_document_queue.sqlite";qstates={}
    if queue_path.exists():
        db=sqlite3.connect(f"file:{queue_path}?mode=ro",uri=True);qstates=dict(db.execute("SELECT status,COUNT(*) FROM documents GROUP BY status"));db.close()
    transient=[row for row in rows if row["classification"]=="TRANSIENT_RECOVERABLE"]
    deterministic=[row for row in rows if row["classification"]=="DETERMINISTIC_TERMINAL"]
    future=[row["next_allowed_at"] for row in transient if not row["due"]]
    authorized_ready=0
    ledger_path=graph/"api_requests.sqlite"
    if ledger_path.exists():
        db=sqlite3.connect(f"file:{ledger_path}?mode=ro",uri=True)
        if "retry_class" in _columns(db,"tasks"):
            authorized_ready=db.execute("SELECT COUNT(DISTINCT qid) FROM tasks WHERE status='READY' AND retry_class LIKE 'AUTO_VERSIONED_TRANSIENT_RECOVERY_%'").fetchone()[0]
        db.close()
    return {"queue_states":qstates,"ordinary_active":sum(qstates.get(key,0) for key in ("PENDING","LEASED","HELD_LEDGER_RUNNING","RECOVERY_LEASED")),
            "transient_unknown_tasks":len(transient),"due_recoveries":sum(row["due"] for row in transient),
            "cooldown_recoveries":sum(not row["due"] for row in transient),"next_recovery_at":min(future) if future else None,
            "deterministic_terminal_tasks":len(deterministic),"http400_retried":False,
            "authorized_ready_documents":authorized_ready,
            "unattended_recovery":True,"same_logical_hash":True,"new_attempt_id_on_submission":True,
            "completed_sibling_stages_reused":True,"potential_duplicate_billing_recorded":True}


def authorize_due(graph: Path = OPENIE, limit: int = 1, base_backoff: int = 300, max_backoff: int = 21600) -> dict:
    from experiments.dccer_independent300_eval.autoresume import validate
    validate();status=summary(graph)
    if status["ordinary_active"]: return {**status,"status":"WAITING_ORDINARY_QUEUE","authorized":0}
    due=[row for row in candidates(graph) if row["due"]]
    due.sort(key=lambda row:(-row["completed_sibling_stages"],row["cycle"],row["task_id"]))
    selected=due[:max(0,limit)];applied=[];control=control_db(graph)
    for row in selected:
        ledger=sqlite3.connect(graph/"api_requests.sqlite",timeout=120,isolation_level=None)
        current=ledger.execute("SELECT status,request_hash FROM tasks WHERE task_id=?",(row["task_id"],)).fetchone()
        if not current or current[0]!="UNKNOWN" or current[1]!=row["request_hash"]:
            ledger.close();continue
        cycle=row["cycle"];version=f"cycle-{cycle:04d}";safe=hashlib.sha256(row["task_id"].encode()).hexdigest()[:20]
        archive_dir=graph/"openie/automatic_unknown_recovery"/safe/version;archive_dir.mkdir(parents=True,exist_ok=True)
        failure=graph/"openie/failures"/f"{row['document_id']}.json";archive=archive_dir/"original_failure_receipt.json"
        if failure.exists() and not archive.exists(): shutil.copy2(failure,archive)
        cooldown=min(max_backoff,base_backoff*(2**min(cycle-1,8)));next_allowed=time.time()+cooldown
        retry_class=f"AUTO_VERSIONED_TRANSIENT_RECOVERY_{version}_SAME_HASH"
        ledger.execute("BEGIN IMMEDIATE")
        changed=ledger.execute("UPDATE tasks SET status='READY',next_attempt_at='',retry_class=?,updated_at=? WHERE task_id=? AND status='UNKNOWN' AND request_hash=?",
                               (retry_class,now(),row["task_id"],row["request_hash"])).rowcount
        ledger.execute("COMMIT");ledger.close()
        if not changed: continue
        control.execute("INSERT INTO authorizations VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?)",
                        (row["task_id"],cycle,row["document_id"],row["request_hash"],row["attempt_id"],row["attempt_status"],
                         row["http_status"],row["error"],now(),next_allowed,retry_class,1,str(archive) if archive.exists() else ""))
        control.execute("INSERT INTO events(at,event,task_id,document_id,detail_json) VALUES(?,?,?,?,?)",
                        (now(),"AUTHORIZED",row["task_id"],row["document_id"],json.dumps({"cycle":cycle,"cooldown_seconds":cooldown,"potential_duplicate_billing":True})))
        control.commit()
        if failure.exists(): failure.unlink()
        queue=sqlite3.connect(graph/"openie_document_queue.sqlite",timeout=120)
        queue.execute("UPDATE documents SET status='PENDING',priority=200000,available_at=0,lease_owner='',lease_until=0,last_error=?,updated_at=? WHERE document_id=? AND status='QUARANTINED'",
                      (retry_class,now(),row["document_id"]));queue.commit();queue.close()
        applied.append({"task_id":row["task_id"],"document_id":row["document_id"],"cycle":cycle,
                        "source_attempt_id":row["attempt_id"],"request_hash":row["request_hash"],
                        "next_allowed_at":next_allowed,"potential_duplicate_billing":True})
    control.close();return {**summary(graph),"status":"AUTHORIZED" if applied else "NO_DUE_RECOVERY",
                            "authorized":len(applied),"items":applied,"http400_retried":False}


def deterministic_documents(graph: Path = OPENIE) -> set[str]:
    rows=candidates(graph);by_doc={}
    for row in rows: by_doc.setdefault(row["document_id"],[]).append(row)
    return {did for did,items in by_doc.items() if items and all(item["classification"]=="DETERMINISTIC_TERMINAL" for item in items)}


def reconcile_authorized_ready(graph: Path = OPENIE) -> dict:
    """Finish a crash-interrupted authorization without creating an Attempt."""
    ledger=sqlite3.connect(graph/"api_requests.sqlite",timeout=120)
    docs=[row[0] for row in ledger.execute("SELECT DISTINCT qid FROM tasks WHERE status='READY' AND retry_class LIKE 'AUTO_VERSIONED_TRANSIENT_RECOVERY_%'")]
    ledger.close();queue=sqlite3.connect(graph/"openie_document_queue.sqlite",timeout=120);applied=[]
    for did in docs:
        row=queue.execute("SELECT status FROM documents WHERE document_id=?",(did,)).fetchone()
        if not row or row[0]!="QUARANTINED": continue
        failure=graph/"openie/failures"/f"{did}.json"
        if failure.exists():
            archive=graph/"openie/automatic_unknown_recovery/reconciled_failure_receipts"/f"{did}-{int(time.time())}.json"
            archive.parent.mkdir(parents=True,exist_ok=True);os.replace(failure,archive)
        changed=queue.execute("UPDATE documents SET status='PENDING',priority=200000,available_at=0,lease_owner='',lease_until=0,last_error='RECOVERY_AUTHORIZATION_RECONCILED',updated_at=? WHERE document_id=? AND status='QUARANTINED'",(now(),did)).rowcount
        if changed: applied.append(did)
    queue.commit();queue.close();return {"status":"COMPLETED","requeued":len(applied),"documents":applied,"api_calls":0}


def main() -> None:
    parser=argparse.ArgumentParser();parser.add_argument("phase",choices=("status","authorize-due","reconcile-ready"));parser.add_argument("--graph",type=Path,default=OPENIE)
    parser.add_argument("--limit",type=int,default=1);parser.add_argument("--base-backoff",type=int,default=300);parser.add_argument("--max-backoff",type=int,default=21600)
    args=parser.parse_args();graph=args.graph.resolve()
    if args.phase=="status": value=summary(graph)
    elif args.phase=="authorize-due": value=authorize_due(graph,args.limit,args.base_backoff,args.max_backoff)
    else:value=reconcile_authorized_ready(graph)
    print(json.dumps(value,ensure_ascii=False,indent=2))


if __name__=="__main__": main()
