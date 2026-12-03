#!/usr/bin/env python3
"""Replay one recorded 400 request once and save its redacted provider error."""
from __future__ import annotations

import argparse
import hashlib
import json
import os
from datetime import datetime
from pathlib import Path
from zoneinfo import ZoneInfo

from audit import write_json


def run(run_dir: Path, attempt_id: int) -> dict:
    run_dir = run_dir.resolve()
    if os.getenv("OPENAI_BASE_URL", "").rstrip("/") != "https://api.apilio.ai/v1":
        raise SystemExit("Exact Apilio endpoint required")
    key = os.getenv("OPENAI_API_KEY", "")
    if not key:
        raise SystemExit("Apilio API Key missing")
    trace = run_dir / "clean_api_traces" / f"{attempt_id}.request.json"
    original = json.loads(trace.read_text())
    payload = original["payload"]
    if original["stage"] != "clean_openie" or payload["model"] != "gpt-4o-mini":
        raise ValueError("Selected trace is not a native gpt-4o-mini OpenIE request")
    from openai import OpenAI
    client = OpenAI(api_key=key, base_url="https://api.apilio.ai/v1", max_retries=0, timeout=120)
    stamp = datetime.now(ZoneInfo("Asia/Shanghai")).strftime("%Y%m%d_%H%M%S")
    result = {"at": stamp, "trace_attempt_id": attempt_id, "dataset_condition": original["condition"],
              "model_requested": payload["model"], "endpoint_host": "api.apilio.ai",
              "payload_sha256": hashlib.sha256(json.dumps(payload, sort_keys=True, ensure_ascii=False).encode()).hexdigest(),
              "separate_diagnostic_request_not_in_clean_api_sqlite": True}
    try:
        response = client.chat.completions.create(**payload)
        raw = response.model_dump()
        result.update(http_status=200, model_actual=raw.get("model"),
                      input_tokens=(raw.get("usage") or {}).get("prompt_tokens"),
                      output_tokens=(raw.get("usage") or {}).get("completion_tokens"),
                      content_sha256=hashlib.sha256(str(raw["choices"][0]["message"].get("content", "")).encode()).hexdigest())
    except Exception as exc:
        body = getattr(exc, "body", None)
        error = body.get("error", body) if isinstance(body, dict) else None
        if isinstance(error, dict):
            message = str(error.get("message", ""))
            code = error.get("code")
            param = error.get("param")
        else:
            message = str(exc)
            code = None
            param = None
        result.update(http_status=getattr(exc, "status_code", None), error_type=type(exc).__name__,
                      error_code=code, error_param=param,
                      error_message=message.replace(key, "[REDACTED_KEY]")[:1200])
    path = run_dir / f"{stamp}_apilio_400_diagnostic.json"
    write_json(path, result)
    print(json.dumps({"report": str(path), **result}, ensure_ascii=False))
    return result


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("run", type=Path)
    parser.add_argument("attempt_id", type=int)
    args = parser.parse_args()
    run(args.run, args.attempt_id)
