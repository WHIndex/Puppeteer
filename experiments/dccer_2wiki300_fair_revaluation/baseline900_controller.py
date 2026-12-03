#!/usr/bin/env python3
"""Unattended hand-off from completed baseline900 indexes to retrieval/Reader."""
from __future__ import annotations

import argparse
import json
import os
import sqlite3
import subprocess
import time
from datetime import datetime
from pathlib import Path

from .baseline900_execute import (
    DATASETS, METHODS, RETRIEVERS, reader_resolved, retrieval_complete, summarize,
)

ROOT = Path(__file__).resolve().parents[2]
DEFAULT_RUN = ROOT / "runs/20261130_102118_dccer_baselines_2wiki300_fair_revaluation"
PYTHON = "/home/anaconda/envs/hippoattack/bin/python"
# Interleave methods so neither public baseline is starved behind the other.
TASK_ORDER = [
    (method, dataset)
    for dataset in DATASETS
    for method in METHODS
]
DATASET_SLUG = {"2WikiMultiHopQA": "2wiki", "HotpotQA": "hotpot", "MuSiQue": "musique"}


def now() -> str:
    return datetime.now().astimezone().isoformat(timespec="seconds")


def process_lines() -> list[str]:
    return subprocess.run(["ps", "-eo", "args="], capture_output=True, text=True, check=False).stdout.splitlines()


def running_retrieval() -> dict[tuple[str, str], int]:
    result = {}
    for line in process_lines():
        if "baseline900_execute" not in line or " retrieve " not in line:
            continue
        words = line.split()
        try:
            result[(words[words.index("--method") + 1], words[words.index("--dataset") + 1])] = int(words[words.index("--gpu") + 1])
        except (ValueError, IndexError):
            continue
    return result


def running_readers() -> set[tuple[str, str, str]]:
    result = set()
    for line in process_lines():
        if "baseline900_execute" not in line or " reader " not in line:
            continue
        words = line.split()
        try:
            result.add((words[words.index("--method") + 1], words[words.index("--dataset") + 1], words[words.index("--retriever") + 1]))
        except (ValueError, IndexError):
            continue
    return result


def gpu_free() -> dict[int, int]:
    output = subprocess.run(
        ["nvidia-smi", "--query-gpu=index,memory.free", "--format=csv,noheader,nounits"],
        capture_output=True, text=True, check=False,
    ).stdout
    result = {}
    for line in output.splitlines():
        try:
            a, b = [int(x.strip()) for x in line.split(",")]
            result[a] = b
        except (ValueError, TypeError):
            continue
    return result


def recover_model_snapshot_mismatches(run: Path) -> int:
    """Make rejected wrong-model attempts eligible for a bounded retry.

    Attempt rows and provider receipts are untouched.  Only the logical task
    state moves from permanent to cooling/retry because the response was not
    part of the frozen model contract and was never consumed.
    """
    path = run / "api_requests.sqlite"
    if not path.exists():
        return 0
    db = sqlite3.connect(path, timeout=60)
    try:
        rows = db.execute(
            "SELECT task_id,attempts,last_error FROM tasks WHERE status='FAILED_PERMANENT' "
            "AND attempts < 8 AND (last_error LIKE 'ValueError:provider returned an unexpected model%' "
            "OR last_error LIKE 'ModelSnapshotMismatch:%')"
        ).fetchall()
        if not rows:
            return 0
        stamp = now()
        db.executemany(
            "UPDATE tasks SET status='RETRY_WAITING',next_attempt_at=?,"
            "retry_class='MODEL_SNAPSHOT_MISMATCH_BOUNDED_RETRY_V1',updated_at=? WHERE task_id=?",
            [(stamp, stamp, row[0]) for row in rows],
        )
        db.commit()
        receipt = run / "model_snapshot_mismatch_recovery.json"
        previous = json.loads(receipt.read_text()) if receipt.exists() else {"events": []}
        previous.setdefault("events", []).append({
            "at": stamp, "count": len(rows),
            "task_ids_sha256": __import__("hashlib").sha256(
                "\n".join(sorted(row[0] for row in rows)).encode()).hexdigest(),
            "policy": "REJECT_OUTPUT_AND_BOUNDED_RETRY;ATTEMPT_HISTORY_PRESERVED",
        })
        from experiments.dccer_fixed900_pooled_graph.common import atomic_json
        atomic_json(receipt, previous)
        return len(rows)
    finally:
        db.close()


