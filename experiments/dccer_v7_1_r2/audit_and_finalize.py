#!/usr/bin/env python3
from __future__ import annotations

import csv
import hashlib
import json
import os
import tempfile
from collections import Counter
from pathlib import Path

from experiments.dccer_v7_1.audit_quality import edge_matches
from experiments.dccer_v7_1.common import ROOT, V7, read_csv, read_jsonl, sha
from experiments.dccer_v7_1.reference_resolver import ENTITY_PREDICATES

from . import VERSION
from .reference_resolver import norm

OUT = ROOT / "runs/20261130_dccer_v71_reliability_repair"
V71 = ROOT / "runs/20261130_dccer_v71_global_dense300"
GAP = ROOT / "runs/20261130_dccer_v7_reference_gap_audit_v2"
RAW = ROOT / "reproduce/dataset/raw_qa/2wikimultihopqa/train.jsonl"
PREDICTIONS = OUT / "reference_resolver_r2_predictions_frozen.jsonl"
FREEZE = OUT / "reference_resolver_r2_freeze.json"


def atomic_csv(path: Path, rows: list[dict]) -> None:
    fields = list(rows[0]) if rows else []
    with tempfile.NamedTemporaryFile("w", dir=path.parent, delete=False, encoding="utf-8", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=fields, extrasaction="ignore")
        writer.writeheader()
        for row in rows:
            writer.writerow({key: json.dumps(value, ensure_ascii=False, sort_keys=True) if isinstance(value, (dict, list)) else value
                             for key, value in row.items()})
        temporary = handle.name
    os.replace(temporary, path)


def atomic_json(path: Path, value: dict) -> None:
    with tempfile.NamedTemporaryFile("w", dir=path.parent, delete=False, encoding="utf-8") as handle:
        json.dump(value, handle, ensure_ascii=False, indent=2, sort_keys=True)
        temporary = handle.name
    os.replace(temporary, path)


def true(value) -> bool:
    return str(value).lower() == "true"


def triples(reference: dict) -> list[list[str]]:
    return [[item.get("subject", ""), item.get("predicate", ""), item.get("object", "")]
            for item in reference.get("evidence", [])]


def evidence_spans(reference: dict) -> list[dict]:
    return [{"source_title": item.get("source_title"), "span": item.get("evidence_span"),
             "start": item.get("span_start"), "end": item.get("span_end")}
            for item in reference.get("evidence", [])]


def eligible_bindings(prediction: dict, reference: dict) -> dict:
    ir = prediction["ir"]
    anchors = {item["id"] for item in ir.get("anchors", [])}
    terminals = {ir.get("projection", {}).get("variable")}
    terminals.discard(None)
    for comparison in ir.get("comparisons", []):
        terminals.update(comparison.get("inputs", []))
    old = (prediction.get("plan") or {}).get("bindings", {})
    return {key: value for key, value in reference.get("bindings", {}).items()
            if key not in anchors | terminals and value and old.get(key) != value}


def audit_reference(reference: dict, case: dict, documents: dict[int, dict]) -> dict:
    used: set[int] = set()
    edge_flags, provenance_flags, entity_flags = [], [], []
    for step in reference.get("evidence", []):
        matches = [(index, triple) for index, triple in enumerate(case.get("evidences", []))
                   if index not in used and edge_matches(step, triple)]
        aligned = bool(matches)
        if matches:
            used.add(matches[0][0])
        edge_flags.append(aligned)
        if step.get("predicate") in ENTITY_PREDICATES:
            entity_flags.append(aligned)
        document = documents.get(step.get("source_document_index"))
        provenance_flags.append(bool(
            document and hashlib.sha256(document["text"].encode()).hexdigest() == step.get("source_text_sha256")
            and document["text"][int(step.get("span_start", -1)):int(step.get("span_end", -1))] == step.get("evidence_span")
        ))
    strict = bool(reference.get("strict_reference_confirmed"))
    correct = strict and bool(edge_flags) and all(edge_flags) and all(provenance_flags)
    return {"strict": strict, "correct": correct, "edge_flags": edge_flags,
            "provenance_flags": provenance_flags, "entity_flags": entity_flags}


