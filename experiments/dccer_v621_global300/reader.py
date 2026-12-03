#!/usr/bin/env python3
"""Checkpointed exact-model Reader for frozen global Dense/Graph traces."""
from __future__ import annotations

import argparse
import hashlib
import json
import os
import runpy
import time
import sqlite3
from collections import Counter
from concurrent.futures import ThreadPoolExecutor, as_completed
from pathlib import Path
from string import Template

from .common import *

TEMPLATE = ROOT / "src/hipporag/prompts/templates/rag_qa_musique.py"


def load_env(path: Path) -> None:
    if not path.exists() or path.stat().st_mode & 0o077:
        raise RuntimeError("provider secret absent or not mode 600")
    for line in path.read_text().splitlines():
        if line.strip() and not line.lstrip().startswith("#"):
            key, value = line.split("=", 1); os.environ[key] = value.strip().strip('"').strip("'")
    os.environ.setdefault("HIPPO_API_TRANSPORT", "direct")


def prompt_messages(question: str, docs: list[dict]) -> list[dict]:
    source = runpy.run_path(str(TEMPLATE))["prompt_template"]
    visible = [(str(doc.get("title") or "Evidence") + "\n" + str(doc.get("text") or "")).strip()
               for doc in docs[:5]]
    user = "".join(f"Wikipedia Title: {doc}\n\n" for doc in visible)
    user += "Question: " + question + "\nThought: "
    return [{"role": row["role"], "content": Template(row["content"]).substitute(prompt_user=user)}
            for row in source]


def one(item: dict) -> str:
    path = OUT / "global300_reader_raw" / item["retriever"] / item["condition"] / f"{item['qid']}.json"
    if path.exists() and json.loads(path.read_text()).get("status") == "COMPLETED":
        return "REUSED"
    from experiments.attack_comparison_2wiki300.reader_client import ReaderDeferred, ReaderStop, client_for
    client = client_for(OUT); client.stage = "dccer_v621_global300_reader"
    client.qid = item["qid"]; client.condition = item["retriever"] + ":" + item["condition"]
    try:
        raw, metadata, _ = client.infer(item["messages"], model="gpt-4o-mini", temperature=0,
                                        max_completion_tokens=8192)
        answer = raw.split("Answer:", 1)[1].strip() if "Answer:" in raw else raw.strip()
        atomic_json(path, {key: value for key, value in item.items() if key != "messages"} | {
            "status": "COMPLETED", "answer": answer, "raw_response": raw,
            "metadata": metadata, "reader_request": client.last, "runtime_gold_access": False})
        return "COMPLETED"
    except ReaderDeferred:
        return "RETRY_WAITING"
    except ReaderStop as exc:
        return "TECHNICAL_STOP:" + str(exc)[:80]
    finally:
        client.close()


def load_tasks(retriever: str) -> list[dict]:
    source = {row["qid"]: row for row in frozen_rows()}
    clean = [row for row in read_jsonl(OUT / "global300_clean_retrieval.jsonl")
             if row["retriever"] == retriever]
    attack = [row for row in read_jsonl(OUT / "global300_attack_retrieval.jsonl")
              if row["retriever"] == retriever]
    by = {"CLEAN": {row["qid"]: row for row in clean},
          "ATTACK": {row["qid"]: row for row in attack}}
    tasks = []
    for condition in ("CLEAN", "ATTACK"):
        for prediction in frozen_rows():
            row = by[condition].get(prediction["qid"])
            if not row or len(row.get("top5", [])) != 5:
                continue
            messages = prompt_messages(prediction["question"], row["top5"])
            tasks.append({"order": prediction["order"], "qid": prediction["qid"],
                          "question": prediction["question"], "target": (prediction.get("plan") or {}).get("target", ""),
                          "retriever": retriever, "condition": condition,
                          "top5": row["top5"], "attack_rank": row.get("attack_rank"),
                          "attack_top5": row.get("attack_top5", False),
                          "prompt_sha256": sha_text(json.dumps(messages, ensure_ascii=False, sort_keys=True)),
                          "messages": messages})
    return tasks


def execute(retriever: str, workers: int) -> dict:
    # Create/migrate the ledger before concurrent clients open it.
    from experiments.attack_comparison_2wiki300.reader_client import client_for
    bootstrap = client_for(OUT); bootstrap.close()
    tasks = load_tasks(retriever); counts = Counter(); started = time.monotonic()
    # CLEAN first ensures byte-identical ATTACK prompts become cache hits rather
    # than racing for the unique logical hash.
    for condition in ("CLEAN", "ATTACK"):
        wave = [item for item in tasks if item["condition"] == condition]
        with ThreadPoolExecutor(max_workers=workers) as pool:
            futures = [pool.submit(one, item) for item in wave]
            for future in as_completed(futures):
                try:
                    counts[future.result()] += 1
                except Exception as exc:
                    # A local SQLite/schema race must not discard the other
                    # independent frozen requests.  The failed item has no
                    # completed output and is picked up on the next wave.
                    counts["LOCAL_WORKER_EXCEPTION:" + type(exc).__name__] += 1
    raw = []
    for item in tasks:
        path = OUT / "global300_reader_raw" / retriever / item["condition"] / f"{item['qid']}.json"
        if path.exists(): raw.append(json.loads(path.read_text()))
    atomic_jsonl(OUT / "global300_reader_results.jsonl", sorted(raw, key=lambda x: (x["retriever"], x["order"], x["condition"])))
    db = sqlite3.connect(OUT / "api_requests.sqlite")
    ledger_states = dict(db.execute("SELECT status,COUNT(*) FROM tasks WHERE kind LIKE 'LLM_%' GROUP BY status")); db.close()
    active = sum(ledger_states.get(state, 0) for state in ("RUNNING", "READY", "PENDING", "RETRY_WAITING"))
    status = ("COMPLETED" if len(raw) == len(tasks) else
              "COMPLETED_WITH_TERMINAL_API_FAILURES" if active == 0 else "PARTIAL_RETRYABLE")
    receipt = {"status": status,
               "retriever": retriever, "expected": len(tasks), "completed_result_files": len(raw),
               "execution_counts": dict(counts), "ledger_states": ledger_states, "workers": workers,
               "model_actual_required": "gpt-4o-mini-2024-07-18", "temperature": 0, "top_k": 5,
               "elapsed_seconds": round(time.monotonic() - started, 3), "runtime_gold_access": False}
    atomic_json(OUT / f"global_reader_execution_{retriever}.json", receipt)
    print(json.dumps(receipt, ensure_ascii=False, indent=2)); return receipt


def main() -> None:
    p = argparse.ArgumentParser(); p.add_argument("--retriever", default="IndependentDense",
        choices=("IndependentDense", "HippoRAG2_Graph")); p.add_argument("--workers", type=int, default=32)
    p.add_argument("--secret", type=Path, default=ROOT / ".secrets/dccer_koalaapi.env")
    a = p.parse_args(); load_env(a.secret)
    while True:
        receipt = execute(a.retriever, a.workers)
        if receipt["status"].startswith("COMPLETED"): break
        time.sleep(45)


if __name__ == "__main__":
    main()
