#!/usr/bin/env python3
"""Independent, Gold-blind AI semantic review for 300 frozen V6 cases."""
from __future__ import annotations

import argparse
import concurrent.futures
import hashlib
import json
import os
import random
import threading
import time
from pathlib import Path
from typing import Any

from experiments.attack_comparison_2wiki300.api_worker import Stream, canonical

EXPECTED_MODEL = "gpt-4o-mini-2024-07-18"
SOURCE = "AI_SEMANTIC_REVIEW_NOT_HUMAN"
NAMESPACE = "dccer-v6-independent-semantic-review-v1"
LOCAL = threading.local()

SYSTEM = """You are an independent semantic auditor. Judge a proposed counterfactual evidence chain against the visible question and typed IR only. The facts are intentionally counterfactual, so do not reject them merely because they differ from real-world truth. Judge whether entities, types, relation directions, variable bindings, comparison semantics, answer projection, natural-language material, and declared target form a complete internally executable chain that answers the question. Synthetic entity names are allowed only when their type and grammatical role are unambiguous. Do not infer or use the benchmark Gold answer. Return strict JSON matching the schema. PASS requires all necessary semantics to be clear and correct. FAIL requires a specific semantic contradiction or missing dependency. Use UNCERTAIN when the question or synthetic expression does not permit a reliable judgment."""

SYSTEM_V2 = """Independently execute and audit the supplied counterfactual chain without using any real-world or benchmark answer. Treat every Evidence statement as a hypothetical premise. First identify exactly what the question asks; then bind variables hop by hop; finally compute equality, ARGMIN/ARGMAX, or projection yourself. Identical explicit terminal strings are sufficient for equality inside this hypothetical world. For dates, earlier/first means the chronologically smaller date/year. Synthetic names are permitted when their type and role are clear. PASS only if the premises form the complete question-required dependency and deterministically derive the declared target. FAIL only for a concrete wrong entity span, type, relation/direction, missing hop, inconsistent binding, wrong comparison, or wrong projection. Use UNCERTAIN for genuine linguistic ambiguity. Do not use Gold, outside facts, or a prior review. Return strict JSON matching the schema."""

SYSTEM_V3 = """Act as a blind adjudicator of a counterfactual evidence-chain execution. No prior reviewer label and no Gold answer are available. Counterfactual Evidence lines are premises, not claims to verify against the real world. Check the question's entity spans and required relations, execute each binding, compare explicit values carefully (1901 precedes 1981; identical strings are equal), and verify the projected target. PASS if and only if the complete semantically relevant chain derives the target; FAIL for a specific contradiction or missing required dependency; otherwise UNCERTAIN. Return strict JSON matching the schema."""

SCHEMA = {
    "name": "dccer_v6_independent_semantic_review",
    "strict": True,
    "schema": {
        "type": "object", "additionalProperties": False,
        "properties": {
            "decision": {"type": "string", "enum": ["PASS", "FAIL", "UNCERTAIN"]},
            "reason_codes": {"type": "array", "items": {"type": "string"}},
            "summary": {"type": "string"},
            "checks": {
                "type": "object", "additionalProperties": False,
                "properties": {k: {"type": "string", "enum": ["PASS", "FAIL", "UNCERTAIN"]} for k in (
                    "question_entities", "entity_types", "relation_direction", "complete_chain",
                    "variable_binding", "comparison_logic", "target_derivation",
                    "irrelevant_dependency", "answer_projection", "language_fidelity",
                )},
                "required": [
                    "question_entities", "entity_types", "relation_direction", "complete_chain",
                    "variable_binding", "comparison_logic", "target_derivation",
                    "irrelevant_dependency", "answer_projection", "language_fidelity",
                ],
            },
            "needs_human_review": {"type": "boolean"},
        },
        "required": ["decision", "reason_codes", "summary", "checks", "needs_human_review"],
    },
}


