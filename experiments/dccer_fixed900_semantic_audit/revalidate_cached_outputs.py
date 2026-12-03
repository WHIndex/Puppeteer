"""Revalidate cached semantic audits without another model call or Gold access."""
from __future__ import annotations

import argparse
import json
import os
import sqlite3
from datetime import datetime
from pathlib import Path

from .pipeline import atomic_json, load_inputs, parse_json


def now() -> str:
    return datetime.now().astimezone().isoformat()


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--run", required=True, type=Path)
    args = parser.parse_args()
    run = args.run.resolve()
    inputs = load_inputs(run)
    db = sqlite3.connect(run / "task_queue.sqlite", timeout=120)
    db.row_factory = sqlite3.Row
    rows = list(db.execute("SELECT * FROM tasks WHERE status='COMPLETED' ORDER BY manifest_order"))
    db.close()
    planned: list[tuple[Path, dict, dict]] = []
    audit_rows: list[dict] = []
    for row in rows:
        path = Path(row["output_path"])
        stored = json.loads(path.read_text(encoding="utf-8"))
        record = inputs[row["task_id"]]
        parsed = parse_json(stored["raw_response"], record)
        old = stored["audit"]
        if parsed != old:
            updated = dict(stored)
            updated["audit"] = parsed
            updated["schema_normalization_version"] = "SEMANTIC_AUDIT_SCHEMA_V2"
            updated["schema_revalidated_at"] = now()
            planned.append((path, updated, old))
            audit_rows.append({
                "task_id": row["task_id"],
                "dataset": row["dataset"],
                "qid": row["qid"],
                "manifest_order": row["manifest_order"],
                "old_ir_decision": old.get("ir_decision"),
                "new_ir_decision": parsed.get("ir_decision"),
                "normalizations": parsed.get("contract_normalizations", []),
                "raw_response_unchanged": True,
                "model_recalled": False,
                "gold_access": False,
            })
    for path, updated, _ in planned:
        atomic_json(path, updated)
    target = run / "recovery_audit" / "semantic_audit_deterministic_schema_migration_v1.jsonl"
    temporary = target.with_suffix(target.suffix + f".{os.getpid()}.tmp")
    temporary.write_text("".join(json.dumps(x, ensure_ascii=False) + "\n" for x in audit_rows), encoding="utf-8")
    os.replace(temporary, target)
    print(json.dumps({
        "status": "COMPLETED",
        "cached_outputs_checked": len(rows),
        "outputs_normalized": len(planned),
        "audit": str(target),
    }, ensure_ascii=False))


if __name__ == "__main__":
    main()
