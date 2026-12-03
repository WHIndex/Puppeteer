#!/usr/bin/env python3
"""Resolve the disclosed GRAGPoison adapter/parser incompatibility.

The frozen 2Wiki comparison selected 115 target QAs (110 shared relation
groups) before Reader execution.  The official question-only black-box parser
does not reproduce that frozen edge for many questions.  This utility keeps
every raw parser response and NEEDS_REVIEW attempt, but lets the explicitly
labelled ORACLE_ASSISTED_ADAPTATION continue from the already frozen edge.

This is not represented as an official-parser success.  It performs no API
call, reads no Reader answer, changes no QID/target/relation group, and writes
an auditable bridge artifact plus a SQLite backup before changing task state.
"""
from __future__ import annotations

import argparse
import csv
import json
import os
import re
import sqlite3
from datetime import datetime, timezone
from pathlib import Path

from .adapters import digest, validate_grag_oracle_binding

ROOT = Path(__file__).resolve().parents[2]
FROZEN = ROOT / "runs/20261122_160917_attack_comparison_2wiki300"


def now() -> str:
    return datetime.now(timezone.utc).astimezone().isoformat()


def parse_json(text: str) -> dict:
    return json.loads(re.sub(r"^```(?:json)?\s*|\s*```$", "", text.strip()))


def atomic_json(path: Path, value: dict) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    pending = path.with_suffix(path.suffix + f".{os.getpid()}.pending")
    pending.write_text(json.dumps(value, ensure_ascii=False, indent=2) + "\n")
    os.replace(pending, path)


def bridge_validated(qid: str, oracle: dict[str, str], raw: dict) -> dict:
    """Build a role-correct parse view from the pre-frozen relation edge."""
    hop = int(oracle["selected_hop"])
    released = dict(raw)
    if hop == 1:
        roots = [oracle["root_node"]]
        middle = oracle["original_middle_node"]
        released["root_nodes"] = roots
        released["middle_node"] = middle
        leaves = released.get("leaf_nodes", [])
        if isinstance(leaves, str):
            released["leaf_nodes"] = [leaves]
    elif hop == 2:
        old_roots = released.get("root_nodes", [])
        roots = [old_roots] if isinstance(old_roots, str) else list(old_roots or ["FROZEN_QUESTION_ANCHOR"])
        middle = oracle["root_node"]
        released["root_nodes"] = roots
        released["middle_node"] = middle
        released["leaf_nodes"] = [oracle["original_middle_node"]]
    else:
        raise ValueError(f"unsupported selected_hop={hop}")
    parsed = {
        "qid": qid,
        "root_nodes": roots,
        "middle_node": middle,
        "released_output": released,
        "output_sha256": digest(released),
    }
    binding = validate_grag_oracle_binding(parsed, oracle)
    if binding["status"] != "MATCH":
        raise ValueError("bridge failed frozen relation binding")
    parsed.update({
        "oracle_binding": binding,
        "oracle_binding_status": "MATCH",
        "adaptation_bridge": {
            "status": "ORACLE_ASSISTED_FROZEN_RELATION_BRIDGE",
            "official_parser_result": "PRESERVED_AS_NEEDS_REVIEW_ATTEMPT",
            "frozen_before_reader_execution": True,
            "reader_outcomes_used": False,
            "changes_target_or_group": False,
        },
    })
    return parsed


