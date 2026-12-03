"""Fault-isolated supervisor for the frozen Hybrid DEV100 natural E2E run."""
from __future__ import annotations

import csv
import hashlib
import json
import os
import sqlite3
import subprocess
import sys
import time
from pathlib import Path

from experiments.dccer_hybrid_competing_evidence.pipeline import atomic_json, e2e_dir

ROOT = Path(__file__).resolve().parents[2]
DEFAULT_RUN = ROOT / "runs/20261128_165726_dccer_hybrid_competing_evidence"


def tail_signature(path: Path) -> str:
    if not path.exists(): return "NO_LOG"
    return hashlib.sha256(path.read_bytes()[-12000:]).hexdigest()


def rss_kib(pid: int) -> int:
    try:
        for line in Path(f"/proc/{pid}/status").read_text().splitlines():
            if line.startswith("VmRSS:"): return int(line.split()[1])
    except (FileNotFoundError, ProcessLookupError): pass
    return 0


def mem_available_kib() -> int:
    for line in Path("/proc/meminfo").read_text().splitlines():
        if line.startswith("MemAvailable:"): return int(line.split()[1])
    return 0


def counts(out: Path) -> dict:
    return {
        "dense_cases": len(list(out.glob("cases/*/dense.json"))),
        "graph_cases": len(list(out.glob("cases/*/graph.json"))),
        "mechanism_cases": len(list(out.glob("cases/*/mechanism.json"))),
        "dense_reader": len(list(out.glob("reader_results/IndependentDense/*/*.json"))),
        "graph_reader": len(list(out.glob("reader_results/Graph/*/*.json"))),
        "technical_failures": len(list(out.glob("cases/*/failure.json"))) + len(list(out.glob("dense_failures/*.json"))),
        "terminals": len(list(out.glob("cases/*/terminal.json"))) + len(list(out.glob("reader_terminal/*/*/*.json"))),
    }


def request_counts(out: Path) -> dict:
    db = out / "api_requests.sqlite"
    result = {"api_completed": 0, "api_pending": 0, "api_unknown": 0, "duplicate_completed_hashes": 0}
    if not db.exists(): return result
    try:
        con = sqlite3.connect(db, timeout=1)
        for status, n in con.execute("select status,count(*) from tasks group by status"):
            key = {"COMPLETED": "api_completed", "UNKNOWN": "api_unknown"}.get(status, "api_pending")
            result[key] += n
        result["duplicate_completed_hashes"] = con.execute(
            "select count(*) from (select request_hash from attempts where status='COMPLETED' group by request_hash having count(*)>1)"
        ).fetchone()[0]
        con.close()
    except sqlite3.Error: pass
    return result


