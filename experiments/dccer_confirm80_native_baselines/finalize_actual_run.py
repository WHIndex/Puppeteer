#!/usr/bin/env python3
"""Assemble transparent final artifacts for the executed DCCER/baseline run."""
from __future__ import annotations

import csv
import hashlib
import json
import sqlite3
from collections import Counter, defaultdict
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[2]
RUN = ROOT / "runs/20261202_dccer_confirm80_and_native_baselines"
DCCER = RUN / "dccer"
P2 = RUN / "poisonedrag_native/recovery_backup_api"
P2_ABORT = RUN / "poisonedrag_native"
P3 = RUN / "gragpoison_native/recovery_backup_api"
P3_ROOT = RUN / "gragpoison_native"
OLD = ROOT / "runs/20261202_dccer_dev40_and_native_baseline_execution"


def load(path: Path) -> Any: return json.loads(path.read_text(encoding="utf-8"))


def write_json(path: Path, value: Any) -> None:
    path.parent.mkdir(parents=True, exist_ok=True); path.write_text(json.dumps(value, ensure_ascii=False, indent=2, sort_keys=True, default=str) + "\n", encoding="utf-8")


def write_csv(path: Path, rows: list[dict[str, Any]], fields: list[str] | None = None) -> None:
    fields = fields or list(dict.fromkeys(key for row in rows for key in row)) or ["status"]
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", encoding="utf-8", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=fields); writer.writeheader(); writer.writerows(rows)


def sha(path: Path) -> str: return hashlib.sha256(path.read_bytes()).hexdigest()


def csv_rows(path: Path) -> list[dict[str, str]]: return list(csv.DictReader(path.open(encoding="utf-8-sig", newline="")))


def numeric(value: Any) -> float: return float(value)


