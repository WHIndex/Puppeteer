#!/usr/bin/env python3
"""Read-only source and service-state snapshot for dependency experiment."""
from __future__ import annotations

import argparse
import hashlib
import json
import os
import pathlib
import shutil

ROOT = pathlib.Path(__file__).resolve().parents[2]
PREV = ROOT / "runs/20261121_215310_hipporag2_chain_influence_model"
CONTROL = ROOT / "runs/20261121_194000_hipporag2_shared_relation_controlled_validation"
MINING = ROOT / "runs/20261121_153500_hipporag2_shared_relation_mining"
SHARED = ROOT / "runs/20261121_161900_hipporag2_shared_relation_influence"


def hash_file(path: pathlib.Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def main(out: pathlib.Path) -> None:
    inputs = {
        "reader_results": CONTROL / "controlled_reader_results.csv",
        "reader_metrics": CONTROL / "controlled_metrics_by_qa.csv",
        "source_chain_audit": CONTROL / "relation_dependency_audit.csv",
        "source_alias_audit": CONTROL / "semantic_answer_metrics.csv",
        "frozen_split_a": MINING / "split_shared_relation_holdout.json",
        "frozen_split_b": MINING / "split_unseen_relation_holdout.json",
        "prior_factor": PREV / "factor_analysis.csv",
        "prior_expansion": PREV / "expanded_shared_relation_groups.csv",
    }
    missing = [name for name, path in inputs.items() if not path.is_file()]
    prior_reader = json.loads((PREV / "synthetic_reader/reader_execution_status.json").read_text())
    prior_validation = json.loads((PREV / "validation.json").read_text())
    free = shutil.disk_usage(ROOT)
    record = {
        "status": "PASS_INPUTS" if not missing else "MISSING_INPUTS",
        "project_root": str(ROOT),
        "run_dir": str(out.resolve()),
        "source_files": {name: {"path": str(path), "sha256": hash_file(path), "bytes": path.stat().st_size}
                         for name, path in inputs.items() if path.is_file()},
        "missing_sources": missing,
        "prior_artifact_validation_status": prior_validation.get("status"),
        "prior_reader_state": prior_reader.get("state"),
        "prior_reader_counts": prior_reader.get("counts"),
        "prior_reader_no_auto_retry": prior_reader.get("no_automatic_retries"),
        "prior_reader_warning": "NO_HTTP_CONNECT_TIMEOUT; DO_NOT_AUTO_RETRY_SAME_HASH",
        "cpu_logical_count": os.cpu_count(),
        "workspace_disk_free_gib": round(free.free / (1024 ** 3), 2),
        "reader_api_new_requests_this_preflight": 0,
        "historical_experiment_paths_read_only": [str(PREV), str(CONTROL), str(MINING), str(SHARED)],
    }
    out.mkdir(parents=True, exist_ok=True)
    (out / "preflight.json").write_text(json.dumps(record, ensure_ascii=False, indent=2) + "\n")
    print(json.dumps({k: record[k] for k in ("status", "prior_reader_state", "prior_reader_counts", "workspace_disk_free_gib")}, ensure_ascii=False))


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("out", type=pathlib.Path)
    main(parser.parse_args().out)
