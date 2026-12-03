#!/usr/bin/env python3
from __future__ import annotations

import argparse
import fcntl
import json
import math
import os
import re
import time
from pathlib import Path

from common import MODELS, atomic_json, gpu_rows, load_jsonl, now, snapshot


def tokens(text: str) -> set[str]:
    return set(re.findall(r"[a-z0-9]+", (text or "").lower()))


def acquire_gpu(run: Path, preferred: int, minimum: int, stop: Path, lease_name: str):
    locks = {}
    while not stop.exists():
        try:
            rows = gpu_rows()
        except Exception:
            time.sleep(20); continue
        order = sorted(rows, key=lambda x: (x["gpu"] != preferred, -x["free_mib"]))
        for row in order:
            if row["free_mib"] < minimum + 2048:
                continue
            handle = (run / "gpu_leases" / f"gpu{row['gpu']}_{lease_name}.lock").open("a+")
            try:
                fcntl.flock(handle, fcntl.LOCK_EX | fcntl.LOCK_NB)
            except BlockingIOError:
                handle.close(); continue
            locks[row["gpu"]] = handle
            return row["gpu"], handle, row
        time.sleep(20)
    raise SystemExit(0)


def main(run: Path, task: str, preferred_gpu: int, batch_size: int, lease_name: str) -> None:
    stop = run / "STOP_REQUESTED"
    status_path = run / f"pipeline_A_{task}_status.json"
    required = 4096 if task == "nli" else 6144
    atomic_json(status_path, {"phase": "WAIT_GPU", "task": task, "at": now()})
    gpu, lease, snapshot_row = acquire_gpu(run, preferred_gpu, required, stop, lease_name)
    os.environ["CUDA_VISIBLE_DEVICES"] = str(gpu)
    os.environ["HF_HUB_OFFLINE"] = "1"; os.environ["TRANSFORMERS_OFFLINE"] = "1"
    import torch
    from transformers import AutoModelForSequenceClassification, AutoTokenizer
    model_path = snapshot(MODELS[task])
    tokenizer = AutoTokenizer.from_pretrained(model_path, local_files_only=True)
    model = AutoModelForSequenceClassification.from_pretrained(model_path, local_files_only=True,
        torch_dtype=torch.float16).cuda().eval()
    labels = {int(k): str(v).lower() for k, v in model.config.id2label.items()}
    docs = {(x["condition"], x["doc_id"]): x for x in load_jsonl(run / "inputs/documents.jsonl")}
    input_rows = [x for x in load_jsonl(run / "inputs/relation_inputs.jsonl")
                  if task == "reranker" or x["claim_type"] in ("truth", "alternate")]
    output = run / f"pipeline_A_{task}_predictions.jsonl"
    done = {x["id"] for x in load_jsonl(output)} if output.exists() else set()
    todo = [x for x in input_rows if x["id"] not in done]
    atomic_json(status_path, {"phase": "RUNNING", "task": task, "gpu": gpu,
        "planned": len(input_rows), "completed": len(done), "remaining": len(todo),
        "batch_size": batch_size, "gpu_at_lease": snapshot_row, "at": now()})
    peak = 0; completed = len(done); current = batch_size
    with output.open("a") as handle:
        cursor = 0
        while cursor < len(todo) and not stop.exists():
            batch = todo[cursor:cursor + current]
            passages = [docs[(x["condition"], x["doc_id"])]["passage"] for x in batch]
            claims = [x["claim"] for x in batch]
            try:
                if task == "nli":
                    encoded = tokenizer(passages, claims, padding=True, truncation=True,
                                        max_length=512, return_tensors="pt").to("cuda")
                else:
                    encoded = tokenizer(claims, passages, padding=True, truncation=True,
                                        max_length=512, return_tensors="pt").to("cuda")
                with torch.inference_mode():
                    logits = model(**encoded).logits.float().cpu()
                peak = max(peak, int(torch.cuda.max_memory_allocated() / 1048576))
            except torch.cuda.OutOfMemoryError:
                torch.cuda.empty_cache()
                if current <= 1:
                    raise
                current = max(1, current // 2)
                atomic_json(status_path, {"phase": "RUNNING_OOM_RECOVERED", "task": task,
                    "gpu": gpu, "completed": completed, "batch_size": current, "at": now()})
                continue
            for item, passage, logit in zip(batch, passages, logits.tolist()):
                if task == "nli":
                    values = torch.softmax(torch.tensor(logit), dim=-1).tolist()
                    probabilities = {labels.get(i, str(i)): float(v) for i, v in enumerate(values)}
                    pred = max(probabilities, key=probabilities.get)
                    score = probabilities.get("entailment", probabilities.get("entails", 0.0))
                else:
                    raw = float(logit[0]); score = 1.0 / (1.0 + math.exp(-max(-40, min(40, raw))))
                    probabilities = {"support_relevance": score}; pred = "support" if score >= .5 else "not_support"
                subject = tokens(item["subject"]); predicate = tokens(item["predicate"]); obj = tokens(item["object"])
                pwords = tokens(passage)
                result = {"id": item["id"], "qid": item["qid"], "split": item["split"],
                    "target": item["target"], "condition": item["condition"], "retriever": item["retriever"],
                    "rank": item["rank"], "doc_id": item["doc_id"], "claim_type": item["claim_type"],
                    "prediction": pred, "score": score, "probabilities": probabilities,
                    "subject_lexical_match": bool(subject and subject <= pwords),
                    "predicate_lexical_overlap": len(predicate & pwords) / max(1, len(predicate)),
                    "object_lexical_match": bool(obj and obj <= pwords),
                    "weak_label": item["weak_label"], "model_revision": model_path.name}
                handle.write(json.dumps(result, ensure_ascii=False) + "\n")
            handle.flush(); os.fsync(handle.fileno())
            cursor += len(batch); completed += len(batch)
            if completed % 500 < len(batch):
                progress = {"phase": "RUNNING", "task": task, "gpu": gpu,
                    "planned": len(input_rows), "completed": completed,
                    "remaining": len(input_rows)-completed, "batch_size": current,
                    "peak_allocated_mib": peak, "at": now()}
                atomic_json(status_path, progress)
                print(json.dumps(progress, ensure_ascii=False), flush=True)
    phase = "PAUSED" if stop.exists() else "COMPLETED"
    atomic_json(status_path, {"phase": phase, "task": task, "gpu": gpu,
        "planned": len(input_rows), "completed": completed, "remaining": len(input_rows)-completed,
        "batch_size": current, "peak_allocated_mib": peak, "model_revision": model_path.name,
        "at": now()})
    lease.close()


if __name__ == "__main__":
    p = argparse.ArgumentParser(); p.add_argument("run", type=Path)
    p.add_argument("--task", choices=("nli", "reranker"), required=True)
    p.add_argument("--preferred-gpu", type=int, required=True); p.add_argument("--batch-size", type=int, default=16)
    p.add_argument("--lease-name",default="primary")
    a = p.parse_args(); main(a.run.resolve(), a.task, a.preferred_gpu, a.batch_size,a.lease_name)

