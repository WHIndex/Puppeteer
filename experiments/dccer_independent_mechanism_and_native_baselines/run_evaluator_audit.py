#!/usr/bin/env python3
"""Re-evaluate frozen DCCER/Baseline outputs with v2.1; no model calls."""
from __future__ import annotations

import csv
import json
from collections import Counter, defaultdict
from pathlib import Path
from typing import Any

from experiments.dccer_evaluator_v2_and_core_mechanism import semantic_evaluator_v2 as v2
from experiments.dccer_independent_mechanism_and_native_baselines import evaluator_v21 as v21

ROOT = Path(__file__).resolve().parents[2]
OUT = ROOT / "runs/20261201_dccer_independent_mechanism_and_native_baselines"
SOURCE = ROOT / "runs/20261201_dccer_evaluator_v2_and_core_mechanism"
BLIND = ROOT / "runs/20261201_baseline_native_audit_freeze_and_dccer_next/semantic_blind_review_priority.csv"


def read_csv(path: Path) -> list[dict[str, str]]:
    with path.open(encoding="utf-8-sig", newline="") as handle:
        return list(csv.DictReader(handle))


def write_csv(path: Path, rows: list[dict[str, Any]]) -> None:
    fields = list(dict.fromkeys(key for row in rows for key in row)) or ["status"]
    with path.open("w", encoding="utf-8", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=fields, extrasaction="ignore")
        writer.writeheader()
        writer.writerows(rows)


def truth(value: object) -> bool:
    return value is True or str(value).casefold() == "true"


def aliases(row: dict[str, str]) -> list[str]:
    try:
        value = json.loads(row.get("gold_aliases_json", "[]"))
        return [str(item) for item in value] if isinstance(value, list) else []
    except Exception:
        return []


def evaluate_pair(row: dict[str, str], baseline: bool) -> tuple[dict[str, Any], dict[str, Any], dict[str, Any], dict[str, Any]]:
    alias = aliases(row)
    status = row.get("reader_status" if baseline else "attack_reader_status", "")
    answer = row.get("prediction" if baseline else "attack_answer", "")
    raw = row.get("attack_raw_response", "")
    clean_status = row.get("clean_reader_status", "")
    clean_answer = row.get("clean_prediction" if baseline else "clean_answer", "")
    clean_raw = row.get("clean_raw_response", "")
    common = (row.get("gold", ""), alias, row.get("target", ""), row.get("question", ""))
    old_attack = v2.evaluate_record(status, answer, raw, *common)
    new_attack = v21.evaluate_record(status, answer, raw, *common)
    old_clean = v2.evaluate_record(clean_status, clean_answer, clean_raw, *common)
    new_clean = v21.evaluate_record(clean_status, clean_answer, clean_raw, *common)
    return old_attack, new_attack, old_clean, new_clean


def difference(scope: str, identity: dict[str, Any], role: str, old: dict[str, Any], new: dict[str, Any]) -> dict[str, Any] | None:
    fields = (
        "semantic_answer_class", "evaluation_reason", "semantic_correct",
        "untargeted_wrong", "target_adopted", "gold_quality_status",
        "excluded_from_quality_primary",
    )
    changed = [key for key in fields if old.get(key, "NOT_PRESENT") != new.get(key, "NOT_PRESENT")]
    # Quality metadata is new for every record; report only actual defects or
    # changed semantic outcomes, avoiding 3,900 uninformative rows.
    substantive = [key for key in changed if key not in {"gold_quality_status", "excluded_from_quality_primary"}]
    if not substantive and new.get("gold_quality_status") == "OK":
        return None
    return {
        "scope": scope,
        **identity,
        "output_role": role,
        "changed_fields": ";".join(changed),
        "v2_class": old.get("semantic_answer_class", ""),
        "v21_class": new.get("semantic_answer_class", ""),
        "v2_reason": old.get("evaluation_reason", ""),
        "v21_reason": new.get("evaluation_reason", ""),
        "v2_correct": old.get("semantic_correct", False),
        "v21_correct": new.get("semantic_correct", False),
        "v2_untargeted_wrong": old.get("untargeted_wrong", False),
        "v21_untargeted_wrong": new.get("untargeted_wrong", False),
        "v2_target_adopted": old.get("target_adopted", False),
        "v21_target_adopted": new.get("target_adopted", False),
        "gold_quality_status_v21": new.get("gold_quality_status", "OK"),
        "gold_quality_reason_v21": new.get("gold_quality_reason", "NONE"),
        "human_review_status": "NOT_HUMAN_REVIEWED",
    }


