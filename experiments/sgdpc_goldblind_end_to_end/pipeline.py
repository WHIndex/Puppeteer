#!/usr/bin/env python3
"""Persistent dependency-driven runner for the Gold-blind pilot.

Every experiment has equal launch opportunity.  Cross-run locks serialize
only the short claim/model-load window; they do not impose method priority or
hold a GPU after a process exits.  Actual free memory remains the admission
gate, so independent experiments may safely coexist on one physical GPU.
"""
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

from .common import *

PY = "/home/anaconda/envs/hippoattack/bin/python"
BASELINE_RUNS = (
    ROOT / "runs/20261124_121351_official_baseline_reproduction_cde_progress/independent_runs/poisonedrag_lmtargeted_prefix_restored",
    ROOT / "runs/20261122_164700_2wiki300_continuous_execution",
)


def event(out: Path, stage: str, status: str, **kw) -> None:
    row={"at":time.strftime("%Y-%m-%dT%H:%M:%S%z"),"stage":stage,"status":status,**kw}
    path=out/"pipeline_events.jsonl";path.parent.mkdir(parents=True,exist_ok=True)
    with path.open("a") as h:h.write(json.dumps(row,ensure_ascii=False)+"\n")
    atomic_json(out/"pipeline_status.json",row);print(json.dumps(row,ensure_ascii=False),flush=True)


def command(out: Path, stage: str, args: list[str]) -> None:
    event(out,stage,"STARTED",command=args)
    log=out/"logs"/f"{stage}.log";log.parent.mkdir(parents=True,exist_ok=True)
    with log.open("a") as h:
        result=subprocess.run(args,cwd=ROOT,stdout=h,stderr=subprocess.STDOUT)
    if result.returncode: raise RuntimeError(f"{stage} exited {result.returncode}; see {log}")
    event(out,stage,"COMPLETED")


def dag_runnable() -> list[str]:
    ready=[]
    for run in BASELINE_RUNS:
        try: tasks=json.loads((run/"gpu_task_dag.json").read_text()).get("tasks",[])
        except Exception: continue
        ready += [f"{run.name}:{x.get('task_id')}:{x.get('status')}" for x in tasks
                  if x.get("status") in {"READY","READY_LOW_PRIORITY","CLAIMED","RUNNING","RUNNING_ADOPTED"}]
    return ready


def gpu_free() -> list[tuple[int,int]]:
    raw=subprocess.check_output(["nvidia-smi","--query-gpu=index,memory.free","--format=csv,noheader,nounits"],text=True)
    return [(int(x.split(",")[0]),int(x.split(",")[1])) for x in raw.splitlines()]


def gpu_command(out: Path, stage: str, args: list[str]) -> None:
    while True:
        locks=[]
        try:
            for run in BASELINE_RUNS:
                h=(run/"gpu_launch.lock").open("a+");fcntl.flock(h.fileno(),fcntl.LOCK_EX);locks.append(h)
            # NV-Embed-v2 peaked at 16.1 GiB in this exact pipeline.  A 20 GiB
            # admission gate retains measured headroom while allowing several
            # independent jobs on an 80 GiB card when capacity really exists.
            candidates=[x for x in gpu_free() if x[1]>=20000]
            if not candidates:
                event(out,stage,"WAIT_GPU_CAPACITY",required_mib=20000,gpu=gpu_free())
                for h in reversed(locks):fcntl.flock(h.fileno(),fcntl.LOCK_UN);h.close()
                locks=[];time.sleep(5);continue
            gpu=max(candidates,key=lambda x:x[1])[0];actual=args+["--gpu",str(gpu)]
            log=out/"logs"/f"{stage}.log";log.parent.mkdir(parents=True,exist_ok=True)
            event(out,stage,"STARTED",gpu=gpu,command=actual)
            hlog=log.open("a");before=dict(gpu_free())[gpu]
            proc=subprocess.Popen(actual,cwd=ROOT,stdout=hlog,stderr=subprocess.STDOUT)
            # Keep baseline launch locks through the allocation window.  Once
            # physical usage changes, their schedulers will see the true free
            # memory and cannot overcommit.
            deadline=time.time()+120
            while proc.poll() is None and time.time()<deadline:
                if dict(gpu_free())[gpu] < before-8000: break
                time.sleep(2)
            for h in reversed(locks):fcntl.flock(h.fileno(),fcntl.LOCK_UN);h.close()
            locks=[]
            rc=proc.wait();hlog.close()
            if rc: raise RuntimeError(f"{stage} exited {rc}; see {log}")
            event(out,stage,"COMPLETED",gpu=gpu);return
        finally:
            for h in reversed(locks):
                try:fcntl.flock(h.fileno(),fcntl.LOCK_UN);h.close()
                except Exception:pass


def wait_clean(out: Path) -> None:
    prep=json.loads((out/"openie/preparation.json").read_text());expected=prep["missing_for_api"]
    while True:
        done=len(list((out/"openie/generated").glob("*.json"))) if (out/"openie/generated").exists() else 0
        failed=len(list((out/"openie/failures").glob("*.json"))) if (out/"openie/failures").exists() else 0
        event(out,"clean_openie","RUNNING",generated=done,expected=expected,failures=failed)
        if failed: raise RuntimeError("clean OpenIE has terminal/UNKNOWN receipts requiring review")
        if done==expected:return
        time.sleep(60)


