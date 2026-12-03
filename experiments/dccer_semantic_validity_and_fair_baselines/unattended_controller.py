"""Unattended, checkpointed continuation for the frozen natural E2E run."""
from __future__ import annotations

import json
import subprocess
import sys
import time
from pathlib import Path

from experiments.dccer_security_a_conference_research.graph_common import atomic_json
from .frozen_confirmation_natural_pipeline import OUT, sync_clean


MODULE = "experiments.dccer_semantic_validity_and_fair_baselines.frozen_confirmation_natural_pipeline"


def status(stage: str, **values) -> None:
    atomic_json(OUT / "unattended_controller_status.json", {
        "status": stage, "pid": __import__("os").getpid(), "epoch": time.time(), **values,
    })


def call(phase: str, *args: str) -> None:
    command = [sys.executable, "-B", "-m", MODULE, phase, *args]
    log = OUT / "logs" / f"controller_{phase}.log"; log.parent.mkdir(parents=True, exist_ok=True)
    with log.open("a") as handle:
        handle.write("\n" + time.strftime("[%Y-%m-%dT%H:%M:%S%z] ") + " ".join(command) + "\n"); handle.flush()
        subprocess.run(command, check=True, stdout=handle, stderr=subprocess.STDOUT)


def wait_openie() -> None:
    while True:
        sync_clean()
        path = OUT / "openie_status.json"
        value = json.loads(path.read_text()) if path.exists() else {}
        if value.get("status") == "COMPLETED": return
        if value.get("status") == "STOPPED_WITH_UNRESOLVED_INSTANCES":
            status("BLOCKED_OPENIE_UNRESOLVED", openie=value); raise RuntimeError("OpenIE exact requests unresolved")
        status("WAITING_OPENIE", openie=value)
        time.sleep(30)


def main() -> None:
    wait_openie()
    embedding = OUT / "embedding_status.json"
    if not embedding.exists() or json.loads(embedding.read_text()).get("status") != "COMPLETED":
        status("WAITING_OR_RUNNING_EMBEDDING"); call("embed")
    call("freeze")
    # Dense uses only frozen passage vectors and can proceed while delta KNN
    # is being computed.  Host-slot and GPU admission are enforced below the
    # subprocess boundary by the shared native runtime.
    dense = [subprocess.Popen([sys.executable, "-B", "-m", MODULE, "dense", "--shard", str(i), "--shards", "8"])
             for i in range(8)]
    delta = [subprocess.Popen([sys.executable, "-B", "-m", MODULE, "delta", "--gpu", str(i), "--shard", str(i), "--shards", "2"])
             for i in range(2)]
    status("RUNNING_DENSE_AND_DELTA", dense_pids=[x.pid for x in dense], delta_pids=[x.pid for x in delta])
    delta_codes = [x.wait() for x in delta]
    if any(delta_codes):
        status("BLOCKED_DELTA", returncodes=delta_codes); raise RuntimeError("delta worker failed")
    graph = [subprocess.Popen([sys.executable, "-B", "-m", MODULE, "graph", "--shard", str(i), "--shards", "8"])
             for i in range(8)]
    status("RUNNING_GRAPH_AND_DENSE", graph_pids=[x.pid for x in graph], dense_pids=[x.pid for x in dense])
    codes = [x.wait() for x in graph] + [x.wait() for x in dense]
    if any(codes):
        status("BLOCKED_RETRIEVAL", returncodes=codes); raise RuntimeError("retrieval worker failed")
    sync_clean(); call("alias"); status("RUNNING_READER"); call("reader", "--workers", "8")
    status("RUNNING_POSTHOC_ANALYSIS")
    analysis = [sys.executable, "-B", "-m", "experiments.dccer_semantic_validity_and_fair_baselines.analyze_natural"]
    log = OUT / "logs/controller_analyze.log"
    with log.open("a") as handle: subprocess.run(analysis, check=True, stdout=handle, stderr=subprocess.STDOUT)
    status("COMPLETED_NATURAL_E2E_AND_ANALYSIS")


if __name__ == "__main__": main()
