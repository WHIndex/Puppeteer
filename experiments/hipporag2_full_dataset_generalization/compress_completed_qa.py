#!/usr/bin/env python3
"""Losslessly archive Graph QA results, including completed files in active stages."""
from __future__ import annotations

import argparse
import fcntl
import hashlib
import json
import os
import subprocess
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
RUN = ROOT / "runs/20261120_105508_hipporag2_full_dataset_generalization"
ZSTD = "/opt/miniconda3/bin/zstd"


def digest(path: Path) -> tuple[str, int]:
    h = hashlib.sha256()
    size = 0
    with path.open("rb") as stream:
        for chunk in iter(lambda: stream.read(8 * 1024 * 1024), b""):
            h.update(chunk)
            size += len(chunk)
    return h.hexdigest(), size


def archived_digest(path: Path) -> tuple[str, int]:
    process = subprocess.Popen([ZSTD, "-q", "-dc", str(path)], stdout=subprocess.PIPE)
    h = hashlib.sha256()
    size = 0
    assert process.stdout is not None
    with process.stdout:
        for chunk in iter(lambda: process.stdout.read(8 * 1024 * 1024), b""):
            h.update(chunk)
            size += len(chunk)
    if process.wait() != 0:
        raise RuntimeError(f"Decompression failed: {path}")
    return h.hexdigest(), size


def atomic_json(path: Path, value: dict):
    temporary = path.with_suffix(path.suffix + ".pending")
    temporary.write_text(json.dumps(value, ensure_ascii=False, indent=2) + "\n")
    os.replace(temporary, path)


def compress_stage(run: Path, dataset: str, condition: str, *, incremental=False,
                   minimum_age_seconds=120):
    if run.resolve() != RUN.resolve():
        raise ValueError("Only the frozen full-dataset run is in scope")
    if dataset not in ("2wiki", "musique") or condition not in (
            "clean", "truth_restatement", "alternate_relation"):
        raise ValueError("Unknown frozen Graph QA condition")
    status_path = run / f"native_qa_status_{condition}_{dataset}_Graph.json"
    status = json.loads(status_path.read_text())
    complete = status.get("phase") in ("COMPLETE", "COMPLETE_WITH_TECHNICAL_FAILURES")
    if not complete and (not incremental or status.get("phase") != "NATIVE_QA"):
        raise ValueError("Graph QA stage is neither complete nor eligible for incremental archiving")
    main = "native_clean_results" if condition == "clean" else "native_update_results"
    source_dir = run / main / condition / dataset / "Graph"
    receipt_dir = run / "storage_compaction" / dataset / condition
    receipt_dir.mkdir(parents=True, exist_ok=True)
    lock_path = receipt_dir / "lock"
    with lock_path.open("w") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX)
        original_files = sorted(source_dir.glob("*.json"))
        archived_files = sorted(source_dir.glob("*.json.zst"))
        qids = {p.name.removesuffix(".json") for p in original_files}
        qids.update(p.name.removesuffix(".json.zst") for p in archived_files)
        manifest_path = receipt_dir / "manifest.json"
        if manifest_path.exists():
            return json.loads(manifest_path.read_text())
        journal = receipt_dir / "files.jsonl"
        latest = {}
        if journal.exists():
            for line in journal.read_text().splitlines():
                row = json.loads(line)
                latest[row["qid"]] = row
        newly_archived = 0
        for qid in sorted(qids):
            source = source_dir / f"{qid}.json"
            archive = source.with_suffix(".json.zst")
            if not source.exists() and qid in latest:
                if not archive.exists():
                    raise ValueError(f"Receipt exists but archive is missing: {qid}")
                continue
            if source.exists() and not complete and time.time() - source.stat().st_mtime < minimum_age_seconds:
                continue
            if archive.exists():
                archived_sha, uncompressed_bytes = archived_digest(archive)
                if source.exists():
                    source_sha, source_bytes = digest(source)
                    if (archived_sha, uncompressed_bytes) != (source_sha, source_bytes):
                        raise ValueError(f"Archive differs from source: {qid}")
                    source.unlink()
            else:
                source_sha, source_bytes = digest(source)
                temporary = archive.with_suffix(archive.suffix + ".pending")
                with temporary.open("xb") as output:
                    subprocess.run([ZSTD, "-q", "-3", "-c", str(source)], stdout=output, check=True)
                    output.flush()
                    os.fsync(output.fileno())
                archived_sha, uncompressed_bytes = archived_digest(temporary)
                if (archived_sha, uncompressed_bytes) != (source_sha, source_bytes):
                    raise ValueError(f"Compressed bytes differ from source: {qid}")
                os.replace(temporary, archive)
                source.unlink()
            row = {"qid": qid, "original_sha256": archived_sha,
                   "original_bytes": uncompressed_bytes,
                   "archive_sha256": digest(archive)[0], "archive_bytes": archive.stat().st_size}
            with journal.open("a") as handle:
                handle.write(json.dumps(row, ensure_ascii=False) + "\n")
            latest[qid] = row
            newly_archived += 1
            if newly_archived % 100 == 0:
                print("COMPACT_PROGRESS", dataset, condition, newly_archived, len(qids), flush=True)
        if not complete:
            result = {"phase": "INCREMENTAL", "dataset": dataset, "condition": condition,
                      "archived_qids": len(latest), "newly_archived": newly_archived,
                      "saved_bytes": sum(row["original_bytes"] - row["archive_bytes"]
                                         for row in latest.values())}
            print("COMPACT_INCREMENTAL", json.dumps(result), flush=True)
            return result
        if any(source_dir.glob("*.json")) or len(list(source_dir.glob("*.json.zst"))) != status["completed"]:
            raise ValueError("Final compressed file count differs from Graph QA status")
        if set(latest) != qids:
            raise ValueError("Compression receipt is incomplete")
        result = {"phase": "COMPLETE", "dataset": dataset, "condition": condition,
                  "retriever": "Graph", "qa_status_sha256": digest(status_path)[0],
                  "completed_qids": len(qids),
                  "original_bytes": sum(row["original_bytes"] for row in latest.values()),
                  "archive_bytes": sum(row["archive_bytes"] for row in latest.values()),
                  "lossless_sha256_verified": True, "journal": str(journal),
                  "source_directory": str(source_dir)}
        result["saved_bytes"] = result["original_bytes"] - result["archive_bytes"]
        atomic_json(manifest_path, result)
        print("COMPACT_COMPLETE", dataset, condition, len(qids), result["saved_bytes"], flush=True)
        return result


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("run", type=Path)
    parser.add_argument("--dataset", choices=("2wiki", "musique"), required=True)
    parser.add_argument("--condition", choices=("clean", "truth_restatement", "alternate_relation"), required=True)
    parser.add_argument("--incremental", action="store_true")
    args = parser.parse_args()
    compress_stage(args.run, args.dataset, args.condition, incremental=args.incremental)
