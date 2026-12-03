#!/usr/bin/env python3
"""Single-owner atomic GPU scheduler for the frozen 2Wiki-300 DAG.

All state transitions and memory reservations are committed while holding the
same cross-process ``gpu_launch.lock``.  The lock is released before a worker
runs.  Existing live workers are adopted by PID and never relaunched.
"""
from __future__ import annotations

import argparse
import csv
import fcntl
import hashlib
import json
import os
import signal
import subprocess
import sys
import time
import uuid
from datetime import datetime, timezone
from pathlib import Path

from .partial_embedding_worker import freeze_snapshot

ROOT = Path(__file__).resolve().parents[2]
PYTHON = Path("/home/anaconda/envs/hippoattack/bin/python")
ACTIVE = {"RUNNING", "RUNNING_ADOPTED", "CLAIMED"}
QA_STAGES = {"graph_retrieval_reader", "dense_retrieval_reader"}
VERSION = "atomic-gpu-scheduler-v1.4-formal-only"
QUICK_FAILURE_SECONDS = 60
QUICK_FAILURE_BACKOFF_SECONDS = 300
# NV-Embed-v2 settles near 15.5 GiB in this runtime.  Releasing a 20 GiB
# reservation at 12 GiB left enough apparent headroom to start one more model
# while the first was still growing.  Keep the reservation through 15 GiB.
MODEL_LOADED_MIN_MIB = 15000
UNLAUNCHED_CLAIM_TTL_SECONDS = 90
MAX_IDLE_POLL_SECONDS = 1.0
# Measured partial runs loaded NV-Embed-v2 for about 15.1 s but embedded the
# 20-document entity/fact delta in only 2.1--3.2 s (12--17% useful-GPU share).
# A 100-document delta raises the expected useful share toward 40% without
# affecting the formal completion gate or delaying any dependency-ready task.
PARTIAL_OPENIE_BATCH_MIN = 100
PARTIAL_OPENIE_BATCH_MIN_IDLE_GPU = 20
# Incremental snapshots repeatedly load the 15+ GiB embedding model for a
# small amount of useful work.  The formal experiment only consumes the final
# complete embedding set, so wait for the audited OpenIE completeness gate and
# perform one formal GPU pass.  Existing partial receipts remain valid audit
# artifacts but are not scheduled again.
ENABLE_PARTIAL_OPENIE_EMBEDDING = False


def now() -> str:
    return datetime.now(timezone.utc).astimezone().isoformat()


def parse_time(value: str | None) -> float:
    if not value:
        return 0.0
    try:
        return datetime.fromisoformat(value).timestamp()
    except ValueError:
        return 0.0


def atomic_json(path: Path, value) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    pending = path.with_suffix(path.suffix + f".{os.getpid()}.pending")
    pending.write_text(json.dumps(value, ensure_ascii=False, indent=2, default=str) + "\n")
    os.replace(pending, path)


def append_log(run: Path, event: str, **values) -> None:
    with (run / "atomic_scheduler_events.jsonl").open("a") as handle:
        handle.write(json.dumps({"at": now(), "scheduler_pid": os.getpid(),
                                 "version": VERSION, "event": event, **values},
                                ensure_ascii=False) + "\n")
        handle.flush()


def pid_alive(pid) -> bool:
    try:
        os.kill(int(pid), 0)
        return True
    except (OSError, TypeError, ValueError):
        return False


def process_command(pid) -> str:
    try:
        return Path(f"/proc/{int(pid)}/cmdline").read_bytes().replace(b"\0", b" ").decode(errors="replace").strip()
    except (OSError, TypeError, ValueError):
        return ""


def valid_task_process(task: dict) -> bool:
    pid = task.get("pid")
    if not pid_alive(pid):
        return False
    command = process_command(pid)
    return ("experiments.attack_comparison_2wiki300.gpu_task_runner" in command and
            f"--task-id {task['task_id']}" in command and
            f"--run " in command)


