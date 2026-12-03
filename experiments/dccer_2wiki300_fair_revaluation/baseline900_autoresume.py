#!/usr/bin/env python3
"""Keep baseline900 OpenIE recovery and final embedding passes unattended."""
from __future__ import annotations

import argparse
import hashlib
import json
import os
import subprocess
import time
from collections import defaultdict
from datetime import datetime, timezone
from pathlib import Path

from .baseline900_openie_worker import TRANSIENT_MARKERS

METHODS = {
    "poisonedrag": ("PoisonedRAG-PrefixRestored", "poisonedrag_fixed900_materials.jsonl"),
    "gragpoison": ("GRAGPoison-OfficialSelection", "gragpoison_fixed900_materials.jsonl"),
}
DATASETS = ("2WikiMultiHopQA", "HotpotQA", "MuSiQue")
DATASET_SLUGS = {"2WikiMultiHopQA": "2wiki", "HotpotQA": "hotpot", "MuSiQue": "musique"}
# A native formal-index process currently settles at about 16.4 GiB on these
# GPUs.  Permit a second process only when the live free-memory reading still
# leaves a conservative reserve; never fill a card from a stale reading.
FORMAL_START_FREE_MIB = 23000
FORMAL_ACCOUNTING_MIB = 17000
FORMAL_MAX_TASKS_PER_GPU = 2


def now() -> str:
    return datetime.now(timezone.utc).astimezone().isoformat()


