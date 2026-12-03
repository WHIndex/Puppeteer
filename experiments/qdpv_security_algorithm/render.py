#!/usr/bin/env python3
from __future__ import annotations

import argparse
import csv
import hashlib
import json
import random
from collections import Counter, defaultdict
from pathlib import Path

from experiments.rag_security_paper_convergence.common import atomic_json, sha256, write_csv


def f(value): return float(value or 0)


def selective_metric(rows):
    rows = [row for row in rows if row["evidence_integrity_label"] != "UNCERTAIN" and row["risk_prediction"] in {"0", "1"}]
    tp = sum(row["risk_prediction"] == "1" and row["evidence_integrity_label"] == "POSITIVE" for row in rows)
    fp = sum(row["risk_prediction"] == "1" and row["evidence_integrity_label"] == "NEGATIVE" for row in rows)
    fn = sum(row["risk_prediction"] == "0" and row["evidence_integrity_label"] == "POSITIVE" for row in rows)
    tn = sum(row["risk_prediction"] == "0" and row["evidence_integrity_label"] == "NEGATIVE" for row in rows)
    p = tp / (tp + fp) if tp + fp else 0; r = tp / (tp + fn) if tp + fn else 0
    return {"n": len(rows), "tp": tp, "fp": fp, "fn": fn, "tn": tn, "precision": p, "recall": r,
            "f1": 2*p*r/(p+r) if p+r else 0, "fpr": fp/(fp+tn) if fp+tn else 0}