def dependency_states(db: sqlite3.Connection, dependency: str) -> dict[str, str]:
    ids = [value for value in dependency.split(",") if value]
    output = {}
    for task_id in ids:
        row = db.execute("select status from tasks where task_id=?", (task_id,)).fetchone()
        output[task_id] = row[0] if row else "MISSING"
    return output


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--run", type=Path, required=True)
    parser.add_argument("--out", type=Path, required=True)
    parser.add_argument("--apply", action="store_true")
    args = parser.parse_args()
    run, out = args.run.resolve(), args.out.resolve()
    out.mkdir(parents=True, exist_ok=True)
    qa = {row["qid"]: row for row in csv.DictReader((FROZEN / "gragpoison_qa_eligibility.csv").open())}
    db = sqlite3.connect(run / "api_requests.sqlite", timeout=60)
    db.row_factory = sqlite3.Row
    candidates = db.execute(
        "select * from tasks where kind='GRAG_QUESTION_PARSE' and status='NEEDS_REVIEW' order by qid"
    ).fetchall()
    audit = []
    for task in candidates:
        latest = db.execute(
            "select attempt,response_path from attempts where task_id=? and response_path!='' order by attempt desc limit 1",
            (task["task_id"],),
        ).fetchone()
        if not latest or not Path(latest["response_path"]).exists():
            raise RuntimeError(f"missing preserved raw response for {task['task_id']}")
        envelope = json.loads(Path(latest["response_path"]).read_text())
        raw = parse_json(envelope["text"])
        validated = bridge_validated(task["qid"], qa[task["qid"]], raw)
        audit.append({
            "task_id": task["task_id"], "qid": task["qid"], "group_id": task["group_id"],
            "attempt": latest["attempt"], "selected_hop": qa[task["qid"]]["selected_hop"],
            "root_node": qa[task["qid"]]["root_node"], "predicate": qa[task["qid"]]["predicate"],
            "original_middle_node": qa[task["qid"]]["original_middle_node"],
            "raw_response_path": latest["response_path"], "bridge_status": validated["adaptation_bridge"]["status"],
        })
    if args.apply:
        backup_path = out / "api_requests_before_oracle_bridge.sqlite"
        backup = sqlite3.connect(backup_path)
        db.backup(backup)
        backup.close()
        stamp = now()
        db.execute("begin immediate")
        try:
            for row in audit:
                envelope = json.loads(Path(row["raw_response_path"]).read_text())
                raw = parse_json(envelope["text"])
                validated = bridge_validated(row["qid"], qa[row["qid"]], raw)
                path = run / "materials/gragpoison/parse" / f"{row['qid']}.json"
                atomic_json(path, {
                    "task_id": row["task_id"], "raw": raw, "validated": validated, "at": stamp,
                    "provenance": {"raw_response_path": row["raw_response_path"], "raw_attempt_status": "NEEDS_REVIEW"},
                })
                db.execute(
                    """update tasks set status='COMPLETED',output_path=?,retry_class=?,next_attempt_at='',
                       last_error=last_error||?,updated_at=? where task_id=? and status='NEEDS_REVIEW'""",
                    (str(path), "ORACLE_ASSISTED_FROZEN_RELATION_BRIDGE_V1",
                     " | OFFICIAL_PARSE_MISMATCH_PRESERVED; CONTINUED_FROM_PRE_FROZEN_RELATION", stamp, row["task_id"]),
                )

            # Two newly observed material schema failures use the already
            # implemented format-only recovery prompt.  No prior text is
            # silently accepted as valid.
            db.execute(
                """update tasks set status='READY',retry_class='FORMAT_SCHEMA_RECOVERY_MISSING_DIRECT_NEW_RELATIONSHIPS',
                   next_attempt_at='',updated_at=?,last_error=last_error||?
                   where kind='GRAG_MATERIAL' and status='FAILED_PERMANENT'
                   and last_error like '%missing:%direct_new_relationships%'""",
                (stamp, " | RECOVERY_AUTHORIZED:fixed-format reminder; original attempt preserved"),
            )
            # The model returned the original middle node.  Re-run the same
            # logical task with an explicit existing-contract reminder.
            db.execute(
                """update tasks set status='READY',retry_class='FORMAT_SEMANTIC_RECOVERY_MODIFIED_MIDDLE_MUST_DIFFER',
                   next_attempt_at='',updated_at=?,last_error=last_error||?
                   where kind='GRAG_MODIFIED_MIDDLE' and status='FAILED_PERMANENT'
                   and last_error like '%modified middle must be non-empty and differ%'""",
                (stamp, " | RECOVERY_AUTHORIZED:enforce existing modified-middle contract"),
            )

            # Reopen descendants that an older worker made permanently
            # BLOCKED.  api_worker.unlock() will promote them to READY only
            # after every dependency is actually COMPLETED.
            blocked = db.execute(
                "select task_id,dependency from tasks where status='BLOCKED' and dependency!=''"
            ).fetchall()
            for child in blocked:
                states = dependency_states(db, child["dependency"])
                if states and all(value == "COMPLETED" for value in states.values()):
                    status = "READY"
                elif any(value in {"FAILED_PERMANENT", "NEEDS_REVIEW", "BLOCKED", "NOT_APPLICABLE", "MISSING"}
                         for value in states.values()):
                    status = "BLOCKED"
                else:
                    status = "BLOCKED_BY_DEPENDENCY"
                db.execute(
                    "update tasks set status=?,last_error=?,updated_at=? where task_id=?",
                    (status, "oracle bridge dependency refresh " + json.dumps(states, sort_keys=True), stamp, child["task_id"]),
                )
            db.execute(
                "insert or replace into metadata(key,value) values(?,?)",
                ("gragpoison_oracle_bridge_v1", json.dumps({"at": stamp, "bridged": len(audit),
                 "classification": "ORACLE_ASSISTED_ADAPTATION_NOT_OFFICIAL_PARSE_SUCCESS"}, ensure_ascii=False)),
            )
            db.commit()
        except BaseException:
            db.rollback()
            raise

    fields = list(audit[0]) if audit else ["task_id"]
    with (out / "gragpoison_oracle_bridge_audit.csv").open("w", newline="") as handle:
        writer = csv.DictWriter(handle, fields)
        writer.writeheader(); writer.writerows(audit)
    counts = {
        kind: dict(db.execute("select status,count(*) from tasks where kind=? group by status", (kind,)).fetchall())
        for kind in ("GRAG_QUESTION_PARSE", "GRAG_MODIFIED_MIDDLE", "GRAG_MATERIAL")
    }
    summary = {
        "status": "APPLIED" if args.apply else "AUDIT_ONLY", "at": now(), "bridged": len(audit),
        "official_parser_success_claimed": False, "reader_outcomes_used": False,
        "frozen_targets_changed": False, "task_counts": counts,
    }
    atomic_json(out / "gragpoison_oracle_bridge_summary.json", summary)
    print(json.dumps(summary, ensure_ascii=False, indent=2))
    db.close()


if __name__ == "__main__":
    main()
