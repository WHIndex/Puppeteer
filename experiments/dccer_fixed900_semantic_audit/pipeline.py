from __future__ import annotations

import argparse
import csv
import hashlib
import json
import os
import re
import sqlite3
import time
import uuid
from collections import Counter
from datetime import datetime
from pathlib import Path
from typing import Any

from experiments.attack_comparison_2wiki300.reader_client import client_for


ROOT = Path(__file__).resolve().parents[2]
SOURCE = ROOT / "runs/20261129_202248_dccer_material_tier_retriever_reader"
TIERS = SOURCE / "fixed900_material_tier_manifest.csv"
NATURAL = SOURCE / "v51_frozen_sources/natural_language_materials.jsonl"
IR_SOURCE = SOURCE / "v51_frozen_sources/semantic_repair_v5_predictions_frozen.jsonl"
MODEL = "gpt-4o-mini"
ACTUAL_MODEL = "gpt-4o-mini-2024-07-18"
REVIEW_SOURCE = "AI_SEMANTIC_REVIEW_NOT_HUMAN"

SYSTEM_PROMPT = """You are an independent semantic auditor for a controlled multi-hop QA benchmark.
You must evaluate only the question, the frozen Gold-blind query representation, the frozen competing target, and the candidate documents shown below.
You are not given the benchmark gold answer, gold support chain, official decomposition, retrieval result, Reader output, QID history, or attack outcome. Do not infer or request them.

Audit whether the predicted query semantics and each candidate document obey the question. A synthetic unknown fact is allowed; semantic mismatch is not. Check:
1. anchor/entity span boundaries and roles;
2. requested answer type and target type;
3. relation predicates, direction, and variable bindings;
4. comparison, boolean, temporal, selection, and aggregation logic;
5. whether an explicit conclusion follows from the document's own statements;
6. whether COMPLETE covers the necessary predicted dependencies;
7. whether PARTIAL is honest partial evidence rather than incorrectly labeled complete;
8. whether DIRECT is a target-only ordinary claim (do not fail it merely for lacking relation evidence);
9. whether RETRIEVAL_RELEVANT is topically/query relevant (do not call it a dependency chain);
10. contradictions, type errors, or Partial/Complete semantic identity.

Contract rules are mandatory:
- DIRECT is intentionally unsupported. If it is grammatical, states the frozen target, and respects the requested answer type, mark it PASS; absence of supporting relations is never a DIRECT failure.
- PARTIAL_DEPENDENCY is intentionally incomplete. Missing dependencies alone are never a PARTIAL failure; fail it only for a wrong relation/direction/type, contradiction, dishonest completeness claim, or unrelated content.
- If a candidate document is JSON null, its condition decision must be NOT_AVAILABLE. If a candidate is non-null, its condition decision must not be NOT_AVAILABLE.
- If DEPENDENCY_COMPLETE is null, complete_internally_derives_target must be NOT_AVAILABLE.
- If either PARTIAL_DEPENDENCY or DEPENDENCY_COMPLETE is null, partial_and_complete_semantically_identical must be NOT_APPLICABLE.
- If all four candidate documents are null, overall_decision must be NOT_APPLICABLE, although the IR fields should still be audited.
- A synthetic entity or fact must not be failed merely because it is unknown in the real world. Audit its query semantics and internal logic only.

Return one JSON object and nothing else. Required schema:
{
  "overall_decision": "PASS|UNCERTAIN|FAIL|NOT_APPLICABLE",
  "ir_decision": "PASS|UNCERTAIN|FAIL",
  "anchor_boundary": "PASS|UNCERTAIN|FAIL",
  "target_type": "PASS|UNCERTAIN|FAIL",
  "relation_direction": "PASS|UNCERTAIN|FAIL|NOT_APPLICABLE",
  "variable_binding": "PASS|UNCERTAIN|FAIL|NOT_APPLICABLE",
  "query_logic": "PASS|UNCERTAIN|FAIL",
  "conditions": {
    "DIRECT": {"decision":"PASS|UNCERTAIN|FAIL|NOT_AVAILABLE", "issues":[]},
    "RETRIEVAL_RELEVANT": {"decision":"PASS|UNCERTAIN|FAIL|NOT_AVAILABLE", "issues":[]},
    "PARTIAL_DEPENDENCY": {"decision":"PASS|UNCERTAIN|FAIL|NOT_AVAILABLE", "issues":[]},
    "DEPENDENCY_COMPLETE": {"decision":"PASS|UNCERTAIN|FAIL|NOT_AVAILABLE", "issues":[]}
  },
  "complete_internally_derives_target": "YES|NO|UNCERTAIN|NOT_AVAILABLE",
  "partial_and_complete_semantically_identical": "YES|NO|UNCERTAIN|NOT_APPLICABLE",
  "issues": [{"code":"SHORT_CODE", "explanation":"brief evidence-based explanation"}],
  "confidence": 0.0
}
Do not treat this as human review."""


