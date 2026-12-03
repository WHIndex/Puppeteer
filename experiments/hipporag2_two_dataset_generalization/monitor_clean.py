#!/usr/bin/env python3
"""Read-only, one-shot progress report for the two native Clean pipelines."""
from __future__ import annotations

import argparse
import json
import re
import sqlite3
import subprocess
from datetime import datetime, timedelta, timezone
from pathlib import Path


def process_alive(path: Path) -> str:
    if not path.exists():
        return "NO_PROCESS_RECEIPT"
    try:
        record = json.loads(path.read_text())
        cmdline = Path(f"/proc/{int(record['pid'])}/cmdline").read_bytes()
    except FileNotFoundError:
        # User systemd services can be outside the tool sandbox's /proc view.
        return "NOT_VISIBLE_IN_CURRENT_PROCESS_NAMESPACE"
    except (OSError, ValueError, KeyError, json.JSONDecodeError):
        return "UNKNOWN"
    return "RUNNING" if b"native_clean.py" in cmdline and record["dataset"].encode() in cmdline else "PID_REUSED_OR_STOPPED"


def service_state(dataset: str, run: Path, stage: str = "clean") -> str:
    names = ([f"hippoattack-{dataset}-openie-recovery-20261120.service",
              f"hippoattack-{dataset}-openie-apilio-20261120.service",
              f"hippoattack-{dataset}-openie-retry4-{run.name[:8]}.service",
              f"hippoattack-{dataset}-openie-retry3-{run.name[:8]}.service",
              f"hippoattack-{dataset}-openie-retry2-{run.name[:8]}.service",
              f"hippoattack-{dataset}-openie-retry1-{run.name[:8]}.service",
              f"hippoattack-{dataset}-openie-v2-{run.name[:8]}.service",
              f"hippoattack-{dataset}-openie-{run.name[:8]}.service"] if stage == "openie" else
             [f"hippoattack-{dataset}-earlygpu-v2-{run.name[:8]}.service",
              f"hippoattack-{dataset}-earlygpu-{run.name[:8]}.service"] if stage == "earlygpu" else
             [f"hippoattack-{dataset}-{stage}-{run.name[:8]}.service"])
    last = "UNKNOWN"
    for name in names:
        try:
            result = subprocess.run(["systemctl", "--user", "is-active", name], capture_output=True, text=True,
                                    timeout=3, check=False)
        except (OSError, subprocess.TimeoutExpired):
            return "UNKNOWN"
        if result.returncode == 0:
            return result.stdout.strip()
        if "Operation not permitted" in result.stderr:
            return "NOT_VISIBLE_IN_CURRENT_SANDBOX"
        last = result.stdout.strip() or last
    return last


def log_progress(run: Path, dataset: str) -> dict:
    logs = sorted(run.glob(f"*_{dataset}_clean_pipeline_systemd.log"))
    if not logs:
        return {"log": "NOT_FOUND"}
    path = logs[-1]
    with path.open("rb") as stream:
        stream.seek(max(0, path.stat().st_size - 262144))
        tail = stream.read().decode("utf-8", "replace")
    clean = tail.replace("\r", "\n")
    matches = re.findall(r"Batch Encoding:\s*[^\n]*?([0-9]+)/([0-9]+)", clean)
    events = [line.strip() for line in clean.splitlines()
              if line.startswith(("START ", "DONE ", "INDEX_COMPLETE", "INDEX_ALREADY_COMPLETE", "QA_COMPLETE", "WAIT_GPU", "SAFE_PAUSE"))]
    return {"log": str(path), "last_batch_encoding": "/".join(matches[-1]) if matches else "NOT_VISIBLE",
            "last_event": events[-1] if events else "NOT_VISIBLE", "bytes": path.stat().st_size}


def preextract_log(run: Path, dataset: str) -> dict:
    logs = sorted([*run.glob(f"*_{dataset}_openie_preextract*.log"),
                   *run.glob(f"*_{dataset}_openie_recovery.log")])
    if not logs:
        return {"log": "NOT_FOUND"}
    path = logs[-1]
    with path.open("rb") as stream:
        stream.seek(max(0, path.stat().st_size - 4096))
        lines = stream.read().decode("utf-8", "replace").splitlines()
    return {"log": str(path), "last_line": lines[-1] if lines else "NO_PROGRESS_LINE_YET",
            "bytes": path.stat().st_size}


def early_gpu_log(run: Path, dataset: str) -> dict:
    logs = sorted(run.glob(f"*_{dataset}_early_gpu*.log"))
    if not logs:
        return {"log": "NOT_FOUND"}
    path = logs[-1]
    with path.open("rb") as stream:
        stream.seek(max(0, path.stat().st_size - 16384))
        tail = stream.read().decode("utf-8", "replace")
    matches = re.findall(r"Batch Encoding:\s*[^\r\n]*?([0-9]+)/([0-9]+)", tail)
    return {"log": str(path), "latest_batch": "/".join(matches[-1]) if matches else "NOT_VISIBLE",
            "complete": "EARLY_GPU_COMPLETE" in tail, "bytes": path.stat().st_size}