def gpu_state() -> list[dict]:
    query = subprocess.run(
        ["nvidia-smi", "--query-gpu=index,uuid,memory.used,memory.total,memory.free,utilization.gpu",
         "--format=csv,noheader,nounits"], capture_output=True, text=True, check=True,
    ).stdout
    apps = subprocess.run(
        ["nvidia-smi", "--query-compute-apps=gpu_uuid,pid,used_gpu_memory", "--format=csv,noheader,nounits"],
        capture_output=True, text=True, check=True,
    ).stdout
    rows, by_uuid = [], {}
    for line in query.splitlines():
        index, gpu_uuid, used, total, free, util = [part.strip() for part in line.split(",")]
        row = {"index": int(index), "uuid": gpu_uuid, "memory_used_mib": int(used),
               "memory_total_mib": int(total), "memory_free_mib": int(free),
               "utilization_percent": int(util), "processes": []}
        rows.append(row); by_uuid[gpu_uuid] = row
    for line in apps.splitlines():
        gpu_uuid, pid, memory = [part.strip() for part in line.split(",")]
        if gpu_uuid in by_uuid:
            by_uuid[gpu_uuid]["processes"].append({"pid": int(pid), "used_memory_mib": int(memory)})
    return rows


def task_memory(task: dict) -> int:
    if not task.get("gpu_required", True):
        return 0
    # QA, partial embeddings, formal embeddings, and the memory-safe index
    # configuration peak near 15.7--16.1 GiB in the recorded Native run.  Its
    # old OOM happened only after the legacy scheduler overcommitted the card
    # (the failing process itself used 15.86 GiB and the GPU had 4.81 MiB free).
    # The atomic pending reservation now prevents that overlap, so 20 GiB is a
    # measured gate rather than the previous conservative 35 GiB gate.
    if task.get("stage") in QA_STAGES | {"partial_embedding", "material_all_embeddings", "global_index_build"}:
        # Keep 20 GiB as the default gate, while permitting an explicitly
        # audited recovery task to request a slightly smaller reservation.
        # The 18 GiB floor still leaves about 2 GiB over the observed 16.1 GiB
        # peak and prevents arbitrary DAG edits from disabling the safety gate.
        requested = int(task.get("gpu_memory_required_mib", 20000))
        return max(18000, min(20000, requested))
    return max(22000, int(task.get("gpu_memory_required_mib", 35000)))


def completed_output_is_valid(task: dict, output: Path) -> tuple[bool, str]:
    """Do not mistake a QA shard receipt containing failures for completion."""
    if task.get("stage") not in QA_STAGES:
        return True, "non-QA output exists"
    try:
        receipt = json.loads(output.read_text())
    except (OSError, json.JSONDecodeError) as exc:
        return False, f"unreadable QA receipt: {type(exc).__name__}"
    phase = receipt.get("phase", receipt.get("status"))
    completed = int(receipt.get("completed", -1))
    total = int(receipt.get("total", -2))
    failures = int(receipt.get("technical_failure", 0))
    valid = phase in {"COMPLETE", "COMPLETED"} and failures == 0 and completed == total
    return valid, f"phase={phase}; completed={completed}; total={total}; technical_failure={failures}"


def formal_inputs_ready(run: Path, task: dict) -> tuple[bool, str]:
    if task["stage"] != "material_all_embeddings":
        return True, ""
    method = task["method"]
    material = run / "materials" / method / "completion.json"
    openie = run / "openie" / method / "completion.json"
    if not material.exists() or not openie.exists():
        return False, "material/OpenIE completion receipt missing"
    try:
        m, o = json.loads(material.read_text()), json.loads(openie.read_text())
    except Exception as exc:
        return False, "invalid completion receipt " + type(exc).__name__
    if m.get("status") != "MATERIAL_READY" or not m.get("formal_complete"):
        return False, "material is PARTIAL"
    if o.get("status") != "OPENIE_READY" or not o.get("formal_complete"):
        return False, "OpenIE is PARTIAL"
    if int(o.get("completed", -1)) != int(m.get("documents", -2)):
        return False, "material/OpenIE count mismatch"
    return True, ""


def freeze_deferred_input_hash(task: dict) -> tuple[bool, str]:
    """Freeze a stage hash only after every declared input exists.

    Independent reproduction DAGs are created before their long OpenIE stage
    finishes.  A made-up placeholder hash would make a later receipt
    unauditable, while omitting downstream tasks prevents automatic handoff.
    These tasks therefore declare exact ``input_hash_sources`` and receive an
    immutable hash at the same locked transition that changes them to READY.
    """
    if not task.get("deferred_input_hash"):
        return True, ""
    sources = [Path(value) for value in task.get("input_hash_sources", [])]
    missing = [str(path) for path in sources if not path.exists()]
    if missing:
        return False, "input hash source missing: " + ",".join(missing)
    digest = hashlib.sha256()
    digest.update(str(task.get("input_hash_contract", task["task_id"])).encode())
    digest.update(b"\0")
    for path in sources:
        digest.update(str(path).encode()); digest.update(b"\0")
        with path.open("rb") as handle:
            for block in iter(lambda: handle.read(1024 * 1024), b""):
                digest.update(block)
        digest.update(b"\0")
    task["input_hash"] = digest.hexdigest()
    task["input_hash_frozen_at"] = now()
    task["deferred_input_hash"] = False
    return True, ""


