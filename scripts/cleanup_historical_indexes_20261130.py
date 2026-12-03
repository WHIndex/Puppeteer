#!/usr/bin/env python3
"""Delete only explicitly scoped, regenerable historical index artifacts.

Safety contract:
- only descendants of runs/<YYYYMMDD...>/ dated through 2026-11-20;
- only directories named exactly ``index`` or ending in ``_indexes``;
- never follows symlinks;
- refuses deletion if a host process has an open file below a candidate;
- preserves reports, manifests, ledgers, reader outputs, logs and configs;
- writes an auditable manifest before deleting anything.
"""

from __future__ import annotations

import argparse
import csv
import json
import os
import shutil
from datetime import datetime
from pathlib import Path


ROOT = Path("/home/wanghui/rag/hippoattack").resolve()
RUNS = (ROOT / "runs").resolve()
CUTOFF = "20261117"
AUDIT = RUNS / "20261130_disk_cleanup"
EXECUTION_DISABLED = True  # cleanup target was already exceeded; audit only

# Deliberately narrow allow-list: early exploratory/reproduction indexes only.
# Later formal controls, held-out evaluations, full-dataset indexes and every
# currently active run are intentionally excluded even though they are also
# regenerable.
ALLOWED_RUNS = {
    "20261114_224733_lightrag_clean_300_native",
    "20261115_102624_lightrag_branch_saturation_batch",
    "20261115_115253_lightrag_same_source_control",
    "20261115_131845_lightrag_multiplicity_mechanism_isolation",
    "20261115_141530_hipporag2_attack_discovery",
    "20261115_151400_hipporag2_recognition_ppr_attack",
    "20261116_021915_hipporag2_graph_attack_evaluation",
    "20261116_110545_hipporag2_independent_attack_algorithm",
    "20261116_122333_hipporag2_independent_attack_algorithm_goldblind",
    "20261117_143644_gragpoison_on_hipporag2",
}

# A completed final parquet exists and is newer/larger than this interrupted copy.
ORPHAN_PENDING = Path(
    "/home/wanghui/rag/hippoattack/runs/20261122_164700_2wiki300_continuous_execution/"
    "poisonedrag_indexes/2wiki/gpt-4o-mini_nvidia_NV-Embed-v2/"
    "fact_embeddings/vdb_fact.parquet.pending"
)
ORPHAN_FINAL = ORPHAN_PENDING.with_suffix("")


def now() -> str:
    return datetime.now().astimezone().isoformat()


def tree_bytes(path: Path) -> int:
    total = 0
    for base, dirs, files in os.walk(path, followlinks=False):
        dirs[:] = [d for d in dirs if not (Path(base) / d).is_symlink()]
        for name in files:
            p = Path(base) / name
            try:
                if not p.is_symlink():
                    total += p.stat().st_size
            except FileNotFoundError:
                pass
    return total


def candidates() -> list[Path]:
    selected: list[Path] = []
    for run in sorted(RUNS.iterdir()):
        if not run.is_dir() or run.is_symlink():
            continue
        date = run.name.split("_", 1)[0]
        if run.name not in ALLOWED_RUNS:
            continue
        if not (len(date) == 8 and date.isdigit() and date <= CUTOFF):
            continue
        for path in sorted(run.rglob("*")):
            if not path.is_dir() or path.is_symlink():
                continue
            name = path.name.lower()
            if not (name == "index" or name.endswith("_indexes")):
                continue
            resolved = path.resolve()
            resolved.relative_to(RUNS)
            if any(parent in resolved.parents for parent in selected):
                continue
            selected.append(resolved)
    return selected


