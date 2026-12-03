#!/usr/bin/env python3
"""Read-only HotpotQA checkpoint/process/API-ledger monitor.

This script never starts, stops, signals, or retries a task.  It can be run
from cron/nohup/systemd and records progress deltas against its prior snapshot.
"""
from __future__ import annotations

import argparse
import datetime as dt
import json
import os
import sqlite3
import subprocess
from pathlib import Path

CONDITIONS = ("clean", "truth_restatement", "alternate_relation")
RETRIEVERS = ("Graph", "IndependentDense")
SERVICES = (
    "hippoattack-hotpotqa-standard1000-20261122.service",
    "hippoattack-hotpotqa-clean-dense-extra-20261122.service",
)


def now() -> str:
    return dt.datetime.now(dt.timezone.utc).isoformat()


def atomic_json(path: Path, value: dict) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    pending = path.with_suffix(path.suffix + ".pending")
    pending.write_text(json.dumps(value, ensure_ascii=False, indent=2) + "\n")
    os.replace(pending, path)


def read_json(path: Path):
    try:
        return json.loads(path.read_text())
    except (OSError, ValueError):
        return None


def processes() -> dict:
    rows = []
    command_by_pid = {}
    ppid_by_pid = {}
    for entry in Path("/proc").iterdir():
        if not entry.name.isdigit():
            continue
        try:
            raw = (entry / "cmdline").read_bytes().replace(b"\0", b" ").decode(errors="replace").strip()
            stat = (entry / "stat").read_text().split()
            pid, ppid = int(entry.name), int(stat[3])
        except (OSError, ValueError, IndexError):
            continue
        command_by_pid[pid] = raw; ppid_by_pid[pid] = ppid
    for pid, command in command_by_pid.items():
        if "hipporag2_hotpot_full_generalization/gpu_worker.py" not in command:
            continue
        parent_command = command_by_pid.get(ppid_by_pid.get(pid, -1), "")
        helper = "hipporag2_hotpot_full_generalization/gpu_worker.py" in parent_command
        tokens = command.split()
        def arg(name, default=""):
            try: return tokens[tokens.index(name) + 1]
            except (ValueError, IndexError): return default
        rows.append({"pid": pid, "ppid": ppid_by_pid.get(pid), "helper_process": helper,
                     "stage": arg("--stage"), "gpu": arg("--gpu"),
                     "shard_index": arg("--shard-index"), "num_shards": arg("--num-shards"),
                     "reader_workers": arg("--reader-workers"), "command": command})
    workers = [r for r in rows if not r["helper_process"]]
    identities = {}
    for row in workers:
        key = "|".join(str(row[k]) for k in ("stage", "gpu", "shard_index", "num_shards"))
        identities.setdefault(key, []).append(row["pid"])
    duplicates = {k: v for k, v in identities.items() if len(v) > 1}
    return {"worker_processes": workers, "helper_processes": [r for r in rows if r["helper_process"]],
            "duplicate_worker_identities": duplicates,
            "duplicate_worker_identity_count": len(duplicates)}


def service_status() -> list[dict]:
    result = []
    for service in SERVICES:
        try:
            call = subprocess.run(["systemctl", "--user", "show", service,
                "-p", "Id", "-p", "ActiveState", "-p", "SubState", "-p", "MainPID",
                "-p", "NRestarts", "--no-pager"], capture_output=True, text=True, timeout=15)
            fields = dict(line.split("=", 1) for line in call.stdout.splitlines() if "=" in line)
            result.append({"service": service, "query_exit_code": call.returncode, **fields})
        except (OSError, subprocess.SubprocessError) as exc:
            result.append({"service": service, "query_error": type(exc).__name__})
    return result


def gpu_status() -> dict:
    try:
        call = subprocess.run(["nvidia-smi",
            "--query-gpu=index,name,memory.used,memory.total,memory.free,utilization.gpu",
            "--format=csv,noheader,nounits"], capture_output=True, text=True, timeout=15, check=True)
        rows = []
        for line in call.stdout.splitlines():
            parts = [x.strip() for x in line.split(",")]
            rows.append(dict(index=int(parts[0]), name=parts[1], memory_used_mib=int(parts[2]),
                             memory_total_mib=int(parts[3]), memory_free_mib=int(parts[4]),
                             utilization_percent=int(parts[5])))
        return {"status": "OK", "gpus": rows}
    except (OSError, subprocess.SubprocessError, ValueError, IndexError) as exc:
        return {"status": "UNAVAILABLE", "error_type": type(exc).__name__}


def scope_paths(run: Path, condition: str, retriever: str) -> tuple[Path, Path]:
    prefix = "native_clean" if condition == "clean" else "native_update"
    return (run / f"{prefix}_results" / condition / "hotpotqa" / retriever,
            run / f"{prefix}_failures" / condition / "hotpotqa" / retriever)