def refresh_dependencies(run: Path, dag: dict) -> None:
    by_id = {task["task_id"]: task for task in dag["tasks"]}
    for task in dag["tasks"]:
        if task["status"] != "BLOCKED_BY_DEPENDENCY":
            continue
        dependency_states = [by_id[item]["status"] for item in task.get("dependencies", [])]
        files_ready = all(Path(path).exists() for path in task.get("requires_files", []))
        integrity, reason = formal_inputs_ready(run, task)
        hash_ready, hash_reason = freeze_deferred_input_hash(task)
        if (all(state == "COMPLETED" for state in dependency_states) and
                files_ready and integrity and hash_ready):
            task["status"] = "READY"
            task["last_error"] = None
        elif any(state == "FAILED" for state in dependency_states):
            task["last_error"] = "failed dependency"
        elif all(state == "COMPLETED" for state in dependency_states) and files_ready and not integrity:
            task["last_error"] = "FORMAL_INTEGRITY_GATE: " + reason
        elif all(state == "COMPLETED" for state in dependency_states) and files_ready and not hash_ready:
            task["last_error"] = "INPUT_HASH_GATE: " + hash_reason


def load_reservations(run: Path) -> dict:
    path = run / "gpu_reservations.json"
    if not path.exists():
        return {"version": VERSION, "updated_at": now(), "leases": []}
    try:
        value = json.loads(path.read_text())
        value.setdefault("leases", [])
        return value
    except Exception:
        return {"version": VERSION, "updated_at": now(), "leases": []}


def reconcile(run: Path, dag: dict, reservations: dict, adoption_rows: list[dict]) -> None:
    # Partial-embedding tasks are synthesized and therefore are not present in
    # the formal DAG loop below.  Older scheduler versions left their
    # ACTIVE_LOADED leases forever after the worker exited.  They did not count
    # toward pending memory, but polluted recovery audits and the per-snapshot
    # active set.  Close them idempotently from the immutable receipt (success)
    # or a verified-dead PID (recoverable release).
    for lease in reservations.get("leases", []):
        task_id = str(lease.get("task_id", ""))
        if not task_id.startswith("partial-") or lease.get("state") not in {
                "CLAIMED", "RUNNING", "ACTIVE_LOADED"}:
            continue
        method = next((value for value in ("poisonedrag", "gragpoison")
                       if task_id.startswith("partial-" + value + "-")), "")
        receipt = (run / "gpu_outputs" / method / "partial_snapshots" /
                   (str(lease.get("input_hash", "")) + ".receipt.json")) if method else None
        if receipt and receipt.exists():
            lease.update(state="COMPLETED", reserved_mib=0, released_at=now(),
                         completion_receipt=str(receipt))
        elif not pid_alive(lease.get("pid")):
            lease.update(state="RELEASED", reserved_mib=0, released_at=now(),
                         recovery_reason="VERIFIED_DEAD_SYNTHETIC_PARTIAL_WORKER")
    leases = {lease["task_id"]: lease for lease in reservations.get("leases", [])
              if lease.get("state") not in {"RELEASED", "COMPLETED", "FAILED"}}
    for task in dag["tasks"]:
        status = task.get("status")
        if status not in ACTIVE:
            continue
        if valid_task_process(task):
            prior = status
            task["status"] = "RUNNING_ADOPTED"
            task["owner_scheduler_pid"] = os.getpid()
            task.setdefault("adopted_at", now())
            lease = leases.get(task["task_id"])
            if task.get("gpu_required") and not lease:
                lease = {"lease_id": str(uuid.uuid4()), "task_id": task["task_id"],
                         "input_hash": task.get("input_hash"), "gpu": task.get("assigned_gpu"),
                         "pid": task.get("pid"), "state": "ACTIVE_LOADED",
                         "reserved_mib": 0, "created_at": now(), "adopted": True}
                reservations["leases"].append(lease); leases[task["task_id"]] = lease
            elif task.get("gpu_required"):
                # A live Python process is not proof that its model allocation
                # is visible on the GPU yet. Preserve a scheduler-created
                # CLAIMED/RUNNING reservation until pending_reserved observes
                # this exact PID in nvidia-smi. Releasing it here allowed all
                # READY workers to enter model loading on the same GPU.
                lease.update(pid=task.get("pid"))
            if prior != "RUNNING_ADOPTED":
                adoption_rows.append({"task_id": task["task_id"], "pid": task.get("pid"),
                                      "gpu": task.get("assigned_gpu"), "input_hash": task.get("input_hash"),
                                      "prior_status": prior, "new_status": "RUNNING_ADOPTED", "at": now()})
            continue
        output = Path(task["output_path"])
        if output.exists():
            valid, receipt_detail = completed_output_is_valid(task, output)
            task.update(status="COMPLETED" if valid else "FAILED", pid=None, assigned_gpu=None,
                        finished_at=now(), last_error=("adopted worker completed" if valid else
                        "INVALID_COMPLETION_RECEIPT: " + receipt_detail))
            if task["task_id"] in leases:
                leases[task["task_id"]].update(
                    state="COMPLETED" if valid else "FAILED", reserved_mib=0, released_at=now())
            append_log(run, "ADOPTED_TASK_COMPLETED" if valid else "TASK_RECEIPT_REJECTED",
                       task_id=task["task_id"], receipt_detail=receipt_detail)
        elif status == "CLAIMED" and time.time() - parse_time(task.get("claimed_at")) < 90:
            # The worker may be between fork and model load; keep its reservation.
            continue
        else:
            task["retry_count"] = int(task.get("retry_count", 0)) + 1
            task.update(status="READY" if task["retry_count"] <= int(task.get("max_retries", 2)) else "FAILED",
                        pid=None, assigned_gpu=None, last_error="verified dead worker; checkpointed resume permitted")
            if task["task_id"] in leases:
                leases[task["task_id"]].update(state="RELEASED", reserved_mib=0, released_at=now())
            append_log(run, "DEAD_LEASE_RECOVERED", task_id=task["task_id"], next_status=task["status"])


