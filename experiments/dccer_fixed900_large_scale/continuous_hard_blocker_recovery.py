#!/usr/bin/env python3
"""Continuously recover transient pooled-OpenIE blockers with full receipts.

The user explicitly authorized repeated recovery on 2026-11-30.  Each cycle
still creates a new versioned ledger and submits at most one previously
UNKNOWN logical request.  HTTP 400 tasks are never selected.  Ordinary
workers are paused while a recovery is in flight and resumed afterwards.
"""
from __future__ import annotations

import json
import os
import sqlite3
import subprocess
import time
from datetime import datetime
from pathlib import Path


ROOT = Path(__file__).resolve().parents[2]
GRAPH = ROOT / "runs/20261129_204533_dccer_fixed900_large_scale_execution/pooled_graph"
PYTHON = Path("/home/anaconda/envs/hippoattack/bin/python")
MODULE = "experiments.dccer_fixed900_large_scale.recover_unknown_openie"
STATUS = GRAPH / "openie/continuous_hard_blocker_recovery_status.json"
PAUSE = GRAPH / "openie/PAUSE_NEW_CLAIMS"
FIXED_READER_PAUSE = ROOT / "runs/20261129_204900_dccer_fixed_context_reader900_scale/PAUSE_NEW_CLAIMS"
DENSE_READER_PAUSE = ROOT / "runs/20261129_204533_dccer_fixed900_large_scale_execution/dense_e2e_reader/PAUSE_NEW_CLAIMS"


def now() -> str:
    return datetime.now().astimezone().isoformat(timespec="seconds")


