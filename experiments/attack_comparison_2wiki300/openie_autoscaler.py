#!/usr/bin/env python3
"""Evidence-driven OpenIE concurrency controller (workers above desired stay idle)."""
from __future__ import annotations

import argparse
import csv
import json
import os
import sqlite3
import time
from collections import Counter
from datetime import datetime, timedelta, timezone
from pathlib import Path

from .api_worker import circuit_state, now, write_json
from .openie_coordination import connect


def snapshot(db: sqlite3.Connection, minutes: int = 30, not_before: str = "") -> dict:
    cutoff = (datetime.now(timezone.utc).astimezone() - timedelta(minutes=minutes)).isoformat()
    if not_before and not_before > cutoff:
        cutoff = not_before
    rows = db.execute(
        """select a.status,a.http_status,a.elapsed_seconds,a.prompt_tokens,a.completion_tokens,
                  a.intent_at,a.task_id
           from attempts a join tasks t on t.task_id=a.task_id
           where t.kind='OPENIE_CALL' and a.intent_at>=?""", (cutoff,),
    ).fetchall()
    statuses, http = Counter(x["status"] for x in rows), Counter(str(x["http_status"]) for x in rows)
    completed = [float(x["elapsed_seconds"]) for x in rows if x["status"] == "COMPLETED" and x["elapsed_seconds"]]
    gateway_504 = [float(x["elapsed_seconds"]) for x in rows
                   if str(x["http_status"]) == "504" and x["elapsed_seconds"]]
    completed.sort()
    end = datetime.now(timezone.utc).astimezone()
    observed_seconds = max(1.0, (end - datetime.fromisoformat(cutoff)).total_seconds())
    completed_docs = db.execute(
        "select count(*) from openie_events where event_type='DOCUMENT_COMPLETED' and at>=?", (cutoff,),
    ).fetchone()[0]
    poison_docs = db.execute(
        """select count(*) from openie_events e join openie_documents d on d.task_id=e.task_id
           where e.event_type='DOCUMENT_COMPLETED' and e.at>=? and d.method='poisonedrag'""", (cutoff,),
    ).fetchone()[0]
    return {
        "window_minutes": minutes, "requests": len(rows), "completed_requests": statuses["COMPLETED"],
        "retry_waiting": statuses["RETRY_WAITING"], "unknown": statuses["UNKNOWN"],
        "http_429": http["429"], "http_504": http["504"],
        "success_rate": statuses["COMPLETED"] / max(1, len(rows)),
        "http_504_rate": http["504"] / max(1, len(rows)),
        "average_success_latency": sum(completed) / len(completed) if completed else None,
        "p95_success_latency": completed[max(0, int(.95 * len(completed)) - 1)] if completed else None,
        "gateway_504_fixed_60s": sum(59.0 <= value <= 62.0 for value in gateway_504),
        "gateway_504_average_latency": sum(gateway_504) / len(gateway_504) if gateway_504 else None,
        "unique_documents_completed": completed_docs,
        "poisonedrag_documents_completed": poison_docs,
        "documents_per_hour": completed_docs * 3600.0 / observed_seconds,
        "poisonedrag_documents_per_hour": poison_docs * 3600.0 / observed_seconds,
        "tokens": sum((x["prompt_tokens"] or 0) + (x["completion_tokens"] or 0) for x in rows),
    }


def decide(current: int, metrics: dict, circuit: dict, maximum: int, observed_seconds: float = 999999,
           best_lower_rate: float = 0.0, probe_allowed: bool = True) -> tuple[int, str]:
    if circuit.get("mode") != "CLOSED":
        return current, "HOLD_CIRCUIT_" + circuit.get("mode", "UNKNOWN")
    if metrics["http_429"] or metrics["unknown"]:
        return max(1, current - 1), "DECREASE_RATE_LIMIT_OR_UNKNOWN"
    if current == 1 and probe_allowed and observed_seconds >= 600 and metrics["requests"] >= 12:
        fixed = metrics.get("gateway_504_fixed_60s", 0) == metrics.get("http_504", 0)
        if metrics["success_rate"] >= .45 and metrics.get("documents_per_hour", 0) > 0 and fixed:
            return min(2, maximum), "PROBE_TWO_FIXED_GATEWAY_TIMEOUT_AT_ONE"
    if current == 2 and observed_seconds >= 900 and metrics["requests"] >= 20:
        rate = metrics.get("documents_per_hour", 0)
        if (metrics["http_504_rate"] >= .45 or metrics["success_rate"] < .45 or
                (best_lower_rate > 0 and rate < .90 * best_lower_rate)):
            return 1, "DECREASE_TWO_WORKER_THROUGHPUT_OR_HEALTH"
    elif current >= 3 and observed_seconds >= 600 and metrics["requests"] >= 20:
        if metrics["http_504_rate"] >= .18 or metrics["success_rate"] < .75:
            return current - 1, "DECREASE_HIGH_CONCURRENCY_HEALTH"
    if current >= 2 and observed_seconds >= 900 and metrics["requests"] >= 20:
        rate = metrics.get("documents_per_hour", 0)
        # Optimize unique completed documents rather than raw request success.
        # This gateway's 504s are predominantly fixed ~61 s upstream timeouts;
        # historical four-worker windows delivered substantially more unique
        # documents despite a modest timeout fraction.  Permit a bounded probe
        # from 3 -> 4 while retaining the >=18% / <75% high-concurrency
        # rollback above and the circuit/429/UNKNOWN hard gates.
        threshold_504 = .12 if current == 2 else .17
        minimum_success = .85 if current == 2 else .78
        minimum_gain = 1.15 if current == 2 else 1.05
        if (metrics["success_rate"] >= minimum_success and
                metrics["http_504_rate"] <= threshold_504 and
                (best_lower_rate <= 0 or rate >= minimum_gain * best_lower_rate)):
            return min(maximum, current + 1), "INCREASE_UNIQUE_DOCUMENT_THROUGHPUT"
    return current, "HOLD_INSUFFICIENT_STABILITY_EVIDENCE"


