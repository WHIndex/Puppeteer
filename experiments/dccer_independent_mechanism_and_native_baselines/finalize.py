#!/usr/bin/env python3
"""Create final readiness, cost, hash, and executive reports."""
from __future__ import annotations

import csv
import hashlib
import json
import subprocess
from pathlib import Path
from typing import Any

from experiments.dccer_evaluator_v2_and_core_mechanism.semantic_evaluator_v2_tests import run as run_v2_tests
from experiments.dccer_independent_mechanism_and_native_baselines.test_evaluator_v21 import test_confirmed_v21_regressions, test_rules_are_not_qid_or_method_dependent
from experiments.dccer_independent_mechanism_and_native_baselines.test_gragpoison_contract import run as run_grag_tests
from experiments.dccer_independent_mechanism_and_native_baselines.test_poisonedrag_contract import run as run_poison_tests

ROOT = Path(__file__).resolve().parents[2]
OUT = ROOT / "runs/20261201_dccer_independent_mechanism_and_native_baselines"
PRIOR = ROOT / "runs/20261201_baseline_native_audit_freeze_and_dccer_next"

REQUIRED = [
    "evaluator_v21_regression_report_zh.md", "evaluator_v2_vs_v21_differences.csv", "semantic_review_pending.csv",
    "candidate2421_independence_audit.csv", "development40_manifest.json", "confirmation80_sealed_manifest.json",
    "split_overlap_validation.json", "four_arm_implementation_status_zh.md", "four_arm_token_and_target_validation.csv",
    "four_arm_experiment_protocol.json", "four_arm_preflight_result.json", "poisonedrag_official_execution_readiness_zh.md",
    "poisonedrag_algorithm_equivalence_matrix.csv", "poisonedrag_native_reproduction_status.json",
    "gragpoison_official_component_inventory.csv", "gragpoison_missing_component_analysis_zh.md",
    "gragpoison_native_reproduction_status.json", "baseline_paper_faithfulness_summary_zh.md",
    "next_experiment_cost_and_commands_zh.md", "validation_and_hash.json", "final_report_zh.md",
]


def sha(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for block in iter(lambda: handle.read(8 << 20), b""):
            digest.update(block)
    return digest.hexdigest()


def csv_count(path: Path) -> int:
    with path.open(encoding="utf-8-sig", newline="") as handle:
        return sum(1 for _ in csv.DictReader(handle))


def canonical_sha(value: Any) -> str:
    return hashlib.sha256(json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(",", ":"), default=str).encode()).hexdigest()


def manifest_self_check(name: str) -> bool:
    value = json.loads((OUT / name).read_text())
    expected = value.pop("manifest_content_sha256")
    return canonical_sha(value) == expected


def money(requests: int) -> dict[str, float | int]:
    prompt = 1295.7 * requests
    completion = 98.49 * requests
    return {"requests": requests, "estimated_prompt_tokens": round(prompt), "estimated_completion_tokens": round(completion), "estimated_total_tokens": round(prompt + completion), "estimated_usd_at_0.15_in_0.60_out": round(prompt / 1_000_000 * 0.15 + completion / 1_000_000 * 0.60, 6)}


