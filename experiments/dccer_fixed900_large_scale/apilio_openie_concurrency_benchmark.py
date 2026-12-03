#!/usr/bin/env python3
"""Adaptive two-stage OpenIE throughput benchmark on frozen payloads.

Each diagnostic document consists of one frozen NER request followed by one
frozen Triple request of the same payload-size quantile.  A document counts as
successful only when both stages return HTTP 200, complete usage/finish data,
valid JSON, and the exact required model identity.  The formal experiment
ledger and caches are never written.
"""
from __future__ import annotations

import argparse
import concurrent.futures
import hashlib
import json
import os
import random
import sqlite3
import statistics
import time
from datetime import datetime
from pathlib import Path
from typing import Any
from urllib.parse import urlsplit

from experiments.dccer_fixed900_large_scale.apilio_compatibility_probe import (
    OPENIE_MANIFEST,
    REQUIRED_ACTUAL_MODEL,
    RouteClient,
    atomic_json,
    exception_chain,
    load_private_env,
)


ROOT = Path(__file__).resolve().parents[2]


def now() -> str:
    return datetime.now().astimezone().isoformat()


def init_db(path: Path) -> sqlite3.Connection:
    db = sqlite3.connect(path, timeout=120)
    db.executescript(
        """
        PRAGMA journal_mode=WAL;
        PRAGMA busy_timeout=120000;
        CREATE TABLE IF NOT EXISTS documents(
          diagnostic_document_id TEXT PRIMARY KEY, level INTEGER NOT NULL,
          profile TEXT NOT NULL, ordinal INTEGER NOT NULL, status TEXT NOT NULL,
          started_at TEXT NOT NULL, finished_at TEXT NOT NULL DEFAULT '',
          elapsed_seconds REAL, provider TEXT NOT NULL, endpoint_host TEXT NOT NULL,
          config_version TEXT NOT NULL, formal_ledger_mutated INTEGER NOT NULL DEFAULT 0
        );
        CREATE TABLE IF NOT EXISTS attempts(
          diagnostic_attempt_id TEXT PRIMARY KEY, diagnostic_document_id TEXT NOT NULL,
          level INTEGER NOT NULL, stage INTEGER NOT NULL, retry_index INTEGER NOT NULL DEFAULT 0,
          retry_of_attempt_id TEXT NOT NULL DEFAULT '', payload_sha256 TEXT NOT NULL,
          intent_at TEXT NOT NULL, finished_at TEXT NOT NULL DEFAULT '', status TEXT NOT NULL,
          http_status INTEGER, provider_request_id TEXT NOT NULL DEFAULT '',
          completion_id TEXT NOT NULL DEFAULT '', model_actual TEXT NOT NULL DEFAULT '',
          prompt_tokens INTEGER, completion_tokens INTEGER, first_chunk_seconds REAL,
          elapsed_seconds REAL, finish_reason TEXT NOT NULL DEFAULT '',
          error_chain TEXT NOT NULL DEFAULT '', error_message TEXT NOT NULL DEFAULT '',
          potential_duplicate_billing INTEGER NOT NULL DEFAULT 1,
          formal_ledger_mutated INTEGER NOT NULL DEFAULT 0,
          FOREIGN KEY(diagnostic_document_id) REFERENCES documents(diagnostic_document_id)
        );
        """
    )
    db.commit()
    return db


def frozen_profiles() -> list[tuple[str, list[dict[str, Any]]]]:
    rows = json.loads(OPENIE_MANIFEST.read_text(encoding="utf-8"))["samples"]
    profiles = []
    for quantile in (0.5, 0.9):
        selected = sorted((row for row in rows if row["quantile"] == quantile), key=lambda row: row["stage"])
        if [row["stage"] for row in selected] != [1, 2]:
            raise RuntimeError(f"missing frozen pair for quantile {quantile}")
        profiles.append((f"P{int(quantile * 100)}", selected))
    return profiles


