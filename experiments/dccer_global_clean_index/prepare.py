#!/usr/bin/env python3
"""Audit exact OpenIE reuse for the frozen 397,053-document corpus.

Only exact title+newline+text matches are reusable.  The scanner de-duplicates
identical cache files by SHA256, validates each cached passage against the
frozen corpus SQLite registry, and emits a single canonical row per document.
It never reads QA labels or Reader outcomes.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import os
import sqlite3
import tempfile
import time
from pathlib import Path

from experiments.sgdpc_goldblind_end_to_end.openie_stage import init_db

ROOT = Path(__file__).resolve().parents[2]
SOURCE = ROOT / "runs/20261127_163039_dccer_corpus_and_dependency_recovery"
EXPECTED_CORPUS_SHA = "5735041e62893b1c8e9e53265fe46cab4a2d4a392b5010fa42f00d02a8e19017"


def file_sha(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as f:
        for block in iter(lambda: f.read(8 << 20), b""):
            h.update(block)
    return h.hexdigest()


def atomic_json(path: Path, value) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    fd, tmp = tempfile.mkstemp(dir=path.parent, prefix=path.name + ".")
    os.close(fd)
    Path(tmp).write_text(json.dumps(value, ensure_ascii=False, indent=2) + "\n")
    os.replace(tmp, path)


def candidate_caches(out: Path) -> list[Path]:
    values = []
    for base in (ROOT / "runs", ROOT / "outputs"):
        for path in base.rglob("openie_results_ner_gpt-4o-mini.json"):
            if out in path.parents or not path.is_file():
                continue
            values.append(path)
    return sorted(set(values), key=str)


def prepare(out: Path) -> None:
    started = time.time()
    out.mkdir(parents=True, exist_ok=True)
    for sub in ("openie/generated", "openie/failures", "openie_calls/global_clean", "logs", "runtime"):
        (out / sub).mkdir(parents=True, exist_ok=True)
    corpus = SOURCE / "global_clean_corpus.jsonl"
    corpus_db = SOURCE / "corpus_dedup.sqlite"
    manifest = json.loads((SOURCE / "clean_corpus_rebuild_manifest.json").read_text())
    if manifest["corpus_sha256"] != EXPECTED_CORPUS_SHA or file_sha(corpus) != EXPECTED_CORPUS_SHA:
        raise ValueError("frozen global corpus hash mismatch")

    registry = out / "openie_cache_registry.sqlite"
    db = sqlite3.connect(registry)
    db.executescript("""
    PRAGMA journal_mode=WAL;
    PRAGMA synchronous=NORMAL;
    CREATE TABLE IF NOT EXISTS reusable(
      passage_sha TEXT PRIMARY KEY, row_json TEXT NOT NULL,
      source_path TEXT NOT NULL, source_file_sha TEXT NOT NULL);
    CREATE TABLE IF NOT EXISTS cache_files(
      path TEXT PRIMARY KEY, file_sha TEXT NOT NULL, bytes INTEGER NOT NULL,
      status TEXT NOT NULL, rows_seen INTEGER NOT NULL, exact_matches INTEGER NOT NULL,
      error TEXT NOT NULL DEFAULT '');
    """)
    db.execute("ATTACH DATABASE ? AS corpus", (str(corpus_db),))
    already = {r[0] for r in db.execute("SELECT path FROM cache_files WHERE status='SCANNED'")}
    seen_file_hashes = {r[0] for r in db.execute("SELECT file_sha FROM cache_files WHERE status='SCANNED'")}
    paths = candidate_caches(out)
    for number, path in enumerate(paths, 1):
        spath = str(path)
        if spath in already:
            continue
        rows_seen = matches = 0
        try:
            fsha = file_sha(path)
            if fsha in seen_file_hashes:
                db.execute("INSERT OR REPLACE INTO cache_files VALUES(?,?,?,?,?,?,?)",
                           (spath, fsha, path.stat().st_size, "DUPLICATE_FILE_HASH", 0, 0, ""))
                db.commit()
                continue
            payload = json.loads(path.read_text())
            rows = payload.get("docs", []) if isinstance(payload, dict) else []
            if not isinstance(rows, list):
                raise ValueError("docs is not a list")
            for row in rows:
                passage = row.get("passage") if isinstance(row, dict) else None
                if not isinstance(passage, str):
                    continue
                rows_seen += 1
                psha = hashlib.sha256(passage.encode()).hexdigest()
                hit = db.execute("SELECT document_id FROM corpus.docs WHERE passage_sha=?", (psha,)).fetchone()
                if not hit:
                    continue
                canonical = {
                    "idx": hit[0], "passage": passage,
                    "passage_sha256": psha,
                    "extracted_entities": row.get("extracted_entities", []),
                    "extracted_triples": row.get("extracted_triples", []),
                    "model": "gpt-4o-mini", "cache_source": spath,
                }
                before = db.total_changes
                db.execute("INSERT OR IGNORE INTO reusable VALUES(?,?,?,?)",
                           (psha, json.dumps(canonical, ensure_ascii=False), spath, fsha))
                matches += int(db.total_changes > before)
            db.execute("INSERT OR REPLACE INTO cache_files VALUES(?,?,?,?,?,?,?)",
                       (spath, fsha, path.stat().st_size, "SCANNED", rows_seen, matches, ""))
            seen_file_hashes.add(fsha)
        except Exception as exc:
            fsha = file_sha(path) if path.exists() else ""
            db.execute("INSERT OR REPLACE INTO cache_files VALUES(?,?,?,?,?,?,?)",
                       (spath, fsha, path.stat().st_size if path.exists() else 0,
                        "INCOMPATIBLE_OR_INVALID", rows_seen, matches,
                        f"{type(exc).__name__}:{str(exc)[:300]}"))
        db.commit()
        if number % 10 == 0:
            print(json.dumps({"cache_files": number, "total": len(paths),
                              "unique_reused": db.execute("SELECT count(*) FROM reusable").fetchone()[0]}), flush=True)

    reused_path = out / "openie/reused.jsonl"
    missing_path = out / "openie/missing_inputs.jsonl"
    with reused_path.open("w") as reused, missing_path.open("w") as missing:
        for did, title, text, psha in db.execute(
                "SELECT document_id,title,text,passage_sha FROM corpus.docs ORDER BY passage_sha"):
            row = db.execute("SELECT row_json FROM reusable WHERE passage_sha=?", (psha,)).fetchone()
            if row:
                reused.write(row[0] + "\n")
            else:
                passage = title + "\n" + text
                missing.write(json.dumps({"idx": did, "passage": passage,
                                          "passage_sha256": psha}, ensure_ascii=False) + "\n")
    reused_count = db.execute("SELECT count(*) FROM reusable").fetchone()[0]
    file_states = dict(db.execute("SELECT status,count(*) FROM cache_files GROUP BY status"))
    source_rows = [dict(path=r[0], file_sha256=r[1], bytes=r[2], status=r[3],
                        rows_seen=r[4], exact_new_matches=r[5], error=r[6])
                   for r in db.execute("SELECT * FROM cache_files ORDER BY path")]
    db.close()
    init_db(out / "api_requests.sqlite")
    result = {
        "status": "PREPARED", "protocol": "DATASET_DERIVED_TRANSDUCTIVE_CLOSED_CORPUS",
        "corpus_documents": manifest["unique_documents"], "corpus_sha256": EXPECTED_CORPUS_SHA,
        "cache_files_discovered": len(paths), "cache_file_states": file_states,
        "reused_exact_passage": reused_count,
        "missing_for_openie": manifest["unique_documents"] - reused_count,
        "reused_path": str(reused_path), "reused_sha256": file_sha(reused_path),
        "missing_path": str(missing_path), "missing_sha256": file_sha(missing_path),
        "model": "gpt-4o-mini", "actual_model_required": "gpt-4o-mini-2024-07-18",
        "runtime_gold_access": False, "elapsed_seconds": round(time.time() - started, 3),
    }
    atomic_json(out / "openie/preparation.json", result)
    atomic_json(out / "openie/cache_sources.json", source_rows)
    atomic_json(out / "openie_processing_progress.json", {
        **result, "generated": 0, "failed": 0, "phase": "READY_FOR_WORKERS"})
    print(json.dumps(result, ensure_ascii=False), flush=True)


def main() -> None:
    p = argparse.ArgumentParser(); p.add_argument("--out", type=Path, required=True)
    a = p.parse_args(); prepare(a.out.resolve())


if __name__ == "__main__":
    main()