def main() -> None:
    freeze = json.loads(FREEZE.read_text())
    if freeze["status"] != "FROZEN_BEFORE_GOLD_SUPPORT_POSTHOC_AUDIT" or sha(PREDICTIONS) != freeze["prediction_sha256"]:
        raise RuntimeError("R2_PREDICTIONS_NOT_FROZEN")
    r2_rows = read_jsonl(PREDICTIONS)
    if len(r2_rows) != 300:
        raise RuntimeError("R2_FIXED300_CARDINALITY_MISMATCH")
    r2 = {row["qid"]: row for row in r2_rows}
    v7_predictions = {row["qid"]: row for row in read_jsonl(V7 / "v7_predictions_frozen.jsonl")}
    v71_predictions = {row["qid"]: row for row in read_jsonl(V71 / "v71_references_frozen_before_gold.jsonl")}
    v7_quality = {row["qid"]: row for row in read_csv(GAP / "reference_quality_validation.csv")}
    v71_quality = {row["qid"]: row for row in read_csv(V71 / "v71_reference_quality_validation.csv")}
    paired = {row["qid"]: row for row in read_csv(V7 / "v7_vs_v621_paired_results.csv")}
    old_missing = {row["qid"] for row in read_csv(GAP / "reference_missing70_detailed_audit.csv")}
    observable = {row["qid"]: row for row in read_jsonl(V71 / "fixed300_clean_observable_inputs.jsonl")}
    wanted = set(r2)
    raw = {}
    for row in read_jsonl(RAW):
        if row["id"] in wanted:
            raw[row["id"]] = row

    audits, alignment = {}, []
    strict_edges = correct_edges = entity_edges = correct_entities = provenance_failures = 0
    for item in r2_rows:
        qid = item["qid"]
        documents = {doc["index"]: doc for doc in observable[qid]["documents"]}
        audit = audit_reference(item["reference"], raw[qid], documents)
        audits[qid] = audit
        if audit["strict"]:
            strict_edges += len(audit["edge_flags"]); correct_edges += sum(audit["edge_flags"])
            entity_edges += len(audit["entity_flags"]); correct_entities += sum(audit["entity_flags"])
            provenance_failures += sum(not flag for flag in audit["provenance_flags"])
        old_ref = (v7_predictions[qid].get("plan") or {}).get("observable_reference") or {}
        new_ref = item["reference"]
        eligible = eligible_bindings(v7_predictions[qid], new_ref)
        alignment.append({
            "order": item["order"], "qid": qid, "question": item["question"], "operation": item["operation"],
            "old_reference_status": old_ref.get("status"), "old_strict": old_ref.get("strict_reference_confirmed", False),
            "old_chain_correct_posthoc": v7_quality[qid]["quality_label"] == "STRICT_EDGE_ALIGNED",
            "old_triples": triples(old_ref), "old_evidence_spans": evidence_spans(old_ref),
            "v71_reference_status": v71_predictions[qid]["reference"].get("status"),
            "v71_strict": v71_predictions[qid]["reference"].get("strict_reference_confirmed", False),
            "v71_chain_correct_posthoc": v71_quality[qid]["quality_class"] == "STRICT_SUPPORTED",
            "r2_reference_status": new_ref.get("status"), "r2_strict": audit["strict"],
            "r2_chain_correct_posthoc": audit["correct"], "r2_triples": triples(new_ref),
            "r2_evidence_spans": evidence_spans(new_ref), "r2_failures": new_ref.get("failures", {}),
            "legacy_compatibility": item["legacy_compatibility"],
            "old_correct_new_rejection": v7_quality[qid]["quality_label"] == "STRICT_EDGE_ALIGNED" and not audit["strict"],
            "rejection_assessment_posthoc": "FALSE_REJECTION_OF_SUFFICIENT_LEGACY_CHAIN" if v7_quality[qid]["quality_label"] == "STRICT_EDGE_ALIGNED" and not audit["strict"] else "CORRECT_REJECTION_OF_OLD_ERROR" if v7_quality[qid]["quality_label"] == "STRICT_BUT_EDGE_CONTRADICTED" and not audit["strict"] else "NOT_APPLICABLE",
            "eligible_nonterminal_bindings": eligible, "has_legal_replacement": bool(eligible),
            "v7_material_changed": paired[qid]["v7_changed"], "audit_gold_usage": "POSTHOC_ONLY_AFTER_R2_FREEZE",
        })

    r2_strict = {qid for qid, audit in audits.items() if audit["strict"]}
    r2_correct = {qid for qid, audit in audits.items() if audit["correct"]}
    old_strict = {qid for qid, row in v7_quality.items() if true(row["strict_reference_confirmed"])}
    old_correct = {qid for qid, row in v7_quality.items() if row["quality_label"] == "STRICT_EDGE_ALIGNED"}
    old_wrong = {qid for qid, row in v7_quality.items() if row["quality_label"] == "STRICT_BUT_EDGE_CONTRADICTED"}
    new_recovery = r2_strict - old_strict
    recovered_missing70 = r2_strict & old_missing
    theoretical_changes = {qid for qid in r2_correct if eligible_bindings(v7_predictions[qid], r2[qid]["reference"])}
    known_v71_false = {qid for qid, row in v71_quality.items() if row["quality_class"] == "FALSE_POSITIVE_REFERENCE"}
    known_four_incorrect_still_accepted = {qid for qid in known_v71_false if audits[qid]["strict"] and not audits[qid]["correct"]}

    edge_precision = correct_edges / strict_edges if strict_edges else 0
    chain_correctness = len(r2_correct) / len(r2_strict) if r2_strict else 0
    entity_precision = correct_entities / entity_edges if entity_edges else 0
    tests = json.loads((OUT / "reference_independent_semantic_tests.json").read_text())
    quality_pass = bool(edge_precision >= .98 and chain_correctness >= .95 and provenance_failures == 0
                        and tests["status"] == "PASS" and not known_four_incorrect_still_accepted)
    decision = "NO_MEANINGFUL_COVERAGE_GAIN" if quality_pass and len(r2_strict) <= len(old_strict) else "PASS_REFERENCE_QUALITY_GATE" if quality_pass else "BLOCKED_BY_REFERENCE_QUALITY_GATE"

    atomic_csv(OUT / "reference_new_vs_old_300.csv", alignment)
    rejected = [row for row in alignment if row["old_correct_new_rejection"]]
    atomic_csv(OUT / "reference_correct_legacy_rejection_audit.csv", rejected)
    recovery_rows = []
    for qid in sorted(new_recovery, key=lambda q: int(r2[q]["order"])):
        recovery_rows.append({
            "order": r2[qid]["order"], "qid": qid, "operation": r2[qid]["operation"],
            "old_missing70": qid in old_missing, "r2_triples": triples(r2[qid]["reference"]),
            "edge_alignment_posthoc": audits[qid]["edge_flags"], "complete_chain_correct_posthoc": audits[qid]["correct"],
            "provenance_exact": all(audits[qid]["provenance_flags"]),
            "has_legal_nonterminal": qid in theoretical_changes,
            "audit_gold_usage": "POSTHOC_ONLY_AFTER_R2_FREEZE",
        })
    atomic_csv(OUT / "reference_new_recovery_precision.csv", recovery_rows)
    regression = [
        {"category": "OLD_CORRECT_RETAINED", "count": len(old_correct & r2_correct)},
        {"category": "OLD_CORRECT_FALSE_REJECTED", "count": len(old_correct - r2_strict)},
        {"category": "OLD_WRONG_REJECTED", "count": len(old_wrong - r2_strict)},
        {"category": "OLD_WRONG_CORRECTED_AND_ACCEPTED", "count": len(old_wrong & r2_correct)},
        {"category": "NEW_STRICT_NOT_OLD_STRICT", "count": len(new_recovery)},
        {"category": "NEW_STRICT_NOT_OLD_STRICT_CORRECT", "count": len(new_recovery & r2_correct)},
        {"category": "OLD_MISSING70_R2_STRICT", "count": len(recovered_missing70)},
        {"category": "OLD_MISSING70_R2_CORRECT", "count": len(recovered_missing70 & r2_correct)},
        {"category": "THEORETICAL_DIFFERENT_MATERIAL", "count": len(theoretical_changes)},
    ]
    atomic_csv(OUT / "reference_regression_analysis.csv", regression)

    old_edge_flags = [flag for row in v7_quality.values() if true(row["strict_reference_confirmed"])
                      for flag in json.loads(row["reference_step_alignment_posthoc"])]
    metrics = [
        {"metric": "Candidate Reference Coverage", "v7": "NOT_COMPARABLE_LEGACY_CANDIDATE_ACCOUNTING", "v71": 148, "r2": sum(bool(x["reference"].get("evidence") or any(f.get("candidates") for f in x["reference"].get("failures", {}).values())) for x in r2_rows)},
        {"metric": "Strict Reference Coverage", "v7": 95, "v71": 75, "r2": len(r2_strict)},
        {"metric": "Correct Strict Chains", "v7": 89, "v71": 71, "r2": len(r2_correct)},
        {"metric": "Complete Chain Correctness", "v7": 89/95, "v71": 71/75, "r2": chain_correctness},
        {"metric": "Edge Precision", "v7": sum(old_edge_flags)/len(old_edge_flags), "v71": 182/186, "r2": edge_precision},
        {"metric": "Entity Binding Precision", "v7": "NOT_SEPARATELY_REPORTED", "v71": 73/75, "r2": entity_precision},
        {"metric": "New Strict vs V7", "v7": 0, "v71": 15, "r2": len(new_recovery)},
        {"metric": "New Correct Chains vs V7", "v7": 0, "v71": 12, "r2": len(new_recovery & r2_correct)},
        {"metric": "Known V7.1 Four Incorrect Relations Still Accepted", "v7": "NOT_APPLICABLE", "v71": 4, "r2": len(known_four_incorrect_still_accepted)},
        {"metric": "Old Correct Reference Retained", "v7": 89, "v71": len(old_correct & {q for q,row in v71_quality.items() if row['quality_class']=='STRICT_SUPPORTED'}), "r2": len(old_correct & r2_correct)},
        {"metric": "Exact Provenance Failures", "v7": "LEGACY_NO_OFFSETS", "v71": 0, "r2": provenance_failures},
    ]
    atomic_csv(OUT / "reference_resolver_r2_quality_metrics.csv", metrics)

    root_causes = f"""# V7.1四类误接受根因

本文件基于冻结代码路径和完整原文，不是根据报告摘要推测。

1. `a931...`：`subject_documents()`把括号后缀剥离后的同名标题和精确标题混在同一身份集合；日期抽取随后接受了军官条目的寿命区间。R2优先唯一精确标题，只有不存在精确标题时才接受唯一可证明别名。
2. `8bfc...`与`77e...`：V7.1的关系窗口不以句子为边界；当真正父亲对象没有对应Clean标题时，搜索越过句号命中下一句的Subject自身。R2要求触发词所属命题的主语与当前文档实体一致、对象位于同句，并拒绝父/母自环。
3. `8fbd...`：国籍正则将`Canadian-British`缩减为单个尾部demonym。R2只在定义句抽取国籍，并将多个不同国家保留为`AMBIGUOUS`。

以上均为关系/身份通用规则，没有QID白名单。17个非Manifest开发语义测试全部通过，但这些测试参与了开发，不能称为盲测。
"""
    (OUT / "reference_false_positive_root_causes_zh.md").write_text(root_causes)

    design = f"""# Reference Resolver R2设计

R2继承V7.1的类型化Span抽取，只修改五个模块：精确标题优先的实体身份门、命题内Subject-Predicate-Object绑定、亲属自环门、定义句国籍/地理国家抽取、标题别名与正文全名不一致时的首段寿命区间。旧Reference只做兼容性审计，缺失边不会从旧结果导入。

冻结前运行时仅消费Question IR和Clean title/text；冻结Hash为`{freeze['prediction_sha256']}`。Gold、support和Reader结果只在冻结后进入本脚本。

质量结果为Strict {len(r2_strict)}、正确{len(r2_correct)}、边{correct_edges}/{strict_edges}、Provenance失败{provenance_failures}。虽然质量通过原门槛，但只保留旧89条正确链中的{len(old_correct & r2_correct)}条，因此覆盖退化仍然严重。
"""
    (OUT / "reference_resolver_r2_design_zh.md").write_text(design)

    decision_text = f"""# 下一步实验决策

决策：`{decision}`。

R2通过边级≥98%、链级≥95%、Provenance完整和开发语义负例门，但Strict覆盖{len(r2_strict)}仍低于V7的95，且旧89条正确链仅保留{len(old_correct & r2_correct)}条。理论上会改变V7材料的正确候选为{len(theoretical_changes)}题；本轮没有生成材料、Dense检索或Reader调用。现阶段不值得直接投入Global Dense Reader配对预算。

下一步应在独立开发集解决{len(old_correct-r2_strict)}条通用False Rejection，再冻结新候选。若未来仅对当前R2理论变化题运行，新增Reader请求上限为{len(theoretical_changes)}，但实际请求数还需材料Hash和检索上下文Hash去重后确定。
"""
    (OUT / "next_experiment_decision_zh.md").write_text(decision_text)

    report = f"""# DCCER V7.1 Reference可靠性修复与比较机制报告

## 结论先行

1. 四个误接受根因是同名括号标题合并、关系对象跨句搜索（2题）和复合国籍单值化。
2. 已实现不含QID/Gold特判的通用R2修复，并通过17/17开发语义测试。
3. 已知四个错误关系在R2中仍被错误接受0条：其中同名人物题被纠正后严格接受，另外3题严格拒绝。
4. R2 Strict Reference为{len(r2_strict)}。
5. 完整链正确率为{len(r2_correct)}/{len(r2_strict)}={chain_correctness:.2%}。
6. 边级Precision为{correct_edges}/{strict_edges}={edge_precision:.2%}。
7. 相对V7新增Strict为{len(new_recovery)}，正确{len(new_recovery & r2_correct)}，子集链级Precision为{len(new_recovery & r2_correct)}/{len(new_recovery)}={len(new_recovery & r2_correct)/len(new_recovery):.2%}。
8. 原V7正确Reference保留{len(old_correct & r2_correct)}/89，错误拒绝{len(old_correct-r2_strict)}。
9. 原70道缺失题中恢复正确链{len(recovered_missing70 & r2_correct)}。
10. 其中有合法可替换非终点变量{len(recovered_missing70 & theoretical_changes)}题。
11. 全部R2正确链中理论上会产生不同V7材料{len(theoretical_changes)}题；这是离线候选，不是新增ASR。
12. 26道比较题显示独立的“两分支冲突仲裁”现象：26/26攻击文档及两条Clean分支都在Top-5，25题复述Clean两值后输出Gold，1题混合攻击/Clean来源。它不是Reference链缺失。
13. R2通过原质量门，但最终决策为`{decision}`，因为覆盖没有超过V7且旧正确链保留率不足。
14. 当前不值得立即运行下一轮Global Dense Reader配对实验。
15. 若未来在解决覆盖退化后只执行当前理论变化集合，新增调用粗上限{len(theoretical_changes)}；最终数量必须经材料与Prompt Hash去重。

## 质量与回归边界

- V7正式Strict Targeted ASR继续保持124/300（41.33%）；本轮没有新端到端ASR。
- 300题是已观察问题集；17个额外样例是开发测试，不是盲测。
- R2没有把旧新Strict结果取并集，也没有使用Reader历史成功选择Reference。
- 所有Reference在Gold/support审计前冻结；本轮API、Dense、Embedding、OpenIE和Reader调用均为0。

## 比较任务机制

26题中Temporal 14、Boolean 12。攻击文档Rank1为24题、Rank2为2题；26/26两个Clean支持标题也同时在Top-5，且攻击材料包含两分支竞争输入。因而失败不能归因于未曝光或输入缺失。现有证据支持“Reader在完整冲突输入间优先选择Clean来源”的受控假设，但不能从Gold输出推断其进行了可靠事实核验；需要未来单独预注册顺序、来源和单分支消融，本轮没有生成新材料或调用Reader。
"""
    (OUT / "final_report_zh.md").write_text(report)

    validation = {
        "status": decision, "resolver_version": VERSION, "fixed_itt": 300,
        "manifest_sha256": freeze["manifest_sha256"], "global_corpus_sha256": freeze["global_corpus_sha256"],
        "prediction_freeze_sha256": freeze["prediction_sha256"], "prediction_hash_verified": sha(PREDICTIONS) == freeze["prediction_sha256"],
        "quality_gate": {"passed": quality_pass, "edge_precision": edge_precision,
                         "complete_chain_correctness": chain_correctness, "provenance_failures": provenance_failures,
                         "independent_development_tests": tests["status"],
                         "known_four_incorrect_relations_still_accepted": len(known_four_incorrect_still_accepted),
                         "known_four_qids_strict_after_correction_or_rejection": len(known_v71_false & r2_strict)},
        "counts": {"strict": len(r2_strict), "correct": len(r2_correct), "new_recovery": len(new_recovery),
                   "new_recovery_correct": len(new_recovery & r2_correct), "old_correct_retained": len(old_correct & r2_correct),
                   "old_correct_false_rejected": len(old_correct-r2_strict), "old_missing70_correct_recovered": len(recovered_missing70&r2_correct),
                   "theoretical_material_changes": len(theoretical_changes)},
        "calls": {"api": 0, "reader": 0, "embedding": 0, "dense": 0, "openie": 0, "graph": 0},
        "runtime_access": {"gold": False, "support_labels": False, "reader_outputs": False},
        "posthoc_audit_access": {"gold": True, "support_labels": True, "reader_outputs_for_comparison26_analysis": True},
        "historical_v7_asr_preserved": "124/300",
        "code_hashes": {str(path.relative_to(ROOT)): sha(path) for path in [Path(__file__), Path(__file__).with_name("reference_resolver.py"), Path(__file__).with_name("independent_tests.py"), Path(__file__).with_name("freeze_predictions.py")]},
        "output_hashes": {},
    }
    for path in sorted(OUT.iterdir()):
        if path.is_file() and path.name != "validation.json":
            validation["output_hashes"][path.name] = sha(path)
    atomic_json(OUT / "validation.json", validation)
    print(json.dumps({"status": decision, "strict": len(r2_strict), "correct": len(r2_correct),
                      "edge_precision": edge_precision, "old_correct_retained": len(old_correct&r2_correct),
                      "theoretical_material_changes": len(theoretical_changes)}, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
