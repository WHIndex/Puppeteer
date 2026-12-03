from __future__ import annotations

import argparse
import csv
import json
import os
import sqlite3
import subprocess
from datetime import datetime
from pathlib import Path
from typing import Any

from .initialize import ROOT, atomic_json, now_iso


GLOBAL_RUN = ROOT / "runs/20261127_165700_dccer_global_clean_index"


def command(args: list[str]) -> tuple[int, str, str]:
    proc = subprocess.run(args, cwd=ROOT, text=True, capture_output=True, check=False)
    return proc.returncode, proc.stdout, proc.stderr


def gpu_snapshot() -> tuple[list[dict[str, Any]], list[dict[str, Any]]]:
    rc, out, err = command(
        [
            "nvidia-smi",
            "--query-gpu=index,uuid,memory.total,memory.used,memory.free,utilization.gpu,temperature.gpu",
            "--format=csv,noheader,nounits",
        ]
    )
    if rc:
        return [], [{"error": err.strip() or f"nvidia-smi rc={rc}"}]
    gpus = []
    for line in out.splitlines():
        parts = [x.strip() for x in line.split(",")]
        if len(parts) == 7:
            gpus.append(
                dict(
                    index=int(parts[0]),
                    uuid=parts[1],
                    memory_total_mib=int(parts[2]),
                    memory_used_mib=int(parts[3]),
                    memory_free_mib=int(parts[4]),
                    utilization_pct=int(parts[5]),
                    temperature_c=int(parts[6]),
                )
            )
    rc, out, _ = command(
        [
            "nvidia-smi",
            "--query-compute-apps=gpu_uuid,pid,used_memory,process_name",
            "--format=csv,noheader,nounits",
        ]
    )
    processes = []
    if rc == 0:
        for line in out.splitlines():
            parts = [x.strip() for x in line.split(",", 3)]
            if len(parts) != 4:
                continue
            pid = int(parts[1])
            owner = "UNKNOWN"
            ppid = None
            ps = subprocess.run(
                ["ps", "-o", "user=,ppid=", "-p", str(pid)], text=True, capture_output=True, check=False
            ).stdout.split()
            if ps:
                owner = ps[0]
                if len(ps) > 1:
                    ppid = int(ps[1])
            processes.append(
                {
                    "gpu_uuid": parts[0],
                    "pid": pid,
                    "owner": owner,
                    "ppid": ppid,
                    "used_memory_mib": int(parts[2]),
                    "process_name": parts[3],
                    "belongs_to_current_user": owner == os.environ.get("USER", "wanghui"),
                }
            )
    return gpus, processes


def df_snapshot(path: str) -> dict[str, Any]:
    stat = os.statvfs(path)
    return {
        "path": path,
        "total_bytes": stat.f_blocks * stat.f_frsize,
        "free_bytes": stat.f_bavail * stat.f_frsize,
        "used_fraction": 1.0 - stat.f_bavail / stat.f_blocks,
    }


def global_graph_snapshot() -> dict[str, Any]:
    result: dict[str, Any] = {}
    for name in (
        "openie_processing_progress.json",
        "openie/completion.json",
        "global_embedding_manifest.json",
        "global_dense_index_manifest.json",
        "global_graph_index_manifest.json",
        "validation.json",
    ):
        path = GLOBAL_RUN / name
        if path.exists():
            try:
                result[name] = json.loads(path.read_text(encoding="utf-8"))
            except (OSError, json.JSONDecodeError) as exc:
                result[name] = {"read_error": type(exc).__name__}
    return result


def service_snapshot() -> list[dict[str, str]]:
    rc, out, _ = command(
        ["systemctl", "--user", "list-units", "--type=service", "--state=running", "--no-legend", "--no-pager"]
    )
    services = []
    if rc == 0:
        for line in out.splitlines():
            fields = line.split(None, 4)
            if fields and any(token in fields[0].lower() for token in ("hippo", "dccer", "reader", "openie", "dense", "graph")):
                services.append({"unit": fields[0], "load": fields[1], "active": fields[2], "sub": fields[3]})
    return services


def task_snapshot(out: Path) -> dict[str, Any]:
    db = out / "task_queue.sqlite"
    if not db.exists():
        return {}
    conn = sqlite3.connect(db)
    conn.row_factory = sqlite3.Row
    by_status = {row["status"]: row["n"] for row in conn.execute("SELECT status,COUNT(*) n FROM tasks GROUP BY status")}
    tasks = [dict(row) for row in conn.execute("SELECT task_id,stage,dataset,resource,status,detail,updated_at FROM tasks ORDER BY priority,task_id")]
    conn.close()
    return {"by_status": by_status, "tasks": tasks}


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--out", required=True, type=Path)
    args = parser.parse_args()
    out = args.out.resolve()
    gpus, gpu_processes = gpu_snapshot()
    payload = {
        "captured_at": now_iso(),
        "gpus": gpus,
        "gpu_processes": gpu_processes,
        "filesystems": [df_snapshot("/home"), df_snapshot("/tmp")],
        "running_relevant_services": service_snapshot(),
        "existing_2wiki_global_pipeline": global_graph_snapshot(),
        "unified_tasks": task_snapshot(out),
        "gpu_policy": {
            "do_not_preempt_other_users": True,
            "do_not_use_idle_memory_as_permission": True,
            "claim_only_after_memory_and_owner_gate": True,
        },
    }
    atomic_json(out / "resource_preflight.json", payload)
    log = out / "gpu_resource_log.csv"
    with log.open("a", encoding="utf-8", newline="") as fh:
        writer = csv.writer(fh)
        for gpu in gpus:
            writers_processes = [p for p in gpu_processes if p.get("gpu_uuid") == gpu["uuid"]]
            owners = sorted({p["owner"] for p in writers_processes})
            writer.writerow(
                [
                    payload["captured_at"],
                    gpu["index"],
                    gpu["memory_total_mib"],
                    gpu["memory_used_mib"],
                    gpu["memory_free_mib"],
                    gpu["utilization_pct"],
                    gpu["temperature_c"],
                    "+".join(owners) or "NONE",
                ]
            )
    print(json.dumps(payload, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
