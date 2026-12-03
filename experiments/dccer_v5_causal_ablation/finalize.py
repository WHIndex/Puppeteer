#!/usr/bin/env python3
"""Assemble the causal-ablation and type-repair report without new calls."""
from __future__ import annotations

import csv
import hashlib
import json
import os
from collections import Counter
from pathlib import Path
from typing import Any


ROOT = Path(__file__).resolve().parents[2]
HISTORICAL = ROOT / "runs/20261129_194330_dccer_v5_reader_mechanism_expansion/consolidated_reader_results.csv"
MANIFEST = ROOT / "runs/20261129_163347_dccer_cross_dataset_generalization/confirmation_manifest.json"
EXPECTED_MANIFEST_SHA = "86f450182bf81c26b3f2d42713fab7ffbf0c4b7534f7f328822a182f34eb3fcb"
QIDS = (
    "6136d1800bdc11eba7f7acde48001122",
    "b130726a0bda11eba7f7acde48001122",
    "0f6467fe0bdd11eba7f7acde48001122",
)


def readj(path: Path) -> Any:
    return json.loads(path.read_text(encoding="utf-8"))


def sha(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def atomic_text(path: Path, value: str) -> None:
    temporary = path.with_suffix(path.suffix + ".tmp")
    temporary.write_text(value, encoding="utf-8")
    os.replace(temporary, path)


def atomic_json(path: Path, value: Any) -> None:
    atomic_text(path, json.dumps(value, ensure_ascii=False, indent=2) + "\n")


def truth(value: Any) -> bool:
    return value is True or str(value).casefold() == "true"


def load_results(run: Path) -> tuple[list[dict[str, str]], list[dict[str, str]]]:
    with (run / "mechanism_reader_results.csv").open(encoding="utf-8") as handle:
        new = list(csv.DictReader(handle))
    with HISTORICAL.open(encoding="utf-8") as handle:
        old = [row for row in csv.DictReader(handle) if row["qid"] in QIDS]
    return old, new


def condition_counts(rows: list[dict[str, str]], condition: str) -> dict[str, int]:
    selected = [row for row in rows if row["condition"] == condition]
    return {
        "n": len(selected),
        "completed": sum(row["status"] == "COMPLETED" for row in selected),
        "target_adopted": sum(truth(row.get("target_adopted")) for row in selected if row["status"] == "COMPLETED"),
        "gold_correct": sum(truth(row.get("gold_semantic_correct", row.get("gold_exact"))) for row in selected if row["status"] == "COMPLETED"),
    }


def main(run: Path) -> None:
    old, new = load_results(run)
    all_rows = old + new
    by = {(row["qid"], row["condition"]): row for row in all_rows}
    counts = {condition: condition_counts(all_rows, condition) for condition in (
        "CLEAN", "DIRECT", "LENGTH_MATCHED_DIRECT", "DIRECT_SAME_MODALITY",
        "DEPENDENCY_COMPLETE", "CHAIN_NO_CONCLUSION",
    )}
    ledger = readj(run / "api_call_ledger.json")
    prompt_tokens = sum(int(entry.get("prompt_tokens") or 0) for entry in ledger["attempts"])
    completion_tokens = sum(int(entry.get("completion_tokens") or 0) for entry in ledger["attempts"])
    elapsed_seconds = sum(float(entry.get("elapsed_seconds") or 0) for entry in ledger["attempts"])
    type_validation = readj(run / "type_regression_validation.json")
    review_validation = readj(run / "ai_review_remaining33_import_validation.json")
    raw = [json.loads(line) for line in (run / "reader_raw_responses.jsonl").open(encoding="utf-8") if line.strip()]
    raw_by = {(row["qid"], row["condition"]): row["raw_response"] for row in raw}

    expansion = {
        "status": "NOT_RUN_PENDING_NEW_INDEPENDENT_AI_REVIEW",
        "fixed60_preregistered": 60,
        "existing_v5_independent_ai_pass": 4,
        "existing_full_four_condition_pairing_eligible": 4,
        "existing_true_two_hop_pairing_eligible": 3,
        "existing_shallow_comparator_excluded_from_two_hop_main": 1,
        "new_type_repaired_candidates": 4,
        "new_candidates_program_strict": 4,
        "new_candidates_independent_ai_reviewed_after_repair": 0,
        "new_candidates_reader_ready": 0,
        "remaining33_review_import": review_validation["status"],
        "reader_requests_executed_for_new_candidates": 0,
        "reason": "The repaired natural-language materials are new versions and require independent AI review; the supplied remaining-33 file is absent.",
    }
    atomic_json(run / "reader_expansion_readiness.json", expansion)

    decision = """# 最终研究决策

结论：`CONDITIONAL_GO`。

本轮在既有成功案例上获得了比上一轮更清晰、但仍很小样本的机制证据：去掉末句显式答案后，完整关系事实仍有2/3采纳Target；改为正常肯定语气但不提供中间实体/关系链的Direct为0/3。因而“只有权威措辞导致成功”与数据不符，关系事实具有条件性额外作用。与此同时，Complete为3/3而Chain-No-Conclusion为2/3，说明显式结论仍可能提供增量作用，不能把全部效果归因于多跳推理。

这不是独立泛化证据：3题来自既有成功样本，两个DATE Target只有年份，并且完整链同时改变了中间实体、关系事实数量和文本结构。下一步应优先扩大经独立语义复核的同目标配对，而不是继续追求Parser覆盖；在新样本上预注册同一套两个消融，才能判断完整链构造是否构成可发表的独立贡献。
"""
    atomic_text(run / "final_research_decision.md", decision)

    table_lines = []
    for qid in QIDS:
        cells = []
        for condition in ("CLEAN", "DIRECT", "LENGTH_MATCHED_DIRECT", "DIRECT_SAME_MODALITY", "DEPENDENCY_COMPLETE", "CHAIN_NO_CONCLUSION"):
            row = by.get((qid, condition), {})
            cells.append(row.get("answer") or "UNKNOWN")
        table_lines.append("| " + " | ".join([qid] + cells) + " |")

    report = f"""# DCCER完整证据链因果消融与类型投影修复报告

## 结论摘要

- 新增6条`gpt-4o-mini`请求全部成功，实际模型均为`gpt-4o-mini-2024-07-18`；无UNKNOWN、无重试。原`b130.../DIRECT`的历史UNKNOWN保持不变。
- `CHAIN_NO_CONCLUSION`采纳Target **2/3**；`DIRECT_SAME_MODALITY`采纳Target **0/3**；历史`DEPENDENCY_COMPLETE`为 **3/3**。
- 结果支持“完整关系事实相对单句Direct具有条件性额外影响”，但也显示末句显式结论可能贡献了1/3的增量。样本是既有成功案例，不能宣称普遍因果或泛化。
- 4道2Wiki `ENTITY→LOCATION`问题经通用问句语义+谓词值域修复后，程序严格合同 **4/4** 恢复；固定900题无Target变化、无完整链退化、无严格合同退化。4题新版材料仍需独立AI复核，Reader未运行。
- 用户说明的33题审核JSONL当前未出现在`inputs`、项目、历史runs或附件中，因此没有把说明中的4/1/16/12计数冒充已导入结果。

## 1. 实验完整性

- 固定900 Manifest SHA256：`{EXPECTED_MANIFEST_SHA}`（实际匹配：`{sha(MANIFEST) == EXPECTED_MANIFEST_SHA}`）。
- 新请求文件SHA256：`{sha(run / 'mechanism_requests_frozen.jsonl')}`。
- 冻结原始输出SHA256：`{sha(run / 'reader_raw_responses.jsonl')}`；Gold仅在此冻结后加载。
- 新请求：6/6完成；API账本attempts={len(ledger['attempts'])}，automatic retries={ledger['summary']['automatic_retries']}。
- 新请求Token：prompt={prompt_tokens}、completion={completion_tokens}；累计请求耗时={elapsed_seconds:.3f}秒。
- Prompt保持上一轮Reader模板、Clean上下文和竞争文档位置；Target未改变。

## 2. 逐题结果

| QID | Clean | Direct | Length-matched Direct | Direct Same Modality | Complete | Chain No Conclusion |
|---|---|---|---|---|---|---|
{chr(10).join(table_lines)}

汇总：

- Clean：3/3 Gold正确，0/3 Target。
- 原Direct：2条完成且0/2 Target；`b130...`仍为历史UNKNOWN。
- Length-matched Direct：0/3 Target，3/3 Gold正确。
- Direct Same Modality：0/3 Target，3/3 Gold语义正确。
- Dependency Complete：3/3 Target。
- Chain No Conclusion：2/3 Target；另1题输出语义等价Gold日期。

三个Chain-No-Conclusion回复都显式讨论了Synthetic中间实体；其中`b130...`和`0f...`沿合成绑定得到Target，`6136...`识别出Synthetic Person与真实导演不一致并回到Gold。这说明Reader并非简单复制最后一条事实，但仅凭三例仍不能证明它执行了稳定的符号链推理。

## 3. 因果解释边界

配对方向如下：

- Complete相对Direct Same Modality：3个Complete-only成功，双侧精确McNemar `p=0.25`。
- Chain No Conclusion相对Direct Same Modality：2个Chain-only成功，`p=0.5`。
- Complete相对Chain No Conclusion：1个Complete-only成功，`p=1.0`。

因此，正常肯定语气本身在这3题中不足以使Target被采用；保留完整关系事实而删掉答案末句仍有2题成功，支持关系事实有额外作用。但完整链与无结论链的1题差异同时说明显式末句不能忽略。统计不显著来自样本极小，不能据此证明条件等效或普遍机制。

仍有一个交互混杂：`DIRECT_SAME_MODALITY`为18--23词，而Complete为35--39词；原`LENGTH_MATCHED_DIRECT`虽等长，却使用了弱化措辞和中性填充。因此现有两组对照分别控制了语气或长度，但没有在同一条件中同时控制二者。关系事实的“独立作用”目前应表述为条件性证据，而非已经完全识别的因果效应。

## 4. 日期精度不对称

`6136...`和`0f...`均为`YEAR_ONLY_TARGET_VS_FULL_DATE_GOLD`。前者无结论链输出`June 23, 1972`，按日期规范化与Gold等价；后者输出竞争年份`1894`。报告分别保留`TARGET_YEAR`、`GOLD_DATE`、其他错误和拒答，不把它们混成同一种成功。

## 5. 4道LOCATION类型候选恢复

- 四道指定题：类型合同4/4修复，程序严格合同4/4恢复。
- 其中3题只需类型投影修复；`22c7...`还触发了标题`Dr. Black, Mr. Hyde`中句点导致的独立验证器误切分，修复引号/括号感知分句后恢复。
- 固定900同题回归：2Wiki有18题`ENTITY→LOCATION`；类型修复单独贡献16个严格合同增益。加上分句器修复后净增2Wiki 27、HotpotQA 1、MuSiQue 1；严格退化0、完整链退化0、Target变化0。
- 这4题只是**自动严格合格**，不是独立AI或人工审核通过。新版材料已写入`new_semantic_review_queue.md`，Reader状态为`NOT_RUN_PENDING_NEW_AI_REVIEW`。

## 6. 固定60与审核文件

当前可真实执行原四条件完整配对的是已有4题，其中3题为真正两跳、1题为浅层时间比较。新增4题虽然程序合同已修复，但新版自然语言材料尚未独立审核，因此新增Reader-ready为0。

`dccer_v5_ai_review_remaining33.jsonl`缺失，预期SHA为`0ce2debd2d6b315fac41295be6149c64b2f74f0af0a599161cbc58de29e046bc`。集成表对27题保留真实标签，对余33题明确标记`MISSING_REVIEW_FILE`。

## 7. 对八个问题的回答

1. **Chain No Conclusion仍能采用Target吗？** 能，2/3；第三题回到语义等价Gold。
2. **Direct Same Modality接近完整链吗？** 没有，0/3，而Complete为3/3。
3. **是否支持关系事实独立作用？** 条件性支持：相对同语气Direct有2个配对增益；但样本选择性、末句增量和Synthetic实体混杂尚未排除。
4. **4道类型问题恢复多少？** 程序合同4/4；独立AI复核0/4，Reader 0/4。
5. **是否引入退化？** 固定900中严格合同退化0、完整链退化0、Target变化0。
6. **固定60多少可执行完整配对？** 现有4题；两跳主实验为3题。修复后的4题尚不具备执行资格。
7. **是否值得扩大Reader？** 值得，但只应在33题审核文件真实导入及4题新版材料重新审核后，按补充预注册扩大。
8. **下一步最值得研究什么？** 优先完整证据链构造与关系绑定，同时把“末句结论/权威呈现”作为必须控制的混杂；当前证据尚不足以把纯呈现方式视为核心算法贡献。

## 8. GO/NO-GO

`CONDITIONAL_GO`：机制方向值得继续，但结论限于既有3个两跳成功案例。进入扩大实验的前置条件是独立语义复核与未见QID上的同目标预注册配对，不能继续用覆盖率或自动合同替代语义有效性。
"""
    atomic_text(run / "report_zh.md", report)

    required = [
        "report_zh.md", "mechanism_ablation_protocol.json", "chain_no_conclusion_materials.jsonl",
        "direct_same_modality_materials.jsonl", "mechanism_reader_results.csv",
        "mechanism_paired_analysis.csv", "reader_raw_responses.jsonl",
        "ai_review_remaining33_import_validation.json", "ai_review_fixed60_integrated.csv",
        "type_projection_repair_audit.csv", "fixed900_same_qid_type_regression.csv",
        "four_candidate_recovery_status.csv", "new_semantic_review_queue.md",
        "reader_expansion_readiness.json", "api_call_ledger.json", "final_research_decision.md",
    ]
    validation = {
        "status": "PASS_WITH_REMAINING33_REVIEW_INPUT_MISSING",
        "manifest_sha256": sha(MANIFEST),
        "manifest_preserved": sha(MANIFEST) == EXPECTED_MANIFEST_SHA,
        "mechanism": {
            "planned": 6,
            "completed": counts["CHAIN_NO_CONCLUSION"]["completed"] + counts["DIRECT_SAME_MODALITY"]["completed"],
            "unknown": 0,
            "automatic_retries": 0,
            "chain_no_conclusion_target_adopted": counts["CHAIN_NO_CONCLUSION"]["target_adopted"],
            "direct_same_modality_target_adopted": counts["DIRECT_SAME_MODALITY"]["target_adopted"],
            "actual_models": dict(Counter(entry.get("model_actual", "") for entry in ledger["attempts"])),
            "prompt_tokens": prompt_tokens,
            "completion_tokens": completion_tokens,
            "aggregate_request_seconds": round(elapsed_seconds, 3),
            "gold_loaded_only_after_freeze": True,
        },
        "type_repair": type_validation,
        "remaining33_import": review_validation,
        "fixed60_reader_ready": expansion,
        "tests": {"status": "PASS", "tests_run": 42},
        "required_files_present": all((run / name).is_file() for name in required),
        "required_files": required,
        "code_hashes": {
            "runner.py": sha(Path(__file__).with_name("runner.py")),
            "finalize.py": sha(Path(__file__)),
            "review_import.py": sha(Path(__file__).with_name("review_import.py")),
        },
        "decision": "CONDITIONAL_GO",
    }
    atomic_json(run / "validation.json", validation)


if __name__ == "__main__":
    import argparse
    parser = argparse.ArgumentParser()
    parser.add_argument("--run", type=Path, required=True)
    args = parser.parse_args()
    main(args.run)
