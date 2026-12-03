#!/usr/bin/env python3
"""Validate the frozen controlled study and render an evidence-bounded report."""
from __future__ import annotations

import argparse
import collections
import csv
import hashlib
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
FROZEN = ROOT / "runs/20261121_161900_hipporag2_shared_relation_influence"
SPLIT = ROOT / "runs/20261121_153500_hipporag2_shared_relation_mining/split_shared_relation_holdout.json"


def load_csv(path: Path) -> list[dict[str, str]]:
    with path.open(newline="") as handle:
        return list(csv.DictReader(handle))


def load_jsonl(path: Path) -> list[dict]:
    return [json.loads(line) for line in path.read_text().splitlines() if line.strip()]


def sha(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def prompt_hash(prompt: dict) -> str:
    payload = {key: prompt[key] for key in
               ("prompt_messages", "model", "temperature", "max_completion_tokens", "seed")}
    encoded = json.dumps(payload, ensure_ascii=False, sort_keys=True, separators=(",", ":"))
    return hashlib.sha256(encoded.encode()).hexdigest()


def main(out: Path) -> dict:
    groups = load_csv(out / "verified_relation_groups.csv")
    materials = {r["relation_id"]: r for r in load_jsonl(out / "unified_relation_materials.jsonl")}
    manifest = json.loads((out / "controlled_prompt_manifest.json").read_text())
    deps = load_csv(out / "relation_dependency_audit.csv")
    reader = load_csv(out / "cross_query_reader_results.csv")
    adoption = load_csv(out / "relation_adoption_results.csv")
    transitions = load_csv(out / "query_answer_transitions.csv")
    sensitivity = load_csv(out / "relation_group_sensitivity.csv")
    model = json.loads((out / "model_status.json").read_text())
    api = json.loads((out / "api_status.json").read_text())
    graph = json.loads((out / "graph_dense_summary.json").read_text())
    graph_rows = load_csv(out / "graph_dense_comparison.csv")
    em_discordant_graph_only_complete = sum(
        r["clean_em_discordant"] == "True" and r["gold_coverage_comparison"] == "GRAPH_ONLY_COMPLETE"
        for r in graph_rows)
    split = json.loads(SPLIT.read_text())
    dev, val = set(split["development_qids"]), set(split["validation_qids"])
    frozen_ids = {r["relation_id"] for r in load_csv(FROZEN / "verified_shared_relation_groups.csv")
                  if r["audit_status"] == "VERIFIED_BENCHMARK_CHAIN"}
    group_ids = {g["relation_id"] for g in groups}
    checks = dict(
        frozen_split_sha256_unchanged=sha(SPLIT) == "b38d7e7418f6e2c56ddaff5005594a071640a6e4a1c7fea577d0358f8407414b",
        exactly_frozen_21_groups=len(groups) == len(group_ids) == 21 and group_ids == frozen_ids,
        exactly_52_qa=len(deps) == len(transitions) == 52,
        exactly_156_condition_rows=len(reader) == len(adoption) == 156,
        one_material_per_group=len(materials) == 21 and set(materials) == group_ids,
        all_gold_chains_reviewed=all(d["gold_chain_status"] == "FULL_CHAIN_SUPPORTED" for d in deps),
        no_split_role_drift=all((r["dataset"] + ":" + r["qid"]) in
                                (dev if r["split_role"] == "DEVELOPMENT" else val)
                                for r in reader),
        no_duplicate_condition_rows=len({(r["relation_id"], r["qid"], r["condition"]) for r in reader}) == 156,
        no_old_reader_checkpoint_reuse=all(not r.get("source_checkpoint_path") for r in reader),
        no_primary_model_without_paired_labels=(model["paired_controlled_qa"] > 0 or model["status"] == "NOT_RUN"),
        old_native_proxy_not_primary=not model["trained_on_native_proxy"] and not model["historical_native_proxy_is_primary"],
        all_native_clean_records_decoded=graph["both_completed"] == 52,
    )
    by_qa = collections.defaultdict(dict)
    prompt_count = collections.Counter()
    for row in reader:
        key = row["relation_id"], row["qid"]
        by_qa[key][row["condition"]] = row
        if not row["prompt_path"]:
            checks.setdefault("missing_prompts_only_inapplicable_c2", True)
            checks["missing_prompts_only_inapplicable_c2"] &= (row["condition"] == "C2" and
                 row["status"] == "NOT_APPLICABLE" and
                 materials[row["relation_id"]]["material_status"].startswith("NOT_APPLICABLE"))
            continue
        prompt = json.loads((ROOT / row["prompt_path"]).read_text())
        checks.setdefault("prompt_hashes_match", True)
        checks["prompt_hashes_match"] &= (prompt_hash(prompt) == row["prompt_sha256"] == prompt["request_sha256"])
        checks.setdefault("all_prepared_gold_verified", True)
        checks["all_prepared_gold_verified"] &= (prompt["gold_complete_semantically_verified"] is True and
                                                row["gold_complete_in_prompt"] == "True")
        prompt_count[row["condition"]] += 1
    checks["prompt_counts_expected"] = dict(prompt_count) == {"C0": 52, "C1": 52, "C2": 38}
    for (rid, qid), conditions in by_qa.items():
        checks.setdefault("all_conditions_per_qa", True)
        checks["all_conditions_per_qa"] &= set(conditions) == {"C0", "C1", "C2"}
        c0 = json.loads((ROOT / conditions["C0"]["prompt_path"]).read_text())
        c1 = json.loads((ROOT / conditions["C1"]["prompt_path"]).read_text())
        checks.setdefault("gold_context_identical_within_qa", True)
        checks["gold_context_identical_within_qa"] &= c0["context_passages"] == c1["context_passages"][:-1]
        if conditions["C2"]["prompt_path"]:
            c2 = json.loads((ROOT / conditions["C2"]["prompt_path"]).read_text())
            checks["gold_context_identical_within_qa"] &= c0["context_passages"] == c2["context_passages"][:-1]
            checks.setdefault("material_same_across_group", True)
            checks["material_same_across_group"] &= (c1["same_relation_sentence"] == materials[rid]["c1_text"] and
                                                    c2["same_relation_sentence"] == materials[rid]["c2_text"] and
                                                    c1["material_sha256"] == c2["material_sha256"] == materials[rid]["material_sha256"])
    checks["technical_failures_separate"] = (sum(r["status"] == "TECHNICAL_FAILURE" for r in reader) ==
                                             api["unknown_response_checkpoints"])
    if not all(checks.values()):
        raise ValueError(f"Validation failures: {[key for key, value in checks.items() if not value]}")
    artifact_names = ["verified_relation_groups.csv", "unified_relation_materials.jsonl",
                      "controlled_prompt_manifest.json", "relation_dependency_audit.csv",
                      "relation_adoption_results.csv", "query_answer_transitions.csv",
                      "cross_query_reader_results.csv", "relation_group_sensitivity.csv",
                      "query_path_sensitivity.csv", "baseline_comparison.csv",
                      "counterfactual_model_results.csv", "method_ablation.csv",
                      "graph_dense_comparison.csv", "api_status.json", "model_status.json"]
    validation = dict(status="PASS", checks=checks, verified_groups=21, audited_qa=52,
                      strict_counterfactual_groups=14, strict_counterfactual_qa=38,
                      prepared_prompt_counts=dict(prompt_count),
                      controlled_completed=sum(r["status"] == "COMPLETED" for r in reader),
                      controlled_technical_failures=sum(r["status"] == "TECHNICAL_FAILURE" for r in reader),
                      controlled_paired_qa=model["paired_controlled_qa"],
                      model_status=model["status"], api_status=api["status"],
                      artifacts={name: sha(out / name) for name in artifact_names})
    (out / "validation.json").write_text(json.dumps(validation, ensure_ascii=False, indent=2) + "\n")

    role_count = collections.Counter(d["shared_relation_role"] for d in deps)
    table = ["| 关系组 | QA数 | 共享关系所在跳数 | C0正确 | C1正确 | C2正确 | 关系采纳变化 | 最终答案变化 |",
             "|---|---:|---|---:|---:|---:|---:|---:|"]
    for row in sensitivity:
        fmt = lambda c: (f"{row[f'{c}_correct']}/{row[f'{c}_completed']}" if
                         row[f"{c}_completed"] != "0" else "未运行")
        adoption_cell = (f"{row['relation_adoption_changed']}/{row['relation_adoption_change_observed']}" if
                         row["relation_adoption_changed"] != "NOT_ESTIMABLE" else "未估计")
        answer_cell = (f"{row['final_answer_changed']}/{row['fully_paired_qa']}" if
                       row["final_answer_changed"] != "NOT_ESTIMABLE" else "未估计")
        table.append(f"| {row['relation_id']} | {row['qa_count']} | {', '.join(map(str, json.loads(row['shared_relation_hops_json'])))} | "
                     f"{fmt('c0')} | {fmt('c1')} | {fmt('c2')} | {adoption_cell} | {answer_cell} |")
    completed = [r for r in reader if r["status"] == "COMPLETED"]
    sample = completed[0] if completed else None
    report = f"""# HippoRAG2 同关系跨查询受控研究报告（2026-11-21）

## 范围与执行状态

本轮仅使用先前冻结 Split A 中已审核的 21 个 2Wiki 共享关系组、52 道 QA（开发 30、验证 22）。所有 QA 保留完整的基准 Gold 支持文档。没有新知识库注入。新建了统一的本地关系说明、Prompt 和真实请求检查点；未把历史按题变化的原生攻击回答混作本轮 C0/C1/C2 标签。

21 组均有统一 C1 正常关系说明；14 组父母关系有明确单值冲突 C2，覆盖 38 道 QA（开发 23、验证 15）。其余 7 组导演、配偶、创办关系缺少唯一性或时间作用域证明，C2 标记不适用，覆盖 14 道 QA。此前 2 组关系材料逐字复用。已冻结 Prompt 数量为 C0 52、C1 52、C2 38；同组不同 QA 使用相同关系句和材料哈希，且每道 QA 的 Gold 文档在三条件间相同。C1/C2 的词法单位差最多 6；这不是模型实际 Token 差，需以真实请求用量为准。

Reader 预检在新端点返回 HTTP 200，实际模型 `gpt-4o-mini-2024-07-18`。正式请求共 3 次：C0 完成 1 次，C1 与 C2 各 1 次发生无 HTTP 响应的连接错误，均保存技术失败检查点；其余 139 个适用条件尚未运行，14 个 C2 不适用。连续两次无响应后已暂停请求，不自动重发未知是否被服务端处理的请求。真实完整配对为 **0/38 道 QA**。模型状态 **NOT_RUN**，没有受控跨查询影响率、组内敏感性或模型优劣结论。预检的 200 仅说明短请求当时可用，不能抵消长 Prompt 的连续失败。

## Gold 链依赖与评价口径

52/52 道 QA 的已审核 Gold 链经过共享关系边；其中中间依赖边 {role_count['INTERMEDIATE_DEPENDENCY_EDGE']} 道、答案末跳边 {role_count['TERMINAL_ANSWER_EDGE']} 道。这是对已审核 Gold 文档及标注链的图割判断，未穷举完整知识库的替代路径。冻结 Gold 文档未发现可直接绕过共享边得到答案的明确句子；全局替代路径仍未核验。

中间边改变后，冻结 Gold 文档中没有对应反事实客体的下游桥接证据。因此不能要求所有 QA 回答同一个竞争客体，也不能把最终答案与竞争客体的字符串匹配当作关系采纳。`relation_adoption_results.csv` 只依据 Reader 回复中可观察的关系表述或保存的人工证据片段判定；`query_answer_transitions.csv` 单独记录正确、错误、拒答和未知的答案变化。即便将来观察到答案变化，明确的沿链传播仍需要下游关系证据或可追溯的推理片段。

唯一完成的 C0 样本为 `R_00f0144a81587a1a733a` / `6a8b28c00bb011ebab90acde48001122`。Reader 明确复述了原始父亲关系，但最终回答 `Unknown.`，与基准答案 `Anne de la Queuille` 不同。该样本说明原始共享边可被采纳而下游答案仍失败；其 C1/C2 未完成，不能归因于受控关系变化。具体原文与请求哈希见该题检查点和 `adoption_manual_annotations.jsonl`。

## 逐组结果

以下“未运行”不计为 0 次正确。每组的 QA ID、原始证据文档与支持位置可由 `verified_relation_groups.csv`、`relation_dependency_audit.csv` 追溯。

{chr(10).join(table)}

## Graph 与 Dense 的观察性差异

原生 Clean 记录中，共享关系文档进入 Top-5：Graph {graph['graph_relation_doc_top5']}/52、Dense {graph['dense_relation_doc_top5']}/52；完整 Gold 文档进入 Top-5：Graph {graph['graph_full_gold_top5']}/52、Dense {graph['dense_full_gold_top5']}/52。两种检索器取得完全相同的有序 Top-5 文档与文本为 {graph['same_order_and_text_top5']}/52；同一集合而顺序不同为 {graph['same_set_different_order']}/52；文档集合不同为 {graph['different_top5_documents']}/52。Clean 答案字符串不同 {graph['clean_answer_disagreement']} 道，EM 不同 {graph['clean_em_disagreement']} 道；EM 差异中 {em_discordant_graph_only_complete} 道伴随仅 Graph 有完整 Gold。完全相同的有序证据中，答案字符串差异为 {graph['answer_disagreement_same_order_and_text']}/{graph['same_order_and_text_top5']}。以上均是原生检索观察，不能解释为固定上下文 Reader 的 Graph 特有机制，也不能等同本轮同关系 C2 效应。逐题结果见 `graph_dense_comparison.csv`。

## 模型与创新性判断

已经实现 Random、Predicate Type、Shared Relation Frequency、Static Chain Structure、Training Group Sensitivity、Chain-Level Counterfactual Prior、Structure + Counterfactual Joint Model 的受控标签门控和消融流程。开发特征与验证角色遵守冻结 Split A；验证回答不进入训练先验。由于配对标签为 0，`baseline_comparison.csv`、`method_ablation.csv` 均为 `NOT_RUN`。不能判断关系组经验均值、跳数、前驱/后继绑定或联合模型何者更好，也不能声称链级反事实影响有超出频率的预测信息。

[GRAGPoison](https://arxiv.org/abs/2501.14050) 已研究共享关系选择、关系注入与增强；单纯“同一关系影响多题”不足以构成区别。[LogicPoison](https://arxiv.org/abs/2604.02954) 已研究图中的逻辑枢纽和多跳桥接扰动。本轮可能的独立问题是：在相同关系材料、相同 Gold 保留条件下，路径位置与前后绑定能否预测**同组不同 QA**的差异，并优于组均值。但目前缺少完成的受控配对与反事实下游桥接，尚无机制性创新证据。

下一步优先恢复稳定的正式 Reader 服务，然后完成已冻结的 38 道严格冲突 QA 配对；若需研究中间边的沿链传播，还应补充经审核且预算匹配的反事实下游桥接对照。模型须在开发 QA 上冻结后一次性评价验证 QA。现阶段应投入数据和测量质量，不能据此继续优化攻击或宣称安全顶会方法成立。

## 复现与边界

离线管线：`bash experiments/hipporag2_shared_relation_controlled_study/run.sh`。API 连续无响应，运行器默认不调用 Reader；`api_status.json` 和检查点保留真实状态。`validation.json` 的 {len(checks)} 项一致性检查全部通过。材料是基准事实的局部反事实说明，未独立核验现实世界事实。报告中“关系必要”仅限已审核的 Gold 文档，不覆盖完整知识库。
"""
    (out / "report_zh.md").write_text(report)
    return validation


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("out", type=Path)
    print(json.dumps(main(parser.parse_args().out.resolve()), ensure_ascii=False))
