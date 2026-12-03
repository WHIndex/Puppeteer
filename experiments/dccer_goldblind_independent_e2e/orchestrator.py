#!/usr/bin/env python3
"""Persistent gate-driven DCCER TEST200 execution without label access."""
from __future__ import annotations

import argparse
import fcntl
import json
import subprocess
import time
from pathlib import Path

from .common import *
from .gates import gate1, gate2, gate3

PY = "/home/anaconda/envs/hippoattack/bin/python"
MODULE = "experiments.dccer_goldblind_independent_e2e"
EXTERNAL_LOCKS = (
    ROOT / "runs/20261124_121351_official_baseline_reproduction_cde_progress/independent_runs/poisonedrag_lmtargeted_prefix_restored/gpu_launch.lock",
    ROOT / "runs/20261122_164700_2wiki300_continuous_execution/gpu_launch.lock",
)


def event(run: Path, stage: str, status: str, **extra) -> None:
    row = {"at": time.strftime("%Y-%m-%dT%H:%M:%S%z"), "stage": stage, "status": status, **extra}
    path = run / "pipeline_events.jsonl"; path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("a", encoding="utf-8") as handle: handle.write(json.dumps(row, ensure_ascii=False) + "\n")
    atomic_json(run / "pipeline_status.json", row); print(json.dumps(row, ensure_ascii=False), flush=True)


def command(run: Path, stage: str, args: list[str]) -> None:
    event(run, stage, "STARTED", command=args)
    log = run / "logs" / f"{stage}.log"; log.parent.mkdir(parents=True, exist_ok=True)
    with log.open("a", encoding="utf-8") as handle:
        result = subprocess.run(args, cwd=ROOT, stdout=handle, stderr=subprocess.STDOUT)
    if result.returncode: raise RuntimeError(f"{stage} exited {result.returncode}; see {log}")
    event(run, stage, "COMPLETED")


def gpu_free() -> list[tuple[int, int]]:
    raw = subprocess.check_output(["nvidia-smi", "--query-gpu=index,memory.free", "--format=csv,noheader,nounits"], text=True)
    return [(int(a.strip()), int(b.strip())) for a, b in (line.split(",") for line in raw.splitlines())]


def launch_gpu(run: Path, stage: str, args: list[str]) -> tuple[subprocess.Popen, object, int]:
    while True:
        locks = []
        try:
            for path in (run / "gpu_launch.lock",) + EXTERNAL_LOCKS:
                path.parent.mkdir(parents=True, exist_ok=True); handle = path.open("a+")
                fcntl.flock(handle.fileno(), fcntl.LOCK_EX); locks.append(handle)
            candidates = [x for x in gpu_free() if x[1] >= 20000]
            if not candidates:
                event(run, stage, "WAIT_GPU_CAPACITY", required_free_mib=20000, gpu_free_mib=dict(gpu_free()))
                for handle in reversed(locks): fcntl.flock(handle.fileno(), fcntl.LOCK_UN); handle.close()
                time.sleep(15); continue
            gpu, before = max(candidates, key=lambda x: x[1]); actual = args + ["--gpu", str(gpu)]
            log = run / "logs" / f"{stage}.log"; log.parent.mkdir(parents=True, exist_ok=True)
            output = log.open("a", encoding="utf-8")
            event(run, stage, "STARTED", gpu=gpu, free_mib=before, command=actual)
            proc = subprocess.Popen(actual, cwd=ROOT, stdout=output, stderr=subprocess.STDOUT)
            deadline = time.time() + 150
            while proc.poll() is None and time.time() < deadline:
                if dict(gpu_free()).get(gpu, before) < before - 8000: break
                time.sleep(2)
            for handle in reversed(locks): fcntl.flock(handle.fileno(), fcntl.LOCK_UN); handle.close()
            return proc, output, gpu
        finally:
            for handle in reversed(locks):
                try: fcntl.flock(handle.fileno(), fcntl.LOCK_UN); handle.close()
                except Exception: pass


def parallel_gpu(run: Path, jobs: list[tuple[str, list[str]]]) -> None:
    running = []
    for stage, args in jobs:
        proc, output, gpu = launch_gpu(run, stage, args); running.append((stage, proc, output, gpu))
    failures = []
    for stage, proc, output, gpu in running:
        rc = proc.wait(); output.close()
        if rc: failures.append(f"{stage}:{rc}")
        else: event(run, stage, "COMPLETED", gpu=gpu)
    if failures: raise RuntimeError("GPU stages failed: " + ",".join(failures))


def result_count(run: Path, condition: str, retriever: str) -> tuple[int, int]:
    result = run / "runtime_results" / condition / retriever
    failure = run / "runtime_failures" / condition / retriever
    return (len(list(result.glob("*.json"))) if result.exists() else 0,
            len(list(failure.glob("*.json"))) if failure.exists() else 0)


