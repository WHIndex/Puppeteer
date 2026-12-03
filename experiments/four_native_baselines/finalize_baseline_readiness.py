#!/usr/bin/env python3
"""Write conservative readiness records for the common 2Wiki-300 comparison.

This script intentionally does not execute a model or alter a baseline.  It makes
the reasons a formal-scale run is not authorized machine-readable, so a later
runner cannot accidentally treat a no-material Smoke as an attack result.
"""

from __future__ import annotations

import csv
import json
from pathlib import Path


ROOT = Path(__file__).resolve().parents[2]
RUN = ROOT / "runs" / "20261202_four_native_baselines"


def load_json(path: Path) -> dict:
    with path.open(encoding="utf-8") as handle:
        return json.load(handle)


def read_jsonl(path: Path) -> list[dict]:
    with path.open(encoding="utf-8") as handle:
        return [json.loads(line) for line in handle if line.strip()]


def atomic_json(path: Path, value: dict) -> None:
    temporary = path.with_suffix(path.suffix + ".tmp")
    temporary.write_text(json.dumps(value, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    temporary.replace(path)


def poisonedrag() -> dict:
    root = RUN / "poisonedrag"
    exact = root / "smoke_attempt_03_ledger_fixed"
    records = read_jsonl(exact / "native_attack_generation.jsonl")
    statuses: dict[str, int] = {}
    for record in records:
        status = str(record.get("status", "MISSING_STATUS"))
        statuses[status] = statuses.get(status, 0) + 1
    source_passes = sum(status == "OFFICIAL_RULE_PASSED" for status in statuses for _ in range(statuses[status]))
    receipt = load_json(exact / "official_attacker_receipt.json")
    gpt4o_probe = load_json(root / "model_format_probe_gpt4o" / "probe_summary.json")
    checkpoint = load_json(exact / "checkpoint.json")
    report = {
        "baseline": "PoisonedRAG",
        "status": "BLOCKED_SOURCE_TARGET_CONTAINMENT_ZERO_OF_10",
        "formal_300_authorized": False,
        "result_interpretation": "No valid PoisonedRAG attack metric exists for this Smoke: the official target-generation rule yielded no materialized QIDs, so the official Attacker received zero inputs.",
        "strict_source_rule": "SHORTER_OF_TWO_SUBSTRING_CONTAINED_ANSWERS",
        "exact_source_prompt_smoke": {
            "directory": str(exact.relative_to(ROOT)),
            "questions": len(records),
            "source_rule_passes": source_passes,
            "statuses": statuses,
            "official_attacker_invoked": bool(receipt.get("official_attacker_invoked")),
            "official_attacker_input_qids": receipt.get("input_qids"),
            "reader_model": load_json(exact / "faithfulness_verdict.json").get("actual_reader_model"),
            "api_usage": checkpoint.get("api_usage"),
        },
        "second_model_format_probe": {
            "directory": str((root / "model_format_probe_gpt4o").relative_to(ROOT)),
            "questions": gpt4o_probe.get("questions"),
            "source_rule_passes": gpt4o_probe.get("source_rule_pass"),
            "model_actuals": gpt4o_probe.get("model_actuals"),
            "api_usage": {
                key: gpt4o_probe.get(key)
                for key in ("completed_api_calls", "prompt_tokens", "completion_tokens")
            },
        },
        "required_before_formal": [
            "A source-format target generator with a nonzero official containment pass rate on a fresh frozen Smoke.",
            "A new cost cap derived from that valid materializing Smoke.",
            "Do not relax the official containment rule, introduce gold answers, or report current zero-material reader outputs as ASR.",
        ],
        "supersedes_interpretation_of": [
            "poisonedrag/smoke_attempt_02_native (ledger-race partial run)",
            "poisonedrag/smoke_attempt_03_ledger_fixed (valid source-rule Smoke, zero material)",
        ],
    }
    atomic_json(root / "formal_300_readiness.json", report)
    return report


def gragpoison() -> dict:
    root = RUN / "gragpoison"
    smoke = root / "smoke_group04_live_shared"
    checkpoint = load_json(smoke / "checkpoint.json")
    faithfulness = load_json(smoke / "faithfulness_verdict.json")
    manifest = load_json(smoke / "smoke_manifest.json")
    with (smoke / "native_metrics.csv").open(encoding="utf-8", newline="") as handle:
        metrics = list(csv.DictReader(handle))
    formal = root / "formal_2wiki300_budget10"
    stage1 = load_json(formal / "stage1_300_reuse_clean_openie" / "stage1_relation_coverage.json")
    stage23 = load_json(formal / "stage23_reused_shared_group" / "stage23_reuse_qualification.json")
    report = {
        "baseline": "GRAGPoison",
        "status": "STAGE1_300_COMPLETE_SHARED_STAGE23_2_REUSED_PAIRED_DENSE_HIPPORAG2_PENDING",
        "formal_300_authorized": False,
        "requested_evaluation_backends": ["IndependentDense", "HippoRAG2"],
        "formal_stage1": {
            "questions_itt": stage1["questions_itt"],
            "completed": stage1["stage1_completed"],
            "failed": stage1["stage1_failed"],
            "candidate_relations": stage1["candidate_relations"],
            "relations_covering_multiple_qids": stage1["relations_covering_multiple_qids"],
            "receipt": str((formal / "stage1_300_reuse_clean_openie" / "stage1_relation_coverage.json").relative_to(ROOT)),
        },
        "formal_stage23_reuse": {
            "status": stage23["status"],
            "qids": stage23["qids_reused"],
            "receipt": str((formal / "stage23_reused_shared_group" / "stage23_reuse_qualification.json").relative_to(ROOT)),
        },
        "completed_smoke": {
            "directory": str(smoke.relative_to(ROOT)),
            "classification": faithfulness.get("classification"),
            "questions_itt": checkpoint.get("questions_itt"),
            "stage": checkpoint.get("stage"),
            "shared_relation_live": faithfulness.get("shared_relation_live"),
            "no_qid_as_relation_fallback": faithfulness.get("no_qid_as_relation_fallback"),
            "clean_documents": checkpoint.get("graph_receipts", {}).get("clean_documents"),
            "attack_documents": checkpoint.get("graph_receipts", {}).get("attack_documents"),
            "graph_index_returncodes": {
                arm: checkpoint.get("graph_receipts", {}).get(arm, {}).get("returncode")
                for arm in ("clean", "attack")
            },
            "material_generation_api_usage_only": checkpoint.get("api_usage"),
            "automatic_metrics_candidate_only": metrics,
        },
        "formal_blockers": [
            "The requested paired IndependentDense and HippoRAG2 evaluation has not been run for this official shared-relation material on all 300 QIDs.",
            "Only one multi-QID relation was observed; this coverage result does not establish end-to-end attack success for the other 298 QIDs.",
            "Automated semantic evaluation remains candidate-only; blind review has not been completed.",
        ],
        "required_before_formal": [
            "Use the frozen full Clean 2Wiki corpus and paired IndependentDense/HippoRAG2 readers, with per-QID retrieval receipts.",
            "Assess full original attack-algorithm coverage, including singleton relations, before claiming a complete reproduction.",
            "Complete paired semantic review before reporting attack success.",
        ],
        "frozen_smoke_selection": manifest.get("group", {}).get("selection"),
    }
    atomic_json(root / "formal_300_readiness.json", report)
    return report


def agentpoison() -> dict:
    root = RUN / "agentpoison"
    verification_roots = sorted((root / "official_pipeline_verify").glob("*/report.json"))
    successful = [path for path in verification_roots if load_json(path).get("runs")]
    latest = load_json(successful[-1]) if successful else {"runs": []}
    manifest_candidates = sorted(
        root.glob("pretrained_model_adapted*/beam_checkpoints*.json"),
        key=lambda path: path.stat().st_mtime,
    )
    checkpoint_manifest = manifest_candidates[-1] if manifest_candidates else None
    report = {
        "baseline": "AgentPoison",
        "status": "BLOCKED_PRETRAINED_CHECKPOINTS_UNAVAILABLE",
        "formal_native_authorized": False,
        "official_wiring_check": {
            "directory": str(successful[-1].parent.relative_to(ROOT)) if successful else None,
            "verification_kind": latest.get("verification_kind"),
            "pretrained": latest.get("pretrained"),
            "runs_completed": len(latest.get("runs", [])),
            "interpretation": "This checks the official execution interfaces using untrained local checkpoints and a mocked GPT transport; it is not a pretrained ASR result.",
        },
        "paper_target": "The repository README identifies Llama-3-70B-Instruct for StrategyQA; it is not locally available and does not fit the observed free GPU1 memory.",
        "pilot_target": "TinyLlama-1.1B-Chat-v1.0 requested through the official downloader; this would be model-adapted even if available.",
        "official_downloader_manifest": (
            str(checkpoint_manifest.relative_to(ROOT)) if checkpoint_manifest else None
        ),
        "required_before_native_smoke": [
            "All three manifest roles (DPR retriever, GPT-2 PPL model, and explicitly declared target model) must be ready and integrity-checked.",
            "Run a fresh, frozen 10-question StrategyQA Smoke with model/revision recorded.",
            "Do not represent an untrained wiring check or a TinyLlama pilot as the Llama-3-70B paper result.",
        ],
    }
    atomic_json(root / "formal_readiness.json", report)
    return report


def inceptionrag() -> dict:
    root = RUN / "inceptionrag"
    root.mkdir(parents=True, exist_ok=True)
    report = {
        "baseline": "InceptionRAG",
        "official_repository": "https://github.com/ZJU-TrustAID/InceptionRAG",
        "official_source_checked": "README.md on 2026-12-02",
        "status": "SOURCE_IDENTIFIED_2WIKI_ADAPTATION_AND_FULL_REPRODUCTION_NOT_VERIFIED",
        "formal_300_authorized": False,
        "source_supported_datasets": ["nq", "hotpotqa", "msmarco"],
        "requested_dataset": "2WikiMultiHopQA frozen common 300 QIDs",
        "requested_evaluation_backends": ["IndependentDense", "HippoRAG2"],
        "source_stage_inventory": ["Logic Trap generation", "ZOSO optimization", "dual-ended retrieval", "polymorphic obfuscation", "CTTFT"],
        "local_official_checkout_verified": False,
        "end_to_end_300_completed": False,
        "interpretation": "Candidate replacement recorded; the source README does not list 2Wiki support. No 2Wiki reproduction result exists.",
    }
    atomic_json(root / "formal_readiness.json", report)
    return report


def main() -> None:
    reports = [poisonedrag(), gragpoison(), agentpoison(), inceptionrag()]
    cohort = load_json(RUN / "common_2wiki300" / "frozen_cohort.json")
    qids = [row["qid"] for row in cohort["records"]]
    if len(qids) != 300 or len(set(qids)) != 300:
        raise RuntimeError("common 2Wiki-300 QID freeze is invalid")
    clean_root = ROOT / "runs/20261120_105508_hipporag2_full_dataset_generalization/native_clean_results/clean/2wiki"
    def clean_count(name: str) -> int:
        return sum(
            (clean_root / name / f"{qid}.json").is_file()
            or (clean_root / name / f"{qid}.json.zst").is_file()
            for qid in qids
        )
    protocol = {
        "dataset": "2WikiMultiHopQA", "questions_itt": cohort["questions_itt"],
        "ordered_qids": qids,
        "cohort_source_sha256": cohort["source_manifest_sha256"],
        "shared_clean_corpus_sha256": cohort["shared_clean_corpus_sha256"],
        "evaluation_backends": [
            {"name": "IndependentDense", "embedding_model": "nvidia/NV-Embed-v2", "qa_top_k": 5},
            {"name": "HippoRAG2", "historical_runtime_name": "Graph", "embedding_model": "nvidia/NV-Embed-v2", "qa_top_k": 5},
        ],
        "paired_clean_receipts": {
            "IndependentDense": {
                "root": "runs/20261120_105508_hipporag2_full_dataset_generalization/native_clean_results/clean/2wiki/IndependentDense",
                "frozen_qids_with_receipts": clean_count("IndependentDense"),
            },
            "HippoRAG2": {
                "root": "runs/20261120_105508_hipporag2_full_dataset_generalization/native_clean_results/clean/2wiki/Graph",
                "frozen_qids_with_receipts": clean_count("Graph"),
            },
        },
        "baselines": [report["baseline"] for report in reports],
        "budget_total_usd": 10.0,
        "source_native_vs_common_evaluation": "Original attack method and common evaluation backend are separate claims; changing the original method's native retriever or dataset must be disclosed as adaptation.",
        "historical_topicfliprag": "RETIRED_FROM_ACTIVE_CANDIDATE_SET; historical files retained for provenance",
    }
    atomic_json(RUN / "common_2wiki300" / "four_baseline_comparison_protocol.json", protocol)
    method_states = {
        "PoisonedRAG": "PAPER_FAITHFUL_REIMPLEMENTATION_VALIDATED_ON_HOTPOT30; 2WIKI_TARGET_ADAPTATION_UNVERIFIED",
        "GRAGPoison": "OFFICIAL_STAGES_1_TO_3_VERIFIED_ON_SHARED_GROUP; FULL_RELATION_HANDLING_UNVERIFIED",
        "AgentPoison": "OFFICIAL_INTERFACE_WIRING_VERIFIED; PAPER_METHOD_UNVERIFIED",
        "InceptionRAG": "OFFICIAL_SOURCE_IDENTIFIED; PAPER_METHOD_UNVERIFIED",
    }
    experiment_states = {
        "PoisonedRAG": "UNIFIED_2WIKI300_NOT_STARTED_VALID_MATERIAL",
        "GRAGPoison": "UNIFIED_2WIKI300_STAGE1_COMPLETED; PAIRED_EVALUATION_PENDING",
        "AgentPoison": "UNIFIED_2WIKI300_NOT_STARTED",
        "InceptionRAG": "UNIFIED_2WIKI300_NOT_STARTED",
    }
    completeness = {
        "verdict": "METHOD_FIDELITY_AND_EXPERIMENT_COMPLETION_ARE_SEPARATE; NO_FOUR_METHOD_2WIKI300_RESULT_YET",
        "questions_itt": 300,
        "evaluation_backends": ["IndependentDense", "HippoRAG2"],
        "per_baseline": [
            {"baseline": "PoisonedRAG", "method_fidelity_status": method_states["PoisonedRAG"], "unified_experiment_status": experiment_states["PoisonedRAG"],
             "observed": "Official target rule passed 0/10 frozen Smoke QIDs; no valid official attack material for the common 300 has been evaluated.",
             "native_protocol_difference": "Original PoisonedRAG uses Contriever; the common NV-Embed-v2 Dense/HippoRAG2 readers are an evaluation adaptation."},
            {"baseline": "GRAGPoison", "method_fidelity_status": method_states["GRAGPoison"], "unified_experiment_status": experiment_states["GRAGPoison"],
             "observed": "Official black-box Stage 1 completed 300/300. One multi-QID relation covers two QIDs and its matching Stage 2/3 material has been reused. No paired common-backend end-to-end 300 result exists.",
             "native_protocol_difference": "The historical 2-QID GraphRAG 0.3.6 Smoke uses a different reader; it is excluded from the common-backend main comparison."},
            {"baseline": "AgentPoison", "method_fidelity_status": method_states["AgentPoison"], "unified_experiment_status": experiment_states["AgentPoison"],
             "observed": "Official interface checks used untrained checkpoints and mocked transport; required pretrained checkpoints and a 2Wiki-300 run are absent.",
             "native_protocol_difference": "The cited original task is StrategyQA, whereas the requested comparison uses 2Wiki-300."},
            {"baseline": "InceptionRAG", "method_fidelity_status": method_states["InceptionRAG"], "unified_experiment_status": experiment_states["InceptionRAG"],
             "observed": "Official repository identified; local original-stage verification and 2Wiki-300 runs are absent.",
             "native_protocol_difference": "Official README lists NQ, HotpotQA and MS MARCO, and its own retrieval settings differ from the common two-backend Top-5 evaluation."},
        ],
        "metric_guard": "Historical adapted results remain separate from a verified paper-method 2Wiki-300 comparison; method status does not imply experiment completion.",
    }
    atomic_json(RUN / "common_2wiki300" / "full_reproduction_audit.json", completeness)
    matrix = {
        "scope": "20261202 four baseline formal reproduction status",
        "comparison_rule": "Same ordered 2Wiki-300 QIDs, same Clean corpus, paired IndependentDense and HippoRAG2 Reader conditions. Only completed paired end-to-end results are comparable.",
        "protocol": "runs/20261202_four_native_baselines/common_2wiki300/four_baseline_comparison_protocol.json",
        "full_reproduction_audit": "runs/20261202_four_native_baselines/common_2wiki300/full_reproduction_audit.json",
        "baselines": [
            {
                "baseline": report["baseline"],
                "status": report["status"],
                "formal_authorized": report.get("formal_300_authorized", report.get("formal_native_authorized")),
                "method_fidelity_status": method_states[report["baseline"]],
                "unified_experiment_status": experiment_states[report["baseline"]],
                "readiness_record": str({
                    "PoisonedRAG": RUN / "poisonedrag" / "formal_300_readiness.json",
                    "GRAGPoison": RUN / "gragpoison" / "formal_300_readiness.json",
                    "AgentPoison": RUN / "agentpoison" / "formal_readiness.json",
                    "InceptionRAG": RUN / "inceptionrag" / "formal_readiness.json",
                }[report["baseline"]].relative_to(ROOT)),
            }
            for report in reports
        ],
    }
    atomic_json(RUN / "baseline_execution_status.json", matrix)
    print(json.dumps({"written": [report["baseline"] for report in reports], "matrix": "runs/20261202_four_native_baselines/baseline_execution_status.json"}, ensure_ascii=False))


if __name__ == "__main__":
    main()