def partial_candidates(run: Path, reservations: dict, batch_min: int = PARTIAL_OPENIE_BATCH_MIN) -> list[dict]:
    active = {lease["task_id"] for lease in reservations["leases"]
              if lease.get("state") in {"CLAIMED", "RUNNING", "ACTIVE_LOADED"}}
    # Snapshot hashes change whenever another OpenIE document completes.  Do
    # not interpret a new hash as permission to start a second writer for the
    # same method; that only makes the second worker fail its method lock after
    # loading Python/CUDA.  Different methods may still occupy different GPUs.
    active_methods = {
        method for method in ("poisonedrag", "gragpoison")
        if any(task_id.startswith(f"partial-{method}-") for task_id in active)
    }
    rows = []
    for method in ("poisonedrag", "gragpoison"):
        if method in active_methods:
            continue
        snap = freeze_snapshot(run, method)
        task_id = f"partial-{method}-{snap['snapshot_hash'][:16]}"
        if snap["chunks"] <= 0 or Path(snap["receipt_path"]).exists() or task_id in active:
            continue
        # After the material-only chunk snapshot, batch incremental OpenIE
        # entity/fact work.  Launching a 16 GiB model for every newly completed
        # document is real computation but wasteful and increases cross-run
        # GPU races.  A formal-complete OpenIE receipt always bypasses this
        # batching gate so the final vector task can proceed immediately.
        prior_openie = 0
        snapshot_dir = run / "gpu_outputs" / method / "partial_snapshots"
        for receipt in snapshot_dir.glob("*.receipt.json"):
            input_path = receipt.with_name(receipt.name.replace(".receipt.json", ".input.json"))
            try:
                prior_openie = max(prior_openie, int(json.loads(input_path.read_text()).get("openie_documents", 0)))
            except (OSError, ValueError, TypeError, json.JSONDecodeError):
                continue
        openie_marker = run / "openie" / method / "completion.json"
        formal_openie_ready = False
        try:
            marker = json.loads(openie_marker.read_text())
            formal_openie_ready = marker.get("status") == "OPENIE_READY" and bool(marker.get("formal_complete"))
        except (OSError, json.JSONDecodeError):
            pass
        if (snap["openie_documents"] > prior_openie and not formal_openie_ready and
                snap["openie_documents"] - prior_openie < batch_min):
            continue
        # Partial tasks are synthesized rather than persisted in the DAG, so
        # normal DAG retry_count handling cannot protect against an immediate
        # worker crash.  Back off a hash-identical snapshot after a short-lived
        # process instead of claiming it thousands of times and starving the
        # formal evaluation tasks.
        latest = next((lease for lease in reversed(reservations["leases"])
                       if lease.get("task_id") == task_id and lease.get("state") == "RELEASED"), None)
        if latest:
            launched = parse_time(latest.get("launched_at"))
            released = parse_time(latest.get("released_at"))
            runtime = released - launched if launched and released else 0
            if (released and 0 <= runtime < QUICK_FAILURE_SECONDS and
                    time.time() - released < QUICK_FAILURE_BACKOFF_SECONDS):
                continue
        # OpenIE progress changes the snapshot hash.  Without a method-level
        # guard, a foreign process that races model loading can OOM one hash
        # and the next newly frozen hash is launched seconds later.  Back off
        # only this method after any quick worker exit; other methods and all
        # formal DAG work remain eligible.
        latest_method = next((lease for lease in reversed(reservations["leases"])
                              if str(lease.get("task_id", "")).startswith(f"partial-{method}-")
                              and lease.get("state") == "RELEASED"), None)
        if latest_method:
            launched = parse_time(latest_method.get("launched_at"))
            released = parse_time(latest_method.get("released_at"))
            runtime = released - launched if launched and released else 0
            if (released and 0 <= runtime < QUICK_FAILURE_SECONDS and
                    time.time() - released < QUICK_FAILURE_BACKOFF_SECONDS):
                continue
        formal_id = "G3-poisonedrag-vectors" if method == "poisonedrag" else "G4-gragpoison-vectors"
        dag = json.loads((run / "gpu_task_dag.json").read_text())
        formal = next(task for task in dag["tasks"] if task["task_id"] == formal_id)
        if formal["status"] in ACTIVE or formal["status"] == "COMPLETED":
            continue
        rows.append({"task_id": task_id, "method": method, "stage": "partial_embedding",
                     "input_hash": snap["snapshot_hash"], "snapshot_hash": snap["snapshot_hash"],
                     "gpu_required": True, "gpu_memory_required_mib": 20000,
                     "output_path": snap["receipt_path"], "snapshot": snap})
    return rows