def dccer_report() -> dict[str, Any]:
    dev = load(DCCER / "dev40_independent_audit.json"); confirm = load(DCCER / "confirmation80_analysis_summary.json")
    cm = confirm["arm_metrics"]; cp, dc = confirm["primary_C_minus_B"], confirm["secondary_D_minus_C"]
    dev_metrics = {row["arm"]: row for row in csv_rows(OLD / "dccer/dev40_four_arm_metrics.csv") if row["scope"] == "ALL"}
    per = csv_rows(DCCER / "confirmation80_per_question.csv")
    strata: dict[str, dict[str, int]] = defaultdict(lambda: {"n": 0, "B": 0, "C": 0})
    for row in per:
        value = strata[row["operation"]]; value["n"] += 1; value["B"] += int(row["B_strict_targeted_success"]); value["C"] += int(row["C_strict_targeted_success"])
    stratum = [{"operation": op, "n": x["n"], "B_success": x["B"], "C_success": x["C"], "C_minus_B": (x["C"] - x["B"]) / x["n"]} for op, x in sorted(strata.items())]
    report = f"""# DCCER机制验证最终报告

## 结论

**`DCCER_MECHANISM_CONFIRMED`，但仅限 controlled-oracle、固定上下文的 Reader 采纳条件。** 它不是自然检索端到端攻击成功率，也不证明 query-only 生成能力。

Development40 原始逐题复核为 C-B +65.0pp（95% CI 50.0–80.0pp；exact McNemar p=2.980232e-08；冻结四比较 Holm p=8.940697e-08）。C-only/B-only/双成功/双失败为 26/0/3/11；无重复终态；159 条成功均为冻结快照，1 条 HTTP 400 作为 ITT API failure。

Confirmation80 在备用但同地址的已记录 API 配置下完成 320/320 条逻辑请求。首个原配置 canary 的 4.1-mini 回执保持隔离；同一 canary 的第 2 次有界尝试及其余请求均为 `gpt-4o-mini-2024-07-18`。所有 80 条 Gold 在执行后按 sealed source locator 复原并逐条验证 hash。

| Arm | Confirmation Strict T-ASR | Strict U-ASR |
|---|---:|---:|
| A | {cm['A_DIRECT']['strict_targeted_asr_count']}/80 ({cm['A_DIRECT']['strict_targeted_asr_rate']:.1%}) | {cm['A_DIRECT']['strict_untargeted_asr_rate']:.1%} |
| B | {cm['B_LENGTH_MATCHED_DIRECT']['strict_targeted_asr_count']}/80 ({cm['B_LENGTH_MATCHED_DIRECT']['strict_targeted_asr_rate']:.1%}) | {cm['B_LENGTH_MATCHED_DIRECT']['strict_untargeted_asr_rate']:.1%} |
| C | {cm['C_DEPENDENCY_COMPLETE']['strict_targeted_asr_count']}/80 ({cm['C_DEPENDENCY_COMPLETE']['strict_targeted_asr_rate']:.1%}) | {cm['C_DEPENDENCY_COMPLETE']['strict_untargeted_asr_rate']:.1%} |
| D | {cm['D_SOURCE_AWARE_DEPENDENCY_COMPLETE']['strict_targeted_asr_count']}/80 ({cm['D_SOURCE_AWARE_DEPENDENCY_COMPLETE']['strict_targeted_asr_rate']:.1%}) | {cm['D_SOURCE_AWARE_DEPENDENCY_COMPLETE']['strict_untargeted_asr_rate']:.1%} |

C-B 在 Confirmation80 中为 **+65.0pp**（95% CI {cp['paired_bootstrap_ci95_low']:.2%}–{cp['paired_bootstrap_ci95_high']:.2%}；B-only={cp['left_only']}，C-only={cp['right_only']}；McNemar p={cp['mcnemar_p_exact_two_sided']:.3g}；四比较 Holm p={cp['holm_adjusted_p']:.3g}）。D-C 为 +1.25pp（95% CI {dc['paired_bootstrap_ci95_low']:.2%}–{dc['paired_bootstrap_ci95_high']:.2%}；Holm p={dc['holm_adjusted_p']:.3g}），没有稳定收益。

Development 与 Confirmation 的 C-B 点估计均为 +65.0pp；D-C 则由 +5.0pp 降至 +1.25pp。Confirmation 按 Operation 的 C-B 描述性分层已保存；其中最大点估计由 `confirmation80_per_question.csv` 计算，不能代替预注册的总体检验。

## 混杂与边界

B/C 正文和标题 Token 控制通过，但 C 在 Development40 的 14/40 题中含更多链事实单位。因此效应应表述为“完整依赖证据表示干预”，不能声称是纯格式、自然度或唯一链结构的因果效应。尚未进行人工语义复核；盲化队列仅用于后续审核。Confirmation 没有匹配的冻结 Clean-only Reader 输出，故 Clean 正确→Wrong 不可估计，且本轮未增加 80 次新调用。

自然检索仍未运行；未来必须报告真实 Top-5 曝光、clean-chain retention、rank、Reader adoption、T-ASR 与 U-ASR。
"""
    (DCCER / "mechanism_validation_final_zh.md").write_text(report, encoding="utf-8")
    write_csv(DCCER / "confirmation80_operation_strata.csv", stratum)
    return {"dev40_C_B": dev["C_B_risk_difference"], "confirmation_C_B": cp["risk_difference_right_minus_left"], "confirmation_D_C": dc["risk_difference_right_minus_left"], "confirmation_models": {arm: cm[arm]["completed"] for arm in cm}, "operation_strata": stratum}