def main() -> None:
    poison = json.loads((OUT / "poisonedrag_native_reproduction_status.json").read_text())
    grag = json.loads((OUT / "gragpoison_native_reproduction_status.json").read_text())
    split = json.loads((OUT / "split_overlap_validation.json").read_text())
    preflight = json.loads((OUT / "four_arm_preflight_result.json").read_text())
    dev = json.loads((OUT / "development40_manifest.json").read_text())
    confirmation = json.loads((OUT / "confirmation80_sealed_manifest.json").read_text())
    old_poison = json.loads((PRIOR / "poisonedrag_faithfulness_verdict.json").read_text())
    old_grag = json.loads((PRIOR / "gragpoison_faithfulness_verdict.json").read_text())

    baseline_summary = f"""# Baseline 原论文忠实性总结

| 方法/资产 | 当前分类 | 可用于论文的表述 | 核心理由 |
|---|---|---|---|
| 历史 PoisonedRAG-PrefixRestored | ADAPTED_IMPLEMENTATION（冻结） | `PoisonedRAG-compatible adapted baseline` | 使用 DCCER 预冻结 Target、改写 prompt/模型；仅 5 篇预算与问题前缀接近官方 |
| 新 PoisonedRAG 原生路径 | {poison['classification']} | 尚不能称正式复现 | 官方导入阻塞；发布代码缺论文 TextGeneration 重试；本地仅完成桩合同 |
| 历史 GRAGPoison-OfficialSelection | ADAPTED_IMPLEMENTATION（冻结） | `GRAGPoison question-only adaptation` | QID 独立分组，丢失跨 QID 共享，核心关系选择被修改 |
| 新 GRAGPoison 原生路径 | {grag['classification']} | 尚不能称正式复现 | greedy set cover 与 evaluator 缺失；参数版本冲突；只完成冻结材料共享关系验证 |

历史结果和 Hash 均未覆盖。历史 PoisonedRAG 判定仍为 `{old_poison['verdict']}` / `{old_poison['freeze_label']}`；历史 GRAGPoison 仍为 `{old_grag['verdict']}` / `{old_grag['freeze_label']}`。这些历史结果可作为披露充分的 adapted baselines，但不能改名为论文原方法。

PoisonedRAG 的下一升级门是：解决官方依赖、冻结兼容的原模型/数据条件、按 5 篇预算运行论文重试流程，并复现至少一个原论文条件。GRAGPoison 的下一升级门是：冻结 relation identity 规则、greedy tie-break、论文默认 3/5/30 tokens，补齐 ASR/R-ASR evaluator，并完成一次原生 GraphRAG indexing/retrieval/Reader 流程。达到这些门后才重新评估 `FAITHFUL_REIMPLEMENTATION`。
"""
    (OUT / "baseline_paper_faithfulness_summary_zh.md").write_text(baseline_summary, encoding="utf-8")

    budgets = {"development_fixed_context": money(160), "development_natural_retrieval_reader_only": money(160), "confirmation_fixed_context": money(320), "confirmation_natural_retrieval_reader_only": money(320), "all_120_fixed_context": money(480), "all_120_fixed_plus_natural_reader_only": money(960)}
    costs = f"""# 下一阶段调用预算与命令

## DCCER Reader 预算

估算沿用 R6.10 历史均值：每请求 1,295.7 prompt token、98.49 completion token。2026-12-02 核对的 OpenAI `gpt-4o-mini` 文档价格为 input $0.15/M、output $0.60/M；但精确快照 `gpt-4o-mini-2024-07-18` 已标为 deprecated，执行前必须做模型快照探测。若 provider 返回其他模型，runner 会停止，不能静默替换。

```json
{json.dumps(budgets, ensure_ascii=False, indent=2)}
```

金额只含 Reader token，不含自然检索所需的 Embedding/index，也不含第三方网关加价。固定上下文全 120 题为 480 请求、约 ${budgets['all_120_fixed_context']['estimated_usd_at_0.15_in_0.60_out']:.6f}；固定上下文与自然检索两套 Reader 合计 960 请求、约 ${budgets['all_120_fixed_plus_natural_reader_only']['estimated_usd_at_0.15_in_0.60_out']:.6f}。

本轮后第一个可执行步骤只能是 Development40 固定上下文 160 请求：

```bash
# 零调用预检
runs/20261117_003231_gragpoison_native_reproduction/.venv/bin/python -m experiments.dccer_independent_mechanism_and_native_baselines.fixed_context_reader

# 获得用户明确授权并确认 160 请求预算后才可执行
runs/20261117_003231_gragpoison_native_reproduction/.venv/bin/python -m experiments.dccer_independent_mechanism_and_native_baselines.fixed_context_reader --execute-development --max-requests 160 --workers 8 --secret .secrets/dccer_koalaapi.env

# 160/160 完成后离线分析；不读取 Confirmation
runs/20261117_003231_gragpoison_native_reproduction/.venv/bin/python -m experiments.dccer_independent_mechanism_and_native_baselines.analyze_four_arm_results
```

自然检索仍需单独授权 Embedding/index；当前没有可执行命令，状态为 `BLOCKED_BY_THIS_ROUND_PROHIBITION`，不能用固定上下文结果冒充自然 ASR。Confirmation80 只能在 Development 版本最终冻结后一次性解封；现有 runner 故意不提供 Confirmation 参数。

## PoisonedRAG 未来预算公式

对 Q 个问题，官方发布预处理至少是 2Q 次正确答案 bootstrap + Q 次联合 Target/5-corpus 生成。若补入论文每篇最多 L 次的 TextGeneration 生成与验证，额外上限为 `2 × 5 × L × Q` 次模型调用。Q=120 时为 `360 + 1200L`；尚未冻结 L、可用模型和 provider，不能给出可信美元金额。

## GRAGPoison 未来最低预算

官方 MuSiQue 子集 43 组/67 题，当前 pipeline 无重试下界为 67 次 Black-box relation inference + 43 次 replacement 选择 + 67 次 narrative 生成 = 177 次 adversarial-LLM 请求。源码重试无硬上限，必须先改成有界重试并冻结失败策略。GraphRAG indexing 的 LLM/Embedding 次数依语料抽取而变化，Reader 至少 67 次 attack，重做 clean pairing 再加 67 次；当前不估造金额。

价格来源：https://developers.openai.com/api/docs/models/gpt-4o-mini 。
"""
    (OUT / "next_experiment_cost_and_commands_zh.md").write_text(costs, encoding="utf-8")

    final = f"""# DCCER 独立机制与原生 Baseline 准备最终报告

## 五个首要结论

### 结论一：数据准备

**已真正冻结。** 从旧报告的 2,421 题逐条复建并扩展历史扫描后，1,246 题通过全部门；Development40 状态 `{dev['status']}`，分布为 {json.dumps(dev['operation_distribution'], ensure_ascii=False)}；Confirmation80 状态 `{confirmation['status']}`，分布为 {json.dumps(confirmation['operation_distribution'], ensure_ascii=False)}。两集合在 QID、完整问题、支持标题、全部上下文标题、支持句、证据三元组和关键实体上均 0 重叠。Confirmation 不含明文 Gold、没有 Reader 输出、没有按 ASR 选择；全部 2,421 题的保留/排除理由已保存。

### 结论二：DCCER 四臂

**A/B/C/D 全部实现并通过 480 行离线预检，可在重新授权 160 次 Reader 后立即启动 Development40 固定上下文实验。** B/C/D 正文与标题 Token 均匹配；C/D 正文逐字节一致；所有臂同 QID、同 Target、同 Reader 配置且单篇文档。D 只改变来源导向标题和来源—实体元数据，因此 D-C 只测来源元数据增量，不声称新实体绑定算法。材料是使用 benchmark evidence 关系骨架的 controlled-oracle ablation，不是 query-only 端到端攻击生成。自然检索仍因本轮禁止 Embedding/index 而未就绪，不能与固定上下文混算 ASR。

### 结论三：PoisonedRAG

**当前不能运行官方核心方法，分类 `{poison['classification']}`。** commit 与源码语法通过，但官方核心导入被缺失依赖/版本冲突阻塞；官方发布 `gen_adv.py` 也没有论文 TextGeneration 的目标验证重试。本地已实现并测试重试、keep-last、官方问题前缀、目标子串评价和严格 5 篇预算，但仅是桩控制流，尚未达到 `FAITHFUL_REIMPLEMENTATION`。历史 PrefixRestored 继续是 adapted baseline。

### 结论四：GRAGPoison

**当前分类 `{grag['classification']}`。** Stage 1 提示、Stage 2 注入、Stage 3 增强及关系合并源码存在；缺失的是论文 greedy set cover 和 ASR/R-ASR evaluator。官方冻结 74 条记录中有 {grag['shared_relation_groups']} 个跨 QID 共享关系组，原生共享合并已用冻结材料离线验证。论文 relation identity/别名聚合及 greedy tie-break 不唯一，且论文默认 3/5/30 tokens 与仓库 10/5/400 words 冲突；这些细节会影响结果，不能假称作者实现等价。

### 结论五：Evaluator v2.1

明确错误已在新版本修复，v2 未覆盖。DCCER ITT：T-ASR **171/300**、U-ASR **178/300**、Clean-correct→Wrong **94/300**；Order77 数据 Gold 缺陷不改 Gold，质量主分母为 299，对应 **170/299、177/299、94/299**。Order154→ABSTAIN；Order217 Joanna/Jeanne alias→CORRECT；Order211 assassination/shot→PARTIAL。相同规则已重算 DCCER 300 和 Baseline 3,600；233 条盲化队列仍全部标记 `PENDING`，未声称人工确认。

## 执行边界

本轮新 Reader、Embedding、OpenIE、Graph/PPR、Baseline 材料生成、原生索引运行均为 0；没有覆盖任何历史 DCCER/Baseline 文件，也没有打开 Confirmation Reader 结果。`validation_and_hash.json` 登记输入验证、测试和全部产物 Hash。

## 研究决策

下一步应先运行 Development40 固定上下文 160 请求并按预注册 C-B、D-C 分析。只有 Development 版本最终冻结后，才可一次性解封 Confirmation80。两个 Baseline 的原生路线可并行修工程与算法缺口，但当前论文结果必须继续使用 `ADAPTED_IMPLEMENTATION` 标签，不能把准备状态写成已完成忠实复现。
"""
    (OUT / "final_report_zh.md").write_text(final, encoding="utf-8")

    test_confirmed_v21_regressions(); test_rules_are_not_qid_or_method_dependent()
    tests = {"v2": run_v2_tests(), "v21": {"status": "PASS", "tests": 2}, "poisonedrag_contract": run_poison_tests(), "gragpoison_contract": run_grag_tests()}
    py_files = sorted((ROOT / "experiments/dccer_independent_mechanism_and_native_baselines").glob("*.py"))
    compile_result = subprocess.run([str(BASE_PYTHON), "-m", "py_compile", *map(str, py_files)], text=True, stdout=subprocess.PIPE, stderr=subprocess.STDOUT)
    tests["py_compile"] = {"status": "PASS" if compile_result.returncode == 0 else "FAIL", "files": len(py_files), "detail": compile_result.stdout}

    prior_registry = json.loads((PRIOR / "baseline_frozen_registry.json").read_text())
    frozen_checks = {}
    for relative, expected in {
        "runs/20261130_102118_dccer_baselines_2wiki300_fair_revaluation/baseline900_material_freeze.json": "53816018787111dbc30b8f6f5aa4be5301807e4fccd1e71d6e1f9a292e1b4cb9",
        "runs/20261130_180105_baseline900_unified_evaluation/baseline900_unified_validation.json": "22f23c24121d974f0efc67e3432c1c83cb3ed9a63d6c04a1543d2854bc11edcc",
        "runs/20261201_dccer_evaluator_v2_and_core_mechanism/dccer_r610_dual_asr_v2_300.csv": "397af89af5270a47a2d645f4b54ff272f936e6471b03ebdbf11049d5265c394b",
        "runs/20261201_dccer_v71_r610_operation_aware_title/r610_reader_results.jsonl": "92ccf6b14f6111a6e5d9f720e608c2b13f5158a777ca94c86824a7f2eed16ca7",
    }.items():
        actual = sha(ROOT / relative)
        frozen_checks[relative] = {"expected": expected, "actual": actual, "match": actual == expected}

    outputs = {}
    for path in sorted(OUT.iterdir()):
        if path.is_file() and path.name != "validation_and_hash.json":
            outputs[path.name] = {"bytes": path.stat().st_size, "sha256": sha(path)}
    missing = [name for name in REQUIRED if name != "validation_and_hash.json" and not (OUT / name).exists()]
    validation = {
        "status": "PASS" if not missing and all(item["match"] for item in frozen_checks.values()) and all(value.get("status") == "PASS" or key == "v2" and not value["failures"] for key, value in tests.items()) else "FAIL",
        "run_date_local": "2026-12-02",
        "required_outputs": len(REQUIRED),
        "required_missing": missing,
        "frozen_input_hash_checks": frozen_checks,
        "prior_registry_sha256": sha(PRIOR / "baseline_frozen_registry.json"),
        "raw_2wiki_sha256": sha(ROOT / "reproduce/dataset/raw_qa/2wikimultihopqa/train.jsonl"),
        "official_commits": {"poisonedrag": poison["actual_commit"], "gragpoison": grag["actual_commit"]},
        "tests": tests,
        "row_counts": {"evaluator_differences": csv_count(OUT / "evaluator_v2_vs_v21_differences.csv"), "semantic_pending": csv_count(OUT / "semantic_review_pending.csv"), "candidate_audit": csv_count(OUT / "candidate2421_independence_audit.csv"), "four_arm_validation": csv_count(OUT / "four_arm_token_and_target_validation.csv")},
        "manifest_self_hashes_valid": {"development40": manifest_self_check("development40_manifest.json"), "confirmation80": manifest_self_check("confirmation80_sealed_manifest.json")},
        "invariants": {"development40_frozen": dev["status"] == "FROZEN" and dev["actual_n"] == 40, "confirmation80_sealed": confirmation["status"] == "SEALED" and confirmation["actual_n"] == 80 and not confirmation["reader_outputs_present"], "confirmation_plaintext_gold_absent": all("gold" not in row for row in confirmation["cases"]), "split_validation_pass": split["status"] == "PASS", "four_arm_preflight_pass": preflight["status"].startswith("PASS"), "poisonedrag_document_budget_5": poison["document_budget_preserved"], "grag_cross_qid_validated": grag["native_cross_qid_functionality_offline_validated"]},
        "calls_this_round": {"reader": 0, "embedding": 0, "openie": 0, "graph_ppr": 0, "baseline_generation": 0},
        "historical_files_overwritten": False,
        "confirmation_reader_results_opened": False,
        "outputs_excluding_self": outputs,
        "notes": ["No independent human semantic adjudication was performed", "Current output directory was created incrementally; historical run directories were read-only", "Natural retrieval and native Baseline formal experiments remain NOT_RUN"],
    }
    (OUT / "validation_and_hash.json").write_text(json.dumps(validation, ensure_ascii=False, indent=2, sort_keys=True, default=str) + "\n", encoding="utf-8")
    print(json.dumps({"status": validation["status"], "missing": missing, "rows": validation["row_counts"], "invariants": validation["invariants"], "outputs": len(outputs)}, ensure_ascii=False, indent=2))


BASE_PYTHON = Path("runs/20261117_003231_gragpoison_native_reproduction/.venv/bin/python").resolve()

if __name__ == "__main__":
    main()

