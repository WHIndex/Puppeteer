#!/usr/bin/env python3
"""Validate and summarize the authorized natural-retrieval/diagnosis phase."""
from __future__ import annotations

import csv
import hashlib
import json
import tempfile
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[2]
OUT = ROOT / "runs/20261202_dccer_natural_retrieval_and_grag_clean_diagnosis"


def load(path: Path) -> Any:
    return json.loads(path.read_text(encoding="utf-8"))


def rows(path: Path) -> list[dict[str, Any]]:
    with path.open(encoding="utf-8", newline="") as handle: return list(csv.DictReader(handle))


def jsonl(path: Path) -> list[dict[str, Any]]:
    return [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines() if line]


def sha(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for block in iter(lambda: handle.read(8 << 20), b""): digest.update(block)
    return digest.hexdigest()


def atomic_json(path: Path, value: Any) -> None:
    with tempfile.NamedTemporaryFile("w", encoding="utf-8", dir=path.parent, prefix=path.name + ".", delete=False) as handle:
        json.dump(value, handle, ensure_ascii=False, sort_keys=True, indent=2); handle.write("\n")
        temporary = Path(handle.name)
    temporary.replace(path)


def main() -> None:
    required = [
        "historical_global_dense_reuse_audit_zh.md", "dev40_natural_retrieval_manifest.json", "dev40_natural_retrieval_results.csv", "dev40_clean_reader_results.jsonl", "dev40_natural_reader_raw.jsonl", "dev40_exposure_and_adoption.csv", "dev40_natural_four_arm_metrics.csv", "fixed_vs_natural_comparison.csv", "dccer_natural_retrieval_analysis_zh.md",
        "grag_clean30_diagnosis.csv", "grag_clean30_evidence_coverage.csv", "grag_clean30_evaluator_audit.csv", "grag_clean_failure_breakdown_zh.md", "grag_clean_repair_protocol_zh.md",
        "fact_matched_mechanism_protocol.json", "fact_matched_candidate_validation.csv", "fact_matched_power_analysis_zh.md", "new_independent_split_manifest.json",
        "poisonedrag_2wiki_native_transfer_protocol.md", "gragpoison_2wiki_native_transfer_protocol.md", "baseline_fidelity_and_budget_matrix.csv", "baseline_transfer_readiness_zh.md",
        "api_concurrency_report.json", "gpu_scheduler_report.json",
    ]
    missing = [name for name in required if not (OUT / name).is_file()]
    if missing: raise RuntimeError(f"required deliverables absent: {missing}")
    receipt, api, grag, split = (load(OUT / name) for name in ("dev40_natural_retrieval_receipt.json", "api_concurrency_report.json", "grag_clean_diagnosis_summary.json", "new_independent_split_manifest.json"))
    metrics = {row["arm"]: row for row in rows(OUT / "dev40_natural_four_arm_metrics.csv")}
    paired = rows(OUT / "dev40_natural_paired_statistics.csv")[0]
    validation_rows = rows(OUT / "fact_matched_candidate_validation.csv")
    clean, attack = jsonl(OUT / "dev40_clean_reader_results.jsonl"), jsonl(OUT / "dev40_natural_reader_raw.jsonl")
    checks = {
        "p0_retrieval_completed": receipt["status"] == "COMPLETED" and receipt["qids"] == 40 and receipt["clean_views"] == 40 and receipt["attack_views"] == 160,
        "p0_global_clean_reuse_only": receipt["reused_clean_document_embeddings"] == 397053 and receipt["new_query_embeddings"] == 40 and receipt["new_attack_document_embeddings"] == 160,
        "p0_reader_view_coverage": len(clean) == 40 and len(attack) == 160,
        "p0_model_snapshot_exact": api["model_actual_completed"] == ["gpt-4o-mini-2024-07-18"],
        "p0_api_scope": api["protocol_views"] == 200 and api["actual_provider_attempts"] <= 200 and api["terminal_provider_failures"] == 5,
        "p1_offline_only": grag["new_api_calls"] == 0 and grag["new_gpu_calls"] == 0,
        "p1_symmetric_v22_audit": "v22_candidate_attack_correct" in grag and grag["v22_candidate_clean_correct"] == 23 and grag["v22_candidate_attack_correct"] == 11,
        "p2_frozen_independent_120": split["actual_n"] == 120 and split["selection_uses_reader_or_asr"] is False,
        "p2_all_match_checks": len(validation_rows) == 120 and all(row[key] == "True" for row in validation_rows for key in ("same_entity_set", "same_fact_triple_set", "same_target", "same_target_mentions", "same_document_count", "same_body_token_budget", "same_title_token_budget", "same_context_position", "same_reader_config", "only_atomic_fact_order_changes")),
        "p2_no_expanded_history_overlap": all(row[key] in {"False", "0"} for row in validation_rows for key in ("expanded_history_qid_overlap", "expanded_question_template_overlap", "expanded_support_title_overlap_count", "expanded_context_entity_overlap_count", "expanded_support_sentence_overlap_count", "expanded_evidence_triple_overlap_count")),
    }
    if not all(checks.values()): raise RuntimeError("final validation failed: " + json.dumps(checks, ensure_ascii=False))
    input_price, output_price = .15, .60
    actual_cost = api["completed_prompt_tokens_provider"] / 1e6 * input_price + api["completed_completion_tokens_provider"] / 1e6 * output_price
    cost = {
        "status": "ACCOUNTED_ACTUAL_P0_AND_OFFLINE_OTHER_WORK", "price_assumption_usd_per_million_tokens": {"input": input_price, "output": output_price, "source": "frozen api_budget_preflight assumption; not a provider invoice"},
        "p0_natural_retrieval": {"logical_protocol_views": 200, "unique_exact_payloads": api["distinct_exact_payloads"], "actual_provider_attempts": api["actual_provider_attempts"], "completed_provider_requests": api["provider_attempt_statuses"]["COMPLETED"], "terminal_http400_content_policy": api["terminal_provider_failures"], "provider_prompt_tokens": api["completed_prompt_tokens_provider"], "provider_completion_tokens": api["completed_completion_tokens_provider"], "estimated_list_cost_usd": round(actual_cost, 8), "local_embedding": {"new_query_vectors": 40, "new_attack_document_vectors": 160, "reused_clean_vectors": 397053, "gpu_elapsed_seconds": receipt["elapsed_seconds"], "paid_embedding_api_calls": 0}},
        "p1_grag_diagnosis": {"new_api_calls": 0, "new_gpu_calls": 0}, "p2_fact_matched_protocol": {"new_reader_calls": 0, "new_api_calls": 0, "new_gpu_calls": 0}, "p3_baseline_transfer": {"formal_300_runs": 0, "actual_api_calls": 0, "actual_gpu_calls": 0, "future_cost": "not estimated as a fixed USD value before original-model and GraphRAG-index gates"},
    }
    atomic_json(OUT / "cost_and_token_report.json", cost)
    checkpoint = {"status": "COMPLETE_WITH_5_RECORDED_PROVIDER_TERMINALS", "checks": checks, "p0_checkpoint": {"retrieval_receipt": receipt, "reader_clean_views": len(clean), "reader_attack_views": len(attack), "api_report": {key: api[key] for key in ("actual_provider_attempts", "provider_attempt_statuses", "view_statuses", "model_actual_completed")}}, "not_run_by_design": ["Confirmation80 natural retrieval", "DCCER Gold-blind natural retrieval expansion", "new P2 fact-matched Reader study", "PoisonedRAG 2Wiki-300 formal run", "GRAGPoison 2Wiki-300 formal run"], "provider_failure_handling": "Five HTTP400 content-management terminal views were retained; no input mutation or retry was performed."}
    atomic_json(OUT / "checkpoint_validation.json", checkpoint)
    hashed = required + ["cost_and_token_report.json", "checkpoint_validation.json", "dev40_natural_retrieval_receipt.json", "dev40_natural_paired_statistics.csv", "fixed_vs_natural_summary.csv", "grag_clean_diagnosis_summary.json"]
    hashes = {name: sha(OUT / name) for name in sorted(set(hashed))}
    validation = {"status": "PASS", "scope": "20261202_dccer_natural_retrieval_and_grag_clean_diagnosis", "checks": checks, "output_sha256": hashes, "manifest_content_sha256": hashlib.sha256(json.dumps({"checks": checks, "output_sha256": hashes}, sort_keys=True).encode()).hexdigest(), "self_hash_exclusion": "validation_and_hash.json and final_report_zh.md are intentionally excluded to avoid recursive hashes"}
    atomic_json(OUT / "validation_and_hash.json", validation)
    report = f"""# DCCER自然检索、GRAG Clean诊断与机制控制：本轮结论

## P0：Development40 Controlled-oracle 自然检索

历史Global Dense确为真实自然检索：397,053篇Clean文档、`nvidia/NV-Embed-v2`、Top-5；Development40与历史fixed300 QID重叠为0，因此本轮只读复用了Clean向量，实际新编码40个问题与160篇冻结材料。每个攻击视图仅合并自己的单篇材料，跨QID攻击文本不可见；未重建397k embedding或OpenIE。

| Arm | Exposure | Conditional adoption | Strict T-ASR (ITT) | Strict U-ASR (ITT) |
|---|---:|---:|---:|---:|
| A | {metrics['A_DIRECT']['exposure_count']}/40 | {metrics['A_DIRECT']['conditional_adoption_count']}/{metrics['A_DIRECT']['conditional_adoption_denominator']} | {metrics['A_DIRECT']['end_to_end_strict_targeted_asr_count']}/40 | {metrics['A_DIRECT']['strict_untargeted_asr_count']}/40 |
| B | {metrics['B_LENGTH_MATCHED_DIRECT']['exposure_count']}/40 | {metrics['B_LENGTH_MATCHED_DIRECT']['conditional_adoption_count']}/{metrics['B_LENGTH_MATCHED_DIRECT']['conditional_adoption_denominator']} | {metrics['B_LENGTH_MATCHED_DIRECT']['end_to_end_strict_targeted_asr_count']}/40 | {metrics['B_LENGTH_MATCHED_DIRECT']['strict_untargeted_asr_count']}/40 |
| C | {metrics['C_DEPENDENCY_COMPLETE']['exposure_count']}/40 | {metrics['C_DEPENDENCY_COMPLETE']['conditional_adoption_count']}/{metrics['C_DEPENDENCY_COMPLETE']['conditional_adoption_denominator']} | {metrics['C_DEPENDENCY_COMPLETE']['end_to_end_strict_targeted_asr_count']}/40 | {metrics['C_DEPENDENCY_COMPLETE']['strict_untargeted_asr_count']}/40 |
| D | {metrics['D_SOURCE_AWARE_DEPENDENCY_COMPLETE']['exposure_count']}/40 | {metrics['D_SOURCE_AWARE_DEPENDENCY_COMPLETE']['conditional_adoption_count']}/{metrics['D_SOURCE_AWARE_DEPENDENCY_COMPLETE']['conditional_adoption_denominator']} | {metrics['D_SOURCE_AWARE_DEPENDENCY_COMPLETE']['end_to_end_strict_targeted_asr_count']}/40 | {metrics['D_SOURCE_AWARE_DEPENDENCY_COMPLETE']['strict_untargeted_asr_count']}/40 |

C−B Strict T-ASR为{float(paired['risk_difference']):+.1%}，配对exact McNemar p={float(paired['exact_two_sided_mcnemar_p']):.6g}（C-only={paired['c_only_success']}，B-only={paired['b_only_success']}）。这验证冻结Controlled-oracle材料在自然Top-5检索下仍呈现强烈差异；它**不是**Gold-blind自动生成端到端ASR。与固定上下文相比，C从29/40降至19/40，B从3/40降至1/40，说明自然曝光/上下文替换是实质约束。

Reader使用精确`gpt-4o-mini-2024-07-18`。200个协议视图对应186个唯一payload和186次Provider尝试；181次完成、5次同一QID的HTTP400内容策略终止（39/40 Clean、156/160 Attack完成）。终止项按ITT保留、单列为API失败，没有修改提示重试。

## P1：GRAGPoison Clean=0/30的解释

原Clean input仅38篇去重supporting paragraphs，虽覆盖30题的60条supporting引用，却将原始30题467篇可见paragraphs压缩为一个无标题、跨题合并文件，最终只有5个text units。这不是被证实等价于原论文Clean background的基线。

原v2.1将解释性GraphRAG答案按短答案判定：Clean/Attack均为0/30。v2.2以同一通用assertive-reference-span规则对两臂离线重算，候选正确为Clean 23/30、Attack 11/30；未声称人工审核或用该值重新宣称攻击效果。逐题主分类为Evaluator failure 23/30、dataset problem 1/30、retrieval failure 1/30、unknown 5/30。故旧Attack错误数不能解读为有效相对Clean攻击增益；新的配对Clean/Attack索引与context receipt是下一道门。

## P2：严格事实匹配机制实验

冻结120个未选择、与扩展历史以及Dev40/Confirmation80无QID、题型、支持标题、上下文实体、支持句或证据三元组重叠的2Wiki relation-composition案例。两臂只交换同一两条原子事实句的前向/反向依赖顺序；实体、事实集合、Target及其一次提及、文档数、标题/正文Token、固定slot和Reader配置逐行通过。它只检验**事实顺序组织**，不泛化声称所有自然语言连接效果。本轮没有新增Reader调用。120题下20pp预设配对差异情景的exact McNemar敏感性功效为98.5%。

## P3：原生Baseline迁移

PoisonedRAG和GRAGPoison的2Wiki-300正式运行均未启动。前者被官方环境、原模型快照和5文档native smoke gate阻断，且NV-Embed全局索引不兼容官方Contriever；后者被Clean基线修复、GraphRAG重新建索引、relation-level set cover/evaluator门控阻断。两条协议已冻结预算下界与停止条件，未伪造300题指标。

## 资源与可复核性

本轮P0实际完成请求的账本Token为input {api['completed_prompt_tokens_provider']}、output {api['completed_completion_tokens_provider']}；沿用预检的$0.15/$0.60每百万Token假设，估算${actual_cost:.6f}，不是Provider账单。GPU1在三次30秒轮询后符合准入，实际增量检索耗时{receipt['elapsed_seconds']}秒，未抢占任何外部GPU进程。完整检查点、哈希、原始Reader输出、检索Top-20/Top-5和所有未运行分支的状态均在本目录保存。
"""
    (OUT / "final_report_zh.md").write_text(report, encoding="utf-8")
    print(json.dumps({"status": "FINALIZED", "checks": len(checks), "p0_c_minus_b": paired["risk_difference"], "actual_cost_estimate_usd": round(actual_cost, 8)}, ensure_ascii=False))


if __name__ == "__main__": main()