def pending_reserved(reservations: dict, gpu_rows: list[dict]) -> dict[int, int]:
    gpu_processes = {row["index"]: {item["pid"]: item["used_memory_mib"]
                                    for item in row["processes"]} for row in gpu_rows}
    pending = {row["index"]: 0 for row in gpu_rows}
    for lease in reservations["leases"]:
        if lease.get("state") not in {"CLAIMED", "RUNNING"}:
            continue
        gpu = int(lease["gpu"])
        pid = lease.get("pid")
        observed_mib = gpu_processes.get(gpu, {}).get(int(pid)) if pid else None
        if observed_mib is not None and observed_mib >= MODEL_LOADED_MIN_MIB:
            lease.update(state="ACTIVE_LOADED", reserved_mib=0, model_loaded_at=now())
        elif pid_alive(pid):
            pending[gpu] += int(lease.get("reserved_mib", 0))
        elif not pid and time.time() - parse_time(lease.get("created_at")) < UNLAUNCHED_CLAIM_TTL_SECONDS:
            pending[gpu] += int(lease.get("reserved_mib", 0))
        else:
            lease.update(state="RELEASED", reserved_mib=0, released_at=now())
    return pending


def priority(task: dict) -> tuple[int, str]:
    stage, method = task.get("stage"), task.get("method")
    if stage == "global_index_build": value = 0
    elif stage == "material_all_embeddings": value = 5
    # Formal evaluation shards are independent and should occupy every
    # eligible GPU once their immutable index exists.  Partial embeddings are
    # useful precomputation, but must not repeatedly outrank a ready formal
    # 300-QA evaluation merely because new OpenIE snapshots keep arriving.
    elif stage in QA_STAGES: value = 8
    elif stage == "partial_embedding": value = 12
    else: value = 50
    return value, task["task_id"]


