"""Bounded, atomic-lease OpenIE waves for the frozen independent300 graph.

No request is implemented here: children use the existing document lease and
logical request-hash ledgers.  This supervisor only supplies a validated
provider environment and bounded parallel process lifecycle.
"""
from __future__ import annotations

import argparse
import json
import os
import signal
import sqlite3
import subprocess
import sys
import time
from pathlib import Path

from experiments.dccer_fixed900_large_scale.apilio_compatibility_probe import load_private_env
from experiments.dccer_independent300_eval.autoresume import OUT, ROOT, atomic, fixed900_state, validate


OPENIE = OUT / "graph_openie"
DEFAULT_CONFIG = ROOT / ".secrets/dccer_koalaapi.env"
PYTHON = Path("/home/anaconda/envs/hippoattack/bin/python")


def provider_env(config: Path) -> tuple[dict[str,str],dict]:
    values = load_private_env(config.resolve())
    checks = {
        "config_exists": config.exists(), "config_mode_600": (config.stat().st_mode & 0o077) == 0,
        "provider_koalaapi": values.get("DCCER_API_PROVIDER") == "koalaapi",
        "base_url_exact": values.get("DCCER_API_BASE_URL", "").rstrip("/") == "https://koalaapi.com/v1",
        "model_exact": values.get("DCCER_API_MODEL") == "gpt-4o-mini",
        "api_key_present": bool(values.get("DCCER_API_KEY")),
        "config_version_present": bool(values.get("DCCER_API_CONFIG_VERSION")),
        "proxy_transport": True,
    }
    if not all(checks.values()): raise RuntimeError("KOALA_ENV_VALIDATION_FAILED:" + json.dumps(checks,sort_keys=True))
    env = os.environ.copy(); env.update(values); env["HIPPO_API_TRANSPORT"] = "proxy10808"
    # Prevent legacy key/base variables from accidentally selecting key77.
    env["DCCER_API_PROVIDER"] = "koalaapi"
    return env, checks


def queue_states() -> dict[str,int]:
    path=OPENIE/"openie_document_queue.sqlite"
    if not path.exists(): return {}
    db=sqlite3.connect(f"file:{path}?mode=ro",uri=True,timeout=30)
    try:return dict(db.execute("SELECT status,COUNT(*) FROM documents GROUP BY status"))
    finally:db.close()


def fixed_active() -> int:
    return sum(count for state,count in fixed900_state().items()
               if state not in {"COMPLETED","QUARANTINED","FAILED_PERMANENT"})


def command(worker: int, documents: int) -> list[str]:
    return [str(PYTHON),"-B","-u","-m","experiments.dccer_global_clean_index.lease_openie",
            "--out",str(OPENIE),"--phase","worker",
            "--worker-id",f"independent300-koala-{worker:02d}","--max-documents",str(documents)]


def dry_run(config: Path, workers: int, documents: int) -> dict:
    validated=validate();_env,checks=provider_env(config)
    return {"status":"PASS_NO_NETWORK","provider":"koalaapi","base_url":"https://koalaapi.com/v1",
            "transport":"proxy10808","workers":workers,"documents_per_worker":documents,
            "max_documents_per_wave":workers*documents,"provider_env_checks":checks,
            "manifest_sha256":validated["plan"]["independent_manifest_sha256"],
            "queue_states":queue_states(),"fixed900_nonterminal":fixed_active(),
            "atomic_document_lease":True,"logical_request_hash_dedup":True,
            "success_cache_reused":True,"unknown_preserved":True,"api_calls":0,"gpu_calls":0,
            "commands":[command(index,documents) for index in range(workers)]}


def run_wave(config: Path, workers: int, documents: int) -> int:
    validate();env,checks=provider_env(config)
    if fixed_active(): raise RuntimeError("FIXED900_OPENIE_PRIORITY_NOT_TERMINAL")
    states=queue_states()
    if not states.get("PENDING",0): return 0
    stop=OPENIE/"STOP_REQUESTED"
    if stop.exists(): stop.unlink()
    logs=OPENIE/"parallel_logs";logs.mkdir(parents=True,exist_ok=True)
    children=[];handles=[];stopping=False
    def request_stop(_signum,_frame):
        nonlocal stopping;stopping=True;stop.touch()
    signal.signal(signal.SIGTERM,request_stop);signal.signal(signal.SIGINT,request_stop)
    started=time.time()
    try:
        for index in range(workers):
            handle=(logs/f"worker-{index:02d}.log").open("a",encoding="utf-8");handles.append(handle)
            children.append(subprocess.Popen(command(index,documents),cwd=ROOT,env=env,stdout=handle,stderr=subprocess.STDOUT))
        while any(child.poll() is None for child in children):
            current=queue_states()
            active=sum(current.get(key,0) for key in ("PENDING","LEASED","HELD_LEDGER_RUNNING"))
            if stopping or active==0:
                stop.touch()
            time.sleep(5)
        codes=[child.returncode for child in children];after=queue_states()
        atomic(OPENIE/"parallel_wave_receipt.json",{
            "status":"COMPLETED" if all(code==0 for code in codes) else "PARTIAL_CHILD_FAILURE",
            "provider":"koalaapi","base_url":"https://koalaapi.com/v1","transport":"proxy10808",
            "workers":workers,"documents_per_worker":documents,"provider_env_checks":checks,
            "before":states,"after":after,"child_returncodes":codes,"elapsed_seconds":round(time.time()-started,3),
            "api_key_recorded":False,"frozen_inputs_modified":False})
        return 0 if all(code==0 for code in codes) else 2
    finally:
        # Workers observe STOP only between requests; wait for their normal
        # ledger commit instead of sending SIGKILL into an in-flight SSE call.
        if stopping:
            deadline=time.time()+360
            for child in children:
                remaining=max(0,deadline-time.time())
                try: child.wait(timeout=remaining)
                except subprocess.TimeoutExpired: child.terminate()
        for handle in handles: handle.close()
        if stop.exists(): stop.unlink()


def main() -> None:
    parser=argparse.ArgumentParser();parser.add_argument("phase",choices=("validate-env","dry-run","run-wave"))
    parser.add_argument("--config",type=Path,default=DEFAULT_CONFIG);parser.add_argument("--workers",type=int,default=32)
    parser.add_argument("--documents-per-worker",type=int,default=4);args=parser.parse_args()
    if not 1<=args.workers<=64: raise SystemExit("workers must be in [1,64]")
    if not 1<=args.documents_per_worker<=25: raise SystemExit("documents-per-worker must be in [1,25]")
    value=dry_run(args.config,args.workers,args.documents_per_worker)
    if args.phase in {"validate-env","dry-run"}: print(json.dumps(value,ensure_ascii=False,indent=2));return
    raise SystemExit(run_wave(args.config,args.workers,args.documents_per_worker))


if __name__=="__main__": main()