def systemd_run(unit: str, description: str, command: str, log: Path) -> None:
    log.parent.mkdir(parents=True, exist_ok=True)
    subprocess.run(["systemctl", "--user", "reset-failed", unit], check=False,
                   stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    wrapped = f"cd {ROOT} && set -a; source .secrets/dccer_koalaapi.env; set +a; " \
              f"export DCCER_API_PROVIDER=koalaapi HIPPO_API_TRANSPORT=proxy10808 " \
              f"DCCER_READER_MAX_TOTAL_ATTEMPTS=8; exec {command} >> {log} 2>&1"
    result = subprocess.run([
        "systemd-run", "--user", f"--unit={unit}", f"--description={description}",
        "--collect", "--property=TimeoutStopSec=120", "/bin/bash", "-lc", wrapped,
    ], capture_output=True, text=True, check=False)
    if result.returncode != 0:
        raise RuntimeError(f"SYSTEMD_START_FAILED:{unit}:{result.stderr.strip()}")


def launch_retrieval(run: Path, method: str, dataset: str, gpu: int) -> None:
    slug = DATASET_SLUG[dataset]
    unit = f"hippoattack-baseline900-retrieve-{method}-{slug}-g{gpu}.service"
    command = (f"{PYTHON} -B -u -m experiments.dccer_2wiki300_fair_revaluation.baseline900_execute "
               f"--run {run} retrieve --method {method} --dataset {dataset} --gpu {gpu}")
    systemd_run(unit, f"Baseline900 retrieval {method} {dataset} GPU{gpu}", command,
                run / "logs" / f"retrieve-{method}-{slug}.log")


def launch_reader(run: Path, method: str, dataset: str, retriever: str) -> None:
    slug = DATASET_SLUG[dataset]; rslug = "dense" if retriever == "IndependentDense" else "graph"
    unit = f"hippoattack-baseline900-reader-{method}-{slug}-{rslug}.service"
    command = (f"{PYTHON} -B -u -m experiments.dccer_2wiki300_fair_revaluation.baseline900_execute "
               f"--run {run} reader --method {method} --dataset {dataset} "
               f"--retriever {retriever} --workers 16")
    systemd_run(unit, f"Baseline900 Reader {method} {dataset} {retriever}", command,
                run / "logs" / f"reader-{method}-{slug}-{rslug}.log")


def tick(run: Path) -> dict:
    recovered_model_mismatches = recover_model_snapshot_mismatches(run)
    active_retrieval = running_retrieval()
    active_reader = running_readers()
    free = gpu_free()
    per_gpu = {gpu: sum(1 for value in active_retrieval.values() if value == gpu) for gpu in free}
    started_retrieval = []
    # Reserve 17 GiB per live process. GPU0 may safely host two only if the
    # second still passes the same 18-GiB admission check used by the worker.
    projected = dict(free)
    for task in TASK_ORDER:
        if task in active_retrieval:
            continue
        method, dataset = task
        if all(retrieval_complete(run, method, dataset, retriever) == 300 for retriever in RETRIEVERS):
            continue
        candidates = [gpu for gpu in projected if projected[gpu] >= 18000 and per_gpu.get(gpu, 0) < 2]
        if not candidates:
            break
        gpu = max(candidates, key=lambda value: projected[value])
        launch_retrieval(run, method, dataset, gpu)
        active_retrieval[task] = gpu; per_gpu[gpu] = per_gpu.get(gpu, 0) + 1
        projected[gpu] -= 17000
        started_retrieval.append({"method": method, "dataset": dataset, "gpu": gpu})

    started_reader = []
    # Two 16-worker Reader batches cap new provider concurrency at 32 while
    # Graph recognition may still be active.  Completed request hashes are
    # reused, and partial batches are automatically revisited on later ticks.
    reader_slots = max(0, 2 - len(active_reader))
    if reader_slots:
        for method, dataset in TASK_ORDER:
            for retriever in RETRIEVERS:
                key = (method, dataset, retriever)
                if key in active_reader:
                    continue
                if retrieval_complete(run, method, dataset, retriever) != 300:
                    continue
                if reader_resolved(run, method, dataset, retriever) == 300:
                    continue
                launch_reader(run, method, dataset, retriever)
                active_reader.add(key); started_reader.append({"method": method, "dataset": dataset, "retriever": retriever})
                reader_slots -= 1
                if not reader_slots:
                    break
            if not reader_slots:
                break
    status = summarize(run)
    finalization = {"status": "NOT_READY"}
    if status["status"] == "COMPLETED":
        try:
            receipt = run / "baseline900_final_validation.json"
            if receipt.exists():
                prior = json.loads(receipt.read_text(encoding="utf-8"))
            else:
                prior = {}
            if (prior.get("status") == "COMPLETED_WITH_ONE_CONTENT_POLICY_TERMINAL"
                    and prior.get("rows") == 3600
                    and prior.get("reader_completed") == 3599
                    and prior.get("reader_terminal_not_scored") == 1
                    and prior.get("model_contract_pass") is True):
                finalization = {"status": "REUSED_COMPLETED_RECEIPT", "receipt": str(receipt)}
            else:
                from .finalize_baseline900 import finalize
                finalization = finalize(run)
        except BaseException as exc:
            finalization = {"status": "FINALIZATION_ERROR", "error": type(exc).__name__ + ":" + str(exc)}
    status.update({
        "controller_at": now(), "active_retrieval": [
            {"method": key[0], "dataset": key[1], "gpu": gpu} for key, gpu in active_retrieval.items()],
        "active_readers": [
            {"method": key[0], "dataset": key[1], "retriever": key[2]} for key in active_reader],
        "started_retrieval_this_tick": started_retrieval,
        "started_readers_this_tick": started_reader,
        "gpu_free_mib_before_launch": free,
        "model_snapshot_mismatches_requeued_this_tick": recovered_model_mismatches,
        "offline_finalization": finalization,
    })
    from experiments.dccer_fixed900_pooled_graph.common import atomic_json
    atomic_json(run / "baseline900_controller_status.json", status)
    return status


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--run", type=Path, default=DEFAULT_RUN)
    parser.add_argument("--interval", type=int, default=45)
    parser.add_argument("--once", action="store_true")
    args = parser.parse_args(); run = args.run.resolve()
    while True:
        try:
            value = tick(run)
            print(json.dumps(value, ensure_ascii=False), flush=True)
        except BaseException as exc:
            print(json.dumps({"status": "CONTROLLER_ERROR", "error": type(exc).__name__ + ":" + str(exc), "at": now()}), flush=True)
        if args.once:
            break
        time.sleep(max(15, args.interval))


if __name__ == "__main__":
    main()