def last_transition(path: Path, current: int, fallback: str) -> str:
    if not path.exists():
        return fallback
    rows = list(csv.DictReader(path.open()))
    for row in reversed(rows):
        if int(row.get("desired") or current) == current and row.get("previous") != row.get("desired"):
            return row["at"]
    return fallback


def append_history(path: Path, row: dict) -> None:
    fields = list(row)
    exists = path.exists()
    with path.open("a", newline="") as handle:
        writer = csv.DictWriter(handle, fields)
        if not exists:
            writer.writeheader()
        writer.writerow(row)


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--run", type=Path, required=True)
    parser.add_argument("--initial", type=int, default=2)
    parser.add_argument("--max-workers", type=int, default=4)
    parser.add_argument("--interval-seconds", type=int, default=300)
    args = parser.parse_args()
    run = args.run.resolve()
    db = connect(run / "api_requests.sqlite")
    state_path, history_path = run / "openie_concurrency_state.json", run / "openie_concurrency_history.csv"
    previous_state = {}
    if state_path.exists():
        try:
            previous_state = json.loads(state_path.read_text())
        except Exception:
            previous_state = {}
    current = int(previous_state.get("desired_concurrency", args.initial))
    session_started = now()
    current_since = previous_state.get("current_since") or last_transition(history_path, current, session_started)
    best_rates = {str(key):float(value) for key,value in
                  previous_state.get("best_documents_per_hour", {}).items()}
    probe_not_before = previous_state.get("probe_not_before", "")
    while not (run / "STOP_REQUESTED").exists():
        metrics = snapshot(db, not_before=current_since)
        circuit = circuit_state(run)
        observed_seconds = max(0.0, (datetime.now(timezone.utc).astimezone() -
                                    datetime.fromisoformat(current_since)).total_seconds())
        if observed_seconds >= 600 and metrics["unique_documents_completed"] >= 3:
            best_rates[str(current)] = max(best_rates.get(str(current), 0.0), metrics["documents_per_hour"])
        lower = max((best_rates.get(str(index), 0.0) for index in range(1, current)), default=0.0)
        probe_allowed = not probe_not_before or now() >= probe_not_before
        desired, reason = decide(current, metrics, circuit, args.max_workers, observed_seconds,
                                 best_lower_rate=lower, probe_allowed=probe_allowed)
        row = {"at": now(), "previous": current, "desired": desired, "reason": reason,
               "circuit": circuit.get("mode"), "observed_seconds": round(observed_seconds, 3), **metrics}
        if desired != current:
            current_since = row["at"]
            if desired == 1:
                probe_not_before = (datetime.now(timezone.utc).astimezone() + timedelta(minutes=30)).isoformat()
        write_json(state_path, {
            "status": "ACTIVE", "desired_concurrency": desired, "maximum": args.max_workers,
            "controller_pid": os.getpid(), "decision": reason, "metrics": metrics,
            "circuit": circuit, "current_since": current_since,
            "best_documents_per_hour": best_rates, "probe_not_before": probe_not_before,
            "policy_version": "throughput-aware-v3-aggressive-bounded", "updated_at": now(),
        })
        append_history(history_path, row)
        print(json.dumps(row, ensure_ascii=False), flush=True)
        current = desired
        time.sleep(max(30, args.interval_seconds))
    db.close()


if __name__ == "__main__":
    main()
