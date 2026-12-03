"""Audited recovery for the frozen fixed900 semantic-audit queue."""
from __future__ import annotations

import argparse
import json
import os
import sqlite3
from datetime import datetime
from pathlib import Path


ROOT = Path(__file__).resolve().parents[2]
DEFAULT_RUN = ROOT / "runs/20261129_204533_dccer_fixed900_large_scale_execution/semantic_audit_worker_v2"
RECOVERY = "EXPLICIT_USER_AUTHORIZED_KOALA_TRANSIENT_AND_SCHEMA_RECOVERY_V1"


def now() -> str:
    return datetime.now().astimezone().isoformat()


def atomic_jsonl(path: Path, rows: list[dict]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = path.with_suffix(path.suffix + f".{os.getpid()}.tmp")
    temporary.write_text("".join(json.dumps(row, ensure_ascii=False) + "\n" for row in rows), encoding="utf-8")
    os.replace(temporary, path)


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--run", type=Path, default=DEFAULT_RUN)
    args = parser.parse_args(); run = args.run.resolve()
    outer = sqlite3.connect(run / "task_queue.sqlite", timeout=120); outer.row_factory = sqlite3.Row
    inner = sqlite3.connect(run / "api_requests.sqlite", timeout=120); inner.row_factory = sqlite3.Row
    audit = []
    outer.execute("BEGIN IMMEDIATE")
    for row in outer.execute("SELECT * FROM tasks WHERE status IN ('UNKNOWN','FAILED_PERMANENT') ORDER BY manifest_order"):
        task = inner.execute("SELECT * FROM tasks WHERE qid=? ORDER BY updated_at DESC LIMIT 1", (row["qid"],)).fetchone()
        last = inner.execute(
            "SELECT * FROM attempts WHERE task_id=? ORDER BY attempt_id DESC LIMIT 1",
            (task["task_id"],),
        ).fetchone() if task else None
        record = {
            "task_id": row["task_id"], "qid": row["qid"], "source_status": row["status"],
            "outer_attempts": row["attempts"], "inner_status": task["status"] if task else None,
            "inner_attempts": task["attempts"] if task else None,
            "last_attempt_id": last["attempt_id"] if last else None,
            "http_status": last["http_status"] if last else None,
            "provider_request_id_present": bool(last and last["provider_request_id"]),
            "historical_attempts_preserved": True,
        }
        transient = bool(
            row["status"] == "UNKNOWN" and task and last and task["status"] == "UNKNOWN"
            and last["http_status"] is None
            and any(token in str(last["error_type"] or "") for token in (
                "APIConnectionError", "APITimeoutError", "RemoteProtocolError",
                "ConnectTimeout", "ReadTimeout", "PoolTimeout",
            ))
        )
        schema = bool(
            row["status"] == "FAILED_PERMANENT" and task and task["status"] == "COMPLETED"
            and (row["last_error"].startswith("ValueError:all materials missing")
                 or row["last_error"].startswith("ValueError:missing condition not marked NOT_AVAILABLE"))
        )
        if transient:
            changed = inner.execute(
                "UPDATE tasks SET status='READY',next_attempt_at='',retry_class=?,updated_at=? "
                "WHERE task_id=? AND status='UNKNOWN'",
                (RECOVERY, now(), task["task_id"]),
            ).rowcount
            if changed != 1:
                outer.rollback(); inner.rollback(); raise RuntimeError(f"INNER_RECOVERY_RACE:{task['task_id']}")
            outer.execute(
                "UPDATE tasks SET status='READY',lease_token='',last_error=last_error||';'||?,updated_at=? "
                "WHERE task_id=? AND status='UNKNOWN'",
                (RECOVERY, now(), row["task_id"]),
            )
            record.update(action="RETRY_TRANSIENT_WITH_NEW_ATTEMPT", potential_duplicate_billing=True)
        elif schema:
            outer.execute(
                "UPDATE tasks SET status='READY',lease_token='',last_error=last_error||';'||?,updated_at=? "
                "WHERE task_id=? AND status='FAILED_PERMANENT'",
                (RECOVERY, now(), row["task_id"]),
            )
            record.update(action="REPARSE_CACHED_RESPONSE_WITH_DETERMINISTIC_CONTRACT_NORMALIZATION", potential_duplicate_billing=False)
        else:
            record.update(action="HELD", reason="NOT_ELIGIBLE")
        audit.append(record)
    inner.commit(); outer.commit(); inner.close(); outer.close()
    target = run / "recovery_audit" / "semantic_audit_recovery_v1.jsonl"
    atomic_jsonl(target, audit)
    print(json.dumps({"status": "STAGED", "records": len(audit), "actions": {a: sum(r["action"] == a for r in audit) for a in {r["action"] for r in audit}}, "audit": str(target)}, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
