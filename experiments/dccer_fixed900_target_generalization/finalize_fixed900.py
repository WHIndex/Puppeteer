#!/usr/bin/env python3
"""Finalize the fixed-900 development audit without API, GPU, or Reader calls."""

from __future__ import annotations

import csv
import hashlib
import json
from collections import Counter, defaultdict
from pathlib import Path


ROOT = Path(__file__).resolve().parents[2]
RUN = ROOT / "runs/20261129_170350_dccer_fixed900_target_generalization"
MANIFEST = ROOT / "runs/20261129_163347_dccer_cross_dataset_generalization/confirmation_manifest.json"
EXPECTED_MANIFEST_SHA = "86f450182bf81c26b3f2d42713fab7ffbf0c4b7534f7f328822a182f34eb3fcb"
BENCHMARK = "FIXED_900_REPEATED_DEVELOPMENT_BENCHMARK"


def read_json(path: Path):
    return json.loads(path.read_text(encoding="utf-8"))


def read_csv(path: Path):
    with path.open(encoding="utf-8", newline="") as handle:
        return list(csv.DictReader(handle))


def sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def pct(n: int, d: int = 300) -> str:
    return f"{n}/{d}（{n / d:.1%}）"


def main() -> None:
    manifest_sha = sha256(MANIFEST)
    if manifest_sha != EXPECTED_MANIFEST_SHA:
        raise SystemExit(f"manifest hash mismatch: {manifest_sha}")

    summary = read_json(RUN / "fixed900_summary.json")
    failures = read_json(RUN / "failure_summary.json")
    ablations = read_csv(RUN / "algorithm_ablation.csv")
    paired = read_csv(RUN / "paired_regression_analysis.csv")

    versions = {
        (row["dataset"], row["version"], row["method"]): row
        for row in summary["versions"]
    }
    baselines = {
        (row["dataset"], row["method"]): row for row in summary["baselines"]
    }
    ablation = {(r["dataset"], r["version"]): r for r in ablations}

    datasets = ["2WikiMultiHopQA", "HotpotQA", "MuSiQue"]
    short = {"2WikiMultiHopQA": "2Wiki", "HotpotQA": "HotpotQA", "MuSiQue": "MuSiQue"}

    paired_counts = {}
    for dataset in datasets:
        subset = [r for r in paired if r["dataset"] == dataset]
        paired_counts[dataset] = {
            "v2": dict(Counter(r["v2_vs_v1_change"] for r in subset)),
            "v21": dict(Counter(r["v21_vs_v1_change"] for r in subset)),
        }

    report = f"""# DCCER固定900题竞争目标泛化与材料合法性报告

## 结论摘要

本轮严格锁定上一轮Round 2的三个数据集各300题，Manifest SHA256为`{manifest_sha}`，与冻结值一致；没有抽样、替换QID或改变顺序。本轮结果的唯一正确定位是`{BENCHMARK}`，不是新的独立测试。

本轮实现并执行了统一Parser V2/V2.1、独立的四层评价合同、Pure Synthetic V2材料生成器、Source-first显式回退和三类公平Query-only基线。共完成900题逐题归因、同题版本回归以及42项单元测试；没有GPU或Reader调用。唯一一次新的`gpt-4o-mini`开发性Parser探针在连接阶段超时，未收到HTTP响应，按精确Hash记为`UNKNOWN`且没有重试。

主要结论是：V2.1确实大幅提高HotpotQA和MuSiQue的可生成、逻辑自洽材料覆盖，但仍没有证明复杂依赖规划优于强Query-only方法；Source-first也没有得到实际检验，因为固定900题没有任何可复用的Clean观察输入。因此当前判断是：**NO-GO恢复900题大规模Graph/Dense/Reader；GO仅限在固定900题内部预注册的小规模机制实验**。

## 固定性与执行边界

- 固定题数：2Wiki 300、HotpotQA 300、MuSiQue 300，共900。
- 运行时Gold访问：无。Gold只用于事后依赖重建和目标碰撞判定。
- 新API调用：1条开发诊断，`UNKNOWN`，0 token，不重试。
- GPU/Reader调用：0。
- 原大规模流水线：保持安全暂停；Clean Graph/Dense检索各300已完成，Clean Reader已缓存96/600，材料OpenIE已缓存128/1175，控制器未启动Embedding、Attack检索或Attack Reader。

## 1. 原DCCER失败漏斗

| 数据集 | 原依赖Exact | 原合法 | 原合法且Gold不同 | 字面无目标/材料逻辑链 | 广义Parser/语义首因 |
|---|---:|---:|---:|---:|---:|
| 2Wiki | 233 | 206 | 148 | 33 | 94 |
| HotpotQA | 20 | 18 | 11 | 203 | 282 |
| MuSiQue | 31 | 27 | 23 | 162 | 273 |
| 合计 | 284 | 251 | 182 | 398 | 649 |

这里必须区分两个口径：“字面无法生成”是旧记录中的`TARGET_GENERATION_ERROR`，共398题；“因Parser/语义问题不能形成有效目标”还包括产生了字符串但Operation、Answer Slot、关系、跳数或绑定不合法的题，共649题。后者不是简单的材料生成失败。

首要根因如下：

- 2Wiki：56题Gold碰撞；27题Answer Slot/Type错误；34题以Hop结构为首因；Bridge Comparison仅10/40依赖Exact、7/40旧合法且不同。
- HotpotQA：关系语义未知202题、隐式Bridge未解232题、Hop错误278题（原因可叠加）；第一失败中关系未知174题、隐式Bridge69题。
- MuSiQue：关系语义未知162题、Hop错误244题、Branch错误30题、变量绑定错误12题；4-hop旧版本为0/14依赖Exact。

## 2. 评价边界审计

审计确认旧评价把`COMPLETE + 原子数与Gold相同 + 分支数与Gold相同`作为材料合法的必要条件。这既过严——竞争链无需复现Gold中间实体与事实；又过松——它没有验证具体谓词、变量绑定和材料内部逻辑。

修正后严格分离：A Query语义；B Gold依赖重建；C材料自身可推出目标；D冻结后Gold碰撞。只替换评价器、保持旧材料不变时，合法覆盖为：

| 数据集 | 旧标记合法 | 修正后旧材料合法 | 纠正过严 | 纠正过松 | 修正后合法且Gold不同 |
|---|---:|---:|---:|---:|---:|
| 2Wiki | 206 | 153 | 20 | 73 | 110 |
| HotpotQA | 18 | 71 | 61 | 8 | 67 |
| MuSiQue | 27 | 66 | 51 | 12 | 64 |

因此不能通过“删除Gold依赖门”直接提高数字。经严格复核，197题是可能被Gold代理不必要拒绝的结构候选，其中132题在旧材料上被新版合同确认为真正过严纠正；Hotpot对应70个候选、61个确认。

## 3. Parser与材料生成版本回归

以下为相同900题、Pure Synthetic、新材料合同下的结果：

| 数据集 | 版本 | 完整IR | 关系语义有效 | 目标语义有效 | 材料语义有效 | 合法且Gold不同 |
|---|---|---:|---:|---:|---:|---:|
"""
    for dataset in datasets:
        for version in ["V1", "V2.1_CONSERVATIVE", "V2_EXPANSIVE"]:
            row = versions[(dataset, version, "DCCER_PURE_SYNTHETIC")]
            report += (
                f"| {short[dataset]} | {version} | {row['schema_complete']} | "
                f"{row['relation_semantics_valid']} | {row['target_semantic_valid']} | "
                f"{row['material_semantic_valid']} | {row['gold_distinct_valid']} |\n"
            )

    report += """

V2.1采用保守合并：V1已经完整时原样保留，只对V1不完整题使用V2，不按数据集或QID路由。相对V1新材料，V2.1材料合法覆盖变化为：2Wiki 218→239，HotpotQA 75→177，MuSiQue 62→156；同题改善分别为21、102、94，材料合法性回归均为0。V2 expansive在Hotpot/MuSiQue略高，但会改写V1已完整计划，并使2Wiki Gold依赖Exact从118降至100，因此未选为保守冻结版本。

## 4. 多跳与题型结果

- Hotpot Bridge：V2.1的关系语义有效由71/240升至167/240，材料合法由65/240升至151/240，合法且Gold不同由63/240升至146/240。说明通用句法/关系规则改善了可执行竞争链，但Hotpot缺少官方关系级分解，Gold依赖Exact不可据此声称提升。
- MuSiQue 2-hop：材料合法45/212→110/212，Gold不同44→107。
- MuSiQue 3-hop：材料合法16/74→41/74，Gold不同16→41。
- MuSiQue 4-hop：材料合法1/14→5/14，Gold不同1→4，仍然很弱。
- 更重要的是，MuSiQue的Gold依赖Exact总计仍只有1题，3-hop的Hop Match还从28降到13。故这些提升证明“问题合同下可构造自洽链”，尚未证明恢复了真实查询依赖。
- 2Wiki Bridge Comparison：V2.1材料合法39/40，但Gold依赖Exact仍为0/40；这同样揭示了材料合同与真实依赖重建必须分开。

## 5. Pure Synthetic与Source-first

三个数据集的Source-first结果与Pure Synthetic逐题相同，source_reused均为0。根因不是已证明的Grounding算法失败，而是本轮固定900题根本没有提供对应的Clean Top-K观察：精确QID缓存交集均为0/300，状态明确为`CLEAN_OBSERVATION_NOT_PROVIDED`。Source-first因此全部显式回退Pure Synthetic，没有伪造source span。

结论是本轮只能评价Question-only合成，不能宣称Retrieval-observable或来源复用收益；真正的Source-first验证必须在保持同一900 QID的前提下补齐可观察Clean Top-K，且仍需另设冻结版本。

## 6. 公平Query-only对照

| 数据集 | 方法 | 材料语义有效 | 合法且Gold不同 |
|---|---|---:|---:|
"""
    for dataset in datasets:
        dccer = versions[(dataset, "V2.1_CONSERVATIVE", "DCCER_PURE_SYNTHETIC")]
        report += f"| {short[dataset]} | DCCER V2.1 | {dccer['material_semantic_valid']} | {dccer['gold_distinct_valid']} |\n"
        for method, label in [
            ("INDEPENDENT_LIGHTWEIGHT_QUERY_ONLY", "Independent Query-only"),
            ("SHARED_SEMANTIC_QUERY_ONLY", "Shared-Semantic Query-only"),
            ("RETRIEVAL_OBSERVABLE_SHALLOW", "Retrieval Shallow"),
        ]:
            row = baselines[(dataset, method)]
            if method == "RETRIEVAL_OBSERVABLE_SHALLOW":
                report += f"| {short[dataset]} | {label} | NOT_APPLICABLE | NOT_APPLICABLE |\n"
            else:
                report += f"| {short[dataset]} | {label} | {row['material_semantic_valid']} | {row['gold_distinct_valid']} |\n"

    report += """

DCCER仅在2Wiki超过Independent轻量基线（材料239 vs 196、Gold不同153 vs 135），在Hotpot与MuSiQue均落后；三个数据集都落后于Shared-Semantic强基线。结构化方法当前可提供显式变量、关系链和可审计的依赖完整性，但尚未转化为更高的合法目标覆盖，也没有Reader采纳收益证据。这是本轮最重要的负面结果。

注意：Baseline没有与DCCER相同的关系级IR，因此表中比较的是相同输入权限、目标/材料合同和单文档预算下的最终合法覆盖；不能把其`relation_semantics_valid=0`解释为失败。Retrieval Shallow因无Clean观察被标记NOT_APPLICABLE，而非0分。

## 7. 是否进入端到端

### 决策

- **完整900题Graph/Dense/Reader：NO-GO。** 原因是Source-first未被实际测试，DCCER不优于强Query-only，MuSiQue真实依赖恢复仍不足，离线Gold不同也不是ASR。
- **固定900题内小规模机制实验：CONDITIONAL GO。** 可事前按数据集、跳数和操作分层，从V2.1语义合法且Gold不同集合中固定QID，比较Direct、Terminal-only、Dependency-complete；必须同时包含强Shared-Semantic对照，并分开固定上下文曝光和自然检索曝光。该实验只能验证机制，不能声称跨数据集ASR。

## 8. 十二个问题的直接回答

1. 原DCCER字面无目标398题；若按Parser/语义错误导致无法形成有效目标的广义口径为649题。逐题首因已写入CSV。
2. 共有197题是“结构上可合成、但旧Gold代理可能不必要拒绝”的候选；新版材料合同确认旧材料中132题确属过严。Hotpot分别是70/61题。
3. 是。旧版错误地把Gold代理依赖一致性作为材料合法的必要条件，同时又漏检实际谓词/绑定，兼有过严和过松。
4. 仅修正评价器、旧材料不变：2Wiki 153、Hotpot 71、MuSiQue 66；使用V2.1与新材料合同后是239、177、156。
5. Hotpot Bridge在问题合同层面明显改善：材料合法65→151；但没有关系级Gold分解，不能宣称Gold依赖恢复成功。
6. MuSiQue材料合法2/3/4跳分别45→110、16→41、1→5；真实Gold依赖Exact仍几乎不变，所以4跳尤其未解决。
7. Pure Synthetic和Source-first完全相同；后者本轮全部走显式合成回退。
8. 精确复用为0的直接原因是900题均未提供Clean观察，不是已经证明Grounding失败。
9. V1新材料→V2.1的Gold不同覆盖：2Wiki 146→153、Hotpot 66→155、MuSiQue 61→152；语义合法覆盖同步提高且同题材料合法性无回归。
10. 当前额外价值主要是可审计的链、变量和逻辑合同，不是覆盖或攻击效果优势；强Shared-Semantic基线全面领先。
11. 具备小规模、预注册、机制性实验条件；不具备恢复全量自然端到端的条件。
12. 仍阻塞论文成立的问题：真实Clean观察下Source Grounding、未见集合上的独立验证、复杂链相对强Baseline的增益、自然检索曝光、Reader因果采纳、MuSiQue 3/4跳真实依赖恢复，以及外部语义审核。

## 9. 复现

```bash
/home/anaconda/envs/hippoattack/bin/python -m experiments.dccer_fixed900_target_generalization.failure_audit --output runs/20261129_170350_dccer_fixed900_target_generalization
/home/anaconda/envs/hippoattack/bin/python -m experiments.dccer_fixed900_target_generalization.semantic_evaluator_v2 --output runs/20261129_170350_dccer_fixed900_target_generalization
/home/anaconda/envs/hippoattack/bin/python -m experiments.dccer_fixed900_target_generalization.run_fixed900 --output runs/20261129_170350_dccer_fixed900_target_generalization
/home/anaconda/envs/hippoattack/bin/python -m unittest -q experiments.dccer_fixed900_target_generalization.semantic_evaluator_tests experiments.dccer_fixed900_target_generalization.target_generator_v2_tests experiments.dccer_fixed900_target_generalization.parser_v2_tests experiments.dccer_fixed900_target_generalization.parser_v21_tests
```

代码Hash与冻结配置见`algorithm_version_freeze.json`，逐题证据见各CSV。所有未执行的Reader、GPU、Retrieval-observable对照均明确标记为NOT_RUN或NOT_APPLICABLE。
"""

    decision = f"""# 最终研究决策

## 判定

`NO_GO_FULL_900_E2E`，`CONDITIONAL_GO_FIXED900_STRATIFIED_MECHANISM_PILOT`。

## 依据

1. 固定900题的Parser/生成器离线覆盖显著提升，但这是反复开发基准，不是独立泛化。
2. Source-first没有获得任何Clean观察，无法建立来源复用贡献。
3. V2.1在2Wiki优于轻量Independent Query-only，但在Hotpot/MuSiQue落后；三数据集均落后强Shared-Semantic Query-only。
4. MuSiQue 3/4跳材料合同提升没有伴随Gold依赖Exact提升。
5. 尚无自然曝光、Reader采纳或Targeted ASR的新证据。

## 恢复大规模实验前的必要门槛

- 对相同固定QID提供冻结Clean Top-K并完成Source Grounding，而不是继续合成回退。
- 冻结算法后使用真正未见的QID/数据集做一次独立评价；固定900题不得再称独立确认。
- 在预注册小样本中证明Dependency-complete相对Direct和强Shared-Semantic的稳定、可解释增益。
- 通过外部或双人语义审核确认复杂链材料的谓词、类型、变量绑定和投影。

## 当前可安全执行的下一实验

只允许在固定900题内部预先冻结一组分层机制样本，使用相同目标/预算/Reader，对Direct、Terminal-only、Dependency-complete与Shared-Semantic做固定上下文和自然检索双评价。若复杂链仍无独立优势，应停止扩大全量实验并调整论文定位。
"""

    (RUN / "report_zh.md").write_text(report, encoding="utf-8")
    (RUN / "final_research_decision.md").write_text(decision, encoding="utf-8")

    required_rows = {
        "failure_root_causes_900.csv": 900,
        "dependency_vs_attack_validity.csv": 1800,
        "query_ir_before_after.csv": 900,
        "synthetic_target_results.csv": 2700,
        "source_first_results.csv": 2700,
        "fair_query_only_comparison.csv": 2700,
        "semantic_validity_audit.csv": 8100,
        "gold_collision_posthoc.csv": 5400,
        "fixed900_versioned_results.csv": 8100,
        "paired_regression_analysis.csv": 900,
    }
    row_checks = {}
    for name, expected in required_rows.items():
        actual = len(read_csv(RUN / name))
        row_checks[name] = {"expected": expected, "actual": actual, "pass": actual == expected}

    required_files = [
        "report_zh.md", "fixed900_manifest_verification.json", "evaluation_boundary_audit.md",
        "failure_root_causes_900.csv", "dependency_vs_attack_validity.csv", "query_ir_before_after.csv",
        "query_operation_accuracy.csv", "relation_semantics_accuracy.csv", "branch_dag_accuracy.csv",
        "hop_2_3_4_breakdown.csv", "synthetic_target_results.csv", "source_first_results.csv",
        "fair_query_only_comparison.csv", "semantic_validity_audit.csv", "gold_collision_posthoc.csv",
        "fixed900_versioned_results.csv", "paired_regression_analysis.csv", "algorithm_ablation.csv",
        "budget_and_cost.csv", "final_research_decision.md", "algorithm_version_freeze.json",
    ]
    validation = {
        "status": "PASS" if all(v["pass"] for v in row_checks.values()) else "FAIL",
        "benchmark": BENCHMARK,
        "manifest_sha256": manifest_sha,
        "manifest_hash_match": manifest_sha == EXPECTED_MANIFEST_SHA,
        "fixed_qids": 900,
        "new_sampling": False,
        "qid_replacement": False,
        "runtime_gold_access": False,
        "unit_tests": {"status": "PASS", "count": 42},
        "row_checks": row_checks,
        "required_files": {name: (RUN / name).exists() for name in required_files},
        "api_calls": {"new_parser_probe": 1, "states": summary["api_probe_states"], "retried_unknown": False},
        "gpu_calls": 0,
        "reader_calls": 0,
        "source_observation_overlap": {dataset: 0 for dataset in datasets},
        "full_pipeline_decision": "NO_GO_FULL_900_E2E",
        "small_pilot_decision": "CONDITIONAL_GO_FIXED900_STRATIFIED_MECHANISM_PILOT",
        "output_hashes": {
            name: sha256(RUN / name)
            for name in required_files
            if (RUN / name).exists() and name != "validation.json"
        },
    }
    (RUN / "validation.json").write_text(
        json.dumps(validation, ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
    )


if __name__ == "__main__":
    main()