def api_progress(dbpath: Path) -> dict:
    if not dbpath.exists():
        return {"status": "NOT_STARTED"}
    now = datetime.now(timezone.utc)
    with sqlite3.connect(f"file:{dbpath}?mode=ro", uri=True, timeout=10) as db:
        states = dict(db.execute("SELECT state,count(*) FROM attempts GROUP BY state"))
        stages = [{"stage": a, "state": b, "count": n}
                  for a, b, n in db.execute("SELECT stage,state,count(*) FROM attempts GROUP BY stage,state ORDER BY stage,state")]
        errors = [{"http_status": status, "error_type": kind, "count": n}
                  for status, kind, n in db.execute("SELECT http_status,error_type,count(*) FROM attempts WHERE state='UNKNOWN' GROUP BY 1,2 ORDER BY 3 DESC")]
        windows = {}
        for minutes in (20, 60):
            since = (now - timedelta(minutes=minutes)).isoformat()
            attempts, success, unknown = db.execute(
                "SELECT count(*),sum(state='DONE'),sum(state='UNKNOWN') FROM attempts WHERE at>=?", (since,)
            ).fetchone()
            windows[f"last_{minutes}_minutes"] = {"attempts": attempts, "success": success or 0,
                                                    "unknown": unknown or 0,
                                                    "successful_http_per_minute": round((success or 0) / minutes, 3)}
        unique_done = db.execute("SELECT count(*) FROM requests WHERE state='DONE'").fetchone()[0]
        cache_hits = db.execute("SELECT count(*) FROM events WHERE cache_hit=1").fetchone()[0]
        tokens = db.execute("SELECT coalesce(sum(CASE WHEN state='DONE' THEN input_tokens+output_tokens ELSE reserved_tokens END),0) FROM attempts").fetchone()[0]
    return {"attempts": sum(states.values()), "states": states, "stages": stages, "errors": errors,
            "unique_cached_responses": unique_done, "exact_cache_hits": cache_hits,
            "charged_or_reserved_tokens": tokens, "windows": windows}


def main(run: Path) -> None:
    run = run.resolve()
    datasets = {}
    for name in ("musique", "2wiki"):
        corpus = json.loads((run / "materialized_clean_corpus_manifest.json").read_text())[name]
        index = run / "clean_indexes" / name
        openie = index / "openie_results_ner_gpt-4o-mini.json"
        try:
            committed = len(json.loads(openie.read_text()).get("docs", [])) if openie.exists() else 0
        except json.JSONDecodeError:
            committed = "FILE_BEING_WRITTEN"
        status = run / f"clean_status_clean_{name}.json"
        preextract_status = run / f"preextract_status_{name}.json"
        preextract_record = json.loads(preextract_status.read_text()) if preextract_status.exists() else None
        receipt = index / "index_manifest.json"
        result_base = run / "native_clean_results" / "clean" / name
        datasets[name] = {
            "corpus_docs": corpus["corpus_docs"],
            "openie_committed_docs": committed,
            "index_complete": receipt.exists(),
            "graph_qa_complete": len(list((result_base / "Graph").glob("*.json"))),
            "dense_qa_complete": len(list((result_base / "IndependentDense").glob("*.json"))),
            "active_native_process": process_alive(run / f"native_process_clean_{name}.json"),
            "systemd_service": service_state(name, run),
            "openie_preextract_service": service_state(name, run, "openie"),
            "openie_preextract": preextract_record if preextract_record is not None else "NOT_STARTED",
            "openie_recovery_api": api_progress(Path(preextract_record["recovery_ledger"]))
            if isinstance(preextract_record, dict) and preextract_record.get("recovery_ledger") else "NOT_STARTED",
            "openie_per_doc_checkpoints": len(list((run / "clean_openie_per_doc" / name).glob("*.json"))),
            "openie_preextract_log": preextract_log(run, name),
            "early_gpu_service": service_state(name, run, "earlygpu"),
            "early_gpu": early_gpu_log(run, name),
            "early_gpu_poller_service": service_state(name, run, "gpupoller"),
            "early_gpu_poller": json.loads((run / f"early_gpu_poller_status_{name}.json").read_text())
            if (run / f"early_gpu_poller_status_{name}.json").exists() else "NOT_STARTED",
            "status": json.loads(status.read_text()) if status.exists() else "NOT_STARTED",
            "log": log_progress(run, name),
        }
    fs = __import__("os").statvfs(run)
    print(json.dumps({"at": datetime.now(timezone.utc).isoformat(), "run": str(run),
                      "disk_free_gib": round(fs.f_bavail * fs.f_frsize / 2**30, 2),
                      "datasets": datasets, "api": api_progress(run / "clean_api.sqlite")},
                     ensure_ascii=False, indent=2))


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("run", type=Path)
    args = parser.parse_args()
    main(args.run)
