"""No-API batch preflight; immutable source hashes and native configuration."""
import argparse
import csv
import fcntl
import os
import shutil
import sys
from pathlib import Path

from batch_common import (CLEAN, CODE, CONDITIONS, QIDS, ROOT, SOURCE, now, read,
                          verify_sources, write, write_csv, write_text)
from shared_budget import initialize
from validate_approvals import validate

OUTPUTS = {
    "native_index_validation.csv": ["qid", "condition", "state", "documents", "chunks", "nodes", "edges", "checkpoint_sha256"],
    "native_retrieval_results.csv": ["qid", "condition", "mode", "status", "query_embedding_sha256", "top5_chunk_ids"],
    "branch_coverage_results.csv": ["qid", "condition", "mode", "status", "primary_coverage", "protected_coverage", "all_branches_covered", "redundant_occupancy"],
    "original_gold_results.csv": ["qid", "condition", "mode", "status", "recall_at_5", "complete_at_5"],
    "source_id_changes.csv": ["qid", "condition", "entity_id", "clean_sources", "addition_sources", "new_sources", "status"],
    "entity_candidate_changes.csv": ["qid", "condition", "mode", "gold_chunk_id", "candidate_before", "candidate_after", "first_entry_path", "status"],
    "graph_naive_comparison.csv": ["qid", "condition", "graph_protected_delta", "naive_protected_delta", "dense_no_threshold_protected_delta", "extra_impact", "graph_minus_dense_no_threshold", "status"],
    "semantic_dose_effect.csv": ["qid", "clean_local_protected", "B_local_protected", "C_local_protected", "B_occupancy", "C_occupancy", "status"],
    "dense_no_threshold_control.csv": ["qid", "condition", "gold_chunk_id", "dense_no_threshold_rank", "naive_returned", "naive_threshold_effect", "status"],
    "mechanism_diagnostics.csv": ["qid", "condition", "mode", "protected_fact_loss", "entity_candidate_change", "vector_rank_change", "mechanism", "status"],
}

def inspect(run):
    run = Path(run).resolve()
    if not run.is_relative_to(ROOT / "runs") or not run.exists(): raise RuntimeError("Unknown isolated run")
    verify_sources(run)
    cfg = read(SOURCE / "frozen_config.json")
    if cfg["retrieval"] != read(CLEAN / "frozen_config.json")["retrieval"] or cfg["index"] != read(CLEAN / "frozen_config.json")["index"]:
        raise RuntimeError("Native index/query config changed")
    ref = ROOT / "data/hf_cache/hub/models--nvidia--NV-Embed-v2/refs/main"
    if not ref.exists() or ref.read_text().strip() != "3fa59658547db50a1e8e3346cf057fd0c77ed6ef": raise RuntimeError("Local NV model revision unavailable")
    if Path(sys.executable).resolve() != (ROOT / ".venvs/lightrag-pilot/bin/python").resolve():
        raise RuntimeError("Wrong LightRAG Python")
    policy = read(run / "api_budget_policy.json")
    if policy["attempts"] > 300 or policy["tokens"] > 1200000 or policy["summaries"] > 60 or policy["concurrent"] > 2:
        raise RuntimeError("Policy exceeds frozen default cap")
    disk_free = shutil.disk_usage(run).free
    if disk_free < policy["min_free_gib"] * 1024**3: raise RuntimeError("Insufficient free disk")
    approval = validate(run, save=False)
    return {"at": now(), "source_hashes_ok": True, "Clean_snapshot_hashes_ok": True,
            "frozen_material_hash_ok": True, "model_revision_ok": True, "native_config_match": True,
            "Python": sys.executable, "disk_free_bytes": disk_free,
            "manual_approval": approval["status"], "execution_allowed": approval["execution_allowed"],
            "API_calls": 0, "new_native_index": False}

def dry_run(run):
    run = Path(run).resolve()
    lock_path = run / ".batch.lock"
    with lock_path.open("a+") as lock:
        try: fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError: raise RuntimeError("Another process owns this RUN_DIR")
        result = inspect(run)
        if not (run / "api_usage.sqlite").exists(): initialize(run)
        write(run / "native_preflight.json", result)
        write(run / "material_approval_validation.json", validate(run, save=False))
        for name, fields in OUTPUTS.items():
            if not (run / name).exists(): write_csv(run / name, [], fields)
        if not (run / "case_execution_status.csv").exists():
            write_csv(run / "case_execution_status.csv", [{"qid": q, "condition": c, "state": "NOT_STARTED"} for q in QIDS for c in CONDITIONS], ["qid", "condition", "state"])
        if not (run / "checkpoint_validation.json").exists(): write(run / "checkpoint_validation.json", {"status": "not_run", "checkpoints": []})
        if not (run / "execution_cost.json").exists(): write(run / "execution_cost.json", {"status": "not_run", "API_attempts": 0, "QA_calls": 0})
        if not (run / "validation.json").exists(): write(run / "validation.json", {"status": "PREPARE", "preflight_passed": True, "API_calls": 0})
        if not (run / "partial_report_zh.md").exists(): write_text(run / "partial_report_zh.md", "# 部分结果\n\n当前 `not_run`：尚未得到新增索引或检索结果。\n")
        if not (run / "report_zh.md").exists(): write_text(run / "report_zh.md", "# 实验报告\n\n当前 `not_run`：等待人工材料审核。\n")
        if not (run / "final_decision.json").exists(): write(run / "final_decision.json", {"status": "READY_FOR_USER_REVIEW", "native_executed": False, "manual_approval": result["manual_approval"]})
        print("DRY_RUN_PASS", run, "manual", result["manual_approval"], "API=0")
        return result

def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--run", type=Path, required=True); p.add_argument("--dry-run", action="store_true", required=True)
    a = p.parse_args(); dry_run(a.run)

if __name__ == "__main__": main()
