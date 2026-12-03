#!/usr/bin/env python3
"""Fail-closed offline preflight for the blocked DCCER four-arm protocol."""
from __future__ import annotations

import argparse
import json
from pathlib import Path


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--protocol", required=True, type=Path)
    args = parser.parse_args()
    value = json.loads(args.protocol.read_text(encoding="utf-8"))
    blockers = value.get("blockers", [])
    status = value.get("status")
    print(json.dumps({"status": status, "blockers": blockers, "safe_to_run": status == "READY" and not blockers}, ensure_ascii=False, indent=2))
    return 0 if status == "READY" and not blockers else 2


if __name__ == "__main__":
    raise SystemExit(main())
