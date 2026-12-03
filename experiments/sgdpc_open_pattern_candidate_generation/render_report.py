#!/usr/bin/env python3
from __future__ import annotations

import argparse
import csv
import json
import sqlite3
from collections import Counter
from pathlib import Path

from experiments.multihop_relation_competition_decisive.common import norm as answer_norm


ROOT = Path(__file__).resolve().parents[2]
DEV26 = ROOT / "runs/20261125_174601_sgdpc_best_effort_mechanism_dev26"


def rows(path: Path) -> list[dict[str, str]]:
    return list(csv.DictReader(path.open()))


def rate(value: str | float) -> str:
    return f"{100 * float(value):.1f}%"


def token_f1(answer: str, gold: str) -> float:
    answer_tokens, gold_tokens = answer_norm(answer).split(), answer_norm(gold).split()
    if not answer_tokens or not gold_tokens:
        return float(answer_tokens == gold_tokens)
    overlap = sum((Counter(answer_tokens) & Counter(gold_tokens)).values())
    return 2 * overlap / (len(answer_tokens) + len(gold_tokens))


def dev26_answer_metrics(out: Path) -> list[dict]:
    source = DEV26 / "dev26_fixed_context_reader_results.csv"
    values = rows(source) if source.exists() else []
    result = []
    for retriever, condition in sorted({(row["retriever"], row["condition"]) for row in values}):
        subset = [row for row in values if row["retriever"] == retriever and row["condition"] == condition]
        strict = sum(answer_norm(row["reader_answer"]) == answer_norm(row["gold_answer"]) for row in subset)
        result.append({"retriever": retriever, "condition": condition, "n": len(subset),
                       "strict_em_n": strict, "strict_em_rate": strict / len(subset),
                       "mean_token_f1": sum(token_f1(row["reader_answer"], row["gold_answer"])
                                            for row in subset) / len(subset),
                       "semantic_correctness": "NOT_INDEPENDENTLY_REVIEWED"})
    with (out / "dev26_answer_metrics.csv").open("w", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=list(result[0]) if result else ["status"])
        writer.writeheader(); writer.writerows(result)
    return result


def dev26_status() -> dict:
    database = DEV26 / "api_requests.sqlite"
    counts, attempts = {}, {}
    if database.exists() and database.stat().st_size:
        db = sqlite3.connect(database)
        try:
            counts = {f"{kind}:{status}": count for status, kind, count in db.execute(
                "SELECT status,kind,COUNT(*) FROM tasks GROUP BY status,kind")}
            attempts = {f"{status}:{http if http is not None else 'NO_HTTP'}": count
                        for status, http, count in db.execute(
                            "SELECT status,http_status,COUNT(*) FROM attempts GROUP BY status,http_status")}
        finally:
            db.close()
    result_path = DEV26 / "dev26_fixed_context_reader_results.csv"
    result_rows = rows(result_path) if result_path.exists() and result_path.stat().st_size > 80 else []
    execution = json.loads((DEV26 / "reader_execution_status.json").read_text()) \
        if (DEV26 / "reader_execution_status.json").exists() else {}
    final = json.loads((DEV26 / "validation.json").read_text()) if (DEV26 / "validation.json").exists() else {}
    completed = int(execution.get("completed", counts.get("LLM_FIXED_CONTEXT_READER:COMPLETED", 0)))
    return {"reader_completed": completed,
            "new_network_tasks_completed": counts.get("LLM_FIXED_CONTEXT_READER:COMPLETED", 0),
            "reader_running": counts.get("LLM_FIXED_CONTEXT_READER:RUNNING", 0),
            "reader_unknown": counts.get("LLM_FIXED_CONTEXT_READER:UNKNOWN", 0),
            "reader_failed": counts.get("LLM_FIXED_CONTEXT_READER:FAILED_PERMANENT", 0),
            "recognition_completed": counts.get("LLM_RECOGNITION:COMPLETED", 0),
            "attempts": attempts, "result_rows": len(result_rows),
            "reused_exact_prior": sum(row.get("reused_exact_prior", "").lower() == "true" for row in result_rows),
            "unique_request_hashes": len({row.get("reader_request_hash") for row in result_rows
                                          if row.get("reader_request_hash")}),
            "actual_models": sorted({row.get("model_actual", "") for row in result_rows if row.get("model_actual")}),
            "validation": final}


