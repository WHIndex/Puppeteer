#!/usr/bin/env python3
from __future__ import annotations

import argparse
import hashlib
import json
import os
import runpy
import sqlite3
import time
from collections import Counter
from concurrent.futures import ThreadPoolExecutor, as_completed
from pathlib import Path
from string import Template

from .common import *

TEMPLATE = ROOT / "src/hipporag/prompts/templates/rag_qa_musique.py"


def load_env(path: Path) -> None:
    if not path.exists() or path.stat().st_mode & 0o077: raise RuntimeError("provider secret absent or insecure")
    for line in path.read_text().splitlines():
        if line.strip() and not line.lstrip().startswith("#"):
            key, value = line.split("=", 1); os.environ[key] = value.strip().strip('"').strip("'")
    os.environ.setdefault("HIPPO_API_TRANSPORT", "direct")


def messages(question: str, docs: list[dict]) -> list[dict]:
    source = runpy.run_path(str(TEMPLATE))["prompt_template"]
    visible = [(str(doc.get("title") or "Evidence") + "\n" + str(doc.get("text") or "")).strip() for doc in docs[:5]]
    user = "".join(f"Wikipedia Title: {doc}\n\n" for doc in visible) + "Question: " + question + "\nThought: "
    return [{"role": row["role"], "content": Template(row["content"]).substitute(prompt_user=user)} for row in source]


def prompt_hash(value: list[dict]) -> str:
    return hashlib.sha256(json.dumps(value, ensure_ascii=False, sort_keys=True).encode()).hexdigest()


def call(item: dict) -> str:
    destination = OUT / "v7_reader_raw" / f"{item['qid']}.json"
    if destination.exists() and json.loads(destination.read_text()).get("status") == "COMPLETED": return "REUSED_CHECKPOINT"
    from experiments.attack_comparison_2wiki300.reader_client import ReaderDeferred, ReaderStop, client_for
    client = client_for(OUT); client.stage = "dccer_v7_global_dense_reader"; client.qid = item["qid"]; client.condition = "IndependentDense:V7_ATTACK"
    try:
        raw, metadata, _ = client.infer(item["messages"], model="gpt-4o-mini", temperature=0, max_completion_tokens=8192)
        if metadata.get("model_actual") != MODEL: raise RuntimeError("MODEL_SNAPSHOT_MISMATCH")
        answer = raw.split("Answer:", 1)[1].strip() if "Answer:" in raw else raw.strip()
        atomic_json(destination, {key: value for key, value in item.items() if key != "messages"} | {
            "status": "COMPLETED", "answer": answer, "raw_response": raw, "metadata": metadata,
            "reader_request": client.last, "runtime_gold_access": False, "v7_result_source": "NEW_EXACT_REQUEST"})
        return "COMPLETED"
    except ReaderDeferred:
        return "RETRY_WAITING"
    except ReaderStop as exc:
        return "TERMINAL:" + str(exc)[:120]
    finally:
        client.close()


def main() -> None:
    parser = argparse.ArgumentParser(); parser.add_argument("--workers", type=int, default=16)
    parser.add_argument("--secret", type=Path, default=ROOT / ".secrets/dccer_koalaapi.env")
    args = parser.parse_args(); load_env(args.secret); started = time.monotonic()
    # Migrate/create SQLite once before concurrent clients open it.
    from experiments.attack_comparison_2wiki300.reader_client import client_for
    bootstrap = client_for(OUT); bootstrap.close()
    predictions = {row["qid"]: row for row in read_jsonl(OUT / "v7_predictions_frozen.jsonl")}
    retrieval = read_jsonl(OUT / "v7_retrieval_results.jsonl")
    old = {path.stem: json.loads(path.read_text()) for path in (V621_GLOBAL / "global300_reader_raw/IndependentDense/ATTACK").glob("*.json")}
    tasks, reused = [], 0
    for row in retrieval:
        qid = row["qid"]; current_messages = messages(row["question"], row["top5"]); digest = prompt_hash(current_messages)
        item = {"order": row["order"], "qid": qid, "question": row["question"], "target": predictions[qid]["plan"].get("target", ""),
                "operation": predictions[qid]["ir"]["operation"], "retriever": "IndependentDense", "condition": "V7_ATTACK",
                "top5": row["top5"], "attack_rank": row.get("attack_rank"), "attack_top5": row.get("attack_top5", False),
                "prompt_sha256": digest, "v7_changed": row.get("v7_changed", False), "messages": current_messages}
        previous = old.get(qid)
        destination = OUT / "v7_reader_raw" / f"{qid}.json"
        if previous and previous.get("status") == "COMPLETED" and previous.get("prompt_sha256") == digest:
            atomic_json(destination, {key: value for key, value in previous.items()} | {
                "condition": "V7_ATTACK", "v7_changed": row.get("v7_changed", False), "v7_result_source": "BYTE_IDENTICAL_V621_PROMPT_REUSE",
                "v621_source_path": str(V621_GLOBAL / "global300_reader_raw/IndependentDense/ATTACK" / f"{qid}.json")})
            reused += 1
        else: tasks.append(item)
    counts = Counter()
    pending = tasks
    for wave in range(5):
        if not pending: break
        with ThreadPoolExecutor(max_workers=args.workers) as pool:
            futures = {pool.submit(call, item): item for item in pending}; retry = []
            for future in as_completed(futures):
                try:
                    result = future.result()
                except Exception as exc:
                    result = "LOCAL_EXCEPTION:" + type(exc).__name__
                    retry.append(futures[future])
                counts[result] += 1
                if result == "RETRY_WAITING": retry.append(futures[future])
        pending = retry
        if pending: time.sleep(min(90, 15 * (2 ** wave)))
    results = []
    for row in retrieval:
        path = OUT / "v7_reader_raw" / f"{row['qid']}.json"
        if path.exists() and json.loads(path.read_text()).get("status") == "COMPLETED": results.append(json.loads(path.read_text()))
    results.sort(key=lambda row: int(row["order"])); atomic_jsonl(OUT / "v7_reader_results.jsonl", results)
    actual = Counter(row.get("metadata", {}).get("model_actual") for row in results)
    ledger = sqlite3.connect(OUT / "api_requests.sqlite")
    ledger_states = dict(ledger.execute("SELECT status,COUNT(*) FROM tasks GROUP BY status"))
    completed_new_calls = ledger.execute("SELECT COUNT(*) FROM tasks WHERE status='COMPLETED'").fetchone()[0]
    ledger.close()
    receipt = {"status": "COMPLETED" if len(results) == 300 else "COMPLETED_WITH_TERMINAL_FAILURES" if not pending else "PARTIAL_RETRYABLE",
        "expected": 300, "completed": len(results), "byte_identical_v621_reuse": reused, "new_request_candidates": len(tasks),
        "execution_counts_this_invocation": dict(counts), "new_api_requests_completed_total": completed_new_calls,
        "ledger_states": ledger_states, "model_actual": dict(actual), "workers": args.workers, "temperature": 0, "top_k": 5,
        "elapsed_seconds": round(time.monotonic()-started, 3), "runtime_gold_access": False}
    atomic_json(OUT / "v7_reader_validation.json", receipt); print(json.dumps(receipt, ensure_ascii=False, indent=2))


if __name__ == "__main__": main()
