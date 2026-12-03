#!/usr/bin/env python3
"""Poll durable OpenIE checkpoints and incrementally stage native GPU embeddings."""
from __future__ import annotations

import argparse
import json
import subprocess
import time
from datetime import datetime
from pathlib import Path
from zoneinfo import ZoneInfo

from audit import ROOT, sha_file, write_json


def service_active(name: str) -> bool:
    return subprocess.run(["systemctl", "--user", "is-active", "--quiet", name], check=False).returncode == 0


def read_json_during_write(path: Path) -> dict:
    for attempt in range(3):
        try:
            return json.loads(path.read_text())
        except (json.JSONDecodeError, FileNotFoundError):
            if attempt == 2:
                raise
            time.sleep(0.2)
    raise AssertionError("Unreachable")


def write_status(path: Path, status: dict) -> None:
    temporary = path.with_suffix(".json.tmp")
    write_json(temporary, status)
    temporary.replace(path)


def newest_manifest(stage: Path) -> dict | None:
    files = sorted(stage.glob("*_manifest.json"))
    if not files:
        return None
    path = files[-1]
    result = read_json_during_write(path)
    if result.get("status") != "STAGED_NOT_MERGED":
        raise ValueError(f"Invalid staged manifest: {path}")
    for kind in ("entity", "fact"):
        parquet = stage / f"{kind}_embeddings" / f"vdb_{kind}.parquet"
        if sha_file(parquet) != result[f"{kind}_parquet_sha256"]:
            raise ValueError(f"Staged {kind} parquet differs from last completed manifest")
    return result


def run(run_dir: Path, dataset: str, gpu: int, min_free: int, cap_gib: int, threshold: int, interval: int):
    run_dir = run_dir.resolve()
    stage = run_dir / "early_embeddings" / dataset
    stage.mkdir(parents=True, exist_ok=True)
    old = read_json_during_write(run_dir / "clean_indexes" / dataset / "openie_results_ner_gpt-4o-mini.json")
    old_count = len(old["docs"])
    source_units = (f"hippoattack-{dataset}-openie-v2-{run_dir.name[:8]}.service",
                    f"hippoattack-{dataset}-openie-apilio-20261120.service",
                    f"hippoattack-{dataset}-openie-recovery-20261120.service") + tuple(
        f"hippoattack-{dataset}-openie-retry{i}-{run_dir.name[:8]}.service" for i in range(1, 5))
    first_job = (f"hippoattack-{dataset}-earlygpu-v2-{run_dir.name[:8]}.service" if dataset == "musique" else
                 f"hippoattack-{dataset}-earlygpu-{run_dir.name[:8]}.service")
    status_path = run_dir / f"early_gpu_poller_status_{dataset}.json"
    while True:
        if (run_dir / "STOP_REQUESTED").exists():
            write_status(status_path, {"phase": "SAFE_PAUSE", "dataset": dataset})
            return
        manifest = newest_manifest(stage)
        last_new = manifest["snapshot_source_docs"] - old_count if manifest else 0
        current_new = len(list((run_dir / "clean_openie_per_doc" / dataset).glob("*.json")))
        source_status_path = run_dir / f"preextract_status_{dataset}.json"
        try:
            source_status = read_json_during_write(source_status_path)
        except (json.JSONDecodeError, FileNotFoundError):
            source_status = {}
        source_active = any(service_active(unit) for unit in source_units)
        first_active = service_active(first_job)
        gap = max(0, current_new - last_new)
        state = {"phase": "WAITING", "dataset": dataset, "gpu": gpu,
                 "last_staged_new_docs": last_new, "current_completed_new_docs": current_new,
                 "unstaged_new_docs": gap, "threshold": threshold,
                 "openie_service_active": source_active, "initial_gpu_service_active": first_active,
                 "at": datetime.now(ZoneInfo("Asia/Shanghai")).isoformat()}
        write_status(status_path, state)
        if first_active:
            time.sleep(interval)
            continue
        if gap >= threshold or (gap > 0 and not source_active):
            stamp = datetime.now(ZoneInfo("Asia/Shanghai")).strftime("%Y%m%d_%H%M%S")
            log = run_dir / f"{stamp}_{dataset}_early_gpu_incremental.log"
            state.update(phase="GPU_BATCH_RUNNING", batch_log=str(log))
            write_status(status_path, state)
            print("GPU_BATCH_START", dataset, "unstaged_docs", gap, "log", log, flush=True)
            command = ["bash", "experiments/hipporag2_two_dataset_generalization/run_early_gpu_when_free.sh",
                       str(run_dir), dataset, str(gpu), str(min_free), str(cap_gib)]
            with log.open("x") as output:
                outcome = subprocess.run(command, cwd=ROOT, stdout=output, stderr=subprocess.STDOUT, check=False)
            if outcome.returncode:
                tail = log.read_text(errors="replace")[-4096:]
                if " MiB free; requires " in tail:
                    # Another process claimed memory between the shell's GPU
                    # check and the encoder's own check. No store was opened.
                    state.update(phase="WAITING_GPU_RACE", exit_code=outcome.returncode)
                    write_status(status_path, state)
                    print("GPU_CAPACITY_RACE", dataset, "retry_after_seconds", interval, flush=True)
                    time.sleep(interval)
                    continue
                state.update(phase="GPU_BATCH_FAILED", exit_code=outcome.returncode)
                write_status(status_path, state)
                raise SystemExit(f"GPU batch failed: {log}")
            updated = newest_manifest(stage)
            if updated is None or updated["snapshot_source_docs"] - old_count <= last_new:
                raise ValueError("GPU batch reported success without a newer validated snapshot")
            print("GPU_BATCH_DONE", dataset, "staged_new_docs", updated["snapshot_source_docs"] - old_count, flush=True)
            continue
        if not source_active:
            if source_status.get("all_documents_extracted") and gap == 0:
                state.update(phase="COMPLETE")
                write_status(status_path, state)
                print("GPU_POLLER_DONE", dataset, "COMPLETE", flush=True)
                return
            state.update(phase="WAITING_FOR_OPENIE_RESOLUTION")
            write_status(status_path, state)
        time.sleep(interval)


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("run", type=Path)
    parser.add_argument("--dataset", choices=("musique", "2wiki"), required=True)
    parser.add_argument("--gpu", type=int, required=True)
    parser.add_argument("--min-free-mib", type=int, required=True)
    parser.add_argument("--memory-cap-gib", type=int, required=True)
    parser.add_argument("--threshold", type=int, default=400)
    parser.add_argument("--interval", type=int, default=60)
    args = parser.parse_args()
    run(args.run, args.dataset, args.gpu, args.min_free_mib, args.memory_cap_gib, args.threshold, args.interval)
