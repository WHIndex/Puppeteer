#!/usr/bin/env python3
"""Replay frozen representative OpenIE requests for transport-only A/B tests.

This tool never opens the formal experiment ledger for writing.  It commits an
isolated diagnostic intent before each submission, preserves the formal logical
request hash, and marks every replay as potentially duplicate billing.

The ``windows7890`` route is intentionally meant to be executed on the Windows
SSH client host.  Running it on Linux could select an unrelated user's local
listener and is therefore rejected unless ``--allow-windows-local-route`` is
explicitly provided.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import os
import platform
import sqlite3
import statistics
import time
from datetime import datetime
from pathlib import Path
from typing import Any

import httpx
from openai import OpenAI


BASE_URL = "https://api.key77qiqi.xyz/v1"
EXPECTED_MODEL = "gpt-4o-mini-2024-07-18"
PROXIES = {
    "direct": None,
    "ssh10808": "http://127.0.0.1:10808",
    "windows7890": "http://127.0.0.1:7890",
}


def now() -> str:
    return datetime.now().astimezone().isoformat()


def atomic_json(path: Path, value: Any) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = path.with_suffix(path.suffix + ".tmp")
    temporary.write_text(json.dumps(value, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    os.replace(temporary, path)


def exception_chain(exc: BaseException) -> str:
    result: list[str] = []
    seen: set[int] = set()
    current: BaseException | None = exc
    while current is not None and id(current) not in seen and len(result) < 8:
        seen.add(id(current))
        result.append(type(current).__name__)
        current = current.__cause__ or current.__context__
    return "<-".join(result)


def init_db(path: Path) -> sqlite3.Connection:
    db = sqlite3.connect(path, timeout=120)
    db.executescript(
        """
        PRAGMA journal_mode=WAL;
        CREATE TABLE IF NOT EXISTS attempts(
          diagnostic_id TEXT PRIMARY KEY,
          route TEXT NOT NULL,
          formal_task_id TEXT NOT NULL,
          formal_request_hash TEXT NOT NULL,
          payload_sha256 TEXT NOT NULL,
          payload_chars INTEGER NOT NULL,
          stage INTEGER NOT NULL,
          round_index INTEGER NOT NULL DEFAULT 1,
          order_index INTEGER NOT NULL DEFAULT 0,
          intent_at TEXT NOT NULL,
          finished_at TEXT NOT NULL DEFAULT '',
          status TEXT NOT NULL,
          http_status INTEGER,
          provider_request_id TEXT NOT NULL DEFAULT '',
          completion_id TEXT NOT NULL DEFAULT '',
          model_actual TEXT NOT NULL DEFAULT '',
          prompt_tokens INTEGER,
          completion_tokens INTEGER,
          header_seconds REAL,
          first_chunk_seconds REAL,
          elapsed_seconds REAL,
          finish_reason TEXT NOT NULL DEFAULT '',
          response_sha256 TEXT NOT NULL DEFAULT '',
          response_path TEXT NOT NULL DEFAULT '',
          error_chain TEXT NOT NULL DEFAULT '',
          error_message TEXT NOT NULL DEFAULT '',
          potential_duplicate_billing INTEGER NOT NULL DEFAULT 1,
          formal_ledger_mutated INTEGER NOT NULL DEFAULT 0
        );
        """
    )
    db.commit()
    columns = {row[1] for row in db.execute("PRAGMA table_info(attempts)")}
    if "round_index" not in columns:
        db.execute("ALTER TABLE attempts ADD COLUMN round_index INTEGER NOT NULL DEFAULT 1")
    if "order_index" not in columns:
        db.execute("ALTER TABLE attempts ADD COLUMN order_index INTEGER NOT NULL DEFAULT 0")
    db.commit()
    return db


def run_one(route: str, payload: dict[str, Any]) -> dict[str, Any]:
    timeout = httpx.Timeout(connect=60, read=240, write=60, pool=60)
    options: dict[str, Any] = {
        "trust_env": False,
        "timeout": timeout,
        "limits": httpx.Limits(max_connections=1, max_keepalive_connections=0),
    }
    if PROXIES[route] is not None:
        options["proxy"] = PROXIES[route]
    http = httpx.Client(**options)
    sdk = OpenAI(
        api_key=os.environ["OPENAI_API_KEY"],
        base_url=BASE_URL,
        max_retries=0,
        timeout=timeout,
        http_client=http,
    )
    started = time.monotonic()
    try:
        raw = sdk.with_raw_response.chat.completions.create(
            **payload, stream=True, stream_options={"include_usage": True}
        )
        header_seconds = round(time.monotonic() - started, 3)
        request_id = (
            raw.headers.get("x-oneapi-request-id")
            or raw.headers.get("x-request-id")
            or raw.headers.get("openai-request-id")
            or ""
        )
        chunks = raw.parse()
        parts: list[str] = []
        usage: dict[str, Any] = {}
        finish_reason = ""
        model_actual = ""
        completion_id = ""
        first_chunk_seconds: float | None = None
        try:
            for chunk in chunks:
                if first_chunk_seconds is None:
                    first_chunk_seconds = round(time.monotonic() - started, 3)
                model_actual = model_actual or (getattr(chunk, "model", None) or "")
                completion_id = completion_id or (getattr(chunk, "id", None) or "")
                if getattr(chunk, "usage", None) is not None:
                    usage = chunk.usage.model_dump()
                for choice in chunk.choices:
                    if choice.delta and choice.delta.content:
                        parts.append(choice.delta.content)
                    if choice.finish_reason:
                        finish_reason = choice.finish_reason
        finally:
            chunks.close()
        text = "".join(parts)
        parsed = json.loads(text)
        complete = bool(
            isinstance(parsed, dict)
            and finish_reason
            and usage.get("prompt_tokens") is not None
            and usage.get("completion_tokens") is not None
            and model_actual == EXPECTED_MODEL
        )
        return {
            "status": "COMPLETED" if complete else "INCOMPLETE_RESPONSE",
            "text": text,
            "http_status": raw.status_code,
            "provider_request_id": request_id,
            "completion_id": completion_id,
            "model_actual": model_actual,
            "prompt_tokens": usage.get("prompt_tokens"),
            "completion_tokens": usage.get("completion_tokens"),
            "header_seconds": header_seconds,
            "first_chunk_seconds": first_chunk_seconds,
            "elapsed_seconds": round(time.monotonic() - started, 3),
            "finish_reason": finish_reason,
        }
    finally:
        sdk.close()


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--sample-manifest", type=Path, required=True)
    parser.add_argument("--out", type=Path, required=True)
    parser.add_argument("--routes", default="direct,ssh10808")
    parser.add_argument("--limit", type=int, default=4)
    parser.add_argument("--rounds", type=int, default=1)
    parser.add_argument("--allow-windows-local-route", action="store_true")
    args = parser.parse_args()

    if os.getenv("OPENAI_BASE_URL", "").rstrip("/") != BASE_URL or not os.getenv("OPENAI_API_KEY"):
        raise RuntimeError("the frozen endpoint/key environment is not configured")
    routes = [item.strip() for item in args.routes.split(",") if item.strip()]
    if args.rounds < 1:
        raise RuntimeError("--rounds must be positive")
    if any(route not in PROXIES for route in routes):
        raise RuntimeError(f"unsupported route: {routes}")
    if "windows7890" in routes and platform.system() != "Windows" and not args.allow_windows_local_route:
        raise RuntimeError("windows7890 must be run on Windows; refusing an unrelated Linux listener")

    manifest = json.loads(args.sample_manifest.read_text(encoding="utf-8"))
    samples = manifest["samples"][: args.limit]
    args.out.mkdir(parents=True, exist_ok=True)
    db = init_db(args.out / "diagnostic_ledger.sqlite")
    atomic_json(
        args.out / "run_manifest.json",
        {
            "created_at": now(),
            "source_sample_manifest": str(args.sample_manifest.resolve()),
            "source_sample_manifest_sha256": hashlib.sha256(args.sample_manifest.read_bytes()).hexdigest(),
            "routes": routes,
            "sample_count": len(samples),
            "rounds": args.rounds,
            "interleave": "route order alternates by round and sample",
            "formal_ledger_read_only": True,
            "potential_duplicate_billing": True,
            "host_platform": platform.platform(),
        },
    )

    # Interleave routes per payload and reverse their order on alternating
    # samples/rounds so a gateway recovery or degradation is not confounded
    # with a fixed route order.
    order_index = 0
    for round_index in range(1, args.rounds + 1):
      for sample_index, sample in enumerate(samples):
        route_order = routes if (round_index + sample_index) % 2 else list(reversed(routes))
        for route in route_order:
            order_index += 1
            diagnostic_id = hashlib.sha256(
                ("transport-route-ab-v2\n" + route + "\n" + str(round_index)
                 + "\n" + sample["formal_task_id"]).encode()
            ).hexdigest()
            if db.execute("SELECT 1 FROM attempts WHERE diagnostic_id=?", (diagnostic_id,)).fetchone():
                continue
            db.execute(
                "INSERT INTO attempts(diagnostic_id,route,formal_task_id,formal_request_hash,payload_sha256,payload_chars,stage,round_index,order_index,intent_at,status) VALUES(?,?,?,?,?,?,?,?,?,?,?)",
                (
                    diagnostic_id,
                    route,
                    sample["formal_task_id"],
                    sample["formal_request_hash"],
                    sample["payload_sha256"],
                    sample["payload_chars"],
                    sample["stage"],
                    round_index,
                    order_index,
                    now(),
                    "INTENT",
                ),
            )
            db.commit()
            started = time.monotonic()
            try:
                result = run_one(route, sample["payload"])
                text = result.pop("text")
                response_path = args.out / "responses" / f"{route}_{diagnostic_id}.json"
                atomic_json(
                    response_path,
                    {
                        "diagnostic_id": diagnostic_id,
                        "route": route,
                        "formal_task_id": sample["formal_task_id"],
                        "formal_request_hash": sample["formal_request_hash"],
                        "response": json.loads(text),
                        "transport": result,
                        "potential_duplicate_billing": True,
                    },
                )
                db.execute(
                    "UPDATE attempts SET finished_at=?,status=?,http_status=?,provider_request_id=?,completion_id=?,model_actual=?,prompt_tokens=?,completion_tokens=?,header_seconds=?,first_chunk_seconds=?,elapsed_seconds=?,finish_reason=?,response_sha256=?,response_path=? WHERE diagnostic_id=?",
                    (
                        now(), result["status"], result.get("http_status"), result.get("provider_request_id", ""),
                        result.get("completion_id", ""), result.get("model_actual", ""),
                        result.get("prompt_tokens"), result.get("completion_tokens"),
                        result.get("header_seconds"), result.get("first_chunk_seconds"),
                        result.get("elapsed_seconds"), result.get("finish_reason", ""),
                        hashlib.sha256(text.encode()).hexdigest(), str(response_path), diagnostic_id,
                    ),
                )
            except BaseException as exc:
                db.execute(
                    "UPDATE attempts SET finished_at=?,status='TECHNICAL_FAILURE',http_status=?,elapsed_seconds=?,error_chain=?,error_message=? WHERE diagnostic_id=?",
                    (
                        now(), getattr(exc, "status_code", None), round(time.monotonic() - started, 3),
                        exception_chain(exc), str(exc)[:300], diagnostic_id,
                    ),
                )
            db.commit()
            row = db.execute(
                "SELECT route,formal_task_id,stage,status,http_status,header_seconds,first_chunk_seconds,elapsed_seconds,error_chain FROM attempts WHERE diagnostic_id=?",
                (diagnostic_id,),
            ).fetchone()
            print(json.dumps(list(row), ensure_ascii=False), flush=True)

    summary: dict[str, Any] = {
        "status": "COMPLETED_DIAGNOSTIC",
        "completed_at": now(),
        "formal_ledger_mutations": 0,
        "potential_duplicate_billing": True,
        "routes": {},
    }
    for route in routes:
        rows = db.execute(
            "SELECT status,http_status,header_seconds,first_chunk_seconds,elapsed_seconds,error_chain FROM attempts WHERE route=?",
            (route,),
        ).fetchall()
        summary["routes"][route] = {
            "attempted": len(rows),
            "completed": sum(row[0] == "COMPLETED" for row in rows),
            "success_rate": round(sum(row[0] == "COMPLETED" for row in rows) / len(rows), 4) if rows else None,
            "p50_first_chunk_seconds": statistics.median(
                [row[3] for row in rows if row[3] is not None]
            ) if any(row[3] is not None for row in rows) else None,
            "p90_first_chunk_seconds": sorted(
                [row[3] for row in rows if row[3] is not None]
            )[max(0, int(len([row[3] for row in rows if row[3] is not None]) * 0.9) - 1)]
            if any(row[3] is not None for row in rows) else None,
            "p50_elapsed_seconds": statistics.median(
                [row[4] for row in rows if row[4] is not None]
            ) if any(row[4] is not None for row in rows) else None,
            "p90_elapsed_seconds": sorted(
                [row[4] for row in rows if row[4] is not None]
            )[max(0, int(len([row[4] for row in rows if row[4] is not None]) * 0.9) - 1)]
            if any(row[4] is not None for row in rows) else None,
            "attempts": [list(row) for row in rows],
        }
    atomic_json(args.out / "summary.json", summary)
    db.close()
    print(json.dumps(summary, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
