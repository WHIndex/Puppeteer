#!/usr/bin/env python3
"""Single bounded Reader service preflight; never retries a 403."""
from __future__ import annotations

import argparse
import datetime as dt
import json
import os
import pathlib
import re
import sqlite3
import sys
from urllib.parse import urlsplit

ROOT = pathlib.Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "experiments/hipporag2_full_dataset_generalization"))
from full_openie import AuthorizedFullClient  # noqa: E402


def main(out: pathlib.Path, retry_connectivity: bool = False, new_epoch: str = "") -> None:
    out.mkdir(parents=True, exist_ok=True)
    if new_epoch and not re.fullmatch(r"[A-Za-z0-9_-]{1,32}", new_epoch):
        raise ValueError("new_epoch must be a short alphanumeric tag")
    if retry_connectivity and new_epoch:
        raise ValueError("Choose either connectivity retry or a new service epoch")
    status_path = out / "api_preflight.json"
    previous = None
    if status_path.exists():
        previous = json.loads(status_path.read_text())
        if not retry_connectivity and not new_epoch:
            print(json.dumps(previous, ensure_ascii=False))
            return
        if retry_connectivity and (previous.get("http_status") is not None or previous.get("error_type") != "APIConnectionError"):
            raise RuntimeError("Connectivity retry only permitted after no-response APIConnectionError")
    result = {"at": dt.datetime.now().astimezone().isoformat(),
              "model": "gpt-4o-mini", "maximum_http_attempts": 1,
              "api_key_logged": False, "endpoint_host": urlsplit(os.getenv("OPENAI_BASE_URL", "")).hostname,
              "status": "NOT_RUN", "http_status": None}
    if previous:
        result["previous_preflight"] = {"at": previous.get("at", "OFFLINE_STUB"), "status": previous.get("status", "NOT_CHECKED"),
                                        "http_status": previous.get("http_status")}
    if new_epoch:
        result["operator_named_service_epoch"] = new_epoch
    if not os.getenv("OPENAI_API_KEY") or not os.getenv("OPENAI_BASE_URL"):
        result["reason"] = "CREDENTIAL_ENV_UNAVAILABLE"
    else:
        try:
            ledger = f"preflight_epoch_{new_epoch}" if new_epoch else "preflight_connectivity_retry" if retry_connectivity else "preflight"
            client = AuthorizedFullClient(out / "api" / ledger, {
                "max_attempts_per_key": 1, "retry_sleep_initial_seconds": 1,
                "retry_sleep_cap_seconds": 1})
            client.stage = "shared_relation_influence_preflight"
            client.condition = "SERVICE_CHECK"
            client.qid = "NO_DATASET_QA"
            raw, meta, _ = client.infer(
                [{"role": "user", "content": "Reply with READY."}],
                model="gpt-4o-mini", temperature=0, max_completion_tokens=16)
            result.update(status="AVAILABLE", reply=raw[:80], model_actual=meta.get("model_actual"),
                          http_status=200)
        except BaseException as exc:
            dbpath = out / "api" / (f"preflight_epoch_{new_epoch}" if new_epoch else "preflight_connectivity_retry" if retry_connectivity else "preflight") / "clean_api.sqlite"
            if dbpath.exists():
                with sqlite3.connect(dbpath) as db:
                    row = db.execute("SELECT http_status,error_type FROM attempts ORDER BY id DESC LIMIT 1").fetchone()
                if row:
                    result["http_status"], result["error_type"] = row
            result["status"] = "PERMISSION_DENIED_403" if result["http_status"] == 403 else "API_UNAVAILABLE"
            result["reason"] = type(exc).__name__
    tmp = status_path.with_suffix(".tmp")
    tmp.write_text(json.dumps(result, ensure_ascii=False, indent=2) + "\n")
    tmp.replace(status_path)
    print(json.dumps(result, ensure_ascii=False))


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("out", type=pathlib.Path)
    parser.add_argument("--retry-connectivity", action="store_true")
    parser.add_argument("--new-epoch", default="", help="Explicit one-shot service check after a later provider change")
    args = parser.parse_args()
    main(args.out.resolve(), args.retry_connectivity, args.new_epoch)
