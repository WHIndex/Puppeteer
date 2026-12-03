#!/usr/bin/env python3
"""Isolated compatibility probe for a candidate DCCER API provider.

Formal task databases are opened read-only.  The probe replays frozen OpenIE,
fixed-context Reader, and Dense Reader payloads into a separate ledger.  No
formal result, request status, or cache entry is changed.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import os
import shlex
import sqlite3
import statistics
import time
from datetime import datetime
from pathlib import Path
from typing import Any
from urllib.parse import urlsplit

import httpx
from openai import OpenAI


ROOT = Path(__file__).resolve().parents[2]
OPENIE_MANIFEST = ROOT / "runs/20261129_204533_dccer_fixed900_large_scale_execution/transport_diagnostics/representative_requests_v6/sample_manifest.json"
FIXED_READER_DB = ROOT / "runs/20261129_204900_dccer_fixed_context_reader900_scale/api_requests.sqlite"
DENSE_READER_DB = ROOT / "runs/20261129_204533_dccer_fixed900_large_scale_execution/dense_e2e_reader/api_requests.sqlite"
FIXED_READER_TASK = "llm:c6cf406fe0b6c19df1b4d796b92351dc445944c849edf72691b4a38b04464ff6"
DENSE_READER_TASK = "llm:5f3d3276252fe1f800f29f16c20d3720612cbfdf9508e7f8cfee8a833a4d68ee"
FROZEN_REQUESTED_MODEL = "gpt-4o-mini"
REQUIRED_ACTUAL_MODEL = "gpt-4o-mini-2024-07-18"


def now() -> str:
    return datetime.now().astimezone().isoformat()


def atomic_json(path: Path, value: Any) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = path.with_suffix(path.suffix + f".{os.getpid()}.tmp")
    temporary.write_text(json.dumps(value, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    os.replace(temporary, path)


def load_private_env(path: Path) -> dict[str, str]:
    if path.stat().st_mode & 0o077:
        raise RuntimeError("provider config permissions must be 600")
    values: dict[str, str] = {}
    for raw in path.read_text(encoding="utf-8").splitlines():
        if not raw.strip() or raw.lstrip().startswith("#"):
            continue
        key, sep, encoded = raw.partition("=")
        if not sep:
            raise RuntimeError("invalid private env line")
        parsed = shlex.split(encoded, posix=True)
        if len(parsed) != 1:
            raise RuntimeError("invalid private env value")
        values[key] = parsed[0]
    required = {"DCCER_API_PROVIDER", "DCCER_API_BASE_URL", "DCCER_API_KEY", "DCCER_API_MODEL", "DCCER_API_CONFIG_VERSION"}
    missing = required - values.keys()
    if missing:
        raise RuntimeError("provider config missing required fields: " + ",".join(sorted(missing)))
    return values


def exception_chain(exc: BaseException) -> str:
    parts: list[str] = []
    seen: set[int] = set()
    current: BaseException | None = exc
    while current is not None and id(current) not in seen and len(parts) < 8:
        seen.add(id(current))
        parts.append(type(current).__name__)
        current = current.__cause__ or current.__context__
    return "<-".join(parts)


def init_db(path: Path) -> sqlite3.Connection:
    db = sqlite3.connect(path, timeout=120)
    db.executescript(
        """
        PRAGMA journal_mode=WAL;
        CREATE TABLE IF NOT EXISTS attempts(
          diagnostic_id TEXT PRIMARY KEY, route TEXT NOT NULL,
          sample_kind TEXT NOT NULL, source_task_id TEXT NOT NULL,
          payload_sha256 TEXT NOT NULL, intent_at TEXT NOT NULL,
          finished_at TEXT NOT NULL DEFAULT '', status TEXT NOT NULL,
          http_status INTEGER, provider_request_id TEXT NOT NULL DEFAULT '',
          completion_id TEXT NOT NULL DEFAULT '', model_actual TEXT NOT NULL DEFAULT '',
          prompt_tokens INTEGER, completion_tokens INTEGER,
          first_chunk_seconds REAL, elapsed_seconds REAL,
          finish_reason TEXT NOT NULL DEFAULT '', response_sha256 TEXT NOT NULL DEFAULT '',
          error_chain TEXT NOT NULL DEFAULT '', error_message TEXT NOT NULL DEFAULT '',
          rate_limit_headers_json TEXT NOT NULL DEFAULT '{}',
          provider TEXT NOT NULL, endpoint_host TEXT NOT NULL,
          config_version TEXT NOT NULL, formal_payload_unchanged INTEGER NOT NULL,
          potential_duplicate_billing INTEGER NOT NULL DEFAULT 1,
          formal_ledger_mutated INTEGER NOT NULL DEFAULT 0
        );
        CREATE TABLE IF NOT EXISTS route_checks(
          route TEXT PRIMARY KEY, checked_at TEXT NOT NULL, status TEXT NOT NULL,
          http_status INTEGER, elapsed_seconds REAL, model_listed INTEGER,
          error_chain TEXT NOT NULL DEFAULT '', endpoint_host TEXT NOT NULL,
          provider TEXT NOT NULL, config_version TEXT NOT NULL
        );
        """
    )
    db.commit()
    return db


def read_reader_payload(db_path: Path, task_id: str) -> tuple[dict[str, Any], str]:
    db = sqlite3.connect(f"file:{db_path}?mode=ro", uri=True, timeout=120)
    row = db.execute("SELECT payload_json,request_hash FROM tasks WHERE task_id=? AND status='COMPLETED'", (task_id,)).fetchone()
    db.close()
    if not row:
        raise RuntimeError(f"frozen Reader sample missing: {task_id}")
    return json.loads(row[0]), row[1]


def samples() -> list[dict[str, Any]]:
    manifest = json.loads(OPENIE_MANIFEST.read_text(encoding="utf-8"))
    output = [
        {
            "kind": f"OPENIE_STAGE{row['stage']}_{row['quantile']}",
            "task_id": row["formal_task_id"],
            "payload": row["payload"],
            "payload_sha256": row["payload_sha256"],
            "expects_json": True,
            "formal_payload_unchanged": True,
        }
        for row in manifest["samples"]
    ]
    for kind, path, task_id in (
        ("FIXED_CONTEXT_READER", FIXED_READER_DB, FIXED_READER_TASK),
        ("DENSE_READER", DENSE_READER_DB, DENSE_READER_TASK),
    ):
        payload, request_hash = read_reader_payload(path, task_id)
        canonical = json.dumps(payload, ensure_ascii=False, sort_keys=True, separators=(",", ":"))
        output.append(
            {
                "kind": kind,
                "task_id": task_id,
                "payload": payload,
                "payload_sha256": hashlib.sha256(canonical.encode()).hexdigest(),
                "source_request_hash": request_hash,
                "expects_json": False,
                "formal_payload_unchanged": True,
            }
        )
    schema_payload = json.loads(json.dumps(output[0]["payload"]))
    schema_payload["response_format"] = {
        "type": "json_schema",
        "json_schema": {
            "name": "named_entities_result",
            "strict": True,
            "schema": {
                "type": "object",
                "properties": {"named_entities": {"type": "array", "items": {"type": "string"}}},
                "required": ["named_entities"],
                "additionalProperties": False,
            },
        },
    }
    canonical = json.dumps(schema_payload, ensure_ascii=False, sort_keys=True, separators=(",", ":"))
    output.append(
        {
            "kind": "JSON_SCHEMA_CAPABILITY_ONLY",
            "task_id": "diagnostic:json_schema",
            "payload": schema_payload,
            "payload_sha256": hashlib.sha256(canonical.encode()).hexdigest(),
            "expects_json": True,
            "formal_payload_unchanged": False,
        }
    )
    return output


class RouteClient:
    def __init__(self, base: str, key: str, route: str) -> None:
        timeout = httpx.Timeout(connect=30, read=240, write=60, pool=30)
        options: dict[str, Any] = {
            "trust_env": False,
            "timeout": timeout,
            "limits": httpx.Limits(max_connections=1, max_keepalive_connections=0),
            "http2": False,
        }
        if route == "proxy10808":
            options["proxy"] = "http://127.0.0.1:10808"
        elif route != "direct":
            raise ValueError(route)
        self.base = base
        self.key = key
        self.http = httpx.Client(**options)
        self.sdk = OpenAI(api_key=key, base_url=base, max_retries=0, timeout=timeout, http_client=self.http)

    def close(self) -> None:
        self.sdk.close()

    def models(self) -> tuple[int, list[str], float]:
        started = time.monotonic()
        response = self.http.get(self.base + "/models", headers={"Authorization": "Bearer " + self.key})
        elapsed = round(time.monotonic() - started, 3)
        models: list[str] = []
        if response.status_code == 200:
            body = response.json()
            models = [str(row.get("id")) for row in body.get("data", []) if row.get("id")]
        return response.status_code, models, elapsed

    def completion(self, payload: dict[str, Any]) -> dict[str, Any]:
        started = time.monotonic()
        raw = self.sdk.with_raw_response.chat.completions.create(
            **payload, stream=True, stream_options={"include_usage": True}
        )
        request_id = raw.headers.get("x-oneapi-request-id") or raw.headers.get("x-request-id") or raw.headers.get("openai-request-id") or ""
        safe_headers = {
            key.lower(): value
            for key, value in raw.headers.items()
            if "ratelimit" in key.lower() or key.lower() in {"retry-after", "x-request-id", "x-oneapi-request-id", "openai-request-id"}
        }
        chunks = raw.parse()
        parts: list[str] = []
        usage: dict[str, Any] = {}
        finish = ""
        actual = ""
        completion_id = ""
        first: float | None = None
        try:
            for chunk in chunks:
                if first is None:
                    first = round(time.monotonic() - started, 3)
                actual = actual or (getattr(chunk, "model", None) or "")
                completion_id = completion_id or (getattr(chunk, "id", None) or "")
                if getattr(chunk, "usage", None) is not None:
                    usage = chunk.usage.model_dump()
                for choice in chunk.choices:
                    if choice.delta and choice.delta.content:
                        parts.append(choice.delta.content)
                    if choice.finish_reason:
                        finish = choice.finish_reason
        finally:
            chunks.close()
        return {
            "text": "".join(parts),
            "http_status": raw.status_code,
            "provider_request_id": request_id,
            "completion_id": completion_id,
            "model_actual": actual,
            "usage": usage,
            "finish_reason": finish,
            "first_chunk_seconds": first,
            "elapsed_seconds": round(time.monotonic() - started, 3),
            "rate_limit_headers": safe_headers,
        }


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--config", type=Path, required=True)
    parser.add_argument("--out", type=Path, required=True)
    parser.add_argument("--routes", default="proxy10808")
    parser.add_argument("--sample-kinds", default="")
    args = parser.parse_args()
    routes = [item.strip() for item in args.routes.split(",") if item.strip()]
    if not routes or any(route not in {"direct", "proxy10808"} for route in routes):
        raise RuntimeError("--routes must contain direct and/or proxy10808")
    cfg = load_private_env(args.config.resolve())
    base = cfg["DCCER_API_BASE_URL"].rstrip("/")
    parsed = urlsplit(base)
    if parsed.scheme != "https" or parsed.path.rstrip("/") != "/v1":
        raise RuntimeError("invalid candidate endpoint")
    key = cfg["DCCER_API_KEY"]
    configured_model = cfg["DCCER_API_MODEL"]
    args.out.mkdir(parents=True, exist_ok=True)
    db = init_db(args.out / "diagnostic_ledger.sqlite")
    frozen_samples = samples()
    if args.sample_kinds:
        wanted = {item.strip() for item in args.sample_kinds.split(",") if item.strip()}
        available = {row["kind"] for row in frozen_samples}
        if not wanted or not wanted <= available:
            raise RuntimeError("unknown --sample-kinds: " + ",".join(sorted(wanted - available)))
        frozen_samples = [row for row in frozen_samples if row["kind"] in wanted]
    atomic_json(
        args.out / "run_manifest.json",
        {
            "created_at": now(),
            "provider": cfg["DCCER_API_PROVIDER"],
            "base_url": base,
            "endpoint_host": parsed.hostname,
            "configured_model": configured_model,
            "required_requested_model": FROZEN_REQUESTED_MODEL,
            "required_actual_model": REQUIRED_ACTUAL_MODEL,
            "config_version": cfg["DCCER_API_CONFIG_VERSION"],
            "routes": routes,
            "formal_ledgers_read_only": True,
            "formal_results_mutated": False,
            "api_key_recorded": False,
            "samples": [
                {key: row[key] for key in ("kind", "task_id", "payload_sha256", "formal_payload_unchanged")}
                for row in frozen_samples
            ],
        },
    )

    for route in routes:
        client = RouteClient(base, key, route)
        try:
            started = time.monotonic()
            try:
                status, models, elapsed = client.models()
                listed = configured_model in models or FROZEN_REQUESTED_MODEL in models
                db.execute(
                    "INSERT OR REPLACE INTO route_checks VALUES(?,?,?,?,?,?,?,?,?,?)",
                    (route, now(), "COMPLETED" if status == 200 else "HTTP_ERROR", status, elapsed, int(listed), "", parsed.hostname or "", cfg["DCCER_API_PROVIDER"], cfg["DCCER_API_CONFIG_VERSION"]),
                )
            except BaseException as exc:
                db.execute(
                    "INSERT OR REPLACE INTO route_checks VALUES(?,?,?,?,?,?,?,?,?,?)",
                    (route, now(), "TECHNICAL_FAILURE", getattr(exc, "status_code", None), round(time.monotonic() - started, 3), 0, exception_chain(exc), parsed.hostname or "", cfg["DCCER_API_PROVIDER"], cfg["DCCER_API_CONFIG_VERSION"]),
                )
            db.commit()
            for sample in frozen_samples:
                diagnostic_id = hashlib.sha256((cfg["DCCER_API_CONFIG_VERSION"] + "\n" + route + "\n" + sample["task_id"]).encode()).hexdigest()
                db.execute(
                    "INSERT INTO attempts(diagnostic_id,route,sample_kind,source_task_id,payload_sha256,intent_at,status,provider,endpoint_host,config_version,formal_payload_unchanged) VALUES(?,?,?,?,?,?,?,?,?,?,?)",
                    (diagnostic_id, route, sample["kind"], sample["task_id"], sample["payload_sha256"], now(), "INTENT", cfg["DCCER_API_PROVIDER"], parsed.hostname or "", cfg["DCCER_API_CONFIG_VERSION"], int(sample["formal_payload_unchanged"])),
                )
                db.commit()
                started = time.monotonic()
                try:
                    result = client.completion(sample["payload"])
                    text = result["text"]
                    if sample["expects_json"]:
                        if not isinstance(json.loads(text), dict):
                            raise RuntimeError("JSON response is not an object")
                    if not text or not result["finish_reason"] or not result["usage"]:
                        raise RuntimeError("incomplete streaming response")
                    status = "COMPLETED" if result["model_actual"] == REQUIRED_ACTUAL_MODEL else "MODEL_IDENTITY_MISMATCH"
                    response_path = args.out / "responses" / f"{route}_{diagnostic_id}.json"
                    atomic_json(
                        response_path,
                        {
                            "diagnostic_id": diagnostic_id,
                            "route": route,
                            "sample_kind": sample["kind"],
                            "source_task_id": sample["task_id"],
                            "text": text,
                            "model_actual": result["model_actual"],
                            "finish_reason": result["finish_reason"],
                            "usage": result["usage"],
                            "provider_request_id": result["provider_request_id"],
                            "completion_id": result["completion_id"],
                            "formal_payload_unchanged": sample["formal_payload_unchanged"],
                            "potential_duplicate_billing": True,
                        },
                    )
                    usage = result["usage"]
                    db.execute(
                        "UPDATE attempts SET finished_at=?,status=?,http_status=?,provider_request_id=?,completion_id=?,model_actual=?,prompt_tokens=?,completion_tokens=?,first_chunk_seconds=?,elapsed_seconds=?,finish_reason=?,response_sha256=?,rate_limit_headers_json=? WHERE diagnostic_id=?",
                        (now(), status, result["http_status"], result["provider_request_id"], result["completion_id"], result["model_actual"], usage.get("prompt_tokens"), usage.get("completion_tokens"), result["first_chunk_seconds"], result["elapsed_seconds"], result["finish_reason"], hashlib.sha256(text.encode()).hexdigest(), json.dumps(result["rate_limit_headers"], ensure_ascii=False), diagnostic_id),
                    )
                except BaseException as exc:
                    db.execute(
                        "UPDATE attempts SET finished_at=?,status='TECHNICAL_FAILURE',http_status=?,elapsed_seconds=?,error_chain=?,error_message=? WHERE diagnostic_id=?",
                        (now(), getattr(exc, "status_code", None), round(time.monotonic() - started, 3), exception_chain(exc), str(exc)[:300], diagnostic_id),
                    )
                db.commit()
                row = db.execute("SELECT route,sample_kind,status,http_status,model_actual,first_chunk_seconds,elapsed_seconds,error_chain FROM attempts WHERE diagnostic_id=?", (diagnostic_id,)).fetchone()
                print(json.dumps(list(row), ensure_ascii=False), flush=True)
        finally:
            client.close()

    summary: dict[str, Any] = {
        "status": "COMPATIBILITY_PROBE_COMPLETE",
        "completed_at": now(),
        "provider": cfg["DCCER_API_PROVIDER"],
        "base_url": base,
        "configured_model": configured_model,
        "required_actual_model": REQUIRED_ACTUAL_MODEL,
        "formal_ledger_mutations": 0,
        "api_key_recorded": False,
        "routes": {},
    }
    for route in routes:
        check = db.execute("SELECT status,http_status,elapsed_seconds,model_listed,error_chain FROM route_checks WHERE route=?", (route,)).fetchone()
        rows = db.execute("SELECT sample_kind,status,http_status,model_actual,first_chunk_seconds,elapsed_seconds,prompt_tokens,completion_tokens,error_chain FROM attempts WHERE route=? ORDER BY rowid", (route,)).fetchall()
        formal = [row for row in rows if row[0] != "JSON_SCHEMA_CAPABILITY_ONLY"]
        openie = [row for row in rows if row[0].startswith("OPENIE_STAGE")]
        fixed_reader = [row for row in rows if row[0] == "FIXED_CONTEXT_READER"]
        dense_reader = [row for row in rows if row[0] == "DENSE_READER"]
        schema_status = next((row[1] for row in rows if row[0] == "JSON_SCHEMA_CAPABILITY_ONLY"), "NOT_RUN")
        auth_ok = bool(check and check[0] == "COMPLETED" and check[1] == 200 and check[3])
        first_values = [row[4] for row in rows if row[4] is not None]
        elapsed_values = [row[5] for row in rows if row[5] is not None]
        summary["routes"][route] = {
            "authentication": list(check) if check else None,
            "attempted": len(rows),
            "completed_exact_model": sum(row[1] == "COMPLETED" for row in rows),
            "formal_payloads_passed": sum(row[1] == "COMPLETED" for row in formal),
            "formal_payload_count": len(formal),
            "json_schema_status": schema_status,
            "success_rate": round(sum(row[1] == "COMPLETED" for row in rows) / len(rows), 4) if rows else None,
            "p50_first_chunk_seconds": statistics.median(first_values) if first_values else None,
            "p90_first_chunk_seconds": sorted(first_values)[max(0, int(len(first_values) * 0.9) - 1)] if first_values else None,
            "p50_elapsed_seconds": statistics.median(elapsed_values) if elapsed_values else None,
            "p90_elapsed_seconds": sorted(elapsed_values)[max(0, int(len(elapsed_values) * 0.9) - 1)] if elapsed_values else None,
            "actual_models": sorted({row[3] for row in rows if row[3]}),
            "http_statuses": sorted({row[2] for row in rows if row[2] is not None}),
            "prompt_tokens": sum(row[6] or 0 for row in rows),
            "completion_tokens": sum(row[7] or 0 for row in rows),
            "error_chains": sorted({row[8] for row in rows if row[8]}),
            "strict_switch_gate": bool(check and check[0] == "COMPLETED" and check[1] == 200 and check[3] and all(row[1] == "COMPLETED" for row in rows)),
            "openie_switch_gate": bool(auth_ok and len(openie) == 4 and all(row[1] == "COMPLETED" for row in openie) and schema_status == "COMPLETED"),
            "fixed_reader_compatibility_gate": bool(auth_ok and len(fixed_reader) == 1 and fixed_reader[0][1] == "COMPLETED"),
            "dense_reader_compatibility_gate": bool(auth_ok and len(dense_reader) == 1 and dense_reader[0][1] == "COMPLETED"),
        }
    summary["any_route_passed_strict_switch_gate"] = any(row["strict_switch_gate"] for row in summary["routes"].values())
    summary["any_route_passed_openie_switch_gate"] = any(row["openie_switch_gate"] for row in summary["routes"].values())
    summary["scientific_model_identity_verified"] = all(
        model == REQUIRED_ACTUAL_MODEL
        for route in summary["routes"].values()
        for model in route["actual_models"]
    ) and any(route["actual_models"] for route in summary["routes"].values())
    summary["formal_switch_permitted"] = bool(
        configured_model == FROZEN_REQUESTED_MODEL
        and summary["scientific_model_identity_verified"]
        and summary["any_route_passed_strict_switch_gate"]
    )
    summary["openie_switch_permitted"] = bool(
        configured_model == FROZEN_REQUESTED_MODEL
        and summary["scientific_model_identity_verified"]
        and summary["any_route_passed_openie_switch_gate"]
    )
    atomic_json(args.out / "summary.json", summary)
    db.close()
    key = ""
    print(json.dumps(summary, ensure_ascii=False, indent=2))
    raise SystemExit(0 if summary["openie_switch_permitted"] else 2)


if __name__ == "__main__":
    main()
