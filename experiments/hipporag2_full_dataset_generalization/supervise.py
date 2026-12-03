#!/usr/bin/env python3
"""Bounded recovery of this run's stopped services; no model calls."""
from __future__ import annotations

import json
import os
import shutil
import subprocess
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
RUN = ROOT / "runs/20261120_105508_hipporag2_full_dataset_generalization"
CODE = ROOT / "experiments/hipporag2_full_dataset_generalization"


def read(path):
    try:
        return json.loads(path.read_text())
    except (OSError, ValueError):
        return {}


def plan():
    tasks = []
    for dataset in ("2wiki", "musique"):
        tasks += [
            (f"hippoattack-full-{dataset}-openie-20261120", RUN / "openie" / dataset / "status.json",
             "EXTRACTION_PASS_COMPLETE", [str(CODE / "run_openie.sh"), dataset]),
            (f"hippoattack-full-{dataset}-queries-20261120", RUN / "query_cache" / dataset / "status.json",
             "COMPLETE", [str(CODE / "run_queries.sh"), dataset]),
        ]
        for condition in ("truth_restatement", "alternate_relation"):
            short = condition.split("_")[0]
            tasks.append((f"hippoattack-full-{dataset}-{short}-openie-20261120",
                RUN / "updates" / dataset / condition / "openie/status.json",
                "EXTRACTION_PASS_COMPLETE", [str(CODE / "run_update_openie.sh"), dataset, condition]))
        tasks.append((f"hippoattack-full-{dataset}-facts-20261120",
            RUN / "preencoded_vectors" / dataset / "state.json", "COMPLETE",
            [str(CODE / "run_facts.sh"), dataset]))
        tasks.append((f"hippoattack-full-{dataset}-pipeline-20261120",
            RUN / "analysis" / dataset / "validation.json", "COMPLETE",
            [str(CODE / "run_full_pipeline.sh"), dataset]))
        if read(RUN / "clean_indexes" / dataset / "index_manifest.json").get("status") == "COMPLETED":
            tasks.append((f"hippoattack-full-{dataset}-truth-update-20261120",
                RUN / f"native_qa_status_truth_restatement_{dataset}_IndependentDense.json",
                "COMPLETE", [str(CODE / "run_parallel_update.sh"), dataset,
                             "truth_restatement", "0" if dataset == "musique" else "1"]))
    return tasks


def active(unit):
    return subprocess.run(["systemctl", "--user", "is-active", "--quiet", unit],
                          check=False).returncode == 0


def completed_pipeline_milestones(dataset):
    """Count durable stages so restart limits apply to one stalled stage."""
    completed = 0
    for condition in ("clean", "truth_restatement", "alternate_relation"):
        index = read(RUN / f"{condition}_indexes" / dataset / "index_manifest.json")
        completed += index.get("status") == "COMPLETED"
        for retriever in ("Graph", "IndependentDense"):
            qa = read(RUN / f"native_qa_status_{condition}_{dataset}_{retriever}.json")
            completed += qa.get("phase") in ("COMPLETE", "COMPLETE_WITH_TECHNICAL_FAILURES")
    return completed


def supervise_once():
    path = RUN / "supervisor_state.json"
    state = read(path)
    state.setdefault("services", {})
    if (RUN / "STOP_REQUESTED").exists():
        state["status"] = "SAFE_PAUSE_REQUESTED"
    elif shutil.disk_usage(RUN).free < 4 * 1024 ** 3:
        state["status"] = "BLOCKED_DISK_RESERVE"
    elif read(RUN / "validation.json").get("status") == "FULL_NATIVE_EVALUATION_FINISHED":
        state["status"] = "FULL_EVALUATION_FINISHED"
    else:
        state["status"] = "MONITORING"
        current = time.time()
        for unit, receipt, expected, command in plan():
            phase = read(receipt).get("phase")
            if (receipt.name == "validation.json" or receipt.name.startswith("native_qa_status_")) and phase in ("COMPLETE", "COMPLETE_WITH_TECHNICAL_FAILURES"):
                continue
            if phase == expected or phase in ("PAUSED", "PAUSED_DISK", "PAUSED_UPSTREAM") or active(unit):
                continue
            row = state["services"].setdefault(unit, {"restarts": 0, "last_attempt_epoch": 0})
            if "-pipeline-" in unit:
                dataset = "2wiki" if "-2wiki-" in unit else "musique"
                progress = completed_pipeline_milestones(dataset)
                if progress > row.get("last_progress", -1):
                    row.update(restarts=0, last_progress=progress,
                               status="PROGRESS_ADVANCED_RESTART_BUDGET_RESET")
            if row["restarts"] >= 3:
                row["status"] = "BLOCKED_RESTART_LIMIT"
                state["status"] = "BLOCKED_SERVICE_RESTART_LIMIT"
                continue
            if current - row["last_attempt_epoch"] < 300:
                continue
            if phase == "FAILED" and "facts" in unit:
                row["status"] = "BLOCKED_FACT_VECTOR_FAILURE"
                state["status"] = "BLOCKED_SERVICE_FAILURE"
                continue
            result = subprocess.run(["systemd-run", "--user", f"--unit={unit}", "--collect",
                                     "/bin/bash", *command], capture_output=True, text=True, check=False)
            row.update(restarts=row["restarts"] + 1, last_attempt_epoch=current,
                       last_phase=phase, launch_exit_code=result.returncode,
                       status="RESTART_REQUESTED" if result.returncode == 0 else "RESTART_LAUNCH_FAILED")
            print("SERVICE_RECOVERY", unit, phase, row["status"], row["restarts"], flush=True)
    state["updated_epoch"] = time.time()
    pending = path.with_suffix(".json.pending")
    pending.write_text(json.dumps(state, ensure_ascii=False, indent=2) + "\n")
    os.replace(pending, path)
    return state


if __name__ == "__main__":
    print(json.dumps(supervise_once(), ensure_ascii=False), flush=True)
