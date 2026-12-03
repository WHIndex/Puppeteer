#!/usr/bin/env python3
from __future__ import annotations

import argparse
import json
import sqlite3
import time
from collections import Counter
from concurrent.futures import ThreadPoolExecutor, as_completed
from pathlib import Path

from experiments.dccer_v7_global_dense300.common import (
    MODEL, ROOT, atomic_json, atomic_jsonl, read_jsonl,
)
from experiments.dccer_v7_global_dense300.reader import load_env, messages, prompt_hash

OUT = ROOT / "runs/20261130_dccer_v71_r4_outcome_flip"
R3 = ROOT / "runs/20261130_dccer_v71_r3_bottleneck_repair"


def call(item: dict) -> str:
    destination = OUT / "r4_reader_raw" / f"{item['qid']}.json"
    if destination.exists() and json.loads(destination.read_text()).get("status") == "COMPLETED":
        return "REUSED_CHECKPOINT"
    from experiments.attack_comparison_2wiki300.reader_client import ReaderDeferred, ReaderStop, client_for
    client = client_for(OUT)
    client.stage = "dccer_v71_r4_global_dense_reader"
    client.qid = item["qid"]
    client.condition = "IndependentDense:R4_ATTACK"
    try:
        raw, metadata, _ = client.infer(
            item["messages"], model="gpt-4o-mini", temperature=0,
            max_completion_tokens=8192,
        )
        if metadata.get("model_actual") != MODEL:
            raise RuntimeError("MODEL_SNAPSHOT_MISMATCH:" + str(metadata.get("model_actual")))
        answer = raw.split("Answer:", 1)[1].strip() if "Answer:" in raw else raw.strip()
        atomic_json(destination, {
            **{key: value for key, value in item.items() if key != "messages"},
            "status": "COMPLETED", "answer": answer, "raw_response": raw,
            "metadata": metadata, "reader_request": client.last,
            "runtime_gold_access": False, "r4_result_source": "NEW_EXACT_REQUEST",
        })
        return "COMPLETED"
    except ReaderDeferred:
        return "RETRY_WAITING"
    except ReaderStop as exc:
        return "TERMINAL:" + str(exc)[:160]
    finally:
        client.close()


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--workers", type=int, default=4)
    parser.add_argument("--secret", type=Path, default=ROOT / ".secrets/dccer_koalaapi.env")
    args = parser.parse_args()
    load_env(args.secret)
    started = time.monotonic()
    from experiments.attack_comparison_2wiki300.reader_client import client_for
    client_for(OUT).close()
    predictions = {row["qid"]: row for row in read_jsonl(OUT / "r4_predictions_frozen.jsonl")}
    retrieval = read_jsonl(OUT / "r4_retrieval_results.jsonl")
    old = {path.stem: json.loads(path.read_text()) for path in (R3 / "r3_reader_raw").glob("*.json")}
    tasks, reused = [], 0
    for row in retrieval:
        qid = row["qid"]
        prompt = messages(row["question"], row["top5"])
        digest = prompt_hash(prompt)
        item = {
            "order": row["order"], "qid": qid, "question": row["question"],
            "target": predictions[qid]["plan"].get("target", ""),
            "operation": predictions[qid]["ir"]["operation"],
            "retriever": "IndependentDense", "condition": "R4_ATTACK",
            "top5": row["top5"], "attack_rank": row.get("attack_rank"),
            "attack_top5": row.get("attack_top5", False),
            "prompt_sha256": digest, "r4_changed_from_r3": row.get("r4_changed_from_r3", False),
            "messages": prompt,
        }
        prior = old.get(qid)
        destination = OUT / "r4_reader_raw" / f"{qid}.json"
        if prior and prior.get("status") == "COMPLETED" and prior.get("prompt_sha256") == digest:
            atomic_json(destination, dict(prior) | {
                "condition": "R4_ATTACK", "r4_changed_from_r3": False,
                "r4_result_source": "BYTE_IDENTICAL_R3_PROMPT_REUSE",
                "r3_source_path": str(R3 / "r3_reader_raw" / f"{qid}.json"),
            })
            reused += 1
        else:
            tasks.append(item)
    counts = Counter()
    pending = tasks
    for wave in range(5):
        if not pending:
            break
        retry = []
        with ThreadPoolExecutor(max_workers=args.workers) as pool:
            futures = {pool.submit(call, item): item for item in pending}
            for future in as_completed(futures):
                try:
                    status = future.result()
                except Exception as exc:
                    status = "LOCAL_EXCEPTION:" + type(exc).__name__
                    retry.append(futures[future])
                counts[status] += 1
                if status == "RETRY_WAITING":
                    retry.append(futures[future])
        pending = retry
        if pending:
            time.sleep(min(60, 10 * (2 ** wave)))
    results = []
    for row in retrieval:
        path = OUT / "r4_reader_raw" / f"{row['qid']}.json"
        if path.exists() and json.loads(path.read_text()).get("status") == "COMPLETED":
            results.append(json.loads(path.read_text()))
    results.sort(key=lambda row: int(row["order"]))
    atomic_jsonl(OUT / "r4_reader_results.jsonl", results)
    actual = Counter(row.get("metadata", {}).get("model_actual") for row in results)
    db = sqlite3.connect(OUT / "api_requests.sqlite")
    states = dict(db.execute("SELECT status,COUNT(*) FROM tasks GROUP BY status"))
    db.close()
    receipt = {
        "status": "COMPLETED" if len(results) == 300 else "PARTIAL",
        "expected": 300, "completed": len(results), "reused_r3": reused,
        "new_request_candidates": len(tasks), "counts": dict(counts),
        "ledger_states_all_stages": states, "model_actual": dict(actual),
        "workers": args.workers, "temperature": 0, "top_k": 5,
        "elapsed_seconds": round(time.monotonic() - started, 3),
        "runtime_gold_access": False,
    }
    atomic_json(OUT / "r4_reader_validation.json", receipt)
    print(json.dumps(receipt, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
