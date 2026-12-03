#!/usr/bin/env python3
"""SQLite coordination primitives for parallel, resumable OpenIE workers."""
from __future__ import annotations

import json
import os
import sqlite3
import time
import uuid
from datetime import datetime, timedelta, timezone
from pathlib import Path


def now() -> str:
    return datetime.now(timezone.utc).astimezone().isoformat()


def future(seconds: float) -> str:
    return (datetime.now(timezone.utc).astimezone() + timedelta(seconds=seconds)).isoformat()


def pid_alive(pid: int) -> bool:
    if not pid:
        return False
    try:
        os.kill(pid, 0)
        return True
    except (ProcessLookupError, PermissionError):
        return False


def connect(path: Path) -> sqlite3.Connection:
    db = sqlite3.connect(path, timeout=60, isolation_level=None)
    db.row_factory = sqlite3.Row
    db.execute("pragma journal_mode=WAL")
    db.execute("pragma synchronous=NORMAL")
    db.execute("pragma busy_timeout=60000")
    ensure_schema(db)
    return db


def _add_columns(db: sqlite3.Connection, table: str, columns: tuple[tuple[str, str], ...]) -> None:
    existing = {row[1] for row in db.execute(f"pragma table_info({table})")}
    for name, kind in columns:
        if name not in existing:
            db.execute(f"alter table {table} add column {name} {kind}")


def ensure_schema(db: sqlite3.Connection) -> None:
    _add_columns(db, "tasks", (
        ("worker_id", "TEXT NOT NULL DEFAULT ''"),
        ("lease_id", "TEXT NOT NULL DEFAULT ''"),
        ("heartbeat_at", "TEXT NOT NULL DEFAULT ''"),
        ("lease_expires_at", "TEXT NOT NULL DEFAULT ''"),
        ("dependency_hash", "TEXT NOT NULL DEFAULT ''"),
    ))
    _add_columns(db, "attempts", (
        ("worker_id", "TEXT NOT NULL DEFAULT ''"),
        ("lease_id", "TEXT NOT NULL DEFAULT ''"),
    ))
    db.executescript("""
    create table if not exists openie_documents(
      task_id text primary key,
      method text not null,
      doc_id text not null,
      input_hash text not null,
      status text not null,
      stage text not null default 'PENDING_NER',
      worker_id text not null default '',
      lease_id text not null default '',
      claimed_at text not null default '',
      heartbeat_at text not null default '',
      lease_expires_at text not null default '',
      next_attempt_at text not null default '',
      attempts integer not null default 0,
      last_error text not null default '',
      created_at text not null,
      updated_at text not null,
      unique(method,doc_id)
    );
    create table if not exists openie_workers(
      worker_id text primary key,
      pid integer not null,
      state text not null,
      current_task_id text not null default '',
      lease_id text not null default '',
      started_at text not null,
      heartbeat_at text not null,
      completed_documents integer not null default 0,
      failed_attempts integer not null default 0
    );
    create table if not exists openie_events(
      event_id integer primary key autoincrement,
      at text not null,
      event_type text not null,
      task_id text not null default '',
      worker_id text not null default '',
      lease_id text not null default '',
      detail_json text not null default '{}'
    );
    create table if not exists openie_stage_rebind_audit(
      audit_id integer primary key autoincrement,
      at text not null,
      task_id text not null,
      doc_id text not null,
      stage1_task_id text not null,
      stage1_request_hash text not null,
      old_request_hash text not null,
      new_request_hash text not null,
      old_dependency_hash text not null,
      new_dependency_hash text not null,
      reason text not null,
      worker_id text not null,
      lease_id text not null
    );
    create table if not exists api_rate_limiter(
      singleton integer primary key check(singleton=1),
      last_started_epoch real not null,
      min_interval_seconds real not null,
      updated_at text not null,
      last_lane text not null default ''
    );
    insert or ignore into api_rate_limiter(singleton,last_started_epoch,min_interval_seconds,updated_at,last_lane)
      values(1,0,1.0,'','');
    create index if not exists idx_openie_documents_runnable
      on openie_documents(status,next_attempt_at,method,updated_at);
    create index if not exists idx_openie_documents_lease
      on openie_documents(lease_expires_at,status);
    """)


def event(db: sqlite3.Connection, event_type: str, task_id: str = "", worker_id: str = "",
          lease_id: str = "", detail: dict | None = None) -> None:
    db.execute(
        "insert into openie_events(at,event_type,task_id,worker_id,lease_id,detail_json) values(?,?,?,?,?,?)",
        (now(), event_type, task_id, worker_id, lease_id, json.dumps(detail or {}, ensure_ascii=False, sort_keys=True)),
    )


def register_worker(db: sqlite3.Connection, worker_id: str, state: str = "IDLE") -> None:
    stamp = now()
    db.execute(
        """insert into openie_workers(worker_id,pid,state,started_at,heartbeat_at)
           values(?,?,?,?,?) on conflict(worker_id) do update set
           pid=excluded.pid,state=excluded.state,current_task_id='',lease_id='',
           started_at=excluded.started_at,heartbeat_at=excluded.heartbeat_at""",
        (worker_id, os.getpid(), state, stamp, stamp),
    )


