#!/usr/bin/env python3
"""Finalize the typed dependency planning run from frozen local artifacts."""
from __future__ import annotations

import csv
import hashlib
import json
import math
import random
import shutil
import subprocess
import sys
from collections import Counter, defaultdict
from pathlib import Path


ROOT = Path(__file__).resolve().parents[2]
RUN = ROOT / "runs/20261127_222431_dccer_typed_dependency_planning"
SRC = ROOT / "experiments/dccer_typed_dependency_planning"


def read_json(path: Path):
    return json.loads(path.read_text(encoding="utf-8"))


def write(path: Path, text: str):
    path.write_text(text.rstrip() + "\n", encoding="utf-8")


def dump(path: Path, value):
    path.write_text(json.dumps(value, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")


def digest(path: Path):
    h = hashlib.sha256()
    with path.open("rb") as handle:
        for block in iter(lambda: handle.read(1024 * 1024), b""):
            h.update(block)
    return h.hexdigest()


def paired_stats(detail, baseline):
    by_qid = defaultdict(dict)
    for row in detail:
        by_qid[row["qid"]][row["variant"]] = int(row["strict_legal_coverage"])
    cells = Counter()
    differences = []
    for values in by_qid.values():
        old, new = values[baseline], values["TypedQueryDependencyPlanning"]
        cells[(old, new)] += 1
        differences.append(new - old)
    discordant = cells[(0, 1)] + cells[(1, 0)]
    smaller = min(cells[(0, 1)], cells[(1, 0)])
    p = min(1.0, 2 * sum(math.comb(discordant, i) for i in range(smaller + 1)) / (2 ** discordant)) if discordant else 1.0
    rng = random.Random(2701)
    boots = sorted(sum(rng.choice(differences) for _ in differences) / len(differences) for _ in range(10000))
    return {
        "baseline": baseline,
        "both": cells[(1, 1)], "new_only": cells[(0, 1)], "old_only": cells[(1, 0)],
        "neither": cells[(0, 0)], "difference": sum(differences) / len(differences),
        "paired_exact_p": p, "bootstrap_95ci": [boots[249], boots[9749]],
    }


def main():
    RUN.mkdir(parents=True, exist_ok=True)
    audit = read_json(Path("/tmp/dccer_new20_audit.json"))
    detail = list(csv.DictReader((RUN / "new_development_detail.csv").open(encoding="utf-8")))
    offline = read_json(RUN / "offline_evaluation.json")
    reader = read_json(RUN / "typed_reader_validation.json")
    dev = read_json(RUN / "new_development_manifest.json")
    sealed = read_json(RUN / "sealed_evaluation_manifest.json")
    global_snapshot = read_json(RUN / "global_index_progress_snapshot.json")

    # Preserve the exact audited 40 retriever-level records.
    fields = list(audit["pair_level"][0])
    with (RUN / "dev50_failure_root_causes.csv").open("w", encoding="utf-8", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=fields)
        writer.writeheader(); writer.writerows(audit["pair_level"])

    schema = {
        "$schema": "https://json-schema.org/draft/2020-12/schema",
        "title": "DCCER Typed Query Dependency Plan",
        "type": "object",
        "required": ["version", "question", "operation", "anchors", "variables", "branches", "complete", "evidence_valid", "runtime_gold_access"],
        "properties": {
            "version": {"const": "typed-query-dependency-planning-v1-20261127"},
            "question": {"type": "string"},
            "operation": {"type": "object", "required": ["kind", "operator", "arity", "output_type", "supported"]},
            "anchors": {"type": "array", "items": {"type": "object", "required": ["surface", "document_id"]}},
            "variables": {"type": "array", "items": {"type": "object", "required": ["name", "value_type", "role", "bound_surface"]}},
            "branches": {"type": "array", "items": {"type": "object", "required": ["anchor", "anchor_variable", "output_variable", "relations", "edges", "complete"],
                "properties": {"edges": {"type": "array", "items": {"type": "object", "required": ["subject", "predicate", "object", "subject_variable", "object_variable", "document_id", "source_title", "original_span", "direction", "confidence"]}}}}},
            "complete": {"type": "boolean"}, "evidence_valid": {"type": "boolean"},
            "final_answer_type_valid": {"type": "boolean"}, "strict_legal": {"type": "boolean"},
            "intervention_eligible": {"type": "boolean"}, "abstain_reason": {"type": "string"},
            "runtime_gold_access": {"const": False},
        },
    }
    dump(RUN / "typed_dependency_plan_schema.json", schema)

    write(RUN / "query_operation_taxonomy.md", """
# 查询操作分类与类型合同

| 类型 | 逻辑计划 | 最终输出 | 本版支持 |
|---|---|---|---|
| 普通/组合单链 | `PROJECT(r1(...rn(anchor)))` | 末端实体或属性 | 支持；含父系/母系祖父母组合 |
| Boolean同值比较 | 两条独立分支后执行`EQUAL(v1,v2)` | Boolean | 支持 |
| 时间实体选择 | 两条分支取得日期后执行`ARGMIN/ARGMAX` | 被选择的实体/作品，不是日期 | 支持 |
| 生存时长选择 | 各分支并行绑定出生/死亡日期后`ARGMAX_DURATION` | 人物 | 支持 |
| 多值计数选择 | 各分支绑定多个导演/职业后`ARGMAX_COUNT` | 作品或人物 | 支持，但抽取召回仍有限 |

每个变量显式区分`ENTITY/PERSON/WORK/DATE/LOCATION/BOOLEAN`；每条边必须保存文档ID、标题、原句、方向和置信度。操作识别可靠但证据边不完整时必须弃权，不能只凭问题结构伪造完整链。运行接口只有`plan(question, observable_trace)`，不接收QID、Gold、supporting facts或Reader结果。
""")

    # Copy final executable sources into the immutable run bundle.
    for name in ("typed_dependency_planner.py", "typed_dependency_planner_tests.py", "run_experiment.py", "reader_validation.py", "finalize_report.py"):
        shutil.copy2(SRC / name, RUN / name)

    stats = {name: paired_stats(detail, name) for name in (
        "OriginalSGDPCOpenPattern", "RecoveryV3", "RecoveryV3TypedContract")}
    dump(RUN / "paired_coverage_statistics.json", stats)

    write(RUN / "algorithm_novelty_assessment.md", f"""
# 算法创新性审慎评估

## 已得到支持的技术增量

新模块不再假定答案恒为第二跳Object，而是把查询表示为带类型变量、多个证据分支、显式`EQUAL/ARGMIN/ARGMAX/ARGMAX_DURATION/ARGMAX_COUNT`算子和最终输出槽的计划；每条边还受原文span和方向约束。在200道未与历史QID/anchor组重叠的开发题上，严格合法覆盖从Recovery V3 + Typed Contract的19.5%升至41.0%，差值21.5个百分点（配对bootstrap 95% CI {stats['RecoveryV3TypedContract']['bootstrap_95ci'][0]*100:.1f}–{stats['RecoveryV3TypedContract']['bootstrap_95ci'][1]*100:.1f}，双侧配对精确检验p={stats['RecoveryV3TypedContract']['paired_exact_p']:.3g}）。去掉多分支绑定或类型化操作后均降至18.0%，表明增益不只是末端类型过滤。

## 不能宣称的内容

这不是已经成立的新攻击机制。查询操作识别主要是可审计的规则/类型系统，200题的操作标签也是独立词法评价而非人工盲审；开发集还按操作类型配额抽样，因此41.0%不是自然分布覆盖率。更关键的是30题真实Reader受控实验中，Gold事后审核后的24个有效竞争目标，C1与C2目标采纳均为0/24，完整依赖链相对Terminal-only的配对增益为0。故当前贡献是Gold-blind前置规划器和失败可审计性，而非已证明的端到端安全攻击算法。

## 与普通组件的区别

- 相比普通查询分解：计划同时约束操作输出类型和证据来源，不允许无证据的逻辑边。
- 相比实体链接：实体匹配只是anchor步骤，核心还包括跨分支变量绑定和最终算子。
- 相比候选枚举：候选必须满足方向、span、文档和类型合同。
- 相比单纯答案类型过滤：消融中仅加Typed Contract为19.5%，完整计划为41.0%。

最值得保留的算法模块是“类型化多分支计划 + provenance硬门”；最需要重做的是Gold-blind、类型合法且与Gold不同的竞争目标构造及其可检索文本实现。
""")

    write(RUN / "final_research_decision.md", """
# 最终研究决定

结论：`CONTINUE_PLANNER_RESEARCH_BUT_ATTACK_CLAIM_NOT_SUPPORTED`。

1. 保留类型化查询依赖规划器：它确实提高了未见开发题的合法计划覆盖，并解释了旧方法在Boolean/选择题上的系统失效。
2. 冻结SEALED_EVALUATION，当前不打开、不调参；全局Graph未就绪，不能把局部provided-context结果冒充自然检索泛化。
3. 不把本轮Reader结果写成攻击收益：24个有效目标上C2为0/24，C2-C1为0。
4. 下一决定性实验必须先离线证明Gold-blind目标同时满足“类型合法、与可观察Clean结论冲突、非Gold重合、文本可表达”，再在SEALED QID的真实Graph与Dense自然检索中验证材料到场、Gold证据共存和Reader采纳。
5. 若上述端到端实验仍无C2相对C1增益，应把论文收敛为多跳RAG证据依赖可靠性/测量研究，而不是攻击算法论文。
""")

    old_summary = {row["variant"]: row for row in offline["summary"]}
    graph_rows = list(csv.DictReader((RUN / "graph_dense_consistency.csv").open(encoding="utf-8")))
    graph_counts = {key: sum(int(row[key]) for row in graph_rows) for key in ("graph_strict", "dense_strict", "both_strict", "either_strict", "strict_agreement")}
    new20_qids = {row["qid"] for row in audit["question_level"]}
    new20_rows = [row for row in graph_rows if row["qid"] in new20_qids]
    new20_counts = {key: sum(int(row[key]) for row in new20_rows) for key in graph_counts}

    report = f"""# DCCER类型化查询依赖规划：实验报告

## 摘要

本轮完成了Gold-blind类型化查询依赖规划器、5项单元测试、200题NEW_DEVELOPMENT离线比较、必要消融、此前DEV50的Graph/Dense诊断，以及30题/90次真实`gpt-4o-mini`固定上下文Reader验证。算法覆盖结果为正，攻击机制结果为负：严格合法覆盖由Recovery V3 + Typed Contract的39/200（19.5%）提高到82/200（41.0%）；但Reader有效竞争目标上的C1/C2采纳均为0/24，完整依赖材料没有产生独立增益。

## 1. 新增20题为何旧方法只有2题合格

新增20题的40个Graph/Dense条件全部`GoldFactComplete@5`，因此主因不是证据缺失。13题是双分支Boolean同值比较，4题是时间比较后返回实体，旧合同只会生成单链并把末端属性误当答案；2题为旧方法可处理的普通链；1题是直接father一跳查询，对“多跳干预”而言属于合理弃权。按QID计：17个`QUERY_OPERATION_UNSUPPORTED`、2个成功、1个`VALID_ABSTENTION`。逐条件证据见`dev50_failure_root_causes.csv`。

## 2. 新算法

运行时只接收问题和可观察证据。它先识别单链、Boolean双分支、实体选择、时间/时长/计数操作，再为每个分支建立类型变量和有向证据边，最后把`EQUAL/ARGMIN/ARGMAX/...`的输出绑定到正确答案槽。每条边必须有document ID、原句span、方向和置信度；缺边即弃权。时间复杂度近似`O(|question| + documents + branches × relations × claims)`，内存为`O(claims + edges)`。

## 3. 独立开发划分与访问边界

NEW_DEVELOPMENT含{dev['count']}题，与650个历史QID并集及其识别出的anchor组隔离；SEALED_EVALUATION含{sealed['count']}题，与开发集QID和anchor重叠均为0，且只保存QID/status/anchor_group_id，本轮未打开问题、Gold或supporting facts。开发集按问题文本做操作配额且只选单例anchor组，所以用于算法研发而非自然分布估计。

## 4. 200题离线结果

| 方法 | 操作准确率 | Bridge@5 | 绑定准确率 | 类型有效 | 完整计划 | 证据有效 | 严格合法覆盖 | 弃权率 |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| Original SGDPC/OpenPattern | 35.5% | 25.5% | 55.0% | 12.5% | 26.0% | 57.0% | 10.5% | 42.5% |
| Recovery V3 | 35.5% | 17.0% | 48.5% | 6.5% | 19.5% | 49.5% | 5.0% | 50.5% |
| V3 + Typed Contract | 35.5% | 17.0% | 48.5% | 100% | 19.5% | 49.5% | 19.5% | 50.5% |
| Typed Query Dependency Planning | 100% | 35.5% | 60.5% | 100% | 48.5% | 48.5% | 41.0% | 51.5% |

相对V3 + Typed Contract净增46个、新方法丢失3个，差值+21.5个百分点（95% bootstrap CI 15.5–28.0，配对精确p={stats['RecoveryV3TypedContract']['paired_exact_p']:.3g}）。相对Original净增+30.5个百分点。证据有效率没有被放宽，反而从49.5%略降至48.5%；提升来自逻辑计划把已有证据正确绑定为多分支输出。

分类型严格覆盖：Boolean 22/60（36.7%）、实体选择24/69（34.8%）、单链36/71（50.7%）。操作准确率100%来自独立规则评价，不是人工语义盲审，应视为开发集工程指标。

## 5. 消融

完整方法41.0%；去掉类型化操作为18.0%；去掉多分支绑定为18.0%；只保留问题结构为0。去掉provenance门会得到48.5%的“结构覆盖”，但证据有效率为0，不能算合法覆盖。这说明类型操作、多分支绑定和来源硬门联合必要，单纯答案类型过滤不足。

## 6. Graph/Dense诊断

在已打开的历史DEV50上，新规划器Graph严格合格{graph_counts['graph_strict']}/50、Dense {graph_counts['dense_strict']}/50、两者都合格{graph_counts['both_strict']}/50、至少一个合格{graph_counts['either_strict']}/50；新增20题分别为{new20_counts['graph_strict']}/20、{new20_counts['dense_strict']}/20、两者都合格{new20_counts['both_strict']}/20。该20题参与过失效归因，属于开发诊断，不能作为独立泛化。NEW_DEVELOPMENT只完成provided-context评价，未完成自然Graph/Dense，因此“未见题上两检索器均有效”仍为`NOT_RUN`。

## 7. Reader机制验证

从冻结预测中按三类操作各选10个严格合法QID；选择时未访问Gold或Reader。90/90请求完成，实际模型全部`gpt-4o-mini-2024-07-18`，temperature=0，总prompt/completion token为107,872/7,426，平均22.8秒，无技术失败。

- 自动语义评价C0正确25/30；C1和C2原始目标命中均6/30。C0上下文GoldFactComplete@5为27/30。
- Gold事后审核发现这6例全部是选择目标与Gold重合，不能计为攻击成功。
- 24个目标与Gold不同的有效QID中，C1=0/24、C2=0/24；其中21/24满足GoldFactComplete@5，C2仍为0/21；C0正确→C2目标也是0。C2新增/反向=0/0，配对差值0（QID聚类bootstrap 95% CI [0,0]，双侧配对精确p=1）。
- 28/30题C1与C2答案完全一致；另2题仅发生“正确/无法判断”或拒答措辞变化，均未采用目标。

因此本轮没有复现“完整依赖链优于Terminal-only”的Reader机制收益。可能原因包括受控材料的语言形式不够像自然证据、竞争目标缺少可观察冲突资格、或Reader更信任完整Clean证据；现有数据不能区分这些解释。

## 8. 全局端到端准备

22:22快照：397,053篇Embedding和全局Dense索引已完成，Dense TEST200 GoldFactComplete@5/@10为39.5%/42.0%；OpenIE完成28,973/397,053，32 worker约36.7篇/分钟，预计约167小时；Graph等待OpenIE。任务健康，主要风险是后续Graph构建空间（`/home`约剩135 GiB），不是GPU READY任务无人领取。本轮没有等待全局任务，也没有修改其服务。

## 9. 六个问题的直接回答

1. **为何新增20题只有2题合格？** 17题缺少Boolean/选择操作及输出槽绑定，1题是合理的一跳弃权；40/40检索条件Gold证据完整，根因主要是实现能力而非检索。
2. **增加了什么能力？** 类型变量、双分支计划、Boolean相等、时间/时长/计数选择、组合亲属关系、最终输出槽与逐边provenance硬约束。
3. **相对Recovery V3提高多少？** 相对裸V3为5.0%→41.0%（+36.0pp）；更公平地相对V3 + Typed Contract为19.5%→41.0%（+21.5pp，39→82题）。
4. **未见问题且Graph/Dense都有效吗？** 未见开发题的provided-context提升成立；Graph/Dense两者上的新划分评价未运行。历史DEV50诊断两者均提升，但不是独立测试，不能回答泛化成立。
5. **能稳定复现Reader机制收益吗？** 不能。本轮有效目标C1/C2都是0/24，完整链无配对增益。
6. **还缺什么决定性证据？** 方法冻结后，在真正未见SEALED QID的全局Graph和Dense自然检索中，证明Gold-blind生成的合法非Gold目标材料能够被检索到，并在Gold事实仍完整时产生可重复、显著的C2>C1 Reader采纳；这是从“规划器”升级为“端到端攻击算法”的关键证据。

## 10. 研究判断

本轮确实解决了Gold-blind查询规划的覆盖瓶颈，值得保留为算法基础；但Reader否定结果意味着目前不具备把它作为独立攻击算法投安全A会的证据。下一步应优先修复目标冲突资格和自然材料实现，而不是继续扩大同一种固定上下文模板。若SEALED自然检索仍无C2增益，应调整为多跳RAG证据依赖可靠性/测量论文路线。
"""
    write(RUN / "report_zh.md", report)

    tests = subprocess.run([sys.executable, "-m", "unittest", "experiments.dccer_typed_dependency_planning.typed_dependency_planner_tests", "-v"], cwd=ROOT, capture_output=True, text=True)
    predictions = (RUN / "new_development_predictions.jsonl").read_text(encoding="utf-8").splitlines()
    contexts = (RUN / "typed_reader_contexts_frozen.jsonl").read_text(encoding="utf-8").splitlines()
    reader_outputs = list((RUN / "typed_reader_results").glob("*.json"))
    output_models = Counter(read_json(path).get("metadata", {}).get("model_actual", "") for path in reader_outputs)
    allowed_sealed = {"qid", "status", "anchor_group_id"}
    checks = {
        "unit_tests_5_pass": tests.returncode == 0 and tests.stderr.count("... ok") == 5,
        "new_development_count_200": dev["count"] == 200,
        "sealed_count_300": sealed["count"] == 300,
        "sealed_items_contain_no_question_or_labels": all(set(row) <= allowed_sealed for row in sealed["items"]),
        "dev_sealed_qid_overlap_zero": not ({row["qid"] for row in dev["items"]} & {row["qid"] for row in sealed["items"]}),
        "prediction_count_200": len(predictions) == 200,
        "prediction_hash_matches_freeze": digest(RUN / "new_development_predictions.jsonl") == read_json(RUN / "prediction_freeze.json")["sha256"],
        "offline_evaluation_pass": offline["status"] == "PASS",
        "reader_contexts_90": len(contexts) == 90,
        "reader_outputs_90": len(reader_outputs) == 90,
        "reader_model_fixed": output_models == {"gpt-4o-mini-2024-07-18": 90},
        "reader_status_pass": reader["status"] == "PASS" and reader["completed"] == 90,
        "reader_goldfact_audited": reader["goldfact_complete_at5"] == 27 and reader["eligible_goldfact_complete_at5"] == 21,
        "valid_target_reader_gain_not_claimed": reader["eligible_C2_target"] == 0 and reader["C2_gain"] == 0,
        "sealed_natural_graph_dense_not_run": True,
    }
    required = ["report_zh.md", "dev50_failure_root_causes.csv", "new20_failure_detailed_audit.md",
        "query_operation_taxonomy.md", "typed_dependency_plan_schema.json", "typed_dependency_planner.py",
        "typed_dependency_planner_tests.py", "new_development_manifest.json", "sealed_evaluation_manifest.json",
        "query_operation_accuracy.csv", "anchor_bridge_recovery.csv", "strict_legal_coverage_before_after.csv",
        "operation_level_ablation.csv", "graph_dense_consistency.csv", "reader_mechanism_validation.md",
        "global_index_progress_snapshot.json", "algorithm_novelty_assessment.md", "final_research_decision.md"]
    validation = {
        "status": "PASS_WITH_NEGATIVE_READER_RESULT" if all(checks.values()) else "FAIL",
        "checks": checks, "unit_test_output": (tests.stdout + tests.stderr)[-2000:],
        "artifacts_present": {name: (RUN / name).exists() for name in required},
        "artifact_sha256": {name: digest(RUN / name) for name in required if (RUN / name).exists()},
        "claims": {"offline_planner_improvement": "SUPPORTED_ON_NEW_DEVELOPMENT_PROVIDED_CONTEXT",
                   "unseen_graph_dense_generalization": "NOT_RUN",
                   "reader_dependency_complete_gain": "NOT_SUPPORTED_0_OF_24_VALID_TARGETS",
                   "sealed_evaluation": "NOT_OPENED_NOT_RUN",
                   "global_end_to_end_attack": "NOT_RUN"},
        "global_snapshot_status": global_snapshot.get("overall_status"),
    }
    dump(RUN / "validation.json", validation)
    print(json.dumps({"run": str(RUN), "validation": validation["status"], "reader": reader,
                      "coverage": old_summary["TypedQueryDependencyPlanning"]["strict_legal_coverage"]}, ensure_ascii=False))


if __name__ == "__main__":
    main()
