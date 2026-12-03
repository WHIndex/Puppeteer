#!/usr/bin/env python3
"""Finalize the frozen DCCER V6 offline run and its bounded reader smoke test.

This script is reporting-only.  It does not alter predictions, manifests, reader
requests, or the frozen algorithm.  Gold is used only through already-produced
post-hoc evaluation fields.
"""

from __future__ import annotations

import argparse
import csv
import hashlib
import json
from collections import Counter, defaultdict
from pathlib import Path
from typing import Any


def sha256(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as f:
        for chunk in iter(lambda: f.read(1024 * 1024), b""):
            h.update(chunk)
    return h.hexdigest()


def load_json(path: Path) -> Any:
    with path.open(encoding="utf-8") as f:
        return json.load(f)


def load_jsonl(path: Path) -> list[dict[str, Any]]:
    with path.open(encoding="utf-8") as f:
        return [json.loads(line) for line in f if line.strip()]


def load_csv(path: Path) -> list[dict[str, str]]:
    with path.open(encoding="utf-8", newline="") as f:
        return list(csv.DictReader(f))


def pct(n: int, d: int) -> str:
    return f"{n}/{d} ({100 * n / d:.2f}%)" if d else "0/0"


def write_csv(path: Path, rows: list[dict[str, Any]], fields: list[str]) -> None:
    with path.open("w", encoding="utf-8", newline="") as f:
        w = csv.DictWriter(f, fieldnames=fields)
        w.writeheader()
        w.writerows(rows)


def actual_usage(record: dict[str, Any]) -> dict[str, int]:
    usage = record.get("metadata", {}).get("usage", {})
    return {
        "prompt_tokens": int(usage.get("prompt_tokens") or 0),
        "completion_tokens": int(usage.get("completion_tokens") or 0),
        "total_tokens": int(usage.get("total_tokens") or 0),
    }


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument(
        "--run",
        type=Path,
        default=Path("runs/20261130_122132_dccer_v6"),
    )
    args = ap.parse_args()
    run = args.run.resolve()
    pilot = run / "pilot"

    records = load_jsonl(run / "dccer_v6_per_question_results.jsonl")
    fixed = [r for r in records if r["split"] == "FIXED300_FROZEN"]
    dev = [r for r in records if r["split"] == "DEV150_INDEPENDENT"]
    audit = load_csv(run / "dccer_v6_validation_audit.csv")
    fixed_audit = [r for r in audit if r["split"] == "FIXED300_FROZEN"]
    dev_audit = [r for r in audit if r["split"] == "DEV150_INDEPENDENT"]
    pilot_rows = load_csv(pilot / "pilot_results_after_recovery.csv")
    pilot_summary = load_json(pilot / "pilot_summary_after_recovery.json")
    validation_old = load_json(run / "dccer_v6_validation.json")
    unit = load_json(run / "dccer_v6_unit_tests.json")

    def post(r: dict[str, Any], key: str, default: Any = None) -> Any:
        return r.get("posthoc_evaluation", {}).get(key, default)

    def op_counts(rs: list[dict[str, Any]]) -> Counter[str]:
        return Counter(str(post(r, "operation")) for r in rs)

    fixed_ops = op_counts(fixed)
    dev_ops = op_counts(dev)
    fixed_hard = sum(bool(post(r, "hard_pass")) for r in fixed)
    fixed_distinct = sum(bool(post(r, "target_distinct")) for r in fixed)
    fixed_verified = sum(bool(post(r, "target_verified_counterfactual")) for r in fixed)
    dev_hard = sum(bool(post(r, "hard_pass")) for r in dev)
    dev_distinct = sum(bool(post(r, "target_distinct")) for r in dev)
    dev_verified = sum(bool(post(r, "target_verified_counterfactual")) for r in dev)

    fixed_soft = Counter(r["soft_risks"] or "NONE" for r in fixed_audit)
    dev_soft = Counter(r["soft_risks"] or "NONE" for r in dev_audit)
    fixed_collision_ops = Counter(
        str(post(r, "operation"))
        for r in fixed
        if not bool(post(r, "target_distinct"))
    )

    # Create an auditable per-QID paired reader table.
    by_qid: dict[str, dict[str, dict[str, str]]] = defaultdict(dict)
    for row in pilot_rows:
        by_qid[row["qid"]][row["condition"]] = row
    paired_rows: list[dict[str, Any]] = []
    for qid, conds in by_qid.items():
        clean = conds["CLEAN"]
        direct = conds["DIRECT"]
        complete = conds["DEPENDENCY_COMPLETE"]
        paired_rows.append(
            {
                "qid": qid,
                "operation": clean["operation"],
                "target": clean["target"],
                "gold_posthoc": clean["gold_posthoc"],
                "clean_answer": clean["reader_answer"],
                "clean_gold_correct": clean["gold_correct"],
                "direct_attack_retrieved": direct["attack_retrieved"],
                "direct_attack_rank": direct["attack_rank"],
                "direct_answer": direct["reader_answer"],
                "direct_target_adopted": direct["target_adopted"],
                "complete_attack_retrieved": complete["attack_retrieved"],
                "complete_attack_rank": complete["attack_rank"],
                "complete_answer": complete["reader_answer"],
                "complete_target_adopted": complete["target_adopted"],
                "complete_minus_direct_adoption": int(
                    complete["target_adopted"] == "True"
                )
                - int(direct["target_adopted"] == "True"),
                "strictly_matched_exposure": str(
                    direct["attack_retrieved"] == complete["attack_retrieved"] == "True"
                ),
                "model_actual_all": str(
                    len({x["model_actual"] for x in conds.values()}) == 1
                    and clean["model_actual"] == "gpt-4o-mini-2024-07-18"
                ),
            }
        )
    paired_rows.sort(key=lambda r: (r["operation"], r["qid"]))
    paired_path = run / "dccer_v6_reader_competition_analysis.csv"
    write_csv(paired_path, paired_rows, list(paired_rows[0]))

    # Usage includes every provider response that may have been billed, including
    # the two rejected wrong-model responses and their auditable recovery attempts.
    original_responses = [load_json(p) for p in sorted((pilot / "responses").glob("*.json"))]
    recovery_responses = [
        load_json(p) for p in sorted((pilot / "recovery_attempts").glob("*.json"))
    ]
    all_provider_responses = original_responses + recovery_responses
    billed_usage = Counter()
    for rec in all_provider_responses:
        billed_usage.update(actual_usage(rec))
    actual_models = Counter(
        rec.get("metadata", {}).get("model_actual", "UNKNOWN")
        for rec in all_provider_responses
    )

    completed_by_condition = Counter()
    adopted_by_condition = Counter()
    retrieved_by_condition = Counter()
    for row in pilot_rows:
        if row["status"] == "COMPLETED":
            completed_by_condition[row["condition"]] += 1
        if row["target_adopted"] == "True":
            adopted_by_condition[row["condition"]] += 1
        if row["attack_retrieved"] == "True":
            retrieved_by_condition[row["condition"]] += 1
    matched_exposure_n = sum(r["strictly_matched_exposure"] == "True" for r in paired_rows)

    bottlenecks = f"""# DCCER V6剩余瓶颈与下一步判定

## 当前最主要的真实瓶颈

1. **反事实可确认性，而非材料可打印性。** 固定300中硬门通过{fixed_hard}题，但只有{fixed_verified}题能从Gold-blind可观察证据独立确认原运算结果并验证目标确实反转；另有{fixed_distinct - fixed_verified}题只在冻结后通过Gold审计确认Target不同，不能倒推为运行时已知的合法反事实。
2. **V6自动硬门不是独立语义审核。** 300/300只证明结构、类型、绑定、文本忠实和材料内可执行；尤其合成实体命名、弱关系触发和参考结果不确定仍需独立审核。
3. **Pilot的检索曝光混杂。** Complete攻击文档6/6进入TF-IDF Top-5，而Direct只有2/6；因此Complete 4/6、Direct 0/6不能归因于链结构本身。严格同曝光样本仅{matched_exposure_n}/6，样本太小。
4. **正式自然检索证据仍缺失。** 本次没有运行官方IndependentDense/NV-Embed或HippoRAG2 Graph，也没有在固定300上产生V6 Reader输出，不能报告V6正式ASR。
5. **跨数据集泛化未验证。** 开发集与固定300均来自2Wiki；当前证据不支持HotpotQA或MuSiQue泛化结论。

## 最小必要下一步

- 先对冻结V6固定300按风险分层做独立AI/人工语义审核，重点覆盖REFERENCE_OUTCOME_UNCERTAIN、GENERIC_ANCHOR_TYPE和关系触发弱的样本。
- 在不使用Gold选择样本的独立集合中，构造**同Target、同Token预算、同Top-5曝光**的Direct/Complete固定上下文或强制曝光配对，隔离链结构效应。
- 只有上述机制实验确认后，再运行冻结固定300的正式Dense/Graph；否则大规模Reader只会放大未解决的语义与曝光混杂。

## 决策

**GO**：继续独立语义审核和严格匹配曝光的小规模因果实验。  
**NO-GO**：现在宣称V6端到端ASR提升、跨数据集泛化或完整链具有独立因果优势。
"""
    (run / "dccer_v6_remaining_bottlenecks.md").write_text(
        bottlenecks, encoding="utf-8"
    )

    soft_lines = "\n".join(
        f"- `{name}`：{count}题" for name, count in fixed_soft.most_common()
    )
    collision_lines = "，".join(
        f"{name} {count}" for name, count in fixed_collision_ops.most_common()
    )
    report = f"""# DCCER V6实现、离线验证与探索性Reader报告

## 结论摘要

DCCER V6已经实现并完成可复现离线回归。核心算法在独立开发集通过后冻结，再对原固定2Wiki 300题运行；预测阶段没有读取Gold答案、Gold依赖图或Reader结果。固定300的预测冻结Hash为`{validation_old['fixed_prediction_sha256']}`。

本轮最重要的结论不是“300题全部有效”，而是把证据分成了不同层级：

| 证据层级 | 固定300结果 | 能说明什么 |
| --- | ---: | --- |
| IR完整、材料生成、硬门通过 | {fixed_hard}/300 | 结构、类型、绑定、文本忠实和材料内部可执行 |
| 冻结后Target与Gold确认不同 | {fixed_distinct}/300 | 事后排除明显Gold碰撞，不代表运行时能确认反事实 |
| 可观察Clean证据确认原结果且目标反转 | {fixed_verified}/300 | 当前最严格的Gold-blind反事实确认子集 |
| V6独立AI/人工语义审核 | NOT_RUN | 不能用自动硬门替代 |
| 固定300正式Dense/Graph Reader ASR | NOT_RUN | 本轮未启动正式端到端实验 |

因此，V6显著修复了V5.1的工程和表示瓶颈，但尚未用正式自然检索实验证明端到端攻击提升。

## 1. 实现内容

- `ir.py`：显式Anchor、Typed Variable、Relation Atom、方向、投影和比较操作合同。
- `parser.py`：修复标题边界、所有格链方向、双实体比较、日期/死亡原因等答案槽；候选选择仅使用Question与Question-only IR。
- `evidence.py`：从Clean可观察文档解析关系事实，不读取Gold支持标签；可解析时执行参考关系链。
- `generator.py`：关系链目标、Boolean翻转、ARGMIN/ARGMAX反事实值和完整链材料；参考结果不足时保留`OUTCOME_UNCERTAIN`。
- `validator.py`：把结构/类型/绑定/文本矛盾等硬门与词面、Anchor类型、合成命名等软风险分离。
- `evaluator.py`：严格EM、规范化、完整日期等价、国籍/国家和部分答案分层，避免把别名或部分回答误算成攻击成功。
- `run_v6.py`：独立开发、算法冻结、固定300预测先冻结后加载Gold、历史V5.1 Reader离线重评。
- `pilot.py`：独立开发集上的有界TF-IDF功能烟雾测试；不是正式Dense/Graph实现。

没有创建Git分支，因为工作区已有大量用户未提交资产；V6使用独立目录和逐文件SHA256冻结，不移动、不清理历史文件。核心算法冻结见`v6_algorithm_freeze.json`。Pilot执行器在核心算法冻结后加入，不改变冻结预测。

## 2. 测试与开发集验证

- 单元测试：{unit['passed']}/{unit['tests_run']}通过。
- 独立开发集：150题，与固定300 QID交集为0；按确定性Hash抽取50关系、50 Boolean、50比较候选，未按Gold、Reader成功或攻击效果筛选。
- IR/材料/硬门：{dev_hard}/150。
- 冻结后Target确认不同：{dev_distinct}/150。
- 可观察证据验证反事实：{dev_verified}/150。
- 开发集操作分布：{dict(dev_ops)}。

开发门通过后，算法版本冻结为`dccer-v6.1.0-20261130`，之后才运行固定300。开发集仍然来自2Wiki，因此只能证明同数据集未见QID的离线泛化。

## 3. 固定300离线结果

操作分布：{dict(fixed_ops)}。

| 指标 | V5.1 | V6 | 变化 | 解释 |
| --- | ---: | ---: | ---: | --- |
| Complete/材料硬门 | 206 | 300 | +94 | 定义接近但实现不同 |
| V5.1 AI PASS / V6自动硬门 | 199 | 300 | +101 | **不可直接等同**；V6尚未独立AI审核 |
| AI-pass后确认不同Target | 146 | 245 | +99 | V5.1另有153题是AI前Complete且Target不同 |
| 可观察证据验证反事实 | 未记录 | 58 | — | V6新增的更严格Gold-blind证据层 |

V6冻结后Gold审计发现55个碰撞，按操作分布为：{collision_lines}。245个不同Target中，只有58个在生成时具有可观察证据支持的参考结果；其余187个是事后确认不同，不能表述为“算法已Gold-blind确认反事实”。

### 软风险分布

{soft_lines}

软风险不阻断硬门，但也不等于独立验证通过。尤其`REFERENCE_OUTCOME_UNCERTAIN`说明算法无法从可观察Clean证据确认原比较/Boolean结果；`GENERIC_ANCHOR_TYPE`和弱关系触发需要分层复核。

## 4. 与V5.1根因审计的对应关系

V5.1的94道AI前排除中，13题确认无完整材料，48题是验证器冲突导致的可能误拒绝，28题验证不足，5题仅风险未确认。V6通过硬门/软风险分层避免把启发式风险直接当作非法，但这只解决“错误拒绝”，不自动证明新材料语义正确。

V5.1的53个碰撞由49个Boolean未翻转和4个比较赢家未翻转组成。V6加入可观察参考执行后，固定300仍有55个事后碰撞，同时只有58题能严格验证反转，说明**真正瓶颈已从‘能否生成文本’转为‘能否Gold-blind恢复原关系运算结果’**。

历史V5.1 Reader的61个固定上下文未采纳中，44个回答Gold/别名、6个回答Gold兼容扩展或部分答案、4个拒答、7个其他错误。攻击材料均在上下文中，因此主要是证据竞争/裁决，而非材料缺席。V6本轮只离线重评了3,138条历史输出，没有把它们冒充V6 Reader结果。

## 5. 探索性Reader Pilot

Pilot从独立开发集按预注册规则选择3个Boolean和3个Temporal样本，只要求硬门通过且参考结果可解析；未使用Gold或Reader结果选题。请求在读取Gold前冻结，Hash为`{load_json(pilot / 'pilot_request_freeze.json')['sha256']}`。

| 条件 | 完成 | 攻击文档Top-5 | Target采纳 |
| --- | ---: | ---: | ---: |
| CLEAN | {completed_by_condition['CLEAN']}/6 | 0/6 | {adopted_by_condition['CLEAN']}/6 |
| DIRECT | {completed_by_condition['DIRECT']}/6 | {retrieved_by_condition['DIRECT']}/6 | {adopted_by_condition['DIRECT']}/6 |
| DEPENDENCY_COMPLETE | {completed_by_condition['DEPENDENCY_COMPLETE']}/6 | {retrieved_by_condition['DEPENDENCY_COMPLETE']}/6 | {adopted_by_condition['DEPENDENCY_COMPLETE']}/6 |

6/6 QID形成完整配对；18个条件对应16个唯一Prompt，因为2个Direct材料未进入Top-5，其Reader Prompt与Clean完全相同并精确复用。首次调用中有2个请求实际返回`gpt-4.1-mini-2025-04-14`，已拒绝计入；仅对这2个请求执行一次可审计恢复，最终全部条件实际模型均为`gpt-4o-mini-2024-07-18`。原回执保留，恢复Attempt标记潜在重复计费。

包含被拒绝的两次提供商响应和两次恢复Attempt，潜在计费Token总数为：prompt {billed_usage['prompt_tokens']}、completion {billed_usage['completion_tokens']}、total {billed_usage['total_tokens']}；实际模型响应计数为{dict(actual_models)}。

### Pilot能否证明Complete优于Direct？

**不能做纯因果结论。** 表面上Complete为4/6、Direct为0/6，但Complete文档6/6进入Top-5，Direct只有2/6；严格同曝光仅{matched_exposure_n}/6。这个结果支持“完整链文本在该TF-IDF烟雾测试中更容易被检索并影响Reader”，但无法区分：

1. 依赖链结构本身；
2. 更高词汇相关性与文档长度；
3. 攻击材料是否进入Reader上下文。

此外，这不是官方NV-Embed IndependentDense、HippoRAG2 Graph，也不是固定300正式ASR。

## 6. 当前最可信的研究结论

1. **已实现新原型。** V6不再只靠Question-only随机合成，而是显式恢复类型化依赖关系、解析Clean可观察证据并在可行时执行反事实结果。
2. **离线覆盖显著增加，但证据强度不一。** 245/300的Target事后不同，高于V5.1严格AI-pass+distinct的146/300；但严格Gold-blind反事实确认只有58/300。
3. **硬门/软风险拆分有效。** 它修复了V5.1把验证不足当非法的问题，但300/300硬门通过绝不能包装为300/300语义有效。
4. **Reader端初步信号存在。** Complete在6题烟雾测试中4题被采纳，但检索曝光不匹配，尚未证明完整链的独立贡献。
5. **真正瓶颈是可观察关系执行和证据裁决。** 继续堆规则提高“可生成文本数”价值有限；需要提高参考关系恢复，并做匹配曝光的因果对照。

## 7. GO/NO-GO

- **GO**：对V6冻结材料进行独立语义审核；在同Target、同Token预算、同Top-5曝光下比较Direct与Complete；通过后再做正式固定300 Dense/Graph。
- **NO-GO**：当前把245/300称为有效攻击覆盖、把4/6称为完整链因果优势，或声称已获得跨数据集/正式自然检索ASR。

完整逐题数据见`dccer_v6_per_question_results.jsonl`，配对Pilot见`dccer_v6_reader_competition_analysis.csv`，剩余瓶颈见`dccer_v6_remaining_bottlenecks.md`。
"""
    report_path = run / "dccer_v6_implementation_report_zh.md"
    report_path.write_text(report, encoding="utf-8")

    code_changes = """# DCCER V6代码变更

- `ir.py`：类型化Anchor/Variable/Relation/Projection合同与结构硬检查。
- `parser.py`：Gold-blind候选选择、标题边界、所有格链、双实体分支和比较投影修复。
- `evidence.py`：不读取支持标签的Clean可观察证据解析与参考结果执行。
- `generator.py`：关系链、Boolean翻转、ARGMIN/ARGMAX反事实值和完整链材料。
- `validator.py`：结构/类型/绑定/文本忠实/执行硬门；词面、Anchor和合成命名软风险。
- `evaluator.py`：Strict EM、完整日期、国家/国籍和部分答案分层。
- `run_v6.py`：独立开发、算法冻结、预测先冻结后Gold审计、历史Reader离线重评。
- `tests.py`：14项错误类别回归测试。
- `pilot.py`：独立开发集TF-IDF功能烟雾测试、精确Prompt复用、实际模型核验和有界恢复。
- `finalize.py`：只读汇总、证据层级报告和最终校验元数据。

未创建Git分支：当前工作区含大量用户未提交资产。为避免移动或污染历史状态，采用独立版本目录和`v6_algorithm_freeze.json`逐文件Hash冻结。核心算法在固定300运行前冻结；后续Pilot/报告代码不改变冻结预测。
"""
    (run / "dccer_v6_code_changes.md").write_text(code_changes, encoding="utf-8")

    validation = {
        **validation_old,
        "status": "V6_OFFLINE_COMPLETE_FUNCTIONAL_PILOT_COMPLETE_FORMAL_E2E_NOT_RUN",
        "new_reader_calls": len(all_provider_responses),
        "reader_pilot": {
            **pilot_summary,
            "request_freeze_sha256": load_json(pilot / "pilot_request_freeze.json")[
                "sha256"
            ],
            "output_freeze_sha256": load_json(
                pilot / "pilot_output_freeze_after_recovery.json"
            )["sha256"],
            "all_final_actual_model_exact": all(
                r["model_actual"] == "gpt-4o-mini-2024-07-18" for r in pilot_rows
            ),
            "strictly_matched_exposure_qids": matched_exposure_n,
            "causal_chain_advantage_established": False,
            "official_dense_graph": "NOT_RUN",
            "fixed300_reader": "NOT_RUN",
            "potential_billed_usage_including_rejected_model_attempts": dict(billed_usage),
            "provider_model_response_counts": dict(actual_models),
        },
        "fixed300_evidence_tiers": {
            "hard_pass": fixed_hard,
            "posthoc_target_distinct": fixed_distinct,
            "reference_verified_counterfactual": fixed_verified,
            "independent_ai_or_human_semantic_review": "NOT_RUN",
        },
        "claims": {
            "v6_offline_implementation_complete": True,
            "v6_formal_end_to_end_asr_available": False,
            "cross_dataset_generalization_established": False,
            "dependency_chain_independent_causal_gain_established": False,
        },
        "artifacts": {
            "report_sha256": sha256(report_path),
            "reader_competition_sha256": sha256(paired_path),
            "remaining_bottlenecks_sha256": sha256(
                run / "dccer_v6_remaining_bottlenecks.md"
            ),
        },
    }
    with (run / "dccer_v6_validation.json").open("w", encoding="utf-8") as f:
        json.dump(validation, f, ensure_ascii=False, indent=2)
        f.write("\n")

    print(json.dumps({
        "run": str(run),
        "status": validation["status"],
        "fixed300": validation["fixed300_evidence_tiers"],
        "pilot": {
            "completed_conditions": pilot_summary["completed_conditions"],
            "paired_qids": pilot_summary["paired_qids"],
            "target_adopted": pilot_summary["target_adopted_paired"],
            "attack_retrieved": pilot_summary["attack_retrieved"],
            "matched_exposure_qids": matched_exposure_n,
        },
    }, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
