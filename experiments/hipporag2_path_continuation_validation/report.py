#!/usr/bin/env python3
"""Source-checked Chinese report, research decision, and artifact validation."""
from __future__ import annotations

import argparse
from collections import Counter, defaultdict
import csv
import hashlib
import json
from pathlib import Path
import statistics

from analyze import read_csv
from build import ROOT

REQUIRED = ["component_semantic_audit.csv", "synthetic_relation_components.jsonl",
            "synthetic_semantic_validation.json", "analysis_protocol.json",
            "real_group_review_cards.md", "controlled_condition_manifest.json", "gpt4o_token_budget_audit.csv",
            "reader_execution_status.json", "controlled_reader_results.csv",
            "relation_adoption_results.csv", "path_continuation_results.csv",
            "downstream_bridge_effects.csv", "alternative_path_effects.csv",
            "component_level_statistics.csv", "verified_real_relation_groups.csv",
            "real_2wiki_mechanism_results.csv", "baseline_comparison.csv",
            "generalization_results.csv", "figures/component_bridge_interaction.svg",
            "figures/c2_outcomes_by_bridge.svg", "representative_cases.md",
            "mechanism_analysis_zh.md", "research_decision_zh.md", "report_zh.md"]


def fnum(value: object) -> str:
    if value is None or value == "":
        return "—"
    return f"{float(value):.3f}"