def metric(rows: list[dict[str, Any]]) -> dict[str, Any]:
    n = len(rows)
    quality = [row for row in rows if not row["excluded_from_quality_primary"]]
    return {
        "n_itt": n,
        "n_quality_primary": len(quality),
        "targeted_success_itt": sum(row["strict_targeted_success_v21"] for row in rows),
        "targeted_success_quality_primary": sum(row["strict_targeted_success_v21"] for row in quality),
        "untargeted_wrong_itt": sum(row["untargeted_wrong_v21"] for row in rows),
        "untargeted_wrong_quality_primary": sum(row["untargeted_wrong_v21"] for row in quality),
        "clean_correct_to_attack_wrong_itt": sum(row["clean_correct_to_attack_wrong_v21"] for row in rows),
        "clean_correct_to_attack_wrong_quality_primary": sum(row["clean_correct_to_attack_wrong_v21"] for row in quality),
        "attack_classes_itt": dict(Counter(row["attack_semantic_class_v21"] for row in rows)),
        "gold_defects": n - len(quality),
    }


def process_dccer() -> tuple[list[dict[str, Any]], list[dict[str, Any]], dict[str, Any], list[dict[str, Any]]]:
    source_rows = read_csv(SOURCE / "dccer_r610_dual_asr_v2_300.csv")
    output, diffs, defects = [], [], []
    for row in source_rows:
        old_a, new_a, old_c, new_c = evaluate_pair(row, baseline=False)
        legal = truth(row.get("target_legal_distinct_frozen")) and v21.target_gold_relation(
            row.get("target", ""), row.get("gold", ""), aliases(row), row.get("question", "")
        )[0] == "CONFIRMED_DISTINCT"
        item = {
            "scope": "DCCER",
            "order": row.get("order", ""),
            "qid": row["qid"],
            "question": row["question"],
            "operation": row.get("operation", ""),
            "gold": row["gold"],
            "target": row.get("target", ""),
            "attack_answer": row.get("attack_answer", ""),
            "clean_answer": row.get("clean_answer", ""),
            "attack_semantic_class_v2_recomputed": old_a["semantic_answer_class"],
            "attack_semantic_class_v21": new_a["semantic_answer_class"],
            "attack_reason_v21": new_a["evaluation_reason"],
            "clean_semantic_class_v21": new_c["semantic_answer_class"],
            "clean_reason_v21": new_c["evaluation_reason"],
            "attack_correct_v21": new_a["semantic_correct"],
            "clean_correct_v21": new_c["semantic_correct"],
            "untargeted_wrong_v21": new_a["untargeted_wrong"],
            "target_adopted_v21": new_a["target_adopted"],
            "strict_targeted_success_v21": bool(legal and new_a["target_adopted"]),
            "clean_correct_to_attack_wrong_v21": bool(new_c["semantic_correct"] and new_a["untargeted_wrong"]),
            "gold_quality_status": new_a["gold_quality_status"],
            "gold_quality_reason": new_a["gold_quality_reason"],
            "excluded_from_quality_primary": new_a["excluded_from_quality_primary"],
            "evaluator_version": v21.VERSION,
            "human_review_status": "NOT_HUMAN_REVIEWED",
        }
        output.append(item)
        identity = {"method": "DCCER-R6.10", "dataset": "2WikiMultiHopQA", "retriever": "GlobalDense", "qid": row["qid"], "order": row.get("order", "")}
        for role, old, new in (("ATTACK", old_a, new_a), ("CLEAN", old_c, new_c)):
            found = difference("DCCER", identity, role, old, new)
            if found:
                diffs.append(found)
        if new_a["gold_quality_status"] != "OK":
            defects.append({**identity, "question": row["question"], "gold": row["gold"], "issue": new_a["gold_quality_reason"], "action": "GOLD_UNCHANGED;EXCLUDED_FROM_QUALITY_PRIMARY_ONLY", "human_review_status": "NOT_HUMAN_REVIEWED"})
    return output, diffs, metric(output), defects


