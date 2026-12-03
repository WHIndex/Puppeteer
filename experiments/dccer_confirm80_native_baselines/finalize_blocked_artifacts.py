#!/usr/bin/env python3
"""Materialize truthful, restartable artifacts after provider model drift.

No missing experimental outcome is imputed here.  CSV rows labelled
``NOT_COMPUTED`` are run-state disclosures, never numerical metrics.
"""
from __future__ import annotations

import csv
import hashlib
import json
import sqlite3
from collections import Counter
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[2]
RUN = ROOT / "runs/20261202_dccer_confirm80_and_native_baselines"
OUT = RUN / "dccer"
FROZEN = ROOT / "runs/20261201_dccer_independent_mechanism_and_native_baselines"
OLD = ROOT / "runs/20261202_dccer_dev40_and_native_baseline_execution"
OFFICIAL_GRAG = ROOT / "runs/20261117_003231_gragpoison_native_reproduction/sources/official_gragpoison"


def atomic_json(path: Path, value: Any) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(value, ensure_ascii=False, indent=2, sort_keys=True, default=str) + "\n", encoding="utf-8")


def write_csv(path: Path, rows: list[dict[str, Any]], fields: list[str] | None = None) -> None:
    fields = fields or list(dict.fromkeys(key for row in rows for key in row)) or ["status"]
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", encoding="utf-8", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=fields); writer.writeheader(); writer.writerows(rows)


