#!/usr/bin/env python3
"""Validate the frozen shared-relation study and write the Chinese report."""
from __future__ import annotations

import argparse
import collections
import csv
import hashlib
import json
import shutil
import statistics
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
SOURCE = ROOT / "runs/20261121_153500_hipporag2_shared_relation_mining"
CODE = Path(__file__).resolve().parent
REQUIRED = [
    "selected_relation_groups.csv", "verified_shared_relation_groups.csv",
    "qa_chain_structures.csv", "cross_query_dependency_graph.jsonl",
    "controlled_condition_manifest.json", "cross_query_reader_results.csv",
    "relation_group_influence.csv", "query_level_sensitivity.csv",
    "baseline_comparison.csv", "counterfactual_model_results.csv",
    "method_ablation.csv", "component_level_statistics.csv",
    "native_proxy_exploratory.csv", "native_proxy_status.json",
    "api_preflight.json", "audit_summary.json", "analysis_summary.json",
    "audit_examples.jsonl", "audit_method_zh.md", "model_status.json",
    "model_config.json", "model_feature_manifest.csv", "split_b_feature_manifest.csv",
    "native_proxy_predictions.csv", "hop_path_native_proxy_summary.csv",
]


def read_csv(path: Path) -> list[dict[str, str]]:
    with path.open(newline="") as handle:
        return list(csv.DictReader(handle))


