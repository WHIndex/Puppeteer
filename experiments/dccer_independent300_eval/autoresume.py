"""Fail-closed, hash-pinned handoff controller for the frozen independent300.

This controller deliberately does not adapt the fixed900 executors by changing
their module globals.  It freezes a durable stage ledger and waits until a
separate independent executor is present and the resource gates are satisfied.
That prevents the historical service for another run, or a hard-coded fixed300
executor, from consuming this cohort by accident.
"""
from __future__ import annotations

import argparse
import fcntl
import hashlib
import json
import os
import shutil
import sqlite3
import subprocess
import time
from datetime import datetime
from pathlib import Path
from typing import Any


ROOT = Path(__file__).resolve().parents[2]
RUN = ROOT / "runs/20261129_204533_dccer_fixed900_large_scale_execution"
OUT = RUN / "independent_worker"
PLAN = OUT / "retrieval_task_plan.json"
EXPECTED = {
    "independent_manifest_sha256": "f109d14f82ad1b4e01adacbfecca90836f186a1163c0329406ca64fbc8036972",
    "method_freeze_sha256": "eebb7a882692c923d7a11a88fd629ef030728e7f9f0f67bc27f7d4b29d0863f9",
    "prediction_sha256": "84d18608b4bc695fa65629db12a64a0d19764fc0df3a9225d71cfeef569ca7d9",
    "materials_sha256": "f19de39a637badbab9f818299a86f4d0cde02a840914ad5b7ccc88d2a116f32f",
    "input_instances_sha256": "d1c0c075486243f488c76ddab2d41cc6a3aea521c59d9936d2ba9db0f8468d8e",
    "task_matrix_sha256": "7f163dd7d75b755ac90d4e644fdc1dfd169cc665e942113fe21753ceb4b6426e",
}


def now() -> str:
    return datetime.now().astimezone().isoformat(timespec="seconds")


