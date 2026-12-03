"""Freeze Graph Reader requests for the independent300 cohort.

The API worker is deliberately shared only after this module has frozen a
fully hash-pinned request file.  This module itself performs no API calls.
"""
from __future__ import annotations

import csv
import hashlib
import json
import sqlite3
from collections import Counter
from pathlib import Path

from experiments.attack_comparison_2wiki300.api_worker import BASE, canonical
from experiments.dccer_independent300_eval.autoresume import OUT, atomic, now, sha, validate
from experiments.dccer_independent300_eval.graph_runtime import CONDITIONS, DATASETS, GRAPH, PROTOCOL, questions


PROMPT = Path(__file__).resolve().parents[2] / "runs/20261126_181649_dccer_goldblind_independent_e2e/reader_prompt_contract.json"
MODEL = "gpt-4o-mini"
ACTUAL_MODEL = "gpt-4o-mini-2024-07-18"


def trace(dataset: str, qid: str, condition: str) -> dict:
    slug = DATASETS[dataset][0]
    path = GRAPH / "retrieval" / slug / condition / f"{qid}.json"
    if not path.exists(): raise FileNotFoundError(path)
    return json.loads(path.read_text(encoding="utf-8"))


def prepare() -> dict:
    validate(); run = OUT / "graph/reader"; run.mkdir(parents=True, exist_ok=True)
    freeze_path = run / "request_freeze.json"
    if freeze_path.exists():
        old = json.loads(freeze_path.read_text())
        request_path = run / "reader_requests_frozen.jsonl"
        if old.get("request_file_sha256") != sha(request_path):
            raise RuntimeError("EXISTING_GRAPH_READER_FREEZE_HASH_DRIFT")
        return {"status": "REUSED_COMPLETED", **old}
    for dataset, (slug, _) in DATASETS.items():
        state = json.loads((GRAPH / f"graph_{slug}_validation.json").read_text())
        if state.get("status") != "COMPLETED": raise RuntimeError(f"GRAPH_RETRIEVAL_NOT_COMPLETE:{dataset}")
    prefix = json.loads(PROMPT.read_text(encoding="utf-8"))["fixed_messages"]
    requests, matrix = [], []; seen_hashes = set()
    for dataset in DATASETS:
        for item in questions(dataset):
            for condition in CONDITIONS:
                value = trace(dataset, item["qid"], condition)
                docs = (value.get("trace") or {}).get("docs", [])[:5]
                exposed = value.get("status") == "COMPLETED" and (condition == "CLEAN" or bool(value.get("own_material_top5")))
                if exposed and len(docs) != 5:
                    raise RuntimeError(f"INVALID_GRAPH_TOP5:{dataset}:{item['qid']}:{condition}")
                messages = prefix + [{"role": "user", "content": "".join(f"Wikipedia Title: {doc}\n\n" for doc in docs) + f"Question: {item['question']}\nThought: "}] if exposed else None
                payload = {"model": MODEL, "messages": messages, "temperature": 0, "max_completion_tokens": 8192} if messages else None
                request_hash = hashlib.sha256((BASE + "\n" + canonical(payload)).encode()).hexdigest() if payload else ""
                if request_hash and request_hash in seen_hashes:
                    raise RuntimeError(f"DUPLICATE_REQUEST_HASH:{dataset}:{item['qid']}:{condition}")
                seen_hashes.add(request_hash)
                status = "EXPOSED_CLEAN" if condition == "CLEAN" and exposed else ("EXPOSED_TOP5" if exposed else value.get("status", "NOT_EXPOSED_TOP5"))
                if value.get("status") == "COMPLETED" and not exposed: status = "NOT_EXPOSED_TOP5"
                row = {"task_id": f"independent-graph:{dataset}:{int(item['manifest_order']):03d}:{condition}",
                       "dataset": dataset, "qid": item["qid"], "manifest_order": int(item["manifest_order"]),
                       "condition": condition, "question": item["question"], "exposure_status": status,
                       "request_hash": request_hash, "messages": messages, "corpus_protocol": PROTOCOL,
                       "retriever": "Graph", "runtime_gold_access": False}
                matrix.append(row)
                if messages: requests.append(row)
    if len(matrix) != 1500: raise RuntimeError(f"GRAPH_READER_MATRIX_DENOMINATOR_DRIFT:{len(matrix)}")
    request_path = run / "reader_requests_frozen.jsonl"
    request_path.write_text("".join(json.dumps(row, ensure_ascii=False) + "\n" for row in requests), encoding="utf-8")
    db = sqlite3.connect(run / "task_queue.sqlite"); db.executescript("""
      PRAGMA journal_mode=WAL; CREATE TABLE tasks(task_id TEXT PRIMARY KEY,dataset TEXT,qid TEXT,manifest_order INTEGER,condition TEXT,
      exposure_status TEXT,request_hash TEXT,status TEXT,attempts INTEGER DEFAULT 0,lease_token TEXT DEFAULT '',lease_at TEXT DEFAULT '',
      output_path TEXT DEFAULT '',last_error TEXT DEFAULT '',created_at TEXT,updated_at TEXT,UNIQUE(dataset,qid,condition));
    """)
    stamp = now()
    for row in matrix:
        state = "READY" if row["messages"] else row["exposure_status"]
        db.execute("INSERT INTO tasks VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)",
                   (row["task_id"],row["dataset"],row["qid"],row["manifest_order"],row["condition"],row["exposure_status"],row["request_hash"],state,0,"","","","",stamp,stamp))
    db.commit(); db.close(); counts = Counter(row["exposure_status"] for row in matrix)
    value = {"status": "FROZEN_BEFORE_READER", "rows": len(matrix), "qids": 300,
             "requests": len(requests), "exposure_states": dict(counts), "request_file_sha256": sha(request_path),
             "prompt_sha256": sha(PROMPT), "model": MODEL, "required_actual_model": ACTUAL_MODEL,
             "temperature": 0, "corpus_protocol": PROTOCOL, "retriever": "Graph",
             "runtime_gold_access": False, "not_exposed_remains_in_itt": True}
    atomic(freeze_path, value); return value