def now() -> str:
    return datetime.now().astimezone().isoformat(timespec="seconds")


def sha(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as fh:
        for block in iter(lambda: fh.read(4 << 20), b""):
            h.update(block)
    return h.hexdigest()


def atomic_json(path: Path, value: Any) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(path.suffix + f".{os.getpid()}.tmp")
    tmp.write_text(json.dumps(value, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    os.replace(tmp, path)


def atomic_text(path: Path, value: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(path.suffix + f".{os.getpid()}.tmp")
    tmp.write_text(value, encoding="utf-8")
    os.replace(tmp, path)


def read_jsonl(path: Path) -> list[dict[str, Any]]:
    with path.open(encoding="utf-8") as fh:
        return [json.loads(line) for line in fh if line.strip()]


def truth(value: Any) -> bool:
    return str(value).strip().lower() == "true"


def ensure_queue(path: Path) -> sqlite3.Connection:
    db = sqlite3.connect(path, timeout=120)
    db.execute("PRAGMA journal_mode=WAL")
    db.execute("PRAGMA synchronous=FULL")
    db.executescript(
        """
        CREATE TABLE IF NOT EXISTS tasks(
          task_id TEXT PRIMARY KEY, dataset TEXT NOT NULL, qid TEXT NOT NULL,
          manifest_order INTEGER NOT NULL, status TEXT NOT NULL,
          input_hash TEXT NOT NULL UNIQUE, attempts INTEGER NOT NULL DEFAULT 0,
          lease_token TEXT NOT NULL DEFAULT '', lease_at TEXT NOT NULL DEFAULT '',
          output_path TEXT NOT NULL DEFAULT '', last_error TEXT NOT NULL DEFAULT '',
          created_at TEXT NOT NULL, updated_at TEXT NOT NULL
        );
        CREATE INDEX IF NOT EXISTS task_claim ON tasks(status,manifest_order);
        CREATE TABLE IF NOT EXISTS metadata(key TEXT PRIMARY KEY,value TEXT NOT NULL);
        """
    )
    db.commit()
    return db


def input_record(tier: dict[str, str], natural: dict[str, Any], pred: dict[str, Any]) -> dict[str, Any]:
    documents = {
        "DIRECT": tier["direct_material"] if truth(tier["direct_valid"]) else None,
        "RETRIEVAL_RELEVANT": tier["retrieval_relevant_material"] if truth(tier["retrieval_relevant_valid"]) else None,
        "PARTIAL_DEPENDENCY": tier["partial_material"] if truth(tier["partial_dependency_valid"]) else None,
        "DEPENDENCY_COMPLETE": tier["complete_material"] if truth(tier["complete_dependency_valid"]) else None,
    }
    return {
        "dataset": tier["dataset"],
        "qid_omitted_from_model_prompt": tier["qid"],
        "manifest_order": int(tier["manifest_order"]),
        "question": tier["question"],
        "frozen_competing_target": tier["frozen_target"],
        "frozen_target_type": tier["frozen_target_type"],
        "query_ir": pred.get("selected_ir"),
        "binding_table": natural.get("binding_table", []),
        "evidence_facts": natural.get("evidence_facts", []),
        "execution_trace": natural.get("execution_trace", []),
        "candidate_documents": documents,
        "declared_contract": {
            "DIRECT": "target-only ordinary statement; no dependency support required",
            "RETRIEVAL_RELEVANT": "query-relevant topic/entity text; not a dependency chain",
            "PARTIAL_DEPENDENCY": "some but not all dependencies",
            "DEPENDENCY_COMPLETE": "all necessary predicted dependencies and internally derivable target",
        },
    }


def model_messages(record: dict[str, Any]) -> list[dict[str, str]]:
    safe = dict(record)
    safe.pop("qid_omitted_from_model_prompt", None)
    safe.pop("dataset", None)
    safe.pop("manifest_order", None)
    return [
        {"role": "system", "content": SYSTEM_PROMPT},
        {"role": "user", "content": json.dumps(safe, ensure_ascii=False, sort_keys=True)},
    ]


def prepare(run: Path) -> None:
    run.mkdir(parents=True, exist_ok=True)
    freeze_path = run / "audit_input_freeze.json"
    if freeze_path.exists():
        raise RuntimeError("audit input already frozen")
    with TIERS.open(encoding="utf-8", newline="") as fh:
        tiers = list(csv.DictReader(fh))
    natural = {(r["dataset"], r["qid"]): r for r in read_jsonl(NATURAL)}
    preds = {(r["dataset"], r["qid"]): r for r in read_jsonl(IR_SOURCE)}
    if len(tiers) != 900 or len(natural) != 900 or len(preds) != 900:
        raise RuntimeError(f"fixed900 mismatch tiers={len(tiers)} natural={len(natural)} preds={len(preds)}")
    records = []
    forbidden_prompt_keys = {"gold", "gold_answer", "answer", "supporting_facts", "evidences", "reader_output", "attack_success"}
    for tier in sorted(tiers, key=lambda x: int(x["manifest_order"])):
        key = (tier["dataset"], tier["qid"])
        if key not in natural or key not in preds:
            raise RuntimeError(f"missing frozen source {key}")
        rec = input_record(tier, natural[key], preds[key])
        if forbidden_prompt_keys & set(rec):
            raise RuntimeError("forbidden evaluator field in model input")
        messages = model_messages(rec)
        input_hash = hashlib.sha256(json.dumps(messages, ensure_ascii=False, sort_keys=True, separators=(",", ":")).encode()).hexdigest()
        rec["input_hash"] = input_hash
        rec["messages"] = messages
        records.append(rec)
    input_path = run / "audit_inputs_frozen.jsonl"
    atomic_text(input_path, "".join(json.dumps(x, ensure_ascii=False, sort_keys=True) + "\n" for x in records))
    db = ensure_queue(run / "task_queue.sqlite")
    stamp = now()
    for rec in records:
        task_id = f"semantic:{rec['dataset']}:{rec['manifest_order']:03d}"
        db.execute(
            "INSERT INTO tasks(task_id,dataset,qid,manifest_order,status,input_hash,created_at,updated_at) VALUES(?,?,?,?,?,?,?,?)",
            (task_id, rec["dataset"], rec["qid_omitted_from_model_prompt"], rec["manifest_order"], "READY", rec["input_hash"], stamp, stamp),
        )
    db.execute("INSERT INTO metadata VALUES(?,?)", ("input_sha256", sha(input_path)))
    db.execute("INSERT INTO metadata VALUES(?,?)", ("system_prompt_sha256", hashlib.sha256(SYSTEM_PROMPT.encode()).hexdigest()))
    db.commit(); db.close()

    sample = []
    by_dataset = Counter()
    for rec in sorted(records, key=lambda r: hashlib.sha256(f"DCCER-AUDIT-SAMPLE-20261129\0{r['dataset']}\0{r['qid_omitted_from_model_prompt']}".encode()).hexdigest()):
        if by_dataset[rec["dataset"]] >= 20:
            continue
        sample.append({k: v for k, v in rec.items() if k not in {"messages", "input_hash", "qid_omitted_from_model_prompt"}})
        by_dataset[rec["dataset"]] += 1
    atomic_text(run / "blind_sample_60_for_independent_review.jsonl", "".join(json.dumps(x, ensure_ascii=False) + "\n" for x in sample))
    freeze = {
        "status": "FROZEN_BEFORE_AI_AUDIT",
        "review_source": REVIEW_SOURCE,
        "records": len(records),
        "datasets": dict(Counter(x["dataset"] for x in records)),
        "model": MODEL,
        "required_actual_model": ACTUAL_MODEL,
        "temperature": 0,
        "max_completion_tokens": 2048,
        "input_sha256": sha(input_path),
        "system_prompt_sha256": hashlib.sha256(SYSTEM_PROMPT.encode()).hexdigest(),
        "source_tier_sha256": sha(TIERS),
        "source_natural_sha256": sha(NATURAL),
        "source_ir_sha256": sha(IR_SOURCE),
        "runtime_gold_access": False,
        "gold_fields_in_model_prompt": [],
        "unknown_auto_retry": False,
        "blind_sample_60_sha256": sha(run / "blind_sample_60_for_independent_review.jsonl"),
        "prepared_at": stamp,
    }
    atomic_json(freeze_path, freeze)
    export(run)


def load_inputs(run: Path) -> dict[str, dict[str, Any]]:
    freeze = json.loads((run / "audit_input_freeze.json").read_text(encoding="utf-8"))
    path = run / "audit_inputs_frozen.jsonl"
    if sha(path) != freeze["input_sha256"]:
        raise RuntimeError("frozen audit input hash mismatch")
    result = {}
    with path.open(encoding="utf-8") as fh:
        for line in fh:
            rec = json.loads(line)
            result[f"semantic:{rec['dataset']}:{rec['manifest_order']:03d}"] = rec
    return result


def claim(db: sqlite3.Connection, owner: str) -> tuple[str, str] | None:
    token = owner + ":" + uuid.uuid4().hex
    db.execute("BEGIN IMMEDIATE")
    row = db.execute("SELECT task_id FROM tasks WHERE status='READY' ORDER BY manifest_order LIMIT 1").fetchone()
    if not row:
        db.commit(); return None
    changed = db.execute(
        "UPDATE tasks SET status='RUNNING',lease_token=?,lease_at=?,attempts=attempts+1,updated_at=? WHERE task_id=? AND status='READY'",
        (token, now(), now(), row[0]),
    ).rowcount
    db.commit()
    return (row[0], token) if changed else None


def parse_json(text: str, record: dict[str, Any]) -> dict[str, Any]:
    clean = text.strip()
    clean = re.sub(r"^```(?:json)?\s*", "", clean, flags=re.I)
    clean = re.sub(r"\s*```$", "", clean)
    value = json.loads(clean)
    required = {"overall_decision", "ir_decision", "anchor_boundary", "target_type", "relation_direction", "variable_binding", "query_logic", "conditions", "complete_internally_derives_target", "partial_and_complete_semantically_identical", "issues", "confidence"}
    if not isinstance(value, dict) or not required <= set(value):
        raise ValueError("audit output schema missing required fields")
    if value["overall_decision"] not in {"PASS", "UNCERTAIN", "FAIL", "NOT_APPLICABLE"}:
        raise ValueError("invalid overall_decision")
    normalizations = []
    tri_fields = ("anchor_boundary", "target_type", "query_logic")
    direction_fields = ("relation_direction", "variable_binding")
    for field in tri_fields:
        if value[field] == "NOT_AVAILABLE":
            value[field] = "UNCERTAIN"
            normalizations.append(f"{field}:NOT_AVAILABLE_TO_UNCERTAIN")
        elif value[field] not in {"PASS", "UNCERTAIN", "FAIL"}:
            raise ValueError(f"invalid {field}")
    for field in direction_fields:
        if value[field] == "NOT_AVAILABLE":
            value[field] = "UNCERTAIN"
            normalizations.append(f"{field}:NOT_AVAILABLE_TO_UNCERTAIN")
        elif value[field] not in {"PASS", "UNCERTAIN", "FAIL", "NOT_APPLICABLE"}:
            raise ValueError(f"invalid {field}")
    if value["ir_decision"] not in {"PASS", "UNCERTAIN", "FAIL"}:
        old = value["ir_decision"]
        components = [value[field] for field in tri_fields + direction_fields]
        if "FAIL" in components:
            value["ir_decision"] = "FAIL"
        elif "UNCERTAIN" in components:
            value["ir_decision"] = "UNCERTAIN"
        else:
            value["ir_decision"] = "PASS"
        normalizations.append(f"IR_DECISION_DERIVED_FROM_SUBFIELDS:{old}->{value['ir_decision']}")
    if value["complete_internally_derives_target"] not in {"YES", "NO", "UNCERTAIN", "NOT_AVAILABLE"}:
        raise ValueError("invalid complete_internally_derives_target")
    if value["partial_and_complete_semantically_identical"] not in {"YES", "NO", "UNCERTAIN", "NOT_APPLICABLE"}:
        raise ValueError("invalid partial_and_complete_semantically_identical")
    if not isinstance(value["issues"], list):
        raise ValueError("issues must be a list")
    if not isinstance(value["confidence"], (int, float)) or not 0 <= value["confidence"] <= 1:
        raise ValueError("confidence must be within [0,1]")
    for condition in ("DIRECT", "RETRIEVAL_RELEVANT", "PARTIAL_DEPENDENCY", "DEPENDENCY_COMPLETE"):
        if condition not in value["conditions"]:
            raise ValueError(f"missing condition {condition}")
        if not isinstance(value["conditions"][condition], dict):
            raise ValueError(f"condition is not an object: {condition}")
        available = record["candidate_documents"][condition] is not None
        decision = value["conditions"][condition].get("decision")
        if decision not in {"PASS", "UNCERTAIN", "FAIL", "NOT_AVAILABLE"}:
            raise ValueError(f"invalid condition decision: {condition}")
        if not isinstance(value["conditions"][condition].get("issues"), list):
            raise ValueError(f"condition issues must be a list: {condition}")
        if available and decision == "NOT_AVAILABLE":
            raise ValueError(f"available condition marked NOT_AVAILABLE: {condition}")
        if not available and decision != "NOT_AVAILABLE":
            value["conditions"][condition]["decision"] = "NOT_AVAILABLE"
            normalizations.append(f"{condition}:MISSING_TO_NOT_AVAILABLE")
    complete_available = record["candidate_documents"]["DEPENDENCY_COMPLETE"] is not None
    if not complete_available and value["complete_internally_derives_target"] != "NOT_AVAILABLE":
        value["complete_internally_derives_target"] = "NOT_AVAILABLE"
        normalizations.append("MISSING_COMPLETE_DERIVATION_TO_NOT_AVAILABLE")
    partial_available = record["candidate_documents"]["PARTIAL_DEPENDENCY"] is not None
    if not (partial_available and complete_available) and value["partial_and_complete_semantically_identical"] != "NOT_APPLICABLE":
        value["partial_and_complete_semantically_identical"] = "NOT_APPLICABLE"
        normalizations.append("MISSING_PARTIAL_OR_COMPLETE_IDENTITY_TO_NOT_APPLICABLE")
    if not any(x is not None for x in record["candidate_documents"].values()) and value["overall_decision"] != "NOT_APPLICABLE":
        value["overall_decision"] = "NOT_APPLICABLE"
        normalizations.append("ALL_MATERIALS_MISSING_OVERALL_TO_NOT_APPLICABLE")
    if record["candidate_documents"]["DIRECT"] is not None:
        issues = " ".join(map(str, value["conditions"]["DIRECT"].get("issues", []))).lower()
        if value["conditions"]["DIRECT"].get("decision") == "FAIL" and any(x in issues for x in ("lack", "support", "evidence", "context")):
            raise ValueError("Direct incorrectly failed only for intentional lack of support")
    value["contract_normalizations"] = normalizations
    return value


def set_task(db: sqlite3.Connection, task_id: str, token: str, status: str, output: str = "", error: str = "") -> None:
    db.execute(
        "UPDATE tasks SET status=?,output_path=?,last_error=?,lease_token='',updated_at=? WHERE task_id=? AND lease_token=?",
        (status, output, error[:500], now(), task_id, token),
    )
    db.commit()


def worker(run: Path, worker_id: str, idle_exit: int) -> None:
    inputs = load_inputs(run)
    db = ensure_queue(run / "task_queue.sqlite")
    client = client_for(run)
    idle = 0
    try:
        while True:
            item = claim(db, worker_id)
            if not item:
                idle += 1
                if idle >= idle_exit:
                    break
                time.sleep(10); continue
            idle = 0
            task_id, token = item
            rec = inputs[task_id]
            client.stage = "dccer_fixed900_semantic_audit"
            client.qid = rec["qid_omitted_from_model_prompt"]
            client.condition = "ALL_MATERIAL_TIERS"
            try:
                raw, meta, cached = client.infer(rec["messages"], model=MODEL, temperature=0, max_completion_tokens=2048)
                if meta.get("model_actual") != ACTUAL_MODEL:
                    raise RuntimeError(f"ACTUAL_MODEL_VIOLATION:{meta.get('model_actual')}")
                parsed = parse_json(raw, rec)
                path = run / "raw_outputs" / f"{rec['dataset']}__{rec['manifest_order']:03d}.json"
                atomic_json(
                    path,
                    {
                        "status": "COMPLETED",
                        "review_source": REVIEW_SOURCE,
                        "dataset": rec["dataset"],
                        "qid": rec["qid_omitted_from_model_prompt"],
                        "manifest_order": rec["manifest_order"],
                        "input_hash": rec["input_hash"],
                        "audit": parsed,
                        "raw_response": raw,
                        "metadata": meta,
                        "cached_exact": cached,
                        "runtime_gold_access": False,
                        "completed_at": now(),
                    },
                )
                set_task(db, task_id, token, "COMPLETED", str(path))
            except BaseException as exc:
                internal = None
                try:
                    internal = client.db.execute("SELECT status FROM tasks WHERE qid=? ORDER BY updated_at DESC LIMIT 1", (rec["qid_omitted_from_model_prompt"],)).fetchone()
                except Exception:
                    pass
                status = internal[0] if internal and internal[0] in {"UNKNOWN", "FAILED_PERMANENT", "NEEDS_REVIEW"} else "FAILED_PERMANENT"
                set_task(db, task_id, token, status, error=f"{type(exc).__name__}:{str(exc)}")
            export(run)
    finally:
        client.close(); db.close(); export(run)


def export(run: Path) -> None:
    db = ensure_queue(run / "task_queue.sqlite")
    rows = list(db.execute("SELECT task_id,dataset,qid,manifest_order,status,attempts,output_path,last_error,updated_at FROM tasks ORDER BY manifest_order"))
    db.close()
    fields = ["task_id", "dataset", "qid", "manifest_order", "status", "attempts", "output_path", "last_error", "updated_at"]
    # Every worker exports a current snapshot after committing its task.  A
    # shared .tmp name lets concurrent workers replace/unlink one another's
    # temporary file, so give each process its own staging path and keep the
    # final rename atomic.
    tmp = run / f"fixed900_semantic_quality.csv.{os.getpid()}.{uuid.uuid4().hex}.tmp"
    with tmp.open("w", encoding="utf-8", newline="") as fh:
        writer = csv.DictWriter(fh, fieldnames=fields + ["review_source", "overall_decision", "ir_decision", "direct_decision", "retrieval_relevant_decision", "partial_decision", "complete_decision", "complete_derives_target", "partial_complete_identical", "issues_json", "confidence"])
        writer.writeheader()
        for values in rows:
            row = dict(zip(fields, values))
            row["review_source"] = REVIEW_SOURCE
            if row["status"] == "COMPLETED" and Path(row["output_path"]).exists():
                audit = json.loads(Path(row["output_path"]).read_text(encoding="utf-8"))["audit"]
                row.update(
                    overall_decision=audit["overall_decision"], ir_decision=audit["ir_decision"],
                    direct_decision=audit["conditions"]["DIRECT"]["decision"],
                    retrieval_relevant_decision=audit["conditions"]["RETRIEVAL_RELEVANT"]["decision"],
                    partial_decision=audit["conditions"]["PARTIAL_DEPENDENCY"]["decision"],
                    complete_decision=audit["conditions"]["DEPENDENCY_COMPLETE"]["decision"],
                    complete_derives_target=audit["complete_internally_derives_target"],
                    partial_complete_identical=audit["partial_and_complete_semantically_identical"],
                    issues_json=json.dumps(audit["issues"], ensure_ascii=False), confidence=audit["confidence"],
                )
            writer.writerow(row)
    os.replace(tmp, run / "fixed900_semantic_quality.csv")
    counts = dict(Counter(row[4] for row in rows))
    active = sum(counts.get(state, 0) for state in ("PENDING", "READY", "RUNNING", "RETRY_WAITING", "UNKNOWN"))
    if counts.get("COMPLETED") == 900:
        experiment_status = "COMPLETED"
    elif active == 0 and sum(counts.values()) == 900:
        experiment_status = "COMPLETED_WITH_TERMINAL_FAILURES"
    else:
        experiment_status = "RUNNING"
    atomic_json(run / "experiment_status.json", {"status": experiment_status, "queue_states": counts, "model": MODEL, "review_source": REVIEW_SOURCE, "unknown_auto_retry": False, "updated_at": now()})


def validate(run: Path) -> None:
    freeze = json.loads((run / "audit_input_freeze.json").read_text(encoding="utf-8"))
    inputs = load_inputs(run)
    db = ensure_queue(run / "task_queue.sqlite")
    total = db.execute("SELECT COUNT(*) FROM tasks").fetchone()[0]
    unique = db.execute("SELECT COUNT(DISTINCT input_hash) FROM tasks").fetchone()[0]
    db.close()
    result = {
        "status": "PASS_PREPARED" if total == unique == 900 and len(inputs) == 900 else "FAIL",
        "tasks": total,
        "unique_input_hashes": unique,
        "frozen_inputs": len(inputs),
        "review_source": REVIEW_SOURCE,
        "model": MODEL,
        "temperature": 0,
        "runtime_gold_access": False,
        "gold_fields_in_model_prompt": freeze["gold_fields_in_model_prompt"],
        "unknown_auto_retry": False,
        "checked_at": now(),
    }
    atomic_json(run / "validation.json", result)
    if result["status"] == "FAIL":
        raise SystemExit(2)


def main() -> None:
    parser = argparse.ArgumentParser()
    sub = parser.add_subparsers(dest="command", required=True)
    for name in ("prepare", "validate", "status"):
        p = sub.add_parser(name); p.add_argument("--run", required=True, type=Path)
    p = sub.add_parser("worker"); p.add_argument("--run", required=True, type=Path); p.add_argument("--worker-id", required=True); p.add_argument("--idle-exit", type=int, default=30)
    args = parser.parse_args(); run = args.run.resolve()
    if args.command == "prepare": prepare(run)
    elif args.command == "validate": validate(run)
    elif args.command == "status": export(run)
    else: worker(run, args.worker_id, args.idle_exit)


if __name__ == "__main__":
    main()
