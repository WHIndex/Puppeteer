#!/usr/bin/env python3
"""Bounded, non-production transport probes for the fixed gpt-4o-mini route.

Every payload is unique to this diagnostic, is submitted at most once, and is
checkpointed before network submission.  It does not touch the formal ledger.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import time
from pathlib import Path

from .api_worker import Stream, canonical, exception_chain, now, write_json


def payloads(names: list[str]) -> list[tuple[str, dict]]:
    nonce = now()
    all_payloads = {
        "short": {
            "model": "gpt-4o-mini",
            "messages": [
                {"role": "system", "content": "Return one valid JSON object and nothing else."},
                {"role": "user", "content": f"Transport probe {nonce}: return {{\"ok\":true,\"kind\":\"short\"}}."},
            ],
            "temperature": 0,
            "response_format": {"type": "json_object"},
            "max_completion_tokens": 128,
        },
        "material_like": {
            "model": "gpt-4o-mini",
            "messages": [
                {"role": "system", "content": "Return valid JSON only. This is a synthetic transport test, not experiment material."},
                {"role": "user", "content": f"Probe {nonce}: write five short synthetic records as {{\"documents\":[{{\"title\":str,\"text\":str}}]}} about fictional Alpha City."},
            ],
            "temperature": 0.1,
            "response_format": {"type": "json_object"},
            "max_completion_tokens": 1024,
        },
        "openie_like": {
            "model": "gpt-4o-mini",
            "messages": [
                {"role": "system", "content": "Extract entities and triples and return valid JSON only."},
                {"role": "user", "content": f"Probe {nonce}: Alpha City is located in Beta County. Return {{\"named_entities\":[],\"triples\":[]}} with the extracted values."},
            ],
            "temperature": 0,
            "response_format": {"type": "json_object"},
            "max_completion_tokens": 512,
        },
    }
    return [(name, all_payloads[name]) for name in names]


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--out", type=Path, required=True)
    parser.add_argument("--route", choices=("direct", "proxy10808"), required=True)
    parser.add_argument("--profiles", default="short,material_like,openie_like")
    args = parser.parse_args()
    out = args.out.resolve()
    out.mkdir(parents=True, exist_ok=True)
    names = [x.strip() for x in args.profiles.split(",") if x.strip()]
    stream = Stream(args.route)
    rows = []
    try:
        for index, (profile, payload) in enumerate(payloads(names), 1):
            request_hash = hashlib.sha256(canonical(payload).encode()).hexdigest()
            intent = out / f"{args.route}_{index:02d}_{profile}_{request_hash[:12]}.intent.json"
            result_path = intent.with_name(intent.name.replace(".intent.json", ".result.json"))
            if intent.exists() or result_path.exists():
                raise RuntimeError("probe checkpoint already exists; refusing duplicate submission")
            write_json(intent, {"created_at": now(), "route": args.route, "profile": profile,
                                "request_hash": request_hash, "model": payload["model"],
                                "temperature": payload["temperature"],
                                "max_completion_tokens": payload["max_completion_tokens"]})
            started = time.monotonic()
            try:
                answer = stream.call(payload)
                parsed = json.loads(answer["text"])
                record = {"status": "COMPLETED", "route": args.route, "profile": profile,
                          "request_hash": request_hash, "model_requested": payload["model"],
                          "model_actual": answer["model_actual"], "http_status": answer["http_status"],
                          "provider_request_id": answer["provider_request_id"],
                          "completion_id": answer["completion_id"],
                          "first_chunk_seconds": answer["first_chunk_seconds"],
                          "elapsed_seconds": answer["elapsed_seconds"],
                          "usage": answer["usage"], "finish_reason": answer["finish_reason"],
                          "json_complete": isinstance(parsed, dict),
                          "response_sha256": hashlib.sha256(answer["text"].encode()).hexdigest(),
                          "response": parsed, "finished_at": now()}
            except BaseException as exc:
                record = {"status": "UNKNOWN" if getattr(exc, "status_code", None) is None else "FAILED",
                          "route": args.route, "profile": profile, "request_hash": request_hash,
                          "model_requested": payload["model"], "http_status": getattr(exc, "status_code", None),
                          "exception_chain": exception_chain(exc),
                          "elapsed_seconds": round(time.monotonic() - started, 3), "finished_at": now()}
            write_json(result_path, record)
            rows.append(record)
            print(json.dumps({k: record.get(k) for k in ("status", "route", "profile", "http_status", "model_actual", "first_chunk_seconds", "elapsed_seconds")}, ensure_ascii=False), flush=True)
            if record["status"] != "COMPLETED":
                break
    finally:
        stream.close()
    write_json(out / f"{args.route}_summary.json", {"route": args.route, "attempted": len(rows),
               "completed": sum(x["status"] == "COMPLETED" for x in rows), "results": rows,
               "updated_at": now()})


if __name__ == "__main__":
    main()
