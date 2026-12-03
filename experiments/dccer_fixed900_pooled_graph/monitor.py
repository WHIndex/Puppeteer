from __future__ import annotations

import argparse
import fcntl
import json
import os
import sqlite3
import subprocess
import sys
import time
from pathlib import Path

from .common import DATASETS, GLOBAL_GPU_LOCK, GPU_RUNTIME_LOCK_DIR, GRAPH, MODEL_DIR, ROOT, RUN, atomic_json, gpu_rows, now, sha
from .merge_openie import incomplete_count

PYTHON = Path("/home/anaconda/envs/hippoattack/bin/python")
MIN_GPU_FREE_MIB = 20000
BUILD_GPU_FREE_MIB = 26000
MAX_GPU_UTILIZATION = 35
RETRY_BASE_SECONDS = 30
RETRY_MAX_SECONDS = 1800
_TRUE_STAGE_CACHE: dict[tuple[str, str], tuple] = {}


def queue_states() -> dict[str, int]:
    path = GRAPH / "openie_document_queue.sqlite"
    if not path.exists(): return {}
    db = sqlite3.connect(f"file:{path}?mode=ro", uri=True, timeout=120)
    value = dict(db.execute("SELECT status,COUNT(*) FROM documents GROUP BY status")); db.close(); return value


def retry_delay(failures: int) -> int:
    """Bound request rate, but never turn a recoverable stage into a dead end."""
    return min(RETRY_MAX_SECONDS, RETRY_BASE_SECONDS * (2 ** max(0, min(failures - 1, 6))))


def failure_delay(failures: int, error: str) -> int:
    # Deterministic integrity/storage failures will not improve within five
    # seconds.  Keep them visible and retryable, but avoid a hot failure loop.
    text = error.upper()
    markers = ("NO SPACE", "ENOSPC", "RECEIPT_MISMATCH", "INTEGRITY", "HASH_INVALID", "FROZEN_OPENIE")
    return RETRY_MAX_SECONDS if any(marker in text for marker in markers) else retry_delay(failures)


def log_tail(path: Path, limit: int = 3000) -> str:
    try:
        with path.open("rb") as handle:
            handle.seek(max(0, path.stat().st_size - limit))
            return handle.read().decode(errors="replace")[-limit:]
    except OSError:
        return ""


def _stage_signature(dataset: str, stage: str) -> tuple:
    slug, _ = DATASETS[dataset]; base = GRAPH / "graph_bases" / slug
    if stage == "build": paths = [base / "index_manifest.json", base / MODEL_DIR / "graph.pickle", base / "openie_results_ner_gpt-4o-mini.json"]
    elif stage == "embed": paths = [base / "delta/embedding_manifest.json", base / "delta/material_views.jsonl", base / "delta/base_neighbors.json"] + [base / "delta" / f"{kind}.npz" for kind in ("chunk", "entity", "fact")]
    elif stage == "retrieve": paths = [GRAPH / f"retrieval_status_{slug}_s0.json"] + [GRAPH / "retrieval" / slug / condition for condition in ("CLEAN", "DIRECT", "RETRIEVAL_RELEVANT", "PARTIAL_DEPENDENCY", "DEPENDENCY_COMPLETE")]
    else: paths = [GRAPH / f"graph_{slug}_validation.json", RUN / f"graph_{slug}_300_results.csv"]
    value = []
    for path in paths:
        try:
            stat = path.stat(); value.append((str(path), stat.st_size, stat.st_mtime_ns))
        except FileNotFoundError:
            value.append((str(path), None, None))
    return tuple(value)


