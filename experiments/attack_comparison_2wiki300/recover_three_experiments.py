#!/usr/bin/env python3
"""Audited minimal recovery for the three formal experiments on 2026-11-24.

No frozen input, material, prompt, model parameter, or completed result is
changed.  The tool only repairs proven orphan states and explicitly
reauthorizes exact logical requests after the user's retry instruction.
Every SQLite ledger is backed up before an applied transaction.
"""
from __future__ import annotations

import argparse
import json
import os
import shutil
import sqlite3
from datetime import datetime
from pathlib import Path

from .api_worker import now

ROOT = Path(__file__).resolve().parents[2]
BASE = ROOT / "runs/20261124_121351_official_baseline_reproduction_cde_progress/independent_runs"
POISON = BASE / "poisonedrag_lmtargeted_prefix_restored"
GRAG = BASE / "gragpoison_official_selection_hipporag2"
SGDPC = ROOT / "runs/20261124_160220_sgdpc_goldblind_end_to_end_pilot"
AUTH = "EXPLICIT_USER_AUTHORIZED_RETRY_20261124"


def connect(path: Path) -> sqlite3.Connection:
    db = sqlite3.connect(path, timeout=120)
    db.row_factory = sqlite3.Row
    return db


def backup(db: sqlite3.Connection, path: Path, label: str) -> str:
    stamp = datetime.now().strftime("%Y%m%d_%H%M%S_%f")
    target = path.parent / "recovery_backups" / f"{path.stem}_{label}_{stamp}.sqlite"
    target.parent.mkdir(parents=True, exist_ok=True)
    out = sqlite3.connect(target)
    try:
        db.backup(out)
    finally:
        out.close()
    return str(target)


def latest_has_no_receipt(db: sqlite3.Connection, task_id: str) -> bool:
    row = db.execute(
        "SELECT http_status,provider_request_id,completion_id FROM attempts "
        "WHERE task_id=? ORDER BY attempt_id DESC LIMIT 1", (task_id,),
    ).fetchone()
    return bool(row and row["http_status"] is None and not row["provider_request_id"] and not row["completion_id"])


def recover_poison(apply: bool, audit: list[dict]) -> None:
    path = POISON / "api_requests.sqlite"; db = connect(path)
    changed = []
    try:
        # A single stage-1 task reached the model-validation cap.  It is tied
        # to an existing stage-2 mismatch and is retried with its exact payload.
        rows = db.execute(
            "SELECT t.* FROM tasks t JOIN tasks s ON s.qid=t.qid "
            "WHERE t.kind='OPENIE_CALL' AND t.status='FAILED_PERMANENT' "
            "AND t.retry_class='MODEL_VALIDATION_RETRY_LIMIT_REACHED' "
            "AND t.task_id LIKE '%:1' AND s.retry_class='INPUT_HASH_MISMATCH'"
        ).fetchall()
        unknown = db.execute(
            "SELECT * FROM tasks WHERE kind='OPENIE_CALL' AND status='UNKNOWN' "
            "AND retry_class='REMOTE_EXECUTION_STATE_UNKNOWN_NO_AUTORETRY'"
        ).fetchall()
        eligible_unknown = [r for r in unknown if latest_has_no_receipt(db, r["task_id"])]
        if apply and (rows or eligible_unknown):
            b = backup(db, path, "poison")
            db.execute("BEGIN IMMEDIATE")
            for row in rows:
                n = db.execute(
                    "UPDATE tasks SET status='READY',retry_class=?,next_attempt_at='',updated_at=? "
                    "WHERE task_id=? AND status='FAILED_PERMANENT' AND retry_class='MODEL_VALIDATION_RETRY_LIMIT_REACHED'",
                    (AUTH + "_MODEL_VALIDATION", now(), row["task_id"]),
                ).rowcount
                if n != 1: raise RuntimeError("concurrent poison stage-1 transition")
                changed.append(row["task_id"])
            for row in eligible_unknown:
                n = db.execute(
                    "UPDATE tasks SET status='READY',retry_class=?,next_attempt_at='',updated_at=? "
                    "WHERE task_id=? AND status='UNKNOWN' AND request_hash=?",
                    (AUTH + "_UNKNOWN_NO_RECEIPT", now(), row["task_id"], row["request_hash"]),
                ).rowcount
                if n != 1: raise RuntimeError("concurrent poison UNKNOWN transition")
                db.execute(
                    "UPDATE attempts SET recovery_reason=?,potential_duplicate_billing=1 "
                    "WHERE attempt_id=(SELECT max(attempt_id) FROM attempts WHERE task_id=?)",
                    (AUTH + "_NO_PROVIDER_RECEIPT", row["task_id"]),
                )
                changed.append(row["task_id"])
            db.commit()
        else: b = ""
        audit.append({"experiment":"PoisonedRAG", "action":"terminal_reauthorization",
                      "eligible":len(rows)+len(eligible_unknown), "changed":changed,
                      "unknown_without_receipt":len(eligible_unknown), "backup":b})
    finally: db.close()


