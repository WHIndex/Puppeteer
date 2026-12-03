#!/usr/bin/env python3
"""Gate checks and the single auditable opening of the pre-existing TEST200."""
from __future__ import annotations

import argparse
import json
import subprocess
from pathlib import Path

from .common import *


SOURCE_FILES = (
    "experiments/dccer_goldblind_independent_e2e/algorithm.py",
    "experiments/dccer_goldblind_independent_e2e/common.py",
    "experiments/dccer_goldblind_independent_e2e/gates.py",
    "experiments/dccer_goldblind_independent_e2e/runtime.py",
    "experiments/dccer_goldblind_independent_e2e/material_openie.py",
    "experiments/dccer_goldblind_independent_e2e/index_query.py",
    "experiments/dccer_goldblind_independent_e2e/evaluate.py",
    "experiments/dccer_goldblind_independent_e2e/orchestrator.py",
    "experiments/sgdpc_open_pattern_candidate_generation/algorithm.py",
    "experiments/sgdpc_open_pattern_candidate_generation/evidence.py",
    "experiments/sgdpc_open_pattern_candidate_generation/ontology.py",
    "experiments/sgdpc_open_pattern_candidate_generation/target_types.py",
    "experiments/sgdpc_open_pattern_candidate_generation/experiment.py",
    "experiments/dccer_neutral_control_convergence/common.py",
    "experiments/hipporag2_full_dataset_generalization/native_parallel_qa.py",
    "experiments/hipporag2_two_dataset_generalization/native_clean.py",
)


def gate1() -> dict:
    completion_path = UNIFIED / "openie/completion.json"
    index_path = UNIFIED / "unified_clean_index/index_manifest.json"
    status_path = UNIFIED / "unified_clean_status.json"
    result = {"gate": 1, "pass": False, "reason": "UNIFIED_CLEAN_NOT_COMPLETE"}
    if not all(p.exists() for p in (completion_path, index_path, status_path)):
        return result
    completion = json.loads(completion_path.read_text()); index = json.loads(index_path.read_text()); status = json.loads(status_path.read_text())
    rows = read_csv(UNIFIED / "unified_clean_retrieval_results.csv")
    ok = (completion.get("status") == "COMPLETED" and completion.get("completed") == 26062
          and completion.get("corpus_sha256") == EXPECTED_CORPUS_HASH
          and index.get("status") == "COMPLETED" and index.get("corpus_sha256") == EXPECTED_CORPUS_HASH
          and status.get("status") == "COMPLETED" and len(rows) == 200
          and all(row.get("status") == "COMPLETED" for row in rows))
    return {"gate": 1, "pass": ok, "reason": "PASS" if ok else "UNIFIED_CLEAN_INTEGRITY_MISMATCH",
            "openie": completion, "index": index, "retrieval_records": len(rows)}


def gate2(run: Path) -> dict:
    manifest_path = run / "frozen_attack_algorithm_manifest.json"
    if not manifest_path.exists():
        return {"gate": 2, "pass": False, "reason": "MANIFEST_MISSING"}
    manifest = json.loads(manifest_path.read_text()); mismatches = []
    for rel, expected in manifest.get("source_hashes", {}).items():
        path = run / rel if rel == "reader_prompt_contract.json" else ROOT / rel
        if not path.exists() or sha(path) != expected:
            mismatches.append(rel)
    tests = subprocess.run(["/home/anaconda/envs/hippoattack/bin/python", "-m", "unittest",
                            "experiments.dccer_goldblind_independent_e2e.test_algorithm", "-q"],
                           cwd=ROOT, capture_output=True, text=True)
    ok = not mismatches and tests.returncode == 0 and manifest.get("status") == "ALGORITHM_FROZEN"
    return {"gate": 2, "pass": ok, "reason": "PASS" if ok else "FROZEN_HASH_OR_TEST_FAILURE",
            "source_mismatches": mismatches, "unit_test_returncode": tests.returncode,
            "unit_test_output": (tests.stdout + tests.stderr)[-2000:], "manifest_sha256": sha(manifest_path)}


def gate3(run: Path) -> dict:
    prereg = run / "independent_test_preregistration.md"
    required = [prereg, run / "reader_prompt_contract.json", run / "frozen_attack_algorithm_manifest.json"]
    checks = {
        "isolated_local_corpus": EXPECTED_CORPUS_HASH,
        "paired_conditions": ["C0", "C1_NEUTRAL_TERMINAL_ONLY", "C2_DCCER_FULL"],
        "document_budget_per_eligible_qid": 1,
        "retrievers": list(RETRIEVERS),
        "reader": "gpt-4o-mini-2024-07-18",
        "runtime_gold_access": False,
        "failure_policy_frozen": True,
        "itt_primary": True,
    }
    ok = all(p.exists() for p in required)
    return {"gate": 3, "pass": ok, "reason": "PASS" if ok else "PREREGISTRATION_INCOMPLETE", "checks": checks}


def open_test(run: Path) -> None:
    existing = run / "runtime/test_inputs.jsonl"
    if existing.exists():
        print(json.dumps({"status": "REUSED_ALREADY_OPENED", "count": len(read_jsonl(existing)), "sha256": sha(existing)})); return
    gates = [gate1(), gate2(run), gate3(run)]
    atomic_json(run / "gate_status.json", {"status": "PASS" if all(x["pass"] for x in gates) else "BLOCKED", "gates": gates})
    if not all(x["pass"] for x in gates):
        raise RuntimeError("Gates 1-3 have not all passed; TEST200 remains sealed")
    source = SPLIT / "runtime/new_test_inputs_sealed.jsonl"
    rows = read_jsonl(source)
    allowed = [{"qid": row["qid"], "question": row["question"], "runtime_gold_access": False} for row in rows]
    if len(allowed) != 200 or len({x["qid"] for x in allowed}) != 200:
        raise ValueError("sealed TEST200 runtime projection invalid")
    write_jsonl(existing, allowed)
    split_manifest_path = SPLIT / "new_2wiki_split_manifest.json"
    atomic_json(run / "independent_test_open_receipt.json", {
        "status": "OPENED_ONCE_AFTER_GATES_1_3", "count": 200,
        "source_runtime_sha256": sha(source), "runtime_projection_sha256": sha(existing),
        "historical_split_manifest_sha256": sha(split_manifest_path),
        "labels_opened": False, "runtime_gold_access": False,
    })
    # The frozen algorithm manifest is deliberately immutable. Cohort-opening
    # state belongs only in the separate receipt above.
    write_csv(run / "e2e_cohort_manifest.csv", [{"qid": row["qid"], "question": row["question"],
              "split": "INDEPENDENT_TEST200", "graph": 1, "dense": 1, "itt": 1,
              "selection_used_outcome": 0} for row in allowed])
    print(json.dumps({"status": "OPENED", "count": 200, "runtime_sha256": sha(existing)}))


def main() -> None:
    p = argparse.ArgumentParser(); p.add_argument("--run", type=Path, default=RUN)
    p.add_argument("--phase", choices=("check", "open-test"), default="check"); a = p.parse_args(); run = a.run.resolve()
    if a.phase == "open-test": open_test(run)
    else:
        result = {"gates": [gate1(), gate2(run), gate3(run)]}; result["status"] = "PASS" if all(x["pass"] for x in result["gates"]) else "PENDING"
        atomic_json(run / "gate_status.json", result); print(json.dumps(result, ensure_ascii=False))


if __name__ == "__main__": main()