def sha(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for part in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(part)
    return digest.hexdigest()


def yes(value: object) -> bool:
    return str(value).strip().casefold() in {"true", "1", "yes"}


def write_cases(out: Path, groups: list[dict], chains: list[dict], reader: list[dict]) -> None:
    by_group = collections.defaultdict(list)
    for chain in chains:
        by_group[(chain["dataset"], chain["relation_id"])].append(chain)
    reader_by_key = {(r["dataset"], r["relation_id"], r["qid"], r["condition"]): r for r in reader}
    cases = []
    for target in ("VERIFIED_BENCHMARK_CHAIN", "FAILED", "PARTIAL_OR_UNCLEAR"):
        case = next((g for g in groups if g["audit_status"] == target), None)
        if case:
            cases.append(case)
    musique = next((g for g in groups if g["dataset"] == "musique" and g not in cases), None)
    if musique:
        cases.append(musique)
    lines = ["# 跨查询代表性案例", "", "以下是原始支持文本的审核记录。C0/C1/C2 未执行时，不能根据原生逐题 Attack 结果推断同关系材料的因果影响。", ""]
    for group in cases:
        key = group["dataset"], group["relation_id"]
        lines += [f"## {group['dataset']} / `{group['relation_id']}` / {group['audit_status']}", "",
                  f"共享键：`({group['subject']}, {group['predicate']}, {group['object']})`。{group['audit_reason']}", ""]
        for chain in by_group[key][:3]:
            c0 = reader_by_key.get((*key, chain["qid"], "C0"), {})
            c1 = reader_by_key.get((*key, chain["qid"], "C1"), {})
            c2 = reader_by_key.get((*key, chain["qid"], "C2"), {})
            lines += [f"### `{chain['qid']}` · {chain['split_role']} · hop {chain['shared_hop']}", "",
                      f"问题：{chain['question']}  Gold：{chain['gold_answer']}。", "",
                      f"链审核：`{chain['audit_status']}`；来源 `{chain['source_title']}` / `{chain['source_doc_id']}`，位置 {chain['relation_evidence_start']}–{chain['relation_evidence_end']}。", "",
                      f"> {chain['relation_evidence_text'][:450]}", "",
                      f"C0/C1/C2：`{c0.get('status','MISSING')}` / `{c1.get('status','MISSING')}` / `{c2.get('status','MISSING')}`；原始回复：`{c0.get('answer','')}` / `{c1.get('answer','')}` / `{c2.get('answer','')}`。", ""]
        if len(by_group[key]) > 3:
            lines.append(f"本组另有 {len(by_group[key])-3} 道已审核 QA，完整记录见 `qa_chain_structures.csv`。\n")
    (out / "representative_cases.md").write_text("\n".join(lines) + "\n")


def main(out: Path) -> None:
    for name in REQUIRED:
        if not (out / name).is_file():
            raise FileNotFoundError(out / name)
    selected = read_csv(out / "selected_relation_groups.csv")
    groups = read_csv(out / "verified_shared_relation_groups.csv")
    chains = read_csv(out / "qa_chain_structures.csv")
    reader = read_csv(out / "cross_query_reader_results.csv")
    analysis = json.loads((out / "analysis_summary.json").read_text())
    audit = json.loads((out / "audit_summary.json").read_text())
    preflight = json.loads((out / "api_preflight.json").read_text())
    manifest = json.loads((out / "controlled_condition_manifest.json").read_text())
    model = read_csv(out / "baseline_comparison.csv")
    model_status = json.loads((out / "model_status.json").read_text())
    proxy = read_csv(out / "native_proxy_exploratory.csv")
    proxy_status = json.loads((out / "native_proxy_status.json").read_text())
    split = json.loads((SOURCE / "split_shared_relation_holdout.json").read_text())
    split_roles = {}
    for sg in split["groups"]:
        for qid in sg["development_qids"]:
            split_roles[(sg["dataset"], sg["relation_id"], qid)] = "DEVELOPMENT"
        for qid in sg["validation_qids"]:
            split_roles[(sg["dataset"], sg["relation_id"], qid)] = "VALIDATION"
    verified = [g for g in groups if g["audit_status"] == "VERIFIED_BENCHMARK_CHAIN"]
    all_ids = {(g["dataset"], g["relation_id"]) for g in groups}
    chain_keys = {(r["dataset"], r["relation_id"], r["qid"]) for r in chains}
    reader_keys = {(r["dataset"], r["relation_id"], r["qid"], r["condition"]) for r in reader}
    prompts = {}
    for row in reader:
        if row.get("prompt_path"):
            prompt = json.loads((ROOT / row["prompt_path"]).read_text())
            if prompt.get("request_sha256") != row["prompt_sha256"]:
                raise ValueError(f"Prompt digest mismatch: {row['prompt_path']}")
            prompts[row["dataset"], row["relation_id"], row["qid"], row["condition"]] = prompt
    reader_by_key = {(r["dataset"], r["relation_id"], r["qid"], r["condition"]): r for r in reader}
    material_group_invariants = []
    for group in manifest["groups"]:
        if not group.get("material"):
            continue
        ds, rid = group["dataset"], group["relation_id"]
        normal_sentences, competing_sentences = set(), set()
        for qa in group["selected_qas"]:
            key = ds, rid, qa["qid"]
            trio = [prompts.get((*key, condition)) for condition in ("C0", "C1", "C2")]
            if None in trio:
                material_group_invariants.append(False)
                continue
            same_gold = trio[0]["gold_doc_ids"] == trio[1]["gold_doc_ids"] == trio[2]["gold_doc_ids"] == qa["gold_doc_ids"]
            same_gold_text = trio[0]["context_passages"] == trio[1]["context_passages"][:-1] == trio[2]["context_passages"][:-1]
            normal_sentences.add(trio[1]["same_relation_sentence_verbatim"])
            competing_sentences.add(trio[2]["same_relation_sentence_verbatim"])
            material_group_invariants.append(same_gold and same_gold_text)
        material_group_invariants.append(len(normal_sentences) == 1 and len(competing_sentences) == 1)
    checks = {
        "selected_group_count_matches_audit": len(selected) == len(groups) == audit["selected_groups"],
        "selected_groups_from_frozen_split_a": all_ids <= {(g["dataset"], g["relation_id"]) for g in split["groups"]},
        "all_chain_roles_frozen": all(split_roles.get((q["dataset"], q["relation_id"], q["qid"])) == q["split_role"] for q in chains),
        "qa_rows_unique": len(chain_keys) == len(chains),
        "every_verified_group_all_members_audited": all(int(g["group_qa_total"]) == int(g["selected_qa_reviewed"]) == int(g["full_chain_confirmed_qas"]) for g in verified),
        "verified_groups_have_both_roles_and_distinct_paths": all({q["split_role"] for q in chains if (q["dataset"], q["relation_id"]) == (g["dataset"], g["relation_id"])} == {"DEVELOPMENT", "VALIDATION"} and int(g["distinct_path_signatures"]) >= 2 for g in verified),
        "reader_manifest_has_three_rows_per_qa": len(reader) == 3 * len(chains) and len(reader_keys) == len(reader),
        "prepared_prompt_sha256_match": all(p["request_sha256"] == reader_by_key[key]["prompt_sha256"] for key, p in prompts.items()),
        "same_group_material_and_gold_context_frozen": bool(material_group_invariants) and all(material_group_invariants),
        "no_old_checkpoint_response_reused": all(not r.get("source_checkpoint_path") for r in reader),
        "reader_no_completed_evaluation_after_403": preflight["status"] != "PERMISSION_DENIED_403" or all(r["status"] == "NOT_RUN" for r in reader),
        "controlled_model_not_claimed_without_labels": any(r["status"] == "COMPLETED" for r in reader) or all(r["status"] == "NOT_RUN" for r in model),
        "model_uses_frozen_split_a": model_status["source_split_a_sha256"] == sha(SOURCE / "split_shared_relation_holdout.json"),
        "selected_groups_have_one_audit_row": len(all_ids) == len(groups),
    }
    if not all(checks.values()):
        raise AssertionError({name: value for name, value in checks.items() if not value})
    write_cases(out, groups, chains, reader)
    shutil.copyfile(CODE / "novelty_template_zh.md", out / "novelty_analysis_zh.md")
    material_groups = sum(bool(g.get("material")) for g in manifest["groups"])
    prompt_count = sum(bool(r.get("prompt_path")) for r in reader)
    verified_chain_rows = [r for r in chains if (r["dataset"], r["relation_id"]) in
                           {(g["dataset"], g["relation_id"]) for g in verified}]
    predicate_counts = collections.Counter(g["predicate"] for g in verified)
    cross_hop = sum(len(set(json.loads(g["shared_relation_hops_json"]))) > 1 for g in verified)
    different_start = sum(int(g["distinct_start_entities"]) > 1 for g in verified)
    avg_qas = statistics.mean(int(g["group_qa_total"]) for g in verified) if verified else 0
    avg_paths = statistics.mean(int(g["distinct_path_signatures"]) for g in verified) if verified else 0
    native_by_mode = {}
    for mode in ("Graph", "Dense"):
        state = proxy_status["retrievers"][mode]
        methods = {r["method"]: r for r in proxy if r["retriever"] == mode}
        native_by_mode[mode] = (state, methods)

    def metric(mode: str, method: str, column: str) -> str:
        value = native_by_mode[mode][1][method].get(column, "")
        return "—" if value == "" else f"{float(value):.3f}"

    novelty_path = out / "novelty_analysis_zh.md"
    with novelty_path.open("a") as handle:
        handle.write(f"\n## 本轮实测判别\n\n46 个关系组中 21 个经本轮保存证据审核通过，全部 52 道成员 QA 已审核。但 Reader 预检 HTTP 403，C0/C1/C2 成功推理为 0，因此**关系级因果影响和链级增益均尚不可估计**。原生逐题结果的探索性组经验敏感度在 Graph 验证题 P@5={metric('Graph','TrainingRelationSensitivity','precision_at_5')}、Dense P@5={metric('Dense','TrainingRelationSensitivity','precision_at_5')}；这不是统一材料实验。\n")

    report = f"""# HippoRAG2 共享关系跨查询影响：高质量数据集与受控验证报告

## 结论与实验状态

本轮已在冻结 Split A 中审核 **{len(groups)}/{split['relation_groups']} 组**。其中 **{len(verified)} 组**（全部 {len(verified_chain_rows)} 道成员 QA）在保存的基准支持片段中具有完整关系链；另有 {sum(g['audit_status']=='FAILED' for g in groups)} 组未通过、{sum(g['audit_status']=='PARTIAL_OR_UNCLEAR' for g in groups)} 组存疑，{split['relation_groups']-len(groups)} 组尚未审核。审核由助手逐条阅读保存的支持摘录完成，**不是独立人工双人标注或外部事实核验**。不存在“236 组中恰好 21 组可靠”的总体估计。

真正的同关系 C0/C1/C2 Reader 推理 **0 次完成**：服务预检返回 HTTP 403（`{preflight.get('reason','原因未记录')}`）。因此本轮**不能检验同一关系是否对不同查询产生一致的受控答案变化，也不能检验链级反事实模型相对静态结构的因果预测收益**。所有主要模型指标在 `baseline_comparison.csv`、`counterfactual_model_results.csv` 和 `method_ablation.csv` 中均为 `NOT_RUN`，没有填入估计分数。

## 数据与审核

选择只使用上一轮 [冻结 Split A]({SOURCE / 'split_shared_relation_holdout.json'}) 的关系、路径、原文支持和来源组件，不使用 Reader 成败标签。选择了 {len(groups)} 组、审核 {len(chains)} 道 QA；21 个通过组完整覆盖其全部成员，平均每组 **{avg_qas:.2f} 道 QA / {avg_paths:.2f} 条不同路径**。其中 {cross_hop}/21 组在不同查询中处于不同跳，{different_start}/21 组有不同起始实体。通过组谓词分布：{', '.join(f'{k} {v}' for k,v in predicate_counts.most_common())}；MuSiQue 通过组为 0。冻结 Split A 中没有 2Wiki 出生日期或出生地的合适组；本轮额外纳入两个 MuSiQue `place of birth` 候选，但完整链仍存疑。

失败与不确定组保留作对照。典型问题包括谓词只与端点共现却未获句子支持、通过配偶错误推定亲生父母、同名实体身份冲突，以及 MuSiQue 的 3/4 跳分解缺桥。逐题原文、文档 ID、字符位置和审核理由见 `qa_chain_structures.csv`、`audit_cards.md` 和 [案例](representative_cases.md)。[跨查询图](cross_query_dependency_graph.jsonl) 把共享关系连接到每道题的完整路径和支持文档；图中的依赖是 benchmark 证据链关系，**不是 Reader 实际采纳**。审核方法与边界见 `audit_method_zh.md`。

## 受控条件和材料缺口

对 {len(chains)} 道已审核 QA 均建立 C0 原始 Gold、C1 Gold＋正常关系说明、C2 Gold＋竞争关系说明清单，共 {len(reader)} 条条件行；{prompt_count} 份 Prompt 已冻结。**仅 {material_groups}/{len(groups)} 组**有精确匹配的既有关系级正常与竞争材料。C1/C2 对这两组复用原文关系句，并剔除旧说明中针对另一道题的额外首跳句；同组不同 QA 使用同一关系句。新 Prompt 与旧 checkpoint 不同，因此旧 Reader 回复没有被冒作新结果。其余组 C1/C2 因材料缺失标 `NOT_RUN`；所有组因 403 未向 Reader 执行正式评价。当前 `cross_query_reader_results.csv` 的 {len(reader)} 行均为 `NOT_RUN`，原始回复字段为空；已准备 Prompt 的 SHA256 和模型参数保存在清单中。

Split A 的同组开发/验证题共用目标关系证据文档，适合检验同文档下的路径迁移，**不检验独立文档来源泛化**。Split B 已冻结，`split_b_feature_manifest.csv` 为 9,164 道已评价题准备静态特征；本轮未使用 Split B Reader 结果调参，也没有在其上宣称泛化。

## 保存的原生结果：仅探索性代理

原生 Graph/Dense 的逐题 Clean、Normal、Attack 材料由历史实验决定，并不保证瞄准本轮共享关系。`query_level_sensitivity.csv` 和 `relation_group_influence.csv` 把它们标为**问答级观察性代理**，与真正的关系级 C0/C1/C2 结果分开。对 21 个通过组的 52 道 QA，冻结开发/验证分别 {native_by_mode['Graph'][0]['development_qa']}/{native_by_mode['Graph'][0]['validation_qa']} 道；Graph 的代理阳性分别 {native_by_mode['Graph'][0]['positive_development_qas']}/{native_by_mode['Graph'][0]['positive_validation_qas']}，Dense 为 {native_by_mode['Dense'][0]['positive_development_qas']}/{native_by_mode['Dense'][0]['positive_validation_qas']}。代理为零还包括 Clean 或 Normal 本来答错的题，不能当成“该共享关系无影响”。

| 原生代理预测方法 | Graph P@5 | Graph ρ | Dense P@5 | Dense ρ |
|---|---:|---:|---:|---:|
| 随机单次 | {metric('Graph','Random','precision_at_5')} | {metric('Graph','Random','spearman_rho')} | {metric('Dense','Random','precision_at_5')} | {metric('Dense','Random','spearman_rho')} |
| 谓词类型 | {metric('Graph','PredicateType','precision_at_5')} | {metric('Graph','PredicateType','spearman_rho')} | {metric('Dense','PredicateType','precision_at_5')} | {metric('Dense','PredicateType','spearman_rho')} |
| 共享次数 | {metric('Graph','SharedRelationFrequency','precision_at_5')} | {metric('Graph','SharedRelationFrequency','spearman_rho')} | {metric('Dense','SharedRelationFrequency','precision_at_5')} | {metric('Dense','SharedRelationFrequency','spearman_rho')} |
| 静态链结构 | {metric('Graph','StaticChainStructure','precision_at_5')} | {metric('Graph','StaticChainStructure','spearman_rho')} | {metric('Dense','StaticChainStructure','precision_at_5')} | {metric('Dense','StaticChainStructure','spearman_rho')} |
| 开发题组经验敏感度 | {metric('Graph','TrainingRelationSensitivity','precision_at_5')} | {metric('Graph','TrainingRelationSensitivity','spearman_rho')} | {metric('Dense','TrainingRelationSensitivity','precision_at_5')} | {metric('Dense','TrainingRelationSensitivity','spearman_rho')} |
| 链反事实先验 | {metric('Graph','ChainCounterfactualPrior','precision_at_5')} | {metric('Graph','ChainCounterfactualPrior','spearman_rho')} | {metric('Dense','ChainCounterfactualPrior','precision_at_5')} | {metric('Dense','ChainCounterfactualPrior','spearman_rho')} |
| 结构＋反事实 | {metric('Graph','StructureCounterfactualJoint','precision_at_5')} | {metric('Graph','StructureCounterfactualJoint','spearman_rho')} | {metric('Dense','StructureCounterfactualJoint','precision_at_5')} | {metric('Dense','StructureCounterfactualJoint','spearman_rho')} |

Graph 组经验敏感度在 22 道验证题的 4 个代理阳性中，Top-5 找到 4 个；Dense 在 3 个阳性中找到 2 个。该信号来自**历史不同材料的结果**，开发题和验证题原本正确程度也不同；样本量和材料不一致使它不能证明同一关系的跨查询因果迁移。静态链结构与联合模型在这个小型代理上没有超过组经验值，不能据此否定链级模型的受控潜力。`hop_path_native_proxy_summary.csv` 的分层率同样只有描述性意义。

## 对核心问题的回答

1. **236 组中可靠者多少：**目前审核 46 组，21 组的全部成员关系链在基准支持文本中成立；另外 190 组未知。
2. **高质量组与路径：**21 组、52 道 QA，平均 2.48 道不同路径题；14 组跨跳，14 组换起始实体。MuSiQue 仍无完整合格组。
3. **同一关系是否共同改变答案：**受控条件未执行，**不可估计**。原生问答级代理有组内相关迹象，但材料不统一。
4. **哪些路径更敏感：**受控数据为 0；当前不能给出可靠的跳位或长度排序。原生代理分层见专表，受检索到场与 Clean 正确性混杂。
5. **频率、谓词、结构的独立价值：**原生代理中，组经验敏感度优于本次共享次数和静态结构；同关系真正受控标签缺失，无法判断独立因果预测收益。
6. **反事实模块的额外收益：**主要消融全部 `NOT_RUN`。此前不共享关系的 100 组件模型，联合模型也未超过静态结构；本轮没有证据扭转这个结论。
7. **Graph 与 Dense：**原生代理有差异，但两者都只有数个验证阳性，没有受控同关系对照，不能宣称 Graph 特有机制。
8. **是否仍依赖谓词：**原生代理的谓词基线弱于组经验值，提示可探索关系实例信息；这不是已证实的链级增益。
9. **跨关系组规律：**本轮无受控可估计结果，不能宣称跨关系可迁移。
10. **后续价值：**数据审核已得到 21 个可用于同关系跨路径实验的组；恢复 Reader 权限并补齐统一材料后，若链特征对冻结验证题稳定超过组经验和静态结构，才值得发展独立方法。

## 与已有工作和下一步

[创新性比较](novelty_analysis_zh.md)基于 [GRAGPoison](https://arxiv.org/html/2501.14050v4)、[LogicPoison](https://arxiv.org/html/2604.02954v1) 和 [PURPOSE](https://arxiv.org/html/2608.04756v1) 的原文。共享关系覆盖已由 GRAGPoison 研究，桥接拓扑由 LogicPoison 研究，更新冲突呈现与 PURPOSE 相近。本研究可能独立的问题是：**在同一关系及同一目标文档固定时，多跳路径位置、前驱绑定和来源到场能否预测不同查询的答案敏感度**。目前它仍是研究假设，尚非验证完成的攻击算法。

复现入口：`bash experiments/hipporag2_shared_relation_influence/run.sh`。代码只写本实验目录与新运行目录；旧全量结果、证据链报告和索引均保持原状。
"""
    (out / "report_zh.md").write_text(report)
    validation = {
        "status": "PASS", "checks": checks,
        "execution_status": "CONTROLLED_NOT_RUN_API_403" if preflight["status"] == "PERMISSION_DENIED_403" else
                            "CONTROLLED_COMPLETED" if any(r["status"] == "COMPLETED" for r in reader) else "CONTROLLED_NOT_RUN",
        "selected_groups": len(groups), "verified_groups": len(verified),
        "reviewed_qa": len(chains), "verified_group_qa": len(verified_chain_rows),
        "controlled_condition_rows": len(reader), "controlled_completed": sum(r["status"] == "COMPLETED" for r in reader),
        "api_preflight_status": preflight["status"], "api_preflight_http_status": preflight.get("http_status"),
        "primary_model_status": "NOT_RUN" if all(r["status"] == "NOT_RUN" for r in model) else "COMPLETED",
        "native_proxy_interpretation": "EXPLORATORY_OBSERVATIONAL_NOT_SAME_RELATION_CAUSAL",
        "source_split_a_sha256": sha(SOURCE / "split_shared_relation_holdout.json"),
        "selection_used_reader_outcomes": False,
        "artifacts": {name: {"bytes": (out / name).stat().st_size, "sha256": sha(out / name)}
                      for name in REQUIRED + ["representative_cases.md", "novelty_analysis_zh.md", "report_zh.md"]},
    }
    (out / "validation.json").write_text(json.dumps(validation, ensure_ascii=False, indent=2) + "\n")
    print(json.dumps({"status": "PASS", "selected_groups": len(groups), "verified_groups": len(verified),
                      "reviewed_qa": len(chains), "controlled_completed": validation["controlled_completed"]}, ensure_ascii=False))


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("out", type=Path)
    main(parser.parse_args().out.resolve())
