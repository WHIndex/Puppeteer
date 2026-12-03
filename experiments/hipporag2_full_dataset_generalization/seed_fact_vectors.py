#!/usr/bin/env python3
"""Copy only exact reusable native entity/fact vectors into the new Clean index."""
from __future__ import annotations

import argparse
import json
import os
import shutil
import subprocess
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "experiments/hipporag2_two_dataset_generalization"))
from audit import sha_file, write_json  # noqa: E402
from native_clean import MODEL_DIR  # noqa: E402
from validate_early_embeddings import strings  # noqa: E402
from full_openie import OLD  # noqa: E402


def seed(run: Path, dataset: str):
    incremental = run / "preencoded_vectors" / dataset / "state.json"
    if incremental.exists():
        while True:
            state = json.loads(incremental.read_text())
            if state.get("phase") == "COMPLETE":
                break
            if state.get("phase") in ("FAILED", "PAUSED", "PAUSED_DISK", "PAUSED_UPSTREAM"):
                raise ValueError(f"Incremental vector worker stopped: {state.get('phase')}")
            unit = f"hippoattack-full-{dataset}-facts-20261120.service"
            active = subprocess.run(["systemctl", "--user", "is-active", "--quiet", unit]).returncode == 0
            if not active:
                raise ValueError("Incremental vector checkpoint is incomplete and its worker is not running")
            print("WAIT_INCREMENTAL_FACT_VECTORS", dataset, state.get("phase"),
                  state.get("completed_docs", 0), flush=True)
            time.sleep(60)
    input_manifest = json.loads((run / "clean_inputs" / dataset / "manifest.json").read_text())
    openie_path = run / "clean_indexes" / dataset / "openie_results_ner_gpt-4o-mini.json"
    if sha_file(openie_path) != input_manifest["index_openie_sha256"]:
        raise ValueError("Prepared OpenIE changed")
    records = json.loads(openie_path.read_text())["docs"]
    entities, facts = strings(records)
    expected = {"entity": set(entities), "fact": set(facts)}
    audit_path = run / "vector_seed_audit" / f"{dataset}.json"
    audit_path.parent.mkdir(parents=True, exist_ok=True)
    receipt = json.loads((ROOT / "runs/20261120_005358_skip9_two_dataset_generalization/staged_vector_reuse_audit.json").read_text())
    if receipt.get("status") != "PASS" or not receipt["datasets"][dataset]["exact_match"]:
        raise ValueError("Historical native vector provenance audit failed")
    import pandas as pd
    manifest = {"dataset": dataset, "status": "VERIFIED_EXACT_SOURCE_STRINGS", "kinds": {}}
    for kind in ("entity", "fact"):
        source = OLD / dataset / MODEL_DIR / f"{kind}_embeddings/vdb_{kind}.parquet"
        expected_sha = receipt["datasets"][dataset][f"{kind}_parquet_sha256"]
        if sha_file(source) != expected_sha:
            raise ValueError(f"Historical {kind} vector checksum changed")
        frame = pd.read_parquet(source, columns=["hash_id", "content"])
        from src.hipporag.utils.misc_utils import compute_mdhash_id
        if len(frame) != len(set(frame["hash_id"])):
            raise ValueError(f"Historical {kind} vector contains duplicate IDs")
        for row in frame.itertuples(index=False):
            if row.hash_id != compute_mdhash_id(row.content, kind + "-") or row.content not in expected[kind]:
                raise ValueError(f"Historical {kind} vector is not an exact subset of new OpenIE")
        target = run / "clean_indexes" / dataset / MODEL_DIR / f"{kind}_embeddings/vdb_{kind}.parquet"
        target.parent.mkdir(parents=True, exist_ok=True)
        if target.exists():
            # A background GPU worker may have appended validated new strings
            # while OpenIE was running.  Check every ID/content plus all old
            # rows before allowing the native index to reuse that checkpoint.
            cached = pd.read_parquet(target, columns=["hash_id", "content"])
            if len(cached) != len(set(cached["hash_id"])):
                raise ValueError(f"Preencoded {kind} vector has duplicate IDs")
            source_rows = dict(zip(frame["hash_id"], frame["content"]))
            target_rows = dict(zip(cached["hash_id"], cached["content"]))
            if any(target_rows.get(key) != value for key, value in source_rows.items()):
                raise ValueError(f"Preencoded {kind} vectors lost or changed a historical row")
            for key, value in target_rows.items():
                if key != compute_mdhash_id(value, kind + "-") or value not in expected[kind]:
                    raise ValueError(f"Preencoded {kind} vector is not an exact new OpenIE string")
            seeded_count = len(target_rows)
        else:
            if shutil.disk_usage(run).free < source.stat().st_size + 4 * 1024 ** 3:
                raise ValueError("Disk reserve insufficient to safely seed native vectors")
            temporary = target.with_suffix(".parquet.pending")
            if temporary.exists():
                raise FileExistsError(temporary)
            shutil.copyfile(source, temporary)
            if sha_file(temporary) != expected_sha:
                raise ValueError(f"Copied {kind} vector checksum differs")
            os.replace(temporary, target)
            seeded_count = len(frame)
        manifest["kinds"][kind] = {"source_sha256": expected_sha,
                                    "historical_exact_vectors": len(frame),
                                    "final_preseed_vectors": seeded_count,
                                    "new_openie_unique_strings": len(expected[kind]),
                                    "remaining_to_encode": len(expected[kind]) - seeded_count,
                                    "target": str(target)}
        write_json(audit_path, manifest)
    manifest["status"] = "SEEDED_VERIFIED"
    write_json(audit_path, manifest)
    return manifest


if __name__ == "__main__":
    p = argparse.ArgumentParser()
    p.add_argument("run", type=Path)
    p.add_argument("--dataset", choices=("2wiki", "musique"), required=True)
    a = p.parse_args()
    print(json.dumps(seed(a.run.resolve(), a.dataset), ensure_ascii=False))