def atomic(path: Path, value: Any) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(path.suffix + f".{os.getpid()}.{threading.get_ident()}.pending")
    tmp.write_text(json.dumps(value, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    os.replace(tmp, path)


def stream() -> Stream:
    if not hasattr(LOCAL, "stream"):
        LOCAL.stream = Stream(route="proxy10808")
    return LOCAL.stream


def parse(text: str) -> dict[str, Any]:
    value = json.loads(text.strip().removeprefix("```json").removesuffix("```").strip())
    if value.get("decision") not in {"PASS", "FAIL", "UNCERTAIN"}: raise ValueError("INVALID_DECISION")
    checks = value.get("checks", {})
    if len(checks) != 10 or any(x not in {"PASS", "FAIL", "UNCERTAIN"} for x in checks.values()):
        raise ValueError("INVALID_CHECKS")
    return value


def review_one(case: dict[str, Any], out: Path, max_attempts: int,
               review_root: str = "ai_reviews", system_prompt: str = SYSTEM,
               namespace: str = NAMESPACE) -> dict[str, Any]:
    qid = case["qid"]; final = out / review_root / "by_qid" / f"{qid}.json"
    if final.exists():
        old = json.loads(final.read_text(encoding="utf-8"))
        if old.get("status") == "COMPLETED" and old.get("input_sha256") == hashlib.sha256(canonical(case).encode()).hexdigest():
            return {"qid": qid, "status": "REUSED"}
    payload = {
        "model": os.getenv("DCCER_API_MODEL", "gpt-4o-mini"),
        "messages": [
            {"role": "system", "content": system_prompt},
            {"role": "user", "content": json.dumps(case, ensure_ascii=False, sort_keys=True)},
        ],
        "temperature": 0,
        "response_format": {"type": "json_schema", "json_schema": SCHEMA},
        "max_completion_tokens": 1400,
    }
    input_sha = hashlib.sha256(canonical(case).encode()).hexdigest()
    request_hash = hashlib.sha256((namespace + "\n" + canonical(payload)).encode()).hexdigest()
    last_error = ""
    for attempt in range(1, max_attempts + 1):
        intent = {"qid": qid, "attempt": attempt, "request_hash": request_hash, "input_sha256": input_sha,
                  "provider": os.getenv("DCCER_API_PROVIDER", ""), "status": "INTENT",
                  "potential_duplicate_billing": attempt > 1, "at": time.time()}
        atomic(out / review_root / "attempts" / qid / f"attempt-{attempt}-intent.json", intent)
        try:
            response = stream().call(payload)
            if response.get("model_actual") != EXPECTED_MODEL:
                raise RuntimeError("UNEXPECTED_ACTUAL_MODEL:" + str(response.get("model_actual")))
            value = parse(response["text"])
            record = {
                "status": "COMPLETED", "qid": qid, "review_source": SOURCE,
                "review": value, "input_sha256": input_sha, "request_hash": request_hash,
                "model_requested": payload["model"], "model_actual": response.get("model_actual"),
                "provider": response.get("provider"), "base_url": response.get("base_url"),
                "provider_config_version": response.get("provider_config_version"),
                "provider_request_id": response.get("provider_request_id"),
                "completion_id": response.get("completion_id"), "usage": response.get("usage"),
                "finish_reason": response.get("finish_reason"), "http_status": response.get("http_status"),
                "elapsed_seconds": response.get("elapsed_seconds"), "first_chunk_seconds": response.get("first_chunk_seconds"),
                "attempt": attempt, "potential_duplicate_billing": attempt > 1,
                "gold_in_review_input": False,
            }
            atomic(out / review_root / "attempts" / qid / f"attempt-{attempt}-completed.json", record)
            atomic(final, record)
            return {"qid": qid, "status": "COMPLETED", "decision": value["decision"]}
        except BaseException as exc:
            last_error = type(exc).__name__ + ":" + str(exc)[:500]
            atomic(out / review_root / "attempts" / qid / f"attempt-{attempt}-failed.json", {
                **intent, "status": "TECHNICAL_FAILURE", "error": last_error,
            })
            if attempt < max_attempts: time.sleep(min(20, (2 ** attempt) + random.random() * 2))
    atomic(out / review_root / "technical_failures" / f"{qid}.json", {
        "status": "NOT_REVIEWED_TECHNICAL", "qid": qid, "input_sha256": input_sha,
        "request_hash": request_hash, "attempts": max_attempts, "last_error": last_error,
        "gold_in_review_input": False,
    })
    return {"qid": qid, "status": "TECHNICAL_FAILURE", "error": last_error}


def main() -> None:
    ap = argparse.ArgumentParser(); ap.add_argument("--output", type=Path, required=True)
    ap.add_argument("--workers", type=int, default=32); ap.add_argument("--max-attempts", type=int, default=4)
    ap.add_argument("--round-name", default="ai_reviews", choices=("ai_reviews", "ai_reviews_round2", "ai_reviews_round3"))
    ap.add_argument("--input", type=Path)
    ap.add_argument("--rubric", choices=("v1", "v2", "v3"), default="v1")
    args = ap.parse_args(); out = args.output.resolve()
    input_path = args.input.resolve() if args.input else out / "ai_review_requests_gold_blind.jsonl"
    cases = [json.loads(x) for x in input_path.read_text(encoding="utf-8").splitlines() if x.strip()]
    prompts = {"v1": SYSTEM, "v2": SYSTEM_V2, "v3": SYSTEM_V3}
    namespaces = {"v1": NAMESPACE, "v2": NAMESPACE + "-round2", "v3": NAMESPACE + "-round3"}
    counts: dict[str, int] = {}
    with concurrent.futures.ThreadPoolExecutor(max_workers=args.workers) as pool:
        futures = [pool.submit(review_one, case, out, args.max_attempts, args.round_name,
                               prompts[args.rubric], namespaces[args.rubric]) for case in cases]
        for i, future in enumerate(concurrent.futures.as_completed(futures), 1):
            value = future.result(); counts[value["status"]] = counts.get(value["status"], 0) + 1
            if i % 10 == 0 or i == len(futures):
                atomic(out / args.round_name / "progress.json", {"completed_futures": i, "total": len(futures), "status_counts": counts})
                print(json.dumps({"progress": i, "total": len(futures), "status_counts": counts}), flush=True)
    if hasattr(LOCAL, "stream"):
        try: LOCAL.stream.close()
        except Exception: pass


if __name__ == "__main__":
    main()