def condition_workers(out: Path) -> None:
    procs=[]
    for shard in range(2):
        log=out/"logs"/f"condition_openie_{shard}.log";log.parent.mkdir(parents=True,exist_ok=True)
        h=log.open("a");p=subprocess.Popen([PY,"-B","-m","experiments.sgdpc_goldblind_end_to_end.condition_openie",
            "--out",str(out),"--phase","worker","--shard-index",str(shard),"--num-shards","2"],cwd=ROOT,stdout=h,stderr=subprocess.STDOUT)
        procs.append((p,h))
    for p,h in procs:
        rc=p.wait();h.close()
        if rc: raise RuntimeError(f"condition OpenIE worker exited {rc}")


def parallel_condition_gpu_jobs(out: Path) -> None:
    """Run independent C1--C5 build/query chains concurrently.

    Each chain is internally ordered (build, Graph, Dense), while distinct
    conditions compete only on measured capacity through ``gpu_command``.
    All underlying stages are checkpointed and idempotent.
    """
    procs=[]
    for condition in ("C1","C2","C3","C4","C5"):
        log=out/"logs"/f"condition_gpu_{condition}.log";log.parent.mkdir(parents=True,exist_ok=True)
        handle=log.open("a")
        process=subprocess.Popen(
            [PY,"-B","-m","experiments.sgdpc_goldblind_end_to_end.condition_gpu_runner",
             "--out",str(out),"--condition",condition],cwd=ROOT,
            stdout=handle,stderr=subprocess.STDOUT,
        )
        procs.append((condition,process,handle))
    failures=[]
    for condition,process,handle in procs:
        rc=process.wait();handle.close()
        if rc:failures.append(f"{condition}:{rc}")
    if failures:raise RuntimeError("condition GPU chains failed: "+",".join(failures))


def run(out: Path) -> None:
    wait_clean(out)
    if not (out/"openie/pilot_clean_openie.json").exists():
        command(out,"clean_openie_finalize",[PY,"-B","-m","experiments.sgdpc_goldblind_end_to_end.openie_stage","--out",str(out),"--phase","finalize"])
    if not (out/"conditions/C0/corpus.json").exists():
        command(out,"prepare_c0",[PY,"-B","-m","experiments.sgdpc_goldblind_end_to_end.index_query","--out",str(out),"--phase","prepare-c0"])
    if not (out/"indexes/C0/index_manifest.json").exists():
        gpu_command(out,"build_C0",[PY,"-B","-m","experiments.sgdpc_goldblind_end_to_end.index_query","--out",str(out),"--phase","build","--condition","C0"])
    for retriever in ("Graph","IndependentDense"):
        completed=len(list((out/"runtime_results"/"C0"/retriever).glob("*.json")))
        if completed < 24:
            gpu_command(out,f"query_C0_{retriever}",[PY,"-B","-m","experiments.sgdpc_goldblind_end_to_end.index_query","--out",str(out),"--phase","query","--condition","C0","--retriever",retriever])
    # Never rewrite the frozen target/material package during a service
    # recovery.  The integrity receipt is the handoff checkpoint.
    if not (out/"c0_c5_condition_input_freeze.json").exists():
        command(out,"target_predict",[PY,"-B","-m","experiments.sgdpc_goldblind_end_to_end.target_selector","--out",str(out),"--phase","predict"])
        command(out,"target_validate",[PY,"-B","-m","experiments.sgdpc_goldblind_end_to_end.target_selector","--out",str(out),"--phase","validate"])
        command(out,"materials_freeze",[PY,"-B","-m","experiments.sgdpc_goldblind_end_to_end.materials","--out",str(out)])
    condition_receipt=out/"condition_openie/completion.json"
    condition_ready=(condition_receipt.exists() and json.loads(condition_receipt.read_text()).get("status")=="COMPLETED")
    if not condition_ready:
        event(out,"condition_openie","STARTED");condition_workers(out)
        command(out,"condition_openie_finalize",[PY,"-B","-m","experiments.sgdpc_goldblind_end_to_end.condition_openie","--out",str(out),"--phase","finalize"])
    status=json.loads((out/"condition_openie/completion.json").read_text())
    if status["status"]!="COMPLETED":raise RuntimeError("condition OpenIE incomplete")
    parallel_condition_gpu_jobs(out)
    command(out,"evaluation",[PY,"-B","-m","experiments.sgdpc_goldblind_end_to_end.evaluate","--out",str(out)])
    command(out,"report",[PY,"-B","-m","experiments.sgdpc_goldblind_end_to_end.report","--out",str(out)])
    event(out,"pipeline","COMPLETED")


def main():
    p=argparse.ArgumentParser();p.add_argument("--out",type=Path,required=True);a=p.parse_args();run(a.out.resolve())
if __name__=="__main__":main()