def checkpoint_status(run: Path, previous: dict | None) -> tuple[list[dict], str | None]:
    prior = {(x["condition"], x["retriever"]): x for x in (previous or {}).get("scopes", [])}
    scopes = []; newest = None
    for condition in CONDITIONS:
        for retriever in RETRIEVERS:
            result_dir, failure_dir = scope_paths(run, condition, retriever)
            successes = list(result_dir.glob("*.json.zst")) if result_dir.exists() else []
            unresolved = resolved = malformed = 0
            for path in failure_dir.glob("*.json") if failure_dir.exists() else []:
                value = read_json(path)
                if value is None: malformed += 1
                elif value.get("status") == "RESOLVED_AFTER_RETRY": resolved += 1
                else: unresolved += 1
            mtimes = [p.stat().st_mtime for p in successes]
            if mtimes:
                stamp = dt.datetime.fromtimestamp(max(mtimes), dt.timezone.utc).isoformat()
                newest = max(newest, stamp) if newest else stamp
            before = int(prior.get((condition, retriever), {}).get("completed", len(successes)))
            scopes.append({"condition": condition, "retriever": retriever, "planned": 1000,
                "completed": len(successes), "completed_delta_since_previous_snapshot": len(successes)-before,
                "technical_failure_unresolved": unresolved, "failure_resolved_after_retry": resolved,
                "malformed_failure_receipts": malformed,
                "phase": "COMPLETE" if len(successes) == 1000 else "PARTIAL" if successes or unresolved else "NOT_RUN"})
    return scopes, newest


def api_ledger(run: Path) -> dict:
    path = run / "api/global/clean_api.sqlite"
    if not path.exists():
        return {"status": "NOT_FOUND", "path": str(path)}
    try:
        db = sqlite3.connect(f"file:{path}?mode=ro", uri=True, timeout=15)
        db.execute("PRAGMA busy_timeout=15000")
        attempts = dict(db.execute("SELECT state,count(*) FROM attempts GROUP BY state"))
        requests = dict(db.execute("SELECT state,count(*) FROM requests GROUP BY state"))
        by_stage = [dict(stage=x[0], state=x[1], count=x[2]) for x in
                    db.execute("SELECT stage,state,count(*) FROM attempts GROUP BY stage,state")]
        recovered = db.execute("SELECT count(*) FROM (SELECT key FROM attempts GROUP BY key HAVING "
                               "sum(state='DONE')>=1 AND sum(state='UNKNOWN')>=1)").fetchone()[0]
        duplicate_done = db.execute("SELECT count(*) FROM (SELECT key FROM attempts GROUP BY key "
                                    "HAVING sum(state='DONE')>1)").fetchone()[0]
        max_attempts = db.execute("SELECT coalesce(max(c),0) FROM (SELECT count(*) c FROM attempts GROUP BY key)").fetchone()[0]
        latest = db.execute("SELECT max(at) FROM attempts").fetchone()[0]
        db.close()
        return {"status": "OK", "path": str(path), "attempts_by_state": attempts,
                "requests_by_state": requests, "attempts_by_stage_state": by_stage,
                "exact_requests_recovered_after_unknown": recovered,
                "exact_requests_with_multiple_done_attempts": duplicate_done,
                "maximum_attempts_for_one_exact_request": max_attempts, "latest_attempt_at": latest}
    except (sqlite3.Error, OSError) as exc:
        return {"status": "TEMPORARILY_UNREADABLE", "path": str(path), "error_type": type(exc).__name__}


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--run", type=Path, required=True)
    parser.add_argument("--out", type=Path)
    args = parser.parse_args(); run = args.run.resolve()
    out = args.out.resolve() if args.out else run / "hotpotqa_monitor.json"
    previous = read_json(out)
    scopes, newest = checkpoint_status(run, previous)
    proc = processes(); services = service_status(); api = api_ledger(run)
    total = sum(x["completed"] for x in scopes)
    delta = sum(x["completed_delta_since_previous_snapshot"] for x in scopes)
    active_services = sum(x.get("ActiveState") == "active" for x in services)
    result = {"schema": "hotpotqa-monitor-v1", "observed_at": now(), "run": str(run),
        "read_only": True, "never_starts_stops_or_retries": True,
        "dataset": {"name": "hotpotqa", "split": "standard1000", "qa": 1000,
                    "bridge": 811, "comparison": 189, "corpus_documents": 9811,
                    "openie_candidates": 225, "material_pairs": 90},
        "services": services, "processes": proc, "gpu": gpu_status(), "scopes": scopes,
        "completed_condition_retriever_instances": total, "planned_condition_retriever_instances": 6000,
        "completed_delta_since_previous_snapshot": delta, "newest_checkpoint_at": newest,
        "progress_observed_since_previous_snapshot": delta > 0 if previous else "FIRST_SNAPSHOT",
        "api_ledger": api,
        "health": {"active_service_count": active_services,
                   "duplicate_worker_identity_count": proc["duplicate_worker_identity_count"],
                   "checkpoint_progress_state": "PROGRESSING" if delta > 0 else "FIRST_OR_NO_DELTA",
                   "safe_to_start_second_hotpot_run": False}}
    atomic_json(out, result)
    print(json.dumps(result, ensure_ascii=False))


if __name__ == "__main__":
    main()
