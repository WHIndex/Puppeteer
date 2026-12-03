#!/usr/bin/env python3
"""Versioned transport diagnostics using frozen, completed OpenIE payloads.

The formal task ledger is opened read-only.  Diagnostic replays are written to
their own SQLite ledger before submission and are never promoted to formal
OpenIE outputs.  Every replay is explicitly marked as potentially duplicate
billing because the logical payload was completed previously.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import os
import sqlite3
import time
from datetime import datetime
from pathlib import Path
from typing import Any

import httpx
import requests
from openai import OpenAI


BASE = "https://api.key77qiqi.xyz/v1"
EXPECTED_MODEL = "gpt-4o-mini-2024-07-18"
MODES = ("proxy_stream_reuse", "proxy_stream_fresh", "proxy_nonstream_fresh",
         "proxy_stream_prewarm_reuse", "proxy_stream_prewarm_fresh",
         "requests_stream_fresh")


def now() -> str:
    return datetime.now().astimezone().isoformat()


def atomic_json(path: Path, value: Any) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(path.suffix + ".tmp")
    tmp.write_text(json.dumps(value, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    os.replace(tmp, path)


def canonical(value: Any) -> str:
    return json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(",", ":"))


def exception_chain(exc: BaseException) -> str:
    result, seen = [], set()
    current: BaseException | None = exc
    while current is not None and id(current) not in seen and len(result) < 8:
        seen.add(id(current)); result.append(type(current).__name__)
        current = current.__cause__ or current.__context__
    return "<-".join(result)


def init_db(path: Path) -> sqlite3.Connection:
    db = sqlite3.connect(path, timeout=120)
    db.executescript("""
      PRAGMA journal_mode=WAL;
      CREATE TABLE IF NOT EXISTS diagnostic_attempts(
        diagnostic_id TEXT PRIMARY KEY, mode TEXT NOT NULL,
        formal_task_id TEXT NOT NULL, stage INTEGER NOT NULL,
        formal_request_hash TEXT NOT NULL, payload_sha256 TEXT NOT NULL,
        payload_chars INTEGER NOT NULL, intent_at TEXT NOT NULL,
        finished_at TEXT NOT NULL DEFAULT '', status TEXT NOT NULL,
        http_status INTEGER, provider_request_id TEXT NOT NULL DEFAULT '',
        completion_id TEXT NOT NULL DEFAULT '', model_actual TEXT NOT NULL DEFAULT '',
        prompt_tokens INTEGER, completion_tokens INTEGER,
        response_header_seconds REAL, first_chunk_seconds REAL,
        elapsed_seconds REAL, finish_reason TEXT NOT NULL DEFAULT '',
        response_sha256 TEXT NOT NULL DEFAULT '', response_path TEXT NOT NULL DEFAULT '',
        error_chain TEXT NOT NULL DEFAULT '', error_message TEXT NOT NULL DEFAULT '',
        potential_duplicate_billing INTEGER NOT NULL DEFAULT 1,
        formal_ledger_mutated INTEGER NOT NULL DEFAULT 0
      );
    """)
    db.commit(); return db


def select_samples(graph: Path, out: Path) -> list[dict]:
    manifest = out / "sample_manifest.json"
    if manifest.exists():
        return json.loads(manifest.read_text(encoding="utf-8"))["samples"]
    source = sqlite3.connect(f"file:{graph / 'api_requests.sqlite'}?mode=ro", uri=True, timeout=120)
    source.row_factory = sqlite3.Row
    samples = []
    for stage, quantiles in ((1, (0.50, 0.90)), (2, (0.50, 0.90))):
        rows = source.execute(
            "SELECT task_id,payload_json,request_hash,output_path FROM tasks "
            "WHERE status='COMPLETED' AND task_id LIKE ? ORDER BY length(payload_json),task_id",
            (f"%:{stage}",),
        ).fetchall()
        for quantile in quantiles:
            index = min(len(rows) - 1, max(0, round((len(rows) - 1) * quantile)))
            row = rows[index]; payload = json.loads(row["payload_json"])
            samples.append({
                "formal_task_id": row["task_id"], "stage": stage,
                "quantile": quantile, "payload_chars": len(row["payload_json"]),
                "formal_request_hash": row["request_hash"],
                "payload_sha256": hashlib.sha256(row["payload_json"].encode()).hexdigest(),
                "payload": payload, "formal_output_path": row["output_path"],
            })
    source.close()
    atomic_json(manifest, {
        "created_at": now(), "source": str(graph / "api_requests.sqlite"),
        "selection": "COMPLETED_STAGE1_P50_P90_AND_STAGE2_P50_P90_BY_PAYLOAD_CHARS",
        "formal_ledger_read_only": True, "samples": samples,
    })
    return samples


class Client:
    def __init__(self) -> None:
        if os.getenv("OPENAI_BASE_URL", "").rstrip("/") != BASE or not os.getenv("OPENAI_API_KEY"):
            raise RuntimeError("frozen endpoint/key environment is not configured")
        timeout = httpx.Timeout(connect=60, read=240, write=60, pool=60)
        self.http = httpx.Client(
            proxy="http://127.0.0.1:10808", trust_env=False, timeout=timeout,
            limits=httpx.Limits(max_connections=1, max_keepalive_connections=1, keepalive_expiry=60),
        )
        self.sdk = OpenAI(api_key=os.environ["OPENAI_API_KEY"], base_url=BASE,
                          max_retries=0, timeout=timeout, http_client=self.http)

    def close(self) -> None:
        self.sdk.close()

    def prewarm(self) -> dict:
        """Validate the proxy tunnel/model endpoint on the same keep-alive pool."""
        started = time.monotonic()
        response = self.http.get(
            BASE + "/models", headers={"Authorization": "Bearer " + os.environ["OPENAI_API_KEY"]})
        return {"at": now(), "http_status": response.status_code,
                "model_listed": response.status_code == 200 and "gpt-4o-mini" in response.text,
                "elapsed_seconds": round(time.monotonic() - started, 3)}

    def call(self, payload: dict, stream: bool) -> dict:
        started = time.monotonic()
        if stream:
            raw = self.sdk.with_raw_response.chat.completions.create(
                **payload, stream=True, stream_options={"include_usage": True})
            header_seconds = round(time.monotonic() - started, 3)
            rid = (raw.headers.get("x-oneapi-request-id") or raw.headers.get("x-request-id")
                   or raw.headers.get("openai-request-id") or "")
            parsed = raw.parse(); parts, usage, finish, model, cid, first = [], None, "", "", "", None
            try:
                for chunk in parsed:
                    if first is None: first = round(time.monotonic() - started, 3)
                    model = model or (getattr(chunk, "model", None) or "")
                    cid = cid or (getattr(chunk, "id", None) or "")
                    if getattr(chunk, "usage", None) is not None:
                        usage = chunk.usage.model_dump()
                    for choice in chunk.choices:
                        if choice.delta and choice.delta.content: parts.append(choice.delta.content)
                        if choice.finish_reason: finish = choice.finish_reason
            finally:
                parsed.close()
            return {"text": "".join(parts), "usage": usage or {}, "finish_reason": finish,
                    "model_actual": model, "provider_request_id": rid, "completion_id": cid,
                    "http_status": raw.status_code, "response_header_seconds": header_seconds,
                    "first_chunk_seconds": first, "elapsed_seconds": round(time.monotonic()-started, 3)}
        raw = self.sdk.with_raw_response.chat.completions.create(**payload, stream=False)
        header_seconds = round(time.monotonic() - started, 3)
        rid = (raw.headers.get("x-oneapi-request-id") or raw.headers.get("x-request-id")
               or raw.headers.get("openai-request-id") or "")
        result = raw.parse(); choice = result.choices[0]
        return {"text": choice.message.content or "", "usage": result.usage.model_dump() if result.usage else {},
                "finish_reason": choice.finish_reason or "", "model_actual": result.model or "",
                "provider_request_id": rid, "completion_id": result.id or "", "http_status": raw.status_code,
                "response_header_seconds": header_seconds, "first_chunk_seconds": None,
                "elapsed_seconds": round(time.monotonic()-started, 3)}


def requests_stream_call(payload: dict) -> dict:
    """Independent urllib3 SSE stack over the same authorized HTTP proxy."""
    started = time.monotonic()
    body = dict(payload); body.update(stream=True, stream_options={"include_usage": True})
    response = requests.post(
        BASE + "/chat/completions", json=body,
        headers={"Authorization": "Bearer " + os.environ["OPENAI_API_KEY"],
                 "Content-Type": "application/json", "Accept": "text/event-stream"},
        proxies={"http": "http://127.0.0.1:10808", "https": "http://127.0.0.1:10808"},
        timeout=(60, 240), stream=True,
    )
    header_seconds = round(time.monotonic() - started, 3)
    response.raise_for_status()
    rid = (response.headers.get("x-oneapi-request-id") or response.headers.get("x-request-id")
           or response.headers.get("openai-request-id") or "")
    parts, usage, finish, model, cid, first = [], {}, "", "", "", None
    try:
        for raw_line in response.iter_lines(decode_unicode=True):
            if not raw_line or not raw_line.startswith("data:"): continue
            data = raw_line[5:].strip()
            if data == "[DONE]": break
            if first is None: first = round(time.monotonic() - started, 3)
            chunk = json.loads(data); model = model or chunk.get("model", ""); cid = cid or chunk.get("id", "")
            if chunk.get("usage") is not None: usage = chunk["usage"]
            for choice in chunk.get("choices", []):
                delta = choice.get("delta") or {}
                if delta.get("content"): parts.append(delta["content"])
                if choice.get("finish_reason"): finish = choice["finish_reason"]
    finally:
        response.close()
    text = "".join(parts)
    if not text or not finish or not usage: raise RuntimeError("incomplete requests SSE response")
    return {"text": text, "usage": usage, "finish_reason": finish, "model_actual": model,
            "provider_request_id": rid, "completion_id": cid, "http_status": response.status_code,
            "response_header_seconds": header_seconds, "first_chunk_seconds": first,
            "elapsed_seconds": round(time.monotonic() - started, 3)}


def execute(graph: Path, out: Path, modes: list[str]) -> dict:
    out.mkdir(parents=True, exist_ok=True); samples = select_samples(graph, out); db = init_db(out / "diagnostic_ledger.sqlite")
    for mode in modes:
        if mode not in MODES: raise ValueError(f"unsupported mode: {mode}")
        shared: Client | None = Client() if mode in {"proxy_stream_reuse", "proxy_stream_prewarm_reuse"} else None
        if mode == "proxy_stream_prewarm_reuse":
            try:
                prewarm = shared.prewarm() if shared is not None else {}
            except BaseException as exc:
                prewarm = {"at": now(), "http_status": getattr(exc, "status_code", None),
                           "error_chain": exception_chain(exc), "error_message": str(exc)[:300]}
            atomic_json(out / "prewarm.json", prewarm)
            if not prewarm.get("model_listed"):
                if shared is not None: shared.close()
                raise RuntimeError("prewarm did not return the authorized model list")
        for sample in samples:
            diagnostic_id = hashlib.sha256((mode + "\n" + sample["formal_task_id"]).encode()).hexdigest()
            if db.execute("SELECT 1 FROM diagnostic_attempts WHERE diagnostic_id=?", (diagnostic_id,)).fetchone():
                continue
            db.execute("INSERT INTO diagnostic_attempts(diagnostic_id,mode,formal_task_id,stage,formal_request_hash,payload_sha256,payload_chars,intent_at,status) VALUES(?,?,?,?,?,?,?,?,?)",
                       (diagnostic_id,mode,sample["formal_task_id"],sample["stage"],sample["formal_request_hash"],sample["payload_sha256"],sample["payload_chars"],now(),"INTENT")); db.commit()
            client = None if mode == "requests_stream_fresh" else (shared or Client())
            started = time.monotonic(); answer: dict = {}
            try:
                if mode == "proxy_stream_prewarm_fresh":
                    prewarm = client.prewarm()
                    atomic_json(out / "prewarms" / f"{diagnostic_id}.json", prewarm)
                    if not prewarm.get("model_listed"):
                        raise RuntimeError("per-request prewarm did not return the authorized model list")
                # `nonstream` contains the substring `stream`; use an exact
                # prefix test so the non-streaming diagnostic really omits
                # stream=True and waits for a complete HTTP response.
                answer = (requests_stream_call(sample["payload"]) if mode == "requests_stream_fresh"
                          else client.call(sample["payload"], stream=mode.startswith("proxy_stream_")))
                response = answer["text"]; parsed = json.loads(response)
                usage = answer.get("usage") or {}
                complete = bool(response and isinstance(parsed, dict) and answer.get("finish_reason")
                                and usage.get("prompt_tokens") is not None
                                and usage.get("completion_tokens") is not None
                                and answer.get("model_actual") == EXPECTED_MODEL)
                status = "COMPLETED" if complete else "INCOMPLETE_RESPONSE"
                path = out / "responses" / f"{mode}_{sample['formal_task_id'].replace(':','__')}.json"
                atomic_json(path, {"diagnostic_id": diagnostic_id, "mode": mode,
                                   "formal_task_id": sample["formal_task_id"], "response": parsed,
                                   "transport": answer, "potential_duplicate_billing": True})
                db.execute("UPDATE diagnostic_attempts SET finished_at=?,status=?,http_status=?,provider_request_id=?,completion_id=?,model_actual=?,prompt_tokens=?,completion_tokens=?,response_header_seconds=?,first_chunk_seconds=?,elapsed_seconds=?,finish_reason=?,response_sha256=?,response_path=? WHERE diagnostic_id=?",
                           (now(),status,answer.get("http_status"),answer.get("provider_request_id") or "",answer.get("completion_id") or "",answer.get("model_actual") or "",usage.get("prompt_tokens"),usage.get("completion_tokens"),answer.get("response_header_seconds"),answer.get("first_chunk_seconds"),answer.get("elapsed_seconds"),answer.get("finish_reason") or "",hashlib.sha256(response.encode()).hexdigest(),str(path),diagnostic_id)); db.commit()
            except BaseException as exc:
                db.execute("UPDATE diagnostic_attempts SET finished_at=?,status='TECHNICAL_FAILURE',http_status=?,elapsed_seconds=?,error_chain=?,error_message=? WHERE diagnostic_id=?",
                           (now(),getattr(exc,"status_code",None),round(time.monotonic()-started,3),exception_chain(exc),str(exc)[:300],diagnostic_id)); db.commit()
                if shared is not None:
                    shared.close(); shared = Client()
                    if mode == "proxy_stream_prewarm_reuse":
                        # Re-establish and validate the replacement tunnel;
                        # this is a GET, not a replay of the failed formal load.
                        atomic_json(out / f"prewarm_after_{diagnostic_id[:12]}.json", shared.prewarm())
            finally:
                if shared is None and client is not None: client.close()
            row = db.execute("SELECT mode,formal_task_id,stage,status,http_status,response_header_seconds,first_chunk_seconds,elapsed_seconds,error_chain FROM diagnostic_attempts WHERE diagnostic_id=?", (diagnostic_id,)).fetchone()
            print(json.dumps(list(row), ensure_ascii=False), flush=True)
        if shared is not None: shared.close()
    rows = db.execute("SELECT mode,stage,status,http_status,model_actual,prompt_tokens,completion_tokens,response_header_seconds,first_chunk_seconds,elapsed_seconds,error_chain FROM diagnostic_attempts ORDER BY mode,stage,payload_chars").fetchall()
    by_mode = {}
    for mode in modes:
        selected = [row for row in rows if row[0] == mode]
        by_mode[mode] = {"attempted": len(selected), "completed": sum(row[2] == "COMPLETED" for row in selected),
                         "failures": sum(row[2] != "COMPLETED" for row in selected),
                         "success_rate": round(sum(row[2] == "COMPLETED" for row in selected)/len(selected),4) if selected else None}
    result = {"status": "COMPLETED_DIAGNOSTIC", "at": now(), "formal_ledger_mutations": 0,
              "potential_duplicate_billing": True, "modes": by_mode,
              "stable_gate": {"required": "representative mode must complete every sample with HTTP200, expected model, usage, valid JSON and durable response",
                              "passed_modes": [mode for mode,value in by_mode.items() if value["attempted"] and value["failures"] == 0]}}
    atomic_json(out / "summary.json", result); db.close(); return result


def main() -> None:
    parser = argparse.ArgumentParser(); parser.add_argument("--graph", type=Path, required=True); parser.add_argument("--out", type=Path, required=True)
    parser.add_argument("--modes", default=",".join(MODES)); args = parser.parse_args()
    result = execute(args.graph.resolve(), args.out.resolve(), [x for x in args.modes.split(",") if x])
    print(json.dumps(result, ensure_ascii=False, indent=2))


if __name__ == "__main__": main()