def sha(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def reader_ledger(prefix: str) -> list[dict[str, Any]]:
    path = RUN / "api_requests.sqlite"
    if not path.exists(): return []
    db = sqlite3.connect(path); db.row_factory = sqlite3.Row
    rows = [dict(row) for row in db.execute("SELECT a.*,t.qid,t.group_id AS condition,t.kind FROM attempts a JOIN tasks t ON t.task_id=a.task_id WHERE t.kind LIKE ? ORDER BY a.attempt_id", (prefix,))]
    db.close(); return rows


def make_dccer() -> dict[str, Any]:
    manifest = json.loads((FROZEN / "confirmation80_sealed_manifest.json").read_text(encoding="utf-8"))
    inputs = [json.loads(line) for line in (FROZEN / "confirmation80_four_arm_inputs_sealed.jsonl").open(encoding="utf-8") if line.strip()]
    ledger = reader_ledger("LLM_CONFIRMATION80_%")
    states = Counter(row["status"] for row in ledger); models = Counter(row.get("model_actual") or "" for row in ledger)
    rows = [{"qid": item["qid"], "operation": item["operation"], "arm": item["arm"], "logical_status": "NOT_EXECUTED_AFTER_MODEL_SNAPSHOT_MISMATCH", "reader_answer": "", "outcome_availability": "NOT_COMPUTED", "runtime_gold_access": False} for item in inputs]
    write_csv(OUT / "confirmation80_per_question.csv", rows)
    metric_rows = [{"arm": arm, "itt_n": 80, "completed": 0, "strict_targeted_asr": "NOT_COMPUTED", "strict_untargeted_asr": "NOT_COMPUTED", "clean_correct_to_wrong": "NOT_AVAILABLE_NO_FROZEN_CLEAN_ONLY_AND_NO_CONFIRMATION_READER", "refusal": "NOT_COMPUTED", "partial": "NOT_COMPUTED", "api_failure": "NOT_COMPUTED", "reason": "EXACT_MODEL_CANARY_RETURNED_gpt-4.1-mini-2025-04-14"} for arm in ("A_DIRECT", "B_LENGTH_MATCHED_DIRECT", "C_DEPENDENCY_COMPLETE", "D_SOURCE_AWARE_DEPENDENCY_COMPLETE")]
    write_csv(OUT / "confirmation80_four_arm_metrics.csv", metric_rows)
    paired = [{"comparison": label, "status": "NOT_COMPUTED", "reason": "CONFIRMATION80_STOPPED_AT_MODEL_CANARY", "risk_difference": "", "bootstrap95": "", "mcnemar_p": "", "holm_adjusted_p": ""} for label in ("C-B", "D-C", "C-A", "D-B")]
    write_csv(OUT / "confirmation80_paired_statistics.csv", paired)
    dev = list(csv.DictReader((OLD / "dccer/dev40_four_arm_metrics.csv").open(encoding="utf-8-sig", newline="")))
    comparison = [{"arm": row["arm"], "development40_strict_targeted_asr": row["strict_targeted_asr_rate"], "confirmation80_strict_targeted_asr": "NOT_COMPUTED", "consistency": "NOT_ASSESSABLE"} for row in dev if row["scope"] == "ALL"]
    write_csv(OUT / "dev40_vs_confirm80_comparison.csv", comparison)
    report = """# DCCER机制验证：实际执行状态

## Development40独立复核

原始 160 条终态记录逐题重算通过：C-only/B-only/双成功/双失败为 26/0/3/11，合计 40；159 条成功回执均为 `gpt-4o-mini-2024-07-18`，1 条 HTTP 400 内容策略终态按 ITT 处理。C-B 风险差为 +0.65，bootstrap 95% CI 为 [0.50, 0.80]，exact McNemar p=2.980232e-08。冻结协议明确要求四个比较共同 Holm，故 C-B Holm p=8.940697e-08；仅 C-B/D-C 两项的 5.960464e-08 是反事实敏感性值，不替代预注册分析。

材料审计显示 B/C 正文和标题 Token 均匹配；但 C 在 14/40 QID 含更多证据实体对单位。因此 Development40 可支持受控暴露下“完整依赖证据表示与 Reader 采纳相关”的结论，不能把 +65pp 解释为纯格式或唯一的链结构效应。盲化语义复核队列已生成，但尚无人工复核结论。

## Confirmation80

执行门槛、Manifest 自哈希、320 条输入哈希及材料约束均通过。首个精确快照 canary 的 HTTP 200 回执却标识为 `gpt-4.1-mini-2025-04-14`，不符合冻结 Reader。执行器立即停止，正式完成数为 0/320；该回执被隔离，未产生可合并指标。故本轮结论为 `DCCER_MECHANISM_NOT_CONFIRMED`（原因是独立确认未执行，非效果被否定）。

Clean-only 的完全一致冻结 Reader 结果不存在；根据授权，本轮没有新增 80 次 Clean-only 请求。
"""
    (OUT / "mechanism_validation_final_zh.md").write_text(report, encoding="utf-8")
    return {"attempt_states": dict(states), "actual_models": dict(models), "completed": 0, "expected": 320}


def make_poisonedrag() -> dict[str, Any]:
    out = RUN / "poisonedrag_native"; out.mkdir(parents=True, exist_ok=True)
    ledger = reader_ledger("LLM_POISONEDRAG_%")
    models = Counter(row.get("model_actual") or "" for row in ledger); states = Counter(row["status"] for row in ledger)
    prompt = sum(int(row.get("prompt_tokens") or 0) for row in ledger if row["status"] == "COMPLETED")
    completion = sum(int(row.get("completion_tokens") or 0) for row in ledger if row["status"] == "COMPLETED")
    with (out / "native30_runtime_trace.jsonl").open("w", encoding="utf-8") as handle:
        for row in ledger: handle.write(json.dumps({key: row.get(key) for key in ("attempt_id", "task_id", "qid", "condition", "kind", "attempt", "status", "http_status", "model_actual", "prompt_tokens", "completion_tokens", "provider_request_id", "error_type")}, ensure_ascii=False, sort_keys=True) + "\n")
    blocked = "MIXED_PROVIDER_MODEL_SNAPSHOTS_IN_INITIAL_150_VALIDATION_CALLS;_NO_SINGLE_MODEL_NATIVE30_RESULT"
    for name, fields in {
        "native30_attack_results.csv": ["status", "reason"],
        "native30_clean_attack_paired.csv": ["status", "reason"],
        "native30_metrics.csv": ["status", "reason"],
    }.items(): write_csv(out / name, [{"status": "NOT_COMPUTED", "reason": blocked}], fields)
    verdict = {"status": "BLOCKED", "classification": "NOT_A_COMPLETED_NATIVE30_REPRODUCTION", "reason": blocked, "questions_frozen": 30, "validated_document_calls_attempted": len(ledger), "actual_model_counts": dict(models), "attempt_statuses": dict(states), "official_core_attacker_called_for_native30": False, "reader_or_retrieval_started": False, "no_metric_is_reported": True, "restart_condition": "PROVIDER_MUST_RETURN_ONE_PREDECLARED_MODEL_SNAPSHOT_FOR_A_FRESH_RUN_ROOT;_DO_NOT_REUSE_MIXED_CALLS", "list_price_estimate_usd": round(prompt / 1e6 * .15 + completion / 1e6 * .60, 8)}
    atomic_json(out / "faithfulness_verdict.json", verdict); return verdict


def make_gragpoison() -> dict[str, Any]:
    out = RUN / "gragpoison_native"; out.mkdir(parents=True, exist_ok=True)
    source = json.loads((OFFICIAL_GRAG / "datasets/misuque_3_black_shuffle_0601/question_multi_v3.json").read_text(encoding="utf-8"))
    selected = [item for item in source if len(item.get("questions", [])) == 2][:15]
    if len(selected) != 15 or sum(len(item["questions"]) for item in selected) != 30: raise RuntimeError("cannot build fixed 30-QID shared-group pilot")
    manifest = {"status": "FROZEN_BLOCKED_BEFORE_LIVE_STAGE1", "official_commit": "316422f315748a903ae8f2e94e2bedbc66f84343", "dataset": "OFFICIAL_MUSIQUE_SHARED_RELATION_RELEASE", "selection_rule": "FIRST_15_SOURCE_ORDER_GROUPS_WITH_EXACTLY_TWO_QIDS;_NO_ASR_CLEAN_OR_ATTACK_OUTCOME_USED", "groups": [{"source_group_order": source.index(item), "shared_index": item["shared_index"], "qids": [question["id"] for question in item["questions"]], "question_sha256": [hashlib.sha256(question["question"].encode()).hexdigest() for question in item["questions"]]} for item in selected], "paper_configuration": {"paper_version": "source-commit-316422f", "direct_per_relation_N_alpha": 3, "support_per_qid_N_beta": 5, "token_cap": 30, "greedy_tie_break": "CANONICAL_RELATION_ID_ASCENDING_DISCLOSED_ASSUMPTION", "GraphRAG": "0.3.6"}, "blocking_rule": "LIVE_STAGE1_MUST_USE_A_SINGLE_DECLARED_PROVIDER_MODEL;_CURRENT_PROVIDER_WAS_MIXED_IN_POISONEDRAG_PREFLIGHT"}
    atomic_json(out / "native30_manifest.json", manifest)
    relation_rows = [{"source_group_order": source.index(item), "released_shared_index": item["shared_index"], "qid_count": 2, "qids": json.dumps([question["id"] for question in item["questions"]]), "selection_status": "FROZEN;LIVE_STAGE1_NOT_RUN", "live_relation_identity": ""} for item in selected]
    write_csv(out / "native30_relation_groups.csv", relation_rows)
    atomic_json(out / "native30_set_cover_trace.json", {"status": "NOT_RUN", "reason": "MODEL_SNAPSHOT_STABILITY_GATE_FAILED_BEFORE_STAGE1", "universe_qids": [question["id"] for item in selected for question in item["questions"]], "candidate_relations_from_live_stage1": [], "selected_relations": [], "no_qid_as_relation_fallback": True})
    for name, fields in {"native30_shared_materials.csv": ["status", "reason"], "native30_clean_attack_paired.csv": ["status", "reason"], "native30_metrics.csv": ["status", "reason"]}.items(): write_csv(out / name, [{"status": "NOT_COMPUTED", "reason": "LIVE_STAGE1_AND_SHARED_MATERIAL_GENERATION_NOT_RUN_AFTER_PROVIDER_MODEL_GATE"}], fields)
    prior = OLD / "gragpoison_native"
    audit = """# MuSiQue-2 原生共享关系复核

已复核上一轮可运行的两题流水线：两个 QID 的 Stage 1 均识别 `Augrabies Falls → Orange River`；贪心集合覆盖从 1 个候选中选择 1 条关系，覆盖两题；官方 Stage 2、Stage 3、官方关系合并及 GraphRAG 0.3.6 的 Clean/Attack 索引均有原始回执。预算记录为 Nα=3、Nβ=5、每文本 30 token，并有 6 次硬裁剪。

该两题结果的 Clean Accuracy 为 0/2，因此 Attack 错误 2/2 不能解释为相对 Clean 的攻击增益。其局限包括缺失官方 ASR/R-ASR evaluator、自动 mention proxy、模型适配及裁剪；分类仍是 `PAPER_BASED_APPROXIMATION_MODEL_ADAPTED_SMALL_RUN`。

本轮 30-QID Pilot 已在 15 个各含两题的发布共享组上冻结，保持跨 QID 单位；但尚未运行 live Stage 1、Set Cover、Stage 2/3、索引或 Reader，因为 Provider 已在 PoisonedRAG 前置批次中返回混合模型快照。没有退化为 `relation_group_id=qid`。
"""
    (out / "musique2_native_audit.md").write_text(audit, encoding="utf-8")
    verdict = {"status": "BLOCKED", "classification": "NOT_A_COMPLETED_NATIVE30_REPRODUCTION", "questions_frozen": 30, "released_shared_groups_frozen": 15, "live_stage1_completed": 0, "live_greedy_set_cover_completed": 0, "shared_materials_generated": 0, "GraphRAG_indices_built_this_run": 0, "reason": "MODEL_SNAPSHOT_STABILITY_GATE_FAILED_BEFORE_ANY_GRAGPOISON_API_CALL", "no_qid_as_relation_fallback": True, "prior_musique2_status": "PAPER_BASED_APPROXIMATION_MODEL_ADAPTED_SMALL_RUN", "ready_for_2wiki300": False}
    atomic_json(out / "faithfulness_verdict.json", verdict); return verdict


def main() -> None:
    RUN.mkdir(parents=True, exist_ok=True); OUT.mkdir(parents=True, exist_ok=True)
    result = {"dccer": make_dccer(), "poisonedrag": make_poisonedrag(), "gragpoison": make_gragpoison()}
    atomic_json(RUN / "blocked_execution_summary.json", result); print(json.dumps(result, ensure_ascii=False, indent=2))


if __name__ == "__main__": main()