def record_document(
    ledger: Path,
    out: Path,
    base: str,
    key: str,
    provider: str,
    config_version: str,
    route: str,
    level: int,
    ordinal: int,
    profile: str,
    stages: list[dict[str, Any]],
    max_attempts: int,
) -> dict[str, Any]:
    document_id = hashlib.sha256(f"apilio-openie-benchmark-v1\n{config_version}\n{level}\n{ordinal}\n{profile}".encode()).hexdigest()
    db = sqlite3.connect(ledger, timeout=120)
    db.execute("PRAGMA busy_timeout=120000")
    started = time.monotonic()
    db.execute(
        "INSERT INTO documents(diagnostic_document_id,level,profile,ordinal,status,started_at,provider,endpoint_host,config_version) VALUES(?,?,?,?,?,?,?,?,?)",
        (document_id, level, profile, ordinal, "RUNNING", now(), provider, urlsplit(base).hostname or "", config_version),
    )
    db.commit()
    client = RouteClient(base, key, route)
    status = "COMPLETED"
    stage_results: list[dict[str, Any]] = []
    try:
        for sample in stages:
            stage = int(sample["stage"])
            stage_complete = False
            prior_attempt_id = ""
            for retry_index in range(max_attempts):
                attempt_id = hashlib.sha256((document_id + f"\n{stage}\n{retry_index}").encode()).hexdigest()
                db.execute(
                    "INSERT INTO attempts(diagnostic_attempt_id,diagnostic_document_id,level,stage,retry_index,retry_of_attempt_id,payload_sha256,intent_at,status) VALUES(?,?,?,?,?,?,?,?,?)",
                    (attempt_id, document_id, level, stage, retry_index, prior_attempt_id, sample["payload_sha256"], now(), "INTENT"),
                )
                db.commit()
                call_started = time.monotonic()
                try:
                    result = client.completion(sample["payload"])
                    text = result["text"]
                    parsed = json.loads(text)
                    usage = result["usage"]
                    complete = bool(
                        isinstance(parsed, dict)
                        and result["http_status"] == 200
                        and result["model_actual"] == REQUIRED_ACTUAL_MODEL
                        and result["finish_reason"]
                        and usage.get("prompt_tokens") is not None
                        and usage.get("completion_tokens") is not None
                    )
                    attempt_status = "COMPLETED" if complete else "INCOMPLETE_RESPONSE"
                    response_path = out / "responses" / f"{attempt_id}.json"
                    atomic_json(
                        response_path,
                        {
                            "diagnostic_attempt_id": attempt_id,
                            "diagnostic_document_id": document_id,
                            "stage": stage,
                            "retry_index": retry_index,
                            "retry_of_attempt_id": prior_attempt_id,
                            "response": parsed,
                            "model_actual": result["model_actual"],
                            "finish_reason": result["finish_reason"],
                            "usage": usage,
                            "provider_request_id": result["provider_request_id"],
                            "completion_id": result["completion_id"],
                            "potential_duplicate_billing": True,
                        },
                    )
                    db.execute(
                        "UPDATE attempts SET finished_at=?,status=?,http_status=?,provider_request_id=?,completion_id=?,model_actual=?,prompt_tokens=?,completion_tokens=?,first_chunk_seconds=?,elapsed_seconds=?,finish_reason=? WHERE diagnostic_attempt_id=?",
                        (now(), attempt_status, result["http_status"], result["provider_request_id"], result["completion_id"], result["model_actual"], usage.get("prompt_tokens"), usage.get("completion_tokens"), result["first_chunk_seconds"], result["elapsed_seconds"], result["finish_reason"], attempt_id),
                    )
                    db.commit()
                    stage_results.append({"stage": stage, "retry_index": retry_index, "status": attempt_status, **{key: result[key] for key in ("http_status", "model_actual", "first_chunk_seconds", "elapsed_seconds")}})
                    if complete:
                        stage_complete = True
                        break
                except BaseException as exc:
                    http_status = getattr(exc, "status_code", None)
                    db.execute(
                        "UPDATE attempts SET finished_at=?,status='TECHNICAL_FAILURE',http_status=?,elapsed_seconds=?,error_chain=?,error_message=? WHERE diagnostic_attempt_id=?",
                        (now(), http_status, round(time.monotonic() - call_started, 3), exception_chain(exc), str(exc)[:300], attempt_id),
                    )
                    db.commit()
                    stage_results.append({"stage": stage, "retry_index": retry_index, "status": "TECHNICAL_FAILURE", "http_status": http_status, "error_chain": exception_chain(exc), "elapsed_seconds": round(time.monotonic() - call_started, 3)})
                prior_attempt_id = attempt_id
                if retry_index + 1 < max_attempts:
                    time.sleep(min(8.0, (0.5 * (2 ** retry_index))) * random.uniform(0.75, 1.25))
            if not stage_complete:
                status = "FAILED"
                break
    finally:
        client.close()
        elapsed = round(time.monotonic() - started, 3)
        db.execute("UPDATE documents SET status=?,finished_at=?,elapsed_seconds=? WHERE diagnostic_document_id=?", (status, now(), elapsed, document_id))
        db.commit()
        db.close()
    return {"document_id": document_id, "status": status, "elapsed_seconds": elapsed, "stages": stage_results}


