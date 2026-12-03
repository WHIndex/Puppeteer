"""Bounded, durable subprocess execution for non-model scheduler jobs.

Model jobs remain disabled until a request-level metering adapter is installed.
"""
import fcntl
import hashlib
import os
import signal
import subprocess
import time
from datetime import datetime, timezone
from pathlib import Path


def utc():
    return datetime.now(timezone.utc).isoformat()


def hash_file(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def run_job(db, run, task_id, argv, input_path=None, output_path=None,
            timeout_seconds=60, index_id=None, model_job=False, max_retries=1):
    if model_job:
        raise RuntimeError("Model jobs require a verified request-level budget meter; none is configured")
    if timeout_seconds <= 0:
        raise ValueError("finite positive timeout required")
    if not argv or not isinstance(argv, list):
        raise ValueError("argv list required; shell execution is prohibited")
    row = db.execute("SELECT * FROM tasks WHERE task_id=?", (task_id,)).fetchone()
    if row is None:
        raise KeyError(task_id)
    if row["status"] == "COMPLETED":
        if input_path and row["input_hash"] != hash_file(input_path):
            raise RuntimeError("completed task input hash changed")
        if output_path and row["output_hash"] != hash_file(output_path):
            raise RuntimeError("completed task output hash changed")
        return "SKIPPED_ALREADY_COMPLETED"
    if row["status"] == "RUNNING":
        raise RuntimeError("task is already running; refusing duplicate launch")
    if row["retry_count"] >= max_retries and row["status"] in ("FAILED", "INTERRUPTED"):
        raise RuntimeError("retry limit reached")
    deps = __import__("json").loads(row["dependencies_json"])
    for dep in deps:
        dep_row = db.execute("SELECT status FROM tasks WHERE task_id=?", (dep,)).fetchone()
        if not dep_row or dep_row[0] != "COMPLETED":
            raise RuntimeError(f"dependency not completed: {dep}")
    run = Path(run)
    (run / "task_logs").mkdir(parents=True, exist_ok=True)
    (run / "index_locks").mkdir(parents=True, exist_ok=True)
    lock_name = hashlib.sha256((index_id or task_id).encode()).hexdigest()
    with (run / "index_locks" / (lock_name + ".lock")).open("w") as index_lock:
        try:
            fcntl.flock(index_lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError:
            raise RuntimeError("another writer owns this index/job lock")
        stamp = datetime.now().strftime("%Y%m%d_%H%M%S")
        log = run / "task_logs" / f"{stamp}_{task_id.replace(':', '_')}.log"
        db.execute("UPDATE tasks SET status='RUNNING', pid=NULL, started_at=?, ended_at=NULL, "
                   "input_hash=?, reason='' WHERE task_id=?", (utc(), hash_file(input_path) if input_path else None, task_id))
        db.commit()
        status, reason = "FAILED", "unknown"
        with log.open("w", encoding="utf-8") as out:
            proc = subprocess.Popen(argv, cwd=run, stdout=out, stderr=subprocess.STDOUT,
                                    stdin=subprocess.DEVNULL, start_new_session=True,
                                    env={**os.environ, "OMP_NUM_THREADS": "16", "OPENBLAS_NUM_THREADS": "16"})
            db.execute("UPDATE tasks SET pid=? WHERE task_id=?", (proc.pid, task_id)); db.commit()
            deadline = time.monotonic() + timeout_seconds
            while proc.poll() is None:
                stopped = db.execute("SELECT value FROM meta WHERE key='stop_requested'").fetchone()
                if stopped and stopped[0] == "1":
                    status, reason = "INTERRUPTED", "stop_requested"
                    break
                if time.monotonic() >= deadline:
                    status, reason = "FAILED", "timeout"
                    break
                time.sleep(0.05)
            if proc.poll() is None:
                os.killpg(proc.pid, signal.SIGTERM)
                try:
                    proc.wait(timeout=3)
                except subprocess.TimeoutExpired:
                    os.killpg(proc.pid, signal.SIGKILL)
                    proc.wait(timeout=3)
            if reason == "unknown":
                status, reason = ("COMPLETED", "") if proc.returncode == 0 else ("FAILED", f"exit_code={proc.returncode}")
        if status == "COMPLETED" and output_path and not Path(output_path).is_file():
            status, reason = "FAILED", "expected_output_missing"
        output_hash = hash_file(output_path) if status == "COMPLETED" and output_path else None
        db.execute("UPDATE tasks SET status=?, pid=NULL, ended_at=?, output_hash=?, retry_count=retry_count+?, reason=? "
                   "WHERE task_id=?", (status, utc(), output_hash, int(status != "COMPLETED"), reason, task_id))
        db.commit()
        return status