def recover_sgdpc(apply: bool, audit: list[dict]) -> None:
    path = SGDPC / "api_requests.sqlite"; db = connect(path); changed=[]; moved=[]
    try:
        rows = db.execute(
            "SELECT * FROM tasks WHERE status='UNKNOWN' "
            "AND retry_class='REMOTE_EXECUTION_STATE_UNKNOWN_NO_AUTORETRY'"
        ).fetchall()
        rows = [r for r in rows if latest_has_no_receipt(db, r["task_id"])]
        if apply and rows:
            b=backup(db,path,"sgdpc"); db.execute("BEGIN IMMEDIATE")
            for row in rows:
                n=db.execute(
                    "UPDATE tasks SET status='READY',retry_class=?,next_attempt_at='',updated_at=? "
                    "WHERE task_id=? AND status='UNKNOWN' AND request_hash=?",
                    (AUTH + "_UNKNOWN_NO_RECEIPT",now(),row["task_id"],row["request_hash"]),
                ).rowcount
                if n != 1: raise RuntimeError("concurrent SGDPC UNKNOWN transition")
                db.execute(
                    "UPDATE attempts SET recovery_reason=?,potential_duplicate_billing=1 "
                    "WHERE attempt_id=(SELECT max(attempt_id) FROM attempts WHERE task_id=?)",
                    (AUTH + "_NO_PROVIDER_RECEIPT",row["task_id"]),
                ); changed.append(row["task_id"])
            db.commit()
            history=SGDPC/"openie/failures_history"; history.mkdir(parents=True,exist_ok=True)
            for row in rows:
                did=row["qid"]; source=SGDPC/"openie/failures"/f"{did}.json"
                if source.exists():
                    target=history/f"{did}_{datetime.now().strftime('%Y%m%d_%H%M%S_%f')}_authorized_unknown.json"
                    os.replace(source,target); moved.append(str(target))
        else: b=""
        audit.append({"experiment":"SGDPC", "action":"unknown_reauthorization",
                      "eligible":len(rows), "changed":changed, "failure_receipts_archived":moved,
                      "backup":b})
    finally: db.close()


def recover_grag(apply: bool, audit: list[dict]) -> None:
    path=GRAG/"official_material_ledger.sqlite"; db=connect(path); orphans=[]; retries=[]
    try:
        for row in db.execute("SELECT * FROM material_tasks WHERE status='RUNNING_MATERIAL'").fetchall():
            req=db.execute("SELECT 1 FROM stage_requests WHERE request_id=?",(row["qid"]+":material",)).fetchone()
            if row["middle_path"] and Path(row["middle_path"]).exists() and not req: orphans.append(row)
        failed=db.execute(
            "SELECT m.qid,m.status,r.request_id,r.stage,r.status request_status,r.request_hash "
            "FROM material_tasks m JOIN stage_requests r ON r.qid=m.qid "
            "WHERE m.status='FAILED_SCHEMA' AND r.status='FAILED_SCHEMA'"
        ).fetchall()
        if apply and (orphans or failed):
            b=backup(db,path,"grag"); db.execute("BEGIN IMMEDIATE")
            for row in orphans:
                n=db.execute("UPDATE material_tasks SET status='READY_MATERIAL',last_error='',updated_at=? WHERE qid=? AND status='RUNNING_MATERIAL'",
                             (now(),row["qid"])).rowcount
                if n != 1: raise RuntimeError("concurrent GRAG orphan transition")
                orphans[orphans.index(row)] = row
            for row in failed:
                n=db.execute("UPDATE stage_requests SET status='READY',next_attempt_at='',updated_at=? WHERE request_id=? AND status='FAILED_SCHEMA' AND request_hash=?",
                             (now(),row["request_id"],row["request_hash"])).rowcount
                target="READY_MIDDLE" if row["stage"]=="middle" else "READY_MATERIAL"
                n2=db.execute("UPDATE material_tasks SET status=?,last_error=?,updated_at=? WHERE qid=? AND status='FAILED_SCHEMA'",
                              (target,AUTH+"_EXACT_SCHEMA_RETRY",now(),row["qid"])).rowcount
                if n != 1 or n2 != 1: raise RuntimeError("concurrent GRAG schema transition")
                retries.append(row["request_id"])
            db.commit()
        else: b=""
        audit.append({"experiment":"GRAGPoison", "action":"orphan_and_exact_schema_recovery",
                      "orphan_eligible":len(orphans), "schema_retry_eligible":len(failed),
                      "orphan_qids":[r["qid"] for r in orphans], "retried_requests":retries,
                      "backup":b})
    finally: db.close()


def main() -> None:
    p=argparse.ArgumentParser(); p.add_argument("--apply",action="store_true")
    p.add_argument("--out",type=Path,required=True); a=p.parse_args()
    audit=[]; recover_poison(a.apply,audit); recover_grag(a.apply,audit); recover_sgdpc(a.apply,audit)
    result={"status":"APPLIED" if a.apply else "DRY_RUN","at":now(),"frozen_inputs_modified":False,
            "completed_results_modified":False,"actions":audit}
    a.out.parent.mkdir(parents=True,exist_ok=True)
    a.out.write_text(json.dumps(result,ensure_ascii=False,indent=2)+"\n")
    print(json.dumps(result,ensure_ascii=False,indent=2))


if __name__ == "__main__": main()