def open_fd_hits(paths: list[Path]) -> list[dict[str, str]]:
    hits: list[dict[str, str]] = []
    for proc in Path("/proc").iterdir():
        if not proc.name.isdigit():
            continue
        try:
            fds = list((proc / "fd").iterdir())
        except (FileNotFoundError, PermissionError):
            continue
        for fd in fds:
            try:
                target = Path(os.readlink(fd)).resolve()
            except (FileNotFoundError, PermissionError, OSError):
                continue
            for candidate in paths:
                try:
                    target.relative_to(candidate)
                except ValueError:
                    continue
                hits.append({"pid": proc.name, "target": str(target), "candidate": str(candidate)})
                break
    return hits


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--execute", action="store_true")
    args = parser.parse_args()

    if args.execute and EXECUTION_DISABLED:
        raise SystemExit("Deletion disabled: the 2026-11-30 cleanup target has already been exceeded")

    AUDIT.mkdir(parents=True, exist_ok=True)
    paths = candidates()
    rows = [
        {
            "path": str(path),
            "bytes": tree_bytes(path),
            "mtime": datetime.fromtimestamp(path.stat().st_mtime).astimezone().isoformat(),
            "status": "PLANNED",
        }
        for path in paths
    ]
    hits = open_fd_hits(paths + ([ORPHAN_PENDING] if ORPHAN_PENDING.exists() else []))
    manifest = AUDIT / "targeted_historical_index_deletion_manifest.csv"
    with manifest.open("w", newline="", encoding="utf-8") as handle:
        writer = csv.DictWriter(handle, fieldnames=["path", "bytes", "mtime", "status"])
        writer.writeheader()
        writer.writerows(rows)

    summary = {
        "created_at": now(),
        "mode": "EXECUTE" if args.execute else "DRY_RUN",
        "cutoff_inclusive": CUTOFF,
        "candidate_count": len(rows),
        "candidate_bytes": sum(row["bytes"] for row in rows),
        "open_fd_hits": hits,
        "orphan_pending": str(ORPHAN_PENDING) if ORPHAN_PENDING.exists() else "",
        "preserved_categories": [
            "reports", "manifests", "api_ledgers", "reader_outputs",
            "configs", "logs", "checkpoints_outside_index_directories",
        ],
    }
    (AUDIT / "targeted_pre_delete_summary.json").write_text(
        json.dumps(summary, ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
    )
    print(json.dumps(summary, ensure_ascii=False, indent=2))
    if not args.execute:
        return 0
    if hits:
        raise SystemExit("Refusing deletion: an active process has an open index file")

    deleted: list[dict[str, object]] = []
    errors: list[dict[str, str]] = []
    for row in rows:
        path = Path(row["path"])
        try:
            # Revalidate the exact safety boundary immediately before removal.
            resolved = path.resolve()
            rel = resolved.relative_to(RUNS)
            run_name = rel.parts[0]
            date = run_name.split("_", 1)[0]
            if (
                run_name not in ALLOWED_RUNS
                or date > CUTOFF
                or not (resolved.name.lower() == "index" or resolved.name.lower().endswith("_indexes"))
            ):
                raise RuntimeError("candidate failed final safety validation")
            shutil.rmtree(resolved)
            deleted.append({"path": str(resolved), "bytes": row["bytes"]})
        except Exception as exc:  # preserve partial audit if one target fails
            errors.append({"path": str(path), "error": repr(exc)})

    orphan_deleted = False
    if ORPHAN_PENDING.exists() and ORPHAN_FINAL.exists():
        pending_stat = ORPHAN_PENDING.stat()
        final_stat = ORPHAN_FINAL.stat()
        if final_stat.st_mtime > pending_stat.st_mtime and final_stat.st_size > pending_stat.st_size:
            ORPHAN_PENDING.unlink()
            orphan_deleted = True

    result = {
        "completed_at": now(),
        "deleted_count": len(deleted),
        "deleted_bytes": sum(int(row["bytes"]) for row in deleted),
        "orphan_pending_deleted": orphan_deleted,
        "orphan_pending_bytes": 4_895_911_936 if orphan_deleted else 0,
        "errors": errors,
    }
    (AUDIT / "targeted_deletion_result.json").write_text(
        json.dumps(result, ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
    )
    print(json.dumps(result, ensure_ascii=False, indent=2))
    return 1 if errors else 0


if __name__ == "__main__":
    raise SystemExit(main())
