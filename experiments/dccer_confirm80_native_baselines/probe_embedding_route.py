#!/usr/bin/env python3
"""Minimal credential-safe OpenAI-compatible embedding capability probe."""
from __future__ import annotations

import argparse
import hashlib
import json
from pathlib import Path

from openai import OpenAI


def load(path: Path) -> dict[str, str]:
    values = {}
    for line in path.read_text(encoding="utf-8").splitlines():
        if line.strip() and not line.lstrip().startswith("#") and "=" in line:
            key, value = line.split("=", 1); values[key.strip()] = value.strip().strip("\"").strip("'")
    return values


def main() -> None:
    parser = argparse.ArgumentParser(); parser.add_argument("--secret", type=Path, required=True); parser.add_argument("--out", type=Path, required=True); args = parser.parse_args()
    cfg = load(args.secret); base, key = cfg["DCCER_API_BASE_URL"], cfg["DCCER_API_KEY"]
    record = {"secret_file": args.secret.name, "base_url_sha256": hashlib.sha256(base.encode()).hexdigest(), "requested_model": "text-embedding-3-small", "input": "capability-probe", "status": "UNKNOWN"}
    try:
        client = OpenAI(api_key=key, base_url=base, max_retries=0, timeout=30)
        response = client.embeddings.create(model="text-embedding-3-small", input=["capability-probe"])
        record.update(status="AVAILABLE", actual_model=getattr(response, "model", ""), embedding_dimensions=len(response.data[0].embedding), usage=response.usage.model_dump() if response.usage else {})
    except Exception as exc:
        record.update(status="UNAVAILABLE", exception_type=type(exc).__name__, error=str(exc)[:1000])
    args.out.parent.mkdir(parents=True, exist_ok=True); args.out.write_text(json.dumps(record, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(json.dumps(record, ensure_ascii=False, indent=2))
    if record["status"] != "AVAILABLE": raise SystemExit(2)


if __name__ == "__main__": main()
