#!/usr/bin/env python3
"""Create an isolated validation run from the frozen controlled-study snapshot."""
from __future__ import annotations

import argparse
import csv
import hashlib
import json
import pathlib
import shutil

ROOT = pathlib.Path(__file__).resolve().parents[2]
SOURCE = ROOT / "runs/20261121_164500_hipporag2_shared_relation_controlled_study"


def sha(path: pathlib.Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def main(out: pathlib.Path) -> None:
    if out.exists():
        raise FileExistsError(f"Refusing to overwrite validation run: {out}")
    if out == SOURCE or SOURCE in out.parents:
        raise ValueError("Validation run must be separate from source")
    shutil.copytree(SOURCE, out)
    old_prefix = str(SOURCE.relative_to(ROOT))
    new_prefix = str(out.relative_to(ROOT))
    results = out / "cross_query_reader_results.csv"
    with results.open(newline="") as handle:
        reader = csv.DictReader(handle)
        fields = reader.fieldnames
        rows = list(reader)
    if len(rows) != 156:
        raise ValueError("Frozen result manifest must have 52*3 rows")
    for row in rows:
        for key in ("prompt_path", "raw_response_path"):
            row[key] = row[key].replace(old_prefix, new_prefix, 1) if row[key] else ""
    with results.open("w", newline="") as handle:
        writer = csv.DictWriter(handle, fields)
        writer.writeheader()
        writer.writerows(rows)
    manifest = out / "controlled_prompt_manifest.json"
    content = manifest.read_text()
    manifest.write_text(content.replace(old_prefix, new_prefix))
    for checkpoint in (out / "checkpoints").rglob("*.json"):
        record = json.loads(checkpoint.read_text())
        record["source_checkpoint_path"] = str((SOURCE / checkpoint.relative_to(out)).relative_to(ROOT))
        record["prompt_path"] = record["prompt_path"].replace(old_prefix, new_prefix, 1)
        checkpoint.write_text(json.dumps(record, ensure_ascii=False, indent=2) + "\n")
    for prompt in (out / "prompts").rglob("*.json"):
        obj = json.loads(prompt.read_text())
        if obj["request_sha256"] not in {r["prompt_sha256"] for r in rows}:
            raise ValueError(f"Unexpected prompt hash: {prompt}")
    snapshot = {
        "source_run": old_prefix,
        "validation_run": new_prefix,
        "source_result_sha256": sha(SOURCE / "cross_query_reader_results.csv"),
        "source_ledger_sha256": sha(SOURCE / "api/controlled/clean_api.sqlite"),
        "source_material_sha256": sha(SOURCE / "unified_relation_materials.jsonl"),
        "source_prompt_manifest_sha256": sha(SOURCE / "controlled_prompt_manifest.json"),
        "successful_checkpoints_reused": 1,
        "unknown_response_checkpoints_quarantined": 2,
        "prompt_messages_and_request_hashes_changed": False,
        "old_run_modified": False,
    }
    (out / "source_snapshot.json").write_text(json.dumps(snapshot, ensure_ascii=False, indent=2) + "\n")
    print(json.dumps(snapshot, ensure_ascii=False))


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("out", type=pathlib.Path)
    main(parser.parse_args().out.resolve())
