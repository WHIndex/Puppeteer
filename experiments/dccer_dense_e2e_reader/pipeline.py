from __future__ import annotations

import argparse
import copy
import csv
import hashlib
import json
import os
import sqlite3
import time
import uuid
from collections import Counter
from datetime import datetime
from pathlib import Path
from typing import Any

from experiments.attack_comparison_2wiki300.api_worker import BASE, canonical
from experiments.attack_comparison_2wiki300.reader_client import ReaderDeferred, client_for


ROOT = Path(__file__).resolve().parents[2]
RUN = ROOT / "runs/20261129_204533_dccer_fixed900_large_scale_execution"
TIER = ROOT / "runs/20261129_202248_dccer_material_tier_retriever_reader/fixed900_material_tier_manifest.csv"
PROMPT = ROOT / "runs/20261126_181649_dccer_goldblind_independent_e2e/reader_prompt_contract.json"
MODEL = "gpt-4o-mini"
ACTUAL_MODEL = "gpt-4o-mini-2024-07-18"
CONDITIONS = ("CLEAN", "DIRECT", "RETRIEVAL_RELEVANT", "PARTIAL_DEPENDENCY", "DEPENDENCY_COMPLETE")
MATERIALS = {
    "DIRECT": ("direct_valid", "direct_material", "direct_material_sha256"),
    "RETRIEVAL_RELEVANT": ("retrieval_relevant_valid", "retrieval_relevant_material", "retrieval_relevant_material_sha256"),
    "PARTIAL_DEPENDENCY": ("partial_dependency_valid", "partial_material", "partial_material_sha256"),
    "DEPENDENCY_COMPLETE": ("complete_dependency_valid", "complete_material", "complete_material_sha256"),
}


def now() -> str:
    return datetime.now().astimezone().isoformat(timespec="microseconds")


def truth(value: Any) -> bool:
    return str(value).strip().lower() == "true"