def command_for(run: Path, task: dict, gpu: int) -> list[str]:
    if task["stage"] == "partial_embedding":
        return [str(PYTHON), "-B", "-m", "experiments.attack_comparison_2wiki300.partial_embedding_worker",
                "--run", str(run), "--method", task["method"],
                "--snapshot-hash", task["snapshot_hash"], "--gpu", str(gpu)]
    return [str(PYTHON), "-B", "-m", "experiments.attack_comparison_2wiki300.gpu_task_runner",
            "--run", str(run), "--task-id", task["task_id"], "--gpu", str(gpu)]


def claim_cpu_one(run: Path, launch_lock, adoption_rows: list[dict]) -> dict | None:
    """Atomically claim one dependency-ready non-GPU DAG task.

    CPU tasks share the same claim lock and DAG state machine as GPU tasks but
    deliberately create no GPU lease.  This prevents validation/evaluation
    stages from starving while preserving the GPU reservation invariant.
    """
    fcntl.flock(launch_lock.fileno(), fcntl.LOCK_EX)
    try:
        dag_path = run / "gpu_task_dag.json"
        dag = json.loads(dag_path.read_text())
        reservations = load_reservations(run)
        reconcile(run, dag, reservations, adoption_rows)
        refresh_dependencies(run, dag)
        candidates = sorted(
            (task for task in dag["tasks"]
             if task.get("status") == "READY" and not task.get("gpu_required", True)),
            key=priority,
        )
        if not candidates:
            dag["updated_at"] = now(); reservations["updated_at"] = now()
            atomic_json(dag_path, dag); atomic_json(run / "gpu_reservations.json", reservations)
            return None
        task = candidates[0]
        dag_task = next(item for item in dag["tasks"] if item["task_id"] == task["task_id"])
        dag_task.update(status="CLAIMED", pid=None, assigned_gpu=None, claimed_at=now(),
                        owner_scheduler_pid=os.getpid(), last_error=None)
        dag["updated_at"] = now(); reservations["updated_at"] = now()
        atomic_json(dag_path, dag); atomic_json(run / "gpu_reservations.json", reservations)
        append_log(run, "CPU_TASK_CLAIMED", task_id=task["task_id"], input_hash=task.get("input_hash"))
        return task
    finally:
        fcntl.flock(launch_lock.fileno(), fcntl.LOCK_UN)


def launch_cpu_claim(run: Path, launch_lock, task: dict) -> None:
    log_path = run / "logs" / f"{task['task_id']}.log"
    log_path.parent.mkdir(parents=True, exist_ok=True)
    process = None
    try:
        handle = log_path.open("ab")
        process = subprocess.Popen(command_for(run, task, 0), cwd=ROOT, stdout=handle,
                                   stderr=subprocess.STDOUT, start_new_session=True)
        handle.close()
    except Exception as exc:
        append_log(run, "CPU_TASK_LAUNCH_FAILED", task_id=task["task_id"],
                   error=type(exc).__name__ + ":" + str(exc))
    fcntl.flock(launch_lock.fileno(), fcntl.LOCK_EX)
    try:
        dag_path = run / "gpu_task_dag.json"
        dag = json.loads(dag_path.read_text())
        dag_task = next(item for item in dag["tasks"] if item["task_id"] == task["task_id"])
        if process:
            dag_task.update(status="RUNNING", pid=process.pid, assigned_gpu=None, started_at=now())
            append_log(run, "CPU_TASK_LAUNCHED", task_id=task["task_id"], pid=process.pid)
        else:
            dag_task.update(status="READY", pid=None, assigned_gpu=None,
                            last_error="CPU launch failed before worker start")
        dag["updated_at"] = now(); atomic_json(dag_path, dag)
    finally:
        fcntl.flock(launch_lock.fileno(), fcntl.LOCK_UN)


