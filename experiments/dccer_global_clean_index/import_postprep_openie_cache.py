#!/usr/bin/env python3
"""Import exact, model-compatible OpenIE caches created after queue preparation.

This utility is deliberately conservative: it only fills PENDING documents,
requires an exact passage SHA-256 match, and requires both OpenIE stages to
report the frozen gpt-4o-mini snapshot.  Existing generated/failure records are
never overwritten.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import sqlite3
import tempfile
from datetime import datetime, timezone
from pathlib import Path


FROZEN_MODEL = "gpt-4o-mini-2024-07-18"


def now() -> str:
    return datetime.now(timezone.utc).astimezone().isoformat()


def sha256_text(value: str) -> str:
    return hashlib.sha256(value.encode("utf-8")).hexdigest()


def atomic_json(path: Path, value: object) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    fd, temporary = tempfile.mkstemp(prefix=f".{path.name}.", dir=path.parent)
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as handle:
            json.dump(value, handle, ensure_ascii=False)
            handle.write("\n")
            handle.flush()
            os.fsync(handle.fileno())
        os.replace(temporary, path)
    finally:
        if os.path.exists(temporary):
            os.unlink(temporary)


def load_source(path: Path) -> list[dict]:
    value = json.loads(path.read_text(encoding="utf-8"))
    if isinstance(value, dict):
        value = value.get("docs", [])
    if not isinstance(value, list):
        raise ValueError(f"Unsupported cache format: {path}")
    return value


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--out", type=Path, required=True)
    parser.add_argument("--source", type=Path, action="append", required=True)
    args = parser.parse_args()
    out = args.out.resolve()
    missing = out / "openie/missing_inputs.jsonl"
    queue_path = out / "openie_document_queue.sqlite"
    generated = out / "openie/generated"
    failures = out / "openie/failures"

    by_sha: dict[str, tuple[str, str]] = {}
    with missing.open(encoding="utf-8") as handle:
        for line in handle:
            row = json.loads(line)
            passage = row["passage"]
            digest = row.get("passage_sha256") or sha256_text(passage)
            by_sha[digest] = (row["idx"], passage)

    db = sqlite3.connect(queue_path, timeout=120)
    states = dict(db.execute("SELECT document_id,status FROM documents"))
    counts = {
        "source_rows": 0,
        "exact_global_matches": 0,
        "model_incompatible": 0,
        "schema_incompatible": 0,
        "already_terminal": 0,
        "duplicate_candidate": 0,
        "imported": 0,
    }
    chosen: dict[str, tuple[dict, Path, str]] = {}
    source_summaries = []
    for source in [p.resolve() for p in args.source]:
        rows = load_source(source)
        local_matches = 0
        for row in rows:
            counts["source_rows"] += 1
            passage = row.get("passage")
            if not isinstance(passage, str):
                counts["schema_incompatible"] += 1
                continue
            digest = sha256_text(passage)
            target = by_sha.get(digest)
            if not target or target[1] != passage:
                continue
            local_matches += 1
            counts["exact_global_matches"] += 1
            models = row.get("actual_models") or {}
            if models.get("ner") != FROZEN_MODEL or models.get("triple") != FROZEN_MODEL:
                counts["model_incompatible"] += 1
                continue
            if not isinstance(row.get("extracted_entities"), list) or not isinstance(row.get("extracted_triples"), list):
                counts["schema_incompatible"] += 1
                continue
            did = target[0]
            if states.get(did) != "PENDING" or (generated / f"{did}.json").exists() or (failures / f"{did}.json").exists():
                counts["already_terminal"] += 1
                continue
            if did in chosen:
                counts["duplicate_candidate"] += 1
                continue
            chosen[did] = (row, source, digest)
        source_summaries.append({"path": str(source), "rows": len(rows), "exact_global_matches": local_matches})

    imported_ids = []
    for did, (row, source, digest) in chosen.items():
        payload = {
            "idx": did,
            "passage": row["passage"],
            "extracted_entities": row["extracted_entities"],
            "extracted_triples": row["extracted_triples"],
            "model": "gpt-4o-mini",
            "actual_models": row["actual_models"],
            "stage_providers": row.get("stage_providers", {}),
            "stage_provider_receipts": row.get("stage_provider_receipts", {}),
            "cross_provider_continuation": row.get("cross_provider_continuation", False),
            "cross_provider_compatibility": row.get("cross_provider_compatibility", "UNKNOWN_HISTORICAL_CACHE"),
            "cache_import": {
                "kind": "POST_PREPARATION_EXACT_PASSAGE_REUSE",
                "source": str(source),
                "passage_sha256": digest,
                "frozen_model_required": FROZEN_MODEL,
                "at": now(),
            },
            "at": row.get("at") or now(),
        }
        target = generated / f"{did}.json"
        if target.exists():
            continue
        atomic_json(target, payload)
        imported_ids.append(did)

    stamp = now()
    db.execute("BEGIN IMMEDIATE")
    db.executemany(
        "UPDATE documents SET status='COMPLETED',lease_owner='',lease_until=0,last_error='',updated_at=? "
        "WHERE document_id=? AND status='PENDING'",
        ((stamp, did) for did in imported_ids),
    )
    db.commit()
    counts["imported"] = len(imported_ids)
    final_states = dict(db.execute("SELECT status,COUNT(*) FROM documents GROUP BY status"))
    db.close()

    receipt = {
        "status": "COMPLETED",
        "policy": "exact passage SHA-256 + exact frozen model + valid OpenIE arrays; PENDING only",
        "frozen_model": FROZEN_MODEL,
        "sources": source_summaries,
        "counts": counts,
        "queue_states_after": final_states,
        "imported_document_ids_sha256": hashlib.sha256("\n".join(sorted(imported_ids)).encode()).hexdigest(),
        "at": stamp,
    }
    atomic_json(out / "openie/post_preparation_cache_import_receipt.json", receipt)
    print(json.dumps(receipt, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
