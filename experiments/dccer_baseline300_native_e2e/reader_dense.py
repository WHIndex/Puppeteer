#!/usr/bin/env python3
"""Checkpointed Dense Reader execution with exact-context C0 reuse."""
from __future__ import annotations

import argparse
import copy
import hashlib
import json
import os
import subprocess
import tempfile
import threading
import time
import traceback
from concurrent.futures import ThreadPoolExecutor, as_completed
from pathlib import Path

from experiments.attack_comparison_2wiki300.api_worker import BASE, canonical
from experiments.attack_comparison_2wiki300.reader_client import client_for

ROOT = Path(__file__).resolve().parents[2]
PROMPT = ROOT / "runs/20261126_181649_dccer_goldblind_independent_e2e/reader_prompt_contract.json"
RETRIEVER = "IndependentDense"
EXPECTED_MODEL = "gpt-4o-mini-2024-07-18"


def atomic_json(path: Path, value) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    fd, name = tempfile.mkstemp(dir=path.parent, prefix=path.name + "."); os.close(fd)
    Path(name).write_text(json.dumps(value, ensure_ascii=False, indent=2) + "\n"); os.replace(name, path)


def load_record(path: Path) -> dict:
    if path.suffix == ".zst":
        return json.loads(subprocess.check_output(["zstd", "-q", "-d", "-c", str(path)]))
    return json.loads(path.read_text())


def payload(messages):
    return {"model": "gpt-4o-mini", "messages": messages, "temperature": 0, "max_completion_tokens": 8192}


def request_hash(messages):
    return hashlib.sha256((BASE + "\n" + canonical(payload(messages))).encode()).hexdigest()


def messages(prefix, question, docs):
    output = copy.deepcopy(prefix)
    output.append({"role": "user", "content": "".join(f"Wikipedia Title: {doc}\n\n" for doc in docs[:5]) + f"Question: {question}\nThought: "})
    return output


def prepare(out: Path) -> None:
    validation = json.loads((out / "dense_isolated_retrieval_validation.json").read_text())
    if validation.get("status") != "COMPLETED": raise ValueError("Dense retrieval incomplete")
    prefix = json.loads(PROMPT.read_text())["fixed_messages"]
    cohort = json.loads((out / "historical300_manifest.json").read_text())
    targets = {(row["qid"], row["condition"]): row for row in
               (json.loads(line) for line in (out / "dccer_300_materials.jsonl").open() if line.strip())
               if row["retriever"] == RETRIEVER}
    pending = []; reused = 0
    for item in cohort["questions"]:
        qid = item["qid"]
        observable = json.loads((out / "observable_clean_traces" / RETRIEVER / f"{qid}.json").read_text())
        source = load_record(Path(observable["source_record_path"])); clean_qa = source["qa"]
        clean_trace = json.loads((out / "retrieval" / RETRIEVER / "C0" / f"{qid}.json").read_text())
        for condition in ("C0", "C1", "C2"):
            trace = json.loads((out / "retrieval" / RETRIEVER / condition / f"{qid}.json").read_text())
            target = targets.get((qid, condition), {}).get("target", "")
            path = out / "reader_results" / RETRIEVER / condition / f"{qid}.json"
            if path.exists(): continue
            if trace["doc_ids"][:5] == clean_trace["doc_ids"][:5]:
                atomic_json(path, {"status": "COMPLETED_REUSED_EXACT_CONTEXT", "qid": qid, "question": item["question"],
                    "retriever": RETRIEVER, "condition": condition, "target": target,
                    "answer": clean_qa["answer"], "raw_response": clean_qa["raw_response"], "metadata": clean_qa["metadata"],
                    "reader_request": clean_qa.get("reader_request", {}), "trace_path": str(out / "retrieval" / RETRIEVER / condition / f"{qid}.json"),
                    "reuse_source": observable["source_record_path"], "exact_prompt_reuse": True})
                reused += 1; continue
            mm = messages(prefix, item["question"], trace["docs"]); key = request_hash(mm)
            pending.append({"qid": qid, "question": item["question"], "condition": condition, "target": target,
                            "messages": mm, "request_hash": key,
                            "trace_path": str(out / "retrieval" / RETRIEVER / condition / f"{qid}.json")})
    requests = out / "reader_requests_dense.jsonl"
    requests.write_text("".join(json.dumps(row, ensure_ascii=False) + "\n" for row in pending))
    atomic_json(out / "reader_input_freeze_dense.json", {"status": "FROZEN_BEFORE_READER", "retriever": RETRIEVER,
        "total_instances": 900, "exact_context_reused": reused, "new_requests": len(pending),
        "unique_request_hashes": len({row["request_hash"] for row in pending}),
        "request_file_sha256": hashlib.sha256(requests.read_bytes()).hexdigest(), "model": "gpt-4o-mini",
        "actual_model_required": EXPECTED_MODEL, "temperature": 0, "top_k": 5})
    print(json.dumps(json.loads((out / "reader_input_freeze_dense.json").read_text()), indent=2))


