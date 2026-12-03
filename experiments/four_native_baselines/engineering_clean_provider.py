"""Shared USD 1 hard cap and raw-response recording for clean QA batches."""
from __future__ import annotations

import json
import os
import threading
from http.server import ThreadingHTTPServer
from pathlib import Path

import httpx
from openai import OpenAI

from experiments.dccer_dev40_native_baseline_execution.dev40_reader import load_secret
from experiments.four_native_baselines.graphrag_budget_proxy import Budget, make_handler


ROOT = Path(__file__).resolve().parents[2]
OUT = ROOT / "runs/four_native_baselines_engineering_completion"
MODEL = "gpt-4o-mini"
CAP_USD = 1.0


class CleanProvider:
    def __init__(self) -> None:
        load_secret(ROOT / ".secrets/dccer_koalaapi.env")
        upstream = os.environ["DCCER_API_BASE_URL"].rstrip("/")
        if upstream.endswith("/v1"):
            upstream = upstream[:-3]
        OUT.mkdir(parents=True, exist_ok=True)
        self.budget = Budget(CAP_USD, OUT / "api_budget.sqlite", OUT / "api_budget_status.json")
        self.server = ThreadingHTTPServer(
            ("127.0.0.1", 0),
            make_handler(self.budget, upstream, os.environ["DCCER_API_KEY"], OUT / "provider_raw"),
        )
        self.thread = threading.Thread(target=self.server.serve_forever, daemon=True)
        self.thread.start()
        self.http = httpx.Client(trust_env=False, timeout=180)
        self.client = OpenAI(
            api_key="budget-proxy-route", base_url=f"http://127.0.0.1:{self.server.server_address[1]}/v1",
            max_retries=0, http_client=self.http,
        )

    def ask(self, messages: list[dict[str, str]], max_tokens: int = 100) -> dict:
        response = self.client.chat.completions.create(
            model=MODEL, messages=messages, temperature=0, max_tokens=max_tokens,
        )
        raw = response.model_dump()
        usage = raw.get("usage") or {}
        return {
            "raw_response": raw,
            "answer_raw": (response.choices[0].message.content or "") if response.choices else "",
            "model_requested": MODEL,
            "model_actual": response.model,
            "provider_request_id": getattr(response, "_request_id", None),
            "prompt_tokens": int(usage.get("prompt_tokens") or 0),
            "completion_tokens": int(usage.get("completion_tokens") or 0),
        }

    def close(self) -> None:
        self.client.close()
        self.http.close()
        self.server.shutdown()
        self.server.server_close()
        self.budget.db.close()

    def __enter__(self):
        return self

    def __exit__(self, *_exc) -> None:
        self.close()


def budget_report() -> dict:
    status_path = OUT / "api_budget_status.json"
    return json.loads(status_path.read_text()) if status_path.exists() else {"cap_usd": CAP_USD, "charged_or_uncertain_usd": 0}