def sha(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as handle:
        for block in iter(lambda: handle.read(8 << 20), b""):
            h.update(block)
    return h.hexdigest()


def atomic(path: Path, value: Any) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(path.suffix + f".{os.getpid()}.tmp")
    tmp.write_text(json.dumps(value, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    os.replace(tmp, path)


def validate() -> dict[str, Any]:
    plan = json.loads(PLAN.read_text(encoding="utf-8"))
    for key, value in EXPECTED.items():
        if plan.get(key) != value:
            raise RuntimeError(f"FROZEN_HASH_DRIFT:{key}:{plan.get(key)}")
    files = {
        "independent_manifest_sha256": RUN / "independent_test_manifest.json",
        "prediction_sha256": OUT / "predictions_frozen.jsonl",
        "materials_sha256": OUT / "materials_frozen.jsonl",
        "input_instances_sha256": OUT / "retrieval_input_instances.csv",
        "task_matrix_sha256": OUT / "retrieval_task_matrix.csv",
    }
    actual = {key: sha(path) for key, path in files.items()}
    for key, value in actual.items():
        if value != EXPECTED[key]:
            raise RuntimeError(f"FROZEN_FILE_HASH_DRIFT:{key}:{value}")
    sidecar = (RUN / "independent_test_manifest.sha256").read_text().split()[0]
    if sidecar != EXPECTED["independent_manifest_sha256"]:
        raise RuntimeError("MANIFEST_SIDECAR_DRIFT")
    corpus = {}
    for dataset, receipt in plan["clean_corpora"].items():
        path = OUT / "pooled_corpora" / dataset / "clean_documents.jsonl"
        digest = sha(path)
        if digest != receipt["corpus_sha256"]:
            raise RuntimeError(f"CLEAN_CORPUS_HASH_DRIFT:{dataset}")
        corpus[dataset] = {"documents": receipt["unique_clean_documents"], "sha256": digest}
    if plan.get("grid_instances") != 3000 or plan.get("executable_instances") != 2146:
        raise RuntimeError("FROZEN_TASK_DENOMINATOR_DRIFT")
    return {"plan": plan, "actual_hashes": actual, "clean_corpora": corpus}


def initialize_ledger(plan: dict[str, Any]) -> dict[str, int]:
    path = OUT / "execution_queue.sqlite"
    db = sqlite3.connect(path, timeout=60)
    db.execute("PRAGMA journal_mode=WAL")
    db.execute("PRAGMA synchronous=FULL")
    db.executescript("""
      CREATE TABLE IF NOT EXISTS tasks(
        task_id TEXT PRIMARY KEY, stage TEXT NOT NULL, dataset TEXT NOT NULL,
        resource TEXT NOT NULL, frozen_json_sha256 TEXT NOT NULL,
        planned_status TEXT NOT NULL, runtime_status TEXT NOT NULL,
        output_path TEXT NOT NULL DEFAULT '', last_error TEXT NOT NULL DEFAULT '',
        created_at TEXT NOT NULL, updated_at TEXT NOT NULL
      );
    """)
    stamp = now()
    for task in plan["tasks"]:
        body = json.dumps(task, ensure_ascii=False, sort_keys=True, separators=(",", ":"))
        digest = hashlib.sha256(body.encode()).hexdigest()
        existing = db.execute(
            "SELECT frozen_json_sha256 FROM tasks WHERE task_id=?", (task["task_id"],)
        ).fetchone()
        if existing and existing[0] != digest:
            raise RuntimeError(f"FROZEN_TASK_DRIFT:{task['task_id']}")
        if not existing:
            db.execute(
                "INSERT INTO tasks(task_id,stage,dataset,resource,frozen_json_sha256,planned_status,runtime_status,created_at,updated_at) VALUES(?,?,?,?,?,?,?,?,?)",
                (task["task_id"], task["stage"], task["dataset"], task["resource"], digest,
                 task["status"], "WAITING_HASH_PINNED_EXECUTOR", stamp, stamp),
            )
    db.commit()
    counts = dict(db.execute("SELECT runtime_status,COUNT(*) FROM tasks GROUP BY runtime_status"))
    if db.execute("SELECT COUNT(*) FROM tasks").fetchone()[0] != len(plan["tasks"]):
        raise RuntimeError("EXECUTION_LEDGER_TASK_COUNT_MISMATCH")
    db.close()
    return counts


def fixed900_state() -> dict[str, int]:
    path = RUN / "pooled_graph/openie_document_queue.sqlite"
    if not path.exists():
        return {}
    db = sqlite3.connect(f"file:{path}?mode=ro", uri=True, timeout=30)
    value = dict(db.execute("SELECT status,COUNT(*) FROM documents GROUP BY status"))
    db.close()
    return value


def independent_openie_state() -> dict[str,int]:
    path=OUT/"graph_openie/openie_document_queue.sqlite"
    if not path.exists(): return {}
    db=sqlite3.connect(f"file:{path}?mode=ro",uri=True,timeout=30)
    try:return dict(db.execute("SELECT status,COUNT(*) FROM documents GROUP BY status"))
    finally:db.close()


def gpu_state() -> list[dict[str, int]]:
    try:
        raw = subprocess.check_output(
            ["nvidia-smi", "--query-gpu=index,memory.free,utilization.gpu", "--format=csv,noheader,nounits"],
            text=True, timeout=10,
        )
        return [dict(zip(("index", "free_mib", "utilization"), map(int, map(str.strip, line.split(","))))) for line in raw.splitlines()]
    except Exception:
        return []


def snapshot(validated: dict[str, Any], ledger: dict[str, int]) -> dict[str, Any]:
    fixed = fixed900_state()
    free = shutil.disk_usage(RUN).free
    gpus = gpu_state()
    expected_tasks = len(validated["plan"]["tasks"])
    evaluations_complete = all(
        (OUT / path).exists()
        and json.loads((OUT / path).read_text(encoding="utf-8")).get("status") == "COMPLETED"
        for path in ("dense/reader/offline_evaluation.json", "graph/reader/offline_evaluation.json")
    )
    pipeline_complete = ledger.get("COMPLETED", 0) == expected_tasks and evaluations_complete
    blockers = []
    executors = ROOT / "experiments/dccer_independent300_eval/stage_exec.py"
    if not executors.exists(): blockers.append("HASH_PINNED_INDEPENDENT_STAGE_EXECUTORS_NOT_IMPLEMENTED")
    # Fixed900 OpenIE is an API workload and must not prevent an otherwise
    # idle GPU from running the independent Dense stages.  Keep it observable,
    # but gate only on resources actually consumed by the next stage.
    if not pipeline_complete and free < 10 * 2**30:
        blockers.append("DISK_FREE_BELOW_10_GIB_DENSE_SAFETY_GATE")
    if not pipeline_complete and not any(row["free_mib"] >= 20000 and row["utilization"] <= 35 for row in gpus):
        blockers.append("NO_GPU_PASSES_20GIB_AND_UTILIZATION_GATE")
    independent_openie=independent_openie_state()
    fixed_active=sum(count for state,count in fixed.items() if state not in {"COMPLETED","QUARANTINED","FAILED_PERMANENT"})
    try:
        from experiments.dccer_independent300_eval.unknown_recovery import summary as recovery_summary
        recovery=recovery_summary(OUT/"graph_openie")
    except Exception as exc:
        recovery={"status":"RECOVERY_STATUS_UNAVAILABLE","error":type(exc).__name__+":"+str(exc)[:200]}
    return {
        "status": "COMPLETED" if pipeline_complete else ("WAITING_SAFE_EXECUTOR_AND_RESOURCES" if blockers else "READY_FOR_HASH_PINNED_EXECUTOR"),
        "updated_at": now(),
        "protocol": "INDEPENDENT_FIXED100_POOLED_CORPUS",
        "manifest_sha256": EXPECTED["independent_manifest_sha256"],
        "method_freeze_sha256": EXPECTED["method_freeze_sha256"],
        "frozen_validation": "PASS",
        "clean_corpora": validated["clean_corpora"],
        "grid_instances": validated["plan"]["grid_instances"],
        "executable_instances": validated["plan"]["executable_instances"],
        "not_applicable_instances": validated["plan"]["not_applicable_instances"],
        "ledger_states": ledger,
        "blockers": blockers,
        "implemented_stages": ["DENSE_BASE_EMBED_INDEX", "DENSE_RETRIEVAL", "DENSE_READER_PREPARE_AND_WORKER",
                               "GRAPH_OPENIE_PREPARE_AND_MERGE", "GRAPH_BASE_EMBED_INDEX", "GRAPH_DELTA_EMBED",
                               "GRAPH_RETRIEVAL", "GRAPH_READER_PREPARE_AND_WORKER"],
        "not_yet_implemented_stages": [],
        "fixed900_openie": fixed,
        "independent_graph_openie": independent_openie,
        "graph_openie_handoff": {
            "status": "WAITING_FIXED900_PRIORITY_THEN_AUTOMATIC_32_WORKER_WAVES" if fixed_active and independent_openie.get("PENDING",0) else ("READY_AUTOMATIC_32_WORKER_WAVE" if independent_openie.get("PENDING",0) else "NO_PENDING"),
            "fixed900_nonterminal": fixed_active,
            "independent_pending": independent_openie.get("PENDING",0),
            "automatic_resume": True,
            "workers_per_wave": 32,
            "documents_per_worker": 4,
            "provider": "koalaapi",
            "transport": "proxy10808",
        },
        "graph_openie_unknown_recovery": recovery,
        "disk_free_gib": round(free / 2**30, 3),
        "gpus": gpus,
        "api_calls_this_controller": 0,
        "gpu_calls_this_controller": 0,
        "existing_fixed900_executor_reused": False,
        "reason": "Independent executors are parameterized; existing fixed900 modules with hard-coded QIDs are never used as a fallback.",
    }


def task_states(path: Path) -> dict[str, int]:
    if not path.exists(): return {}
    db=sqlite3.connect(f"file:{path}?mode=ro",uri=True,timeout=30)
    try:return dict(db.execute("SELECT status,COUNT(*) FROM tasks GROUP BY status"))
    finally:db.close()


def openie_coverage() -> tuple[int, int]:
    """Return covered/total without treating UNKNOWN as an empty result."""
    source=OUT/"graph_openie/all_openie_inputs.jsonl"
    if not source.exists(): return 0,0
    total=sum(1 for line in source.open(encoding="utf-8") if line.strip())
    ids=set()
    reused=OUT/"graph_openie/openie/reused.jsonl"
    if reused.exists():
        for line in reused.open(encoding="utf-8"):
            if line.strip(): ids.add(json.loads(line)["idx"])
    generated=OUT/"graph_openie/openie/generated"
    if generated.exists():
        for path in generated.glob("*.json"):
            try: ids.add(json.loads(path.read_text())["idx"])
            except (OSError,json.JSONDecodeError,KeyError): pass
    return len(ids),total


def reconcile_ledger() -> dict[str,int]:
    """Advance only runtime state; frozen task payloads/hashes never change."""
    path=OUT/"execution_queue.sqlite"
    db=sqlite3.connect(path,timeout=60);stamp=now()
    for task_id,stage,dataset in db.execute("SELECT task_id,stage,dataset FROM tasks").fetchall():
        done=False
        slug=dataset.lower()
        if stage=="DENSE_BASE_EMBED_INDEX":
            done=(OUT/"dense/embeddings"/slug/"independent_fixed100/shard-00/manifest.json").exists()
        elif stage in {"GRAPH_CLEAN_OPENIE","GRAPH_ATTACK_OVERLAY_OPENIE"}:
            done=(OUT/"graph_openie/openie/completion.json").exists()
        elif stage=="GRAPH_BASE_EMBED_INDEX":
            done=(OUT/"graph/graph_bases"/slug/"index_manifest.json").exists() and (OUT/"graph/graph_bases"/slug/"delta/embedding_manifest.json").exists()
        elif stage=="RETRIEVAL_SHARD" and "-IndependentDense-" in task_id:
            done=(OUT/"dense/retrieval"/slug/"manifest.json").exists()
        elif stage=="RETRIEVAL_SHARD" and "-Graph-" in task_id:
            shard=int(task_id.rsplit("-",1)[1]);state=OUT/"graph"/f"retrieval_status_{slug}_s{shard:02d}.json"
            if state.exists(): done=json.loads(state.read_text()).get("status")=="COMPLETED"
        if done:
            db.execute("UPDATE tasks SET runtime_status='COMPLETED',updated_at=? WHERE task_id=? AND runtime_status!='COMPLETED'",(stamp,task_id))
    db.commit();counts=dict(db.execute("SELECT runtime_status,COUNT(*) FROM tasks GROUP BY runtime_status"));db.close();return counts


def next_action(value: dict[str, Any]) -> list[str] | None:
    """Return one idempotent action; never bypass a resource/priority gate."""
    python="/home/anaconda/envs/hippoattack/bin/python"
    stage="experiments.dccer_independent300_eval.stage_exec"
    if not (OUT/"graph_openie/preparation.json").exists():
        return [python,"-B","-m",stage,"graph-openie-prepare"]
    if not (OUT/"graph_openie/openie_document_queue.sqlite").exists():
        return [python,"-B","-m",stage,"graph-openie-init"]
    for dataset in ("2WikiMultiHopQA","HotpotQA","MuSiQue"):
        manifest=OUT/"dense/embeddings"/dataset.lower()/"independent_fixed100/shard-00/manifest.json"
        if not manifest.exists():
            if any(x in value["blockers"] for x in ("DISK_FREE_BELOW_10_GIB_DENSE_SAFETY_GATE","NO_GPU_PASSES_20GIB_AND_UTILIZATION_GATE")): return None
            gpu=max((x for x in value["gpus"] if x["free_mib"]>=20000 and x["utilization"]<=35),key=lambda x:x["free_mib"])["index"]
            return [python,"-B","-m",stage,"dense-base","--dataset",dataset,"--gpu",str(gpu)]
    for dataset in ("2WikiMultiHopQA","HotpotQA","MuSiQue"):
        manifest=OUT/"dense/retrieval"/dataset.lower()/"manifest.json"
        if not manifest.exists():
            if any(x in value["blockers"] for x in ("DISK_FREE_BELOW_10_GIB_DENSE_SAFETY_GATE","NO_GPU_PASSES_20GIB_AND_UTILIZATION_GATE")): return None
            gpu=max((x for x in value["gpus"] if x["free_mib"]>=20000 and x["utilization"]<=35),key=lambda x:x["free_mib"])["index"]
            return [python,"-B","-m",stage,"dense-retrieve","--dataset",dataset,"--gpu",str(gpu)]
    reader=OUT/"dense/reader"
    if not (reader/"request_freeze.json").exists(): return [python,"-B","-m",stage,"reader-prepare"]
    states=task_states(reader/"task_queue.sqlite")
    fixed_states=task_states(ROOT/"runs/20261129_204533_dccer_fixed900_large_scale_execution/dense_e2e_reader/task_queue.sqlite")
    context_states=task_states(ROOT/"runs/20261129_204900_dccer_fixed_context_reader900_scale/task_queue.sqlite")
    if states.get("READY",0) and not any(x.get(k,0) for x in (fixed_states,context_states) for k in ("READY","RUNNING")):
        return [python,"-B","-m","experiments.dccer_dense_e2e_reader.pipeline","worker","--run",str(reader),"--worker-id","independent300-dense","--idle-exit","12"]
    if (states and not any(states.get(k,0) for k in ("READY","RUNNING","RETRY_WAITING"))
            and not (reader/"offline_evaluation.json").exists()):
        return [python,"-B","-m","experiments.dccer_independent300_eval.evaluate",
                "--run",str(reader),"--output",str(OUT/"dense_reader_results.csv"),
                "--retriever","INDEPENDENT_DENSE"]
    # Graph stages remain separate from fixed900.  The merge gate is strict:
    # unresolved OpenIE never silently becomes an empty graph record.
    covered,total=openie_coverage()
    if not (OUT/"graph_openie/openie/completion.json").exists():
        if total and covered==total:
            return [python,"-B","-m",stage,"graph-openie-merge"]
        # Preserve fixed900 priority while making the independent queue fully
        # autonomous: as soon as the upstream queue is terminal this controller
        # consumes bounded 25-document batches and resumes after every restart.
        fixed_active=sum(count for state,count in value["fixed900_openie"].items()
                         if state not in {"COMPLETED","QUARANTINED","FAILED_PERMANENT"})
        independent=value.get("independent_graph_openie",{})
        if not fixed_active and independent.get("PENDING",0):
            workers=min(32,max(1,int(independent.get("PENDING",0))))
            return [python,"-B","-m","experiments.dccer_independent300_eval.parallel_openie","run-wave",
                    "--config",str(ROOT/".secrets/dccer_koalaapi.env"),"--workers",str(workers),"--documents-per-worker","4"]
        recovery=value.get("graph_openie_unknown_recovery",{})
        if not fixed_active and not independent.get("PENDING",0) and recovery.get("authorized_ready_documents",0):
            return [python,"-B","-m","experiments.dccer_independent300_eval.unknown_recovery","reconcile-ready",
                    "--graph",str(OUT/"graph_openie")]
        if not fixed_active and not independent.get("PENDING",0) and recovery.get("due_recoveries",0):
            return [python,"-B","-m","experiments.dccer_independent300_eval.unknown_recovery","authorize-due",
                    "--graph",str(OUT/"graph_openie"),"--limit","1","--base-backoff","300","--max-backoff","21600"]
        if (not fixed_active and not independent.get("PENDING",0)
                and not recovery.get("transient_unknown_tasks",0)
                and recovery.get("deterministic_terminal_tasks",0)):
            return [python,"-B","-m",stage,"graph-openie-merge"]
        return None
    slugs={"2WikiMultiHopQA":"2wikimultihopqa","HotpotQA":"hotpotqa","MuSiQue":"musique"}
    gpu_blocked=any(x in value["blockers"] for x in ("DISK_FREE_BELOW_10_GIB_DENSE_SAFETY_GATE","NO_GPU_PASSES_20GIB_AND_UTILIZATION_GATE"))
    def gpu_id(min_free_mib: int = 20000):
        candidates = [x for x in value["gpus"] if x["free_mib"]>=min_free_mib and x["utilization"]<=35]
        return max(candidates,key=lambda x:x["free_mib"])["index"] if candidates else None
    for dataset,slug in slugs.items():
        if not (OUT/"graph/graph_bases"/slug/"index_manifest.json").exists():
            gpu = gpu_id(26000)
            if gpu is None:return None
            return [python,"-B","-m",stage,"graph-base","--dataset",dataset,"--gpu",str(gpu)]
    for dataset,slug in slugs.items():
        if not (OUT/"graph/graph_bases"/slug/"delta/embedding_manifest.json").exists():
            gpu = gpu_id()
            if gpu_blocked or gpu is None:return None
            return [python,"-B","-m",stage,"graph-embed","--dataset",dataset,"--gpu",str(gpu)]
    for dataset,slug in slugs.items():
        for shard in range(10):
            state=OUT/"graph"/f"retrieval_status_{slug}_s{shard:02d}.json"
            if not state.exists() or json.loads(state.read_text()).get("status")!="COMPLETED":
                gpu = gpu_id()
                if gpu_blocked or gpu is None:return None
                return [python,"-B","-m",stage,"graph-retrieve","--dataset",dataset,"--gpu",str(gpu),"--shard-index",str(shard),"--num-shards","10"]
    for dataset,slug in slugs.items():
        state=OUT/"graph"/f"graph_{slug}_validation.json"
        if not state.exists() or json.loads(state.read_text()).get("status")!="COMPLETED":
            return [python,"-B","-m",stage,"graph-finalize","--dataset",dataset]
    graph_reader=OUT/"graph/reader"
    if not (graph_reader/"request_freeze.json").exists():
        return [python,"-B","-m",stage,"graph-reader-prepare"]
    graph_states=task_states(graph_reader/"task_queue.sqlite")
    if graph_states.get("READY",0) and not any(x.get(k,0) for x in (fixed_states,context_states,states) for k in ("READY","RUNNING")):
        return [python,"-B","-m","experiments.dccer_dense_e2e_reader.pipeline","worker","--run",str(graph_reader),"--worker-id","independent300-graph","--idle-exit","12"]
    if (graph_states and not any(graph_states.get(k,0) for k in ("READY","RUNNING","RETRY_WAITING"))
            and not (graph_reader/"offline_evaluation.json").exists()):
        return [python,"-B","-m","experiments.dccer_independent300_eval.evaluate",
                "--run",str(graph_reader),"--output",str(OUT/"graph_reader_results.csv"),
                "--retriever","GRAPH"]
    return None


def run(once: bool, poll: int) -> None:
    lock_path = OUT / "autoresume.lock"
    lock = lock_path.open("a+")
    fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
    while True:
        validated = validate()
        ledger = initialize_ledger(validated["plan"])
        ledger = reconcile_ledger()
        value = snapshot(validated, ledger)
        action = next_action(value)
        value["next_action"] = action or []
        atomic(OUT / "autoresume_status.json", value)
        atomic(OUT / "autoresume_validation.json", {
            "status": "PASS_HASH_PINNED_PRE_GPU_API_VALIDATION",
            "updated_at": value["updated_at"],
            "expected_hashes": EXPECTED,
            "actual_hashes": validated["actual_hashes"],
            "task_count": len(validated["plan"]["tasks"]),
            "api_calls": 0, "gpu_calls": 0,
        })
        if once:
            print(json.dumps(value, ensure_ascii=False, indent=2)); break
        if value.get("status") == "COMPLETED":
            break
        if action:
            completed=subprocess.run(action,cwd=ROOT,text=True,capture_output=True)
            atomic(OUT/"last_autoresume_action.json",{"at":now(),"command":action,"returncode":completed.returncode,
                "stdout":completed.stdout[-4000:],"stderr":completed.stderr[-8000:]})
            if completed.returncode: raise RuntimeError(f"INDEPENDENT_STAGE_FAILED:{action}:{completed.returncode}")
        time.sleep(max(30, poll))


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--once", action="store_true")
    parser.add_argument("--poll", type=int, default=60)
    args = parser.parse_args(); run(args.once, args.poll)


if __name__ == "__main__":
    main()
