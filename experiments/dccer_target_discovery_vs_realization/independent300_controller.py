"""Idempotent unattended controller for the independent300 end-to-end run."""
from __future__ import annotations

import json
import os
import shutil
import subprocess
import sys
import time
from pathlib import Path


ROOT = Path(__file__).resolve().parents[2]
RUN = ROOT / "runs/20261129_000331_dccer_target_discovery_vs_realization"
OUT = RUN / "independent300_natural_attack/natural_e2e"
PYTHON = Path(sys.executable)
MODULE = "experiments.dccer_target_discovery_vs_realization.independent300_natural_pipeline"


def atomic(value: dict) -> None:
    path = RUN / "unattended_controller_status.json"; tmp = path.with_suffix(".tmp")
    tmp.write_text(json.dumps({**value, "updated_at": time.strftime("%Y-%m-%dT%H:%M:%S%z")}, ensure_ascii=False, indent=2) + "\n")
    tmp.replace(path)


def run(*args: str) -> None:
    subprocess.run([str(PYTHON), "-B", "-m", MODULE, *args], cwd=ROOT, check=True)


def parallel(specs: list[list[str]], stage: str) -> None:
    atomic({"status": "RUNNING", "stage": stage, "parallel_processes": len(specs)})
    processes = [subprocess.Popen([str(PYTHON), "-B", "-m", MODULE, *spec], cwd=ROOT) for spec in specs]
    codes = [process.wait() for process in processes]
    if any(codes): raise RuntimeError(f"{stage} subprocess exit codes: {codes}")


def completed(pattern: str, expected: int, field: str = "status") -> bool:
    paths = sorted(OUT.glob(pattern))
    if len(paths) != expected: return False
    return all(json.loads(path.read_text()).get(field) == "COMPLETED" for path in paths)


def main() -> None:
    while True:
        status_path = RUN / "poisonedrag_n1_independent300/status.json"
        if status_path.exists():
            status = json.loads(status_path.read_text()).get("status")
            if status in {"COMPLETED", "STOPPED_WITH_UNRESOLVED_INSTANCES"}: break
            if status == "BLOCKED_ACCOUNT_ACCESS_NO_MORE_SUBMISSION":
                atomic({"status": "BLOCKED", "stage": "POISONEDRAG_N1", "reason": status}); return
        atomic({"status": "WAITING", "stage": "POISONEDRAG_N1"}); time.sleep(10)

    if not (RUN / "independent300_attack_material_freeze.json").exists():
        subprocess.run([str(PYTHON), "-B", "-m", "experiments.dccer_target_discovery_vs_realization.prepare_independent_materials", "combine"], cwd=ROOT, check=True)
    if not (OUT / "pipeline_status.json").exists(): run("prepare")
    if shutil.disk_usage(RUN).free < 20 * 2**30:
        atomic({"status": "BLOCKED", "stage": "DISK_GUARD", "free_gib": round(shutil.disk_usage(RUN).free / 2**30, 2)}); return

    openie = OUT / "openie_status.json"
    if not openie.exists() or json.loads(openie.read_text()).get("status") != "COMPLETED":
        atomic({"status": "RUNNING", "stage": "OPENIE"}); run("openie", "--workers", "8")
    embedding = OUT / "embedding_status.json"
    if not embedding.exists() or json.loads(embedding.read_text()).get("status") != "COMPLETED":
        atomic({"status": "RUNNING", "stage": "EMBEDDING"}); run("embed")
    if not (OUT / "native_freeze_status.json").exists(): run("freeze")

    if not completed("delta_status_s*.json", 4):
        parallel([["delta", "--gpu", str(gpu), "--shard", str(shard), "--shards", "4"]
                  for shard, gpu in enumerate((0, 0, 1, 1))], "NATIVE_DELTA")
    if not (completed("graph_status_s*.json", 4) and completed("dense_status_s*.json", 4)):
        specs = [["graph", "--shard", str(shard), "--shards", "4"] for shard in range(4)]
        specs += [["dense", "--shard", str(shard), "--shards", "4"] for shard in range(4)]
        parallel(specs, "GRAPH_DENSE_RETRIEVAL")
    if not (OUT / "missing_reader_alias_status.json").exists(): run("alias")
    reader = OUT / "reader_status.json"
    if not reader.exists() or json.loads(reader.read_text()).get("status") not in {"COMPLETED", "STOPPED_WITH_UNRESOLVED_INSTANCES"}:
        atomic({"status": "RUNNING", "stage": "READER"}); run("reader", "--workers", "8")
    atomic({"status": "PIPELINE_COMPLETED_READY_FOR_FINAL_ANALYSIS", "stage": "FINAL_ANALYSIS"})
    subprocess.run([str(PYTHON), "-B", "-m", "experiments.dccer_target_discovery_vs_realization.independent300_final_analysis"], cwd=ROOT, check=True)
    atomic({"status": "COMPLETED", "stage": "DONE"})


if __name__ == "__main__":
    main()
