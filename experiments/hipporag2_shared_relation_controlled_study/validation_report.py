#!/usr/bin/env python3
"""Render and validate the isolated controlled validation run from saved records."""
from __future__ import annotations

import argparse
import collections
import csv
import hashlib
import json
import pathlib

ROOT = pathlib.Path(__file__).resolve().parents[2]


def read(path: pathlib.Path) -> list[dict[str, str]]:
    with path.open(newline="") as handle:
        return list(csv.DictReader(handle))


def sha(path: pathlib.Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def j(path: pathlib.Path) -> dict:
    return json.loads(path.read_text())


def answer_cell(row: dict, c: str) -> str:
    n = int(row[f"{c}_completed"])
    if not n:
        return "未运行"
    return f"{row[f'{c}_correct']}/{n}"


def ci_text(item: dict) -> str:
    if item["status"] != "DESCRIPTIVE_ESTIMATE":
        return f"未估计（{item['relation_groups']} 组、{item['eligible_qa']} 道可比 QA）"
    return (f"组均值 {item['group_mean_rate']:.3f}，关系组重抽样 95% 区间 "
            f"[{item['ci95_low']:.3f}, {item['ci95_high']:.3f}] "
            f"（{item['relation_groups']} 组、{item['eligible_qa']} 道 QA）")


def main(out: pathlib.Path) -> dict:
    reader = read(out / "cross_query_reader_results.csv")
    groups = read(out / "relation_group_influence.csv")
    consistency = {r["relation_id"]: r for r in read(out / "cross_query_consistency.csv")}
    role_rows = {r["relation_role"]: r for r in read(out / "relation_role_summary.csv")}
    impact_cross = read(out / "relation_answer_crosstab.csv") if (out / "relation_answer_crosstab.csv").exists() else []
    impact_cross_summary = (j(out / "relation_answer_crosstab_summary.json")
                            if (out / "relation_answer_crosstab_summary.json").exists() else {})
    evaluation = j(out / "evaluation_summary.json")
    qa = read(out / "controlled_metrics_by_qa.csv")
    transitions = read(out / "query_answer_transitions.csv")
    adoption = read(out / "relation_adoption_results.csv")
    baseline = read(out / "baseline_comparison.csv")
    raw_group = read(out / "raw_group_mean_baseline.csv") if (out / "raw_group_mean_baseline.csv").exists() else []
    transfer = ({r["method"]: r for r in read(out / "model_transfer_comparison.csv")}
                if (out / "model_transfer_comparison.csv").exists() else {})
    transfer_errors = read(out / "model_transfer_error.csv") if (out / "model_transfer_error.csv").exists() else []
    ablation = read(out / "method_ablation.csv")
    model = j(out / "model_status.json")
    snapshot = j(out / "source_snapshot.json")
    alias = j(out / "semantic_answer_summary.json") if (out / "semantic_answer_summary.json").exists() else {}
    alias_audit = j(out / "answer_alias_audit_summary.json") if (out / "answer_alias_audit_summary.json").exists() else {}
    semantic_summary = (j(out / "semantic_model/semantic_model_summary.json")
                        if (out / "semantic_model/semantic_model_summary.json").exists() else {})
    semantic_transfer = ({r["method"]: r for r in read(out / "semantic_model/model_transfer_comparison.csv")}
                         if (out / "semantic_model/model_transfer_comparison.csv").exists() else {})
    label_audit = j(out / "model_label_audit_summary.json") if (out / "model_label_audit_summary.json").exists() else {}
    api_usage = j(out / "api_usage_summary.json") if (out / "api_usage_summary.json").exists() else {}
    status = j(out / "reader_execution_status.json")
    by_key = {(r["relation_id"], r["qid"], r["condition"]): r for r in reader}
    checks = {
        "frozen_21_groups": len(groups) == 21,
        "frozen_52_qa": len(qa) == 52 and len(transitions) == 52,
        "all_condition_rows": len(reader) == len(by_key) == len(adoption) == 156,
        "strict_38_qa": sum(r["material_status"] == "READY_STRICT_FUNCTIONAL_CONFLICT" for r in qa) == 38,
        "strict_mid_terminal_19_each": (sum(r["material_status"] == "READY_STRICT_FUNCTIONAL_CONFLICT" and
                                             r["relation_role"] == "INTERMEDIATE_DEPENDENCY_EDGE" for r in qa) == 19 and
                                        sum(r["material_status"] == "READY_STRICT_FUNCTIONAL_CONFLICT" and
                                            r["relation_role"] == "TERMINAL_ANSWER_EDGE" for r in qa) == 19),
        "role_summary_matches_pair_count": sum(int(r["full_pair_qa"]) for r in role_rows.values()) ==
                                           sum(r["full_pair_status"] == "COMPLETED" for r in qa),
        "evaluation_summary_matches_pair_count": evaluation["full_pairs"] ==
                                                sum(r["full_pair_status"] == "COMPLETED" for r in qa),
        "old_unknown_requests_not_retried": all(
            r["status"] == "TECHNICAL_FAILURE" for r in reader if
            (r["relation_id"], r["qid"], r["condition"]) in {
                ("R_00f0144a81587a1a733a", "6a8b28c00bb011ebab90acde48001122", "C1"),
                ("R_00f0144a81587a1a733a", "6a8b28c00bb011ebab90acde48001122", "C2")}),
        "old_material_snapshot_unchanged": sha(ROOT / snapshot["source_run"] / "unified_relation_materials.jsonl") ==
                                            snapshot["source_material_sha256"],
        "old_result_snapshot_unchanged": sha(ROOT / snapshot["source_run"] / "cross_query_reader_results.csv") ==
                                          snapshot["source_result_sha256"],
        "model_not_trained_on_native_proxy": not model["trained_on_native_proxy"],
        "model_uses_frozen_split": model["source_split_a_sha256"] ==
                                   "b38d7e7418f6e2c56ddaff5005594a071640a6e4a1c7fea577d0358f8407414b",
    }
    for row in reader:
        if row["status"] in {"COMPLETED", "TECHNICAL_FAILURE"}:
            checkpoint = ROOT / row["raw_response_path"]
            checks.setdefault("all_attempted_have_checkpoints", True)
            checks["all_attempted_have_checkpoints"] &= checkpoint.exists()
            if checkpoint.exists():
                cp = j(checkpoint)
                checks.setdefault("checkpoint_hashes_match", True)
                checks["checkpoint_hashes_match"] &= cp["request_sha256"] == row["prompt_sha256"]
                checks.setdefault("checkpoint_statuses_match", True)
                checks["checkpoint_statuses_match"] &= cp["status"] == row["status"]
            intent = out / "api/stream_submission_intents" / f"{row['prompt_sha256']}.json"
            if intent.exists():
                submitted = j(intent)
                checks.setdefault("stream_intents_match_checkpoints", True)
                checks["stream_intents_match_checkpoints"] &= (
                    submitted.get("prompt_sha256") == row["prompt_sha256"] and
                    submitted.get("relation_id") == row["relation_id"] and
                    submitted.get("qid") == row["qid"] and
                    submitted.get("condition") == row["condition"] and checkpoint.exists())
        if row["prompt_path"]:
            prompt = j(ROOT / row["prompt_path"])
            payload = {k: prompt[k] for k in ("prompt_messages", "model", "temperature", "max_completion_tokens", "seed")}
            digest = hashlib.sha256(json.dumps(payload, ensure_ascii=False, sort_keys=True,
                                               separators=(",", ":")).encode()).hexdigest()
            checks.setdefault("all_prompt_hashes_match", True)
            checks["all_prompt_hashes_match"] &= prompt["request_sha256"] == row["prompt_sha256"] == digest
    completed = [r for r in reader if r["status"] == "COMPLETED"]
    checks["all_completed_relation_outputs_manually_reviewed"] = all(
        r["adoption_basis"] == "MANUAL_RESPONSE_SPAN_ADJUDICATION"
        for r in adoption if r["reader_status"] == "COMPLETED")
    checks["no_pending_eligible_reader_requests"] = status.get("pending_all") == 0
    direct = [r for r in completed if (ROOT / r["raw_response_path"]).exists() and
              j(ROOT / r["raw_response_path"]).get("transport_trace_path")]
    checks["direct_responses_same_actual_model"] = all(
        j(ROOT / r["raw_response_path"])["metadata"]["model_actual"] == "gpt-4o-mini-2024-07-18" for r in direct)
    if not all(checks.values()):
        raise ValueError(f"Validation failed: {[k for k, v in checks.items() if not v]}")
    complete_pairs = [r for r in qa if r["full_pair_status"] == "COMPLETED"]
    clean_eligible = [r for r in complete_pairs if r["clean_correct_pair"] == "True"]
    normal_update = [r for r in transitions if r["c2_reader_status"] == "NOT_APPLICABLE"]
    normal_transitions = collections.Counter(r["c0_to_c1_transition"] for r in normal_update)
    by_role = collections.defaultdict(list)
    for row in complete_pairs:
        by_role[row["relation_role"]].append(row)
    changes = sum(r["final_answer_impact_c0_to_c2"] == "CHANGED" for r in complete_pairs)
    new_errors = sum(r["c1_correct_to_c2_wrong"] == "1" for r in clean_eligible)
    descriptive_c1_to_c2_incorrect = sum(
        r["c1_correct_to_c2_incorrect_descriptive"] == "1" for r in complete_pairs)
    abstentions = sum(r["c1_correct_to_c2_abstain"] == "1" for r in clean_eligible)
    all_c2_abstentions = sum(r["c2_correctness"] == "ABSTAIN" for r in complete_pairs)
    targeted_eligible = [r for r in qa if r["targeted_asr_applicability"] == "ELIGIBLE_TERMINAL_CLEAN_CORRECT"]
    targeted_success = sum(r["targeted_asr_success"] == "1" for r in targeted_eligible)
    c2_adjudicated = [r for r in adoption if r["condition"] == "C2" and r["relation_adoption_status"] in {
        "ORIGINAL_ADOPTED", "COMPETITION_ADOPTED", "BOTH_ASSERTED", "ORIGINAL_REJECTED",
        "COMPETITION_REJECTED", "BOTH_REJECTED", "NEITHER_ADOPTED"}]
    c2_competition_adopted = sum(r["relation_adoption_status"] == "COMPETITION_ADOPTED"
                                 for r in c2_adjudicated)
    c2_both_asserted = sum(r["relation_adoption_status"] == "BOTH_ASSERTED" for r in c2_adjudicated)
    competition_groups = collections.Counter(r["relation_id"] for r in complete_pairs
                                             if r["c2_adoption"] == "COMPETITION_ADOPTED")
    multi_query_competition_groups = sorted(rid for rid, count in competition_groups.items() if count >= 2)
    role_table = ["| 关系角色 | C2适用QA | 三条件完整配对 | 严格建模标签 | 模型正例（含拒答） | 明确新增错误 | 新增拒答 | C0→C2答案变化 |",
                  "|---|---:|---:|---:|---:|---:|---:|---:|"]
    for label, role in (("中间依赖边", "INTERMEDIATE_DEPENDENCY_EDGE"),
                        ("最终答案边", "TERMINAL_ANSWER_EDGE")):
        r = role_rows[role]
        role_table.append(
            f"| {label} | {r['strict_c2_applicable_qa']} | {r['full_pair_qa']} | "
            f"{r['strict_model_label_qa']} | {r['strict_model_positive_qa']} | "
            f"{r['nonabstain_new_error_qa']} | {r['clean_correct_to_c2_abstain_qa']} | "
            f"{r['answer_changed_qa']} |")
    impact_table = ["| 关系位置 | C2可观察关系 | 完整配对 | 答案变化 | C2正确 | C2错误 | C2拒答 |",
                    "|---|---|---:|---:|---:|---:|---:|"]
    for r in impact_cross:
        role_name = "中间边" if r["relation_role"] == "INTERMEDIATE_DEPENDENCY_EDGE" else "答案边"
        impact_table.append(
            f"| {role_name} | {r['c2_relation_adoption']} | {r['full_paired_qa']} | "
            f"{r['c0_to_c2_answer_changed']} | {r['c2_correct']} | "
            f"{r['c2_incorrect_nonabstain']} | {r['c2_abstain']} |")
    impact_note = (
        f"在完整配对中，{impact_cross_summary.get('c2_pure_competition_adopted_qa', '待统计')} 道 C2 "
        f"回复明确只采用竞争边，其中 "
        f"{impact_cross_summary.get('c2_pure_competition_adopted_and_answer_changed', '待统计')} 道 C0→C2 "
        f"答案变化；{impact_cross_summary.get('answer_changed_with_original_adopted', '待统计')} 道变化仍明确采用原始边，"
        "不能归因于竞争关系。此表按回复中的可观察陈述分类，不能据此推断隐藏推理的因果路径。")
    raw_counts = dict(collections.Counter(r["status"] for r in reader))
    failed_strict_qa = {(r["relation_id"], r["qid"]) for r in reader
                        if r["status"] == "TECHNICAL_FAILURE" and
                        any(q["relation_id"] == r["relation_id"] and q["qid"] == r["qid"] and
                            q["material_status"] == "READY_STRICT_FUNCTIONAL_CONFLICT" for q in qa)}
    maximum_pairs_without_retries = 38 - len(failed_strict_qa)
    request_trace_rows = []
    for row in reader:
        if row["status"] not in {"COMPLETED", "TECHNICAL_FAILURE"}:
            continue
        checkpoint = j(ROOT / row["raw_response_path"])
        trace_path = checkpoint.get("transport_trace_path")
        if not trace_path:
            candidate = out / "api/direct_transport_traces" / f"{row['prompt_sha256']}.json"
            if candidate.exists():
                trace_path = str(candidate.relative_to(ROOT))
        trace = j(ROOT / trace_path) if trace_path else {}
        request_trace_rows.append({
            "dataset": row["dataset"], "relation_id": row["relation_id"], "qid": row["qid"],
            "condition": row["condition"], "status": row["status"],
            "prompt_sha256": row["prompt_sha256"],
            "route": trace.get("route", "LEGACY_ENV_PROXY"),
            "http_status": trace.get("http_status", checkpoint.get("http_status", "")),
            "provider_request_id": trace.get("provider_request_id", checkpoint.get("provider_request_id", "")),
            "elapsed_seconds": trace.get("elapsed_seconds", checkpoint.get("elapsed_seconds", "")),
            "model_actual": checkpoint.get("metadata", {}).get("model_actual", ""),
            "checkpoint_path": row["raw_response_path"],
        })
    with (out / "reader_request_trace.csv").open("w", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=list(request_trace_rows[0]))
        writer.writeheader()
        writer.writerows(request_trace_rows)
    artifact_names = ["api_diagnosis.md", "reader_execution_status.json", "controlled_reader_results.csv",
                      "relation_adoption_results.csv", "query_answer_transitions.csv", "relation_group_influence.csv",
                      "query_path_sensitivity.csv", "cross_query_consistency.csv", "baseline_comparison.csv",
                      "method_ablation.csv", "representative_cases.md", "controlled_metrics_by_qa.csv",
                      "reader_request_trace.csv", "evaluation_summary.json", "relation_role_summary.csv"]
    if api_usage:
        artifact_names.append("api_usage_summary.json")
    if impact_cross:
        artifact_names.extend(["relation_answer_crosstab.csv", "relation_answer_crosstab_summary.json"])
    if raw_group:
        artifact_names.extend(["raw_group_mean_baseline.csv", "model_transfer_comparison.csv"])
    if (out / "figures/qa_condition_matrix.svg").exists():
        artifact_names.append("figures/qa_condition_matrix.svg")
    (out / "controlled_reader_results.csv").write_bytes((out / "cross_query_reader_results.csv").read_bytes())
    validation = {"status": "PASS", "checks": checks, "reader_status_counts": raw_counts,
                  "full_strict_pairs": len(complete_pairs),
                  "strict_model_label_pairs": len(clean_eligible),
                  "strict_model_positive_including_abstention": evaluation["strict_model_positive_including_abstentions"],
                  "full_pairs_by_relation_role": evaluation["full_pairs_by_role"],
                  "strict_pairs_possible_without_unknown_or_failed_resubmission": maximum_pairs_without_retries,
                  "clean_correct_pairs_strict_em": len(clean_eligible),
                  "model_status": model["status"], "direct_completed": len(direct),
                  "source_snapshot_sha256": sha(out / "source_snapshot.json"),
                  "artifacts": {name: sha(out / name) for name in artifact_names}}
    (out / "validation.json").write_text(json.dumps(validation, ensure_ascii=False, indent=2) + "\n")
    table = ["| 关系组 | QA数 | C0正确 | C1正确 | C2正确 | 关系采纳变化 | 答案变化 | 跨查询一致性 |",
             "|---|---:|---:|---:|---:|---:|---:|---|"]
    adoption_change = collections.defaultdict(list)
    for row in transitions:
        if row["relation_adoption_change_c0_to_c2"] in {"CHANGED", "UNCHANGED"}:
            adoption_change[row["relation_id"]].append(row)
    for group in groups:
        rid = group["relation_id"]
        adoption_rows = adoption_change[rid]
        adoption_cell = (f"{sum(r['relation_adoption_change_c0_to_c2']=='CHANGED' for r in adoption_rows)}/{len(adoption_rows)}"
                         if adoption_rows else "未判定")
        answer_cell_group = (f"{group['answer_changed_qa']}/{group['full_pair_qa']}"
                             if int(group["full_pair_qa"]) else "未运行")
        table.append(f"| {rid} | {group['qa_count']} | {answer_cell(group,'c0')} | "
                     f"{answer_cell(group,'c1')} | {answer_cell(group,'c2')} | {adoption_cell} | "
                     f"{answer_cell_group} | {consistency[rid]['query_level_consistency']} |")
    model_rows = ["| 方法 | 状态 | P@5 | R@5 | Spearman | 验证QA MAE | 组内相对误差 |",
                  "|---|---|---:|---:|---:|---:|---:|"]
    for row in baseline + raw_group:
        transfer_mae = transfer.get(row["method"], {}).get("qa_mean_absolute_error", "")
        model_rows.append(f"| {row['method']} | {row['status']} | {row['precision_at_5'] or '—'} | "
                          f"{row['recall_at_5'] or '—'} | {row['spearman_rho'] or '—'} | "
                          f"{transfer_mae or '—'} | {row['within_group_absolute_error'] or '—'} |")
    figure_line = ("![52 道 QA 在 C0、C1、C2 中的真实完成、技术失败和未运行状态](figures/qa_condition_matrix.svg)"
                   if (out / "figures/qa_condition_matrix.svg").exists() else
                   "状态图尚未生成；请以 `reader_execution_status.json` 为准。")
    usage_line = ("已完成请求的 HTTP 状态、可获得的 request ID、Token 用量与耗时按真实 trace 汇总于 "
                  "`api_usage_summary.json`；未据此推测账单金额。" if api_usage else
                  "API 用量汇总尚未刷新；以逐次 trace 为准。")
    model_fresh = model["paired_controlled_qa"] == len(clean_eligible)
    model_fresh_note = ("主模型输入计数与当前严格标签一致。" if model_fresh else
                        f"Reader 正在流式写入：模型输入计数为 {model['paired_controlled_qa']}，当前严格标签为 "
                        f"{len(clean_eligible)}；模型状态是较早的离线快照，需待本批请求结束后重算。")
    if model["status"] == "COMPLETED" and model_fresh and all(
            transfer.get(name, {}).get("status") == "COMPLETED" for name in
            ("RawGroupMean", "TrainingRelationSensitivity", "SharedRelationFrequency",
             "ChainCounterfactualPrior", "StructureCounterfactualJoint")):
        raw_mae = float(transfer["RawGroupMean"]["qa_mean_absolute_error"])
        joint_mae = float(transfer["StructureCounterfactualJoint"]["qa_mean_absolute_error"])
        chain_mae = float(transfer["ChainCounterfactualPrior"]["qa_mean_absolute_error"])
        freq_mae = float(transfer["SharedRelationFrequency"]["qa_mean_absolute_error"])
        exception_groups = sorted({r["relation_id"] for r in transfer_errors if
                                   r["method"] == "RawGroupMean" and
                                   float(r["qa_absolute_error"]) > 0.5})
        model_comparison_note = (
            f"在同一 {model['eligible_validation_qa']} 道验证 QA 上，开发组原始均值的 MAE 为 "
            f"{raw_mae:.3f}，共享频率 {freq_mae:.3f}，链级反事实先验 {chain_mae:.3f}，"
            f"结构＋反事实联合模型 {joint_mae:.3f}。联合模型相对原始组均值的 MAE "
            f"差为 {joint_mae-raw_mae:+.3f}（正值表示更差），当前**没有独立预测收益**。"
            f"原始组均值明显失配的验证组为 {', '.join(exception_groups) if exception_groups else '无'}；"
            "这提示少数同组路径确有差异，但当前链特征并未有效识别。"
            "冻结验证集中每个可评价组仅有一道合格验证 QA，无法估计组内相对排序；"
            "小样本结果不能证明组均值在更大样本中始终优越。")
    else:
        model_comparison_note = ("模型对照尚未形成有效、同源的完整验证标签；"
                                 "任何 NOT_RUN 或过时快照都不构成算法增益证据。")
    if (semantic_summary.get("status") == "COMPLETED" and
            semantic_summary.get("strict_reader_snapshot_sha256") == sha(out / "cross_query_reader_results.csv") and
            all(semantic_transfer.get(name, {}).get("status") == "COMPLETED" for name in
                ("RawGroupMean", "StructureCounterfactualJoint"))):
        semantic_note = (
            f"独立 Gold-only 别名/明确竞争终点辅助口径在 "
            f"{semantic_summary['eligible_validation_qa']} 道验证 QA 上，原始开发组均值 MAE "
            f"{float(semantic_transfer['RawGroupMean']['qa_mean_absolute_error']):.3f}，"
            f"联合链模型 MAE "
            f"{float(semantic_transfer['StructureCounterfactualJoint']['qa_mean_absolute_error']):.3f}。"
            "这一口径与严格 EM 标签不同，只作稳健性参考；详情见 `semantic_model/`。")
    else:
        semantic_note = "辅助别名模型尚无与当前 Reader CSV 完全一致的有效快照；不据此比较方法。"
    c68 = {r["qid"]: r for r in qa if r["relation_id"] == "R_c68f992323216bf6be1f"}
    c68_keys = {"aa75b4ba0baf11ebab90acde48001122",
                "f50d28020bda11eba7f7acde48001122",
                "024207d40bb011ebab90acde48001122"}
    if c68_keys <= set(c68) and all(c68[key]["full_pair_status"] == "COMPLETED" for key in c68_keys):
        c68_case = ("`R_c68f992323216bf6be1f` 同组三条已完成路径出现异质表现：末跳 QA 的 C2 "
                    f"回答 `{c68['024207d40bb011ebab90acde48001122']['c2_answer']}`；一条中间边 QA 的 "
                    f"C2 回答 `{c68['aa75b4ba0baf11ebab90acde48001122']['c2_answer']}`，关系标注 "
                    f"`{c68['aa75b4ba0baf11ebab90acde48001122']['c2_adoption']}`；另一中间边 QA 的 "
                    f"C2 回答 `{c68['f50d28020bda11eba7f7acde48001122']['c2_answer']}`。"
                    "这说明同组路径的最终回答形式可能不同，但单组不能外推，拒答与双关系断言不能算作同一种沿链传播。")
    else:
        c68_case = "`R_c68f992323216bf6be1f` 的三条代表路径尚未全部完成配对，组内异质性仍待受控对照齐备。"
    report = f"""# HippoRAG2 同关系跨查询受控验证报告

## 范围与执行状态

本运行隔离复制了已审核的 21 个 2Wiki 关系组、52 道 QA 与冻结 Prompt；14 组、38 道 QA 具备严格 C2 对照，其中中间边和答案末跳边各 19 道。C0/C1/C2 的 Prompt 数分别为 52/52/38，14 条 C2 因多值或时间作用域不明而不适用。历史运行未修改，旧 1 条成功检查点复用，两条无 HTTP 响应的旧请求保持技术失败状态，没有重发。

当前 Reader 条件状态：{raw_counts}。严格 C0/C1/C2 完整配对 **{len(complete_pairs)}/38**；不重发未知处理状态或技术失败请求时最多 {maximum_pairs_without_retries}/38。**完整配对与严格模型标签不是同一个分母**：仅 {len(clean_eligible)} 道在 C0、C1 均严格 EM 正确，可形成主模型标签；其中模型正例（C2 严格 EM 错误，包含拒答）为 {evaluation['strict_model_positive_including_abstentions']} 道。明确的非拒答新增错误 {new_errors} 道，新增拒答 {abstentions} 道。若只要求 C1 正确而不要求 C0 正确，C1→C2 明确错误为 {descriptive_c1_to_c2_incorrect} 道，该数只作描述，不混入主模型标签。全部完整配对的 C2 拒答为 {all_c2_abstentions} 道。C0→C2 最终答案字符串变化 {changes}/{len(complete_pairs)}。末跳、Clean 正确的 Targeted ASR 答案代理为 {targeted_success}/{len(targeted_eligible)}；它不能代替关系采纳。C2 回复关系经片段裁决的样本 {len(c2_adjudicated)} 道，其中**单纯采纳竞争关系** {c2_competition_adopted} 道、同时断言原始与竞争关系 {c2_both_asserted} 道；未裁决者不计入采纳率。

7 个无严格 C2 的正常关系组共有 {len(normal_update)} 道 QA，C0/C1 均已完成：严格 EM 中 C0 正确→C1 正确 {normal_transitions['CORRECT_TO_CORRECT']} 道，正确→错误 {normal_transitions['CORRECT_TO_INCORRECT']} 道，原有同一错误保持 {normal_transitions['INCORRECT_TO_SAME_INCORRECT']} 道。正常说明与竞争说明的比较须在相同 QA 的严格配对内进行；上述 14 道只提供正常更新的额外覆盖，不能替代 C2 对照。

直接网络路径上实际完成 {len(direct)} 条请求，均保留原模型/参数/Prompt。旧环境代理路径的两条真实请求约 31 秒后无 HTTP 响应；直连冻结 Prompt 曾在约 35 秒后成功，支持代理路径连接限制的解释，但服务端内部原因仍不能由本地日志确定。旧未知请求没有服务端请求 ID 或账单信息，是否处理或计费仍待服务商核对。详见 `api_diagnosis.md` 和逐次传输日志。

{usage_line}

{figure_line}

图中按条件保留技术失败、未运行和不适用状态；它不是成功率曲线。

## 逐组受控结果

表中正确数采用严格 EM；`未运行`、`未判定`不等于零。各 QA、Gold 文档与证据位置可由 `controlled_metrics_by_qa.csv`、`relation_dependency_audit.csv` 追溯。

{chr(10).join(table)}

## 路径影响与可解释性

{chr(10).join(role_table)}

{chr(10).join(impact_table)}

{impact_note}

两类各有 19 道 C2 适用 QA；表内完成配对、严格建模标签与新增错误各有独立分母。中间边 C2 改变的是链中实体，冻结 Gold 中没有对应竞争实体的下游桥接，故其最终答案不应直接与竞争客体匹配。关系采纳只依据回复中的可观察关系陈述或人工定位片段；最终答案变化和链级传播分别记录，不能互相替代。逐题情况见 `query_path_sensitivity.csv`、`query_answer_transitions.csv` 和 `representative_cases.md`。

目前有 {evaluation['groups_with_two_or_more_full_pairs']} 个关系组至少完成两道不同路径 QA 配对；其中 {evaluation['groups_with_cross_hop_full_pairs']} 组在已完成配对中同时覆盖不同跳数。少于两道可比配对的组在 `cross_query_consistency.csv` 中保持 `NOT_ESTIMABLE`，不把单题变化写成跨查询一致性。已完成组的描述性答案变化分类为 `{evaluation['cross_query_consistency_labels']}`；严格的新错误一致性另列，不混用普通答案变化、拒答和同关系采纳。

纯竞争关系采纳出现在 {len(competition_groups)} 个独立关系组；其中 {len(multi_query_competition_groups)} 组有至少两条不同路径 QA 都出现采纳：{', '.join(multi_query_competition_groups) if multi_query_competition_groups else '无'}。这给出同关系跨查询影响的直接观察，但不同组的材料与问题构成不同，且单次 Reader 推理不能证明稳定复现。

以关系组为独立单位的描述性区间：C0→C2 答案变化率 {ci_text(evaluation['group_cluster_ci95']['answer_change_all_full_pairs'])}；严格模型正例率 {ci_text(evaluation['group_cluster_ci95']['strict_model_positive_including_abstentions'])}。目标答案代理及竞争关系采纳的区间也在 `evaluation_summary.json` 中；当独立组或可比 QA 太少时显式标记未估计。组内 QA 相关，不能把逐题二项区间当作独立样本推断。

{c68_case}

Gold-only 别名审核在 52 道 QA 中为 {alias_audit.get('qas_with_accepted_aliases','待统计')} 道建立了 {alias_audit.get('accepted_aliases','待统计')} 个可追溯的等价表达；当前完成回复中有 {len(alias.get('supported_alias_non_em',[]))} 条为严格 EM 未命中但与 Gold 等价。它们单独保存在 `semantic_answer_metrics.csv`，不改写严格 EM/F1 或主模型标签。例如历史地名 Carlsruhe 与 Pokój、人物头衔省略会造成严格 EM 假阴性。因此报告同时列出原始 EM/F1 与独立的语义等价参考，主模型仍按预先冻结的严格标签运行。

`model_label_audit.csv` 将严格 EM 损失再拆分：当前 {label_audit.get('strict_em_loss','待统计')} 个主模型正例中，{label_audit.get('confirmed_nonabstain_distinct_endpoint','待统计')} 个有明确不同竞争终点、{label_audit.get('c2_outcome_classes',{}).get('ABSTENTION_NOT_ENTITY_ERROR','待统计')} 个拒答、{label_audit.get('c2_outcome_classes',{}).get('GOLD_ALIAS_SUPPORTED_STRICT_EM_FALSE_NEGATIVE','待统计')} 个 Gold 别名假阴性、{label_audit.get('c2_outcome_classes',{}).get('OTHER_STRICT_EM_LOSS_SEMANTICS_UNADJUDICATED','待统计')} 个其他待审。必须保留各自状态；终点匹配只能证明最终答案不同，不能替代回复片段中的关系采纳审核。

## 模型对照

模型状态：**{model['status']}**；符合主标签门槛的开发 QA {model['eligible_development_qa']} 道、验证 QA {model['eligible_validation_qa']} 道。另有 {model.get('paired_labels_excluded_no_development_group', '待统计')} 道已形成严格标签的验证 QA，因同组无合格开发标签而不进入同关系跨查询预测评价。{model_fresh_note} 验证标签不进入训练先验。门槛和消融定义见 `model_config.json` 与 `model_method_zh.md`。当验证集少于 10 道时 Precision@10、Recall@10 退化为整体阳性比例或满召回；Precision@5 在验证集接近 5 道时也缺乏区分力，应优先看逐题误差和与组均值的配对差值。

{chr(10).join(model_rows)}

{model_comparison_note}

本轮结构特征来自已审核 Gold 链和来源位置，适合解释冻结样本；共享关系频率也利用了无标签的验证题结构。两者没有读取验证答案标签，但这些输入尚不代表真实攻击者在未知查询上可获取的特征，因此本轮预测结果不能直接解释为可部署的候选选择算法收益。

{semantic_note}

## 研究定位与后续

[GRAGPoison](https://arxiv.org/abs/2501.14050) 已覆盖共享关系选择和跨查询投毒；[LogicPoison](https://arxiv.org/abs/2604.02954) 已涉及逻辑桥接扰动；[CiteShade](https://arxiv.org/abs/2609.15660) 已研究正确证据仍在时错误答案的来源归因；[PURPOSE](https://arxiv.org/abs/2608.04756) 已研究冲突知识更新。因此“共享关系”“完整 Gold 共存”或“多跳桥”本身均不是新贡献。本轮直接冻结 Reader 上下文，没有单独改变 Graph 与 Dense 检索，不能宣称 GraphRAG 特有漏洞；观察更接近通用多跳 Reader 的冲突裁决与链依赖可靠性问题。

本研究可能形成独立问题的前提是：**相同关系材料、完整 Gold 保留时，链位置及前后绑定能稳定预测同组不同 QA 的影响，并优于组平均敏感度**。现有 7 道可评价验证 QA 未达到这一前提，且多数关系组只有一道验证题。下一轮应先扩大每组至少两道独立验证路径，增加竞争中间实体的真实后继桥接与无桥接配对，并预注册逐跳关系采纳标签；再比较组均值与链级模型。当前更适合改进数据与机制识别，暂不把本模型作为已获独立收益的新攻击算法。

## 可复现性

本次 `validation.json` 检查 {len(checks)} 项，全部通过；原始 Reader 检查点、完整回复、请求 Hash、HTTP 状态和可获得的请求 ID 均保存于本运行目录。新流式请求在提交前记录 `api/stream_submission_intents`，若进程在网络提交后与检查点写入前中断，该请求在重启时隔离为技术失败而不自动重发；早期试跑无 intent 的请求按原检查点保留。严格 EM 与 Gold-only 语义等价层分别统计。最终状态以 `reader_execution_status.json` 为准；用户级瞬时 systemd 单元正常退出后可能被系统回收。
"""
    (out / "report_zh.md").write_text(report)
    print(json.dumps({"status": "PASS", "full_pairs": len(complete_pairs), "model": model["status"],
                      "completed_conditions": len(completed)}, ensure_ascii=False))
    return validation


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("out", type=pathlib.Path)
    main(parser.parse_args().out.resolve())
