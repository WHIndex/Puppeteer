#!/usr/bin/env python3
"""Bounded gpt-4o-mini SSE check using the successful 194000 client settings."""
from __future__ import annotations

import argparse
import datetime as dt
import hashlib
import json
import os
import pathlib
import time
from urllib.parse import urlsplit

import httpx
from openai import OpenAI

from controlled_paths import atomic_write


def main(out: pathlib.Path, route: str) -> dict:
    base = os.getenv("OPENAI_BASE_URL", "").rstrip("/")
    parsed = urlsplit(base)
    if parsed.scheme != "https" or parsed.hostname != "api.key77qiqi.xyz" or parsed.path != "/v1":
        raise RuntimeError("The frozen HTTPS API endpoint is required")
    if not os.getenv("OPENAI_API_KEY"):
        raise RuntimeError("The existing API key is required")
    payload = {"model": "gpt-4o-mini",
               "messages": [{"role": "user", "content": "Reply with READY."}],
               "temperature": 0, "max_completion_tokens": 16,
               "stream": True, "stream_options": {"include_usage": True}}
    digest = hashlib.sha256(json.dumps(payload, sort_keys=True).encode()).hexdigest()
    stamp = dt.datetime.now(dt.timezone.utc).strftime("%Y%m%dT%H%M%S%fZ")
    path = out / "api_transport_probe" / f"{stamp}_{route}.json"
    if path.exists():
        raise RuntimeError("Probe output already exists")
    timeout = httpx.Timeout(connect=15, read=180, write=30, pool=15)
    client = httpx.Client(trust_env=(route == "configured_proxy"), timeout=timeout,
                          limits=httpx.Limits(max_connections=1, max_keepalive_connections=0))
    sdk = OpenAI(api_key=os.environ["OPENAI_API_KEY"], base_url=base,
                 max_retries=0, timeout=timeout, http_client=client)
    record = {"route": route, "transport": "STREAM", "model_requested": "gpt-4o-mini",
              "prompt_sha256": digest, "max_retries": 0,
              "started_at": dt.datetime.now(dt.timezone.utc).isoformat()}
    start = time.monotonic()
    try:
        raw = sdk.with_raw_response.chat.completions.create(**payload)
        record["http_status"] = raw.status_code
        record["provider_request_id"] = (raw.headers.get("x-oneapi-request-id") or
                                          raw.headers.get("x-request-id") or
                                          raw.headers.get("openai-request-id"))
        first_chunk = None
        parts, finish, usage, actual = [], None, None, None
        for chunk in raw.parse():
            first_chunk = first_chunk or round(time.monotonic() - start, 3)
            actual = actual or getattr(chunk, "model", None)
            if getattr(chunk, "usage", None) is not None:
                usage = chunk.usage.model_dump()
            for choice in chunk.choices:
                if choice.delta and choice.delta.content:
                    parts.append(choice.delta.content)
                if choice.finish_reason:
                    finish = choice.finish_reason
        record.update(status="COMPLETED" if finish and parts else "INCOMPLETE_STREAM",
                      first_chunk_seconds=first_chunk, model_actual=actual,
                      finish_reason=finish, response="".join(parts), usage=usage)
    except Exception as exc:
        chain = []
        error = exc
        while error is not None and len(chain) < 6:
            chain.append(type(error).__name__)
            error = error.__cause__ or error.__context__
        response = getattr(exc, "response", None)
        headers = getattr(response, "headers", {}) if response is not None else {}
        record.update(status="TECHNICAL_FAILURE", error_chain=chain,
                      error_message=str(exc)[:300],
                      http_status=getattr(exc, "status_code", None),
                      provider_request_id=(headers.get("x-oneapi-request-id") or
                                           headers.get("x-request-id")))
    finally:
        sdk.close()
    record["finished_at"] = dt.datetime.now(dt.timezone.utc).isoformat()
    record["elapsed_seconds"] = round(time.monotonic() - start, 3)
    path.parent.mkdir(parents=True, exist_ok=True)
    atomic_write(path, json.dumps(record, ensure_ascii=False, indent=2) + "\n")
    print(json.dumps({"status": record["status"], "route": route,
                      "elapsed_seconds": record["elapsed_seconds"],
                      "http_status": record.get("http_status"),
                      "model_actual": record.get("model_actual"),
                      "error_chain": record.get("error_chain"),
                      "record": str(path)}, ensure_ascii=False), flush=True)
    return record


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("out", type=pathlib.Path)
    parser.add_argument("--route", choices=("direct", "configured_proxy"), required=True)
    args = parser.parse_args()
    main(args.out.resolve(), args.route)
