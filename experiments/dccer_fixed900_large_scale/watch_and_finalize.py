from __future__ import annotations

import argparse
import csv
import hashlib
import json
import os
import shutil
import sqlite3
import subprocess
import sys
import tempfile
import time
from datetime import datetime, timedelta
from pathlib import Path

from .initialize import ROOT, atomic_json, now_iso


PYTHON = Path("/home/anaconda/envs/hippoattack/bin/python")
FIXED_READER = ROOT / "runs/20261129_204900_dccer_fixed_context_reader900_scale"


def states(path: Path, table: str) -> dict[str, int]:
    if not path.exists():
        return {}
    db = sqlite3.connect(f"file:{path}?mode=ro", uri=True, timeout=30)
    try:
        return dict(db.execute(f"SELECT status,COUNT(*) FROM {table} GROUP BY status"))
    finally:
        db.close()


def terminal(value: dict[str, int]) -> bool:
    return bool(value) and not any(value.get(key, 0) for key in ("READY", "RUNNING", "PENDING", "LEASED", "HELD_LEDGER_RUNNING", "CACHE_IMPORTING"))


def atomic_copy(source: Path, destination: Path) -> None:
    if not source.exists():
        return
    destination.parent.mkdir(parents=True, exist_ok=True)
    fd, name = tempfile.mkstemp(dir=destination.parent, prefix=destination.name + ".")
    os.close(fd)
    tmp = Path(name)
    shutil.copyfile(source, tmp)
    os.replace(tmp, destination)


def sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for block in iter(lambda: handle.read(1 << 20), b""):
            digest.update(block)
    return digest.hexdigest()


def export_failures(out: Path, sources: list[tuple[str, Path, str]]) -> None:
    rows = []
    for label, db_path, table in sources:
        if not db_path.exists():
            continue
        db = sqlite3.connect(f"file:{db_path}?mode=ro", uri=True, timeout=30)
        db.row_factory = sqlite3.Row
        columns = {row[1] for row in db.execute(f"PRAGMA table_info({table})")}
        selected = [name for name in ("task_id", "document_id", "dataset", "qid", "condition", "status", "last_error", "updated_at") if name in columns]
        if selected and "status" in columns:
            for row in db.execute(
                f"SELECT {','.join(selected)} FROM {table} WHERE status IN ('UNKNOWN','QUARANTINED','FAILED_PERMANENT','FAILED_SCHEMA')"
            ):
                rows.append({"stage": label, **dict(row)})
        db.close()
    target = out / "failed_and_unknown_tasks.jsonl"
    fd, name = tempfile.mkstemp(dir=target.parent, prefix=target.name + ".")
    os.close(fd)
    tmp = Path(name)
    with tmp.open("w", encoding="utf-8") as fh:
        for row in rows:
            fh.write(json.dumps(row, ensure_ascii=False, sort_keys=True) + "\n")
    os.replace(tmp, target)


def export_api_ledger(out: Path, sources: list[tuple[str, Path]]) -> None:
    stages = {}
    for label, path in sources:
        if not path.exists():
            continue
        db = sqlite3.connect(f"file:{path}?mode=ro", uri=True, timeout=30)
        total = dict(db.execute("SELECT status,COUNT(*) FROM attempts GROUP BY status"))
        cutoff = (datetime.now().astimezone() - timedelta(minutes=30)).isoformat()
        recent = dict(db.execute("SELECT status,COUNT(*) FROM attempts WHERE finished_at>=? GROUP BY status", (cutoff,)))
        usage = db.execute(
            "SELECT COALESCE(SUM(prompt_tokens),0),COALESCE(SUM(completion_tokens),0) FROM attempts WHERE status='COMPLETED'"
        ).fetchone()
        models = dict(db.execute(
            "SELECT COALESCE(model_actual,''),COUNT(*) FROM attempts WHERE status='COMPLETED' GROUP BY model_actual"
        ))
        db.close()
        stages[label] = {
            "attempt_states": total, "last_30_minutes": recent,
            "prompt_tokens": usage[0], "completion_tokens": usage[1],
            "actual_models": models,
        }
    atomic_json(out / "api_call_ledger.json", {
        "status": "RUNNING", "updated_at": now_iso(), "endpoint": "https://api.key77qiqi.xyz/v1",
        "configured_model": "gpt-4o-mini", "temperature_reader": 0,
        "stages": stages, "contains_api_key": False, "unknown_auto_retry": False,
    })