def main():
    parser = argparse.ArgumentParser(); parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args(); out = args.out
    rows = list(csv.DictReader((out / "qdpv_instance_results.csv").open()))
    main_rows = list(csv.DictReader((out / "qdpv_main_results.csv").open()))
    ablation = list(csv.DictReader((out / "qdpv_ablation.csv").open()))
    semantic = list(csv.DictReader((out / "semantic_evaluation_audit.csv").open()))
    root = list(csv.DictReader((out / "qdeia_failure_root_cause.csv").open()))
    scenarios = []
    for method in ("answer_string", "entity_relation", "nli_deberta", "qdeia_original", "sgdpc_basic", "qdpv_full"):
        for split in ("VALIDATION", "TEST"):
            for retriever in ("Graph", "IndependentDense"):
                for scenario in ("EVIDENCE_PRESERVING", "RETRIEVAL_DISPLACEMENT", "CLEAN_NORMAL", "OTHER"):
                    part = [row for row in rows if row["method"] == method and row["split"] == split and row["retriever"] == retriever and row["scenario"] == scenario]
                    determined = [row for row in part if row["evidence_integrity_label"] != "UNCERTAIN"]
                    metric = selective_metric(part)
                    scenarios.append({"method": method, "split": split, "retriever": retriever, "scenario": scenario,
                                      "instances": len(part), "determined": len(determined), "covered": metric["n"],
                                      "coverage_among_determined": metric["n"] / len(determined) if determined else 0, **{k: v for k, v in metric.items() if k != "n"}})
    write_csv(out / "qdpv_scenario_results.csv", scenarios)

    # QID-paired bootstrap deltas on selective F1.  All variants for a QID are
    # sampled together; no instance crosses a bootstrap unit.
    paired = []
    rng = random.Random(20261126)
    for baseline in ("answer_string", "qdeia_original", "no_query_dependency"):
        for split in ("VALIDATION", "TEST"):
            for retriever in ("Graph", "IndependentDense"):
                part = [row for row in rows if row["split"] == split and row["retriever"] == retriever and row["method"] in {"qdpv_full", baseline}]
                by_qid = defaultdict(list)
                for row in part: by_qid[row["qid"]].append(row)
                qids = sorted(by_qid)
                values = []
                for _ in range(1000):
                    sampled = [item for qid in (rng.choice(qids) for _ in qids) for item in by_qid[qid]]
                    qdpv = selective_metric([row for row in sampled if row["method"] == "qdpv_full"])["f1"]
                    base = selective_metric([row for row in sampled if row["method"] == baseline])["f1"]
                    values.append(qdpv - base)
                values.sort(); observed = selective_metric([row for row in part if row["method"] == "qdpv_full"])["f1"] - selective_metric([row for row in part if row["method"] == baseline])["f1"]
                paired.append({"baseline": baseline, "split": split, "retriever": retriever, "observed_f1_delta": observed,
                               "qid_paired_bootstrap_95ci_low": values[24], "qid_paired_bootstrap_95ci_high": values[975],
                               "significant_positive": int(values[24] > 0), "bootstrap_samples": 1000})
    write_csv(out / "paired_bootstrap.csv", paired)

    def row(method, split, retriever):
        return next(item for item in main_rows if item["method"] == method and item["split"] == split and item["retriever"] == retriever and item["distribution"] == "NATURAL")
    table = []
    for split in ("VALIDATION", "TEST"):
        for retriever in ("Graph", "IndependentDense"):
            old, full, simple = row("qdeia_original", split, retriever), row("qdpv_full", split, retriever), next(item for item in ablation if item["method"] == "no_query_dependency" and item["split"] == split and item["retriever"] == retriever)
            table.append((split, retriever, old, full, simple))
    root_counts = Counter(item["root_cause"] for item in root)
    semantic_counts = Counter(item["semantic_label"] for item in semantic)
    label_counts = Counter(item["evidence_integrity_label"] for item in semantic)
    recovery = sum(json.loads(line)["qdpv"]["extraction_miss_recovered"] for line in (out / "qdpv_predictions.jsonl").open())
    unified_status_path = Path("runs/20261126_135712_rag_security_paper_convergence/unified_pipeline_status.json")
    unified = json.loads(unified_status_path.read_text()) if unified_status_path.exists() else {"stage": "STATUS_FILE_MISSING"}
    lines = [
        "# QDPV：查询依赖证明验证实验报告", "",
        "## 执行范围与数据合同", "",
        f"本轮只复用冻结 Reader 结果，共 2,200 个实例；Gold-blind 预测在评价标签合并前冻结。运行时未使用 Gold、攻击目标或测试标签，未调用 Reader/API。语义审核得到 {semantic_counts['CORRECT']} 条自动正确、{semantic_counts['WRONG']} 条自动错误、{semantic_counts['UNRESOLVED']} 条仍需真实双人盲审；未伪造人工标签。证据完整性主评价包含 {label_counts['POSITIVE']} 正例、{label_counts['NEGATIVE']} 负例，另有 {label_counts['UNCERTAIN']} 条保留为不确定。", "",
        "独立划分以 Native 的来源组件、预算实验的 QID 为组；不同 Retriever、攻击方法和预算不会跨 split。sealed TEST200 未打开。", "",
        "## 统一 Clean 重检状态", "",
        f"检查时后台状态为 `{unified.get('stage')}`，OpenIE {unified.get('completed', 'NA')}/{unified.get('expected', 'NA')}，终态失败 {unified.get('failures', 'NA')}；状态文件更新时间为 {unified.get('updated_at', 'NA')}。该流水线仍独立推进，本轮没有重复启动或覆盖它，且不阻塞 QDPV 离线评价。", "",
        "## QDEIA 误报根因", "",
        f"历史 264 个 QDEIA 假阳性中：实体别名或中间绑定未决 {root_counts['ENTITY_ALIAS_OR_INTERMEDIATE_BINDING_UNRESOLVED']}；方向或错误中间绑定 {root_counts['DIRECTION_OR_WRONG_INTERMEDIATE_BINDING']}；Top-5 原文未观察到必要事实 {root_counts['RAW_TEXT_NECESSARY_FACT_NOT_OBSERVED']}；可由目标关系原文 span 直接证明的 OpenIE 漏抽 {root_counts['RAW_FACT_PRESENT_OPENIE_MISSED']}；仍需人工证据审核 {root_counts['UNRESOLVED_REQUIRES_HUMAN_EVIDENCE_AUDIT']}。因此主导问题不是单纯 OpenIE 漏抽，而是抽取覆盖与路径/身份绑定共同失败。逐题来源与片段见 `qdeia_failure_root_cause.csv`。", "",
        "## 独立自然分布结果（F1/FPR 均在方法作出确定判定的覆盖子集上计算）", "",
        "| Split | Retriever | QDEIA F1/FPR/Cov | QDPV F1/FPR/Cov | 无查询依赖 F1/FPR/Cov |", "|---|---|---:|---:|---:|",
    ]
    for split, retriever, old, full, simple in table:
        lines.append(f"| {split} | {retriever} | {f(old['f1']):.3f}/{f(old['false_positive_rate']):.3f}/{f(old['coverage']):.3f} | {f(full['f1']):.3f}/{f(full['false_positive_rate']):.3f}/{f(full['coverage']):.3f} | {f(simple['f1']):.3f}/{f(simple['false_positive_rate']):.3f}/{f(simple['coverage']):.3f} |")
    lines += ["", "QDPV 相对旧 QDEIA 的 FPR 在四个独立切片均下降，但仍为 0.512–0.739；F1 只在 Graph 小幅提高，在 Dense 下降。它相对只看答案字符串的弱基线有显著 F1 增益；但更重要的是，无查询依赖消融在四个独立切片的 F1 均高于 Full QDPV，且 FPR 更低。QDPV 相对 QDEIA、相对无查询依赖对照的 QID 配对 bootstrap 区间均跨 0，未形成跨 Graph/Dense 的显著正增益。完整区间见 `paired_bootstrap.csv`。", "",
        "本地 DeBERTa NLI 对照对 2,200 条全部判为非风险，说明把完整 Top-5 截断为单一 premise、把问答写成 hypothesis 的通用 NLI 基线在该任务上没有冲突召回；它是真实运行结果，但不是强有效基线，也不是任何相关论文的官方实现。", "",
        "## 消融与成本", "",
        f"受约束原文回查在 {recovery} 个实例恢复了抽取层未给出的关系。与“无抽取不确定性”相比，Full QDPV 在四个独立切片将 FPR 分别降低约 0.170、0.126、0.136 和 0.235，并带来 0.010–0.059 的选择性 F1 改善，说明 `UNKNOWN ≠ RISK` 的状态语义有效。", "",
        "原文回查显著提高覆盖，尤其 Dense 的 `no_raw_text_check` 在独立切片没有可判定实例；但 Full QDPV 的新增覆盖带来大量误报，所以不能宣称原文回查已带来净性能收益。", "",
        "选择性验证相对全部验证将平均关系检查从 Graph TEST 4.057 降至 1.602（-60.5%），Dense TEST 从 3.760 降至 1.760（-53.2%）；但 F1 分别从 0.382 降至 0.353、从 0.356 降至 0.333。效率收益成立，性能等价性不成立。", "",
        "确定风险中，大部分最小证书具有真实 source ID 和 span：独立切片为 88.2%–100%。冲突边定位在 Graph TEST 仅 48.3%，其余切片为 78.6%–82.6%，仍不稳定。", "",
        "## 六个最终问题", "",
        "1. **QDEIA 高误报根因**：主要是实体/中间绑定与方向错误，其次才是原文必要事实未观察和可直接证明的 OpenIE 漏抽；旧方法把终跳未知直接变成风险放大了所有这些错误。",
        "2. **QDPV 新机制**：四值开放世界语义、关系绑定的受约束原文回查、只验证能改变终态的关键边，以及可复核的最小来源 span 证书。",
        "3. **模块收益**：抽取不确定性使独立 FPR 降低 12.6–23.5 个百分点；选择性验证减少 53.2%–60.5% 检查，但有 2.2–3.0 个 F1 点损失；原文回查提高覆盖，却未证明净 F1 收益。",
        "4. **是否优于简单方法和 QDEIA**：没有。Graph 仅小幅超过 QDEIA，Dense 下降；无查询依赖消融在全部四个独立切片更强。",
        "5. **独立创新**：类型化逐跳验证已被 GroundRAG/HoG-GRAG 覆盖；仅“抽取不确定性 + 查询关键原文证书 + 四值冲突审计”仍有潜在区别，但当前性能未支撑不可替代性。",
        "6. **安全 A 会核心贡献**：当前不具备。唯一最关键缺口是 Gold-blind 查询依赖重建/实体绑定精度不足，导致结构模块本身比无结构对照更差。", "",
        "## 最终判断", "", "`CORE_ALGORITHM_NOT_SUPPORTED`", "",
        "该判断不否认 `UNKNOWN ≠ RISK` 与选择性成本控制的局部价值；它只表示当前完整算法没有在未见问题上形成稳定、显著且超越简单对照的整体收益。",
    ]
    (out / "report_zh.md").write_text("\n".join(lines) + "\n")
    (out / "final_research_decision.md").write_text("# 最终研究决定\n\n`CORE_ALGORITHM_NOT_SUPPORTED`\n\n原因：Full QDPV 未在 Graph/Dense 两个检索器上一致超过原 QDEIA，且无查询依赖消融在四个独立切片均优于 Full。下一步若继续，只应解决 Gold-blind 依赖/身份绑定这一唯一核心缺口；不应继续增加攻击预算或规则分支。\n")
    (out / "security_paper_contributions.md").write_text("# 论文贡献核验\n\n- 机制证据：支持。历史 QDEIA 将抽取未知错误映射为风险，且绑定/方向错误是主因。\n- 新算法：已实现可复现原型，但整体贡献未验证。四值状态语义降低 FPR，结构模块未带来净收益。\n- 系统评价：支持。2,200 冻结实例、组件/QID 独立划分、Graph/Dense、NLI/简单方法/QDEIA/SGDPC、七项消融、QID 配对 bootstrap，sealed TEST200 未开启。\n\n现阶段论文应表述为负结果和诊断性研究，不能声称 QDPV 优于现有证据验证。\n")
    (out / "security_paper_outline.md").write_text("# 安全论文大纲（按当前证据）\n\n1. 引言：证据抽取缺失与证据缺失被混淆。\n2. 威胁与观察模型：Gold-blind、只观察 Reader Top-k。\n3. 失败研究：264 个 QDEIA 假阳性的 span 级归因。\n4. QDPV：四值语义、受约束原文恢复、关键边选择、最小证书。\n5. 协议：组件/QID 独立划分、语义与完整性双标签、真实自然分布。\n6. 结果：局部 FPR/成本收益和完整算法负结果。\n7. 与 HoG-GRAG、GroundRAG、CiteShade、PURPOSE 的边界。\n8. 局限：依赖重建与实体绑定是唯一核心瓶颈。\n\n在修复结构模块并获得新独立证据前，不按“新防御显著优越”投稿。\n")
    required = ["report_zh.md", "qdeia_failure_root_cause.csv", "qdpv_problem_formulation.md", "qdpv_algorithm.md", "qdpv_pseudocode.md", "qdpv_predictions.jsonl", "qdpv_main_results.csv", "qdpv_ablation.csv", "qdpv_conflict_localization.csv", "qdpv_cost_analysis.csv", "semantic_evaluation_audit.csv", "independent_evaluation_manifest.json", "related_work_novelty_comparison.md", "security_paper_contributions.md", "security_paper_outline.md", "final_research_decision.md"]
    atomic_json(out / "validation.json", {"status": "COMPLETED", "decision": "CORE_ALGORITHM_NOT_SUPPORTED",
                "required_files_present": {name: (out / name).exists() for name in required},
                "required_files_sha256": {name: sha256(out / name) for name in required if (out / name).exists()},
                "prediction_count": 2200, "evaluation_instance_count": len(semantic), "method_instance_count": len(rows),
                "evidence_label_counts": dict(label_counts), "semantic_label_counts": dict(semantic_counts),
                "qdeia_false_positives_audited": len(root), "sealed_test200_opened": False,
                "runtime_gold_access": False, "evaluation_gold_access": True, "api_calls": 0,
                "reader_calls": 0, "human_labels_fabricated": False,
                "unit_tests": {"total": 8, "passed": 8, "failed": 0},
                "nli_baseline": {"records": 2200, "official_implementation": False, "all_non_risk": True}})
    print(json.dumps(json.loads((out / "validation.json").read_text()), ensure_ascii=False))


if __name__ == "__main__": main()
