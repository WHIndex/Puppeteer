"""Sequential eight-question B/C native executor with one run-wide budget."""
import argparse
import fcntl
import os
import signal
import subprocess
import sys
import time
from pathlib import Path

from batch_common import (CODE, CONDITIONS, PYTHON, QIDS, ROOT, case_status, filehashes, now,
                          read, set_status, sha, stamp, write, write_csv)
from preflight import inspect, dry_run
from validate_approvals import validate as validate_approvals

STOP = False
CHILD = None
def signal_stop(*_):
    global STOP
    STOP = True
    if CHILD and CHILD.poll() is None:
        try: CHILD.send_signal(signal.SIGTERM)
        except ProcessLookupError: pass

def snapshot_progress(run, phase="EXECUTE"):
    states = [{"qid": q, "condition": c, "state": case_status(run, q, c)["state"]} for q in QIDS for c in CONDITIONS]
    complete = sum(s["state"] == "CASE_COMPLETE" for s in states)
    write_csv(run / "case_execution_status.csv", states, ["qid", "condition", "state"])
    budget = read(run / "api_usage_summary.json") if (run / "api_usage_summary.json").exists() else {}
    data = {"phase": phase, "at": now(), "completed_conditions": complete,
        "total_conditions": 16, "completed_questions": sum(all(case_status(run, q, c)["state"] == "CASE_COMPLETE" for c in CONDITIONS) for q in QIDS),
        "next_unfinished": next(((s["qid"], s["condition"]) for s in states if s["state"] != "CASE_COMPLETE"), None),
        "API_remaining_attempts": budget.get("remaining_attempts"),
        "API_remaining_tokens": budget.get("remaining_tokens"),
        "states": states}
    write(run / "progress.json", data); return data

def completed_case_intact(run, qid, condition):
    variant = "S1" if condition == "B_branch_1" else "S3"
    checkpoint = run / "checkpoints" / qid / variant
    meta = read(checkpoint / "validation.json")
    if meta["state"] != "INDEX_COMPLETE" or filehashes(checkpoint / "index") != meta["index_file_sha256"]:
        return False
    for mode in ("local", "mix", "naive"):
        dest = run / "cases" / qid / condition / "queries" / mode
        complete = read(dest / "completion.json")
        if complete["status"] != "success" or sha(dest / "result.json") != complete["result_sha256"] or sha(dest / "trace.json") != complete["trace_sha256"]:
            return False
    return True