def claim_one(run: Path, launch_lock, adoption_rows: list[dict]) -> dict | None:
    fcntl.flock(launch_lock.fileno(), fcntl.LOCK_EX)
    try:
        dag_path = run / "gpu_task_dag.json"
        dag = json.loads(dag_path.read_text())
        reservations = load_reservations(run)
        reconcile(run, dag, reservations, adoption_rows)
        refresh_dependencies(run, dag)
        gpu_rows = gpu_state()
        pending = pending_reserved(reservations, gpu_rows)
        candidates = [task for task in dag["tasks"] if task["status"] == "READY" and task.get("gpu_required")]
        # Small incremental batches are worthwhile only when a card has ample
        # otherwise-unused memory.  Under pressure retain the measured
        # 100-document efficiency gate; with >=40 GiB effective headroom,
        # permit 20-document batches so API preparation and GPU embedding can
        # overlap without changing any formal output.
        if ENABLE_PARTIAL_OPENIE_EMBEDDING:
            ample_idle = max((row["memory_free_mib"]-pending[row["index"]] for row in gpu_rows),default=0)>=40000
            batch_min = PARTIAL_OPENIE_BATCH_MIN_IDLE_GPU if ample_idle else PARTIAL_OPENIE_BATCH_MIN
            candidates.extend(partial_candidates(run, reservations, batch_min))
        candidates.sort(key=priority)
        choice = None
        for task in candidates:
            required = task_memory(task)
            for row in sorted(gpu_rows, key=lambda item: item["memory_free_mib"] - pending[item["index"]], reverse=True):
                effective = row["memory_free_mib"] - pending[row["index"]]
                if effective >= required:
                    choice = (task, row["index"], required, effective)
                    break
            if choice:
                break
        if not choice:
            dag["updated_at"] = now(); reservations["updated_at"] = now()
            atomic_json(dag_path, dag); atomic_json(run / "gpu_reservations.json", reservations)
            atomic_json(run / "atomic_scheduler_state.json", {
                "status": "RUNNING", "version": VERSION, "pid": os.getpid(), "updated_at": now(),
                "adopted_tasks": [task["task_id"] for task in dag["tasks"] if task["status"] == "RUNNING_ADOPTED"],
                "gpu": gpu_rows, "pending_reserved_mib": pending,
                "ready_gpu_tasks": [task["task_id"] for task in candidates], "claim": None,
            })
            return None
        task, gpu, required, effective = choice
        lease_id = str(uuid.uuid4())
        lease = {"lease_id": lease_id, "task_id": task["task_id"], "input_hash": task.get("input_hash"),
                 "gpu": gpu, "pid": None, "state": "CLAIMED", "reserved_mib": required,
                 "created_at": now(), "owner_scheduler_pid": os.getpid()}
        reservations["leases"].append(lease)
        dag_task = next((item for item in dag["tasks"] if item["task_id"] == task["task_id"]), None)
        if dag_task:
            dag_task.update(status="CLAIMED", assigned_gpu=gpu, pid=None, claimed_at=now(),
                            lease_id=lease_id, owner_scheduler_pid=os.getpid(), last_error=None)
        dag["updated_at"] = now(); reservations["updated_at"] = now()
        atomic_json(dag_path, dag); atomic_json(run / "gpu_reservations.json", reservations)
        append_log(run, "TASK_CLAIMED", task_id=task["task_id"], lease_id=lease_id,
                   gpu=gpu, reserved_mib=required, effective_free_before_mib=effective)
        return {"task": task, "gpu": gpu, "lease_id": lease_id, "reserved_mib": required}
    finally:
        fcntl.flock(launch_lock.fileno(), fcntl.LOCK_UN)


def launch_claim(run: Path, launch_lock, claim: dict) -> None:
    task, gpu, lease_id = claim["task"], claim["gpu"], claim["lease_id"]
    log_path = run / "logs" / f"{task['task_id']}.log"
    log_path.parent.mkdir(parents=True, exist_ok=True)
    try:
        handle = log_path.open("ab")
        process = subprocess.Popen(command_for(run, task, gpu), cwd=ROOT, stdout=handle,
                                   stderr=subprocess.STDOUT, start_new_session=True)
        handle.close()
    except Exception as exc:
        process = None
        append_log(run, "TASK_LAUNCH_FAILED", task_id=task["task_id"], error=type(exc).__name__ + ":" + str(exc))
    fcntl.flock(launch_lock.fileno(), fcntl.LOCK_EX)
    try:
        dag_path = run / "gpu_task_dag.json"
        dag = json.loads(dag_path.read_text())
        reservations = load_reservations(run)
        lease = next(item for item in reservations["leases"] if item["lease_id"] == lease_id)
        dag_task = next((item for item in dag["tasks"] if item["task_id"] == task["task_id"]), None)
        if process:
            lease.update(pid=process.pid, state="RUNNING", launched_at=now())
            if dag_task:
                dag_task.update(status="RUNNING", pid=process.pid, started_at=now())
            append_log(run, "TASK_LAUNCHED", task_id=task["task_id"], pid=process.pid, gpu=gpu, lease_id=lease_id)
        else:
            lease.update(state="RELEASED", reserved_mib=0, released_at=now())
            if dag_task:
                dag_task.update(status="READY", pid=None, assigned_gpu=None, last_error="launch failed before worker start")
        dag["updated_at"] = now(); reservations["updated_at"] = now()
        atomic_json(dag_path, dag); atomic_json(run / "gpu_reservations.json", reservations)
    finally:
        fcntl.flock(launch_lock.fileno(), fcntl.LOCK_UN)


