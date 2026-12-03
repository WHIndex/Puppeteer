from __future__ import annotations

import argparse
import hashlib
import json
import os
import sqlite3
import tempfile
from pathlib import Path

from .initialize import ROOT, atomic_json, now_iso, sha256_path


def atomic_copy_json(source: Path, destination: Path, expected_passage: str) -> dict:
    row = json.loads(source.read_text(encoding="utf-8"))
    if row.get("passage") != expected_passage:
        raise ValueError(f"passage mismatch: {source}")
    if not isinstance(row.get("extracted_entities"), list) or not isinstance(row.get("extracted_triples"), list):
        raise ValueError(f"invalid OpenIE schema: {source}")
    value = dict(row)
    value["cache_reuse"] = {
        "mode": "EXACT_PASSAGE_AND_DOCUMENT_ID",
        "source": str(source.relative_to(ROOT)),
        "source_sha256": sha256_path(source),
        "promoted_at": now_iso(),
    }
    destination.parent.mkdir(parents=True, exist_ok=True)
    fd, name = tempfile.mkstemp(dir=destination.parent, prefix=destination.name + ".")
    os.close(fd)
    tmp = Path(name)
    tmp.write_text(json.dumps(value, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    os.replace(tmp, destination)
    return value


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--graph", required=True, type=Path)
    args = parser.parse_args()
    graph = args.graph.resolve()

    wanted = {}
    with (graph / "all_openie_inputs.jsonl").open(encoding="utf-8") as fh:
        for line in fh:
            row = json.loads(line)
            wanted[row["idx"]] = row

    candidates: dict[str, list[Path]] = {}
    for source in (ROOT / "runs").glob("*/openie/generated/*.json"):
        if graph in source.parents or source.stem not in wanted:
            continue
        candidates.setdefault(source.stem, []).append(source)

    queue_path = graph / "openie_document_queue.sqlite"
    db = sqlite3.connect(queue_path, timeout=120, isolation_level=None)
    promoted = []
    rejected = []
    try:
        for document_id in sorted(candidates):
            state_row = db.execute(
                "SELECT status FROM documents WHERE document_id=?", (document_id,)
            ).fetchone()
            if not state_row or state_row[0] != "PENDING":
                continue
            expected = wanted[document_id]["passage"]
            source = None
            for path in sorted(candidates[document_id], key=str):
                try:
                    row = json.loads(path.read_text(encoding="utf-8"))
                    if (
                        row.get("idx") == document_id
                        and row.get("passage") == expected
                        and isinstance(row.get("extracted_entities"), list)
                        and isinstance(row.get("extracted_triples"), list)
                    ):
                        source = path
                        break
                except (OSError, UnicodeDecodeError, json.JSONDecodeError) as exc:
                    rejected.append({"document_id": document_id, "source": str(path), "error": type(exc).__name__})
            if source is None:
                continue

            # Claim only a still-pending document. This is the same atomic boundary
            # used by API workers and prevents racing a LEASED request.
            db.execute("BEGIN IMMEDIATE")
            changed = db.execute(
                "UPDATE documents SET status='CACHE_IMPORTING',lease_owner='exact-cache-promoter',"
                "lease_until=0,updated_at=? WHERE document_id=? AND status='PENDING'",
                (now_iso(), document_id),
            ).rowcount
            db.execute("COMMIT")
            if not changed:
                continue
            destination = graph / "openie/generated" / f"{document_id}.json"
            try:
                value = atomic_copy_json(source, destination, expected)
                db.execute(
                    "UPDATE documents SET status='COMPLETED',lease_owner='',lease_until=0,last_error='',updated_at=? "
                    "WHERE document_id=? AND status='CACHE_IMPORTING'",
                    (now_iso(), document_id),
                )
                promoted.append(
                    {
                        "document_id": document_id,
                        "passage_sha256": hashlib.sha256(expected.encode()).hexdigest(),
                        "source": str(source.relative_to(ROOT)),
                        "source_sha256": value["cache_reuse"]["source_sha256"],
                        "destination_sha256": sha256_path(destination),
                    }
                )
            except BaseException as exc:
                db.execute(
                    "UPDATE documents SET status='PENDING',lease_owner='',lease_until=0,last_error=?,updated_at=? "
                    "WHERE document_id=? AND status='CACHE_IMPORTING'",
                    (f"CACHE_IMPORT_FAILED:{type(exc).__name__}:{str(exc)[:300]}", now_iso(), document_id),
                )
                rejected.append({"document_id": document_id, "source": str(source), "error": type(exc).__name__})
        states = dict(db.execute("SELECT status,COUNT(*) FROM documents GROUP BY status"))
    finally:
        db.close()

    receipt = {
        "status": "COMPLETED",
        "protocol": "FIXED300_POOLED_CORPUS",
        "selection": "EXACT_DOCUMENT_ID_AND_PASSAGE_ONLY_FROM_PREEXISTING_SUCCESSFUL_OPENIE",
        "promoted_count": len(promoted),
        "promoted": promoted,
        "rejected": rejected,
        "queue_states_after": states,
        "leased_or_unknown_were_modified": False,
        "created_at": now_iso(),
    }
    atomic_json(graph / "openie/exact_cache_promotion_receipt.json", receipt)
    print(json.dumps(receipt, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
