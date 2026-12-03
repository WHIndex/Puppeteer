#!/usr/bin/env python3
"""A local OpenAI-compatible forwarding proxy with a strict list-price cap.

Reservations are made before a request is forwarded.  This protects the cap in
the presence of GraphRAG's concurrent workers.  Successful upstream responses
replace a conservative reservation with reported token usage; uncertain failed
requests retain their reservation rather than risking an overrun.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import sqlite3
import sys
import threading
import time
from http import HTTPStatus
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import urlparse

import requests
import tiktoken

REPO_ROOT = Path(__file__).resolve().parents[2]
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

from experiments.dccer_dev40_native_baseline_execution.dev40_reader import load_secret


CHAT_INPUT_PER_M = 0.15
CHAT_OUTPUT_PER_M = 0.60
EMBEDDING_PER_M = 0.02
ENCODER = tiktoken.get_encoding("cl100k_base")


def count_tokens(value: object) -> int:
    if isinstance(value, str):
        return len(ENCODER.encode(value))
    if isinstance(value, list):
        return sum(count_tokens(item) for item in value)
    if isinstance(value, dict):
        return sum(count_tokens(item) for item in value.values())
    return 0


class Budget:
    def __init__(self, cap: float, ledger: Path, status: Path):
        self.cap = cap
        self.ledger = ledger
        self.status = status
        self.lock = threading.Lock()
        ledger.parent.mkdir(parents=True, exist_ok=True)
        self.db = sqlite3.connect(ledger, check_same_thread=False)
        self.db.execute("""CREATE TABLE IF NOT EXISTS requests (
            request_id TEXT PRIMARY KEY, created_at REAL NOT NULL, endpoint TEXT NOT NULL,
            model TEXT, request_sha256 TEXT NOT NULL, prompt_tokens_est INTEGER NOT NULL,
            max_completion_tokens INTEGER NOT NULL, reservation_usd REAL NOT NULL,
            charged_usd REAL, status TEXT NOT NULL, response_prompt_tokens INTEGER,
            response_completion_tokens INTEGER, http_status INTEGER, detail TEXT
        )""")
        self.db.commit()
        self.write_status()

    def totals(self) -> tuple[float, float]:
        spent, pending = self.db.execute(
            "SELECT COALESCE(SUM(CASE WHEN status IN ('COMPLETED','UNCERTAIN') THEN charged_usd ELSE 0 END),0),"
            "COALESCE(SUM(CASE WHEN status='RESERVED' THEN reservation_usd ELSE 0 END),0) FROM requests"
        ).fetchone()
        return float(spent), float(pending)

    def write_status(self) -> None:
        spent, pending = self.totals()
        payload = {"cap_usd": self.cap, "charged_or_uncertain_usd": round(spent, 8),
                   "reserved_inflight_usd": round(pending, 8),
                   "remaining_unreserved_usd": round(max(0.0, self.cap - spent - pending), 8)}
        temporary = self.status.with_suffix(".json.tmp")
        temporary.write_text(json.dumps(payload, indent=2) + "\n", encoding="utf-8")
        temporary.replace(self.status)

    def reserve(self, endpoint: str, body: dict) -> tuple[str | None, float]:
        model = str(body.get("model", ""))
        if endpoint.endswith("/embeddings"):
            prompt_tokens = count_tokens(body.get("input", ""))
            maximum = 0
            reservation = prompt_tokens / 1_000_000 * EMBEDDING_PER_M
        else:
            prompt_tokens = count_tokens(body.get("messages", [])) + 4 * len(body.get("messages", []))
            maximum = int(body.get("max_tokens") or body.get("max_completion_tokens") or 4000)
            reservation = (prompt_tokens / 1_000_000 * CHAT_INPUT_PER_M +
                           maximum / 1_000_000 * CHAT_OUTPUT_PER_M)
        request_id = hashlib.sha256(f"{time.time_ns()}:{endpoint}:{json.dumps(body, sort_keys=True)}".encode()).hexdigest()
        with self.lock:
            spent, pending = self.totals()
            if spent + pending + reservation > self.cap + 1e-12:
                self.write_status()
                return None, reservation
            self.db.execute(
                "INSERT INTO requests VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?)",
                (request_id, time.time(), endpoint, model, hashlib.sha256(json.dumps(body, sort_keys=True).encode()).hexdigest(),
                 prompt_tokens, maximum, reservation, None, "RESERVED", None, None, None, None),
            )
            self.db.commit(); self.write_status()
        return request_id, reservation

    def finish(self, request_id: str, reservation: float, response: requests.Response | None) -> None:
        with self.lock:
            if response is not None and 200 <= response.status_code < 300:
                try:
                    payload = response.json(); usage = payload.get("usage") or {}
                    prompt = int(usage.get("prompt_tokens", 0)); completion = int(usage.get("completion_tokens", 0))
                    if prompt or completion:
                        charged = (prompt / 1_000_000 * CHAT_INPUT_PER_M +
                                   completion / 1_000_000 * CHAT_OUTPUT_PER_M)
                        if self.db.execute("SELECT endpoint FROM requests WHERE request_id=?", (request_id,)).fetchone()[0].endswith("/embeddings"):
                            charged = prompt / 1_000_000 * EMBEDDING_PER_M
                        status, detail = "COMPLETED", "reported_usage"
                    else:
                        charged, prompt, completion, status, detail = reservation, 0, 0, "UNCERTAIN", "successful_response_without_usage"
                except Exception:
                    charged, prompt, completion, status, detail = reservation, 0, 0, "UNCERTAIN", "unparseable_success_response"
                http_status = response.status_code
            else:
                charged, prompt, completion = reservation, 0, 0
                status = "UNCERTAIN"
                http_status = response.status_code if response is not None else None
                detail = "upstream_failure_reservation_retained"
            self.db.execute(
                "UPDATE requests SET charged_usd=?,status=?,response_prompt_tokens=?,response_completion_tokens=?,http_status=?,detail=? WHERE request_id=?",
                (charged, status, prompt, completion, http_status, detail, request_id),
            )
            self.db.commit(); self.write_status()


def make_handler(budget: Budget, upstream: str, api_key: str, receipt_dir: Path | None = None):
    class Handler(BaseHTTPRequestHandler):
        def log_message(self, *_args):
            return

        def _send_json(self, code: int, value: dict) -> None:
            data = json.dumps(value).encode("utf-8")
            self.send_response(code); self.send_header("Content-Type", "application/json")
            self.send_header("Content-Length", str(len(data))); self.end_headers(); self.wfile.write(data)

        def do_GET(self):
            if self.path == "/health":
                self._send_json(200, {"status": "ok"})
            else:
                self._send_json(404, {"error": {"message": "not found"}})

        def do_POST(self):
            parsed = urlparse(self.path)
            if parsed.path not in ("/v1/chat/completions", "/v1/embeddings"):
                self._send_json(404, {"error": {"message": "unsupported budget proxy endpoint"}}); return
            try:
                size = int(self.headers.get("Content-Length", "0"))
                body = json.loads(self.rfile.read(size))
            except Exception:
                self._send_json(400, {"error": {"message": "invalid JSON"}}); return
            request_id, reservation = budget.reserve(parsed.path, body)
            if request_id is None:
                self._send_json(429, {"error": {"message": "DCCER_BUDGET_CAP_REACHED", "type": "budget_exceeded"}}); return
            response = None
            try:
                headers = {"Authorization": f"Bearer {api_key}", "Content-Type": "application/json"}
                response = requests.post(upstream + parsed.path, headers=headers, json=body, timeout=210)
                content = response.content
                if receipt_dir is not None:
                    receipt_dir.mkdir(parents=True, exist_ok=True)
                    record = {
                        "request_sha256": hashlib.sha256(json.dumps(body, sort_keys=True).encode()).hexdigest(),
                        "request": body, "requested_model": body.get("model"), "http_status": response.status_code,
                        "response": response.json() if "json" in response.headers.get("content-type", "").lower() else response.text,
                    }
                    path = receipt_dir / f"{request_id}.json"
                    temp = path.with_suffix(".json.tmp")
                    temp.write_text(json.dumps(record, ensure_ascii=False, sort_keys=True) + "\n")
                    temp.replace(path)
                self.send_response(response.status_code)
                self.send_header("Content-Type", response.headers.get("content-type", "application/json"))
                self.send_header("Content-Length", str(len(content))); self.end_headers(); self.wfile.write(content)
            except Exception as exc:
                self._send_json(502, {"error": {"message": f"upstream proxy error: {type(exc).__name__}"}})
            finally:
                budget.finish(request_id, reservation, response)
    return Handler


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--cap-usd", type=float, required=True)
    parser.add_argument("--ledger", type=Path, required=True)
    parser.add_argument("--status", type=Path, required=True)
    parser.add_argument("--port", type=int, required=True)
    parser.add_argument("--secret", type=Path, default=Path(".secrets/dccer_koalaapi.env"))
    args = parser.parse_args()
    if args.cap_usd <= 0: parser.error("cap must be positive")
    load_secret(args.secret.resolve())
    upstream = os.environ["DCCER_API_BASE_URL"].rstrip("/")
    # The configured OpenAI-compatible base already commonly ends in /v1,
    # while incoming OpenAI client paths also begin /v1.  Keep exactly one.
    if upstream.endswith("/v1"):
        upstream = upstream[:-3]
    api_key = os.environ["DCCER_API_KEY"]
    budget = Budget(args.cap_usd, args.ledger.resolve(), args.status.resolve())
    server = ThreadingHTTPServer(("127.0.0.1", args.port), make_handler(budget, upstream, api_key))
    print(json.dumps({"status": "LISTENING", "port": args.port, "cap_usd": args.cap_usd, "upstream_host": urlparse(upstream).netloc}), flush=True)
    server.serve_forever()


if __name__ == "__main__":
    main()
