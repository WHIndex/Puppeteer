#!/usr/bin/env python3
"""Harmless systemd handover fixture: one main process and one sleep child."""
from __future__ import annotations

import argparse
import json
import os
import subprocess
import time
from pathlib import Path


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--state", type=Path, required=True)
    args = parser.parse_args()
    child = subprocess.Popen(["/usr/bin/sleep", "300"], start_new_session=True)
    rows = []
    if args.state.exists():
        try:
            rows = json.loads(args.state.read_text())
        except Exception:
            rows = []
    rows.append({"main_pid": os.getpid(), "child_pid": child.pid, "started": time.time()})
    args.state.write_text(json.dumps(rows) + "\n")
    while True:
        time.sleep(1)


if __name__ == "__main__":
    main()