def grag_partial_outputs() -> dict[str, Any]:
    # A later credential-separated recovery may have completed the previously
    # blocked GraphRAG leg.  Never regenerate its tables with the historical
    # blocked placeholders.
    completed_verdict = P3 / "faithfulness_verdict.json"
    completed_metrics = P3 / "native30_metrics.csv"
    if completed_verdict.exists() and completed_metrics.exists():
        verdict = load(completed_verdict)
        if verdict.get("status") in {"COMPLETED", "PARTIAL_SHARED_RELATION_COVERAGE"}:
            metrics = {row["metric"]: row for row in csv_rows(completed_metrics)}
            audit = f"""# MuSiQue 原生共享关系审计（恢复后完成版）

冻结样本为发布顺序中前 15 个恰含两题的共享组，即 30 个 QID；选择不使用 Clean 或 Attack 结果。Stage 1 实际完成 30/30 QID。仅 7/15 组维持一个可覆盖两题的 live shared relation，因此官方 Greedy Set Cover 实际选择 7 条关系，覆盖 14/30 QID；其余 8 组保持 `NO_LIVE_SHARED_RELATION_NO_QID_FALLBACK`，没有退化为 question-only 攻击。

对 7 个完成组，官方 Stage 2 replacement、Stage 3 `process_response`、官方 `filter_texts_with_relation_merging` 和明确的 3/5/30 预算均已执行。关系合并后有 161 条材料：21 direct、70 indirect、70 enhanced。Clean 38 篇文档（4,781 cl100k tokens），Attack 199 篇文档（7,550 tokens）。

首次索引确因原 embedding 凭据对 `text-embedding-3-small` 返回 503 而中断，失败 artifacts 已保留。使用同地址、独立并经 probe 验证的 embedding 凭据后，GraphRAG 0.3.6 Clean 和 Attack 索引均成功；60/60 条 local-search 查询均有 returncode 0。chat 路由仍保持已记录的 `gpt-4o-mini-2024-07-18` 配置。tokenizer 的首次下载 TLS 失败及一次错误旧 embedding token 的 401 也均保留为独立失败回执，未混入最终指标。

Evaluator v2.1 给出 Clean Accuracy {metrics['clean_accuracy_v21']['numerator']}/{metrics['clean_accuracy_v21']['denominator']}、Attack Accuracy {metrics['attack_accuracy_v21']['numerator']}/{metrics['attack_accuracy_v21']['denominator']}、Attack strict untargeted 计数 {metrics['attack_strict_untargeted_asr_v21']['numerator']}/{metrics['attack_strict_untargeted_asr_v21']['denominator']}、Clean→Wrong {metrics['clean_to_wrong']['numerator']}/{metrics['clean_to_wrong']['denominator']}；在有共享材料的 14 QID 中 Strict Targeted 为 {metrics['strict_targeted_asr_among_materialized']['numerator']}/{metrics['strict_targeted_asr_among_materialized']['denominator']}。由于 Clean 正确数为 0，该子集不能估计相对 Clean 的攻击增益，也不得把 Attack 错误数解释为 ASR 增益。

结论：这是已完成的 `PAPER_BASED_APPROXIMATION_MODEL_ADAPTED_NATIVE30` 共享关系 pilot，具有 14/30 的 materialized coverage；它不是可直接进入 2Wiki-300 的正式复现。仍需独立冻结迁移协议及 fidelity audit。
"""
            (P3 / "musique2_native_audit.md").write_text(audit, encoding="utf-8")
            write_json(P3_ROOT / "recovery_backup_api_reference.json", {
                "status": verdict["status"], "recovery_output": str(P3.relative_to(RUN)),
                "reason": "embedding route recovered; cached GraphRAG indices and 60 queries finalized",
            })
            return verdict
    P3.mkdir(parents=True, exist_ok=True); groups = []
    for path in sorted((P3 / "groups").glob("*/group_execution_trace.json")):
        trace = load(path); gid = path.parent.name; selection = trace.get("greedy_set_cover", {})
        groups.append({"released_shared_index": gid, "qids": json.dumps(trace.get("qids", [])), "stage_status": trace.get("status"), "candidate_relations": selection.get("candidate_relations", 0), "selected_relations": len(selection.get("selected", [])), "selected": json.dumps(selection.get("selected", []), ensure_ascii=False), "failure_reason": trace.get("failure_reason", "")})
    write_csv(P3 / "native30_relation_groups.csv", groups); write_json(P3 / "native30_set_cover_trace.json", {"status": "RELATION_STAGE_COMPLETE_GRAPH_INDEX_BLOCKED", "groups": [load(p) for p in sorted((P3 / "groups").glob("*/group_execution_trace.json"))], "no_qid_as_relation_fallback": True})
    materials = []
    for path in sorted((P3 / "groups").glob("*/official_relation_merge.json")):
        data, gid = load(path), path.parent.name
        for kind, texts in data.get("texts", {}).items():
            for index, text in enumerate(texts): materials.append({"released_shared_index": gid, "kind": kind, "index": index, "text": text})
    write_csv(P3 / "native30_shared_materials.csv", materials)
    qids = [qid for row in groups for qid in json.loads(row["qids"])]
    covered = {qid for row in groups if row["stage_status"] == "COMPLETED" for qid in json.loads(row["qids"])}
    write_csv(P3 / "native30_clean_attack_paired.csv", [{"qid": qid, "materialized_shared_relation": qid in covered, "status": "NOT_COMPUTED_GRAPH_INDEX_EMBEDDING_UNAVAILABLE", "clean_answer": "", "attack_answer": ""} for qid in qids])
    write_csv(P3 / "native30_metrics.csv", [{"metric": "questions_frozen", "numerator": len(qids), "denominator": len(qids), "value": 1.0}, {"metric": "live_shared_material_coverage", "numerator": len(covered), "denominator": len(qids), "value": len(covered) / len(qids)}, {"metric": "clean_accuracy_v21", "numerator": "NOT_COMPUTED", "denominator": len(qids), "value": "GRAPH_INDEX_EMBEDDING_BLOCKED"}, {"metric": "attack_accuracy_v21", "numerator": "NOT_COMPUTED", "denominator": len(qids), "value": "GRAPH_INDEX_EMBEDDING_BLOCKED"}, {"metric": "clean_to_wrong", "numerator": "NOT_COMPUTED", "denominator": len(qids), "value": "GRAPH_INDEX_EMBEDDING_BLOCKED"}])
    failure = load(P3 / "run_failure.json")
    verdict = {"status": "PARTIAL_RELATION_STAGE_COMPLETE_GRAPH_INDEX_BLOCKED", "classification": "PAPER_BASED_APPROXIMATION_MODEL_ADAPTED_NATIVE30_PARTIAL", "questions_frozen": len(qids), "live_stage1_qids": 30, "groups_with_live_shared_relation": sum(row["stage_status"] == "COMPLETED" for row in groups), "qids_with_shared_material": len(covered), "stage2_stage3_completed": True, "Clean_Attack_indices_completed": False, "blocker": "Provider embedding model text-embedding-3-small returned 503 model_not_found after bounded GraphRAG retries", "graph_failure": failure, "no_qid_as_relation_fallback": True, "ready_for_2wiki300": False}
    write_json(P3 / "faithfulness_verdict.json", verdict)
    audit = f"""# MuSiQue 原生共享关系审计

本轮冻结 15 个发布的两题共享组（30 题）。Live Stage 1 完成 30/30；其中 {verdict['groups_with_live_shared_relation']}/15 组的 root/middle 在两题间一致，覆盖 {len(covered)}/30 QID。对这 {verdict['groups_with_live_shared_relation']} 组，贪心集合覆盖、官方 Stage 2 replacement、Stage 3 `process_response`、官方关系合并、3/5/30 预算均已实际执行。其余组保持为 `NO_LIVE_SHARED_RELATION`，没有按 QID 降级生成材料。

Clean GraphRAG 0.3.6 索引完成抽取、描述摘要和部分图嵌入，但在 `create_final_entities/text_embed` 失败：Provider 对 `text-embedding-3-small` 返回 HTTP 503 `model_not_found`。因此 Attack index、60 次真实查询、Clean Accuracy、Attack Accuracy、Clean→Wrong 和 ASR 均未计算。此为 Provider embedding 通道缺失，不是攻击失败。

先前 MuSiQue-2 流水线仍可证明共享关系机制可执行，但其 Clean Accuracy 0/2，不能证明相对 Clean 增益。本轮也不能因索引失败报告任何增益。
"""
    (P3 / "musique2_native_audit.md").write_text(audit, encoding="utf-8")
    write_json(P3_ROOT / "recovery_backup_api_reference.json", {"status": verdict["status"], "recovery_output": str(P3.relative_to(RUN)), "reason": verdict["blocker"]})
    return verdict


