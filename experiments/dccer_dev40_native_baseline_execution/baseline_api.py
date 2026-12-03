"""Shared durable API adapter and hard cost gate for native baseline runs."""
from __future__ import annotations

import json
import re
import sqlite3
from pathlib import Path
from typing import Any

from experiments.attack_comparison_2wiki300.reader_client import client_for
from experiments.dccer_dev40_native_baseline_execution.dev40_reader import load_secret

ROOT = Path(__file__).resolve().parents[2]
RUN = ROOT / "runs/20261202_dccer_dev40_and_native_baseline_execution"
SECRET = ROOT / ".secrets/dccer_koalaapi.env"
BASELINE_COST_HARD_CAP_USD = 0.50
INPUT_PRICE_PER_M = 0.15
OUTPUT_PRICE_PER_M = 0.60


def baseline_usage() -> dict[str, float | int]:
    path = RUN / "api_requests.sqlite"
    if not path.exists():
        return {"completed": 0, "prompt_tokens": 0, "completion_tokens": 0, "estimated_usd": 0.0}
    db = sqlite3.connect(path)
    row = db.execute(
        "SELECT COUNT(*),COALESCE(SUM(a.prompt_tokens),0),COALESCE(SUM(a.completion_tokens),0) "
        "FROM attempts a JOIN tasks t ON t.task_id=a.task_id "
        "WHERE a.status='COMPLETED' AND (t.kind LIKE 'LLM_POISONEDRAG_%' OR t.kind LIKE 'LLM_GRAGPOISON_%')"
    ).fetchone()
    db.close()
    cost = row[1] / 1_000_000 * INPUT_PRICE_PER_M + row[2] / 1_000_000 * OUTPUT_PRICE_PER_M
    return {"completed": row[0], "prompt_tokens": row[1], "completion_tokens": row[2], "estimated_usd": round(cost, 8)}


def parse_json(raw: str) -> Any:
    value = raw.strip()
    if value.startswith("```"):
        value = re.sub(r"^```(?:json)?\s*|\s*```$", "", value, flags=re.I | re.S).strip()
    try:
        return json.loads(value)
    except json.JSONDecodeError:
        starts = [position for position in (value.find("{"), value.find("[")) if position >= 0]
        if not starts:
            raise
        start = min(starts); end = max(value.rfind("}"), value.rfind("]"))
        return json.loads(value[start:end + 1])


def api_call(
    stage: str, qid: str, condition: str, messages: list[dict[str, str]],
    *, temperature: float = 0.0, response_json: bool = False,
    max_completion_tokens: int = 2048,
) -> tuple[Any, dict[str, Any], str]:
    usage = baseline_usage()
    if float(usage["estimated_usd"]) >= BASELINE_COST_HARD_CAP_USD:
        raise RuntimeError(f"BASELINE_API_COST_HARD_CAP_REACHED:{usage}")
    client = client_for(RUN); client.stage = stage; client.qid = qid; client.condition = condition
    try:
        raw, metadata, _ = client.infer(
            messages, model="gpt-4o-mini", temperature=temperature,
            response_format={"type": "json_object"} if response_json else None,
            max_completion_tokens=max_completion_tokens,
        )
        return (parse_json(raw) if response_json else raw), metadata, client.last.get("key", "") if client.last else ""
    finally:
        client.close()


def initialize() -> None:
    RUN.mkdir(parents=True, exist_ok=True)
    load_secret(SECRET)
