#!/usr/bin/env python3
"""Read-only dual-provider throughput monitor for the fixed900 OpenIE queue."""
from __future__ import annotations

import argparse
import json
import os
import sqlite3
import statistics
import subprocess
import time
from datetime import datetime
from pathlib import Path
from typing import Any


SERVICES = {
    "key77_primary": "hippoattack-dccer-fixed900-pooled-openie-proxy1-streamfix-v3-20261129.service",
    "key77_secondary": "hippoattack-dccer-fixed900-pooled-openie-extra1-20261130.service",
    "apilio_primary": "hippoattack-dccer-fixed900-pooled-openie-apilio1-20261130.service",
}


def now() -> str:
    return datetime.now().astimezone().isoformat()


def atomic_json(path: Path, value: Any) -> None:
    temporary = path.with_suffix(path.suffix + f".{os.getpid()}.tmp")
    temporary.write_text(json.dumps(value, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    os.replace(temporary, path)


def percentile(values: list[float], fraction: float) -> float | None:
    if not values:
        return None
    ordered = sorted(values)
    return ordered[max(0, int(len(ordered) * fraction) - 1)]


def service_state(unit: str) -> str:
    result = subprocess.run(
        ["systemctl", "--user", "is-active", unit],
        text=True,
        stdout=subprocess.PIPE,
        stderr=subprocess.DEVNULL,
        check=False,
    )
    return result.stdout.strip() or "unknown"


def provider_service_states() -> dict[str, str]:
    states = {name: service_state(unit) for name, unit in SERVICES.items()}
    result = subprocess.run(
        ["systemctl", "--user", "list-units", "--type=service", "--all", "--no-legend", "hippoattack-dccer-fixed900-pooled-openie-koala@*.service"],
        text=True,
        stdout=subprocess.PIPE,
        stderr=subprocess.DEVNULL,
        check=False,
    )
    for line in result.stdout.splitlines():
        fields = line.split()
        if fields:
            states[fields[0]] = service_state(fields[0])
    return states


def snapshot(graph: Path, deployment: dict[str, Any]) -> dict[str, Any]:
    start = deployment["deployed_at"]
    started = datetime.fromisoformat(start)
    elapsed_hours = max((datetime.now().astimezone() - started).total_seconds() / 3600, 1 / 3600)
    ledger = sqlite3.connect(f"file:{graph / 'api_requests.sqlite'}?mode=ro", uri=True, timeout=120)
    queue = sqlite3.connect(f"file:{graph / 'openie_document_queue.sqlite'}?mode=ro", uri=True, timeout=120)
    provider_rows = queue.execute(
        "SELECT provider,health_state,consecutive_failures,next_allowed_at,last_http_status,"
        "completed_documents,failed_documents,updated_at FROM provider_health ORDER BY provider"
    ).fetchall()
    providers: dict[str, Any] = {}
    for provider, health, failures, next_allowed, last_http, completed_docs, failed_docs, updated in provider_rows:
        attempts = ledger.execute(
            "SELECT status,http_status,elapsed_seconds,prompt_tokens,completion_tokens,retry_of_attempt_id,error_type "
            "FROM attempts WHERE provider=? AND intent_at>=?",
            (provider, start),
        ).fetchall()
        durations = [row[2] for row in attempts if row[2] is not None]
        completed_requests = sum(row[0] == "COMPLETED" for row in attempts)
        providers[provider] = {
            "health_state": health,
            "consecutive_failures": failures,
            "cooldown_seconds": round(max(0, float(next_allowed or 0) - time.time()), 1),
            "last_http_status": last_http,
            "completed_documents": completed_docs,
            "failed_documents": failed_docs,
            "successful_documents_per_hour": round(completed_docs / elapsed_hours, 2),
            "api_attempts": len(attempts),
            "completed_requests": completed_requests,
            "request_success_rate": round(completed_requests / len(attempts), 4) if attempts else None,
            "http_429": sum(row[1] == 429 for row in attempts),
            "no_http_unknown": sum(row[0] == "UNKNOWN" and row[1] is None for row in attempts),
            "retries": sum(row[5] is not None for row in attempts),
            "p50_seconds": round(statistics.median(durations), 3) if durations else None,
            "p90_seconds": percentile(durations, 0.9),
            "prompt_tokens": sum(row[3] or 0 for row in attempts),
            "completion_tokens": sum(row[4] or 0 for row in attempts),
            "tokens_per_minute": round(sum((row[3] or 0) + (row[4] or 0) for row in attempts) / elapsed_hours / 60, 2),
            "estimated_cost": None,
            "cost_reason": "provider price schedule not recorded in the experiment",
            "error_types": sorted({row[6] for row in attempts if row[6]}),
            "updated_at": updated,
        }
    counts = dict(queue.execute("SELECT status,COUNT(*) FROM documents GROUP BY status"))
    combined_docs = sum(row["completed_documents"] for row in providers.values())
    combined_rate = combined_docs / elapsed_hours
    remaining = sum(counts.get(state, 0) for state in ("PENDING", "LEASED", "QUARANTINED"))
    result = {
        "status": "RUNNING_DUAL_PROVIDER",
        "updated_at": now(),
        "deployed_at": start,
        "elapsed_hours": round(elapsed_hours, 4),
        "formal_inputs_frozen": True,
        "services": provider_service_states(),
        "queue": counts,
        "providers": providers,
        "combined_completed_documents": combined_docs,
        "combined_successful_documents_per_hour": round(combined_rate, 2),
        "legacy_single_provider_reference_documents_per_hour": deployment["legacy_reference_documents_per_hour"],
        "throughput_multiplier_vs_legacy_reference": round(combined_rate / deployment["legacy_reference_documents_per_hour"], 3) if combined_rate else 0,
        "remaining_documents_including_quarantine": remaining,
        "eta_hours_at_observed_rate": round(remaining / combined_rate, 2) if combined_rate else None,
        "reader_provider_policy": "KEY77_ONLY_NO_PROVIDER_MIXING",
    }
    ledger.close()
    queue.close()
    return result


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--graph", type=Path, required=True)
    parser.add_argument("--deployment", type=Path, required=True)
    parser.add_argument("--loop-seconds", type=int, default=0)
    args = parser.parse_args()
    graph, deployment_path = args.graph.resolve(), args.deployment.resolve()
    while True:
        deployment = json.loads(deployment_path.read_text(encoding="utf-8"))
        result = snapshot(graph, deployment)
        atomic_json(graph / "dual_provider_runtime_status.json", result)
        print(json.dumps(result, ensure_ascii=False), flush=True)
        if args.loop_seconds <= 0:
            break
        time.sleep(args.loop_seconds)


if __name__ == "__main__":
    main()