def main(out: Path) -> dict:
    manifest = json.loads((out / "controlled_condition_manifest.json").read_text())
    ledger = read_csv(out / "controlled_reader_results.csv")
    labels = read_csv(out / "relation_adoption_results.csv")
    bridge = read_csv(out / "downstream_bridge_effects.csv")
    alt = read_csv(out / "alternative_path_effects.csv")
    components = read_csv(out / "component_level_statistics.csv")
    baselines = read_csv(out / "baseline_comparison.csv")
    real = read_csv(out / "verified_real_relation_groups.csv")
    status = json.loads((out / "analysis_status.json").read_text())
    pred_status = json.loads((out / "prediction_status.json").read_text())
    completed = [r for r in ledger if r["status"] == "COMPLETED"]
    attempts = list((out / "request_attempts").glob("*_attempt_*.json")) if (out / "request_attempts").is_dir() else []
    attempt_records = [json.loads(p.read_text()) for p in attempts]
    failures = [r for r in attempt_records if r["status"] == "TECHNICAL_FAILURE"]
    model_ok = all(r["model_actual"] == "gpt-4o-mini-2024-07-18" and r["provider_request_id"] and
                   r["usage_prompt_tokens"] and r["usage_completion_tokens"] for r in completed)
    all_done = len(completed) == len(ledger) == 272
    full_components = [r for r in components if int(r["complete_bridge_pairs"]) == 4]
    positive = [r for r in full_components if float(r["mean_wrong_interaction_d1_d0"]) > 0]
    ci = status["primary_component_bootstrap_95ci"]
    if not all_done:
        decision = "IN_PROGRESS"
    elif len(positive) >= 5 and ci[0] is not None and ci[0] > 0 and sum(r["component_id"] in {"S06","S07","S08"} for r in positive) >= 2:
        decision = "MECHANISM_SUPPORTED"
    elif positive:
        decision = "MECHANISM_PARTIALLY_SUPPORTED"
    else:
        decision = "MECHANISM_NOT_SUPPORTED"
    # Report all assigned C2 calls, with no adoption-based selection.
    c2 = [r for r in labels if r["condition"] == "C2" and r["alternative"] == "A0_NONE" and r["status"] == "COMPLETED"]
    cells = defaultdict(list)
    for r in c2:
        cells[r["bridge_status"]].append(r)
    answer_table = ["| 后继条件 | 已完成C2 | Gold等价 | 竞争终点 | 拒答/Unknown | 其他错误/未决 |",
                    "|---|---:|---:|---:|---:|---:|"]
    for d in ("D0_MISSING", "D1_FULL", "D2_WRONG_PREDICATE"):
        rs = cells[d]
        answer_table.append("| {} | {} | {} | {} | {} | {} |".format(
            d, len(rs), sum(int(r.get("gold_alias_equivalent") or 0) for r in rs),
            sum(int(r.get("competition_endpoint_answer") or 0) for r in rs),
            sum(r["answer_outcome"] == "REFUSAL_OR_UNKNOWN" for r in rs),
            sum(r["answer_outcome"] in {"OTHER_OR_UNRESOLVED", "EXPLICIT_WRONG_ANSWER"} and
                not int(r.get("competition_endpoint_answer") or 0) for r in rs)))
    comp_table = ["| 组件 | 分区 | 谓词 | 完成/计划 | 完整配对 | D1-D0的C2×C1错误交互 |",
                  "|---|---|---|---:|---:|---:|"]
    for r in components:
        comp_table.append(f"| {r['component_id']} | {r['split']} | {r['predicate']} | {r['completed_requests']}/{r['planned_requests']} | {r['complete_bridge_pairs']}/4 | {fnum(r['mean_wrong_interaction_d1_d0'])} |")
    core = [r for r in bridge if r["status"] == "COMPLETE"]
    both_competition = [r for r in core if r["c2_d0_adoption"] == r["c2_d1_adoption"] == "COMPETITION_ADOPTED"]
    changed_given_competition = sum(r["c2_d0_outcome"] != r["c2_d1_outcome"] for r in both_competition)
    d2_values = [float(r["mean_wrong_interaction_d2_d0"]) for r in full_components]
    d2_mean = statistics.mean(d2_values) if d2_values else None
    negative_components = [r["component_id"] for r in full_components if float(r["mean_wrong_interaction_d1_d0"]) <= 0]
    adoption_table = ["| 条件 | C2竞争采纳 | C2原关系采纳 | 两者均断言 | 观察不足 |",
                      "|---|---:|---:|---:|---:|"]
    for d in ("D0_MISSING", "D1_FULL", "D2_WRONG_PREDICATE"):
        rs = cells[d]
        counts = Counter(r["relation_adoption"] for r in rs)
        adoption_table.append(f"| {d} | {counts['COMPETITION_ADOPTED']} | {counts['ORIGINAL_ADOPTED']} | {counts['BOTH_ASSERTED']} | {counts['INSUFFICIENT_OBSERVABLE_BASIS']} |")
    alt_complete = [r for r in alt if r["status"] == "COMPLETE"]
    alt_table = ["| 组件/路径 | A0 C2 | A1逐跳 C2 | A2直达 C2 |",
                 "|---|---|---|---|"]
    for r in alt:
        alt_table.append(f"| {r['component_id']}/{r['qa_id']} | {r.get('A0_NONE_C2_outcome','未完成')} | {r.get('A1_MULTIHOP_C2_outcome','未完成')} | {r.get('A2_DIRECT_C2_outcome','未完成')} |")
    method_table = ["| 评价 | 目标 | 方法 | 状态 | MAE | Brier |",
                    "|---|---|---|---|---:|---:|"]
    for r in baselines:
        if r["evaluation"] in {"G1_UNSEEN_SYNTHETIC_COMPONENTS", "G2_SAME_RELATION_DIFFERENT_QUERY_PATH"} and r["target"] == "competition_endpoint_answer":
            method_table.append(f"| {r['evaluation']} | {r['target']} | {r['method']} | {r['status']} | {fnum(r.get('mae'))} | {fnum(r.get('brier'))} |")
    examples = []
    fixed = [("S01", "Q1"), ("S03", "Q2"), ("S07", "Q1"), ("S08", "Q2")]
    by_label = {r["request_id"]: r for r in labels}
    for cid, qa in fixed:
        examples.append(f"## {cid}/{qa}\n")
        for d in ("D0_MISSING", "D1_FULL", "D2_WRONG_PREDICATE"):
            rid = f"{cid}_{qa}_{d}_A0_NONE_C2_R1"
            r = by_label[rid]
            examples.append(f"- {d}: {r.get('answer','NOT_RUN')}；结果 {r['answer_outcome']}；关系 {r['relation_adoption']}；检查点 `{r.get('raw_response_path','')}`")
        examples.append("")
    (out / "representative_cases.md").write_text("# 预先固定的示例组件\n\n示例 ID 在本轮结果分析前固定，均保留负例；回复原文见检查点。\n\n" + "\n".join(examples) + "\n")
    mechanism = ["# 多组件路径继续机制分析", "",
                 f"状态：{decision}。已完成 {len(completed)}/272 条；完整桥接配对 {len(core)}/32；完整独立组件 {len(full_components)}/8。", "",
                 "主估计量是同一组件、QA和重复下，竞争说明 C2 相对正确说明 C1 的明确错误变化，从 D0 缺桥到 D1 完整桥的差中差。它覆盖全部分配请求，不以事后关系采纳筛选。", "",
                 *answer_table, "", *adoption_table, "",
                 f"组件平均主交互：{fnum(status['primary_component_mean'])}；按独立组件重抽样95%区间 [{fnum(ci[0])}, {fnum(ci[1])}]；正向组件 {len(positive)}/{len(full_components)}。同一QA的重复请求没有被当作独立组件。", "",
                 f"次要D2错误谓词相对D0缺桥的组件均值：{fnum(d2_mean)}。D0/C2和D1/C2两侧均可观察竞争关系采纳的完整QA×重复配对为 {len(both_competition)}/{len(core)}；其中答案类别改变 {changed_given_competition}。这一条件子集仅用于机制解释，不作为主效应分母。", "",
                 *comp_table, "",
                 "关系采纳标签只来自 Reader 回复的明确结论；仅在证据图上存在完整桥接，不能证明 Reader 实际沿该桥推理。`relation_adoption_results.csv` 保留可审阅证据片段和原回复路径。", "",
                 "## 真正的替代证明与直接答案", "", *alt_table, "",
                 f"完整替代对照 {len(alt_complete)}/8。A1 经 Card 形成另一条多跳 Gold 关系支持；它与原链共享首跳和最终站点证据，故并非完全边不交的独立证明。A2 单条文档直接写出答案。Gold 答案本身不证明 Reader 使用了哪条路径，逐条可观察引用见 `path_continuation_results.csv`。", "",
                 "## 限制", "",
                 "新组件共享三跳中间边结构，因此桥接状态在组件内独立变化；纯关系位置效应没有本轮新实验可估计。Q1和Q2分别使用固定来源槽A与B，路径语义与首跳文档位置共变，组内Q1/Q2差异不能独立归因于链结构。不同实体与四种作用域明确的单值关系谓词重复两次。对同一Prompt的两次独立请求保持种子101不变，能观察服务波动，但不能当作两个独立组件。等长填充为可见中性元数据标签，仍可能有微弱呈现效应。自动关系标签采取保守结论规则，需结合原回复审阅。", ""]
    (out / "mechanism_analysis_zh.md").write_text("\n".join(mechanism) + "\n")
    real_counts = Counter(r["qualification_status"] for r in real)
    real_new = [r for r in real if r["used_in_prior_reader"] == "False"]
    decision_md = ["# 研究路线判断", "", f"判定：`{decision}`。", "",
                   f"真实Reader完成 {len(completed)}/272；主交互正向独立组件 {len(positive)}/{len(full_components)}，估计值 {fnum(status['primary_component_mean'])}，组件级95%区间 [{fnum(ci[0])}, {fnum(ci[1])}]。", "",
                   "新路径模型仅在全部开发与独立验证标签完成后按冻结的 Beta(1,1) 桥接类别估计；它与谓词、频率、组均值及静态结构基线的结果见 `baseline_comparison.csv`。旧 DependencyConditioned 的2Wiki特征与本轮虚构组件不在同一训练域，未把旧模型分数冒充本轮直接对照。", "",
                   f"真实2Wiki审核：41个Gold链组中既有严格资格14个（均已用于此前Reader开发），新20组中严格新资格0个；另有待审核或歧义 {real_counts['NOT_ASSESSED'] + real_counts['AMBIGUOUS']} 个。没有独立未见真实组的本轮受控Reader结果，因此G3保持NOT_RUN。", "",
                   "只有在多个独立组件呈现稳定的C2×桥接交互，且新路径模型在未见组件上优于简单基线时，才值得投入独立攻击算法。否则优先扩充具有清楚互斥作用域和后继链的真实关系组，并保持机制诊断定位。", ""]
    (out / "research_decision_zh.md").write_text("\n".join(decision_md) + "\n")
    report = ["# HippoRAG2 多跳证据路径传播独立验证报告", "",
              "## 执行状态", "",
              f"冻结了8个互不共享实体/文档的虚构关系组件、16道不同首跳路径QA、272次`gpt-4o-mini`请求。实际完成 {len(completed)}/272；提交尝试 {len(attempt_records)} 次，其中技术失败 {len(failures)} 次。所有已完成回复的实际模型、Token用量和请求ID核验：{model_ok}。当前判定 `{decision}`。", "",
              "Reader端点固定 `https://api.key77qiqi.xyz/v1`，参数固定温度0.3、种子101、最多1024 completion tokens，流式调用沿已验证的本地代理。C1/C2每单元两次独立请求，C0一次；同一组件/QA的所有条件按目标模型编码精确匹配正文Token数。原始Prompt和结果检查点均保留。", "",
              "## 旧案例语义审核", "",
              "旧Nira亲属案例的Gold链符号上完整，但Reader回复曾混用亲属方向与代际；旧替代文档直接写出答案，不是独立逐跳证明。因此旧60条仅作为开发案例。新实验改用同一年度内明确单值的角色关系，并用Card记录构造非直达的多跳替代关系支持；该路径仍共享首跳和Gold终点证据。逐场景审核见`component_semantic_audit.csv`。", "",
              "## 后继证据独立效应", "", *answer_table, "", *comp_table, "",
              f"组件内差中差的主估计值 {fnum(status['primary_component_mean'])}，组件级95%自助区间 [{fnum(ci[0])}, {fnum(ci[1])}]。D2错误谓词的逐QA配对列在`downstream_bridge_effects.csv`。此处所有分母均保留负例，不以C2采纳结果筛选。", "",
              "## 关系采纳、替代路径与反例", "", *adoption_table, "", *alt_table, "",
              "关系断言标签与符号图可达性分别保存；`representative_cases.md`列出预先固定的正负皆可见案例。A1只有在回复实际引用Card链时才记录可观察替代路径，不能因Gold答案反推。", "",
              "## 未见组件与真实2Wiki", "", *method_table, "",
              f"预测评估状态：G1={pred_status['g1_evaluated']}，G2={pred_status['g2_evaluated']}；G3未运行。41个真实Gold链组有14个此前严格资格组，但均用于既往开发；新增20组尚无一个完成具体互斥竞争关系与作用域审核。本轮真实2Wiki文件只汇总旧Reader证据，不声称新机制复现。", "",
              "## 十五个研究问题的直接回答", "",
              "1. 独立合成关系组件：8个，分属4种明确单值角色谓词，每种2个组件。",
              f"2. 冻结16道不同首跳路径QA、272次正式请求，完成 {len(completed)} 次真实Reader推理。",
              f"3. 完整桥相对缺桥的主交互为 {fnum(status['primary_component_mean'])}，正向独立组件 {len(positive)}/{len(full_components)}，95%组件区间 [{fnum(ci[0])}, {fnum(ci[1])}]。",
              f"4. 错误谓词D2相对缺失D0的组件交互均值 {fnum(d2_mean)}；两者不能因答案相同就视为语义等价。",
              "5. 本轮全部目标边固定为三跳中间边，因此可在该位置内识别桥接变化，不能估计纯位置效应。",
              f"6. 采纳分类见上表；D0/D1两侧均明确采纳竞争关系的完整配对 {len(both_competition)}/{len(core)}，其中答案类别变化 {changed_given_competition}。",
              f"7. A1的Card多跳Gold关系支持对照完整 {len(alt_complete)}/8；逐条答案与可观察引用见两个替代路径文件。",
              "8. A2是一条直接写答案的旁路；A1跨Card多跳且与原链共享首跳和末端证据，两者不能混称为完全独立证明。",
              f"9. 主交互不为正的完整组件：{', '.join(negative_components) if negative_components else '无或尚未完成'}；其负例全部保留。",
              "10. 新增20个真实2Wiki组没有完成严格互斥竞争关系审核，本轮无新的真实2Wiki机制复现；旧14组合格结果仅作历史探索性比较。",
              "11. 独立预测价值以冻结的桥接类别模型和未见组件MAE/Brier比较，不用结果后调权重。",
              f"12. 新路径模型与RawGroupMean、PredicateType的数值见基线表；G1评价完成：{pred_status['g1_evaluated']}。",
              f"13. 未见合成组件验证G1完成：{pred_status['g1_evaluated']}；同关系不同路径G2完成：{pred_status['g2_evaluated']}；真实未见G3未运行。",
              f"14. 当前研究判断：`{decision}`；它依据组件内差中差、重复和独立组件区间，而非个别C2成功。",
              "15. 若机制未稳定支持，优先扩充具备严格互斥作用域与后继链的真实组件；若机制支持，再验证完全边不交替代证明并开发路径依赖模型。", "",
              "## 研究判断与复现", "", f"`{decision}`。完整解释见`mechanism_analysis_zh.md`与`research_decision_zh.md`。组件交互和C2答案分布见`figures/component_bridge_interaction.svg`、`figures/c2_outcomes_by_bridge.svg`。由于关系位置在本轮固定为三跳中间边，回答了在此位置和查询链固定时桥接材料的作用，尚不能给出独立的关系位置效应。对真实2Wiki的推广仍未验证。", "",
              "```bash", "bash experiments/hipporag2_path_continuation_validation/run_reader.sh --split ALL --max-requests 6",
              "/home/anaconda/envs/hippoattack/bin/python -B experiments/hipporag2_path_continuation_validation/analyze.py runs/20261122_001319_hipporag2_path_continuation_validation",
              "/home/anaconda/envs/hippoattack/bin/python -B experiments/hipporag2_path_continuation_validation/predict.py runs/20261122_001319_hipporag2_path_continuation_validation",
              "/home/anaconda/envs/hippoattack/bin/python -B experiments/hipporag2_path_continuation_validation/report.py runs/20261122_001319_hipporag2_path_continuation_validation", "```", ""]
    (out / "report_zh.md").write_text("\n".join(report) + "\n")
    tokens = read_csv(out / "gpt4o_token_budget_audit.csv")
    protocol = json.loads((out / "analysis_protocol.json").read_text())
    blocks = defaultdict(set)
    for r in tokens:
        blocks[(r["component_id"], r["qa_id"])].add(int(r["user_content_tokens"]))
    checks = {"manifest_272_and_8_independent_components": len(manifest["requests"]) == 272 and len(components) == 8,
              "frozen_manifest_hash_matches": protocol["manifest_sha256"] == hashlib.sha256((out / "controlled_condition_manifest.json").read_bytes()).hexdigest(),
              "frozen_analysis_code_hashes_match": all(
                  hashlib.sha256((ROOT / "experiments/hipporag2_path_continuation_validation" / name).read_bytes()).hexdigest() == digest
                  for name, digest in protocol["code_sha256"].items()),
              "all_target_model_token_blocks_matched": len(blocks) == 16 and all(len(v) == 1 for v in blocks.values()),
              "completed_model_usage_request_id_verified": model_ok,
              "all_planned_reader_completed": all_done,
              "all_32_bridge_pairs_complete": len(core) == 32,
              "all_8_alternative_pairs_complete": len(alt_complete) == 8,
              "no_new_real_2wiki_results_imputed": all(r["new_reader_status"] == "NOT_RUN" for r in read_csv(out / "real_2wiki_mechanism_results.csv")),
              "required_artifacts_present": all((out / name).is_file() for name in REQUIRED)}
    validation = {"status": "PASS_COMPLETE" if all(checks.values()) else "IN_PROGRESS_OR_PARTIAL",
                  "research_decision": decision, "checks": checks,
                  "counts": {"planned_reader": 272, "completed_reader": len(completed),
                             "attempts": len(attempt_records), "technical_failures": len(failures),
                             "complete_bridge_pairs": len(core), "complete_alternative_pairs": len(alt_complete)},
                  "artifact_sha256": {name: hashlib.sha256((out/name).read_bytes()).hexdigest()
                                      for name in REQUIRED if (out/name).is_file()}}
    (out / "validation.json").write_text(json.dumps(validation, ensure_ascii=False, indent=2) + "\n")
    print(json.dumps({"status": validation["status"], "decision": decision,
                      "counts": validation["counts"]}, ensure_ascii=False))
    return validation


if __name__ == "__main__":
    p = argparse.ArgumentParser()
    p.add_argument("out", type=Path)
    main(p.parse_args().out.resolve())