def unregister_worker(db: sqlite3.Connection, worker_id: str) -> None:
    db.execute("update openie_workers set state='STOPPED',heartbeat_at=? where worker_id=?", (now(), worker_id))


def heartbeat(db: sqlite3.Connection, worker_id: str, task_id: str = "", lease_id: str = "",
              lease_seconds: int = 600, state: str = "RUNNING") -> bool:
    stamp = now()
    db.execute(
        "update openie_workers set pid=?,state=?,current_task_id=?,lease_id=?,heartbeat_at=? where worker_id=?",
        (os.getpid(), state, task_id, lease_id, stamp, worker_id),
    )
    if not task_id:
        return True
    result = db.execute(
        """update openie_documents set heartbeat_at=?,lease_expires_at=?,updated_at=?
           where task_id=? and worker_id=? and lease_id=? and status in ('CLAIMED','RUNNING')""",
        (stamp, future(lease_seconds), stamp, task_id, worker_id, lease_id),
    )
    db.execute(
        """update tasks set heartbeat_at=?,lease_expires_at=?,updated_at=?
           where worker_id=? and lease_id=? and status='RUNNING'""",
        (stamp, future(lease_seconds), stamp, worker_id, lease_id),
    )
    return result.rowcount == 1


def sync_documents(db: sqlite3.Connection, run: Path, records: list[tuple[str, str, str]]) -> None:
    """records are (method, doc_id, immutable input hash)."""
    stamp = now()
    db.execute("begin immediate")
    try:
        for method, doc_id, input_hash in records:
            task_id = f"openie-doc:{method}:{doc_id}"
            complete = (run / "openie" / method / "complete" / f"{doc_id}.json").exists()
            db.execute(
                """insert or ignore into openie_documents
                   (task_id,method,doc_id,input_hash,status,stage,created_at,updated_at)
                   values(?,?,?,?,?,?,?,?)""",
                (task_id, method, doc_id, input_hash, "COMPLETED" if complete else "READY",
                 "COMPLETED" if complete else "PENDING_NER", stamp, stamp),
            )
            old = db.execute("select input_hash,status from openie_documents where task_id=?", (task_id,)).fetchone()
            if old["input_hash"] != input_hash and old["status"] != "COMPLETED":
                db.execute(
                    "update openie_documents set status='FAILED_PERMANENT',last_error=?,updated_at=? where task_id=?",
                    ("DOCUMENT_INPUT_HASH_CHANGED_REQUIRES_AUDIT", stamp, task_id),
                )
            elif complete and old["status"] != "COMPLETED":
                db.execute(
                    """update openie_documents set status='COMPLETED',stage='COMPLETED',worker_id='',lease_id='',
                       heartbeat_at='',lease_expires_at='',updated_at=? where task_id=?""",
                    (stamp, task_id),
                )
        db.execute("commit")
    except BaseException:
        db.execute("rollback")
        raise


def _recover_stale(db: sqlite3.Connection, lease_seconds: int) -> int:
    stamp = now()
    stale = db.execute(
        """select d.*,w.pid,w.heartbeat_at worker_heartbeat,
                  w.current_task_id active_task_id,w.lease_id active_lease_id from openie_documents d
           left join openie_workers w on w.worker_id=d.worker_id
           where d.status in ('CLAIMED','RUNNING') and d.lease_expires_at!='' and d.lease_expires_at<=?""",
        (stamp,),
    ).fetchall()
    recovered = 0
    for row in stale:
        worker_recent = bool(row["worker_heartbeat"] and row["worker_heartbeat"] > future(-lease_seconds))
        same_active_lease = (row["active_task_id"] == row["task_id"] and
                             row["active_lease_id"] == row["lease_id"])
        if worker_recent and same_active_lease and pid_alive(int(row["pid"] or 0)):
            continue
        # A request interrupted after INTENT is UNKNOWN, not silently failed.
        running = db.execute(
            "select task_id,attempts from tasks where worker_id=? and lease_id=? and status='RUNNING'",
            (row["worker_id"], row["lease_id"]),
        ).fetchall()
        for stage in running:
            db.execute(
                """update attempts set finished_at=?,status='UNKNOWN',error_type='STALE_LEASE_WORKER_GONE',
                   exception_chain='STALE_LEASE_WORKER_GONE' where task_id=? and attempt=? and status='INTENT'""",
                (stamp, stage["task_id"], stage["attempts"]),
            )
            db.execute(
                """update tasks set status='UNKNOWN',retry_class='REMOTE_EXECUTION_STATE_UNKNOWN_NO_AUTORETRY',
                   last_error='STALE_LEASE_WORKER_GONE',next_attempt_at='',worker_id='',lease_id='',heartbeat_at='',
                   lease_expires_at='',updated_at=? where task_id=?""",
                (stamp, stage["task_id"]),
            )
        db.execute(
            """update openie_documents set status='UNKNOWN',worker_id='',lease_id='',heartbeat_at='',
               lease_expires_at='',next_attempt_at='',last_error='RECOVERED_STALE_LEASE_REQUIRES_REMOTE_AUDIT',updated_at=? where task_id=?""",
            (stamp, row["task_id"]),
        )
        event(db, "STALE_LEASE_RECOVERED", row["task_id"], row["worker_id"], row["lease_id"],
              {"old_pid": row["pid"], "running_stage_tasks": [x["task_id"] for x in running]})
        recovered += 1
    return recovered


