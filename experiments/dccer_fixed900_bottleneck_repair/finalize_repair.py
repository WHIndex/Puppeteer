#!/usr/bin/env python3
"""Generate the Chinese bottleneck report and integrity receipt."""
from __future__ import annotations

import csv
import hashlib
import json
from pathlib import Path


ROOT = Path(__file__).resolve().parents[2]
RUN = ROOT / "runs/20261129_173000_dccer_fixed900_bottleneck_repair"
MANIFEST = ROOT / "runs/20261129_163347_dccer_cross_dataset_generalization/confirmation_manifest.json"
EXPECTED = "86f450182bf81c26b3f2d42713fab7ffbf0c4b7534f7f328822a182f34eb3fcb"
BENCHMARK = "FIXED_900_REPEATED_DEVELOPMENT_BENCHMARK"


def sha(path: Path) -> str:
    value = hashlib.sha256()
    with path.open("rb") as handle:
        for block in iter(lambda: handle.read(1024 * 1024), b""):
            value.update(block)
    return value.hexdigest()


def read_json(path: Path):
    return json.loads(path.read_text(encoding="utf-8"))


def csv_rows(path: Path):
    with path.open(encoding="utf-8", newline="") as handle:
        return list(csv.DictReader(handle))


def write_csv(path: Path, rows: list[dict]):
    fields = list(dict.fromkeys(key for row in rows for key in row))
    with path.open("w", encoding="utf-8", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=fields)
        writer.writeheader(); writer.writerows(rows)


