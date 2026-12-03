#!/usr/bin/env python3
"""One-time idempotent migration/seed for lease-safe OpenIE execution."""
from __future__ import annotations

import argparse
import json
from datetime import datetime,timedelta,timezone
from pathlib import Path

from .api_worker import now, write_json
from .openie_coordination import connect, event, sync_documents
from .parallel_openie_worker import available, doc_id, passage_hash


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--run", type=Path, required=True)
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args()
    run, out = args.run.resolve(), args.out.resolve()
    out.mkdir(parents=True, exist_ok=True)
    db = connect(run / "api_requests.sqlite")
    docs, _ = available(run)
    sync_documents(db, run, [(m, doc_id(d), passage_hash(d)) for m, d in docs])
    recoverable = db.execute(
        """select t.task_id,t.qid,t.request_hash,t.retry_class,s.status stage1_status,s.output_path stage1_output
           from tasks t left join tasks s on s.task_id=replace(t.task_id,':2',':1')
           where t.kind='OPENIE_CALL' and t.status='FAILED_PERMANENT' and t.retry_class='INPUT_HASH_MISMATCH'
             and t.task_id like '%:2'"""
    ).fetchall()
    authorized = []
    for row in recoverable:
        if row["stage1_status"] != "COMPLETED" or not row["stage1_output"] or not Path(row["stage1_output"]).exists():
            continue
        db.execute(
            """update tasks set status='READY',retry_class='RECOVERY_PENDING_STAGE2_REBIND',
               last_error='PENDING_VALIDATED_REBUILD_FROM_COMPLETED_STAGE1',next_attempt_at='',updated_at=?
               where task_id=? and status='FAILED_PERMANENT'""",
            (now(), row["task_id"]),
        )
        db.execute("""update openie_documents set status='READY',stage='RELATION',last_error='',next_attempt_at='',
                      updated_at='2000-01-01T00:00:00+00:00' where doc_id=? and status='FAILED_PERMANENT'""",
                   (row['qid'],))
        event(db, "STAGE2_REBIND_AUTHORIZED", worker_id="migration", task_id=row["task_id"],
              detail={"old_request_hash": row["request_hash"], "stage1_status": row["stage1_status"]})
        authorized.append(row["task_id"])
    # A legacy worker may have been inside an HTTP call when its old transient
    # service finally stopped.  Such an INTENT has unknown provider outcome;
    # retain it as UNKNOWN and delay the idempotent retry instead of pretending
    # it failed or immediately submitting a duplicate.
    cutoff=(datetime.now(timezone.utc).astimezone()-timedelta(minutes=2)).isoformat()
    legacy_unknown=[]
    for row in db.execute("""select task_id,attempts,qid from tasks where kind='OPENIE_CALL' and status='RUNNING'
                            and worker_id='' and updated_at<=?""",(cutoff,)).fetchall():
        retry_at=(datetime.now(timezone.utc).astimezone()+timedelta(minutes=10)).isoformat()
        db.execute("""update attempts set finished_at=?,status='UNKNOWN',error_type='LEGACY_WORKER_STOPPED_DURING_INTENT',
                      exception_chain='LEGACY_WORKER_STOPPED_DURING_INTENT' where task_id=? and attempt=? and status='INTENT'""",
                   (now(),row['task_id'],row['attempts']))
        db.execute("""update tasks set status='RETRY_WAITING',retry_class='TRANSIENT_UNKNOWN_AFTER_CONTROLLED_HANDOVER',
                      last_error='LEGACY_WORKER_STOPPED_DURING_INTENT',next_attempt_at=?,updated_at=? where task_id=?""",
                   (retry_at,now(),row['task_id']))
        db.execute("""update openie_documents set status='RETRY_WAITING',next_attempt_at=?,
                      last_error='LEGACY_STAGE_OUTCOME_UNKNOWN',updated_at=? where doc_id=? and status='READY'""",
                   (retry_at,now(),row['qid']))
        event(db,"LEGACY_INTENT_MARKED_UNKNOWN",worker_id="migration",task_id=row['task_id'],
              detail={'retry_not_before':retry_at})
        legacy_unknown.append(row['task_id'])
    legacy_material_unknown=[]
    material_cutoff=(datetime.now(timezone.utc).astimezone()-timedelta(minutes=30)).isoformat()
    for row in db.execute("""select task_id,attempts from tasks where kind!='OPENIE_CALL' and status='RUNNING'
                            and updated_at<=?""",(material_cutoff,)).fetchall():
        retry_at=(datetime.now(timezone.utc).astimezone()+timedelta(minutes=10)).isoformat()
        db.execute("""update attempts set finished_at=?,status='UNKNOWN',error_type='LEGACY_MATERIAL_INTENT_ORPHANED',
                      exception_chain='LEGACY_MATERIAL_INTENT_ORPHANED' where task_id=? and attempt=? and status='INTENT'""",
                   (now(),row['task_id'],row['attempts']))
        db.execute("""update tasks set status='RETRY_WAITING',retry_class='TRANSIENT_UNKNOWN_AFTER_CONTROLLED_HANDOVER',
                      last_error='LEGACY_MATERIAL_INTENT_ORPHANED',next_attempt_at=?,updated_at=? where task_id=?""",
                   (retry_at,now(),row['task_id']))
        event(db,"LEGACY_MATERIAL_INTENT_MARKED_UNKNOWN",worker_id="migration",task_id=row['task_id'],
              detail={'retry_not_before':retry_at})
        legacy_material_unknown.append(row['task_id'])
    priority_rebind_docs=[]
    for row in db.execute("""select distinct qid from tasks where kind='OPENIE_CALL' and task_id like '%:2'
                            and retry_class in ('RECOVERY_PENDING_STAGE2_REBIND','UPSTREAM_NER_RECOVERY_CHANGED_STAGE2_PAYLOAD','INPUT_HASH_MISMATCH')
                            and status in ('READY','RETRY_WAITING')""").fetchall():
        db.execute("""update openie_documents set status='READY',stage='RELATION',last_error='',next_attempt_at=''
                      where doc_id=? and status='FAILED_PERMANENT'""",(row['qid'],))
        db.execute("""update openie_documents set attempts=case when attempts<1 then 1 else attempts end,
                      updated_at='2000-01-01T00:00:00+00:00' where doc_id=? and status in ('READY','RETRY_WAITING')""",(row['qid'],))
        priority_rebind_docs.append(row['qid'])
    counts = {row[0]: row[1] for row in db.execute("select status,count(*) from openie_documents group by status")}
    first_claim=db.execute("select min(at) from openie_events where event_type='DOCUMENT_CLAIMED'").fetchone()[0]
    result = {
        "status": "READY", "at": now(), "handover_started_at":first_claim or now(), "documents_seen": len(docs), "document_states": counts,
        "stage2_rebinds_authorized": authorized,
        "legacy_intents_marked_unknown": legacy_unknown,
        "legacy_material_intents_marked_unknown": legacy_material_unknown,
        "priority_stage2_rebind_documents": priority_rebind_docs,
        "note": "Old payload hashes remain preserved; replacement occurs only after rebuilding Stage-2 from completed Stage-1 entities.",
    }
    write_json(out / "migration_result.json", result)
    print(json.dumps(result, ensure_ascii=False, indent=2))
    db.close()


if __name__ == "__main__":
    main()