def run(run_dir: Path) -> None:
    run_dir = run_dir.resolve(); out = e2e_dir(run_dir); recovery = run_dir / "e2e_recovery"
    logs = recovery / "logs"; logs.mkdir(parents=True, exist_ok=True)
    # Hard preconditions: this supervisor is not allowed to regenerate them.
    required = {
        "openie_status.json": ("status", "COMPLETED"),
        "embedding_status.json": ("status", "COMPLETED"),
        "delta_status_s0.json": ("status", "COMPLETED"),
        "delta_status_s1.json": ("status", "COMPLETED"),
        "clean_graph_status_s0.json": ("status", "COMPLETED"),
        "clean_graph_status_s1.json": ("status", "COMPLETED"),
    }
    for filename, (key, expected) in required.items():
        value = json.loads((out / filename).read_text())
        if value.get(key) != expected: raise RuntimeError(f"unsafe recovery prerequisite {filename}: {value}")

    base = [sys.executable, "-u", "-m", "experiments.dccer_hybrid_competing_evidence.pipeline"]
    specs = {}
    for phase in ("dense-worker", "graph-worker"):
        for shard in range(4):
            name = ("dense" if phase.startswith("dense") else "graph") + f"_s{shard}"
            specs[name] = base + [phase, "--run", str(run_dir), "--shard", str(shard), "--shards", "4"]
    specs["alias"] = base + ["alias", "--run", str(run_dir)]
    specs["reader"] = base + ["reader", "--run", str(run_dir), "--workers", "8"]

    active = {}; completed = set(); blocked = {}; retries = {name: 0 for name in specs}; signatures = {}

    def launch(name: str) -> None:
        retries[name] += 1
        log = logs / f"formal_{name}_attempt{retries[name]}.log"
        handle = log.open("a", buffering=1)
        handle.write(f"[{time.strftime('%Y-%m-%dT%H:%M:%S%z')}] {' '.join(specs[name])}\n")
        process = subprocess.Popen(specs[name], stdout=handle, stderr=subprocess.STDOUT, cwd=ROOT)
        active[name] = {"process": process, "handle": handle, "log": log, "started": time.time()}

    for name in [x for x in specs if x.startswith("dense_") or x.startswith("graph_")] + ["alias"]: launch(name)
    metrics_path = recovery / "throughput_and_resource_usage.csv"
    fields = ["timestamp", "elapsed_seconds", "active_processes", "resident_rss_gib", "mem_available_gib",
              "dense_cases", "graph_cases", "mechanism_cases", "dense_reader", "graph_reader",
              "technical_failures", "terminals", "api_completed", "api_pending", "api_unknown",
              "duplicate_completed_hashes"]
    write_header = not metrics_path.exists(); started = time.time(); last_sample = 0.0
    while True:
        for name, entry in list(active.items()):
            code = entry["process"].poll()
            if code is None: continue
            entry["handle"].close(); del active[name]
            if code == 0:
                completed.add(name)
            else:
                signature = tail_signature(entry["log"])
                signatures.setdefault(name, []).append(signature)
                repeated = len(signatures[name]) >= 3 and len(set(signatures[name][-3:])) == 1
                if retries[name] < 3 and not repeated:
                    time.sleep(10); launch(name)
                else:
                    blocked[name] = {"returncode": code, "attempts": retries[name], "signature": signature,
                                     "log": str(entry["log"]), "deterministic_repeat": repeated}
        if "alias" in completed and "reader" not in active and "reader" not in completed and "reader" not in blocked:
            launch("reader")
        now = time.time()
        if now - last_sample >= 15:
            value = counts(out); value.update(request_counts(out))
            row = {"timestamp": time.strftime("%Y-%m-%dT%H:%M:%S%z"), "elapsed_seconds": round(now-started, 3),
                   "active_processes": len(active),
                   "resident_rss_gib": round(sum(rss_kib(x["process"].pid) for x in active.values()) / 1024**2, 3),
                   "mem_available_gib": round(mem_available_kib() / 1024**2, 3), **value}
            with metrics_path.open("a", newline="") as handle:
                writer = csv.DictWriter(handle, fieldnames=fields)
                if write_header: writer.writeheader(); write_header = False
                writer.writerow(row)
            atomic_json(recovery / "runtime_status.json", {
                "status": "BLOCKED" if blocked else "RUNNING", "active": {k: v["process"].pid for k,v in active.items()},
                "completed_processes": sorted(completed), "blocked_processes": blocked, "retries": retries,
                "counts": value, "updated_at": row["timestamp"],
            })
            last_sample = now
        retrieval_names = {x for x in specs if x.startswith("dense_") or x.startswith("graph_")}
        if blocked:
            # Do not kill healthy queues.  Wait for their natural completion,
            # then preserve a terminal engineering diagnosis without systemd restart.
            if not active:
                atomic_json(recovery / "recovery_validation.json", {"status": "BLOCKED_DETERMINISTIC",
                            "blocked": blocked, "completed": sorted(completed), "counts": counts(out)})
                return
        elif retrieval_names.issubset(completed) and "alias" in completed and "reader" in completed:
            break
        time.sleep(2)

    analysis_log = logs / "formal_analysis.log"
    with analysis_log.open("a") as handle:
        code = subprocess.run(base + ["analyze", "--run", str(run_dir)], stdout=handle, stderr=subprocess.STDOUT, cwd=ROOT).returncode
        if code == 0:
            code = subprocess.run([sys.executable, "-u", "-m", "experiments.dccer_hybrid_competing_evidence.recovery_final_analysis"],
                                  stdout=handle, stderr=subprocess.STDOUT, cwd=ROOT).returncode
    status = "COMPLETED" if code == 0 else "BLOCKED_ANALYSIS"
    atomic_json(recovery / "recovery_validation.json", {"status": status, "analysis_returncode": code,
                "completed": sorted(completed), "counts": counts(out), "requests": request_counts(out),
                "updated_at": time.strftime("%Y-%m-%dT%H:%M:%S%z")})


if __name__ == "__main__":
    target = Path(sys.argv[1]) if len(sys.argv) > 1 else DEFAULT_RUN
    run(target)