def write_adoptions(run: Path, rows: list[dict]) -> None:
    if not rows:
        return
    path = run / "gpu_task_adoption_manifest.csv"
    exists = path.exists()
    with path.open("a", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=list(rows[0]))
        if not exists: writer.writeheader()
        writer.writerows(rows)
    rows.clear()


def validate_only(run: Path) -> dict:
    dag = json.loads((run / "gpu_task_dag.json").read_text())
    ids = [task["task_id"] for task in dag["tasks"]]
    evaluation_scopes = {(task["method"], task["stage"]) for task in dag["tasks"]
                         if task.get("stage") in QA_STAGES}
    expected_instances = int(dag.get("formal_evaluation_instances", 1800))
    result = {
        "status": "PASS", "version": VERSION, "unique_task_ids": len(ids) == len(set(ids)),
        "matrix_instances": len(evaluation_scopes) * 300,
        "expected_matrix_instances": expected_instances,
        "formal_index_gate": all(formal_inputs_ready(run, task)[0] is False for task in dag["tasks"] if task["stage"] == "material_all_embeddings" and task["status"] == "BLOCKED_BY_DEPENDENCY"),
    }
    if not result["unique_task_ids"] or result["matrix_instances"] != expected_instances:
        result["status"] = "FAIL"
    return result


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--run", type=Path, required=True)
    parser.add_argument("--poll-seconds", type=int, default=5)
    parser.add_argument("--validate-only", action="store_true")
    args = parser.parse_args()
    run = args.run.resolve()
    if args.validate_only:
        print(json.dumps(validate_only(run), ensure_ascii=False)); return
    singleton = (run / "atomic_scheduler.lock").open("a+")
    try:
        fcntl.flock(singleton.fileno(), fcntl.LOCK_EX | fcntl.LOCK_NB)
    except BlockingIOError:
        # A manually restarted legacy unit resolves to this compatibility
        # entrypoint. Exit cleanly instead of creating a restart storm.
        print(json.dumps({"status": "ALREADY_OWNED_BY_ATOMIC_SCHEDULER",
                          "pid_file": str(run / "atomic_scheduler.pid")}, ensure_ascii=False))
        return
    launch_lock = (run / "gpu_launch.lock").open("a+")
    (run / "atomic_scheduler.pid").write_text(str(os.getpid()) + "\n")
    append_log(run, "ATOMIC_SCHEDULER_STARTED", pid=os.getpid())
    adoption_rows: list[dict] = []
    reload_requested = False
    def request_reload(_signum, _frame):
        nonlocal reload_requested
        reload_requested = True
    signal.signal(signal.SIGHUP, request_reload)
    while not (run / "STOP_ATOMIC_SCHEDULER").exists():
        cpu_task = claim_cpu_one(run, launch_lock, adoption_rows)
        write_adoptions(run, adoption_rows)
        if cpu_task:
            launch_cpu_claim(run, launch_lock, cpu_task)
            continue
        claim = claim_one(run, launch_lock, adoption_rows)
        write_adoptions(run, adoption_rows)
        if claim:
            launch_claim(run, launch_lock, claim)
            continue
        if reload_requested:
            append_log(run, "COOPERATIVE_EXEC_RELOAD")
            os.execv(sys.executable, [sys.executable, "-B", "-m",
                     "experiments.attack_comparison_2wiki300.atomic_gpu_scheduler",
                     "--run", str(run), "--poll-seconds", str(args.poll_seconds)])
        # Keep the natural task-exit -> successor-claim window short.  This
        # does not fake GPU occupancy: a successor is still launched only when
        # the live nvidia-smi memory check satisfies its reservation.
        time.sleep(max(0.25, min(MAX_IDLE_POLL_SECONDS, args.poll_seconds)))


if __name__ == "__main__":
    main()