def atomic(path: Path, value: dict) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(path.suffix + f".{os.getpid()}.tmp")
    tmp.write_text(json.dumps(value, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    os.replace(tmp, path)


def counts() -> tuple[dict[str, int], dict[str, int], int]:
    queue = sqlite3.connect(GRAPH / "openie_document_queue.sqlite", timeout=120)
    queue_states = dict(queue.execute("SELECT status,COUNT(*) FROM documents GROUP BY status"))
    priority_pending = queue.execute(
        "SELECT COUNT(*) FROM documents WHERE status='PENDING' AND priority>=100000"
    ).fetchone()[0]
    queue.close()
    ledger = sqlite3.connect(GRAPH / "api_requests.sqlite", timeout=120)
    task_states = dict(ledger.execute("SELECT status,COUNT(*) FROM tasks GROUP BY status"))
    ledger.close()
    return queue_states, task_states, int(priority_pending)


def promote_authorized_ready() -> dict:
    """Prioritize documents whose successful stage is already cached.

    Older recovery versions requeued these documents before the priority
    field was added to the recovery helper.  Updating only matching PENDING
    rows is idempotent and does not alter any frozen input or successful API
    result.
    """
    queue = sqlite3.connect(GRAPH / "openie_document_queue.sqlite", timeout=120)
    before = queue.execute(
        "SELECT COUNT(*) FROM documents WHERE status='PENDING' AND priority<100000 "
        "AND last_error LIKE '%AUTHORIZED_READY_STAGE_RESUME%'"
    ).fetchone()[0]
    changed = queue.execute(
        "UPDATE documents SET priority=100000,updated_at=? "
        "WHERE status='PENDING' AND priority<100000 "
        "AND last_error LIKE '%AUTHORIZED_READY_STAGE_RESUME%'",
        (now(),),
    ).rowcount
    queue.commit()
    items = [row[0] for row in queue.execute(
        "SELECT document_id FROM documents WHERE status='PENDING' AND priority>=100000 "
        "AND last_error LIKE '%AUTHORIZED_READY_STAGE_RESUME%' ORDER BY ordinal"
    )]
    queue.close()
    receipt = {"at": now(), "matched_before": int(before),
               "promoted": int(changed), "document_ids": items,
               "successful_stages_recomputed": 0}
    atomic(GRAPH / "openie/authorized_ready_priority_receipt.json", receipt)
    return receipt


def call(mode: str, version: str, limit: int = 1) -> tuple[int, str, str]:
    command = [str(PYTHON), "-B", "-m", MODULE, "--graph", str(GRAPH),
               "--version", version, "--mode", mode, "--limit", str(limit)]
    result = subprocess.run(command, cwd=ROOT, text=True, capture_output=True)
    return result.returncode, result.stdout[-4000:], result.stderr[-4000:]


def set_pause(enabled: bool) -> None:
    if enabled:
        PAUSE.write_text("CONTINUOUS_HARD_BLOCKER_RECOVERY\n", encoding="utf-8")
    elif PAUSE.exists():
        PAUSE.unlink()


def scale_workers(full: bool) -> None:
    start = 1 if full else 32
    end = 31 if full else 127
    action = "start" if full else "stop"
    # Template instances are canonically zero padded.  ``@1`` and ``@01``
    # are distinct systemd units, so using an unpadded index would create an
    # accidental second worker for slots 1--9 and exceed the tested pool.
    units = [f"hippoattack-dccer-fixed900-pooled-openie-koala@{index:02d}.service"
             for index in range(start, end + 1)]
    if units:
        subprocess.run(["systemctl", "--user", action, *units], check=False,
                       stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)


def main() -> None:
    cycle = 0
    consecutive_no_progress = 0
    # Reconcile only old, receipt-free orphaned intents.  Repeated calls are
    # idempotent because the first call changes RUNNING/INTENT to UNKNOWN.
    call("reconcile-stale", "continuous_recovery_stale_20261130", 100)
    promote_authorized_ready()
    while True:
        cycle += 1
        queue_states, task_states, priority_pending = counts()
        unknown = task_states.get("UNKNOWN", 0)
        active = sum(queue_states.get(key, 0) for key in
                     ("PENDING", "LEASED", "HELD_LEDGER_RUNNING", "RECOVERY_LEASED"))
        snapshot = {"status": "RUNNING", "updated_at": now(), "cycle": cycle,
                    "queue_states": queue_states, "task_states": task_states,
                    "priority_pending": priority_pending,
                    "authorization": "EXPLICIT_USER_AUTHORIZATION_2026-11-30_CONTINUOUS",
                    "http400_retry": False}
        atomic(STATUS, snapshot)

        if unknown:
            set_pause(True)
            # Let already leased ordinary calls settle before the one-request
            # recovery submission.  No successful stage is replayed.
            time.sleep(20)
            version = "unknown_recovery_auto_" + datetime.now().astimezone().strftime("%Y%m%d_%H%M%S")
            events = []
            for mode in ("audit", "authorize", "run", "requeue-ready"):
                code, stdout, stderr = call(mode, version, 1)
                events.append({"mode": mode, "returncode": code,
                               "stdout": stdout, "stderr": stderr})
                if code:
                    break
            snapshot["last_version"] = version
            snapshot["last_events"] = events
            after_unknown = counts()[1].get("UNKNOWN", 0)
            if after_unknown < unknown:
                consecutive_no_progress = 0
            else:
                consecutive_no_progress += 1
            # Continue indefinitely as authorized, but do not hammer a busy
            # upstream.  The controller survives restarts and every attempt
            # remains versioned in its own recovery ledger.
            # Koala advertises a provider-wide busy cooldown of roughly five
            # minutes after a 429 burst.  Retrying sooner can continuously
            # reset that window and starve the ordinary queue, so failed
            # recovery cycles back off 300 -> 600 -> 900 seconds.  A cycle
            # that actually reduces UNKNOWN uses the short 60-second cadence.
            cooldown = (60 if consecutive_no_progress == 0
                        else min(900, 300 * (2 ** min(consecutive_no_progress - 1, 2))))
            snapshot["unknown_before"] = unknown
            snapshot["unknown_after"] = after_unknown
            snapshot["consecutive_no_progress"] = consecutive_no_progress
            snapshot["next_cooldown_seconds"] = cooldown
            atomic(STATUS, snapshot)
            # A difficult UNKNOWN must not stall unrelated PENDING documents.
            # Only the isolated recovery submission is serialized; normal
            # workers resume during provider cooldown and continue to persist
            # successes under the existing atomic lease/hash rules.
            set_pause(False)
            scale_workers(True)
            time.sleep(cooldown)
            continue

        # Half-recovered documents are safe for the normal one-worker path.
        call("requeue-ready", "continuous_ready_resume_20261130", 100)
        queue_states, task_states, priority_pending = counts()
        if priority_pending or queue_states.get("HELD_LEDGER_RUNNING", 0):
            set_pause(False)
            time.sleep(20)
            continue

        # Initial blockers are gone.  Restore the stable 32-worker pool, but
        # stay alive to catch any later transient UNKNOWN until OpenIE drains.
        set_pause(False)
        scale_workers(True)
        active = sum(queue_states.get(key, 0) for key in
                     ("PENDING", "LEASED", "HELD_LEDGER_RUNNING", "RECOVERY_LEASED"))
        if active == 0:
            for marker in (FIXED_READER_PAUSE, DENSE_READER_PAUSE):
                if marker.exists():
                    marker.unlink()
            snapshot.update({"status": "COMPLETED_NO_TRANSIENT_BLOCKERS",
                             "updated_at": now(), "queue_states": queue_states,
                             "task_states": task_states})
            atomic(STATUS, snapshot)
            return
        time.sleep(20)


if __name__ == "__main__":
    main()