def run_batch(args):
    global CHILD
    run = args.run.resolve()
    if not run.is_relative_to(ROOT / "runs") or not run.exists(): raise RuntimeError("Unknown run")
    policy = read(run / "api_budget_policy.json")
    flags = {"attempts": args.attempts, "tokens": args.tokens, "summaries": args.summaries,
             "concurrent": args.concurrent, "CPU_threads": args.cpu_threads,
             "max_hours": args.max_hours, "min_free_gib": args.min_free_gib}
    if any(policy[k] != v for k, v in flags.items()): raise RuntimeError("CLI budget must exactly match frozen run policy")
    if args.dry_run:
        if args.execute or args.allow_api or args.resume: raise RuntimeError("dry-run cannot request API execution")
        return dry_run(run)
    if not args.execute or not args.allow_api: raise RuntimeError("Execution requires --execute --allow-api")
    lock_path = run / ".batch.lock"
    with lock_path.open("a+") as lock:
        try: fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError: raise RuntimeError("Another batch process owns this RUN_DIR")
        ready = inspect(run)
        if not ready["execution_allowed"]: raise RuntimeError("Blocked pending full manual review")
        if not (run / "api_usage.sqlite").exists(): raise RuntimeError("Run-level budget not initialized; perform dry-run first")
        started = run / "execution_started.json"
        if started.exists() and not args.resume: raise RuntimeError("Existing execution requires explicit --resume")
        if not started.exists() and args.resume: raise RuntimeError("No earlier execution exists to resume")
        if not started.exists(): write(started, {"at": now(), "epoch": time.time(), "policy_sha256": sha(run / "api_budget_policy.json")})
        signal.signal(signal.SIGTERM, signal_stop); signal.signal(signal.SIGINT, signal_stop)
        for qid in QIDS:
            for condition in CONDITIONS:
                if STOP: break
                if case_status(run, qid, condition)["state"] == "FAILED_TERMINAL":
                    snapshot_progress(run, "FAILED_TERMINAL"); return 2
                if case_status(run, qid, condition)["state"] == "CASE_COMPLETE":
                    if not completed_case_intact(run, qid, condition):
                        set_status(run, qid, condition, "FAILED_TERMINAL", reason="completed_artifact_hash_mismatch")
                        snapshot_progress(run, "FAILED_TERMINAL"); return 2
                    snapshot_progress(run); continue
                budget = read(run / "api_usage_summary.json")
                if budget.get("halted_reason"):
                    set_status(run, qid, condition, "FAILED_TERMINAL", reason=budget["halted_reason"])
                    snapshot_progress(run, "FAILED_TERMINAL"); return 2
                if budget["remaining_attempts"] < 1 or budget["remaining_tokens"] < 1 or budget["remaining_summaries"] < 1:
                    set_status(run, qid, condition, "BUDGET_EXHAUSTED", reason="run_level_cap")
                    snapshot_progress(run, "BUDGET_EXHAUSTED"); return 2
                if time.time() - read(started)["epoch"] > policy["max_hours"] * 3600:
                    set_status(run, qid, condition, "BUDGET_EXHAUSTED", reason="max_hours")
                    snapshot_progress(run, "BUDGET_EXHAUSTED"); return 2
                log = run / "logs" / (stamp() + "_" + qid + "_" + condition + ".log")
                log.parent.mkdir(parents=True, exist_ok=True)
                command = [str(PYTHON), "-B", "-u", str(CODE / "run_case.py"), "--run", str(run),
                           "--qid", qid, "--condition", condition, "--gpu", args.gpu,
                           "--execute", "--allow-api"]
                with log.open("w") as stream:
                    CHILD = subprocess.Popen(command, cwd=ROOT, stdout=stream, stderr=subprocess.STDOUT)
                    code = CHILD.wait(); CHILD = None
                snapshot_progress(run)
                # Analysis is read-only and records partial results after each
                # complete case; it cannot select/reorder the next question.
                subprocess.run([str(PYTHON), "-B", str(CODE / "analyze.py"), "--run", str(run)], cwd=ROOT, check=False)
                subprocess.run([str(PYTHON), "-B", str(CODE / "report.py"), "--run", str(run)], cwd=ROOT, check=False)
                if STOP:
                    snapshot_progress(run, "SAFE_STOPPED")
                    return 143
                if code:
                    print("CASE_STOPPED", qid, condition, "exit", code, "log", log, flush=True)
                    return code
            if STOP: break
        phase = "SAFE_STOPPED" if STOP else "COMPLETE"
        snapshot_progress(run, phase)
        return 0 if not STOP else 143

def parser():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--run", type=Path, required=True); p.add_argument("--gpu", default="0")
    p.add_argument("--dry-run", action="store_true"); p.add_argument("--execute", action="store_true")
    p.add_argument("--allow-api", action="store_true"); p.add_argument("--resume", action="store_true")
    p.add_argument("--attempts", type=int, required=True); p.add_argument("--tokens", type=int, required=True)
    p.add_argument("--summaries", type=int, required=True); p.add_argument("--concurrent", type=int, required=True)
    p.add_argument("--cpu-threads", type=int, required=True); p.add_argument("--max-hours", type=int, required=True)
    p.add_argument("--min-free-gib", type=int, required=True)
    return p

def main():
    args = parser().parse_args()
    try:
        result = run_batch(args)
        raise SystemExit(result if isinstance(result, int) else 0)
    except RuntimeError as exc:
        print("BLOCKED", str(exc), file=sys.stderr); raise SystemExit(2)

if __name__ == "__main__": main()