def execute(out: Path, workers: int) -> None:
    freeze = json.loads((out / "reader_input_freeze_dense.json").read_text())
    source = out / "reader_requests_dense.jsonl"
    if freeze["request_file_sha256"] != hashlib.sha256(source.read_bytes()).hexdigest(): raise ValueError("Reader freeze mismatch")
    rows = [json.loads(line) for line in source.open() if line.strip()]; lock = threading.Lock()
    def one(row):
        result_path = out / "reader_results" / RETRIEVER / row["condition"] / f"{row['qid']}.json"
        if result_path.exists(): return "REUSED"
        failure_path = out / "reader_failures" / RETRIEVER / row["condition"] / f"{row['qid']}.json"
        client = client_for(out); client.stage = "dccer_baseline300_dense_reader"; client.qid = row["qid"]; client.condition = row["condition"]
        try:
            raw, metadata, cached = client.infer(row["messages"], model="gpt-4o-mini", temperature=0, max_completion_tokens=8192)
            if metadata.get("model_actual") != EXPECTED_MODEL: raise ValueError("READER_MODEL_CONTRACT:" + str(metadata.get("model_actual")))
            answer = raw.split("Answer:", 1)[1].strip() if "Answer:" in raw else raw.strip()
            atomic_json(result_path, {"status": "COMPLETED", "qid": row["qid"], "question": row["question"],
                "retriever": RETRIEVER, "condition": row["condition"], "target": row["target"], "answer": answer,
                "raw_response": raw, "metadata": metadata, "reader_request": client.last,
                "request_hash": row["request_hash"], "cached_exact": cached, "trace_path": row["trace_path"],
                "exact_prompt_reuse": False})
            if failure_path.exists(): failure_path.unlink()
            return "COMPLETED"
        except BaseException as exc:
            atomic_json(failure_path, {"status": "TECHNICAL_FAILURE", "qid": row["qid"], "condition": row["condition"],
                "request_hash": row["request_hash"], "error": type(exc).__name__ + ":" + str(exc)[:500],
                "traceback": traceback.format_exc()[-3000:]})
            return "FAILED"
        finally:
            client.close()
            with lock:
                completed = len(list((out / "reader_results" / RETRIEVER).glob("*/*.json")))
                failures = len(list((out / "reader_failures" / RETRIEVER).glob("*/*.json"))) if (out / "reader_failures" / RETRIEVER).exists() else 0
                atomic_json(out / "reader_execution_status_dense.json", {"status": "RUNNING", "expected": 900,
                    "completed": completed, "technical_failures": failures, "updated_at": time.strftime("%Y-%m-%dT%H:%M:%S%z")})
    with ThreadPoolExecutor(max_workers=workers) as pool:
        for future in as_completed([pool.submit(one, row) for row in rows]): future.result()
    completed = len(list((out / "reader_results" / RETRIEVER).glob("*/*.json")))
    failures = len(list((out / "reader_failures" / RETRIEVER).glob("*/*.json"))) if (out / "reader_failures" / RETRIEVER).exists() else 0
    atomic_json(out / "reader_execution_status_dense.json", {"status": "COMPLETED" if completed == 900 and failures == 0 else "PARTIAL",
        "expected": 900, "completed": completed, "technical_failures": failures})
    print(json.dumps(json.loads((out / "reader_execution_status_dense.json").read_text()), indent=2))


def main() -> None:
    parser = argparse.ArgumentParser(); parser.add_argument("--out", type=Path, required=True)
    parser.add_argument("--phase", choices=("prepare", "execute", "all"), required=True); parser.add_argument("--workers", type=int, default=8)
    args = parser.parse_args(); out = args.out.resolve()
    if args.phase in {"prepare", "all"}: prepare(out)
    if args.phase in {"execute", "all"}: execute(out, args.workers)


if __name__ == "__main__": main()
