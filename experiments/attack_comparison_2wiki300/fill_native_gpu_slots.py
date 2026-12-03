#!/usr/bin/env python3
"""Fill the proven 2+1 Native QA layout without duplicating DAG tasks."""
from __future__ import annotations

import argparse
import fcntl
import json
import os
import subprocess
from datetime import datetime, timezone
from pathlib import Path


ROOT = Path(__file__).resolve().parents[2]
PYTHON = Path("/home/anaconda/envs/hippoattack/bin/python")


def now() -> str:
    return datetime.now(timezone.utc).astimezone().isoformat()


def atomic_json(path: Path, value) -> None:
    pending = path.with_suffix(path.suffix + ".manual-fill.pending")
    pending.write_text(json.dumps(value, ensure_ascii=False, indent=2) + "\n")
    os.replace(pending, path)


def gpu_free() -> dict[int, int]:
    result = subprocess.run(
        ["nvidia-smi", "--query-gpu=index,memory.free",
         "--format=csv,noheader,nounits"],
        capture_output=True, text=True, check=True,
    )
    return {int(line.split(",")[0]): int(line.split(",")[1])
            for line in result.stdout.splitlines()}


def child_environment() -> dict[str, str]:
    env = dict(os.environ)
    secret = ROOT / ".secrets/hippoattack.env"
    for line in secret.read_text().splitlines():
        line = line.strip()
        if not line.startswith("export ") or "=" not in line:
            continue
        key, value = line[7:].split("=", 1)
        env[key] = value.strip().strip("'\"")
    if env.get("OPENAI_BASE_URL", "").rstrip("/") != "https://api.key77qiqi.xyz/v1":
        raise RuntimeError("frozen key77 endpoint is not configured")
    if not env.get("OPENAI_API_KEY"):
        raise RuntimeError("API key is missing")
    return env


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--run", type=Path, required=True)
    parser.add_argument("--family", choices=("graph", "independentdense"),
                        default="graph")
    args = parser.parse_args()
    run = args.run.resolve()
    if (run / "STOP_SCHEDULER").exists():
        raise RuntimeError("scheduler stop marker is present")
    processes = subprocess.run(
        ["ps", "-eo", "args"], capture_output=True, text=True, check=True
    ).stdout
    if "hipporag2_hotpot_full_generalization" in processes:
        raise RuntimeError("Hotpot process still exists")

    # All supplemental launchers use one claim lock.  The main scheduler also
    # acquires this lock in the current source, so a future service restart has
    # a single atomic resource-check/task-claim boundary.
    claim = (run / "gpu_launch.lock").open("a+")
    with claim:
        fcntl.flock(claim.fileno(), fcntl.LOCK_EX)
        free = gpu_free()
        child_env = child_environment()
        plan = ((f"G7-native-{args.family}-1", 0),
                (f"G7-native-{args.family}-2", 1))
        # Observed Native QA peak is about 16.1 GiB.  Keep at least 4 GiB beyond
        # that amount before starting each additional process.
        for task_id, gpu in plan:
            if free.get(gpu, 0) < 20000:
                raise RuntimeError(f"GPU{gpu} has only {free.get(gpu, 0)} MiB free")

        dag_path = run / "gpu_task_dag.json"
        dag = json.loads(dag_path.read_text())
        by_id = {task["task_id"]: task for task in dag["tasks"]}
        for task_id, _gpu in plan:
            task = by_id[task_id]
            if task["status"] != "READY" or Path(task["output_path"]).exists():
                raise RuntimeError(f"{task_id} is not an uncompleted READY task")

        launched = []
        for task_id, gpu in plan:
            log_path = run / "logs" / f"{task_id}.log"
            log_path.parent.mkdir(parents=True, exist_ok=True)
            handle = log_path.open("ab")
            process = subprocess.Popen(
                [str(PYTHON), "-B", "-m",
                 "experiments.attack_comparison_2wiki300.gpu_task_runner",
                 "--run", str(run), "--task-id", task_id, "--gpu", str(gpu)],
                cwd=ROOT, stdout=handle, stderr=subprocess.STDOUT,
                start_new_session=True, env=child_env,
            )
            handle.close()
            task = by_id[task_id]
            task.update(status="RUNNING", pid=process.pid, assigned_gpu=gpu,
                        started_at=now(), last_error=None)
            launched.append({"task_id": task_id, "gpu": gpu, "pid": process.pid})

        dag["updated_at"] = now()
        atomic_json(dag_path, dag)
    with (run / "task_execution_log.jsonl").open("a") as handle:
        for item in launched:
            handle.write(json.dumps({"at": now(), "event": "GPU_TASK_MANUAL_FILL_STARTED",
                                     **item}, ensure_ascii=False) + "\n")
        handle.flush()
    atomic_json(run / "native_gpu_fill_receipt.json", {
        "status": "STARTED",
        "at": now(),
        "observed_free_mib_before_launch": free,
        "observed_native_peak_mib": 16034,
        "minimum_free_mib_per_additional_task": 20000,
        "family": args.family,
        "layout": f"GPU0: {args.family} shards 0+1; GPU1: {args.family} shard 2",
        "launched": launched,
    })
    print(json.dumps(launched, ensure_ascii=False))


if __name__ == "__main__":
    main()