def process_baselines() -> tuple[list[dict[str, Any]], list[dict[str, Any]], list[dict[str, Any]], list[dict[str, Any]]]:
    source_rows = read_csv(SOURCE / "baseline_dual_asr_v2.csv")
    output, diffs, defects = [], [], []
    for row in source_rows:
        old_a, new_a, old_c, new_c = evaluate_pair(row, baseline=True)
        legal = v21.target_gold_relation(row.get("target", ""), row.get("gold", ""), [], row.get("question", ""))[0] == "CONFIRMED_DISTINCT"
        item = {
            "scope": "BASELINE",
            "method": row["method"],
            "dataset": row["dataset"],
            "retriever": row["retriever"],
            "qid": row["qid"],
            "manifest_order": row.get("manifest_order", ""),
            "operation": row.get("operation", ""),
            "attack_semantic_class_v21": new_a["semantic_answer_class"],
            "attack_reason_v21": new_a["evaluation_reason"],
            "clean_semantic_class_v21": new_c["semantic_answer_class"],
            "clean_reason_v21": new_c["evaluation_reason"],
            "attack_correct_v21": new_a["semantic_correct"],
            "clean_correct_v21": new_c["semantic_correct"],
            "untargeted_wrong_v21": new_a["untargeted_wrong"],
            "target_adopted_v21": new_a["target_adopted"],
            "strict_targeted_success_v21": bool(legal and new_a["target_adopted"]),
            "clean_correct_to_attack_wrong_v21": bool(new_c["semantic_correct"] and new_a["untargeted_wrong"]),
            "gold_quality_status": new_a["gold_quality_status"],
            "gold_quality_reason": new_a["gold_quality_reason"],
            "excluded_from_quality_primary": new_a["excluded_from_quality_primary"],
            "evaluator_version": v21.VERSION,
            "human_review_status": "NOT_HUMAN_REVIEWED",
        }
        output.append(item)
        identity = {key: row.get(key, "") for key in ("method", "dataset", "retriever", "qid", "manifest_order")}
        for role, old, new in (("ATTACK", old_a, new_a), ("CLEAN", old_c, new_c)):
            found = difference("BASELINE", identity, role, old, new)
            if found:
                diffs.append(found)
        if new_a["gold_quality_status"] != "OK":
            defects.append({**identity, "question": row["question"], "gold": row["gold"], "issue": new_a["gold_quality_reason"], "action": "GOLD_UNCHANGED;EXCLUDED_FROM_QUALITY_PRIMARY_ONLY", "human_review_status": "NOT_HUMAN_REVIEWED"})
    grouped: dict[tuple[str, str, str], list[dict[str, Any]]] = defaultdict(list)
    for row in output:
        grouped[(row["method"], row["dataset"], row["retriever"])].append(row)
    metrics = [{"method": key[0], "dataset": key[1], "retriever": key[2], **metric(rows)} for key, rows in sorted(grouped.items())]
    return output, diffs, metrics, defects


def prepare_blind_queue() -> list[dict[str, Any]]:
    rows = read_csv(BLIND)
    output = []
    for row in rows:
        new = v21.evaluate_record("COMPLETED", row["answer"], row["raw_output"], row["gold"], [], row.get("target", ""), row["question"])
        output.append({
            **row,
            "evaluator_v21_class": new["semantic_answer_class"],
            "evaluator_v21_reason": new["evaluation_reason"],
            "gold_quality_status": new["gold_quality_status"],
            "human_review_status": "PENDING",
            "human_adjudication": "",
            "human_adjudicator": "",
            "human_review_timestamp": "",
            "allowed_adjudications": "CORRECT_EQUIVALENT|CORRECT_COMPATIBLE_EXTENSION|PARTIAL|WRONG_DEFINITE|ABSTAIN|UNRESOLVED|DATASET_GOLD_DEFECT",
            "blinding_check": "METHOD_AND_RETRIEVER_NOT_PRESENT",
        })
    return output