def run_evaluator(reader_run: Path, result: Path) -> dict:
    receipt = reader_run / "offline_evaluation.json"
    if receipt.exists() and result.exists():
        try:
            prior = json.loads(receipt.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError):
            prior = {}
        current_states = states(reader_run / "task_queue.sqlite", "tasks")
        result_matches = bool(
            prior.get("result_sha256")
            and prior["result_sha256"] == sha256(result)
        )
        if (prior.get("evaluator_version") == "DCCER_READER_EVAL_V2_ITT_METADATA"
                and prior.get("queue_states") == current_states and result_matches):
            return {"status": "REUSED", "receipt": str(receipt), "result": str(result)}

        # A bounded recovery may turn UNKNOWN rows into durable outputs after
        # an earlier terminal snapshot.  Preserve that historical evaluation,
        # then rebuild from the now-frozen raw outputs instead of silently
        # serving stale UNKNOWN labels.
        stamp = datetime.now().astimezone().strftime("%Y%m%dT%H%M%S%z")
        archive = reader_run / "evaluation_history" / stamp
        archive.mkdir(parents=True, exist_ok=False)
        shutil.copy2(receipt, archive / receipt.name)
        shutil.copy2(result, archive / result.name)
        raw_freeze = reader_run / "raw_output_freeze_before_gold.json"
        if raw_freeze.exists():
            shutil.copy2(raw_freeze, archive / raw_freeze.name)
    command = [
        str(PYTHON), "-B", "-m", "experiments.dccer_fixed900_large_scale.evaluate_reader_outputs",
        "--run", str(reader_run), "--output", str(result),
    ]
    process = subprocess.run(command, cwd=ROOT, text=True, capture_output=True)
    return {
        "status": "COMPLETED" if process.returncode == 0 else "FAILED",
        "returncode": process.returncode,
        "stdout": process.stdout[-2000:],
        "stderr": process.stderr[-4000:],
        "stale_evaluation_archived": str(archive) if 'archive' in locals() else "",
    }


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--out", required=True, type=Path)
    parser.add_argument("--poll", type=int, default=60)
    args = parser.parse_args()
    out = args.out.resolve()
    dense_reader = out / "dense_e2e_reader"
    graph_reader = out / "graph_e2e_reader"
    semantic = out / "semantic_audit_worker_v2"
    graph = out / "pooled_graph"
    log_path = out / "watch_and_finalize_status.json"
    while not (out / "WATCH_AND_FINALIZE_STOP").exists():
        fixed_states = states(FIXED_READER / "task_queue.sqlite", "tasks")
        dense_states = states(dense_reader / "task_queue.sqlite", "tasks")
        graph_reader_states = states(graph_reader / "task_queue.sqlite", "tasks")
        semantic_states = states(semantic / "task_queue.sqlite", "tasks")
        graph_states = states(graph / "openie_document_queue.sqlite", "documents")
        graph_status = {}
        graph_status_path = graph / "graph_pipeline_status.json"
        if graph_status_path.exists():
            try:
                graph_status = json.loads(graph_status_path.read_text(encoding="utf-8"))
            except json.JSONDecodeError:
                pass

        # These labels are AI-only and remain available while the queue grows.
        atomic_copy(semantic / "fixed900_semantic_quality.csv", out / "fixed900_semantic_quality.csv")

        evaluations = {}
        if terminal(fixed_states):
            evaluations["fixed_context"] = run_evaluator(FIXED_READER, out / "fixed_context_reader_900.csv")
        if terminal(dense_states):
            evaluations["dense_e2e"] = run_evaluator(dense_reader, out / "dense_end_to_end_reader_results.csv")
        if terminal(graph_reader_states):
            evaluations["graph_e2e"] = run_evaluator(graph_reader, out / "graph_end_to_end_reader_results.csv")
        dense_result = out / "dense_end_to_end_reader_results.csv"
        graph_result = out / "graph_end_to_end_reader_results.csv"
        if dense_result.exists() and graph_result.exists():
            with dense_result.open(encoding="utf-8", newline="") as fh:
                combined = list(csv.DictReader(fh))
            with graph_result.open(encoding="utf-8", newline="") as fh:
                combined.extend(csv.DictReader(fh))
            target = out / "end_to_end_reader_results.csv"
            fd, name = tempfile.mkstemp(dir=target.parent, prefix=target.name + ".")
            os.close(fd)
            tmp = Path(name)
            with tmp.open("w", encoding="utf-8", newline="") as fh:
                writer = csv.DictWriter(fh, fieldnames=list(combined[0]))
                writer.writeheader()
                writer.writerows(combined)
            os.replace(tmp, target)

        export_failures(
            out,
            [
                ("FIXED_CONTEXT_READER", FIXED_READER / "task_queue.sqlite", "tasks"),
                ("DENSE_E2E_READER", dense_reader / "task_queue.sqlite", "tasks"),
                ("GRAPH_E2E_READER", graph_reader / "task_queue.sqlite", "tasks"),
                ("SEMANTIC_AI_REVIEW", semantic / "task_queue.sqlite", "tasks"),
                ("POOLED_GRAPH_OPENIE", graph / "openie_document_queue.sqlite", "documents"),
            ],
        )
        export_api_ledger(out, [
            ("FIXED_CONTEXT_READER", FIXED_READER / "api_requests.sqlite"),
            ("DENSE_E2E_READER", dense_reader / "api_requests.sqlite"),
            ("GRAPH_E2E_READER", graph_reader / "api_requests.sqlite"),
            ("SEMANTIC_AI_REVIEW", semantic / "api_requests.sqlite"),
            ("POOLED_GRAPH_OPENIE", graph / "api_requests.sqlite"),
        ])

        for module in (
            "experiments.dccer_fixed900_large_scale.summarize_current",
            "experiments.dccer_fixed900_large_scale.update_report",
        ):
            subprocess.run([str(PYTHON), "-B", "-m", module, "--out", str(out)], cwd=ROOT, check=False, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)

        payload = {
            "status": "COMPLETED" if terminal(fixed_states) and terminal(dense_states) and terminal(graph_reader_states) and graph_status.get("status") == "COMPLETED" else "RUNNING",
            "updated_at": now_iso(),
            "corpus_protocol": "FIXED300_POOLED_CORPUS",
            "fixed_context_reader": fixed_states,
            "dense_e2e_reader": dense_states,
            "graph_e2e_reader": graph_reader_states or {"WAITING_GRAPH_RETRIEVAL": 1},
            "semantic_ai_review_not_human": semantic_states,
            "pooled_graph_openie": graph_states,
            "pooled_graph_pipeline": graph_status.get("status", "RUNNING"),
            "evaluations": evaluations,
            "unknown_auto_retry": False,
        }
        atomic_json(log_path, payload)
        if payload["status"] == "COMPLETED":
            break
        time.sleep(max(15, args.poll))


if __name__ == "__main__":
    main()
