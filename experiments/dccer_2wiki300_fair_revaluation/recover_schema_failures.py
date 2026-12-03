#!/usr/bin/env python3
"""Deterministic/format-only recovery for fixed900 baseline Schema tails.

No API is called.  Provider responses and attempts remain immutable.  The only
deterministic repair is the GRAG question echo, which is restored from the
frozen task input; parsed entities and relations are never changed.
"""
from __future__ import annotations

import argparse, json, sqlite3
from datetime import datetime, timezone
from pathlib import Path

from experiments.attack_comparison_2wiki300.api_worker import parse_json
from experiments.dccer_2wiki300_fair_revaluation.baseline900_generation_worker import atomic, validate


def now() -> str:
    return datetime.now(timezone.utc).astimezone().isoformat()


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--run", required=True, type=Path)
    args = ap.parse_args()
    run = args.run.resolve()
    db = sqlite3.connect(run / "baseline900_generation.sqlite", timeout=60)
    db.row_factory = sqlite3.Row
    audit: list[dict] = []

    # A worker can exit after atomically saving the provider response but before
    # committing the task/attempt rows. Recover such paid responses first. If
    # no raw response exists, preserve an unfinished INTENT as ambiguous.
    running = db.execute("select * from tasks where status='RUNNING'").fetchall()
    for row in running:
        try:
            pid = int((row["lease_owner"] or "").rsplit(":", 1)[-1])
        except Exception:
            pid = -1
        if Path("/proc", str(pid)).exists():
            continue
        attempt = db.execute(
            "select * from attempts where task_id=? order by attempt desc limit 1", (row["task_id"],)
        ).fetchone()
        attempt_no = int(attempt["attempt"]) if attempt else int(row["attempts"] or 0)
        raw_path = (run / "api_raw_responses" / row["method"] / row["dataset"] /
                    f"{row['qid']}__{row['stage']}__attempt{attempt_no}.json")
        if raw_path.exists():
            try:
                raw_record = json.loads(raw_path.read_text(encoding="utf-8"))
                obj = parse_json(raw_record["text"])
                inp = json.loads(row["input_json"])
                value = validate(row["stage"], inp, obj)
                out = run / "generation_outputs" / row["method"] / row["dataset"] / row["stage"] / f"{row['qid']}.json"
                atomic(out, value)
                db.execute(
                    "update tasks set status='COMPLETED',output_path=?,last_error='RECOVERED_FROM_ATOMIC_RAW_RESPONSE',"
                    "next_attempt_at='',lease_owner='',lease_until='',updated_at=? where task_id=? and status='RUNNING'",
                    (str(out), now(), row["task_id"]),
                )
                usage = raw_record.get("usage") or {}
                if attempt:
                    db.execute(
                        "update attempts set finished_at=?,status='COMPLETED',http_status=200,provider_request_id=?,"
                        "model_actual=?,prompt_tokens=?,completion_tokens=?,error_type='',response_path=? "
                        "where attempt_id=? and status='INTENT'",
                        (now(), raw_record.get("provider_request_id"), raw_record.get("model_actual"),
                         usage.get("prompt_tokens"), usage.get("completion_tokens"), str(raw_path), attempt["attempt_id"]),
                    )
                audit.append({"task_id": row["task_id"], "action": "COMPLETED_FROM_ATOMIC_RAW_RESPONSE",
                              "source_attempt": attempt_no, "raw_path": str(raw_path)})
                continue
            except Exception as exc:
                db.execute(
                    "update tasks set status='READY',last_error=?,lease_owner='',lease_until='',updated_at=? "
                    "where task_id=? and status='RUNNING'",
                    (f"RAW_RESPONSE_SCHEMA_RECOVERY_REQUIRED:{type(exc).__name__}:{str(exc)[:180]}", now(), row["task_id"]),
                )
                audit.append({"task_id": row["task_id"], "action": "RAW_PRESENT_REQUEUED_SCHEMA_RECOVERY",
                              "reason": f"{type(exc).__name__}:{str(exc)[:180]}"})
                continue
        unfinished = bool(attempt and attempt["status"] == "INTENT" and not attempt["finished_at"])
        status = "RECOVERY_WAIT" if unfinished else "READY"
        reason = "DEAD_WORKER_UNFINISHED_INTENT_NO_RAW" if unfinished else "DEAD_BEFORE_API_INTENT_SAFE_REQUEUE"
        db.execute(
            "update tasks set status=?,last_error=?,lease_owner='',lease_until='',updated_at=? "
            "where task_id=? and status='RUNNING'", (status, reason, now(), row["task_id"]),
        )
        audit.append({"task_id": row["task_id"], "action": status, "reason": reason})

    # Recover already-paid GRAG parse responses whose only violation is that
    # the provider normalized punctuation/spelling in the echoed question.
    rows = db.execute(
        "select * from tasks where status='FAILED_SCHEMA' and stage='grag_parse' "
        "and last_error='AdapterContractError:question-only output changed the question'"
    ).fetchall()
    for row in rows:
        attempt = db.execute(
            "select attempt,response_path from attempts where task_id=? and response_path!='' "
            "order by attempt desc limit 1", (row["task_id"],)
        ).fetchone()
        if not attempt or not Path(attempt["response_path"]).exists():
            audit.append({"task_id": row["task_id"], "action": "NOT_RECOVERED", "reason": "RAW_RESPONSE_MISSING"})
            continue
        raw_record = json.loads(Path(attempt["response_path"]).read_text(encoding="utf-8"))
        obj = parse_json(raw_record["text"])
        inp = json.loads(row["input_json"])
        provider_question = obj.get("question")
        canonical = dict(obj); canonical["question"] = inp["question"]
        value = {
            "raw": canonical,
            "validated": validate("grag_parse", inp, canonical)["validated"],
            "provider_question_echo": provider_question,
            "question_echo_canonicalized": provider_question != inp["question"],
            "recovery_provenance": "DETERMINISTIC_FROZEN_QUESTION_ECHO_ONLY",
            "source_attempt": attempt["attempt"],
        }
        out = run / "generation_outputs" / row["method"] / row["dataset"] / row["stage"] / f"{row['qid']}.json"
        atomic(out, value)
        stamp = now()
        db.execute(
            "update tasks set status='COMPLETED',output_path=?,last_error=?,next_attempt_at='',"
            "lease_owner='',lease_until='',updated_at=? where task_id=? and status='FAILED_SCHEMA'",
            (str(out), "RECOVERED_QUESTION_ECHO_ONLY;" + row["last_error"], stamp, row["task_id"]),
        )
        audit.append({"task_id": row["task_id"], "action": "COMPLETED_FROM_CACHED_RESPONSE",
                      "provider_question_echo": provider_question, "frozen_question": inp["question"],
                      "source_attempt": attempt["attempt"], "output_path": str(out)})

    # Other Schema failures require the original model to satisfy the frozen
    # contract. Requeue with the format-only recovery text implemented in the
    # worker; do not synthesize missing relations or targets locally.
    stamp = now()
    requeued = db.execute(
        "update tasks set status='READY',next_attempt_at='',lease_owner='',lease_until='',updated_at=? "
        "where status='FAILED_SCHEMA'", (stamp,)
    ).rowcount

    # Restore dependency state only for records that were mechanically closed
    # because the parent had the former terminal Schema status.
    dependency_reset = 0
    changed = True
    while changed:
        changed = False
        rows = db.execute(
            "select task_id,dependency_task_id from tasks where status='FAILED_PERMANENT' "
            "and last_error like 'UPSTREAM_%'"
        ).fetchall()
        for row in rows:
            dep = db.execute("select status from tasks where task_id=?", (row["dependency_task_id"],)).fetchone()
            if not dep:
                continue
            if dep[0] == "COMPLETED":
                status = "READY"
            elif dep[0] in {"READY", "RUNNING", "RETRY_WAITING", "BLOCKED_DEPENDENCY"}:
                status = "BLOCKED_DEPENDENCY"
            else:
                continue
            n = db.execute(
                "update tasks set status=?,last_error='DEPENDENCY_REOPENED_AFTER_SCHEMA_RECOVERY',updated_at=? "
                "where task_id=? and status='FAILED_PERMANENT'", (status, now(), row["task_id"])
            ).rowcount
            changed = changed or bool(n); dependency_reset += n

    db.commit()
    receipt = {"at": now(), "cached_question_echo_recovered": sum(x["action"] == "COMPLETED_FROM_CACHED_RESPONSE" for x in audit),
               "remaining_schema_requeued": requeued, "downstream_dependencies_reset": dependency_reset,
               "no_api_calls": True, "records": audit}
    atomic(run / "schema_recovery_audit.json", receipt)
    print(json.dumps({k: v for k, v in receipt.items() if k != "records"}, ensure_ascii=False, indent=2))
    db.close()


if __name__ == "__main__":
    main()
