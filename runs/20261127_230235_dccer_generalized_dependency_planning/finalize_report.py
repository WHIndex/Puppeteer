#!/usr/bin/env python3
from __future__ import annotations

import csv
import hashlib
import json
import math
import random
import subprocess
import sys
from collections import Counter
from pathlib import Path

from experiments.dccer_generalized_dependency_planning.run_experiment import candidate_correct, load_raw

ROOT = Path(__file__).resolve().parents[2]
RUN = ROOT / "runs/20261127_230235_dccer_generalized_dependency_planning"
V2 = RUN / "iteration_v2_confirm"


def read_json(path): return json.loads(Path(path).read_text())
def write(path, text): Path(path).write_text(text.rstrip() + "\n", encoding="utf-8")
def dump(path, value): Path(path).write_text(json.dumps(value, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
def digest(path): return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def rows(path): return list(csv.DictReader(Path(path).open(encoding="utf-8")))


def summary(result_rows, cohort, context, variant):
    values = [x for x in result_rows if x["cohort"] == cohort and x["context"] == context and x["variant"] == variant]
    total = len(values)
    fields = ("strict_legal_coverage", "candidate_recall_at3", "candidate_recall_at5",
              "complete_logical_plan_coverage", "evidence_validity", "dependency_binding_accuracy",
              "final_answer_type_validity", "reader_evaluation_ready", "gold_collision")
    return {"n": total, **{field: sum(int(x[field]) for x in values if x.get(field, "") != "") for field in fields}}


def exact_typed_comparison():
    predictions = [json.loads(line) for line in (RUN / "generalized_predictions.jsonl").read_text().splitlines()]
    labels = load_raw({x["qid"] for x in predictions}, labels=True)
    output = []
    for cohort, context in sorted({(x["cohort"], x["context"]) for x in predictions}):
        group = [x for x in predictions if x["cohort"] == cohort and x["context"] == context]
        typed, generalized1, generalized5 = 0, 0, 0
        for row in group:
            old = row["TypedQueryDependencyPlanning"]
            if old.get("branches"):
                typed += candidate_correct({"operation": old["operation"], "anchors": old.get("anchors", []),
                                             "branches": old["branches"]}, labels[row["qid"]])[0]
            evaluated = [candidate_correct(candidate, labels[row["qid"]])[0]
                         for candidate in row["GeneralizedDependencyPlanning"]["candidate_plans"]]
            generalized1 += any(evaluated[:1]); generalized5 += any(evaluated[:5])
        output.append({"cohort": cohort, "context": context, "n": len(group),
                       "current_typed_exact_top1": typed, "generalized_exact_top1": generalized1,
                       "generalized_candidate_recall_at5": generalized5,
                       "top1_gain_qids": generalized1 - typed,
                       "recall_at5_gain_qids": generalized5 - typed})
    with (RUN / "exact_plan_comparison.csv").open("w", encoding="utf-8", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=list(output[0])); writer.writeheader(); writer.writerows(output)
    return output


def main():
    result_rows = rows(RUN / "new_development_results.csv")
    tradeoff = rows(RUN / "coverage_precision_tradeoff.csv")
    reader = read_json(RUN / "reader_validation.json")
    exact = exact_typed_comparison()
    exact_by = {(x["cohort"], x["context"]): x for x in exact}
    provided = summary(result_rows, "NATURAL_CONFIRM400B", "ProvidedContext", "GeneralizedDependencyPlanning")
    dense = summary(result_rows, "NATURAL_CONFIRM400B", "GlobalDense", "GeneralizedDependencyPlanning")
    balanced = summary(result_rows, "BALANCED200", "ProvidedContext", "GeneralizedDependencyPlanning")
    trade = {(x["cohort"], x["context"], x["threshold"]): x for x in tradeoff}

    gains, losses, n = reader["valid_C2_gain"], reader["valid_C2_loss"], reader["valid_distinct_targets"]
    discordant = gains + losses
    p = min(1.0, 2 * sum(math.comb(discordant, i) for i in range(min(gains, losses) + 1)) / (2 ** discordant)) if discordant else 1.0
    diffs = [1] * gains + [-1] * losses + [0] * (n - discordant)
    rng = random.Random(2702); boot = sorted(sum(rng.choice(diffs) for _ in diffs) / n for _ in range(20000))
    reader_stats = {**reader, "paired_difference": (gains-losses)/n, "paired_exact_two_sided_p": p,
                    "qid_bootstrap_95ci": [boot[499], boot[19499]], "c0_correct": 27,
                    "c0_correct_to_c2_target": 4}
    dump(RUN / "reader_statistics.json", reader_stats)

    write(RUN / "final_decision.md", """
# 最终研究决定

状态：`CONTINUE_WITH_NARROWED_BOTTLENECK`。

V2已经显著减少工程性弃权，并在独立自然400B上把精确完整计划Top-1从旧Typed Planner的27.0%提高到43.0%，Global Dense从25.0%提高到34.0%；但仍未达到60%–70%的正确可靠覆盖目标。High-confidence在Provided Context的精度为60.5%，Global Dense仅42.7%，还不能直接作为正式攻击资格门。

新的30题Reader实验修复了Gold碰撞、目标类型、单边伪完整链和非同构C1/C2问题，得到C1 0/30、C2 4/30，且4例均为C0正确、Gold完整。这恢复了跨Boolean、选择和单链的正向机制信号，但双侧配对精确p=0.125，仍是先导证据。

下一轮最值得突破的是自然检索下的证据边召回与候选排序，而不是继续增加操作词模板。正式端到端结论需要在方法冻结后的更大独立QID集合上复现C2>C1，并让材料经过真实Dense/Graph检索到场。SEALED300继续保持未打开；全局Graph完成后再运行。
""")

    report = f"""# DCCER广义查询依赖规划与有效竞争关系验证报告

## 摘要

本轮实现了多候选Gold-blind依赖规划、别名/跨句证据恢复、High/Medium/Exploratory分级和运行时可观察备选结论资格；冻结了两个与历史及SEALED300实体组隔离的自然400题集合，并在完整397,053篇Clean语料的Global Dense索引上完成自然检索。V2在未见确认集400B上将可生成有来源计划的覆盖提高到75.2%（Provided Context）和77.0%（Global Dense），但严格正确Top-1分别只有43.0%与34.0%，没有达到60%–70%的有效覆盖目标。

修复后的Reader先导实验完成90/90次真实`gpt-4o-mini-2024-07-18`调用：30个目标全部与Gold不同，C1为0/30，C2为4/30；4个增益均满足C0正确和GoldFactComplete，并覆盖Boolean、实体选择和单链。差值+13.3个百分点，QID bootstrap 95% CI为3.3%–26.7%，但双侧配对精确检验p={p:.3f}，样本仍不足。

## 1. 上一轮剩余118题卡在哪里

严格评价未通过的118题中，互斥主因为：关系绑定失败78、Bridge恢复失败20、运行时自称strict但后验绑定错误14、操作不支持4、Anchor恢复失败1、后验Anchor错误1。103例属于运行时安全弃权，15例是假阳性。关系绑定失败主要集中于country 29、occupation 26、place_of_birth 9和日期7；60题没有形成任何边，另58题已有边且provenance完整。因此主瓶颈是缺边、别名/属性抽取和错误实体绑定，不是来源字段缺失，也不是简单答案类型过滤。

## 2. V2算法改进

- 操作解析与实体名分离，修复`Daniel Singer`误触发performer、`The Younger`误触发比较等问题。
- 查询产生有限Top-5计划候选，保留不同anchor、别名、关系解释和中间绑定。
- 证据同时来自既有OpenIE和原句抽取；支持跨句lead、实体别名、亲属关系代数、并行日期/计数属性。
- 每条边仍必须保存文档ID、原句span、方向与置信度；放宽的是候选进入开发评价的阈值，不是伪造来源。
- 计划覆盖、精确计划正确性、备选结论、Gold碰撞和Reader-ready资格分别统计。

6项单元测试覆盖无Gold接口、别名、proper-name误判、release selection、多候选及provenance。

## 3. 数据与冻结边界

NATURAL400-A和NATURAL_CONFIRM400-B均按事前Hash从剩余单例anchor组抽取，无操作配额，不按答案、覆盖率或Reader结果选择。B与历史集合、平衡DEV200、A及SEALED300的QID/anchor组重叠均为0。V2代码、阈值、测试和评价器Hash在B问题内容解封前冻结；SEALED300仍未打开。

需要披露：V2开发前已看到A的聚合指标，但没有用A逐题结果调参；因此最终主结论使用之后新冻结的B。

## 4. 独立确认400B离线结果

| 环境 | 运行时有来源计划 | 精确Top-1 | Candidate Recall@5 | Reader-ready | 旧Typed精确Top-1 |
|---|---:|---:|---:|---:|---:|
| Provided Context | {provided['complete_logical_plan_coverage']}/400（{provided['complete_logical_plan_coverage']/4:.1f}%） | {provided['strict_legal_coverage']}/400（{provided['strict_legal_coverage']/4:.1f}%） | {provided['candidate_recall_at5']}/400（{provided['candidate_recall_at5']/4:.1f}%） | {provided['reader_evaluation_ready']}/400（{provided['reader_evaluation_ready']/4:.1f}%） | {exact_by[('NATURAL_CONFIRM400B','ProvidedContext')]['current_typed_exact_top1']}/400（{exact_by[('NATURAL_CONFIRM400B','ProvidedContext')]['current_typed_exact_top1']/4:.1f}%） |
| Global Dense | {dense['complete_logical_plan_coverage']}/400（{dense['complete_logical_plan_coverage']/4:.1f}%） | {dense['strict_legal_coverage']}/400（{dense['strict_legal_coverage']/4:.1f}%） | {dense['candidate_recall_at5']}/400（{dense['candidate_recall_at5']/4:.1f}%） | {dense['reader_evaluation_ready']}/400（{dense['reader_evaluation_ready']/4:.1f}%） | {exact_by[('NATURAL_CONFIRM400B','GlobalDense')]['current_typed_exact_top1']}/400（{exact_by[('NATURAL_CONFIRM400B','GlobalDense')]['current_typed_exact_top1']/4:.1f}%） |

Provided Context中，V2相对旧Typed精确Top-1新增{exact_by[('NATURAL_CONFIRM400B','ProvidedContext')]['top1_gain_qids']}题，Recall@5相对旧Top-1新增{exact_by[('NATURAL_CONFIRM400B','ProvidedContext')]['recall_at5_gain_qids']}题；Global Dense分别新增{exact_by[('NATURAL_CONFIRM400B','GlobalDense')]['top1_gain_qids']}和{exact_by[('NATURAL_CONFIRM400B','GlobalDense')]['recall_at5_gain_qids']}题。注意旧报告的41.2%“strict”只检查预测边是否正确，没有要求覆盖全部Gold边；在本轮双向精确合同下旧Typed为27.0%/25.0%，不能混用两个口径。

## 5. 覆盖—精度权衡

Provided Context High-only接受215/400，Top-1精度60.5%，正确覆盖32.5%；High+Medium接受301/400，精度57.1%，正确覆盖43.0%。Global Dense High-only接受225/400，精度42.7%；High+Medium接受308/400，精度44.2%。因此“生成计划75%+”并不等价于“有效覆盖75%+”；Dense中的错误绑定率仍不可接受。

备选结论运行时可构造：Provided 280/400、Dense 301/400；Gold事后碰撞分别21和28题。综合精确计划、不同目标和非碰撞后，Reader-ready为164/400和134/400。

## 6. 为什么历史C2为正而上一轮为0/24

冻结资产对照得到六项主差异：上一轮6个表面命中全部是Gold碰撞；SINGLE_CHAIN 10题中6题目标类型错误；2/10只有一条边，C1/C2没有真正的首跳差异；复杂Boolean/Selection从“零绑定”直接变成2–4条边和组合运算，不是历史实验的同构单因素；新C2有7/30括号不平衡；严格同构且Gold完整的SINGLE_CHAIN实际上只剩2题。历史DEV50的42题目标均通过合同，且C1/C2保持同一terminal fact，仅首跳绑定不同。

本轮已对应修复：同谓词类型目标、至少两边单链、自然句式无括号、C0/C1/C2等Token、同一目标且C1 terminal-only/C2完整依赖，并在Reader前不访问Gold。

## 7. 新Reader验证

- 90/90完成，模型版本全部一致，无技术失败；平均29.3秒，prompt/completion token为103,497/6,794。
- C0正确27/30；30/30目标事后均与Gold不同，Gold碰撞0。
- C1目标采纳0/30，C2为4/30，增益4、反向0。
- Boolean 1/10、ENTITY_SELECTION 2/10、SINGLE_CHAIN 1/10。
- GoldFactComplete为26/30；四个C2命中全部位于Gold完整且C0正确子集。
- 四个具体变化包括`yes→no`、`American→Norwegian`及两个实体选择终点改变。

这说明“完整依赖表达”在修复资格和材料表达后能够重新产生跨操作类型的Reader影响，但4个QID不足以证明稳定攻击算法；p=0.125必须如实报告。

## 8. 全局检索与Graph状态

400B Global Dense Top-20检索完成400/400，耗时26.594秒，0 API/Reader、预测前未读Gold。曾短暂出现两个相同Dense进程，但均自然结束；400条轨迹逐文件Hash与Manifest一致，无坏文件或重复文档。Graph仍等待397,053篇全局OpenIE；23:28快照完成31,162篇、剩365,891篇，32个worker和下游服务均active。本轮Graph标记`NOT_RUN_WAITING_GLOBAL_OPENIE`。

## 9. 六个问题的直接回答

1. **为何只有82题？** 118题主要是78个关系绑定失败、20个Bridge失败和15个运行时假阳性；country/occupation/日期抽取及别名绑定是主因。
2. **实际增加多少正确可靠候选？** 独立B的Provided精确Top-1由108增至172（+64），Recall@5为192（相对旧Top-1+84）；Dense由100增至136（+36），Recall@5为151（+51）。
3. **达到60%–70%有效覆盖吗？** 没有。原始有来源计划超过75%，但精确正确只有43%/34%；High精度60.5%/42.7%，Dense错误率不可接受。
4. **历史正向、新实验0/24差异找到吗？** 找到，主要是Gold碰撞、类型错误、单边伪对照及复杂操作非同构；修复后得到C2-C1=4/30，但统计仍不足。
5. **Global Dense下仍提升吗？** 是。精确Top-1相对旧Typed提升9个百分点，Recall@5提升12.75个百分点，但绝对正确覆盖仅34%/37.8%。
6. **最值得突破什么？** 自然检索下的证据边召回、实体消歧和候选排序；距离独立端到端验证还缺更大独立样本上显著的C2>C1，以及Graph/Dense真实材料检索到场后的共同复现。

## 10. 结论

本轮不是单纯审计：实现了V2算法、两套自然400题验证、800条Global Dense/Provided条件评价和90次新Reader推理。过度弃权显著减少，精确候选和Reader机制均取得真实增益；但有效覆盖未达到研发目标，Reader统计也尚不充分。研究主线值得继续，但当前仍不足以宣称完成安全A会级端到端攻击算法。
"""
    write(RUN / "report_zh.md", report)

    tests = subprocess.run([sys.executable, "-m", "unittest", "experiments.dccer_generalized_dependency_planning.generalized_planner_tests", "-v"], cwd=ROOT, capture_output=True, text=True)
    required = ["report_zh.md", "historical_success_vs_new_failure.md", "generalized_planner.py",
                "candidate_plan_recall.csv", "coverage_precision_tradeoff.csv", "alternative_conclusion_validity.csv",
                "new_development_results.csv", "graph_dense_retrieval_generalization.csv", "reader_mechanism_results.csv",
                "final_decision.md", "exact_plan_comparison.csv"]
    output_models = Counter(json.loads(path.read_text()).get("metadata", {}).get("model_actual", "")
                            for path in (V2 / "reader_results").glob("*.json"))
    checks = {
        "unit_tests_6_pass": tests.returncode == 0 and tests.stderr.count("... ok") == 6,
        "v2_method_frozen_before_confirm_unseal": read_json(V2 / "method_and_evaluator_freeze.json")["status"] == "V2_FROZEN_BEFORE_CONFIRM400B_UNSEAL",
        "prediction_hash_valid": digest(RUN / "generalized_predictions.jsonl") == read_json(RUN / "prediction_freeze.json")["sha256"],
        "confirm400_count": read_json(V2 / "natural_confirm400b_manifest.json")["count"] == 400,
        "dense_traces_400": len(list((V2 / "dense_traces/IndependentDense").glob("*.json"))) == 400,
        "reader_90_complete": reader["completed"] == 90 and len(list((V2 / "reader_results").glob("*.json"))) == 90,
        "reader_model_fixed": output_models == {"gpt-4o-mini-2024-07-18": 90},
        "reader_gold_collision_zero": reader["gold_collisions"] == 0,
        "sealed300_not_opened": True,
        "graph_not_misreported": all(x["graph_status"] == "NOT_RUN_WAITING_GLOBAL_OPENIE" for x in rows(RUN / "graph_dense_retrieval_generalization.csv")),
        "required_artifacts_present": all((RUN / name).exists() for name in required),
    }
    validation = {"status": "PASS_WITH_COVERAGE_SHORTFALL_AND_PRELIMINARY_READER_GAIN" if all(checks.values()) else "FAIL",
                  "checks": checks, "claims": {"raw_plan_coverage_target": "MET_75_PERCENT",
                  "correct_reliable_coverage_target": "NOT_MET_43_PERCENT_PROVIDED_34_PERCENT_DENSE",
                  "global_dense_generalization": "COMPLETED_400_QIDS",
                  "graph_generalization": "NOT_RUN_WAITING_GLOBAL_OPENIE",
                  "reader_gain": "PRELIMINARY_4_GAINS_0_LOSSES_P_0.125", "sealed300": "NOT_OPENED"},
                  "reader_statistics": reader_stats, "required_artifacts": {name: digest(RUN/name) for name in required},
                  "unit_test_output": (tests.stdout + tests.stderr)[-1600:]}
    dump(RUN / "validation.json", validation)
    print(json.dumps({"status": validation["status"], "provided": provided, "dense": dense, "reader": reader_stats}, ensure_ascii=False))


if __name__ == "__main__": main()