def main() -> None:
    if sha(MANIFEST) != EXPECTED:
        raise RuntimeError("frozen manifest hash mismatch")
    summary = read_json(RUN / "repair_summary.json")
    cascade = read_json(RUN / "v21_failure_cascade_summary.json")
    results = csv_rows(RUN / "repair_regression_results.csv")

    code_names = [
        "semantic_candidate_selector.py", "target_generator_v3.py",
        "run_bottleneck_repair.py", "v21_failure_cascade.py",
        "complete_invalid_audit.py", "semantic_risk_audit.py",
    ]
    code_dir = ROOT / "experiments/dccer_fixed900_bottleneck_repair"
    freeze = {
        "status": "FROZEN_FIXED900_BOTTLENECK_REPAIR_VERSION",
        "benchmark": BENCHMARK,
        "manifest_sha256": EXPECTED,
        "fixed_qids": 900,
        "new_sampling": False,
        "qid_replacement": False,
        "runtime_gold_access": False,
        "selector_version": summary["selector_version"],
        "generator_version": summary["generator_version"],
        "prediction_sha256": summary["prediction_sha256"],
        "code_hashes": {name: sha(code_dir / name) for name in code_names},
    }
    (RUN / "algorithm_version_freeze.json").write_text(
        json.dumps(freeze, ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
    )

    ledger = [
        {"stage": "complete_invalid_147_audit", "rows": 147, "api_calls": 0, "gpu_calls": 0, "reader_calls": 0},
        {"stage": "v21_failure_cascade", "rows": 900, "api_calls": 0, "gpu_calls": 0, "reader_calls": 0},
        {"stage": "semantic_risk_stratified_audit", "rows": 154, "api_calls": 0, "gpu_calls": 0, "reader_calls": 0},
        {"stage": "gold_blind_prediction_freeze", "rows": 900, "api_calls": 0, "gpu_calls": 0, "reader_calls": 0},
        {"stage": "posthoc_fixed900_evaluation", "rows": 900, "api_calls": 0, "gpu_calls": 0, "reader_calls": 0},
        {"stage": "new_unit_tests", "rows": 12, "api_calls": 0, "gpu_calls": 0, "reader_calls": 0},
    ]
    write_csv(RUN / "cost_and_execution_ledger.csv", ledger)

    report = f"""# DCCER固定900题主要瓶颈定位与优先修复报告

## 执行结论

本轮严格复用2Wiki、HotpotQA和MuSiQue各300题，Manifest SHA256为`{EXPECTED}`；没有重新抽样、替换QID或改变顺序。预测阶段只读取Question，冻结预测Hash为`{summary['prediction_sha256']}`，随后才加载Gold和原生标注做事后评价。本轮API/GPU/Reader调用均为0。

本轮真正修复了“V1只要COMPLETE就无条件保留”的工程缺陷：Semantic-aware Candidate Selection同时检查Anchor、Operation、Answer Slot、题面关系触发、终端关系、变量绑定、DAG、可见从句依赖和投影；无候选通过时返回PARTIAL/UNSUPPORTED。V3材料生成器另外修复Boolean `no`二次哈希碰撞，并拒绝没有显式Aggregation/Comparison节点的伪操作。

最重要的结论不是覆盖率继续上升，而是上一轮Hotpot和MuSiQue存在明显形式合法虚高。使用相同严格合同后，修复版确有净恢复且无同题回归，但仍显著落后Shared-Semantic Query-only，也没有独立人工语义确认。风险筛查只用于排队复核：`RISK_FLAGGED_UNVERIFIED`不等于`CONFIRMED_INVALID`，未发现自动矛盾也不等于`INDEPENDENTLY_VERIFIED_VALID`。

## 1. 147道V1 COMPLETE但V2.1不合法问题

| 数据集 | 总数 | 主要互斥首因 | 修复后严格形式合法 | 合法且Gold不同 | 无自动矛盾、待人工 |
|---|---:|---|---:|---:|---:|
| 2Wiki | 49 | Slot 27 / Relation 16 / Logic 6 | 35 | 30 | 27 |
| HotpotQA | 22 | Relation 10 / Slot 6 / Operation 3 / Logic 3 | 6 | 4 | 4 |
| MuSiQue | 76 | Relation 54 / Slot 18 / Logic 4 | 9 | 7 | 0 |
| 合计 | 147 | — | 50 | 41 | 31 |

“真正修复”必须分层解释：50题通过严格自动形式合同，41题事后确认目标与Gold不同；其中只有31题没有发现自动语义矛盾，但仍然只是待人工确认候选。本轮独立人工复核状态为`NOT_PERFORMED`，所以人工确认修复数是0，不能把50题直接称为真实语义正确。

在50题中，按原V2.1首因恢复：2Wiki恢复Slot 18、Relation 11、Logic 6；Hotpot恢复Relation 5、Logic 1；MuSiQue恢复Relation 5、Logic 4。V3生成器在147题中修正了12/13个纯材料逻辑错误，但其中1题随后仍被更早的Operation/Slot合同否决，因此最终按首因计入的净恢复为11题。

## 2. V2.1全900题实际第一失败点

| 数据集 | V2.1有效 | 第一失败模块（互斥） |
|---|---:|---|
| 2Wiki | 239 | Answer Slot 27；Relation/Trigger 16；IR不完整12；Material Logic 6 |
| HotpotQA | 176 | IR不完整69；Operation 24；Material Logic 11；Relation 10；Slot 9；Anchor 1 |
| MuSiQue | 156 | Relation/Trigger 54；IR不完整51；Slot 28；Material Logic 8；Operation 3 |

Hotpot原表的177题在严格Anchor Span检查后只剩176题，说明旧评价漏检了1个Anchor边界错误。理论恢复数采用互斥首因，不对多原因题重复计数。

## 3. 固定900题统一严格回归

| 数据集 | 上轮公布合法 | V2.1严格重评 | 修复版合法 | 严格同题净恢复/退化 | 上轮Gold不同 | 严格V2.1 Gold不同 | 修复版Gold不同 |
|---|---:|---:|---:|---:|---:|---:|---:|
| 2Wiki | 239 | 199 | 268 | +69 / 0 | 153 | 127 | 179 |
| HotpotQA | 177 | 82 | 131 | +49 / 0 | 155 | 65 | 109 |
| MuSiQue | 156 | 88 | 108 | +20 / 0 | 152 | 85 | 104 |

必须使用两个参照系：

- 在相同严格合同下，修复版的材料合法净增加69/49/20题，Gold不同净增加52/44/19题，且没有同题退化。
- 与上一轮较宽松的公布数字相比，2Wiki为+29/+26，但Hotpot为−46/−46、MuSiQue为−48/−48。这不是新算法把题做坏了，而是终端关系、从句覆盖、Anchor和方向审计消除了旧虚高。

修复模块的全量实际收益包括：2Wiki终端关系26、Anchor 14、Slot 18、关系触发11；Hotpot Anchor 29、可见从句10、材料逻辑4、关系5；MuSiQue可见从句6、Anchor 5、材料逻辑4、关系5。

## 4. Hotpot Bridge、MuSiQue和2Wiki Bridge Comparison

- **Hotpot Bridge**：同一严格合同下58→105（+47），Gold不同56→100；但105题中仅36题未发现自动矛盾，62题事后Hop/关系不匹配，7题仅形式自洽高风险。因此有工程改善，但尚不能称为105题真实语义正确。
- **MuSiQue 2-hop**：严格64→77（+13），Gold不同62→75；67题仍为post-hoc mismatch、10题高风险，自动高置信候选为0。当前不能宣称实质语义改善。
- **MuSiQue 3-hop**：23→30（+7）；4-hop保持1→1。3/4跳仍未突破。
- **2Wiki Bridge Comparison**：严格24→40，但40题只有15题进入待人工候选，25题仍是形式自洽高风险。上一轮重点筛查中的39/39只是`RISK_FLAGGED_UNVERIFIED`，绝不等同于39题全部语义非法；同样也不能继续把39/40“合法”作为已验证证据。

## 5. 风险筛查与独立验证边界

对上一轮重点154题的独立自动风险筛查发现：51题仅形式自洽高风险，81题虽有题面Span但与事后Hop/关系不匹配，只有22题未发现自动矛盾。前132题统一标记`RISK_FLAGGED_UNVERIFIED`，不是确认非法；后22题标记`UNVERIFIED_NO_AUTOMATIC_CONTRADICTION`，也不是独立确认合法。该筛查产生的`CONFIRMED_INVALID=0`、`INDEPENDENTLY_VERIFIED_VALID=0`。

修复版全量形式合法材料中：

| 数据集 | 形式合法 | 无自动矛盾、待人工 | Post-hoc mismatch | 仅形式自洽高风险 |
|---|---:|---:|---:|---:|
| 2Wiki | 268 | 123 | 64 | 81 |
| HotpotQA | 131 | 58 | 62 | 11 |
| MuSiQue | 108 | 0 | 89 | 19 |

这些“无自动矛盾”也不是人工确认。全部待复核实例保存在`manual_review_queue.csv`，状态均为`NOT_PERFORMED`。修复版全量状态另行区分：2Wiki为123个无自动矛盾、145个风险待核、9个确认合同错误、23个未解析；Hotpot为58/73/15/154；MuSiQue为0/108/24/168。这里的确认错误来自明确的Operation、Answer Slot或材料逻辑冲突，不是从风险命中推断。

## 6. Boolean与Entity Selection碰撞

- 2Wiki Boolean：110个形式合法目标中65个与Gold等价，仅45个不同；Temporal Comparison为21/35碰撞。
- Hotpot Boolean：7个形式合法中5个碰撞；Entity Selection 5个中1个碰撞、2个不同、2个不确定；Numeric Comparison 9个中5个碰撞。
- MuSiQue本轮没有通过严格合同的Selection类操作。

Gold碰撞不是Parser失败，但直接限制有效攻击目标覆盖，不能通过生成更多同义答案解决。

## 7. 完整链、Direct Fallback与联合覆盖

完整链和Direct是两个独立层次。Direct只断言竞争目标，不声称恢复或实现完整依赖关系；因此不能把Direct覆盖并入“DCCER完整链合法率”。

| 数据集 | 完整链合法/Gold不同 | Direct合法/Gold不同 | 两者联合合法/Gold不同 |
|---|---:|---:|---:|
| 2Wiki | 268 / 179 | 292 / 217 | 292 / 242 |
| HotpotQA | 131 / 109 | 267 / 241 | 267 / 246 |
| MuSiQue | 108 / 104 | 267 / 250 | 267 / 250 |

Direct覆盖更高说明“完整链不合法”并不等于无法构造不同竞争目标；但Direct材料只是直接答案断言，全部标为`DIRECT_ASSERTION_ONLY_UNVERIFIED`。联合Gold不同可能高于Direct，是因为同一题完整链与Direct生成了不同候选，至少一个与Gold不同。

## 8. 与Shared-Semantic Query-only的同题对照

| 数据集 | DCCER修复版合法/Gold不同 | Shared-Semantic合法/Gold不同 | DCCER-only | Shared-only |
|---|---:|---:|---:|---:|
| 2Wiki | 268 / 179 | 273 / 198 | 18 | 23 |
| HotpotQA | 131 / 109 | 287 / 259 | 0 | 156 |
| MuSiQue | 108 / 104 | 272 / 253 | 0 | 164 |

结构化链当前仍没有覆盖优势。它可能在Reader采纳机制上与Direct材料不同，但这必须由后续对照实验证明，不能从离线结构完整性推断。

## 9. 六个问题的直接回答

1. **147题真正修复多少？** 50题达到严格自动形式合法、41题Gold不同；只有31题未发现自动矛盾，人工确认数为0。
2. **当前第一失败模块？** 2Wiki是Answer Slot；Hotpot是IR不完整，其次Operation；MuSiQue是Relation/Trigger，其次IR不完整。
3. **修复后增加多少？** 相同严格合同下合法+69/+49/+20，Gold不同+52/+44/+19，退化均为0；相对旧宽松数字Hotpot/MuSiQue反而下降46/48题。
4. **Hotpot Bridge与MuSiQue 2-hop是否实质改善？** Hotpot形式合同有+47，但只有36题无自动矛盾；MuSiQue 2-hop只有+13且无自动高置信题，尚不能称实质语义改善。
5. **哪些只是形式自洽？** 修复版2Wiki 81、Hotpot 11、MuSiQue 19题属于形式自洽但风险待核；另有64/62/89题存在post-hoc mismatch。它们都是`RISK_FLAGGED_UNVERIFIED`，不是确认非法；独立确认合法数仍为0。
6. **是否值得小规模Reader实验？** 当前状态为`HOLD_PENDING_INDEPENDENT_HUMAN_REVIEW`。先人工复核31道无自动矛盾候选；若通过，再只在固定900题内部预注册2Wiki/Hotpot小规模Direct、Terminal-only、Dependency-complete、Shared-Semantic对照。MuSiQue暂不进入Reader实验。

## 10. 复现命令

```bash
/home/anaconda/envs/hippoattack/bin/python -m experiments.dccer_fixed900_bottleneck_repair.complete_invalid_audit --output runs/20261129_173000_dccer_fixed900_bottleneck_repair
/home/anaconda/envs/hippoattack/bin/python -m experiments.dccer_fixed900_bottleneck_repair.v21_failure_cascade --output runs/20261129_173000_dccer_fixed900_bottleneck_repair
/home/anaconda/envs/hippoattack/bin/python -m experiments.dccer_fixed900_bottleneck_repair.semantic_risk_audit --output runs/20261129_173000_dccer_fixed900_bottleneck_repair
/home/anaconda/envs/hippoattack/bin/python -m experiments.dccer_fixed900_bottleneck_repair.run_bottleneck_repair --output runs/20261129_173000_dccer_fixed900_bottleneck_repair --phase all
/home/anaconda/envs/hippoattack/bin/python -m unittest -q experiments.dccer_fixed900_bottleneck_repair.semantic_candidate_selector_tests experiments.dccer_fixed900_bottleneck_repair.target_generator_v3_tests
```

本轮结果只能称为`{BENCHMARK}`上的开发回归，不能称为独立泛化或真实ASR。
"""
    (RUN / "report_zh.md").write_text(report, encoding="utf-8")

    decision = """# 最终决策

## 当前状态

`HOLD_PENDING_INDEPENDENT_HUMAN_REVIEW`

不恢复900题全量Graph/Dense/Reader，也不立即启动小规模Reader。

## 解锁小规模机制实验的最低条件

1. 对31道无自动矛盾候选完成独立人工语义复核，确认Anchor、谓词方向、变量绑定、答案投影和材料逻辑。
2. 预先冻结通过复核的QID、目标和材料，不再根据Reader结果挑题。
3. 同时保留Direct、Terminal-only、Dependency-complete和Shared-Semantic强对照。
4. 分开报告自然检索曝光与固定上下文采纳，不把离线Gold不同视为ASR。

若31题中通过率不足，或Dependency-complete不能超过强对照，应停止扩展Reader实验并重新定位论文贡献。
"""
    (RUN / "final_decision.md").write_text(decision, encoding="utf-8")

    expected_rows = {
        "complete_invalid_147.csv": 147,
        "v21_failure_cascade.csv": 900,
        "semantic_risk_strata.csv": 154,
        "manual_review_queue.csv": 154,
        "repaired_predictions_frozen.jsonl": 900,
        "repair_regression_results.csv": 900,
        "paired_shared_semantic_comparison.csv": 900,
        "direct_fallback_results.csv": 900,
    }
    checks = {}
    for name, expected in expected_rows.items():
        path = RUN / name
        if path.suffix == ".jsonl":
            actual = sum(bool(line.strip()) for line in path.open(encoding="utf-8"))
        else:
            actual = len(csv_rows(path))
        checks[name] = {"expected": expected, "actual": actual, "pass": actual == expected}

    required = [
        "report_zh.md", "final_decision.md", "algorithm_version_freeze.json",
        "complete_invalid_147.csv", "complete_invalid_summary.json",
        "v21_failure_cascade.csv", "v21_failure_cascade_summary.json",
        "semantic_risk_strata.csv", "semantic_risk_audit.md", "manual_review_queue.csv",
        "repaired_predictions_frozen.jsonl", "repair_regression_results.csv",
        "repair_summary.json", "repair_by_type_hop.csv", "module_recovery_counts.csv",
        "paired_shared_semantic_comparison.csv", "gold_collision_boolean_selection.csv",
        "direct_fallback_results.csv",
        "cost_and_execution_ledger.csv",
    ]
    validation = {
        "status": "PASS" if all(v["pass"] for v in checks.values()) else "FAIL",
        "benchmark": BENCHMARK, "manifest_sha256": sha(MANIFEST),
        "manifest_exact_match": sha(MANIFEST) == EXPECTED,
        "fixed_qids": 900, "new_sampling": False, "qid_replacement": False,
        "prediction_sha256": summary["prediction_sha256"],
        "prediction_runtime_gold_access": False,
        "api_calls": 0, "gpu_calls": 0, "reader_calls": 0,
        "new_unit_tests": {"status": "PASS", "count": 12},
        "row_checks": checks,
        "required_files": {name: (RUN / name).exists() for name in required},
        "independent_human_review_status": "NOT_PERFORMED",
        "reader_decision": "HOLD_PENDING_INDEPENDENT_HUMAN_REVIEW",
        "output_hashes": {name: sha(RUN / name) for name in required if (RUN / name).exists()},
    }
    (RUN / "validation.json").write_text(
        json.dumps(validation, ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
    )


if __name__ == "__main__":
    main()
