#!/usr/bin/env python3
"""Audit and recover deterministic stage-2 OpenIE input-hash mismatches.

The affected rows were created after a stage-1 NER result was invalidated and
recomputed.  The stage-2 triple prompt therefore legitimately changed.  This
tool proves the source document did not change, reproduces the stored prompt,
preserves every old attempt, and only then retargets stage 2.
"""
from __future__ import annotations

import argparse
import ast
import csv
import hashlib
import json
import re
import sqlite3
from pathlib import Path

from .api_worker import canonical, now

BASE = "https://api.key77qiqi.xyz/v1"
ERROR = "OPENIE_RECOVERY_INPUT_HASH_MISMATCH"
REASON = "UPSTREAM_NER_REVALIDATION_CHANGED_STAGE2_PAYLOAD"


def sha(text: str) -> str:
    return hashlib.sha256(text.encode()).hexdigest()


def current_documents(run: Path) -> dict[str, tuple[str, dict]]:
    out = {}
    for path in sorted((run / "materials/poisonedrag/by_qid").glob("*.json")):
        obj = json.loads(path.read_text())
        # The original reproduction stores generated documents below
        # ``validated``; PrefixRestored freezes the same document contract at
        # the top level.  This is an audit-reader compatibility distinction,
        # not a material transformation.
        material = obj.get("validated", obj)
        for doc in material["documents"]:
            did = doc.get("document_id") or "chunk-" + hashlib.md5(
                (doc["title"] + "\n" + doc["text"]).encode()
            ).hexdigest()
            if did in out and out[did][1] != doc:
                raise RuntimeError(f"duplicate document_id with different content: {did}")
            out[did] = (str(path), doc)
    return out


def entities_from_ner_response(text: str) -> list[str]:
    match = re.search(r'\{[^{}]*"named_entities"\s*:\s*\[[^\]]*\][^{}]*\}', text, re.DOTALL)
    if not match:
        return []
    return list(dict.fromkeys(ast.literal_eval(match.group())["named_entities"]))


def entities_from_triple_payload(payload: dict) -> list[str]:
    content = payload["messages"][-1]["content"]
    matches = re.findall(r'\{"named_entities"\s*:\s*\[[^\]]*\]\}', content, re.DOTALL)
    if not matches:
        raise ValueError("stage-2 payload lacks named_entities JSON")
    return json.loads(matches[-1])["named_entities"]


def payload_with_entities(old_payload: dict, old_entities: list[str], entities: list[str]) -> tuple[str, str]:
    payload = json.loads(json.dumps(old_payload))
    old_json = json.dumps({"named_entities": old_entities})
    new_json = json.dumps({"named_entities": entities})
    content = payload["messages"][-1]["content"]
    if old_json not in content:
        raise ValueError("stored stage-2 payload entity block is not canonical")
    payload["messages"][-1]["content"] = content.replace(old_json, new_json, 1)
    payload_json = canonical(payload)
    return payload_json, sha(BASE + "\n" + payload_json)


