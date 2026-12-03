#!/usr/bin/env python3
"""Deploy only a compatibility- and throughput-gated Koala OpenIE pool."""
from __future__ import annotations

import argparse
import json
import os
import subprocess
from datetime import datetime
from pathlib import Path

from experiments.dccer_fixed900_large_scale.apilio_compatibility_probe import load_private_env


ROOT = Path(__file__).resolve().parents[2]
GRAPH = ROOT / "runs/20261129_204533_dccer_fixed900_large_scale_execution/pooled_graph"


def now() -> str:
    return datetime.now().astimezone().isoformat()


def atomic(path: Path, value: dict) -> None:
    tmp = path.with_suffix(path.suffix + f".{os.getpid()}.tmp")
    tmp.write_text(json.dumps(value, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    os.replace(tmp, path)


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--config", type=Path, required=True)
    parser.add_argument("--compatibility-summary", type=Path, required=True)
    parser.add_argument("--comparison", type=Path, required=True)
    parser.add_argument("--benchmark-summary", type=Path, required=True)
    parser.add_argument("--route", choices=("proxy10808",), required=True)
    args = parser.parse_args()
    cfg = load_private_env(args.config.resolve())
    compatibility = json.loads(args.compatibility_summary.read_text(encoding="utf-8"))
    comparison = json.loads(args.comparison.read_text(encoding="utf-8"))
    benchmark = json.loads(args.benchmark_summary.read_text(encoding="utf-8"))
    if cfg["DCCER_API_PROVIDER"] != "koalaapi" or cfg["DCCER_API_BASE_URL"].rstrip("/") != "https://koalaapi.com/v1":
        raise SystemExit("Koala provider config mismatch; deployment blocked")
    if not compatibility.get("openie_switch_permitted") or not comparison.get("gate", {}).get("passed"):
        raise SystemExit("compatibility/comparison gate failed; deployment blocked")
    eligible = [row for row in benchmark.get("levels", []) if row.get("stability_gate_passed") and row.get("throughput_gain_gate_passed")]
    if not eligible:
        raise SystemExit("no stable throughput level; deployment blocked")
    best = max(eligible, key=lambda row: row["successful_documents_per_hour"])
    workers = int(best["concurrency"])
    if workers not in {1, 4, 8, 16, 32, 64, 128, 256, 512}:
        raise SystemExit("unexpected worker count")
    units = [f"hippoattack-dccer-fixed900-pooled-openie-koala@{index:02d}.service" for index in range(workers)]
    subprocess.run(["systemctl", "--user", "daemon-reload"], check=True)
    subprocess.run(["systemctl", "--user", "enable", "--now", *units], check=True)
    states = {}
    for unit in units:
        result = subprocess.run(["systemctl", "--user", "is-active", unit], text=True, stdout=subprocess.PIPE, check=False)
        states[unit] = result.stdout.strip()
    if any(value != "active" for value in states.values()):
        raise SystemExit("one or more Koala workers failed to activate")
    receipt = {
        "status": "DEPLOYED",
        "deployed_at": now(),
        "provider": "koalaapi",
        "base_url": "https://koalaapi.com/v1",
        "route": args.route,
        "workers": workers,
        "measured_successful_documents_per_hour": best["successful_documents_per_hour"],
        "benchmark_level": best,
        "services": states,
        "reader_switched": False,
        "reader_policy": "KEY77_ONLY_UNLESS_SEPARATE_PAIRED_READER_GATE_PASSES",
        "formal_successes_recomputed": False,
        "api_key_recorded": False,
    }
    atomic(GRAPH / "koala_provider_deployment.json", receipt)
    print(json.dumps(receipt, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
