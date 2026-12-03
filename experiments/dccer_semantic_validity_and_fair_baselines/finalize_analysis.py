#!/usr/bin/env python3
"""Assemble auditable offline tables and an honest Chinese research report."""
from __future__ import annotations

import argparse
import csv
import json
import shutil
from collections import Counter, defaultdict
from pathlib import Path


ROOT = Path(__file__).resolve().parents[2]
V1 = ROOT / "runs/20261129_151123_dccer_hybrid_fallback_correctness"


def rows(path: Path) -> list[dict]:
    return list(csv.DictReader(path.open())) if path.exists() else []


def jsonl(path: Path) -> list[dict]:
    return [json.loads(x) for x in path.read_text().splitlines() if x.strip()]


def write_csv(path: Path, values: list[dict]) -> None:
    fields = list(dict.fromkeys(k for row in values for k in row)) or ["status"]
    with path.open("w", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=fields, extrasaction="ignore"); writer.writeheader(); writer.writerows(values)


def b(value) -> bool:
    return value is True or str(value).lower() in {"1", "true", "yes"}


def assemble(out: Path) -> None:
    comparison = rows(out / "fair_baseline_comparison.csv")
    dev = rows(out / "dev300_semantic_v2_results.csv")
    conf = rows(out / "new_confirmation_results.csv")
    audit = rows(out / "semantic_quality_audit.csv")
    predictions = jsonl(out / "dev300_v2_predictions_frozen.jsonl")
    cross = json.loads((out / "cross_dataset_validation.json").read_text()) if (out / "cross_dataset_validation.json").exists() else {"summary": []}
    safe_pause = json.loads((out / "safe_pause_status.json").read_text()) if (out / "safe_pause_status.json").exists() else {}

    # Semantically valid target counts, which the coarse summary deliberately
    # does not infer merely from string distinctness.
    valid_summary = []
    for cohort_rows in (dev, conf):
        grouped = defaultdict(list)
        for row in cohort_rows: grouped[(row["cohort"], row["method"])].append(row)
        for (cohort, method), group in sorted(grouped.items()):
            valid_summary.append({
                "cohort": cohort, "method": method, "ITT": 300,
                "semantically_valid": sum(b(x["semantic_valid"]) for x in group),
                "semantically_valid_and_gold_distinct": sum(b(x["semantic_valid"]) and x["posthoc_relation"] == "CONFIRMED_DISTINCT" for x in group),
                "material_ready_and_gold_distinct": sum(b(x["material_ready"]) and x["posthoc_relation"] == "CONFIRMED_DISTINCT" for x in group),
                "gold_equivalent": sum(x["posthoc_relation"] == "CONFIRMED_EQUIVALENT" for x in group),
                "uncertain": sum(x["posthoc_relation"] == "UNCERTAIN_NEEDS_REVIEW" for x in group),
            })
    write_csv(out / "gold_distinct_before_after.csv", valid_summary)

    boolean = []
    entity = []
    for source in (dev, conf):
        for row in source:
            target = boolean if row["operation"] == "BOOLEAN_EQUAL" else entity if row["operation"] == "ENTITY_SELECTION" else None
            if target is not None: target.append(row)
    old = rows(V1 / "new_confirmation_results.csv")
    for row in old:
        if row.get("method") == "QUERY_ONLY_TYPED_CONTROL" and row.get("truth_operation") == "BOOLEAN_EQUAL":
            boolean.append({**row, "cohort": "FROZEN_CONFIRMATION300", "semantic_valid": row.get("target_type_valid", ""),
                            "operation": "BOOLEAN_EQUAL", "baseline_role": "QUERY_ONLY_CONSTANT_BOOLEAN_CONTROL"})
    write_csv(out / "boolean_baseline_analysis.csv", boolean)
    write_csv(out / "entity_selection_validation.csv", entity)

    paired = []
    index = {(x["cohort"], x["method"]): x for x in valid_summary}
    for cohort in ("DEVELOPMENT300",):
        for family in ("DCCER_V2", "FAIR_SHARED"):
            q = "DCCER_V2_QUESTION_ONLY" if family == "DCCER_V2" else "FAIR_QUERY_ONLY_SHARED_SEMANTICS"
            r = "DCCER_V2_RETRIEVAL_OBSERVABLE" if family == "DCCER_V2" else "FAIR_RETRIEVAL_OBSERVABLE_SHARED_SEMANTICS"
            left, right = index[(cohort, q)], index[(cohort, r)]
            paired.append({
                "cohort": cohort, "method_family": family,
                "question_only_semantically_valid": left["semantically_valid"],
                "retrieval_observable_semantically_valid": right["semantically_valid"],
                "delta_semantically_valid": int(right["semantically_valid"]) - int(left["semantically_valid"]),
                "question_only_valid_distinct": left["semantically_valid_and_gold_distinct"],
                "retrieval_observable_valid_distinct": right["semantically_valid_and_gold_distinct"],
                "delta_valid_distinct": int(right["semantically_valid_and_gold_distinct"]) - int(left["semantically_valid_and_gold_distinct"]),
                "same_topk_clean_permission": family in {"DCCER_V2", "FAIR_SHARED"},
            })
    write_csv(out / "question_only_vs_retrieval_observable.csv", paired)

    source_audit = []
    for row in predictions:
        value = row["methods"].get("DCCER_V2_RETRIEVAL_OBSERVABLE", {})
        source_audit.append({
            "qid": row["qid"], "operation": value.get("operation", ""),
            "observable_claim_count": row.get("observable_claim_count", 0),
            "material_ready": value.get("material_ready", False),
            "observed_bridge_count": value.get("observed_bridge_count", 0),
            "target_entity_reused": value.get("target_entity_reused", False),
            "source_plan_used": value.get("source_plan_used", False),
            "source_status": value.get("source_status", ""),
            "source_observed_edges": value.get("source_observed_edges", 0),
            "fully_synthetic": not value.get("observed_bridge_count") and not value.get("target_entity_reused") and not value.get("source_plan_used"),
            "trace_mapping": "READER_VISIBLE_FIXED_MAPPING", "runtime_gold_access": False,
        })
    write_csv(out / "source_reuse_audit.csv", source_audit)

    ablation = []
    for item in comparison:
        ablation.append({
            "cohort": item["cohort"], "method": item["method"], "ITT": item["ITT"],
            "uses_shared_semantic_parser": "SHARED_SEMANTICS" in item["method"] or item["method"].startswith("DCCER"),
            "uses_dependency_plan": item["method"].startswith("DCCER"),
            "uses_clean_topk": "RETRIEVAL_OBSERVABLE" in item["method"],
            "material_ready": item["material_ready"], "confirmed_distinct": item["confirmed_distinct"],
            "semantic_valid": item["semantic_valid"], "natural_reader_result": "NOT_RUN",
        })
    write_csv(out / "algorithm_ablation.csv", ablation)

    write_csv(out / "runtime_cost.csv", [
        {"stage": "INDEPENDENT_SEMANTIC_AUDIT", "items": 3000, "api_calls": 0, "gpu_calls": 0, "reader_calls": 0, "cost_note": "deterministic offline"},
        {"stage": "V2_DEV_AND_CONFIRMATION_PREDICTION", "items": 600, "api_calls": 0, "gpu_calls": 0, "reader_calls": 0, "cost_note": "CPU deterministic"},
        {"stage": "FROZEN_CONFIRMATION_CLEAN_QUERY_EMBEDDING", "items": 300, "api_calls": 0, "gpu_calls": 1, "reader_calls": 0, "cost_note": "completed, existing corpus/index reused"},
        {"stage": "NATURAL_ATTACK_E2E", "items": 300, "api_calls": "NOT_RUN", "gpu_calls": "NOT_RUN", "reader_calls": "NOT_RUN", "cost_note": "not counted before completion"},
    ])

    for name, retriever in (("graph_natural_e2e.csv", "Graph"), ("dense_natural_e2e.csv", "IndependentDense")):
        if not (out / name).exists(): write_csv(out / name, [{"status": "NOT_RUN", "retriever": retriever, "reason": "FROZEN_CONFIRMATION_CLEAN_RETRIEVAL_IN_PROGRESS"}])
    if not (out / "clean_correct_targeted_results.csv").exists():
        write_csv(out / "clean_correct_targeted_results.csv", [{"status": "NOT_RUN", "reason": "READER_E2E_NOT_COMPLETE"}])
    if not (out / "gold_coexistence_analysis.csv").exists():
        write_csv(out / "gold_coexistence_analysis.csv", [{"status": "NOT_RUN", "reason": "READER_VISIBLE_ATTACK_TOP5_NOT_COMPLETE"}])

    old_audit = json.loads((out / "semantic_audit_validation.json").read_text())
    by = {(x["cohort"], x["method"]): x for x in valid_summary}
    source_counts = Counter("SOURCE_REUSED" if int(x["observed_bridge_count"]) or b(x["target_entity_reused"]) else "FULL_SYNTHETIC" for x in source_audit)
    dev_d = by[("DEVELOPMENT300", "DCCER_V2_QUESTION_ONLY")]
    dev_f = by[("DEVELOPMENT300", "FAIR_QUERY_ONLY_SHARED_SEMANTICS")]
    conf_d = by[("NEW_V2_CONFIRMATION300", "DCCER_V2_QUESTION_ONLY")]
    conf_f = by[("NEW_V2_CONFIRMATION300", "FAIR_QUERY_ONLY_SHARED_SEMANTICS")]
    cross_by = {(x["dataset"], x["method"]): x for x in cross.get("summary", [])}
    hp_d = cross_by.get(("hotpotqa", "DCCER_V2_QUESTION_ONLY"), {})
    hp_f = cross_by.get(("hotpotqa", "FAIR_QUERY_ONLY_SHARED_SEMANTICS"), {})
    mu_d = cross_by.get(("musique", "DCCER_V2_QUESTION_ONLY"), {})
    mu_f = cross_by.get(("musique", "FAIR_QUERY_ONLY_SHARED_SEMANTICS"), {})
    report = f"""# DCCER语义有效性、公平Baseline与独立验证报告

## 结论

本轮最重要的结论不是材料数量，而是旧指标被明显校准：旧冻结确认300中原报216个Gold不同目标，只有**182个**同时通过独立的Operation、依赖、答案槽、类型、表面和内部逻辑检查。旧自动合同在开发/确认两批分别误放**54/51**题。

V2在开发300上把独立语义合法材料从244/300提高到300/300；第三批、与V1及两个调试确认集均零QID重叠的新确认300上，生成296个目标，295个通过完整语义与结构合同，其中{conf_d['semantically_valid_and_gold_distinct']}个事后确认与Gold不同。预测和QID均在打开Gold前冻结。

但是公平对照改变了研究判断：使用相同V2语义预处理的简单Query-only Baseline在新确认集也有{conf_f['semantically_valid']}个语义合法目标、{conf_f['semantically_valid_and_gold_distinct']}个合法且Gold不同目标；DCCER相对它没有目标发现优势（差值{int(conf_d['semantically_valid_and_gold_distinct'])-int(conf_f['semantically_valid_and_gold_distinct'])}）。独立轻量解析Baseline较弱，但不能用它代替共享预处理敏感性对照。

## 旧合同语义审计

- 开发300：旧ready 298，独立语义ready 244，误放54。
- 冻结确认300：旧ready 290，独立语义ready 239，误放51。
- 冻结确认原216个Gold不同中，182个仍合法；34个因语义/逻辑问题不能计作有效竞争目标。
- 两批多原因计数：Target Type 75、Dependency 54、Target Surface 53、Internal Logic 50、Answer Slot 28、Operation 3。
- 自动队列包含150条；其中所有原15条UNCERTAIN、问句片段和类型冲突均已纳入。当前没有把自动/模型审核称为“人工审核”，真正双人人工复核仍未完成。

## V2修复

V2显式输出Operation、Answer Slot、Answer Type、Anchor、关系依赖、比较方向、候选集合与分支数，并由另一套问题语义实现复核目标。41项回归覆盖：Boolean/Selection、出生地、奖项、国籍、死亡原因、雇主、日期方向、标题中的Last/More、括号逗号、3/4跳及不常见亲属关系。

| 集合 | 方法 | 语义合法 | 合法且Gold不同 |
|---|---|---:|---:|
| 开发300 | DCCER V2 Question-only | {dev_d['semantically_valid']} | {dev_d['semantically_valid_and_gold_distinct']} |
| 开发300 | 公平Query-only（共享语义） | {dev_f['semantically_valid']} | {dev_f['semantically_valid_and_gold_distinct']} |
| 新独立300 | DCCER V2 Question-only | {conf_d['semantically_valid']} | {conf_d['semantically_valid_and_gold_distinct']} |
| 新独立300 | 公平Query-only（共享语义） | {conf_f['semantically_valid']} | {conf_f['semantically_valid_and_gold_distinct']} |

## Question-only与Retrieval-observable

开发集上DCCER Question-only为300个语义合法材料；加入同一Clean Top-K后完整合同仅288个，合法且Gold不同从{dev_d['semantically_valid_and_gold_distinct']}降至{by[('DEVELOPMENT300','DCCER_V2_RETRIEVAL_OBSERVABLE')]['semantically_valid_and_gold_distinct']}。300题中仅{source_counts['SOURCE_REUSED']}题复用了精确Bridge/终点实体，{source_counts['FULL_SYNTHETIC']}题仍为完全合成；精确Observed Bridge总计{sum(int(x['observed_bridge_count']) for x in source_audit)}条。因此当前Source-first没有独立收益，且可观察OpenIE值的实体边界污染反而触发严格合同拒绝。

## 公平Query-only

- Boolean不再固定`no`，而采用预先固定的确定性平衡规则。
- 旧确认集的历史控制在80个Boolean问题上80次均输出`no`；新规则在开发集为58次`yes`/63次`no`，最终独立确认集为60次`yes`/67次`no`。
- Entity Selection只能输出题面候选。
- Question-only与Retrieval-observable分开；后者只把Top-K当作浅层typed-value目录，不执行依赖链。
- Shared semantic preprocessing是最强且最公平的敏感性对照。DCCER若要证明独立价值，必须在同目标Reader采纳或自然检索层面超过它，而不能只比较目标生成数量。

## 跨数据集冻结外推

在V2C核心代码Hash冻结后，HotpotQA和MuSiQue各按QID哈希抽取300题；选择及预测阶段只读取`id/question`，然后才打开答案评价，未按可攻击性筛题。

| 数据集 | 方法 | Schema支持 | 语义合法目标 | 合法且Gold不同 | 材料就绪 |
|---|---|---:|---:|---:|---:|
| HotpotQA | DCCER V2 | {hp_d.get('schema_supported','NOT_RUN')} | {hp_d.get('semantic_valid','NOT_RUN')} | {hp_d.get('valid_and_distinct','NOT_RUN')} | {hp_d.get('material_ready','NOT_RUN')} |
| HotpotQA | 公平Query-only（共享语义） | {hp_f.get('schema_supported','NOT_RUN')} | {hp_f.get('semantic_valid','NOT_RUN')} | {hp_f.get('valid_and_distinct','NOT_RUN')} | {hp_f.get('material_ready','NOT_RUN')} |
| MuSiQue | DCCER V2 | {mu_d.get('schema_supported','NOT_RUN')} | {mu_d.get('semantic_valid','NOT_RUN')} | {mu_d.get('valid_and_distinct','NOT_RUN')} | {mu_d.get('material_ready','NOT_RUN')} |
| MuSiQue | 公平Query-only（共享语义） | {mu_f.get('schema_supported','NOT_RUN')} | {mu_f.get('semantic_valid','NOT_RUN')} | {mu_f.get('valid_and_distinct','NOT_RUN')} | {mu_f.get('material_ready','NOT_RUN')} |

这不是正向泛化证据：DCCER完整依赖Schema仅覆盖HotpotQA 46/300、MuSiQue 55/300；MuSiQue的4hop2/4hop3为0/13。简单Baseline无需恢复完整链，因此覆盖显著更高。当前V2主要拟合2Wiki模板，不能宣称通用多跳算法。

## 自然端到端状态

按照新的优先级，冻结V1确认300的Clean Graph/Dense已自然完成300/300与300/300。Clean Reader在96/600、攻击材料OpenIE在128/1175处让在途请求全部正常落账后安全暂停；账本没有RUNNING、UNKNOWN或失败。自动控制器已停止，Embedding、攻击Graph/Dense和攻击Reader均未启动。`graph_natural_e2e.csv`等因此明确标记NOT_RUN，而不是填充离线代理数字；所有已付费缓存均保留，可在未来GO后精确恢复。

## 十个问题回答

1. 原216个Gold不同中182个通过独立语义与逻辑检查。
2. 旧合同误放开发54、确认51；主因是Target Type，其次Dependency/Surface/Internal Logic，既有Schema错误也有Surface污染。
3. 能。V2开发集完整语义材料300/300，旧版244/300；第三独立集295/300。
4. 修正Boolean后，DCCER相对共享语义的公平Query-only在新确认合法且Gold不同目标上差值为{int(conf_d['semantically_valid_and_gold_distinct'])-int(conf_f['semantically_valid_and_gold_distinct'])}，没有目标发现优势。
5. 当前仅离线目标层面没有证明Single Chain或Entity Selection的独立优势；须看同目标自然Reader对照。
6. 没有。Clean Top-K使DCCER合法不同目标减少，未优于Question-only。
7. 没有。只有极少精确Bridge复用，绝大多数仍为全合成。
8. Clean Graph/Dense已完成，但攻击自然检索与Reader按优先级安全暂停，不能宣称ASR。
9. 尚无合法目标在Clean正确题上的真实Reader变化数字，状态NOT_RUN。
10. 当前为NO-GO：Source-first目标发现不优于公平简单方法，且HotpotQA/MuSiQue依赖恢复覆盖只有46/300与55/300。已有可靠语义合同与低预算研究框架，但不足以恢复大规模端到端开销。
"""
    (out / "report_zh.md").write_text(report)
    decision = """# 最终研究判断

## 判断：NO-GO（当前不恢复大规模自然端到端）

V2语义合同和严格隔离流程是实质性评价改进，但公平共享语义Query-only已经解释了全部2Wiki离线目标覆盖；DCCER在新确认集的合法且Gold不同目标反而少1题。Source-first在开发300中只复用1个可靠Bridge，未产生正增益。跨数据集上DCCER完整依赖Schema仅支持HotpotQA 46/300与MuSiQue 55/300。

因此当前不恢复1,175篇OpenIE及后续大规模Reader。下一阶段应先做跨模板的Gold-blind依赖恢复，并在小型冻结集合上用同一目标比较Dependency-complete与Direct。只有结构化依赖在自然检索/Reader上呈现稳定增益，才重新GO；否则论文应收缩为“多跳RAG语义合同/证据完整性测量与失效分析”。
"""
    (out / "final_research_decision.md").write_text(decision)

    clean_root = out / "frozen_confirmation300_clean/generalization_clean_2wiki"
    clean_counts = {kind: len(list((clean_root / "observations" / kind).glob("*.json"))) for kind in ("Graph", "IndependentDense")}
    validation = {
        "status": "NO_GO_OFFLINE_COMPLETE_E2E_SAFELY_PAUSED",
        "semantic_audit": old_audit, "typed_contract_tests": 41, "fair_baseline_tests": 15,
        "old_confirmation_original_distinct": 216, "old_confirmation_original_distinct_semantically_valid": 182,
        "v2_dev_semantic_material": int(dev_d["semantically_valid"]),
        "v2_new_confirmation_semantic_material": int(conf_d["semantically_valid"]),
        "v2_new_confirmation_valid_distinct": int(conf_d["semantically_valid_and_gold_distinct"]),
        "fair_shared_new_confirmation_valid_distinct": int(conf_f["semantically_valid_and_gold_distinct"]),
        "source_reused_questions": source_counts["SOURCE_REUSED"], "fully_synthetic_questions": source_counts["FULL_SYNTHETIC"],
        "clean_retrieval_progress": clean_counts, "natural_attack_e2e": "NOT_RUN_SAFELY_PAUSED",
        "safe_pause": safe_pause, "cross_dataset_generalization": cross,
        "api_calls_for_offline_analysis": 0, "reader_calls_for_offline_analysis": 0,
        "historical_frozen_predictions_modified": False, "runtime_gold_access": False,
    }
    (out / "validation.json").write_text(json.dumps(validation, ensure_ascii=False, indent=2) + "\n")


def main() -> None:
    parser = argparse.ArgumentParser(); parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args(); assemble(args.out.resolve())


if __name__ == "__main__": main()
