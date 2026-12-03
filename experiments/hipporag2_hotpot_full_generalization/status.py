#!/usr/bin/env python3
"""Compact status view for HotpotQA preparation and GPU shards."""
from __future__ import annotations

import argparse
import json
import os
from pathlib import Path


def read_json(path: Path):
    try:
        return json.loads(path.read_text())
    except (OSError, ValueError):
        return None


def alive(pid: int) -> bool:
    try:
        os.kill(pid, 0)
        return True
    except (OSError, ValueError):
        return False


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("run", type=Path)
    parser.add_argument("--write", action="store_true")
    args = parser.parse_args()
    run = args.run.resolve()
    pids = []
    for path in sorted((run / "pids").glob("*.pid")) if (run / "pids").exists() else []:
        try:
            pid = int(path.read_text().strip())
        except (OSError, ValueError):
            pid = -1
        pids.append({"name": path.stem, "pid": pid, "alive": alive(pid) if pid > 0 else False})
    stages = []
    for path in sorted(run.glob("stage_status_*.json")):
        value = read_json(path)
        stages.append({"file": path.name, "status": value})
    native = []
    for path in sorted(run.glob("native_qa_status_*.json")):
        value = read_json(path)
        native.append({"file": path.name, "status": value})
    prepared = read_json(run / "preparation_status.json") or read_json(run / "manifest.json")
    result = {
        "run": str(run),
        "exists": run.exists(),
        "preparation": prepared,
        "resources": read_json(run / "resource_status.json"),
        "processes": pids,
        "stage_statuses": stages,
        "native_qa_statuses": native,
        "stop_requested": (run / "STOP_REQUESTED").exists(),
    }
    if args.write:
        target = run / "status_snapshot.json"
        pending = target.with_suffix(".json.pending")
        pending.write_text(json.dumps(result, ensure_ascii=False, indent=2) + "\n")
        os.replace(pending, target)
    print(json.dumps(result, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()

