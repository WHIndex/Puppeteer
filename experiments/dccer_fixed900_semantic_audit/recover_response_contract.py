"""Audited retry for provider responses that cannot satisfy the audit contract.

The successful HTTP attempt and its response are retained verbatim.  Only the
five semantic-audit tasks whose cached response is either malformed JSON or
explicitly violates the frozen DIRECT contract are returned to READY.  The
next call therefore creates a new Attempt for the same logical request hash.
"""
from __future__ import annotations

import argparse
import json
import os
import shutil
import sqlite3
from datetime import datetime
from pathlib import Path


ROOT = Path(__file__).resolve().parents[2]
DEFAULT_RUN = ROOT / "runs/20261129_204533_dccer_fixed900_large_scale_execution/semantic_audit_worker_v2"
RECOVERY = "APPLICATION_RESPONSE_CONTRACT_RETRY_V1"


def now() -> str:
    return datetime.now().astimezone().isoformat()


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--run", type=Path, default=DEFAULT_RUN)
    args = parser.parse_args()
    run = args.run.resolve()
    outer = sqlite3.connect(run / "task_queue.sqlite", timeout=120)
    inner = sqlite3.connect(run / "api_requests.sqlite", timeout=120)
    outer.row_factory = sqlite3.Row
    inner.row_factory = sqlite3.Row
    candidates = list(outer.execute(
        "SELECT * FROM tasks WHERE status='FAILED_PERMANENT' "
        "AND (last_error LIKE 'JSONDecodeError:%' "
        "OR last_error='ValueError:Direct incorrectly failed only for intentional lack of support') "
        "ORDER BY manifest_order"
    ))
    archive = run / "recovery_audit" / "invalid_provider_responses"
    archive.mkdir(parents=True, exist_ok=True)
    records: list[dict] = []
    moved: list[tuple[Path, Path]] = []
    try:
        inner.execute("BEGIN IMMEDIATE")
        outer.execute("BEGIN IMMEDIATE")
        for row in candidates:
            task = inner.execute(
                "SELECT * FROM tasks WHERE qid=? ORDER BY updated_at DESC LIMIT 1",
                (row["qid"],),
            ).fetchone()
            if not task or task["status"] != "COMPLETED" or not task["output_path"]:
                raise RuntimeError(f"INELIGIBLE_INNER_TASK:{row['task_id']}")
            source = Path(task["output_path"])
            if not source.exists():
                raise RuntimeError(f"MISSING_CACHED_RESPONSE:{source}")
            destination = archive / f"{task['request_hash']}.attempt{task['attempts']}.json"
            if destination.exists():
                raise RuntimeError(f"ARCHIVE_ALREADY_EXISTS:{destination}")
            shutil.move(source, destination)
            moved.append((destination, source))
            changed = inner.execute(
                "UPDATE tasks SET status='READY',output_path='',next_attempt_at='',retry_class=?,"
                "last_error=?,updated_at=? WHERE task_id=? AND status='COMPLETED'",
                (RECOVERY, row["last_error"], now(), task["task_id"]),
            ).rowcount
            if changed != 1:
                raise RuntimeError(f"INNER_RECOVERY_RACE:{task['task_id']}")
            changed = outer.execute(
                "UPDATE tasks SET status='READY',lease_token='',last_error=last_error||';'||?,"
                "updated_at=? WHERE task_id=? AND status='FAILED_PERMANENT'",
                (RECOVERY, now(), row["task_id"]),
            ).rowcount
            if changed != 1:
                raise RuntimeError(f"OUTER_RECOVERY_RACE:{row['task_id']}")
            records.append({
                "task_id": row["task_id"],
                "qid": row["qid"],
                "manifest_order": row["manifest_order"],
                "request_hash": task["request_hash"],
                "source_error": row["last_error"],
                "prior_attempts": task["attempts"],
                "prior_http_attempt_preserved": True,
                "prior_response_archive": str(destination),
                "action": "RETRY_SAME_LOGICAL_REQUEST_NEW_ATTEMPT",
                "potential_duplicate_billing": True,
                "staged_at": now(),
            })
        inner.commit()
        outer.commit()
    except BaseException:
        inner.rollback()
        outer.rollback()
        for archived, original in reversed(moved):
            if archived.exists() and not original.exists():
                shutil.move(archived, original)
        raise
    finally:
        inner.close()
        outer.close()
    wave = max((int(x["prior_attempts"]) for x in records), default=0)
    target = run / "recovery_audit" / f"semantic_audit_response_contract_recovery_attempt{wave}.jsonl"
    temporary = target.with_suffix(target.suffix + f".{os.getpid()}.tmp")
    temporary.write_text("".join(json.dumps(x, ensure_ascii=False) + "\n" for x in records), encoding="utf-8")
    os.replace(temporary, target)
    print(json.dumps({"status": "STAGED", "count": len(records), "audit": str(target)}, ensure_ascii=False))


if __name__ == "__main__":
    main()