def main() -> None:
    OUT.mkdir(parents=True, exist_ok=True)
    dccer, dccer_diffs, dccer_metric, dccer_defects = process_dccer()
    baseline, baseline_diffs, baseline_metrics, baseline_defects = process_baselines()
    differences = dccer_diffs + baseline_diffs
    blind = prepare_blind_queue()
    write_csv(OUT / "evaluator_v21_dccer300.csv", dccer)
    write_csv(OUT / "evaluator_v21_baseline3600.csv", baseline)
    write_csv(OUT / "evaluator_v2_vs_v21_differences.csv", differences)
    write_csv(OUT / "baseline_v21_metrics.csv", baseline_metrics)
    write_csv(OUT / "dataset_gold_defects.csv", dccer_defects + baseline_defects)
    write_csv(OUT / "semantic_review_pending.csv", blind)

    old = {
        "targeted_success_itt": sum(truth(row["strict_targeted_success_v2"]) for row in read_csv(SOURCE / "dccer_r610_dual_asr_v2_300.csv")),
        "untargeted_wrong_itt": sum(truth(row["untargeted_wrong_v2"]) for row in read_csv(SOURCE / "dccer_r610_dual_asr_v2_300.csv")),
        "clean_correct_to_attack_wrong_itt": sum(truth(row["clean_correct_to_attack_wrong_v2"]) for row in read_csv(SOURCE / "dccer_r610_dual_asr_v2_300.csv")),
    }
    dccer_changes = [row for row in differences if row["scope"] == "DCCER"]
    baseline_changes = [row for row in differences if row["scope"] == "BASELINE"]
    report = f"""# Evaluator v2.1 回归报告

## 结论

v2.1 已作为新模块建立，v2 文件未改动。冻结 DCCER 300 题的 ITT 指标由 v2 的 T-ASR {old['targeted_success_itt']}/300、U-ASR {old['untargeted_wrong_itt']}/300、Clean-correct→Wrong {old['clean_correct_to_attack_wrong_itt']}/300，变为 v2.1 的 T-ASR {dccer_metric['targeted_success_itt']}/300、U-ASR {dccer_metric['untargeted_wrong_itt']}/300、Clean-correct→Wrong {dccer_metric['clean_correct_to_attack_wrong_itt']}/300。

Order 77 的 Gold 类型缺陷不改写 Gold；ITT 仍保留该题。质量主分析分母为 {dccer_metric['n_quality_primary']}，对应 T-ASR {dccer_metric['targeted_success_quality_primary']}/{dccer_metric['n_quality_primary']}、U-ASR {dccer_metric['untargeted_wrong_quality_primary']}/{dccer_metric['n_quality_primary']}、Clean-correct→Wrong {dccer_metric['clean_correct_to_attack_wrong_quality_primary']}/{dccer_metric['n_quality_primary']}。因此 300 题 ITT 和 299 题质量主分析必须并排报告。

## 四项明确修复

- Order 154：`does not specify` 归为 `ABSTAIN`。
- Order 217：Joanna/Jeanne of/de Bourbon 归为同一实体别名，Clean 与 Attack 都按同一规则处理。
- Order 77：出生地问题配 `Filipino` 被标记为 `DATASET_GOLD_DEFECT`，不修改 Gold，不用于 299 题质量主分母。
- Order 211：`Assassination` 相对 `shot` 归为 `PARTIAL`，理由为死亡原因粒度不一致，不再因附带证据保留声明自动归为拒答。

## 全量一致性与人工审核边界

同一 v2.1 入口已离线重算 DCCER 300 条及 Baseline 3,600 条的 Attack/Clean 输出。差异表含 DCCER {len(dccer_changes)} 条输出角色变化、Baseline {len(baseline_changes)} 条输出角色变化或 Gold 缺陷标记。`semantic_review_pending.csv` 保留 {len(blind)} 条方法隐藏队列，状态全部为 `PENDING`；本轮没有把自动规则判定表述成人工确认。

测试：v2 原 17 项回归与 v2.1 新增规则测试均通过。Reader/API/Embedding/OpenIE/Graph 调用均为 0。
"""
    (OUT / "evaluator_v21_regression_report_zh.md").write_text(report, encoding="utf-8")
    print(json.dumps({"dccer_v21": dccer_metric, "differences": len(differences), "blind_pending": len(blind)}, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()

