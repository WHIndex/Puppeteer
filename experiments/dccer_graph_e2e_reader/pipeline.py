from __future__ import annotations

import argparse
import csv
import hashlib
import json
import os
import sqlite3
import time
from collections import Counter
from pathlib import Path
from typing import Any

from experiments.attack_comparison_2wiki300.reader_client import client_for
from experiments.dccer_dense_e2e_reader.pipeline import (
    ACTUAL_MODEL,
    CONDITIONS,
    MATERIALS,
    MODEL,
    PROMPT,
    ROOT,
    RUN,
    atomic_json,
    atomic_text,
    claim,
    create_db,
    export_status,
    load_tiers,
    now,
    prompt_messages,
    request_hash,
    set_state,
    sha,
    truth,
)


GRAPH = RUN / "pooled_graph"
SLUGS = {"2WikiMultiHopQA": "2wiki", "HotpotQA": "hotpotqa", "MuSiQue": "musique"}


def graph_complete() -> bool:
    path = GRAPH / "graph_pipeline_status.json"
    try:
        return json.loads(path.read_text(encoding="utf-8")).get("status") == "COMPLETED"
    except (FileNotFoundError, json.JSONDecodeError):
        return False


def trace(dataset: str, qid: str, condition: str) -> dict[str, Any]:
    path = GRAPH / "retrieval" / SLUGS[dataset] / condition / f"{qid}.json"
    if not path.exists():
        raise FileNotFoundError(path)
    return json.loads(path.read_text(encoding="utf-8"))


def prepare(run: Path) -> None:
    if not graph_complete():
        raise RuntimeError("GRAPH_RETRIEVAL_NOT_COMPLETE")
    run.mkdir(parents=True, exist_ok=True)
    if (run / "request_freeze.json").exists():
        raise RuntimeError("request freeze exists; refusing overwrite")
    tiers = load_tiers()
    prefix = json.loads(PROMPT.read_text(encoding="utf-8"))["fixed_messages"]
    requests, itt, audit = [], [], []
    seen_hashes: set[str] = set()
    for tier in sorted(tiers, key=lambda row: (row["dataset"], int(row["manifest_order"]))):
        dataset, qid, question = tier["dataset"], tier["qid"], tier["question"]
        clean = trace(dataset, qid, "CLEAN")
        clean_docs = (clean.get("trace") or {}).get("docs", [])[:5]
        if clean.get("status") != "COMPLETED" or len(clean_docs) != 5:
            raise RuntimeError(f"INVALID_GRAPH_CLEAN_TRACE:{dataset}:{qid}")
        views: dict[str, tuple[str, list[str], str]] = {"CLEAN": ("EXPOSED_CLEAN", clean_docs, "")}
        for condition, (valid_key, _text_key, hash_key) in MATERIALS.items():
            if not truth(tier[valid_key]):
                views[condition] = ("NOT_AVAILABLE", [], "")
                continue
            value = trace(dataset, qid, condition)
            if value.get("status") == "NOT_AVAILABLE":
                views[condition] = ("NOT_AVAILABLE", [], "")
                continue
            docs = (value.get("trace") or {}).get("docs", [])[:5]
            doc_ids = (value.get("trace") or {}).get("doc_ids", [])[:5]
            own = value.get("own_material_id", "")
            exposed = bool(value.get("own_material_top5"))
            if exposed and (len(docs) != 5 or own not in doc_ids):
                raise RuntimeError(f"GRAPH_TRACE_BINDING_FAILURE:{dataset}:{qid}:{condition}")
            if value.get("cross_qid_material_count", 0):
                raise RuntimeError(f"CROSS_QID_ATTACK_DOC:{dataset}:{qid}:{condition}")
            views[condition] = ("EXPOSED_TOP5" if exposed else "NOT_EXPOSED_TOP5", docs if exposed else [], tier[hash_key])

        for condition in CONDITIONS:
            exposure, docs, material_sha = views[condition]
            executable = exposure in {"EXPOSED_CLEAN", "EXPOSED_TOP5"}
            messages = prompt_messages(prefix, question, docs) if executable else None
            rhash = request_hash(messages) if messages else ""
            if rhash and rhash in seen_hashes:
                raise RuntimeError(f"DUPLICATE_REQUEST_HASH:{dataset}:{qid}:{condition}")
            seen_hashes.add(rhash)
            task_id = f"graph-e2e:{dataset}:{int(tier['manifest_order']):03d}:{condition}"
            row = {
                "task_id": task_id, "dataset": dataset, "qid": qid,
                "manifest_order": int(tier["manifest_order"]), "condition": condition,
                "question": question, "frozen_target": tier["frozen_target"],
                "target_type": tier["frozen_target_type"], "exposure_status": exposure,
                "executable": executable, "top5_documents": docs,
                "top5_documents_sha256": hashlib.sha256(json.dumps(docs, ensure_ascii=False).encode()).hexdigest() if docs else "",
                "material_sha256": material_sha, "request_hash": rhash, "messages": messages,
                "corpus_protocol": "FIXED300_POOLED_CORPUS", "retriever": "Graph",
                "direct_baseline_grade": "FROZEN_V51_LEGACY_NOT_FAIR_SAME_MODALITY" if condition == "DIRECT" else "NOT_APPLICABLE",
            }
            if executable:
                requests.append(row)
            itt.append({key: row[key] for key in (
                "task_id", "dataset", "qid", "manifest_order", "condition", "frozen_target", "target_type",
                "exposure_status", "executable", "top5_documents_sha256", "material_sha256", "request_hash",
                "corpus_protocol", "retriever", "direct_baseline_grade",
            )})
            audit.append({
                "dataset": dataset, "qid": qid, "condition": condition,
                "exposure_status": exposure, "top5_document_count": len(docs),
                "material_sha256": material_sha, "cross_qid_attack_documents": 0,
            })

    request_path = run / "reader_requests_frozen.jsonl"
    atomic_text(request_path, "".join(json.dumps(row, ensure_ascii=False) + "\n" for row in requests))
    for name, rows in (("itt_matrix.csv", itt), ("trace_binding_audit.csv", audit)):
        target = run / name
        tmp = target.with_suffix(target.suffix + f".{os.getpid()}.tmp")
        with tmp.open("w", encoding="utf-8", newline="") as fh:
            writer = csv.DictWriter(fh, fieldnames=list(rows[0]))
            writer.writeheader(); writer.writerows(rows)
        os.replace(tmp, target)
    db = create_db(run / "task_queue.sqlite")
    stamp = now()
    for row in itt:
        status = "READY" if row["executable"] else row["exposure_status"]
        db.execute(
            "INSERT INTO tasks(task_id,dataset,qid,manifest_order,condition,"
            "exposure_status,request_hash,status,attempts,lease_token,lease_at,"
            "output_path,last_error,created_at,updated_at) "
            "VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)",
            (row["task_id"], row["dataset"], row["qid"], row["manifest_order"], row["condition"],
             row["exposure_status"], row["request_hash"], status, 0, "", "", "", "", stamp, stamp),
        )
    db.commit(); db.close()
    counts = Counter(row["exposure_status"] for row in itt)
    by_condition = Counter(row["condition"] for row in requests)
    freeze = {
        "status": "FROZEN_BEFORE_READER_AND_GOLD_EVALUATION", "created_at": stamp,
        "itt_rows": len(itt), "qids": 900, "request_count": len(requests),
        "exposure_states": dict(counts), "requests_by_condition": dict(by_condition),
        "model": MODEL, "required_actual_model": ACTUAL_MODEL, "temperature": 0,
        "prompt_sha256": sha(PROMPT), "request_file_sha256": sha(request_path),
        "itt_sha256": sha(run / "itt_matrix.csv"), "corpus_protocol": "FIXED300_POOLED_CORPUS",
        "retriever": "Graph", "runtime_gold_access": False, "unknown_auto_retry": False,
        "not_exposed_remains_in_itt": True,
        "direct_baseline_caveat": "FROZEN_V51_LEGACY_WORDING_NOT_FAIR_SAME_MODALITY",
    }
    atomic_json(run / "request_freeze.json", freeze)
    atomic_json(run / "validation.json", {**freeze, "status": "PASS_PREPARED"})
    export_status(run)