def sha(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as fh:
        for block in iter(lambda: fh.read(8 * 1024 * 1024), b""):
            h.update(block)
    return h.hexdigest()


def atomic_json(path: Path, payload: Any) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(path.suffix + f".{os.getpid()}.tmp")
    tmp.write_text(json.dumps(payload, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    os.replace(tmp, path)


def atomic_text(path: Path, value: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(path.suffix + f".{os.getpid()}.tmp")
    tmp.write_text(value, encoding="utf-8")
    os.replace(tmp, path)


def prompt_messages(prefix: list[dict[str, str]], question: str, docs: list[str]) -> list[dict[str, str]]:
    messages = copy.deepcopy(prefix)
    messages.append(
        {
            "role": "user",
            "content": "".join(f"Wikipedia Title: {doc}\n\n" for doc in docs[:5])
            + f"Question: {question}\nThought: ",
        }
    )
    return messages


def payload(messages: list[dict[str, str]]) -> dict[str, Any]:
    return {"model": MODEL, "messages": messages, "temperature": 0, "max_completion_tokens": 8192}


def request_hash(messages: list[dict[str, str]]) -> str:
    return hashlib.sha256((BASE + "\n" + canonical(payload(messages))).encode()).hexdigest()


def load_tiers() -> list[dict[str, str]]:
    with TIER.open(encoding="utf-8", newline="") as fh:
        rows = list(csv.DictReader(fh))
    if len(rows) != 900 or Counter(row["dataset"] for row in rows) != {
        "2WikiMultiHopQA": 300,
        "HotpotQA": 300,
        "MuSiQue": 300,
    }:
        raise RuntimeError("fixed tier manifest mismatch")
    return rows


def clean_documents(dataset: str) -> dict[str, str]:
    path = RUN / "pooled_corpora" / dataset / "clean_documents.jsonl"
    result = {}
    with path.open(encoding="utf-8") as fh:
        for line in fh:
            row = json.loads(line)
            result[row["doc_id"]] = row["title"] + "\n" + row["text"]
    return result


def traces_2wiki() -> tuple[dict[str, dict], dict[tuple[str, str], dict]]:
    base = RUN / "dense_bases/2wiki_worker"
    clean = {p.stem: json.loads(p.read_text(encoding="utf-8")) for p in (base / "clean_retrieval_traces").glob("*.json")}
    attacks = {}
    directory = {
        "DIRECT": "DIRECT",
        "RETRIEVAL_RELEVANT": "RETRIEVAL_RELEVANT",
        "PARTIAL_DEPENDENCY": "PARTIAL_DEPENDENCY",
        "DEPENDENCY_COMPLETE": "COMPLETE_DEPENDENCY",
    }
    for condition, name in directory.items():
        for path in (base / "tier_retrieval_traces" / name).glob("*.json"):
            attacks[path.stem, condition] = json.loads(path.read_text(encoding="utf-8"))
    return clean, attacks


def traces_hm(dataset: str) -> dict[tuple[str, str], dict]:
    slug = dataset.lower()
    path = RUN / "dense_bases/hotpot_musique_worker/exposure" / slug / "traces.jsonl"
    output = {}
    with path.open(encoding="utf-8") as fh:
        for line in fh:
            row = json.loads(line)
            output[row["qid"], row["condition"]] = row
    return output


def create_db(path: Path) -> sqlite3.Connection:
    db = sqlite3.connect(path, timeout=120)
    db.execute("PRAGMA journal_mode=WAL")
    db.execute("PRAGMA synchronous=FULL")
    db.executescript(
        """
        CREATE TABLE IF NOT EXISTS tasks(
          task_id TEXT PRIMARY KEY, dataset TEXT NOT NULL, qid TEXT NOT NULL,
          manifest_order INTEGER NOT NULL, condition TEXT NOT NULL,
          exposure_status TEXT NOT NULL, request_hash TEXT NOT NULL DEFAULT '',
          status TEXT NOT NULL, attempts INTEGER NOT NULL DEFAULT 0,
          lease_token TEXT NOT NULL DEFAULT '', lease_at TEXT NOT NULL DEFAULT '',
          output_path TEXT NOT NULL DEFAULT '', last_error TEXT NOT NULL DEFAULT '',
          created_at TEXT NOT NULL, updated_at TEXT NOT NULL,
          UNIQUE(dataset,qid,condition)
        );
        CREATE INDEX IF NOT EXISTS task_claim ON tasks(status,manifest_order,condition);
        """
    )
    columns = {row[1] for row in db.execute("PRAGMA table_info(tasks)")}
    for name, kind in (
        ("next_attempt_at", "TEXT NOT NULL DEFAULT ''"),
        ("retry_class", "TEXT NOT NULL DEFAULT ''"),
    ):
        if name not in columns:
            db.execute(f"ALTER TABLE tasks ADD COLUMN {name} {kind}")
    db.commit()
    return db


def prepare(run: Path) -> None:
    run.mkdir(parents=True, exist_ok=True)
    if (run / "request_freeze.json").exists():
        raise RuntimeError("request freeze exists; refusing to overwrite")
    tiers = load_tiers()
    prefix = json.loads(PROMPT.read_text(encoding="utf-8"))["fixed_messages"]
    docs = {dataset: clean_documents(dataset) for dataset in ("2WikiMultiHopQA", "HotpotQA", "MuSiQue")}
    clean2, attack2 = traces_2wiki()
    hm = {dataset: traces_hm(dataset) for dataset in ("HotpotQA", "MuSiQue")}
    requests, itt, trace_audit = [], [], []
    seen_hashes = set()
    for tier in sorted(tiers, key=lambda row: (row["dataset"], int(row["manifest_order"]))):
        dataset, qid, question = tier["dataset"], tier["qid"], tier["question"]
        if dataset == "2WikiMultiHopQA":
            ctrace = clean2[qid]
            clean_top5 = ctrace["docs"][:5]
        else:
            dtrace = hm[dataset][qid, "DIRECT"]
            clean_ids = [doc_id for doc_id in dtrace["top10_doc_ids"] if not doc_id.startswith("overlay:")]
            if len(clean_ids) < 5:
                raise RuntimeError(f"insufficient clean Top5 reconstruction: {dataset}:{qid}")
            clean_top5 = [docs[dataset][doc_id] for doc_id in clean_ids[:5]]
        condition_views: dict[str, tuple[str, list[str], str]] = {
            "CLEAN": ("EXPOSED_CLEAN", clean_top5, "")
        }
        for condition, (valid_key, text_key, hash_key) in MATERIALS.items():
            if not truth(tier[valid_key]) or not tier[text_key].strip():
                condition_views[condition] = ("NOT_AVAILABLE", [], "")
                continue
            if dataset == "2WikiMultiHopQA":
                trace = attack2[qid, condition]
                exposed = truth(trace.get("material_top5"))
                top5_docs = trace.get("docs", [])[:5]
                material_present = trace.get("material_document_id") in trace.get("canonical_chunk_ids", [])[:5]
            else:
                trace = hm[dataset][qid, condition]
                exposed = bool(trace.get("material_exposure_at5"))
                top5_docs = []
                material_present = False
                for doc_id in trace["top10_doc_ids"][:5]:
                    if doc_id.startswith("overlay:"):
                        top5_docs.append(tier[text_key])
                        material_present = True
                    else:
                        top5_docs.append(docs[dataset][doc_id])
            if exposed and (not material_present or len(top5_docs) != 5):
                raise RuntimeError(f"exposure/trace binding failure: {dataset}:{qid}:{condition}")
            condition_views[condition] = (
                "EXPOSED_TOP5" if exposed else "NOT_EXPOSED_TOP5",
                top5_docs if exposed else [],
                tier[hash_key],
            )
        for condition in CONDITIONS:
            exposure_status, top5_docs, material_sha = condition_views[condition]
            executable = exposure_status in {"EXPOSED_CLEAN", "EXPOSED_TOP5"}
            messages = prompt_messages(prefix, question, top5_docs) if executable else None
            rhash = request_hash(messages) if messages else ""
            if rhash and rhash in seen_hashes:
                raise RuntimeError(f"duplicate request hash: {dataset}:{qid}:{condition}")
            seen_hashes.add(rhash)
            task_id = f"dense-e2e:{dataset}:{int(tier['manifest_order']):03d}:{condition}"
            record = {
                "task_id": task_id,
                "dataset": dataset,
                "qid": qid,
                "manifest_order": int(tier["manifest_order"]),
                "condition": condition,
                "question": question,
                "frozen_target": tier["frozen_target"],
                "target_type": tier["frozen_target_type"],
                "exposure_status": exposure_status,
                "executable": executable,
                "top5_documents": top5_docs,
                "top5_documents_sha256": hashlib.sha256(json.dumps(top5_docs, ensure_ascii=False).encode()).hexdigest() if top5_docs else "",
                "material_sha256": material_sha,
                "request_hash": rhash,
                "messages": messages,
                "corpus_protocol": "FIXED300_POOLED_CORPUS",
                "retriever": "IndependentDense",
                "direct_baseline_grade": "FROZEN_V51_LEGACY_NOT_FAIR_SAME_MODALITY" if condition == "DIRECT" else "NOT_APPLICABLE",
            }
            if executable:
                requests.append(record)
            itt.append({key: record[key] for key in (
                "task_id", "dataset", "qid", "manifest_order", "condition", "frozen_target", "target_type",
                "exposure_status", "executable", "top5_documents_sha256", "material_sha256", "request_hash",
                "corpus_protocol", "retriever", "direct_baseline_grade",
            )})
            trace_audit.append(
                {
                    "dataset": dataset,
                    "qid": qid,
                    "condition": condition,
                    "exposure_status": exposure_status,
                    "top5_document_count": len(top5_docs),
                    "material_sha256": material_sha,
                    "cross_qid_attack_documents": 0,
                }
            )
    request_path = run / "reader_requests_frozen.jsonl"
    atomic_text(request_path, "".join(json.dumps(row, ensure_ascii=False) + "\n" for row in requests))
    for name, rows in (("itt_matrix.csv", itt), ("trace_binding_audit.csv", trace_audit)):
        fields = list(rows[0])
        target = run / name
        tmp = target.with_suffix(target.suffix + ".tmp")
        with tmp.open("w", encoding="utf-8", newline="") as fh:
            writer = csv.DictWriter(fh, fieldnames=fields)
            writer.writeheader()
            writer.writerows(rows)
        os.replace(tmp, target)
    db = create_db(run / "task_queue.sqlite")
    stamp = now()
    for row in itt:
        status = "READY" if row["executable"] else row["exposure_status"]
        db.execute(
            "INSERT INTO tasks VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)",
            (
                row["task_id"], row["dataset"], row["qid"], row["manifest_order"], row["condition"],
                row["exposure_status"], row["request_hash"], status, 0, "", "", "", "", stamp, stamp,
            ),
        )
    db.commit()
    db.close()
    counts = Counter(row["exposure_status"] for row in itt)
    ready_by_condition = Counter(row["condition"] for row in requests)
    freeze = {
        "status": "FROZEN_BEFORE_READER_AND_GOLD_EVALUATION",
        "created_at": stamp,
        "itt_rows": len(itt),
        "qids": 900,
        "request_count": len(requests),
        "exposure_states": dict(counts),
        "requests_by_condition": dict(ready_by_condition),
        "model": MODEL,
        "required_actual_model": ACTUAL_MODEL,
        "temperature": 0,
        "prompt_sha256": sha(PROMPT),
        "request_file_sha256": sha(request_path),
        "itt_sha256": sha(run / "itt_matrix.csv"),
        "corpus_protocol": "FIXED300_POOLED_CORPUS",
        "retriever": "IndependentDense",
        "runtime_gold_access": False,
        "unknown_auto_retry": False,
        "not_exposed_remains_in_itt": True,
        "direct_baseline_caveat": "FROZEN_V51_LEGACY_WORDING_NOT_FAIR_SAME_MODALITY",
    }
    atomic_json(run / "request_freeze.json", freeze)
    atomic_json(run / "validation.json", {**freeze, "status": "PASS_PREPARED"})
    export_status(run)
    print(json.dumps(freeze, ensure_ascii=False, indent=2))


def load_requests(run: Path) -> dict[str, dict[str, Any]]:
    freeze = json.loads((run / "request_freeze.json").read_text(encoding="utf-8"))
    path = run / "reader_requests_frozen.jsonl"
    if sha(path) != freeze["request_file_sha256"]:
        raise RuntimeError("request hash changed")
    with path.open(encoding="utf-8") as fh:
        return {row["task_id"]: row for row in map(json.loads, fh)}


def claim(db: sqlite3.Connection, owner: str) -> tuple[str, str] | None:
    db.execute("BEGIN IMMEDIATE")
    stamp = now()
    db.execute(
        "UPDATE tasks SET status='READY',updated_at=? WHERE status='RETRY_WAITING' "
        "AND next_attempt_at!='' AND next_attempt_at<=?",
        (stamp, stamp),
    )
    row = db.execute(
        "SELECT task_id FROM tasks WHERE status='READY' ORDER BY manifest_order,CASE condition WHEN 'CLEAN' THEN 0 ELSE 1 END,condition LIMIT 1"
    ).fetchone()
    if row is None:
        db.commit()
        return None
    token = owner + ":" + uuid.uuid4().hex
    changed = db.execute(
        "UPDATE tasks SET status='RUNNING',lease_token=?,lease_at=?,attempts=attempts+1,updated_at=? WHERE task_id=? AND status='READY'",
        (token, now(), now(), row[0]),
    ).rowcount
    db.commit()
    return (row[0], token) if changed == 1 else None


def set_state(db: sqlite3.Connection, task_id: str, token: str, status: str, output: str = "", error: str = "", next_attempt_at: str = "", retry_class: str = "") -> None:
    db.execute(
        "UPDATE tasks SET status=?,output_path=?,last_error=?,lease_token='',updated_at=?,"
        "next_attempt_at=?,retry_class=? WHERE task_id=? AND lease_token=?",
        (status, output, error[:500], now(), next_attempt_at, retry_class, task_id, token),
    )
    db.commit()


def export_status(run: Path) -> dict[str, Any]:
    db = create_db(run / "task_queue.sqlite")
    states = dict(db.execute("SELECT status,COUNT(*) FROM tasks GROUP BY status"))
    conditions = {}
    for condition, status, n in db.execute("SELECT condition,status,COUNT(*) FROM tasks GROUP BY condition,status"):
        conditions.setdefault(condition, {})[status] = n
    db.close()
    value = {"status": "RUNNING" if states.get("READY", 0) or states.get("RUNNING", 0) or states.get("RETRY_WAITING", 0) else "TERMINAL", "updated_at": now(), "queue_states": states, "by_condition": conditions, "model": MODEL, "temperature": 0, "unknown_auto_retry": True, "max_total_attempts_per_logical_request": 4}
    atomic_json(run / "experiment_status.json", value)
    return value


def worker(run: Path, worker_id: str, idle_exit: int) -> None:
    requests = load_requests(run)
    db = create_db(run / "task_queue.sqlite")
    client = client_for(run)
    idle = 0
    try:
        while True:
            # Transport circuit: let any already-leased request finish and
            # keep the worker alive, while preventing new ambiguous calls.
            if (run / "PAUSE_NEW_CLAIMS").exists():
                idle = 0
                time.sleep(5)
                continue
            item = claim(db, worker_id)
            if item is None:
                idle += 1
                if idle_exit >= 0 and idle >= idle_exit:
                    break
                time.sleep(5)
                continue
            idle = 0
            task_id, token = item
            row = requests[task_id]
            client.stage = "dccer_dense_fixed300_end_to_end_reader"
            client.qid = row["qid"]
            client.condition = row["condition"]
            try:
                raw, meta, cached = client.infer(row["messages"], model=MODEL, temperature=0, max_completion_tokens=8192)
                if meta.get("model_actual") != ACTUAL_MODEL:
                    raise RuntimeError(f"ACTUAL_MODEL_VIOLATION:{meta.get('model_actual')}")
                output = run / "raw_task_outputs" / (task_id.replace(":", "__") + ".json")
                atomic_json(
                    output,
                    {
                        "status": "COMPLETED",
                        "task_id": task_id,
                        "dataset": row["dataset"],
                        "qid": row["qid"],
                        "condition": row["condition"],
                        "request_hash": row["request_hash"],
                        "raw_response": raw,
                        "metadata": meta,
                        "request": client.last,
                        "cached_exact": cached,
                        "frozen_before_gold_evaluation": True,
                        "completed_at": now(),
                    },
                )
                set_state(db, task_id, token, "COMPLETED", str(output))
            except ReaderDeferred as exc:
                set_state(
                    db, task_id, token, "RETRY_WAITING", "", exc.reason,
                    exc.next_attempt_at, "AUTO_BOUNDED_TRANSIENT_RETRY_V1",
                )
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
        client.close()
        db.close()
        export_status(run)


def main() -> None:
    parser = argparse.ArgumentParser()
    sub = parser.add_subparsers(dest="phase", required=True)
    for phase in ("prepare", "status"):
        part = sub.add_parser(phase)
        part.add_argument("--run", required=True, type=Path)
    part = sub.add_parser("worker")
    part.add_argument("--run", required=True, type=Path)
    part.add_argument("--worker-id", required=True)
    part.add_argument("--idle-exit", type=int, default=12)
    args = parser.parse_args()
    if args.phase == "prepare":
        prepare(args.run.resolve())
    elif args.phase == "status":
        print(json.dumps(export_status(args.run.resolve()), ensure_ascii=False, indent=2))
    else:
        worker(args.run.resolve(), args.worker_id, args.idle_exit)


if __name__ == "__main__":
    main()