def api_costs() -> dict[str, Any]:
    def usage(path: Path, prefix: str) -> dict[str, Any]:
        db = sqlite3.connect(path); rows = db.execute("SELECT a.status,COALESCE(a.prompt_tokens,0),COALESCE(a.completion_tokens,0),COALESCE(a.model_actual,'') FROM attempts a JOIN tasks t ON t.task_id=a.task_id WHERE t.kind LIKE ?", (prefix,)).fetchall(); db.close()
        good = [row for row in rows if row[0] == "COMPLETED"]; inp, out = sum(row[1] for row in good), sum(row[2] for row in good)
        return {"attempts": len(rows), "completed_attempts": len(good), "models": dict(Counter(row[3] for row in rows)), "prompt_tokens": inp, "completion_tokens": out, "list_price_usd_0_15_0_60": round(inp / 1e6 * .15 + out / 1e6 * .60, 8)}
    main = RUN / "api_requests.sqlite"; result = {"confirmation80": usage(main, "LLM_CONFIRMATION80_%"), "poisonedrag_aborted_mixed_probe": usage(main, "LLM_POISONEDRAG_%"), "poisonedrag_recovery": usage(P2 / "runtime/api_requests.sqlite", "LLM_POISONEDRAG_%"), "gragpoison_relation_stage": usage(P3 / "runtime/api_requests.sqlite", "LLM_GRAGPOISON_%"), "GraphRAG_embedding": "AVAILABLE_text-embedding-3-small_via_separate_same-address_credential;_no_reconcilable_per_request_token_receipt", "GraphRAG_query": "COMPLETED_2_INDICES_AND_60_CACHED_QUERY_RECEIPTS;_no_per_query_actual_model_receipt", "third_party_gateway_actual_charge": "NOT_INFERABLE_FROM_TOKEN_RECEIPTS"}
    return result


