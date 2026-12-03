#!/usr/bin/env python3
"""One logged, minimal OpenAI-compatible request before changing relay for OpenIE."""
from __future__ import annotations

import argparse
import json
from pathlib import Path

from budget_client import BudgetClient, BudgetStop, now
from native_clean import frozen_inputs


def run(run_dir: Path) -> dict:
    run_dir = run_dir.resolve()
    auth, *_ = frozen_inputs(run_dir, "2wiki", "clean")
    # A probe is one HTTP attempt only. A fresh nonce also lets a newly
    # configured key be tested after an earlier failed probe without erasing
    # the failed request from the audit ledger.
    client = BudgetClient(run_dir, dict(auth, max_attempts_per_key=1))
    if client.endpoint != "https://api.apilio.ai/v1":
        raise SystemExit("Probe requires exact https://api.apilio.ai/v1 endpoint")
    client.stage = "apilio_endpoint_probe_not_indexed"
    client.condition = "apilio_minimal_probe"
    try:
        reply, metadata, hit = client.infer(
            [{"role": "user", "content": f"Reply exactly OK. Probe ID {now()}"}], max_completion_tokens=16)
        result = {"status": "SUCCESS", "model_requested": "gpt-4o-mini",
                  "model_actual": metadata.get("model_actual"),
                  "endpoint_host": "api.apilio.ai", "endpoint_sha256": client.endpoint_hash,
                  "cache_hit": hit, "reply_is_ok": reply.strip().upper() == "OK"}
    except BudgetStop as exc:
        with client.db() as db:
            latest = db.execute(
                "SELECT http_status,error_type FROM attempts WHERE stage=? ORDER BY id DESC LIMIT 1",
                (client.stage,)).fetchone()
        result = {"status": "FAILED", "reason": str(exc),
                  "model_requested": "gpt-4o-mini", "endpoint_host": "api.apilio.ai",
                  "endpoint_sha256": client.endpoint_hash,
                  "http_status": latest[0] if latest else None,
                  "error_type": latest[1] if latest else None}
    print(json.dumps(result, ensure_ascii=False))
    return result


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("run", type=Path)
    args = parser.parse_args()
    raise SystemExit(0 if run(args.run)["status"] == "SUCCESS" else 2)
