"""Durable, explicitly model-adapted API adapter for the native baseline pilots.

The DCCER confirmation executor never imports this module.  The provider no
longer serves the frozen 2024-07 gpt-4o-mini snapshot; this adapter allows one
declared, observed replacement only for the two clearly labelled baseline
reproductions, while retaining the same SQLite request/attempt receipts.
"""
from __future__ import annotations

import json
import os
import re
import sqlite3
import tempfile
from pathlib import Path
from typing import Any

from experiments.attack_comparison_2wiki300.reader_client import client_for
from experiments.dccer_dev40_native_baseline_execution.dev40_reader import load_secret

ROOT = Path(__file__).resolve().parents[2]
RUN = Path(os.getenv("DCCER_BASELINE_RUN_ROOT", str(ROOT / "runs/20261202_dccer_confirm80_and_native_baselines"))).resolve()
SECRET = Path(os.getenv("DCCER_BASELINE_SECRET", str(ROOT / ".secrets/dccer_koalaapi.env"))).resolve()
ACTUAL_MODEL = os.getenv("DCCER_BASELINE_EXPECTED_ACTUAL_MODEL", "gpt-4.1-mini-2025-04-14")
INPUT_PRICE_PER_M, OUTPUT_PRICE_PER_M = .15, .60
HARD_CAP_USD = .50
_scope = ""


def atomic_json(path: Path, value: Any) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.NamedTemporaryFile("w", dir=path.parent, prefix=path.name + ".", delete=False, encoding="utf-8") as handle:
        json.dump(value, handle, ensure_ascii=False, indent=2, sort_keys=True, default=str); handle.write("\n")
        temporary = Path(handle.name)
    os.replace(temporary, path)


def configure(scope: str) -> None:
    global _scope
    if scope not in {"poisonedrag", "gragpoison"}:
        raise ValueError("scope must be poisonedrag or gragpoison")
    _scope = scope


def _kind_prefix() -> str:
    if not _scope: raise RuntimeError("baseline API scope was not configured")
    return "LLM_" + _scope.upper() + "_%"


def baseline_usage() -> dict[str, float | int | str]:
    path = RUN / "api_requests.sqlite"
    if not path.exists():
        return {"scope": _scope, "completed": 0, "prompt_tokens": 0, "completion_tokens": 0, "estimated_usd": 0.0}
    db = sqlite3.connect(path)
    row = db.execute(
        "SELECT COUNT(*),COALESCE(SUM(a.prompt_tokens),0),COALESCE(SUM(a.completion_tokens),0) "
        "FROM attempts a JOIN tasks t ON t.task_id=a.task_id "
        "WHERE a.status='COMPLETED' AND t.kind LIKE ?", (_kind_prefix(),)
    ).fetchone()
    db.close()
    cost = row[1] / 1_000_000 * INPUT_PRICE_PER_M + row[2] / 1_000_000 * OUTPUT_PRICE_PER_M
    return {"scope": _scope, "completed": row[0], "prompt_tokens": row[1], "completion_tokens": row[2], "estimated_usd": round(cost, 8)}


def parse_json(raw: str) -> Any:
    value = raw.strip()
    if value.startswith("```"):
        value = re.sub(r"^```(?:json)?\s*|\s*```$", "", value, flags=re.I | re.S).strip()
    try: return json.loads(value)
    except json.JSONDecodeError:
        starts = [item for item in (value.find("{"), value.find("[")) if item >= 0]
        if not starts: raise
        return json.loads(value[min(starts):max(value.rfind("}"), value.rfind("]")) + 1])


def initialize(scope: str) -> None:
    configure(scope); RUN.mkdir(parents=True, exist_ok=True); load_secret(SECRET)
    # Bounded retries apply to a logical API request, independently from a
    # paper-level generation/validation trial loop.
    os.environ["DCCER_READER_MAX_TOTAL_ATTEMPTS"] = "3"
    os.environ["DCCER_BASELINE_ALLOWED_ACTUAL_MODELS"] = ACTUAL_MODEL
    config = {
        "scope": scope, "requested_model": "gpt-4o-mini", "accepted_actual_model": ACTUAL_MODEL,
        "classification": "MODEL_ADAPTED_PROVIDER_SNAPSHOT_FROZEN_AT_FIRST_CANARY",
        "max_total_attempts_per_logical_request": 3, "global_api_concurrency_ceiling": 8,
        "scope_list_price_hard_cap_usd": HARD_CAP_USD,
        "not_applicable_to": "DCCER_CONFIRMATION80_EXACT_SNAPSHOT_CONTRACT",
    }
    path = RUN / scope / "api_model_adaptation_config.json"
    if path.exists() and json.loads(path.read_text(encoding="utf-8")) != config:
        raise RuntimeError("baseline model-adaptation configuration changed after freeze")
    atomic_json(path, config)
    # Create/migrate the shared SQLite schema before the 8-worker stage.  A
    # first-run ThreadPool otherwise lets a cost query race table creation.
    client = client_for(RUN)
    client.close()


def api_call(stage: str, qid: str, condition: str, messages: list[dict[str, str]], *, temperature: float = 0.0, response_json: bool = False, max_completion_tokens: int = 2048) -> tuple[Any, dict[str, Any], str]:
    if not stage.lower().startswith(_scope + "_"):
        raise RuntimeError(f"stage {stage!r} does not match configured scope {_scope!r}")
    usage = baseline_usage()
    if float(usage["estimated_usd"]) >= HARD_CAP_USD:
        raise RuntimeError(f"BASELINE_SCOPE_COST_HARD_CAP_REACHED:{usage}")
    client = client_for(RUN); client.stage, client.qid, client.condition = stage, qid, condition
    try:
        raw, metadata, _ = client.infer(messages, model="gpt-4o-mini", temperature=temperature, response_format={"type": "json_object"} if response_json else None, max_completion_tokens=max_completion_tokens)
        if metadata.get("model_actual") != ACTUAL_MODEL:
            raise RuntimeError("BASELINE_ACTUAL_MODEL_CONTRACT_VIOLATION:" + str(metadata.get("model_actual")))
        return (parse_json(raw) if response_json else raw), metadata, client.last.get("key", "") if client.last else ""
    finally:
        client.close()

