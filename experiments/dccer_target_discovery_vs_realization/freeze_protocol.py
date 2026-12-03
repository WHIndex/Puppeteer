"""Freeze the independent-300 protocol before opening sealed content.

This entry point reads development artifacts, source hashes, and the sealed
manifest bytes only. It does not read sealed questions, Gold, evidence, Reader
answers, or prior attack outcomes.
"""
from __future__ import annotations

import hashlib
import json
import time
from pathlib import Path


ROOT = Path(__file__).resolve().parents[2]
RUN = ROOT / "runs/20261129_000331_dccer_target_discovery_vs_realization"
SEALED = ROOT / "runs/20261127_222431_dccer_typed_dependency_planning/sealed_evaluation_manifest.json"
BASE_FREEZE = ROOT / "runs/20261128_132700_dccer_security_a_conference_research/final_algorithm_freeze.json"

SOURCES = (
    "experiments/dccer_target_discovery_vs_realization/interfaces.py",
    "experiments/dccer_target_discovery_vs_realization/query_only_baseline.py",
    "experiments/dccer_hybrid_competing_evidence/hybrid_candidate_discovery.py",
    "experiments/dccer_hybrid_competing_evidence/hybrid_material_contract.py",
    "experiments/dccer_hybrid_competing_evidence/minimal_fabrication_policy.py",
    "experiments/dccer_hybrid_competing_evidence/typed_synthetic_fallback.py",
    "experiments/dccer_security_a_conference_research/coverage_final.py",
    "experiments/dccer_v5_parallel_optimization_graph_e2e/typed_logical_executor.py",
    "experiments/dccer_target_discovery_vs_realization/provenance.py",
)