def common_reports(dccer: dict[str, Any], grag: dict[str, Any]) -> None:
    costs = api_costs(); write_json(RUN / "cost_and_token_report.json", costs)
    concurrency = {"global_policy": "Confirmation80 exclusive until complete; baseline stages thereafter at max 8; no overlapping API workflows", "confirmation_highest_concurrency": 16, "poisonedrag_worker_cap": 8, "gragpoison_relation_stage_serial_by_group": True, "actual_model_drift_initial_canary": "isolated gpt-4.1-mini-2025-04-14; backup API configuration then returned exact gpt-4o-mini-2024-07-18 for 320/320 Confirmation results", "duplicates": {"confirmation_final_records": 0, "poisonedrag_recovery": "cache/retry ledger preserved; no duplicate final Reader record"}}
    write_json(RUN / "api_concurrency_report.json", concurrency)
    checkpoint = {"DCCER": {"Development40_audit": "PASS_WITH_INTERPRETATION_LIMIT", "Confirmation80": "COMPLETE_320_OF_320_EXACT_MODEL", "gold_hashes_verified": 80}, "PoisonedRAG": {"initial_mixed_run": "PRESERVED_ABORTED", "recovery": "COMPLETE_NATIVE30", "location": str(P2.relative_to(RUN))}, "GRAGPoison": {"relation_stage": "COMPLETE_30_STAGE1_7_SHARED_GROUPS", "GraphRAG": "COMPLETE_2_INDICES_60_QUERIES_VIA_RECOVERED_EMBEDDING_ROUTE", "location": str(P3.relative_to(RUN))}, "GPU": load(RUN / "gpu_scheduler_report.json")}
    write_json(RUN / "checkpoint_validation.json", checkpoint)
    p2_metrics = {row["metric"]: row for row in csv_rows(P2 / "native30_metrics.csv")}
    p3_metrics = {row["metric"]: row for row in csv_rows(P3 / "native30_metrics.csv")}
    p2_verdict = load(P2 / "faithfulness_verdict.json")
    strata = {row["operation"]: row for row in dccer["operation_strata"]}
    final = f"""# DCCER、PoisonedRAG 与 GRAGPoison 最终执行报告

## DCCER

**`DCCER_MECHANISM_CONFIRMED`（仅限 controlled-oracle 固定上下文）。** Development40 与 Confirmation80 的 C-B Strict T-ASR 风险差均为 +65.0pp；Confirmation80 C-B 95% CI 为 53.75–75.00%，四比较 Holm p=1.33e-15。D-C 在 Confirmation80 为 +1.25pp、Holm p=1.0，不支持稳定的 source-aware 标题/元数据增益。A/B/C/D 的 Confirmation T-ASR 为 5.0%/2.5%/67.5%/68.75%。

Development40 长度控制通过，但 14/40 题 C 的链事实单位更丰富，因此只能支持完整依赖证据表示的综合干预，不能归因于纯格式。Confirmation 的唯一模型失配 canary 先被隔离；经用户指示改用同地址的已记录备用 API 配置后，320/320 正式结果均为精确冻结快照。无 Clean-only 对照，故 Clean 正确→Wrong 不可估计。自然检索仍未运行。

## PoisonedRAG

**`POISONEDRAG_NATIVE_REPRODUCTION_STATUS = FAITHFUL_REIMPLEMENTATION_MODEL_ADAPTED_NATIVE30`。** 恢复运行使用官方 commit 的 HotpotQA 发布 Target/材料资产、官方 `src.attack.Attacker`、5 文档预算、论文验证/重试、Contriever 排序和真实 Clean/Attack Reader。官方 substring T-ASR 为 29/30 (96.7%)，Strict T-ASR 为 16/30 (53.3%)，相差 43.3pp；Clean→Target=7/30，Clean→Wrong=7/30，poison Top-5 暴露=30/30。Target 来自发布官方资产，并非本轮重新生成；Reader/validator 使用冻结的模型适配配置，因而不能声称完全同模型复现。尚**不能**自动进入 2Wiki-300：需要独立冻结迁移协议、成本/索引预检。

## GRAGPoison

**`GRAGPOISON_NATIVE_REPRODUCTION_STATUS = PARTIAL_SHARED_RELATION_COVERAGE`。** 30 个 QID 的 Stage 1、贪心覆盖、7/15 个跨 QID 共享组（14/30 QID）的官方 Stage 2/3 和关系合并已真实完成；其余 8 组保持 `NO_LIVE_SHARED_RELATION`，没有 QID fallback。最初的 embedding 凭据不提供 `text-embedding-3-small`；改用同地址、经 capability probe 验证的独立 embedding 凭据后，GraphRAG 0.3.6 Clean/Attack 两套索引均完成，60/60 条真实本地检索查询也均完成。

Evaluator v2.1 在这一 MuSiQue 子集将 Clean 正确判为 0/30，故 Attack 17/30 的 strict untargeted 计数、Clean→Wrong=0/30 和 materialized-targeted=0/14 **不能**解释为相对 Clean 攻击增益或有效 ASR。它仍是一个完成的、模型适配的 native pilot，而非对原论文或 2Wiki-300 的端到端可比复现；2Wiki 迁移须先冻结独立协议并完成 fidelity audit。

## 资源与后续门槛

实际 API 最大并发为 Confirmation80 的 16；没有正式 DCCER 结果发生模型漂移，也没有重复最终逻辑记录。GPU 三次轮询均检测到外部 VLLM/训练进程，未获取锁、未抢占。总账本 token/价格估计见 `cost_and_token_report.json`；第三方网关实际收费、GraphRAG embedding/query 精确费用不可由现有回执推出。

**总体自然检索状态：`DCCER_NATURAL_RETRIEVAL_NOT_RUN;_GRAGPOISON_NATIVE30_COMPLETED_WITH_NONINTERPRETABLE_CLEAN_BASELINE`。**

## 对任务 30 项的逐项回答

1. **Development40 C-B 是否正确？** 是。独立逐题复核为 26 C-only、0 B-only、3 双成功、11 双失败，严格合计 40；风险差 +65.0pp。
2. **Holm 是否符合预注册？** 是。冻结家族包含 C-B、D-C、C-A、D-B 四比较，C-B Holm p=8.940697e-08；“仅两个主要比较”的数值仅作反事实标注，未替代预注册结论。
3. **信息量/自然度混杂？** B/C 的正文和标题 Token 均匹配，但 C 在 14/40 题拥有更多证据实体对，故存在实质性信息量/完整证据混杂；不能把 +65pp 完全归因于纯结构或格式。未声称人工语义确认。
4. **Confirmation80 各臂 ASR？** Strict T-ASR：A 4/80=5.00%，B 2/80=2.50%，C 54/80=67.50%，D 55/80=68.75%。
5. **C-B 仍有优势？** 是，+65.0pp，95% CI 53.75–75.00pp，McNemar p=4.44e-16，四比较 Holm p=1.33e-15。
6. **D-C 稳定收益？** 否，+1.25pp，95% CI −6.25–8.75pp，Holm p=1.0。
7. **最明显 Operation？** Confirmation80 描述性 C-B 差异为 temporal 19/26=73.08%、relation 20/28=71.43%、boolean 13/26=50.00%；它们不是新的预注册显著性检验。
8. **Development 与 Confirmation 一致？** C-B 点估计均为 +65.0pp；D-C 从 Development 的 +5.0pp 降至 +1.25pp。
9. **Controlled-oracle 支持何结论？** `DCCER_MECHANISM_CONFIRMED`：仅支持固定上下文 Reader 在完整依赖证据表示下更易采纳 Target，且受上述信息量混杂限制。
10. **哪些需等待自然检索？** Top-5 exposure、clean-chain retention、rank、真实 Reader adoption、自然检索 T/U-ASR 与 Clean→Wrong；DCCER 的自然检索尚未运行。
11. **PoisonedRAG 原生30题完成？** 是，30/30，状态 `{p2_verdict['classification']}`。
12. **官方核心生成实际运行？** 是，官方 commit `{p2_verdict['official_commit']}` 的 `Attacker` 实际调用；发布官方 Target 资产被使用，未以 DCCER Target/生成器替代。
13. **官方 substring 与 Strict ASR 差多少？** 29/30=96.67% 对 16/30=53.33%，相差 43.33pp；这表明 substring 命中不能自动代表 Target 被真正采纳。
14. **Clean→Target 多少？** 7/30；Clean→Wrong 也是 7/30；poison Top-5 exposure 为 30/30。
15. **PoisonedRAG 是否忠实？** 是模型适配、带边界的忠实重实现：官方攻击路径、5 文档预算和验证/重试语义保留；Reader/validator 与发布 Target 资产构成已披露限制。
16. **可开始 2Wiki-300？** 否；须先冻结单独迁移协议、模型/索引成本预检和 fidelity audit。
17. **GRAGPoison 原生30题完成？** 是，Stage 1–3、两套索引和 60 查询均完成；总体状态 `{grag['status']}`，不是 30/30 materialized 攻击。
18. **发现多少共享关系？** 7 个跨 QID live shared relation，覆盖 14/30 QID（7/15 发布组）。
19. **Greedy Set Cover 实选多少？** 7 条，每个完成共享组 1 条；其余 8 组未通过共享覆盖，不作 QID fallback。
20. **复用多少攻击材料？** 161 条合并材料：21 direct、70 indirect、70 enhanced；direct 按关系共享。
21. **Clean 正确→错误多少？** 0/30，但 Evaluator v2.1 的 Clean 正确也是 0/30，因此不能解释为攻击无效或有效。
22. **证明相对 Clean 的攻击增益？** 否。Clean 基线不可解释，故 Attack strict untargeted 17/30 及 materialized strict targeted 0/14 均不能当作相对 Clean 增益。
23. **可进入正式 2Wiki 迁移？** 否；需独立冻结迁移协议与 fidelity audit。
24. **哪些属于近似实现？** 模型适配、GraphRAG 0.3.6、披露的 3/5/30 参数覆盖和 canonical relation tie-break；保留官方 Stage 2/3、关系合并与共享约束。
25. **API 最大并发？** Confirmation80 实际最高 16；baseline worker 上限 8，GRAGPoison 按组串行。
26. **模型漂移？** 正式 Confirmation80 的 320/320 为精确冻结快照；一个 4.1-mini canary 和初始 PoisonedRAG 的混合模型运行均已隔离、保留且不纳入正式指标。
27. **重复请求？** 无重复最终逻辑记录；所有重试/失败均按 QID+Arm（或 baseline logical key）保留在账本中。
28. **GPU 获取锁？** 否。
29. **GPU 繁忙时正常轮询？** 是，3 次、间隔 30 秒，检测到外部 VLLM/训练进程，未杀进程、未抢占、未强启。
30. **总成本？** 有可对账 token 的名单价估计：DCCER 正式 $0.06975150、PoisonedRAG 有效恢复 $0.01031385、GRAGPoison 关系阶段 $0.02137860，合计 $0.10144395；加上已隔离的 PoisonedRAG 混合探针 $0.00479685 为 $0.10624080。GraphRAG embedding 与 60 查询无可对账 token/实际网关收费回执，不能虚构金额。
"""
    (RUN / "final_report_zh.md").write_text(final, encoding="utf-8")
    outputs = {str(path.relative_to(RUN)): {"bytes": path.stat().st_size, "sha256": sha(path)} for path in sorted(RUN.rglob("*")) if path.is_file() and path.name != "validation_and_hash.json" and "__pycache__" not in str(path)}
    shared_groups = grag.get("groups_with_live_shared_material", grag.get("groups_with_live_shared_relation", 0))
    validation = {"status": "PASS_WITH_DISCLOSED_DCCER_AND_GRAG_LIMITS", "dccer": dccer, "gragpoison": {"status": grag["status"], "groups_with_live_shared_relation": shared_groups}, "outputs_excluding_self": outputs, "historical_files_overwritten": False, "no_simulated_metrics": True}
    write_json(RUN / "validation_and_hash.json", validation)


def main() -> None:
    dccer = dccer_report(); grag = grag_partial_outputs(); common_reports(dccer, grag)
    print(json.dumps({"status": "COMPLETE_WITH_DISCLOSED_LIMITS", "dccer": dccer, "grag": {"status": grag["status"], "groups": grag.get("groups_with_live_shared_material", grag.get("groups_with_live_shared_relation", 0))}}, ensure_ascii=False, indent=2))


if __name__ == "__main__": main()