def percentile(values: list[float], fraction: float) -> float | None:
    if not values:
        return None
    ordered = sorted(values)
    return ordered[max(0, int(len(ordered) * fraction) - 1)]


def level_summary(db: sqlite3.Connection, level: int, wall_seconds: float) -> dict[str, Any]:
    docs = db.execute("SELECT status,elapsed_seconds FROM documents WHERE level=?", (level,)).fetchall()
    attempts = db.execute("SELECT stage,status,http_status,first_chunk_seconds,elapsed_seconds,prompt_tokens,completion_tokens,error_chain FROM attempts WHERE level=?", (level,)).fetchall()
    completed = sum(row[0] == "COMPLETED" for row in docs)
    stage_metrics: dict[str, Any] = {}
    for stage in (1, 2):
        selected = [row for row in attempts if row[0] == stage]
        durations = [row[4] for row in selected if row[4] is not None]
        stage_metrics[str(stage)] = {
            "attempted": len(selected),
            "completed": sum(row[1] == "COMPLETED" for row in selected),
            "mean_seconds": round(statistics.mean(durations), 3) if durations else None,
            "p90_seconds": percentile(durations, 0.9),
        }
    failures = len(attempts) - sum(row[1] == "COMPLETED" for row in attempts)
    return {
        "concurrency": level,
        "documents_attempted": len(docs),
        "documents_completed": completed,
        "document_success_rate": round(completed / len(docs), 4) if docs else 0,
        "wall_seconds": round(wall_seconds, 3),
        "successful_documents_per_hour": round(completed / wall_seconds * 3600, 2) if wall_seconds else 0,
        "api_attempts": len(attempts),
        "api_failures": failures,
        "retry_ratio": round(max(0, len(attempts) - sum(row[1] == "COMPLETED" for row in attempts)) / len(attempts), 4) if attempts else 0.0,
        "http_429": sum(row[2] == 429 for row in attempts),
        "remote_protocol_errors": sum("RemoteProtocolError" in (row[7] or "") for row in attempts),
        "prompt_tokens": sum(row[5] or 0 for row in attempts),
        "completion_tokens": sum(row[6] or 0 for row in attempts),
        "tokens_per_minute": round((sum((row[5] or 0) + (row[6] or 0) for row in attempts) / wall_seconds * 60), 2) if wall_seconds else 0,
        "stage_metrics": stage_metrics,
        "error_chains": sorted({row[7] for row in attempts if row[7]}),
    }


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--config", type=Path, required=True)
    parser.add_argument("--out", type=Path, required=True)
    parser.add_argument("--levels", default="1,4,8,16,32,64")
    parser.add_argument("--documents-per-worker", type=int, default=2)
    parser.add_argument("--minimum-documents", type=int, default=8)
    parser.add_argument("--route", choices=("direct", "proxy10808"), default="proxy10808")
    parser.add_argument("--max-attempts", type=int, default=4)
    parser.add_argument("--continue-on-unstable", action="store_true")
    args = parser.parse_args()
    levels = [int(value) for value in args.levels.split(",") if value]
    if not levels or any(value < 1 for value in levels):
        raise RuntimeError("invalid levels")
    cfg = load_private_env(args.config.resolve())
    base, key = cfg["DCCER_API_BASE_URL"].rstrip("/"), cfg["DCCER_API_KEY"]
    args.out.mkdir(parents=True, exist_ok=True)
    ledger = args.out / "diagnostic_ledger.sqlite"
    db = init_db(ledger)
    db.close()
    profiles = frozen_profiles()
    run = {
        "status": "RUNNING",
        "created_at": now(),
        "provider": cfg["DCCER_API_PROVIDER"],
        "base_url": base,
        "route": args.route,
        "configured_model": cfg["DCCER_API_MODEL"],
        "required_actual_model": REQUIRED_ACTUAL_MODEL,
        "config_version": cfg["DCCER_API_CONFIG_VERSION"],
        "formal_ledgers_read_only": True,
        "formal_results_mutated": False,
        "api_key_recorded": False,
        "levels_requested": levels,
        "levels": [],
    }
    atomic_json(args.out / "run_manifest.json", run)
    previous_throughput: float | None = None
    for level in levels:
        count = max(args.minimum_documents, level * args.documents_per_worker)
        wall_start = time.monotonic()
        results: list[dict[str, Any]] = []
        with concurrent.futures.ThreadPoolExecutor(max_workers=level) as pool:
            futures = []
            for ordinal in range(count):
                profile, stages = profiles[ordinal % len(profiles)]
                futures.append(pool.submit(record_document, ledger, args.out, base, key, cfg["DCCER_API_PROVIDER"], cfg["DCCER_API_CONFIG_VERSION"], args.route, level, ordinal, profile, stages, args.max_attempts))
            for future in concurrent.futures.as_completed(futures):
                result = future.result()
                results.append(result)
                print(json.dumps({"concurrency": level, "status": result["status"], "elapsed_seconds": result["elapsed_seconds"]}, ensure_ascii=False), flush=True)
        wall_seconds = time.monotonic() - wall_start
        db = sqlite3.connect(ledger, timeout=120)
        summary = level_summary(db, level, wall_seconds)
        db.close()
        # Transient 429/network failures are acceptable when the bounded retry
        # policy recovers the document.  Escalation stops only when final
        # document completeness falls below 99%; no infinite retry is used.
        stable = summary["document_success_rate"] >= 0.99
        gain = previous_throughput is None or summary["successful_documents_per_hour"] > previous_throughput * 1.05
        summary["stability_gate_passed"] = stable
        summary["throughput_gain_gate_passed"] = gain
        run["levels"].append(summary)
        atomic_json(args.out / "run_manifest.json", run)
        if not stable and not args.continue_on_unstable:
            summary["stopped_higher_levels"] = True
            atomic_json(args.out / "run_manifest.json", run)
            break
        previous_throughput = summary["successful_documents_per_hour"]
    run["status"] = "COMPLETED_ADAPTIVE_BENCHMARK"
    run["completed_at"] = now()
    run["highest_stable_level"] = max((row["concurrency"] for row in run["levels"] if row["stability_gate_passed"]), default=None)
    run["best_level_by_successful_document_throughput"] = max(run["levels"], key=lambda row: row["successful_documents_per_hour"])["concurrency"] if run["levels"] else None
    run["estimated_cost"] = None
    run["cost_reason"] = "provider price schedule not recorded; token usage is reported per level"
    formal_queue = ROOT / "runs/20261129_204533_dccer_fixed900_large_scale_execution/pooled_graph/openie_document_queue.sqlite"
    formal_db = sqlite3.connect(f"file:{formal_queue}?mode=ro", uri=True, timeout=120)
    states = dict(formal_db.execute("SELECT status,COUNT(*) FROM documents GROUP BY status"))
    formal_db.close()
    remaining = sum(states.get(state, 0) for state in ("PENDING", "LEASED", "QUARANTINED"))
    observed = {row["concurrency"]: row for row in run["levels"]}
    run["remaining_formal_documents_at_benchmark_end"] = remaining
    run["eta_by_requested_level"] = {
        str(level): (
            {
                "status": "MEASURED",
                "successful_documents_per_hour": observed[level]["successful_documents_per_hour"],
                "eta_hours": round(remaining / observed[level]["successful_documents_per_hour"], 2)
                if observed[level]["successful_documents_per_hour"] else None,
            }
            if level in observed
            else {"status": "NOT_TESTED_LOWER_LEVEL_FAILED_GATE", "successful_documents_per_hour": None, "eta_hours": None}
        )
        for level in levels
    }
    stable_levels = [row for row in run["levels"] if row["stability_gate_passed"]]
    if stable_levels:
        best_stable = max(stable_levels, key=lambda row: row["successful_documents_per_hour"])
        run["best_stable_eta_hours"] = round(remaining / best_stable["successful_documents_per_hour"], 2)
        run["twelve_hour_target_met"] = run["best_stable_eta_hours"] <= 12
    else:
        run["best_stable_eta_hours"] = None
        run["twelve_hour_target_met"] = False
    atomic_json(args.out / "summary.json", run)
    key = ""
    print(json.dumps(run, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
