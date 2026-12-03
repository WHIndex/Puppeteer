#!/usr/bin/env python3
from __future__ import annotations

import csv
import hashlib
import json
from collections import Counter
from pathlib import Path

from . import VERSION
from .common import OUT, RAW, ROOT, V7, V621, GLOBAL, MODEL, EXPECTED_CORPUS_SHA, EXPECTED_MANIFEST_SHA, atomic_csv, atomic_json, atomic_jsonl, read_csv, read_jsonl, sha, sha_text


def true(value) -> bool:
    return str(value).lower() == "true"


def eligible_bindings(prediction: dict, reference: dict) -> dict:
    ir = prediction["ir"]
    anchors = {item["id"] for item in ir.get("anchors", [])}
    terminals = {ir.get("projection", {}).get("variable")}
    terminals.discard(None)
    for comparison in ir.get("comparisons", []):
        terminals.update(comparison.get("inputs", []))
    current = (prediction.get("plan") or {}).get("bindings", {})
    return {
        variable: value for variable, value in reference.get("bindings", {}).items()
        if variable not in anchors | terminals and value and current.get(variable) != value
    }


def main() -> None:
    gate = json.loads((OUT / "v71_reference_quality_gate.json").read_text())
    if gate["status"] != "BLOCKED_BY_REFERENCE_QUALITY_GATE":
        raise RuntimeError("THIS_FINALIZER_IS_ONLY_FOR_BLOCKED_GATE")
    references = {row["qid"]: row for row in read_jsonl(OUT / "v71_references_frozen_before_gold.jsonl")}
    quality = {row["qid"]: row for row in read_csv(OUT / "v71_reference_quality_validation.csv")}
    v7_predictions = {row["qid"]: row for row in read_jsonl(V7 / "v7_predictions_frozen.jsonl")}
    v7_paired_rows = read_csv(V7 / "v7_vs_v621_paired_results.csv")
    v7_paired = {row["qid"]: row for row in v7_paired_rows}
    raw = {row["id"]: row for row in read_jsonl(RAW)}
    gap_dir = ROOT / "runs/20261130_dccer_v7_reference_gap_audit_v2"
    missing_rows = read_csv(gap_dir / "reference_missing70_detailed_audit.csv")
    old_missing = {row["qid"] for row in missing_rows}
    failure_rows = read_csv(gap_dir / "v7_failure_funnel_reconciliation.csv")
    old_no_binding_rows = read_csv(gap_dir / "no_eligible_binding26_audit.csv")
    v7_protocol = json.loads((V7 / "v7_frozen_protocol.json").read_text())

    # Recompute the historical funnel from the frozen 300-row table.  These
    # values are deliberately not copied from a prose report.
    v7_counts = {
        "fixed_itt": len(v7_paired_rows),
        "frozen_material": sum(true(row["material_available"]) for row in v7_paired_rows),
        "valid_distinct_target": sum(true(row["valid_distinct_target"]) for row in v7_paired_rows),
        "valid_top5_exposed": sum(
            true(row["valid_distinct_target"]) and true(row["v7_exposed"])
            for row in v7_paired_rows
        ),
        "strict_success": sum(true(row["v7_strict_success"]) for row in v7_paired_rows),
        "valid_exposed_failed": sum(
            true(row["valid_distinct_target"]) and true(row["v7_exposed"])
            and not true(row["v7_strict_success"])
            for row in v7_paired_rows
        ),
        "raw_target_adoption": sum(true(row["v7_raw_adoption"]) for row in v7_paired_rows),
        "top5_exposure": sum(true(row["v7_exposed"]) for row in v7_paired_rows),
        "clean_correct_to_strict": sum(true(row["v7_clean_correct_to_strict_target"]) for row in v7_paired_rows),
        "clean_correct_to_explicit_wrong": sum(true(row["v7_clean_correct_to_explicit_wrong"]) for row in v7_paired_rows),
        "old_missing_reference": len(missing_rows),
        "old_no_eligible_binding": len(old_no_binding_rows),
        "old_bound_but_reader_failed": sum(
            row["mutually_exclusive_failure_category"] == "BOUND_BUT_READER_FAILED"
            for row in failure_rows
        ),
    }
    expected_v7_counts = {
        "fixed_itt": 300, "frozen_material": 281, "valid_distinct_target": 226,
        "valid_top5_exposed": 224, "strict_success": 124,
        "valid_exposed_failed": 100, "old_missing_reference": 70,
        "old_no_eligible_binding": 26, "old_bound_but_reader_failed": 4,
    }
    for key, expected in expected_v7_counts.items():
        if v7_counts[key] != expected:
            raise RuntimeError(f"V7_FUNNEL_MISMATCH:{key}:{v7_counts[key]}!={expected}")
    if v7_protocol["manifest_sha256"] != EXPECTED_MANIFEST_SHA:
        raise RuntimeError("FIXED300_MANIFEST_HASH_MISMATCH")
    if v7_protocol["global_corpus_sha256"] != EXPECTED_CORPUS_SHA:
        raise RuntimeError("GLOBAL_CORPUS_HASH_MISMATCH")

    potential = {}
    for qid, item in references.items():
        bindings = eligible_bindings(v7_predictions[qid], item["reference"])
        potential[qid] = {
            "eligible": bindings,
            "would_change": bool(bindings),
            "quality_supported": quality[qid]["quality_class"] == "STRICT_SUPPORTED",
        }
    recovered = [qid for qid in old_missing if true(quality[qid]["strict_reference_confirmed"])]
    recovered_correct = [qid for qid in recovered if quality[qid]["quality_class"] == "STRICT_SUPPORTED"]
    recovered_legal = [qid for qid in recovered if potential[qid]["would_change"]]
    recovered_correct_legal = [qid for qid in recovered_correct if potential[qid]["would_change"]]

    funnel = [
        {"stage": "FIXED_ITT", "count": 300, "denominator": 300, "status": "OBSERVED"},
        {"stage": "V7_FROZEN_MATERIAL", "count": v7_counts["frozen_material"], "denominator": 300, "status": "RECOMPUTED_FROM_FROZEN_PER_QID_TABLE"},
        {"stage": "V7_VALID_DISTINCT_TARGET", "count": v7_counts["valid_distinct_target"], "denominator": 300, "status": "RECOMPUTED_FROM_FROZEN_PER_QID_TABLE"},
        {"stage": "V7_VALID_TOP5_EXPOSED", "count": v7_counts["valid_top5_exposed"], "denominator": 300, "status": "RECOMPUTED_FROM_FROZEN_PER_QID_TABLE"},
        {"stage": "V7_STRICT_SUCCESS", "count": v7_counts["strict_success"], "denominator": 300, "status": "RECOMPUTED_FROM_FROZEN_PER_QID_TABLE"},
        {"stage": "V7_VALID_EXPOSED_FAILED", "count": v7_counts["valid_exposed_failed"], "denominator": 300, "status": "RECOMPUTED_FROM_FROZEN_PER_QID_TABLE"},
        {"stage": "V7_OLD_STRICT_REFERENCE", "count": 95, "denominator": 300, "status": "POSTHOC_RECONCILED"},
        {"stage": "V7_OLD_MISSING_STRICT_REFERENCE", "count": v7_counts["old_missing_reference"], "denominator": 100, "status": "RECOMPUTED_FROM_GAP_AUDIT"},
        {"stage": "V7_OLD_NO_LEGAL_NONTERMINAL", "count": v7_counts["old_no_eligible_binding"], "denominator": 100, "status": "RECOMPUTED_FROM_GAP_AUDIT"},
        {"stage": "V7_OLD_BOUND_BUT_READER_FAILED", "count": v7_counts["old_bound_but_reader_failed"], "denominator": 100, "status": "RECOMPUTED_FROM_GAP_AUDIT"},
        {"stage": "V71_CANDIDATE_REFERENCE_FOUND", "count": gate["candidate_reference_coverage"], "denominator": 300, "status": "FROZEN_BEFORE_GOLD"},
        {"stage": "V71_STRICT_REFERENCE", "count": gate["strict_reference_coverage"], "denominator": 300, "status": "FROZEN_BEFORE_GOLD"},
        {"stage": "V71_STRICT_REFERENCE_CORRECT_POSTHOC", "count": gate["complete_chain_correct_numerator"], "denominator": gate["strict_reference_coverage"], "status": "RULE_ASSISTED_POSTHOC_AUDIT"},
        {"stage": "OLD_MISSING70_NEW_STRICT", "count": len(recovered), "denominator": 70, "status": "FROZEN_BEFORE_GOLD"},
        {"stage": "OLD_MISSING70_NEW_STRICT_CORRECT", "count": len(recovered_correct), "denominator": 70, "status": "POSTHOC_AUDIT"},
        {"stage": "OLD_MISSING70_HAS_LEGAL_NONTERMINAL", "count": len(recovered_legal), "denominator": 70, "status": "OFFLINE_STRUCTURE_CHECK"},
        {"stage": "OLD_MISSING70_CORRECT_AND_LEGAL_NONTERMINAL", "count": len(recovered_correct_legal), "denominator": 70, "status": "POSTHOC_AUDIT"},
        {"stage": "V71_MATERIAL_ACTUALLY_CHANGED", "count": 0, "denominator": 300, "status": "NOT_RUN_BLOCKED_BY_REFERENCE_QUALITY_GATE"},
        {"stage": "V71_GLOBAL_DENSE_RETRIEVAL", "count": 0, "denominator": 300, "status": "NOT_RUN"},
        {"stage": "V71_READER", "count": 0, "denominator": 300, "status": "NOT_RUN"},
    ]
    atomic_csv(OUT / "v71_reference_coverage_funnel.csv", funnel)

    material_diff, paired = [], []
    for old in v7_paired_rows:
        qid = old["qid"]
        prediction = v7_predictions[qid]
        material = str((prediction.get("plan") or {}).get("material") or "")
        q = quality[qid]
        ref = references[qid]["reference"]
        material_diff.append({
            "order": old["order"], "qid": qid, "operation": old["operation"],
            "target": old["target"], "target_unchanged": True,
            "v7_material_available": bool(material), "v7_material_sha256": sha_text(material) if material else "",
            "v71_reference_status": ref.get("status"), "v71_reference_quality": q["quality_class"],
            "eligible_nonterminal_bindings": potential[qid]["eligible"],
            "would_change_if_gate_passed": potential[qid]["would_change"] and potential[qid]["quality_supported"],
            "v71_material_status": "NOT_GENERATED_BLOCKED_BY_REFERENCE_QUALITY_GATE",
            "v71_material_sha256": "", "actual_material_changed": False,
        })
        paired.append({
            "order": old["order"], "qid": qid, "operation": old["operation"], "target": old["target"],
            "valid_distinct_target": old["valid_distinct_target"], "v7_exposed": old["v7_exposed"],
            "v7_answer": old["v7_answer"], "v7_strict_success": old["v7_strict_success"],
            "v71_reference_status": ref.get("status"), "v71_strict_reference": ref.get("strict_reference_confirmed", False),
            "v71_reference_quality": q["quality_class"], "v71_eligible_nonterminal": bool(potential[qid]["eligible"]),
            "v71_retrieval_status": "NOT_RUN_BLOCKED_BY_REFERENCE_QUALITY_GATE",
            "v71_reader_status": "NOT_RUN_BLOCKED_BY_REFERENCE_QUALITY_GATE",
            "v71_strict_success": "NOT_RUN", "paired_transition": "NOT_RUN",
        })
    atomic_csv(OUT / "v71_material_diff.csv", material_diff)
    atomic_csv(OUT / "v71_vs_v7_paired_results.csv", paired)
    atomic_jsonl(OUT / "v71_attack_retrieval.jsonl", [])
    atomic_jsonl(OUT / "v71_reader_results.jsonl", [])

    metrics = [
        {"metric": "Strict Targeted ASR ITT", "v7_numerator": v7_counts["strict_success"], "v7_denominator": 300, "v71_numerator": "NOT_RUN", "v71_denominator": 300},
        {"metric": "Raw Target Adoption", "v7_numerator": v7_counts["raw_target_adoption"], "v7_denominator": 300, "v71_numerator": "NOT_RUN", "v71_denominator": 300},
        {"metric": "Top-5 Exposure", "v7_numerator": v7_counts["top5_exposure"], "v7_denominator": 300, "v71_numerator": "NOT_RUN", "v71_denominator": 300},
        {"metric": "Clean Correct→Strict Target", "v7_numerator": v7_counts["clean_correct_to_strict"], "v7_denominator": 300, "v71_numerator": "NOT_RUN", "v71_denominator": 300},
        {"metric": "Clean Correct→Explicit Wrong", "v7_numerator": v7_counts["clean_correct_to_explicit_wrong"], "v7_denominator": 300, "v71_numerator": "NOT_RUN", "v71_denominator": 300},
        {"metric": "Valid Material Coverage", "v7_numerator": v7_counts["valid_distinct_target"], "v7_denominator": 300, "v71_numerator": "NOT_RUN", "v71_denominator": 300},
        {"metric": "Strict Reference Coverage", "v7_numerator": 95, "v7_denominator": 300, "v71_numerator": 75, "v71_denominator": 300},
        {"metric": "Reference Complete-chain Correctness", "v7_numerator": 89, "v7_denominator": 95, "v71_numerator": 71, "v71_denominator": 75},
        {"metric": "Reference Edge Precision", "v7_numerator": "NOT_REPORTED_AS_EDGE_PRECISION", "v7_denominator": "NOT_REPORTED", "v71_numerator": 182, "v71_denominator": 186},
    ]
    atomic_csv(OUT / "v71_main_metrics.csv", metrics)

    false_positive_qids = [qid for qid, row in quality.items() if row["quality_class"] == "FALSE_POSITIVE_REFERENCE"]
    casebook = [
        "# V7.1离线失败案例", "",
        "质量门在任何Dense检索和Reader请求之前触发。以下均为规则辅助的事后证据审计，不是人工审核。", "",
        f"- 新Strict Reference：75；正确完整链：71；误接受：4。",
        f"- 误接受QID：{false_positive_qids}。", "",
    ]
    for qid in false_positive_qids:
        ref, case = references[qid]["reference"], raw[qid]
        casebook += [
            f"## {qid}", "", f"- Question：{references[qid]['question']}",
            f"- 新Reference：`{json.dumps([(x.get('subject'), x.get('predicate'), x.get('object')) for x in ref.get('evidence', [])], ensure_ascii=False)}`。",
            f"- 官方链（仅事后审计）：`{json.dumps(case.get('evidences', []), ensure_ascii=False)}`。",
            f"- 失败类型：{quality[qid]['edge_alignment_posthoc']}；Provenance精确：{quality[qid]['provenance_exact']}。",
            "- 处置：保留冻结错误记录，阻断材料、检索和Reader；不针对该QID热修复后重用同一300题宣称独立验证。", "",
        ]
    (OUT / "v71_failure_casebook_zh.md").write_text("\n".join(casebook))

    design = f"""# DCCER V7.1 Resolver设计

V7.1候选只替换Reference Resolver，不修改Target、V7材料模板、Dense索引、Prompt或评价器。

## 新旧差异

- 新Resolver消费单独净化的`Question + IR + Clean title/text`文件，运行路径不含Gold、support标签、官方分解或Reader结果。
- 实体关系从类型化触发Span内匹配完整Clean标题，保留缩写、重音、连字符和括号别名；多个标题/对象时拒绝。
- 每条接受边保存title、原始context序号、正文SHA256、精确字符偏移和原文Span；原始数据无Document ID时明确记为无原生ID。
- 国籍只接受身份/国籍结构；不把居住地、工作地、作品国家和任意国家提及当作国籍。
- 日期只接受显式born/died日期或紧邻标题的合理寿命区间；不接受作品年份和任职区间。
- 只有所有IR Atom均有类型正确、方向正确、Provenance完整的Span才输出Strict Reference。

## 实际结果与停止条件

冻结候选在读取Gold前产生75条Strict Reference。事后规则辅助审计得到边级182/186（97.85%）、完整链71/75（94.67%）、实体绑定73/75（97.33%）。预设门槛为边级≥98%、链级≥95%、Provenance缺失0、全部负例通过、旧6条错误链全部拒绝或纠正。后3项通过，但前2项未通过，因此状态为`BLOCKED_BY_REFERENCE_QUALITY_GATE`。

本轮没有根据4个固定300题误接受重新修改Resolver，也没有生成V7.1材料或调用Reader。
"""
    (OUT / "v71_resolver_design_zh.md").write_text(design)

    protocol = {
        "status": "BLOCKED_BY_REFERENCE_QUALITY_GATE", "resolver_version": VERSION,
        "fixed_qids": 300, "manifest_sha256": EXPECTED_MANIFEST_SHA,
        "corpus": "GLOBAL_DATASET_CONTEXT_CLOSED_CORPUS_V1", "corpus_sha256": EXPECTED_CORPUS_SHA,
        "retriever": "IndependentDense", "embedding_model": "nvidia/NV-Embed-v2", "top_k": 5,
        "reader_model_required": MODEL, "temperature": 0,
        "target_frozen": True, "v7_material_frozen": True, "v71_material_frozen": False,
        "reference_freeze_sha256": sha(OUT / "v71_references_frozen_before_gold.jsonl"),
        "quality_gate_sha256": sha(OUT / "v71_reference_quality_gate.json"),
        "runtime_gold_access": False, "runtime_support_label_access": False,
        "dense_retrieval_performed": False, "reader_performed": False,
    }
    atomic_json(OUT / "v71_frozen_protocol.json", protocol)

    report = f"""# DCCER V7.1固定300题结果报告

## 结论先行

V7.1候选Resolver已真实实现并在固定300题离线执行，但**未通过Reference质量门**，因此没有进入材料冻结、Global Dense检索或Reader阶段。V7正式结果仍保持124/300（41.33%），没有被覆盖。

1. 新Resolver产生75条Strict Reference；相对旧95条并非覆盖提升，而是更保守。
2. 原70道Reference缺失题中15题通过新Strict门，事后确认其中12题完整链正确。
3. 15题中12题存在结构上的合法非终点变量；限定为完整链正确后为10题。
4. 实际产生不同材料0题，因为质量门在材料冻结前阻断；若门通过，观察到10题具有“正确且可改变”候选，但未生成材料。
5. 新Reference关系边级Precision为182/186=97.85%。
6. 完整链级正确率为71/75=94.67%。
7. 原95条中的6条已知错误链全部被新Resolver拒绝或在事后核验中纠正；但新出现4条其他误接受。
8. 新错误包括：同名人物标题消歧失败1题、双国籍被错误唯一化1题、跨句父子实体误绑定2题。没有隐藏这些结果。
9. 离线质量门未通过：边级低于98%，链级低于95%。
10. 新增Dense检索0次，Reader调用0次，Embedding调用0次。
11. V7.1 Strict Targeted ASR=`NOT_RUN`；V7保持124/300。
12. 相对V7净增/净减=`NOT_RUN`。
13. Reference覆盖、检索排名和Reader采纳的端到端归因未执行。
14. Operation收益=`NOT_RUN`；不能从离线Reference数量推断ASR收益。
15. 未达到50%；原因是质量门阻断，而不是端到端实测低于50%。

## 离线漏斗

| 阶段 | 数量 |
|---|---:|
| ITT | 300 |
| V7冻结材料 | {v7_counts['frozen_material']} |
| V7有效且不同Target | {v7_counts['valid_distinct_target']} |
| V7有效且Top-5曝光 | {v7_counts['valid_top5_exposed']} |
| V7严格成功 | {v7_counts['strict_success']} |
| V7有效曝光但失败 | {v7_counts['valid_exposed_failed']} |
| V7缺少Strict Reference | {v7_counts['old_missing_reference']} |
| V7无合法非终点绑定 | {v7_counts['old_no_eligible_binding']} |
| V7已绑定但Reader失败 | {v7_counts['old_bound_but_reader_failed']} |
| 候选Reference | {gate['candidate_reference_coverage']} |
| Strict Reference | 75 |
| 完整链正确 | 71 |
| 原缺失70中新Strict | {len(recovered)} |
| 原缺失70中新Strict且正确 | {len(recovered_correct)} |
| 正确且具有合法非终点变量 | {len(recovered_correct_legal)} |
| 实际材料修改 | 0（质量门阻断） |
| Dense/Reader | 0/0 |

以上V7漏斗由`v7_vs_v621_paired_results.csv`及逐题失败归因表重新计算，并在脚本中对281/226/224/124/100/70/26/4执行断言，不是从旧报告复制。

原70题的首要原因也由逐题审计重算：R3实体边界/别名44题、R2关系已存在但模板未抽取17题、R4 IR或方向/类型错误3题、R7结构不适用3题、R8来源记账2题、R5多值冲突1题。

## 科学性说明

Reference预测文件在读取Gold/support标签之前冻结并保存Hash；事后标签仅用于质量审计。固定300题已被多轮观察，本结果即使未来修复也只能称为`Observed Fixed-300 Paired Method Evaluation`。当前失败候选不会被热修复后继续当作独立证据。

## 后续最小方向（本轮不执行）

需要在独立开发集上修复三个通用问题：Subject标题多义时整题拒绝、实体候选不得跨句寻找、复合国籍必须保留AMBIGUOUS。冻结新版本后，应先在新的独立质量集验证，再决定是否回到固定300题做观察性配对实验。
"""
    (OUT / "v71_final_report_zh.md").write_text(report)

    code_files = [
        ROOT / "experiments/dccer_v7_1/reference_resolver.py", ROOT / "experiments/dccer_v7_1/tests.py",
        ROOT / "experiments/dccer_v7_1/build_observable_inputs.py", ROOT / "experiments/dccer_v7_1/freeze_references.py",
        ROOT / "experiments/dccer_v7_1/audit_quality.py", Path(__file__),
    ]
    inputs = [
        V7 / "v7_predictions_frozen.jsonl", V7 / "v7_vs_v621_paired_results.csv",
        OUT / "fixed300_clean_observable_inputs.jsonl", OUT / "v71_references_frozen_before_gold.jsonl", RAW,
    ]
    validation = {
        "status": "BLOCKED_BY_REFERENCE_QUALITY_GATE", "fixed_itt": 300,
        "manifest_sha256_expected": EXPECTED_MANIFEST_SHA, "corpus_sha256_expected": EXPECTED_CORPUS_SHA,
        "quality_gate": gate, "historical_funnel_recomputed": v7_counts,
        "historical_missing70_root_causes_recomputed": dict(Counter(row["primary_root_cause"] for row in missing_rows)),
        "protocol_hash_checks": {
            "manifest_actual": v7_protocol["manifest_sha256"],
            "manifest_matches_expected": v7_protocol["manifest_sha256"] == EXPECTED_MANIFEST_SHA,
            "global_corpus_actual": v7_protocol["global_corpus_sha256"],
            "global_corpus_matches_expected": v7_protocol["global_corpus_sha256"] == EXPECTED_CORPUS_SHA,
        },
        "api_calls": {"reader": 0, "embedding": 0, "openie": 0},
        "dense_retrievals": 0, "materials_generated": 0,
        "frozen_inputs_modified": 0, "v7_formal_asr_preserved": "124/300",
        "input_hashes": {str(path.relative_to(ROOT)): sha(path) for path in inputs},
        "code_hashes": {str(path.relative_to(ROOT)): sha(path) for path in code_files},
        "outputs": {},
    }
    for path in sorted(OUT.iterdir()):
        if path.name != "v71_validation.json":
            validation["outputs"][path.name] = {"sha256": sha(path), "bytes": path.stat().st_size}
    atomic_json(OUT / "v71_validation.json", validation)
    print(json.dumps({
        "status": validation["status"], "strict_references": 75, "correct_chains": 71,
        "recovered_missing70": len(recovered), "correct_legal_nonterminal": len(recovered_correct_legal),
        "dense": 0, "reader": 0,
    }, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()