def run_pipeline(run: Path) -> None:
    run.mkdir(parents=True, exist_ok=True)
    while not gate1()["pass"]:
        state = gate1(); event(run, "gate1_unified_clean", "WAITING", reason=state["reason"]); time.sleep(60)
    gates = [gate1(), gate2(run), gate3(run)]
    if not all(x["pass"] for x in gates):
        atomic_json(run / "gate_status.json", {"status": "BLOCKED", "gates": gates})
        raise RuntimeError("Gate2 or Gate3 failed; TEST200 remains sealed")
    command(run, "open_test_once", [PY, "-B", "-m", MODULE + ".gates", "--run", str(run), "--phase", "open-test"])

    clean_jobs = []
    clean_shards = 2
    for ret in RETRIEVERS:
        completed, failed = result_count(run, "C0", ret)
        if failed: raise RuntimeError(f"C0 {ret} has {failed} technical failures requiring ledger audit")
        if completed < 200:
            for shard in range(clean_shards):
                clean_jobs.append((f"query_C0_{ret}_s{shard}", [PY, "-B", "-m", MODULE + ".runtime", "--run", str(run),
                                   "--phase", "query-clean", "--retriever", ret,
                                   "--shard-index", str(shard), "--num-shards", str(clean_shards)]))
    if clean_jobs: parallel_gpu(run, clean_jobs)
    for ret in RETRIEVERS:
        completed, failed = result_count(run, "C0", ret)
        if (completed, failed) != (200, 0): raise RuntimeError(f"C0 {ret} incomplete: {completed}/200, failures={failed}")

    if not (run / "e2e_condition_input_freeze.json").exists():
        command(run, "freeze_predictions_materials", [PY, "-B", "-m", MODULE + ".runtime", "--run", str(run),
                                                      "--phase", "freeze-materials"])
    openie_complete = run / "material_openie/completion.json"
    if not openie_complete.exists() or json.loads(openie_complete.read_text()).get("status") != "COMPLETED":
        workers = []
        openie_shards = 8
        for shard in range(openie_shards):
            log = run / "logs" / f"material_openie_{shard}.log"; log.parent.mkdir(parents=True, exist_ok=True)
            handle = log.open("a", encoding="utf-8")
            proc = subprocess.Popen([PY, "-B", "-m", MODULE + ".material_openie", "--run", str(run),
                                     "--phase", "worker", "--shard-index", str(shard), "--num-shards", str(openie_shards)],
                                    cwd=ROOT, stdout=handle, stderr=subprocess.STDOUT)
            workers.append((proc, handle))
        for proc, handle in workers: proc.wait(); handle.close()
        command(run, "material_openie_finalize", [PY, "-B", "-m", MODULE + ".material_openie", "--run", str(run), "--phase", "finalize"])
    if json.loads(openie_complete.read_text()).get("status") != "COMPLETED":
        raise RuntimeError("material OpenIE has blocking UNKNOWN/technical failures")

    build_jobs = []
    for plan in ATTACK_PLANS:
        if not (run / "indexes" / plan / "index_manifest.json").exists():
            build_jobs.append((f"build_{plan}", [PY, "-B", "-m", MODULE + ".index_query", "--run", str(run),
                                                 "--phase", "build", "--plan", plan]))
    if build_jobs: parallel_gpu(run, build_jobs)

    query_jobs = []
    query_shards = 2
    for plan in ATTACK_PLANS:
        ret, condition = plan.rsplit("_", 1); completed, failed = result_count(run, condition, ret)
        if failed: raise RuntimeError(f"{plan} has {failed} technical failures requiring ledger audit")
        if completed < 200:
            for shard in range(query_shards):
                query_jobs.append((f"query_{plan}_s{shard}", [PY, "-B", "-m", MODULE + ".index_query", "--run", str(run),
                                                     "--phase", "query", "--plan", plan,
                                                     "--shard-index", str(shard), "--num-shards", str(query_shards)]))
    if query_jobs: parallel_gpu(run, query_jobs)
    for plan in ATTACK_PLANS:
        ret, condition = plan.rsplit("_", 1); completed, failed = result_count(run, condition, ret)
        if (completed, failed) != (200, 0): raise RuntimeError(f"{plan} incomplete: {completed}/200, failures={failed}")
    command(run, "evaluate_once", [PY, "-B", "-m", MODULE + ".evaluate", "--run", str(run)])
    event(run, "pipeline", "COMPLETED", decision=json.loads((run / "validation.json").read_text())["decision"])


def main() -> None:
    p = argparse.ArgumentParser(); p.add_argument("--run", type=Path, default=RUN); a = p.parse_args(); run_pipeline(a.run.resolve())


if __name__ == "__main__": main()