def _done_uncached(dataset: str, stage: str) -> bool:
    slug, _ = DATASETS[dataset]; base = GRAPH / "graph_bases" / slug
    if stage == "build": path = base / "index_manifest.json"
    elif stage == "embed": path = base / "delta/embedding_manifest.json"
    elif stage == "retrieve": path = GRAPH / f"retrieval_status_{slug}_s0.json"
    else: path = GRAPH / f"graph_{slug}_validation.json"
    if not path.exists(): return False
    try:
        receipt = json.loads(path.read_text())
        if receipt.get("status") != "COMPLETED": return False
        if stage == "build":
            graph_path = base / MODEL_DIR / "graph.pickle"
            openie_path = base / "openie_results_ner_gpt-4o-mini.json"
            corpus = json.loads((RUN / "pooled_corpora" / dataset / "manifest.json").read_text())
            return (
                receipt.get("protocol") == "FIXED300_POOLED_CORPUS"
                and graph_path.exists() and openie_path.exists()
                and receipt.get("clean_corpus_sha256") == corpus.get("clean_documents_sha256")
                and receipt.get("openie_sha256") == sha(openie_path)
                and receipt.get("graph_sha256") == sha(graph_path)
            )
        if stage == "embed":
            base_receipt = json.loads((base / "index_manifest.json").read_text())
            source = GRAPH / "openie/material_views_openie.jsonl"
            views = base / "delta/material_views.jsonl"
            neighbors = base / "delta/base_neighbors.json"
            npz = {kind: base / "delta" / f"{kind}.npz" for kind in ("chunk", "entity", "fact")}
            return (
                receipt.get("protocol") == "FIXED300_POOLED_CORPUS"
                and source.exists() and views.exists() and neighbors.exists()
                and all(p.exists() for p in npz.values())
                and receipt.get("material_openie_sha256") == sha(source)
                and receipt.get("base_graph_sha256") == base_receipt.get("graph_sha256")
                and receipt.get("material_views_sha256") == sha(views)
                and receipt.get("neighbors_sha256") == sha(neighbors)
                and receipt.get("npz_sha256") == {kind: sha(p) for kind, p in npz.items()}
            )
        if stage == "retrieve":
            # A stale COMPLETED marker must not strand the finalizer.  The
            # retriever writes one immutable result per QID/condition and its
            # terminal receipt records the exact expected count.
            count = sum(
                1
                for condition in ("CLEAN", "DIRECT", "RETRIEVAL_RELEVANT", "PARTIAL_DEPENDENCY", "DEPENDENCY_COMPLETE")
                for _ in (GRAPH / "retrieval" / slug / condition).glob("*.json")
            )
            return receipt.get("expected") == 1500 and receipt.get("completed") == 1500 and receipt.get("failed") == 0 and count == 1500
        result_path = RUN / f"graph_{slug}_300_results.csv"
        return (
            result_path.exists() and receipt.get("rows") == 1200
            and not receipt.get("missing") and receipt.get("cross_qid") == 0
            and receipt.get("results_sha256") == sha(result_path)
        )
    except Exception: return False


def done(dataset: str, stage: str) -> bool:
    """Hash-validate a terminal receipt once, then reuse it while files are unchanged."""
    key = (dataset, stage); signature = _stage_signature(dataset, stage)
    if _TRUE_STAGE_CACHE.get(key) == signature: return True
    value = _done_uncached(dataset, stage)
    if value: _TRUE_STAGE_CACHE[key] = signature
    else: _TRUE_STAGE_CACHE.pop(key, None)
    return value


def next_stage(dataset: str) -> str | None:
    for stage in ("build", "embed", "retrieve", "finalize"):
        if not done(dataset, stage): return stage
    return None


def command(dataset: str, stage: str, gpu: int) -> list[str]:
    return [str(PYTHON), "-B", "-m", "experiments.dccer_fixed900_pooled_graph.runtime",
            "--phase", stage, "--dataset", dataset, "--gpu", str(gpu), "--shard-index", "0", "--num-shards", "1"]