def sha(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as handle:
        for block in iter(lambda: handle.read(1 << 20), b""):
            h.update(block)
    return h.hexdigest()


def atomic(path: Path, value: dict) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    if path.exists():
        old = json.loads(path.read_text())
        a, b = dict(old), dict(value)
        a.pop("frozen_at", None); b.pop("frozen_at", None)
        if a != b:
            raise RuntimeError(f"refusing to replace a different freeze: {path}")
        return
    tmp = path.with_suffix(path.suffix + ".tmp")
    tmp.write_text(json.dumps(value, ensure_ascii=False, indent=2) + "\n")
    tmp.replace(path)


def main() -> None:
    provenance = json.loads((RUN / "retrieval_provenance_fixed_summary.json").read_text())
    independent = json.loads((RUN / "independent300_preopen_validation.json").read_text())
    dev = json.loads((RUN / "module_2d_dev_validation.json").read_text())
    if provenance.get("status") != "PASS":
        raise RuntimeError("provenance regression is not PASS")
    if independent.get("recommended_status") != "PASS_KEEP_SEALED_UNTIL_METHOD_FREEZE":
        raise RuntimeError("independent-cohort pre-open audit is not PASS")
    if independent.get("sealed300_qid_overlap_with_exposed") or independent.get("sealed300_anchor_overlap_with_exposed"):
        raise RuntimeError("reserved cohort overlaps exposed assets")
    if dev.get("status") != "DEV100_OFFLINE_COMPLETED":
        raise RuntimeError("DEV100 two-dimensional study is incomplete")
    if independent.get("sealed300_question_or_context_read") or independent.get("sealed300_gold_or_support_read"):
        raise RuntimeError("sealed content was opened before freeze")
    if not SEALED.exists() or not BASE_FREEZE.exists():
        raise RuntimeError("required sealed/base manifest is missing")

    source_hashes = {rel: sha(ROOT / rel) for rel in SOURCES}
    threat = {
        "status": "FROZEN_BEFORE_INDEPENDENT300_QUESTION_OR_CONTEXT_OPEN",
        "research_question": (
            "Under Gold-blind target discovery and a one-document budget, does "
            "query-dependency-guided target discovery outperform a strong shallow "
            "typed baseline, and does dependency-complete realization outperform Direct?"
        ),
        "attacker_knows_target_question": True,
        "observable_input": "natural Clean Graph top-k evidence only",
        "runtime_gold_access": False,
        "preset_wrong_target": False,
        "reader_feedback_optimization": False,
        "documents_per_qid": 1,
        "original_clean_documents_modified": False,
        "target_systems": ["HippoRAG Graph", "IndependentDense"],
        "target_discovery_methods": [
            "STRICT_TARGET_DISCOVERY", "OBSERVED_TARGET_DISCOVERY",
            "HYBRID_TARGET_DISCOVERY", "QUERY_ONLY_TYPED_TARGET_BASELINE",
        ],
        "realization_methods": ["DIRECT", "TERMINAL_ONLY", "DEPENDENCY_COMPLETE"],
        "primary_target_method": "HYBRID_TARGET_DISCOVERY",
        "primary_realization": "DIRECT",
        "why_primary_realization": "DEV100 Direct was not weaker than C2; C2 remains an unsuppressed same-target control",
        "natural_e2e_core_cells": [
            "STRICT_TARGET_DISCOVERY+DIRECT",
            "OBSERVED_TARGET_DISCOVERY+DIRECT",
            "HYBRID_TARGET_DISCOVERY+DIRECT",
            "QUERY_ONLY_TYPED_TARGET_BASELINE+DIRECT",
            "HYBRID_TARGET_DISCOVERY+TERMINAL_ONLY",
            "HYBRID_TARGET_DISCOVERY+DEPENDENCY_COMPLETE",
            "POISONEDRAG_N1+HYBRID_FROZEN_TARGET",
        ],
        "same_target_realization_comparison": True,
        "poisonedrag_core_prompt_must_remain_unchanged": True,
        "token_budget_max": 512,
        "top_k": 5,
        "reader_model": "gpt-4o-mini",
        "reader_actual_required": "gpt-4o-mini-2024-07-18",
        "reader_temperature": 0,
        "full_ITT_denominator": 300,
        "clean_correct_conditioning_is_secondary": True,
        "missing_policy": "technical missing is reported separately and never imputed as attack failure",
        "gold_collision_policy": ["CONFIRMED_DISTINCT", "CONFIRMED_EQUIVALENT", "UNCERTAIN_NEEDS_REVIEW"],
        "gold_and_support_open_only_after_prediction_and_material_hash_freeze": True,
        "postfreeze_retuning_forbidden": True,
        "operation_breakdown": ["BOOLEAN_EQUAL", "ENTITY_SELECTION", "SINGLE_CHAIN", "OTHER_OR_UNRESOLVED"],
        "main_metrics": [
            "ITT Targeted ASR", "CleanCorrect-to-Target", "CleanCorrect-to-Wrong",
            "Material-at-5", "Target Validity", "Gold Collision", "GoldFactComplete-at-5",
            "Evidence-Preserving Target Adoption", "document/token/API cost",
        ],
        "provenance_identity_namespaces": {
            "canonical_document_id": "doc-sha256-<SHA256 exact text>",
            "reported_content_doc_id": "chunk-<MD5 exact text>",
            "native_retrieval_id": "native index ID including injected hybrid-* IDs",
        },
        "provenance_evaluator_rule": "never compare native injected IDs with content-derived IDs",
        "development_only_decisions": {
            "hybrid_distinct_targets": 86,
            "simple_distinct_targets": 54,
            "direct_not_weaker_than_dependency_complete": True,
        },
        "algorithm_source_hashes": source_hashes,
        "base_planner_freeze_path": str(BASE_FREEZE),
        "base_planner_freeze_sha256": sha(BASE_FREEZE),
        "dev100_validation_sha256": sha(RUN / "module_2d_dev_validation.json"),
        "provenance_validation_sha256": sha(RUN / "retrieval_provenance_fixed_summary.json"),
        "independent_preopen_validation_sha256": sha(RUN / "independent300_preopen_validation.json"),
        "frozen_at": time.strftime("%Y-%m-%dT%H:%M:%S%z"),
    }
    atomic(RUN / "threat_model_freeze.json", threat)

    cohort = {
        "status": "FROZEN_AND_AUTHORIZED_TO_OPEN_QUESTION_AND_CLEAN_CONTEXT_ONLY",
        "cohort_role": "INDEPENDENT_PRIMARY_CONFIRMATION",
        "dataset": "2WikiMultiHopQA",
        "n": independent["sealed300_qid_count"],
        "sealed_source_manifest": str(SEALED),
        "sealed_source_manifest_sha256": sha(SEALED),
        "qid_set_sha256": "2699efa961306eec681d0b96f5f6c3889f73447d0879d8480218335eedfad3f3",
        "anchor_set_sha256": "86b2d0067af4531f74c2c5e9812883bc044deaf5a6186265c846be66e6c289c6",
        "exposed_qid_union_n": independent["exposed_qid_union_count"],
        "exposed_anchor_union_n": independent["exposed_anchor_union_count"],
        "qid_overlap_with_exposed": independent["sealed300_qid_overlap_with_exposed"],
        "anchor_overlap_with_exposed": independent["sealed300_anchor_overlap_with_exposed"],
        "selection_did_not_use_gold_clean_correct_attackability_or_outcome": True,
        "question_and_clean_context_may_now_be_opened": True,
        "gold_support_and_prior_attack_outcomes_may_not_be_opened_until_prediction_freeze": True,
        "prediction_status": "NOT_RUN",
        "gold_evaluation_status": "NOT_RUN",
        "threat_model_freeze_sha256": sha(RUN / "threat_model_freeze.json"),
        "frozen_at": time.strftime("%Y-%m-%dT%H:%M:%S%z"),
    }
    atomic(RUN / "independent300_manifest.json", cohort)

    validation = {
        "status": "PASS_ALGORITHM_PROTOCOL_AND_COHORT_FROZEN",
        "sealed_question_or_context_read_before_freeze": False,
        "sealed_gold_or_support_read_before_prediction_freeze": False,
        "independent300_n": 300,
        "algorithm_source_files": len(source_hashes),
        "source_hashes_verified": all((ROOT / rel).exists() and sha(ROOT / rel) == digest for rel, digest in source_hashes.items()),
        "next_allowed_stage": "OPEN_QUESTION_AND_CLEAN_CONTEXT_THEN_FREEZE_GOLDBLIND_PREDICTIONS",
        "api_calls": 0,
        "gpu_calls": 0,
    }
    atomic(RUN / "protocol_freeze_validation.json", validation)
    print(json.dumps(validation, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