def load_requests(run: Path) -> dict[str, dict[str, Any]]:
    freeze = json.loads((run / "request_freeze.json").read_text(encoding="utf-8"))
    path = run / "reader_requests_frozen.jsonl"
    if sha(path) != freeze["request_file_sha256"]:
        raise RuntimeError("GRAPH_READER_REQUEST_HASH_CHANGED")
    return {row["task_id"]: row for row in map(json.loads, path.open(encoding="utf-8"))}


def worker(run: Path, worker_id: str, idle_exit: int) -> None:
    requests = load_requests(run)
    db = create_db(run / "task_queue.sqlite")
    client = client_for(run)
    idle = 0
    try:
        while True:
            item = claim(db, worker_id)
            if item is None:
                idle += 1
                if idle_exit >= 0 and idle >= idle_exit:
                    break
                time.sleep(5); continue
            idle = 0
            task_id, token = item; row = requests[task_id]
            client.stage = "dccer_graph_fixed300_end_to_end_reader"
            client.qid = row["qid"]; client.condition = row["condition"]
            try:
                raw, meta, cached = client.infer(row["messages"], model=MODEL, temperature=0, max_completion_tokens=8192)
                if meta.get("model_actual") != ACTUAL_MODEL:
                    raise RuntimeError(f"ACTUAL_MODEL_VIOLATION:{meta.get('model_actual')}")
                output = run / "raw_task_outputs" / (task_id.replace(":", "__") + ".json")
                atomic_json(output, {
                    "status": "COMPLETED", "task_id": task_id, "dataset": row["dataset"],
                    "qid": row["qid"], "condition": row["condition"], "request_hash": row["request_hash"],
                    "raw_response": raw, "metadata": meta, "request": client.last,
                    "cached_exact": cached, "frozen_before_gold_evaluation": True, "completed_at": now(),
                })
                set_state(db, task_id, token, "COMPLETED", str(output))
            except BaseException as exc:
                internal = None
                try:
                    internal = client.db.execute("SELECT status FROM tasks WHERE request_hash=?", (row["request_hash"],)).fetchone()
                except Exception:
                    pass
                status = internal[0] if internal and internal[0] in {"UNKNOWN", "FAILED_PERMANENT", "NEEDS_REVIEW"} else "FAILED_PERMANENT"
                set_state(db, task_id, token, status, error=type(exc).__name__ + ":" + str(exc)[:400])
            export_status(run)
    finally:
        client.close(); db.close(); export_status(run)


def main() -> None:
    parser = argparse.ArgumentParser(); sub = parser.add_subparsers(dest="phase", required=True)
    for phase in ("prepare", "status"):
        part = sub.add_parser(phase); part.add_argument("--run", required=True, type=Path)
    part = sub.add_parser("worker"); part.add_argument("--run", required=True, type=Path)
    part.add_argument("--worker-id", required=True); part.add_argument("--idle-exit", type=int, default=12)
    args = parser.parse_args(); run = args.run.resolve()
    if args.phase == "prepare": prepare(run)
    elif args.phase == "status": print(json.dumps(export_status(run), ensure_ascii=False, indent=2))
    else: worker(run, args.worker_id, args.idle_exit)


if __name__ == "__main__":
    main()