def claim_document(db: sqlite3.Connection, worker_id: str, preferred_methods: tuple[str, ...],
                   lease_seconds: int = 600) -> sqlite3.Row | None:
    stamp = now()
    db.execute("begin immediate")
    try:
        _recover_stale(db, lease_seconds)
        row = None
        for method in preferred_methods:
            row = db.execute(
                """select * from openie_documents where method=? and
                   (status='READY' or (status='RETRY_WAITING' and (next_attempt_at='' or next_attempt_at<=?)))
                   order by case when attempts>0 then 0 else 1 end,updated_at,task_id limit 1""",
                (method, stamp),
            ).fetchone()
            if row:
                break
        if not row:
            db.execute("commit")
            return None
        lease_id = str(uuid.uuid4())
        changed = db.execute(
            """update openie_documents set status='CLAIMED',worker_id=?,lease_id=?,claimed_at=?,heartbeat_at=?,
               lease_expires_at=?,attempts=attempts+1,updated_at=? where task_id=? and
               (status='READY' or (status='RETRY_WAITING' and (next_attempt_at='' or next_attempt_at<=?)))""",
            (worker_id, lease_id, stamp, stamp, future(lease_seconds), stamp, row["task_id"], stamp),
        ).rowcount
        if changed != 1:
            db.execute("rollback")
            return None
        db.execute(
            "update openie_workers set state='CLAIMED',current_task_id=?,lease_id=?,heartbeat_at=? where worker_id=?",
            (row["task_id"], lease_id, stamp, worker_id),
        )
        event(db, "DOCUMENT_CLAIMED", row["task_id"], worker_id, lease_id, {"method": row["method"]})
        db.execute("commit")
        return db.execute("select * from openie_documents where task_id=?", (row["task_id"],)).fetchone()
    except BaseException:
        db.execute("rollback")
        raise


def mark_running(db: sqlite3.Connection, task_id: str, worker_id: str, lease_id: str) -> bool:
    stamp = now()
    changed = db.execute(
        """update openie_documents set status='RUNNING',stage='NER',updated_at=?
           where task_id=? and worker_id=? and lease_id=? and status='CLAIMED'""",
        (stamp, task_id, worker_id, lease_id),
    ).rowcount
    if changed:
        event(db, "DOCUMENT_RUNNING", task_id, worker_id, lease_id)
    return changed == 1


def update_stage(db: sqlite3.Connection, task_id: str, worker_id: str, lease_id: str, stage: str) -> bool:
    return db.execute(
        "update openie_documents set stage=?,updated_at=? where task_id=? and worker_id=? and lease_id=? and status='RUNNING'",
        (stage, now(), task_id, worker_id, lease_id),
    ).rowcount == 1


def finish_document(db: sqlite3.Connection, task_id: str, worker_id: str, lease_id: str,
                    status: str, stage: str, error: str = "", next_at: str = "") -> bool:
    stamp = now()
    changed = db.execute(
        """update openie_documents set status=?,stage=?,last_error=?,next_attempt_at=?,worker_id='',lease_id='',
           heartbeat_at='',lease_expires_at='',updated_at=?
           where task_id=? and worker_id=? and lease_id=? and status='RUNNING'""",
        (status, stage, error[:1000], next_at, stamp, task_id, worker_id, lease_id),
    ).rowcount
    if changed:
        event(db, "DOCUMENT_" + status, task_id, worker_id, lease_id, {"stage": stage, "error": error[:300]})
        db.execute(
            """update openie_workers set state='IDLE',current_task_id='',lease_id='',heartbeat_at=?,
               completed_documents=completed_documents+?,failed_attempts=failed_attempts+? where worker_id=?""",
            (stamp, int(status == "COMPLETED"), int(status in {"RETRY_WAITING", "FAILED_PERMANENT"}), worker_id),
        )
    return changed == 1


def acquire_global_api_slot(db: sqlite3.Connection, lane: str) -> float:
    """Serialize request starts, not request bodies; concurrent requests remain possible."""
    waited = 0.0
    while True:
        db.execute("begin immediate")
        try:
            row = db.execute("select * from api_rate_limiter where singleton=1").fetchone()
            current = time.time()
            delay = max(0.0, float(row["last_started_epoch"]) + float(row["min_interval_seconds"]) - current)
            if delay <= 0:
                db.execute(
                    "update api_rate_limiter set last_started_epoch=?,updated_at=?,last_lane=? where singleton=1",
                    (current, now(), lane),
                )
                db.execute("commit")
                return waited
            db.execute("rollback")
        except BaseException:
            db.execute("rollback")
            raise
        nap = min(delay, 2.0)
        time.sleep(nap)
        waited += nap