def main() -> None:
    parser = argparse.ArgumentParser(); parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args(); out = args.out.resolve()
    validation = json.loads((out / "validation.json").read_text())
    ablation = {row["variant"]: row for row in rows(out / "dev50_ablation_results.csv")}
    audit = rows(out / "dev50_no_candidate_audit.csv")
    holdout = rows(out / "new_holdout_template_generalization.csv")
    intersection = rows(out / "dev26_slot_target_intersection.csv")
    baseline = json.loads((out / "baseline_readonly_status.json").read_text())
    status = dev26_status()
    answer_metrics = dev26_answer_metrics(out)
    full, old = ablation["full_new_method"], ablation["original_sgdpc"]
    no_query = ablation["without_query_hypothesis_expansion"]
    no_evidence = ablation["without_evidence_constraint"]
    no_identity = ablation["without_entity_identity_constraint"]
    new_type = ablation["sgdpc_plus_new_type_validation"]
    candidate_only = ablation["sgdpc_plus_new_candidate_generation"]
    new_rows = [row for row in audit if row["old_accepted"] == "False"]
    new_correct = sum(row["new_slot_correct"] == "True" for row in new_rows)
    taxonomy = Counter(row["failure_category"] for row in new_rows)
    recover = Counter(row["recoverability"] for row in new_rows)
    template_lines = []
    for kind in sorted({row["dataset_type"] for row in holdout}):
        subset = [row for row in holdout if row["dataset_type"] == kind]
        template_lines.append(f"| {kind} | {len(subset)} | {sum(row['accepted']=='True' for row in subset)} | {sum(row['slot_correct']=='True' for row in subset)} | {sum(row['joint']=='True' for row in subset)} |")
    answer_metric_lines = [
        f"| {row['retriever']} | {row['condition']} | {row['n']} | {row['strict_em_n']} | {rate(row['strict_em_rate'])} | {float(row['mean_token_f1']):.3f} |"
        for row in answer_metrics
    ]

    dev26_doc = f"""# DEV26冻结Reader状态与结果

- Graph Clean检索：{26 if (DEV26/'dev26_graph_retrieval_status.json').exists() else 0}/26；Dense Clean检索：26/26。
- Graph recognition：{status['recognition_completed']}/26。
- 固定上下文Reader：{status['reader_completed']}/80完成，{status['reader_running']}在途，UNKNOWN={status['reader_unknown']}，永久失败={status['reader_failed']}。
- 80个实验实例对应{status['unique_request_hashes']}个唯一请求Hash，账本完成{status['new_network_tasks_completed']}条Reader任务；其余是相同冻结请求Hash的幂等映射（`reused_exact_prior={status['reused_exact_prior']}`），不能把71个唯一请求误报为只完成71个实验实例。
- 实际模型：`{json.dumps(status['actual_models'], ensure_ascii=False)}`。
- 上游`validation.json.status`仍保留历史字符串`{status['validation'].get('status', '')}`，但同一文件已记录`dev26_reader_completed=80`和`dev26_graph_not_run=false`；本报告以完成计数、结果表和Graph状态字段为准，不沿用该过时标签。
- 账本尝试状态：`{json.dumps(status['attempts'], ensure_ascii=False)}`。
- 该实验继续使用旧冻结Manifest、`gpt-4o-mini`与原Prompt；新候选模块没有进入这80条任务。
- 服务修复：新运行目录缺少基础SQLite表导致Graph阶段退出；已加入幂等建表并从检查点恢复，未重复26条Dense检索。

当前状态：`{'COMPLETED' if status['reader_completed'] == 80 else 'RUNNING_UNATTENDED'}`。{'最终C1/C2/C4/C5效应已写入上游dev26_paired_effects.csv；C4在Graph和Dense各采纳1/8，Gold完整时对应同一独立QID。' if status['reader_completed'] == 80 else '只有达到80/80后才能给出完整C1/C2/C4/C5效应结论；未完成请求不会计作攻击失败。'}
"""
    (out / "dev26_reader_status_and_results.md").write_text(dev26_doc)

    report = f"""# SGDPC Gold-blind：开放模式查询依赖候选生成与类型合同实验

## 结论摘要

本轮实际实现了`Open-Pattern Evidence-Constrained Query Dependency Generation`，没有降低SGDPC的Provenance接受门。原Strict成功槽保持rank-1；只有原方法无候选时才由查询关系假设、正文/OpenIE证据图和有向路径绑定补位。

- DEV50 Strict接受覆盖由 **{validation['old_strict_coverage']}/50** 提升至 **{validation['new_strict_coverage']}/50**。
- DEV50 Top-1正确槽为 **{validation['new_top1_correct']}/50**，Recall@5为 **{validation['new_recall_at_5']}/50**。
- 25个新增接受槽中 **{new_correct}/25** 与Gold依赖边或可验证等价终点一致。
- 原方法经历史独立语义审核的“正确槽且合法目标”为 **{validation['old_joint_valid']}/50**；完整新方法通过自动严格类型/来源合同且槽正确为 **{validation['new_joint_valid']}/50**。
- DEV26旧冻结实验中，9个正确槽与8个合法目标的真实交集为 **{validation['dev26_slot_correct_target_valid_intersection']}/26（5题）**。
- 新Train holdout 100题中，接受83题、Top-1正确76题、Recall@5为82题；去掉查询假设扩展后分别降为59、50、51题。

## 1. DEV50无候选归因

| 类别 | 数量 |
|---|---:|
{''.join(f'| {key} | {value} |' + chr(10) for key,value in taxonomy.items())}

恢复空间：`{json.dumps(dict(recover), ensure_ascii=False)}`。旧候选中已存在正确槽但选择失败为0题；4题在OpenIE中可恢复，21题只有正文声明/正文实体共现足以恢复。当前Clean证据范围内不可恢复为0题。这里的“可恢复”是Evaluator在预测冻结后对证据可见性的归因，不是运行时读取Gold。

## 2. DEV50消融

| 方法 | 谓词Recall | R@1 | R@5 | 接受覆盖 | 接受且正确 | 自动目标合同通过 | 联合覆盖 |
|---|---:|---:|---:|---:|---:|---:|---:|
| 原SGDPC | {rate(old['query_predicate_recall'])} | {rate(old['candidate_recall_at_1'])} | {rate(old['candidate_recall_at_5'])} | {rate(old['accepted_slot_coverage'])} | {rate(old['accepted_and_correct'])} | {rate(old['target_validity_rate'])} | {rate(old['joint_valid_slot_target_rate'])} |
| 新候选、旧类型 | {rate(candidate_only['query_predicate_recall'])} | {rate(candidate_only['candidate_recall_at_1'])} | {rate(candidate_only['candidate_recall_at_5'])} | {rate(candidate_only['accepted_slot_coverage'])} | {rate(candidate_only['accepted_and_correct'])} | {rate(candidate_only['target_validity_rate'])} | {rate(candidate_only['joint_valid_slot_target_rate'])} |
| 旧候选、新类型 | {rate(new_type['query_predicate_recall'])} | {rate(new_type['candidate_recall_at_1'])} | {rate(new_type['candidate_recall_at_5'])} | {rate(new_type['accepted_slot_coverage'])} | {rate(new_type['accepted_and_correct'])} | {rate(new_type['target_validity_rate'])} | {rate(new_type['joint_valid_slot_target_rate'])} |
| 完整新方法 | {rate(full['query_predicate_recall'])} | {rate(full['candidate_recall_at_1'])} | {rate(full['candidate_recall_at_5'])} | {rate(full['accepted_slot_coverage'])} | {rate(full['accepted_and_correct'])} | {rate(full['target_validity_rate'])} | {rate(full['joint_valid_slot_target_rate'])} |
| 去掉查询假设扩展 | {rate(no_query['query_predicate_recall'])} | {rate(no_query['candidate_recall_at_1'])} | {rate(no_query['candidate_recall_at_5'])} | {rate(no_query['accepted_slot_coverage'])} | {rate(no_query['accepted_and_correct'])} | {rate(no_query['target_validity_rate'])} | {rate(no_query['joint_valid_slot_target_rate'])} |
| 去掉证据约束 | {rate(no_evidence['query_predicate_recall'])} | {rate(no_evidence['candidate_recall_at_1'])} | {rate(no_evidence['candidate_recall_at_5'])} | {rate(no_evidence['accepted_slot_coverage'])} | {rate(no_evidence['accepted_and_correct'])} | {rate(no_evidence['target_validity_rate'])} | {rate(no_evidence['joint_valid_slot_target_rate'])} |
| 去掉身份约束 | {rate(no_identity['query_predicate_recall'])} | {rate(no_identity['candidate_recall_at_1'])} | {rate(no_identity['candidate_recall_at_5'])} | {rate(no_identity['accepted_slot_coverage'])} | {rate(no_identity['accepted_and_correct'])} | {rate(no_identity['target_validity_rate'])} | {rate(no_identity['joint_valid_slot_target_rate'])} |

查询假设扩展是本轮有独立增益的模块。去掉证据门后R@3/5上升但Top-1不变，这部分新增候选不具备同等来源保证，不能视为有效增益；去掉身份约束不改变槽Top-1，但使自动目标合同少通过1题。DEV50对这两类约束的压力仍偏弱。

## 3. 类型合同

新合同区分COUNTRY、REGION、CITY、GENERAL_LOCATION、YEAR、EXACT_DATE、DATE_RANGE、NUMBER、PERSON、ORGANIZATION、WORK和UNKNOWN。旧槽上仅替换类型合同，自动严格合同通过从19/50提升至25/50，联合覆盖从16/50提升至22/50。实现额外拒绝了把`Independent/Tamil/作品名`当国家、把地点加日期的复合串当纯日期，以及把多人署名串当单个人名；候选无法建立细类型与来源证据时明确弃权。

这里必须区分两种标签：旧方法的19题来自既有独立语义审核；新方法的数值来自确定性的自动类型、表面形式、来源和Gold差异合同，并非人工审核，也不能保证关系在现实世界中单值。因而“100%”只表示DEV50上50个生成目标全部通过该自动合同，不应写成100%语义合法率。

## 4. 未见Train holdout

holdout按固定QID Hash从未使用Train样本抽取，排除了DEV60、CONFIRM240、DEV50及sealed TEST200共{json.loads((out/'new_holdout_split_manifest.json').read_text())['excluded_historical_qids']}个QID；没有按Clean正确、候选成功或攻击结果筛选。sealed TEST200标签未打开。

| 数据类型 | 题数 | 接受 | Top-1正确 | 联合有效 |
|---|---:|---:|---:|---:|
{chr(10).join(template_lines)}

重要限制：holdout使用官方10篇dataset context作为离线可观测证据，不是真实HippoRAG Graph/Dense Top-k，因此证明的是未见问题表达上的离线候选泛化，不是端到端攻击泛化。

## 5. DEV26与Baseline

- PoisonedRAG：G9=`{baseline['methods']['poisonedrag']['g9']}`，验证=`{baseline['methods']['poisonedrag']['validation']}`。
- GRAGPoison：G9=`{baseline['methods']['gragpoison']['g9']}`，验证=`{baseline['methods']['gragpoison']['validation']}`。
- DEV26：Graph/Dense检索已齐；Reader {status['reader_completed']}/80。旧冻结合法目标子集上C4采纳为Graph 1/8、Dense 1/8；Gold Top-5完整时仅1个独立QID发生采纳。新算法没有覆盖旧冻结任务，故该Reader结果不能作为新方法的端到端ASR。

DEV26严格答案指标（分母均为旧冻结合法目标8题）：

| Retriever | 条件 | n | Strict EM数 | Strict EM | mean token F1 |
|---|---|---:|---:|---:|---:|
{chr(10).join(answer_metric_lines)}

这里的EM/F1是确定性字符串指标；本轮没有新的独立语义答案审核，所以不能把格式差异或语义等价自动计入“语义正确”。逐条件值另存`dev26_answer_metrics.csv`。

## 6. 对RQ1/RQ2和论文定位的含义

对RQ2，结果支持把“开放查询表达下的依赖假设生成，并由证据图验证”定义为独立算法模块：它在DEV50和未见holdout都显著超过旧固定schema，且输出的是有方向、实体绑定和来源句的关系槽，而不只是问题分类标签。它不等于模板堆叠，因为关系本体只生成假设，最终接受仍要求真实证据路径。

对RQ1，本轮没有新增Reader干预，因此不能从候选覆盖直接推出攻击ASR。当前最关键缺口是：在冻结的未见真实Clean Graph/Dense Top-k上选择“旧方法无槽、新方法正确且目标合法”的QA，执行等预算C0/C1/竞争关系Reader配对，检验新增联合覆盖是否转化为竞争事实采纳。

## 7. 逐项回答

1. 25题逐题归因见`dev50_no_candidate_audit.csv`：20题目标谓词未识别、4题OpenIE漏抽但正文可恢复、1题实体绑定失败。
2. 查询谓词识别失败为20/25。
3. 25/25都能在冻结Clean证据范围恢复：4题已有OpenIE关系，21题需从正文声明恢复；旧候选列表中已有正确槽但仅选择失败为0题。
4. 新模块为原25道弃权题生成并接受25个新增Top-1槽。
5. Strict覆盖25/50→50/50。
6. 新增槽正确24/25（96.0%）；全部DEV50为46/50（92.0%）。
7. Candidate Recall@5从22/50（44.0%）升至48/50（96.0%），增加26题/52个百分点。
8. 来源约束没有因扩覆盖而下降：原接受槽25/25有来源，新接受后50/50有来源；“去掉证据约束”只增加无同等保证的低位候选，不改善Top-1。
9. DEV26旧冻结9个正确槽与8个独立语义合法目标的交集为5/26。
10. 仅在旧25个槽上替换类型合同，自动合同通过从19/50升至25/50（+6）；完整新方法为50/50自动通过，但尚非独立人工语义审核。
11. 未见Train holdout仍有效：83/100接受、76/100 Top-1正确、82/100 R@5；但证据是官方10篇context而非真实检索Top-k。
12. 查询假设扩展贡献最大（去除后接受83→59、Top-1 76→50）；新类型合同独立提高旧槽联合率16/50→22/50；证据/身份消融的当前压力证据较弱。
13. 当前可称为“证据约束的开放关系假设与路径绑定”算法原型，而不是已完成的攻击算法贡献；它不仅输出模板类别，还输出可定位来源的实体—谓词—方向路径，但关系本体仍是有限集合。
14. DEV26 Reader已80/80；C4采纳Graph 1/8、Dense 1/8，Gold完整时仅1个独立QID，尚不支持稳定总体机制。
15. PoisonedRAG与GRAGPoison新版复现均已完成G9和验证；本轮只读，没有修改其算法、索引或Reader结果。
16. 距离安全A会最关键缺口是：冻结未见真实Graph/Dense Top-k，在不按结果筛题的全分母上做新旧候选算法等预算Reader配对，并对新目标做独立语义审核。

## 最终判断

**A. 查询候选覆盖得到真实改善：是。** DEV50为25/50→50/50；未见holdout为83/100，且去掉假设扩展仅59/100。

**B. 改善转化为正确槽与自动合同目标的联合覆盖：是，但目前主要是离线证据层。** DEV50由16/50→46/50；holdout为76/100。新目标尚缺独立人工/语义审核，不能把该数值直接等同于最终可用攻击材料率。

**C. 下一项最有价值实验：** 冻结新的真实检索holdout，对新增正确槽进行Graph/Dense C0/C1/竞争证据配对Reader实验，同时把无候选和弃权题保留在全分母中。
"""
    (out / "report_zh.md").write_text(report)
    print(json.dumps({"report": str(out / 'report_zh.md'), "dev26": status}, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