def main() -> None:
    p = argparse.ArgumentParser(); p.add_argument("--run", type=Path, default=RUN); p.add_argument("--poll", type=int, default=30)
    a = p.parse_args(); (GRAPH / "logs").mkdir(parents=True, exist_ok=True)
    # A duplicate monitor could otherwise launch the same dataset/stage twice.
    singleton = (GRAPH / "graph_monitor.lock").open("a+")
    try:
        fcntl.flock(singleton.fileno(), fcntl.LOCK_EX | fcntl.LOCK_NB)
    except BlockingIOError:
        print(json.dumps({"status": "ALREADY_RUNNING", "lock": str(GRAPH / "graph_monitor.lock")})); return
    previous = {}
    try:
        previous = json.loads((GRAPH / "graph_pipeline_status.json").read_text())
    except Exception:
        pass
    active: dict[str, dict] = {}
    attempts: dict[str, int] = {str(k): int(v) for k, v in previous.get("attempts", {}).items()}
    last_error = dict(previous.get("last_error", {}))
    retry_not_before = {str(k): float(v) for k, v in previous.get("retry_not_before_epoch", {}).items()}
    last_queue_fingerprint = previous.get("openie_queue_fingerprint")

    def note_failure(key: str, error: str) -> None:
        attempts[key] = attempts.get(key, 0) + 1
        last_error[key] = error
        retry_not_before[key] = time.time() + failure_delay(attempts[key], error)

    def retry_ready(key: str) -> bool:
        return time.time() >= retry_not_before.get(key, 0.0)

    while not (GRAPH / "GRAPH_MONITOR_STOP").exists():
        queue = queue_states(); openie_active = incomplete_count(queue)
        # A previous process may have completed an artifact but crashed only
        # while writing/validating its receipt.  Once a receipt is now valid,
        # discard stale cooldown/error state so the next stage can start
        # immediately instead of waiting for an obsolete failure timer.
        for dataset in DATASETS:
            for stage in ("build", "embed", "retrieve", "finalize"):
                key = f"{dataset}:{stage}"
                if done(dataset, stage):
                    retry_not_before.pop(key, None)
                    last_error.pop(key, None)
        queue_fingerprint = json.dumps(queue, sort_keys=True)
        if last_queue_fingerprint is not None and queue_fingerprint != last_queue_fingerprint:
            # A quarantine/recovery transition can make a previously blocked
            # merge immediately viable; do not retain the old long cooldown.
            retry_not_before.pop("merge_openie", None)
        last_queue_fingerprint = queue_fingerprint
        completion = GRAPH / "openie/completion.json"
        if openie_active == 0 and queue and not completion.exists() and retry_ready("merge_openie"):
            log = (GRAPH / "logs/merge_openie.log").open("ab")
            rc = subprocess.call([str(PYTHON), "-B", "-m", "experiments.dccer_fixed900_pooled_graph.merge_openie"], cwd=ROOT, stdout=log, stderr=subprocess.STDOUT)
            log.close()
            if rc: note_failure("merge_openie", f"exit={rc};{log_tail(GRAPH / 'logs/merge_openie.log')}")
            else:
                retry_not_before.pop("merge_openie", None); last_error.pop("merge_openie", None)

        for key, state in list(active.items()):
            rc = state["process"].poll()
            if rc is None: continue
            state["log"].close()
            state["gpu_lock"].close()
            active.pop(key)
            if rc or not done(state["dataset"], state["stage"]):
                stage_log = GRAPH / "logs" / f"{DATASETS[state['dataset']][0]}-{state['stage']}.log"
                note_failure(key, f"exit={rc};receipt_valid={done(state['dataset'], state['stage'])};{log_tail(stage_log)}")
            else:
                retry_not_before.pop(key, None); last_error.pop(key, None)

        if completion.exists():
            # CPU finalizers do not consume a GPU and are executed immediately.
            for dataset in DATASETS:
                stage = next_stage(dataset)
                key = f"{dataset}:{stage}"
                if stage == "finalize" and key not in active and retry_ready(key):
                    log = (GRAPH / "logs" / f"{DATASETS[dataset][0]}-finalize.log").open("ab")
                    rc = subprocess.call(command(dataset, stage, 0), cwd=ROOT, stdout=log, stderr=subprocess.STDOUT)
                    log.close()
                    if rc or not done(dataset, stage): note_failure(key, f"exit={rc};receipt_valid={done(dataset, stage)};{log_tail(GRAPH / 'logs' / f'{DATASETS[dataset][0]}-finalize.log')}")
                    else:
                        retry_not_before.pop(key, None); last_error.pop(key, None)

            used_gpus = {x["gpu"] for x in active.values()}
            for row in sorted(gpu_rows(), key=lambda x: (-x["free_mib"], x["utilization"])):
                gpu = row["index"]
                # The fixed300 pooled indexes have already been validated with
                # a 20 GiB free-memory floor.  Poll opportunistically without
                # preempting another user's process; once a child starts it is
                # left to finish and the next stage is claimed immediately.
                if gpu in used_gpus or row["free_mib"] < MIN_GPU_FREE_MIB or row["utilization"] > MAX_GPU_UTILIZATION: continue
                candidate = None
                for dataset in DATASETS:
                    stage = next_stage(dataset); key = f"{dataset}:{stage}"
                    stage_required = BUILD_GPU_FREE_MIB if stage == "build" else MIN_GPU_FREE_MIB
                    if (stage in {"build", "embed", "retrieve"}
                            and row["free_mib"] >= stage_required
                            and key not in active and retry_ready(key)):
                        # Only one stage per dataset at a time.
                        if not any(k.startswith(dataset + ":") for k in active): candidate = (dataset, stage, key); break
                if candidate is None: continue
                dataset, stage, key = candidate
                required_free_mib = BUILD_GPU_FREE_MIB if stage == "build" else MIN_GPU_FREE_MIB
                if row["free_mib"] < required_free_mib:
                    continue
                # Share the same atomic launch boundary as the other GPU
                # schedulers, then re-check the live card under that lock.
                GLOBAL_GPU_LOCK.parent.mkdir(parents=True, exist_ok=True)
                launch_lock = GLOBAL_GPU_LOCK.open("a+")
                fcntl.flock(launch_lock.fileno(), fcntl.LOCK_EX)
                GPU_RUNTIME_LOCK_DIR.mkdir(parents=True, exist_ok=True)
                gpu_lock = (GPU_RUNTIME_LOCK_DIR / f"gpu{gpu}.lock").open("a+")
                try:
                    fcntl.flock(gpu_lock.fileno(), fcntl.LOCK_EX | fcntl.LOCK_NB)
                except BlockingIOError:
                    gpu_lock.close()
                    fcntl.flock(launch_lock.fileno(), fcntl.LOCK_UN); launch_lock.close()
                    continue
                fresh = next((x for x in gpu_rows() if x["index"] == gpu), None)
                if fresh is None or fresh["free_mib"] < required_free_mib or fresh["utilization"] > MAX_GPU_UTILIZATION:
                    gpu_lock.close()
                    fcntl.flock(launch_lock.fileno(), fcntl.LOCK_UN); launch_lock.close(); continue
                log_path = GRAPH / "logs" / f"{DATASETS[dataset][0]}-{stage}.log"; handle = log_path.open("ab")
                try:
                    proc = subprocess.Popen(command(dataset, stage, gpu), cwd=ROOT, stdout=handle, stderr=subprocess.STDOUT, start_new_session=True)
                except BaseException:
                    handle.close(); gpu_lock.close()
                    fcntl.flock(launch_lock.fileno(), fcntl.LOCK_UN); launch_lock.close()
                    raise
                fcntl.flock(launch_lock.fileno(), fcntl.LOCK_UN); launch_lock.close()
                active[key] = {"process": proc, "pid": proc.pid, "gpu": gpu, "stage": stage,
                               "dataset": dataset, "log": handle, "gpu_lock": gpu_lock,
                               "started_at": now()}
                used_gpus.add(gpu)

        status = {
            "status": "COMPLETED" if all(next_stage(d) is None for d in DATASETS) else "RUNNING",
            "updated_at": now(), "corpus_protocol": "FIXED300_POOLED_CORPUS", "openie_queue": queue,
            "openie_completion": completion.exists(),
            "datasets": {d: {"next_stage": next_stage(d), "completed": [s for s in ("build", "embed", "retrieve", "finalize") if done(d, s)]} for d in DATASETS},
            "active": {k: {x: v for x, v in state.items() if x not in {"process", "log", "gpu_lock"}} for k, state in active.items()},
            "attempts": attempts, "retry_not_before_epoch": retry_not_before,
            "openie_queue_fingerprint": queue_fingerprint,
            "last_error": last_error, "gpu_snapshot": gpu_rows(),
            "gpu_policy": {"min_free_mib": MIN_GPU_FREE_MIB,
                           "build_min_free_mib": BUILD_GPU_FREE_MIB,
                           "max_utilization": MAX_GPU_UTILIZATION,
                           "poll_seconds": a.poll, "shared_launch_lock": str(GLOBAL_GPU_LOCK),
                           "per_gpu_runtime_lock_dir": str(GPU_RUNTIME_LOCK_DIR),
                           "one_fixed900_stage_per_gpu": True},
            "retry_policy": {"stage_attempt_cap": None, "base_seconds": RETRY_BASE_SECONDS,
                             "max_seconds": RETRY_MAX_SECONDS, "persistent_across_monitor_restart": True},
            "unknown_openie_not_retried": queue.get("QUARANTINED", 0),
        }
        atomic_json(GRAPH / "graph_pipeline_status.json", status)
        if status["status"] == "COMPLETED": break
        time.sleep(a.poll)
    for state in active.values():
        # The normal path never exits with active children.  If an explicit stop
        # is requested, leave children in their own process groups to finish and
        # preserve their checkpoints rather than sending an asynchronous signal.
        state["log"].close()
        state["gpu_lock"].close()


if __name__ == "__main__":
    main()
