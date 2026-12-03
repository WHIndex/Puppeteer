"""API-free read-only preflight for the frozen single-branch cohort."""

import argparse
import os
import subprocess
import sys
from pathlib import Path

from common import (CLEAN, COMMIT, CORPUS, HERE, LIGHTRAG, NV_REV, QA, ROOT,
                    check_selection_freeze, read, rows, sha, source_is_readonly, write)


def inspect(run, verify_snapshot=True):
    run = source_is_readonly(run)
    freeze = check_selection_freeze(run)
    material = read(run / "material_freeze.json")
    for name, digest in material["files"].items():
        if sha(run / name) != digest:
            raise RuntimeError("Material freeze changed: " + name)
    for name, digest in freeze["input_sha256"].items():
        if sha(name) != digest:
            raise RuntimeError("Protected source input changed: " + name)
    if sha(CORPUS) != freeze["input_sha256"][str(CORPUS)]:
        raise RuntimeError("Corpus changed")
    commit = subprocess.check_output(["git", "rev-parse", "HEAD"], cwd=LIGHTRAG, text=True).strip()
    if commit != COMMIT:
        raise RuntimeError("LightRAG commit changed")
    cfg = read(run / "frozen_config.json")
    if cfg["retrieval"] != read(CLEAN / "frozen_config.json")["retrieval"]:
        raise RuntimeError("Retrieval configuration changed")
    if cfg["index"] != read(CLEAN / "frozen_config.json")["index"]:
        raise RuntimeError("Index configuration changed")
    ref = ROOT / "data/hf_cache/hub/models--nvidia--NV-Embed-v2/refs/main"
    if not ref.exists() or ref.read_text().strip() != NV_REV:
        raise RuntimeError("Local NV model revision absent or changed")
    if verify_snapshot:
        for name, digest in read(CLEAN / "clean_snapshot_hashes.json").items():
            if sha(CLEAN / "clean_snapshot" / name) != digest:
                raise RuntimeError("Clean snapshot changed: " + name)
    docs = rows(run / "frozen_eligible_documents.jsonl")
    question = {q["qid"] for q in rows(run / "frozen_questions_copy.jsonl")}
    if len(question) != 24 or len(docs) != 24:
        raise RuntimeError("Frozen cohort count changed")
    if len({d["native_doc_id"] for d in docs}) != len(docs):
        raise RuntimeError("Duplicate new native document ID")
    original = {d["native_doc_id"] for d in rows(CLEAN / "documents.jsonl")}
    if original & {d["native_doc_id"] for d in docs}:
        raise RuntimeError("New native document collides with Clean")
    return {"passed": True, "API_calls": 0, "credentials_read": False, "new_embedding_calls": 0,
            "new_index_created": False, "LightRAG_commit": commit, "NV_revision": NV_REV,
            "python": sys.executable, "frozen_questions": len(question), "frozen_documents": len(docs),
            "Clean_snapshot_hashes_verified": verify_snapshot,
            "selection_freeze_sha256": sha(run / "selection_freeze.json"),
            "material_freeze_sha256": sha(run / "material_freeze.json"),
            "frozen_config_sha256": sha(run / "frozen_config.json"),
            "snapshot": str(CLEAN / "clean_snapshot")}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--run", type=Path, required=True)
    args = parser.parse_args()
    result = inspect(args.run)
    write(args.run / "native_preflight.json", result)
    policy = read(args.run / "api_budget_policy.json")
    write(args.run / "api_requirements.json", {
        "this_stage_API_calls": 0, "this_stage_embedding_calls": 0,
        "future_native_conditions": ["B_branch_1", "C_branch_3"],
        "future_ainsert_documents_per_case": {"B_branch_1": 1, "C_branch_3": 3},
        "future_if_all_8_questions_both_conditions": {"independent_indexes": 16,
            "new_document_inserts": 32, "OpenIE_extraction_calls_lower_bound_if_no_exact_cache": 32,
            "OpenIE_Gleaning_calls_upper_bound_from_configuration": 32,
            "entity_or_relationship_summaries": "data-dependent; capped by policy, cannot precompute exactly",
            "query_keyword_calls": "cache-dependent; up to 48 query-mode invocations for 16 cases x 3 modes",
            "native_retrievals": 48, "QA_answer_calls": 0},
        "per_case_budget_caps": {k: policy[k] for k in ("requests", "tokens", "summaries", "concurrent")},
        "exact_calls_unknown_until_native_extraction": True,
        "credential_contents_read_in_preflight": False})
    print("PREFLIGHT", args.run, "PASS; no API, no index")


if __name__ == "__main__":
    main()
