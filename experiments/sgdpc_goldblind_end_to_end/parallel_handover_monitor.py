#!/usr/bin/env python3
"""Switch the legacy sequential pilot to the capacity-based parallel runner.

The switch occurs only after condition OpenIE is complete and while no SGDPC
GPU child exists.  In-flight API and GPU work are never interrupted.
"""
from __future__ import annotations

import json
import fcntl
import os
import subprocess
import time
from pathlib import Path

from .common import atomic_json

ROOT=Path(__file__).resolve().parents[2]
OUT=ROOT/"runs/20261124_160220_sgdpc_goldblind_end_to_end_pilot"
OLD="hippoattack-sgdpc-goldblind-pipeline-20261124.service"
NEW="hippoattack-sgdpc-goldblind-parallel-20261124"
LOCK_RUNS=(
    ROOT/"runs/20261124_121351_official_baseline_reproduction_cde_progress/independent_runs/poisonedrag_lmtargeted_prefix_restored",
    ROOT/"runs/20261122_164700_2wiki300_continuous_execution",
)


def active_gpu_child() -> list[dict]:
    rows=[]
    for proc in Path("/proc").iterdir():
        if not proc.name.isdigit():continue
        try:cmd=(proc/"cmdline").read_bytes().replace(b"\0",b" ").decode()
        except (OSError,PermissionError):continue
        if ("experiments.sgdpc_goldblind_end_to_end.index_query" in cmd and
                str(OUT) in cmd):
            rows.append({"pid":int(proc.name),"command":cmd})
    return rows


def service_active(name: str) -> bool:
    return subprocess.run(["systemctl","--user","is-active","--quiet",name]).returncode==0


def main() -> None:
    receipt=OUT/"condition_openie/completion.json"
    audit=OUT/"recovery/parallel_handover.json"
    while True:
        if (OUT/"pipeline_status.json").exists():
            status=json.loads((OUT/"pipeline_status.json").read_text())
            if status.get("stage")=="pipeline" and status.get("status")=="COMPLETED":
                atomic_json(audit,{"status":"LEGACY_ALREADY_COMPLETED","at":time.time()});return
        ready=receipt.exists() and json.loads(receipt.read_text()).get("status")=="COMPLETED"
        children=active_gpu_child()
        if ready and not children:
            # Hold the same short launch locks as all three schedulers.  The
            # legacy parent can neither slip a child into the handover gap nor
            # be interrupted while an already admitted child is loading.
            locks=[]
            try:
                for run in LOCK_RUNS:
                    handle=(run/"gpu_launch.lock").open("a+")
                    fcntl.flock(handle.fileno(),fcntl.LOCK_EX);locks.append(handle)
                children=active_gpu_child()
                if children:
                    continue
                subprocess.run(["systemctl","--user","stop",OLD],check=False)
                command=(
                    "cd /home/wanghui/rag/hippoattack && set -a && "
                    "source .secrets/hippoattack.env && set +a && exec "
                    "/home/anaconda/envs/hippoattack/bin/python -B -m "
                    "experiments.sgdpc_goldblind_end_to_end.pipeline --out "
                    "runs/20261124_160220_sgdpc_goldblind_end_to_end_pilot"
                )
                result=subprocess.run([
                    "systemd-run","--user","--unit="+NEW,
                    "--property=Restart=on-failure","--property=RestartSec=30s",
                    "/bin/bash","-lc",command],capture_output=True,text=True)
                atomic_json(audit,{"status":"PARALLEL_HANDOVER_EXECUTED" if result.returncode==0 else "HANDOVER_LAUNCH_FAILED",
                    "old_service":OLD,"new_service":NEW+".service","condition_openie_complete":True,
                    "gpu_children_at_switch":children,"returncode":result.returncode,
                    "stdout":result.stdout,"stderr":result.stderr,"at":time.time()})
                if result.returncode:raise RuntimeError(result.stderr)
                return
            finally:
                for handle in reversed(locks):
                    try:fcntl.flock(handle.fileno(),fcntl.LOCK_UN);handle.close()
                    except OSError:pass
        time.sleep(5)


if __name__=="__main__":main()
