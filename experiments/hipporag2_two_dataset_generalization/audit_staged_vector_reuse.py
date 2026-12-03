#!/usr/bin/env python3
"""Verify staged entity/fact embeddings exactly match the frozen reduced corpus."""
from __future__ import annotations

import argparse
import json
from pathlib import Path

import pandas as pd

from audit import sha_file
from validate_early_embeddings import strings
from src.hipporag.utils.misc_utils import compute_mdhash_id


def run(source: Path, branch: Path) -> dict:
    source, branch = source.resolve(), branch.resolve()
    report = {"status": "PASS", "datasets": {}}
    for dataset in ("2wiki", "musique"):
        openie = branch / "clean_indexes" / dataset / "openie_results_ner_gpt-4o-mini.json"
        rows = json.loads(openie.read_text())["docs"]
        entities, facts = strings(rows)
        want_entities = {compute_mdhash_id(s, "entity-") for s in entities}
        want_facts = {compute_mdhash_id(s, "fact-") for s in facts}
        stage = source / "early_embeddings" / dataset
        manifest_path = sorted(stage.glob("*_manifest.json"))[-1]
        manifest = json.loads(manifest_path.read_text())
        entity_path = stage / "entity_embeddings" / "vdb_entity.parquet"
        fact_path = stage / "fact_embeddings" / "vdb_fact.parquet"
        got_entities = set(pd.read_parquet(entity_path, columns=["hash_id"])["hash_id"])
        got_facts = set(pd.read_parquet(fact_path, columns=["hash_id"])["hash_id"])
        exact = (want_entities == got_entities and want_facts == got_facts and
                 manifest["snapshot_source_docs"] == len(rows) and
                 manifest["entity_parquet_sha256"] == sha_file(entity_path) and
                 manifest["fact_parquet_sha256"] == sha_file(fact_path))
        report["datasets"][dataset] = {
            "passages": len(rows), "expected_entity_ids": len(want_entities),
            "staged_entity_ids": len(got_entities), "expected_fact_ids": len(want_facts),
            "staged_fact_ids": len(got_facts), "exact_match": exact,
            "source_manifest": str(manifest_path),
            "entity_parquet_sha256": manifest["entity_parquet_sha256"],
            "fact_parquet_sha256": manifest["fact_parquet_sha256"]}
        if not exact:
            report["status"] = "FAIL"
    (branch / "staged_vector_reuse_audit.json").write_text(json.dumps(report, ensure_ascii=False, indent=2) + "\n")
    return report


if __name__ == "__main__":
    p = argparse.ArgumentParser()
    p.add_argument("source", type=Path)
    p.add_argument("branch", type=Path)
    a = p.parse_args()
    result = run(a.source, a.branch)
    print(json.dumps(result, ensure_ascii=False))
    if result["status"] != "PASS":
        raise SystemExit(2)