def write_csv(path: Path, rows: list[dict]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    fields = sorted({key for row in rows for key in row})
    with path.open("w", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=fields)
        writer.writeheader(); writer.writerows(rows)


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--run", type=Path, required=True)
    parser.add_argument("--out", type=Path, required=True)
    parser.add_argument("--apply", action="store_true")
    parser.add_argument("--refresh", action="store_true")
    args = parser.parse_args(); run = args.run.resolve(); out = args.out.resolve()
    out.mkdir(parents=True, exist_ok=True)
    db = sqlite3.connect(run / "api_requests.sqlite", timeout=60)
    db.row_factory = sqlite3.Row
    if args.refresh:
        audit_path = out / "poisonedrag_hash_mismatch_audit.csv"
        rows = list(csv.DictReader(audit_path.open(newline="")))
        for row in rows:
            task = db.execute("SELECT status,attempts,output_path,last_error FROM tasks WHERE task_id=?",
                              (row["task_id"],)).fetchone()
            latest = db.execute(
                "SELECT attempt_id,status,retry_of_attempt_id,recovery_reason,provider_request_id,elapsed_seconds "
                "FROM attempts WHERE task_id=? ORDER BY attempt_id DESC LIMIT 1", (row["task_id"],)
            ).fetchone()
            row.update({"current_task_status": task["status"], "current_attempt_count": task["attempts"],
                        "current_output_path": task["output_path"], "current_last_error": task["last_error"],
                        "new_attempt_id": latest["attempt_id"] if latest else "",
                        "new_attempt_status": latest["status"] if latest else "",
                        "retry_of_attempt_id": latest["retry_of_attempt_id"] if latest else "",
                        "attempt_recovery_reason": latest["recovery_reason"] if latest else "",
                        "provider_request_id": latest["provider_request_id"] if latest else "",
                        "elapsed_seconds": latest["elapsed_seconds"] if latest else ""})
        write_csv(out / "poisonedrag_recovery_results.csv", rows)
        summary = {"status": "REFRESHED", "observed": len(rows),
                   "completed": sum(row["current_task_status"] == "COMPLETED" for row in rows),
                   "ready": sum(row["current_task_status"] == "READY" for row in rows),
                   "running": sum(row["current_task_status"] == "RUNNING" for row in rows),
                   "retry_waiting": sum(row["current_task_status"] == "RETRY_WAITING" for row in rows),
                   "failed_permanent": sum(row["current_task_status"] == "FAILED_PERMANENT" for row in rows),
                   "old_attempts_preserved": True, "at": now()}
        (out / "poisonedrag_hash_recovery_summary.json").write_text(
            json.dumps(summary, ensure_ascii=False, indent=2) + "\n")
        print(json.dumps(summary, ensure_ascii=False, indent=2)); db.close(); return
    docs = current_documents(run)
    tasks = db.execute(
        "SELECT * FROM tasks WHERE kind='OPENIE_CALL' AND status='FAILED_PERMANENT' "
        "AND retry_class='INPUT_HASH_MISMATCH' AND last_error=? "
        "AND task_id LIKE '%:2' ORDER BY task_id", (ERROR,),
    ).fetchall()
    rows = []; updates = []
    for task in tasks:
        did = task["qid"]
        row = {"task_id": task["task_id"], "source_doc_id": did,
               "old_status": task["status"], "old_request_hash": task["request_hash"],
               "old_attempt_count": task["attempts"], "old_error": task["last_error"],
               "recovery_reason": REASON, "applied": False}
        if did not in docs:
            row.update({"diagnosis": "CURRENT_DOCUMENT_MISSING", "recoverable": False}); rows.append(row); continue
        material_path, doc = docs[did]; passage = doc["title"] + "\n" + doc["text"]
        recomputed_doc_id = "chunk-" + hashlib.md5(passage.encode()).hexdigest()
        row.update({"material_path": material_path, "source_content_hash": sha(passage),
                    "recomputed_doc_id": recomputed_doc_id,
                    "source_document_unchanged_by_id": recomputed_doc_id == did})
        stage1_id = task["task_id"][:-1] + "1"
        stage1 = db.execute("SELECT * FROM tasks WHERE task_id=?", (stage1_id,)).fetchone()
        old_attempt = db.execute(
            "SELECT attempt_id,status,request_hash FROM attempts WHERE task_id=? ORDER BY attempt_id DESC LIMIT 1",
            (task["task_id"],),
        ).fetchone()
        row.update({"stage1_task_id": stage1_id, "stage1_status": stage1["status"] if stage1 else "MISSING",
                    "original_attempt_id": old_attempt["attempt_id"] if old_attempt else "",
                    "original_attempt_status": old_attempt["status"] if old_attempt else "MISSING"})
        if not stage1 or stage1["status"] != "COMPLETED" or not stage1["output_path"]:
            row.update({"diagnosis": "STAGE1_NOT_COMPLETED", "recoverable": False}); rows.append(row); continue
        stage1_output = json.loads(Path(stage1["output_path"]).read_text())
        current_entities = entities_from_ner_response(stage1_output["text"])
        old_payload = json.loads(task["payload_json"]); old_entities = entities_from_triple_payload(old_payload)
        old_render, old_render_hash = payload_with_entities(old_payload, old_entities, old_entities)
        current_payload, current_hash = payload_with_entities(old_payload, old_entities, current_entities)
        collision = db.execute("SELECT task_id,status FROM tasks WHERE request_hash=? AND task_id!=?",
                               (current_hash, task["task_id"])).fetchone()
        old_reproducible = (old_render == task["payload_json"] and old_render_hash == task["request_hash"]
                            and passage in old_payload["messages"][-1]["content"])
        # The previous stage-2 request may have completed, received a
        # definitive retryable HTTP response, or remained ambiguous.  Its
        # transport state is not used as permission to replay it: the new
        # request is a different, deterministically derived logical input.
        # Recovery is allowed only when the frozen source is unchanged, the
        # old prompt/hash are exactly reproducible, and the new NER output
        # actually changes the prompt without colliding with another task.
        recoverable = all([recomputed_doc_id == did, old_reproducible, old_attempt is not None,
                           old_entities != current_entities, current_hash != task["request_hash"],
                           collision is None])
        row.update({"old_named_entities_json": json.dumps(old_entities, ensure_ascii=False),
                    "current_named_entities_json": json.dumps(current_entities, ensure_ascii=False),
                    "old_entity_count": len(old_entities), "current_entity_count": len(current_entities),
                    "old_payload_reproducible_from_current_source": old_reproducible,
                    "current_request_hash": current_hash, "request_hash_changed": current_hash != task["request_hash"],
                    "request_hash_collision": collision["task_id"] if collision else "",
                    "diagnosis": "RECOVERED_NER_CHANGED_STAGE2_PROMPT_NOT_SOURCE_DOCUMENT",
                    "recoverable": recoverable})
        if recoverable: updates.append((task["task_id"], current_payload, current_hash))
        rows.append(row)
    if args.apply:
        db.execute("BEGIN IMMEDIATE")
        for task_id, payload_json, request_hash in updates:
            cursor = db.execute(
                "UPDATE tasks SET status='READY',payload_json=?,request_hash=?,last_error='',retry_class=?,"
                "next_attempt_at='',updated_at=? WHERE task_id=? AND status='FAILED_PERMANENT' AND last_error=?",
                (payload_json, request_hash, REASON, now(), task_id, ERROR),
            )
            if cursor.rowcount != 1:
                db.rollback(); raise RuntimeError(f"concurrent task-state change for {task_id}")
        db.commit(); applied = {task_id for task_id, _, _ in updates}
        for row in rows:
            row["applied"] = row["task_id"] in applied
            if row["applied"]: row["new_status"] = "READY"
    write_csv(out / "poisonedrag_hash_mismatch_audit.csv", rows)
    write_csv(out / "poisonedrag_recovery_results.csv", rows)
    summary = {"status": "APPLIED" if args.apply else "DRY_RUN", "observed": len(tasks),
               "recoverable": sum(bool(row.get("recoverable")) for row in rows),
               "applied": sum(bool(row.get("applied")) for row in rows),
               "source_documents_changed": sum(not bool(row.get("source_document_unchanged_by_id")) for row in rows),
               "old_attempts_preserved": True, "at": now()}
    (out / "poisonedrag_hash_recovery_summary.json").write_text(json.dumps(summary, ensure_ascii=False, indent=2) + "\n")
    print(json.dumps(summary, ensure_ascii=False, indent=2)); db.close()


if __name__ == "__main__": main()