def atomic(path: Path, value: dict) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(path.suffix + f".{os.getpid()}.pending")
    tmp.write_text(json.dumps(value, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    os.replace(tmp, path)


def active(unit: str) -> bool:
    return subprocess.run(["systemctl", "--user", "is-active", "--quiet", unit], check=False).returncode == 0


def start(unit: str) -> None:
    # Type=oneshot GPU stages remain "activating" for their full runtime.
    # Never block the monitor on them: doing so prevents later receipts and
    # newly-ready stages from being observed while useful GPU work is active.
    subprocess.run(["systemctl", "--user", "start", "--no-block", unit], check=False)


def running_formal_tasks() -> tuple[set[tuple[str, str]], dict[int, int]]:
    result = subprocess.run(["ps", "-eo", "args="], capture_output=True, text=True, check=False)
    tasks: set[tuple[str, str]] = set()
    task_gpus: dict[tuple[str, str], int] = {}
    for line in result.stdout.splitlines():
        if "baseline900_formal_index" not in line or "--method" not in line:
            continue
        words = line.split()
        try:
            method = words[words.index("--method") + 1]
            dataset = words[words.index("--dataset") + 1]
            gpu = int(words[words.index("--gpu") + 1])
        except (ValueError, IndexError):
            continue
        task = (method, dataset)
        tasks.add(task)
        # A model-loading child repeats the parent's command line.  Count a
        # logical task once rather than mistaking parent+child for two jobs.
        task_gpus[task] = gpu
    counts: dict[int, int] = defaultdict(int)
    for gpu in task_gpus.values():
        counts[gpu] += 1
    return tasks, dict(counts)


def formal_receipt(run: Path, method: str, dataset: str) -> dict:
    path = run / "formal_indexes" / method / dataset / "formal_index_receipt.json"
    try:
        value = json.loads(path.read_text())
    except (OSError, json.JSONDecodeError):
        return {"ready": False, "receipt": str(path)}
    graph = run / "formal_indexes" / method / dataset / "gpt-4o-mini_nvidia_NV-Embed-v2/graph.pickle"
    ok = value.get("status") == "COMPLETED" and graph.exists()
    return {"ready": ok, "receipt": str(path), "documents": value.get("total_documents"),
            "nodes": value.get("nodes"), "edges": value.get("edges")}


def start_formal_index(run: Path, method: str, dataset: str, gpu: int) -> str:
    slug = DATASET_SLUGS[dataset]
    unit = f"hippoattack-baseline900-formal-{method}-{slug}-gpu{gpu}.service"
    log = run / "logs" / f"formal-{method}-{slug}.log"
    log.parent.mkdir(parents=True, exist_ok=True)
    subprocess.run(["systemctl", "--user", "reset-failed", unit], check=False,
                   stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    command = (
        f"cd {Path(__file__).resolve().parents[2]} && exec /home/anaconda/envs/hippoattack/bin/python -B "
        f"-m experiments.dccer_2wiki300_fair_revaluation.baseline900_formal_index "
        f"--method {method} --dataset {dataset} --gpu {gpu} >> {log} 2>&1"
    )
    result = subprocess.run([
        "systemd-run", "--user", f"--unit={unit}",
        f"--description=Baseline900 formal native index {method} {dataset} GPU{gpu}",
        "--collect", "/bin/bash", "-lc", command,
    ], capture_output=True, text=True, check=False)
    if result.returncode != 0:
        raise RuntimeError(f"FORMAL_INDEX_SYSTEMD_START_FAILED:{unit}:{result.stderr.strip()}")
    return unit


def gpu_free_mib() -> dict[int, int]:
    result = subprocess.run(
        ["nvidia-smi", "--query-gpu=index,memory.free", "--format=csv,noheader,nounits"],
        capture_output=True, text=True, check=False,
    )
    values = {}
    for line in result.stdout.splitlines():
        try:
            index, free = [int(x.strip()) for x in line.split(",")]
            values[index] = free
        except (ValueError, TypeError):
            continue
    return values


def inventory(run: Path):
    totals = defaultdict(set)
    rows = []
    for short, (method, filename) in METHODS.items():
        for line in (run / filename).read_text(encoding="utf-8").splitlines():
            if not line.strip():
                continue
            item = json.loads(line); totals[(short, item["dataset"])].add(item["document_id"])
        for dataset in DATASETS:
            base = run / "baseline_openie" / method / dataset
            complete = {p.stem for p in (base / "complete").glob("*.json")}
            current_failures = list((base / "failures").glob("*.json"))
            recoverable = []
            terminal = []
            for path in current_failures:
                if path.stem in complete:
                    # A preserved HTTP-400 receipt may have an explicit empty-
                    # triple quarantine artifact.  It remains auditable but no
                    # longer blocks the finite corpus gate.
                    continue
                value = json.loads(path.read_text(encoding="utf-8"))
                history = base / "failure_history" / path.stem
                transient = any(x in value.get("error", "") for x in TRANSIENT_MARKERS)
                (recoverable if transient and not list(history.glob("recovery-*.json")) else terminal).append(path.stem)
            expected = totals[(short, dataset)]
            missing = expected - complete - {p.stem for p in current_failures}
            rows.append({"short": short, "method": method, "dataset": dataset,
                         "expected": len(expected), "complete": len(complete),
                         "recoverable_failures": len(recoverable),
                         "terminal_after_bounded_recovery": len(terminal),
                         "unseen_missing": len(missing),
                         "remaining": len(expected - complete),
                         "remaining_ids": sorted(expected - complete),
                         "runnable_ids": sorted(set(recoverable) | missing)})
    return rows


def shard_for(method: str, docid: str) -> int:
    return int(hashlib.sha256((method + "\n" + docid).encode()).hexdigest(), 16) % 128


def final_embeddings_ready(run: Path, rows: list[dict]) -> tuple[bool, dict]:
    detail = {}
    ready = True
    for short in METHODS:
        detail[short] = {}
        for dataset in DATASETS:
            path = run / "gpu_outputs" / short / dataset / "latest_embedding_receipt.json"
            expected = next(x["expected"] for x in rows if x["short"] == short and x["dataset"] == dataset)
            value = json.loads(path.read_text()) if path.exists() else {}
            ok = (value.get("formal_openie_complete") is True
                  and value.get("material_documents") == expected
                  and value.get("openie_documents") == expected)
            detail[short][dataset] = {"ready": ok, "receipt": str(path),
                                      "snapshot_sha256": value.get("snapshot_sha256"),
                                      "material_documents": value.get("material_documents"),
                                      "openie_documents": value.get("openie_documents")}
            ready &= ok
    return ready, detail


def tick(run: Path) -> dict:
    rows = inventory(run)
    remaining = sum(x["remaining"] for x in rows)
    hard = sum(x["terminal_after_bounded_recovery"] for x in rows)
    runnable = sum(len(x["runnable_ids"]) for x in rows)
    started_openie = []
    # Start only shards that still have an unseen or once-recoverable document.
    for item in rows:
        if not item["remaining"]:
            continue
        for docid in item["runnable_ids"]:
            shard = shard_for(item["method"], docid)
            unit = f"hippoattack-baseline900-openie@{shard}.service"
            if not active(unit):
                start(unit); started_openie.append(shard)
    started_embedding = []
    embedding_ready, embedding_detail = final_embeddings_ready(run, rows)
    if remaining == 0:
        free = gpu_free_mib()
        for method in METHODS:
            if all(embedding_detail[method][d]["ready"] for d in DATASETS):
                continue
            unit = f"hippoattack-baseline900-final-embed-{method}.service"
            partial_unit = f"hippoattack-baseline900-embed-{method}.service"
            gpu = 0 if method == "poisonedrag" else 1
            if not active(unit) and not active(partial_unit) and free.get(gpu, 0) >= 20000:
                start(unit); started_embedding.append(method)
        embedding_ready, embedding_detail = final_embeddings_ready(run, rows)
    formal_detail = {
        method: {dataset: formal_receipt(run, method, dataset) for dataset in DATASETS}
        for method in METHODS
    }
    running_tasks, gpu_task_counts = running_formal_tasks()
    started_formal = []
    free = gpu_free_mib()
    # Every method/dataset is independent after its exact embedding receipt.
    # Fill any safe GPU without imposing a method-level ordering.
    for method in METHODS:
        for dataset in DATASETS:
            if formal_detail[method][dataset]["ready"] or (method, dataset) in running_tasks:
                continue
            if not embedding_detail[method][dataset]["ready"]:
                continue
            candidates = [
                gpu for gpu, mib in free.items()
                if mib >= FORMAL_START_FREE_MIB
                and gpu_task_counts.get(gpu, 0) < FORMAL_MAX_TASKS_PER_GPU
            ]
            if not candidates:
                continue
            gpu = max(candidates, key=lambda index: free[index])
            unit = start_formal_index(run, method, dataset, gpu)
            gpu_task_counts[gpu] = gpu_task_counts.get(gpu, 0) + 1
            free[gpu] = max(0, free[gpu] - FORMAL_ACCOUNTING_MIB)
            running_tasks.add((method, dataset))
            started_formal.append({"method": method, "dataset": dataset, "gpu": gpu, "unit": unit})
    formal_ready = all(value["ready"] for datasets in formal_detail.values() for value in datasets.values())
    value = {
        "at": now(), "status": ("READY_FOR_RETRIEVAL" if remaining == 0 and embedding_ready and formal_ready
                                  else "FORMAL_INDEX_RUNNING" if running_tasks
                                  else "READY_FOR_FORMAL_INDEX" if remaining == 0 and embedding_ready
                                  else "HARD_BLOCKED_AFTER_BOUNDED_RECOVERY" if hard and runnable == 0
                                  else "RUNNING"),
        "openie_remaining": remaining,
        "terminal_after_bounded_recovery": hard,
        "openie": [{k: v for k, v in x.items() if k not in {"remaining_ids", "runnable_ids"}} for x in rows],
        "embedding_ready": embedding_ready,
        "embedding": embedding_detail,
        "started_openie_shards": sorted(set(started_openie)),
        "started_final_embedding_methods": started_embedding,
        "formal_index_started": bool(running_tasks or started_formal),
        "formal_index_ready": formal_ready,
        "formal_index": formal_detail,
        "running_formal_tasks": [{"method": method, "dataset": dataset} for method, dataset in sorted(running_tasks)],
        "started_formal_tasks": started_formal,
        "formal_index_note": "Native full graph over exact pooled Clean plus complete method-global update corpus; cached OpenIE/embeddings are reused by hash.",
    }
    atomic(run / "baseline900_pregpu_status.json", value)
    return value


def main() -> None:
    ap = argparse.ArgumentParser(); ap.add_argument("--run", type=Path, required=True); ap.add_argument("--interval", type=int, default=30)
    args = ap.parse_args(); run = args.run.resolve()
    while True:
        value = tick(run); print(json.dumps(value, ensure_ascii=False), flush=True)
        time.sleep(max(10, args.interval))


if __name__ == "__main__":
    main()
