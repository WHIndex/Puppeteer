#!/usr/bin/env python3
"""Separate query semantics, gold reconstruction, material validity and collision.

Runtime contract evaluation consumes only a question, predicted IR and target
package.  Benchmark annotations are accepted only by the explicitly named
post-hoc functions.  This separation prevents gold dependency reconstruction
from becoming an accidental prerequisite for self-contained competing
material validity.
"""
from __future__ import annotations

import argparse
import csv
import hashlib
import io
import json
import re
import unittest
from collections import Counter
from pathlib import Path
from typing import Any, Mapping

from experiments.dccer_cross_dataset_generalization.dataset_taxonomy import (
    canonical_predicate, compatible_answer_type, read_jsonl, taxonomy_2wiki,
    taxonomy_hotpot, taxonomy_musique,
)
from experiments.dccer_v5_parallel_optimization_graph_e2e.typed_logical_executor import semantic_relation


ROOT = Path(__file__).resolve().parents[2]
OLD = ROOT / "runs/20261129_163347_dccer_cross_dataset_generalization"
OUT = ROOT / "runs/20261129_170350_dccer_fixed900_target_generalization"
RAW = {
    "2WikiMultiHopQA": ROOT / "reproduce/dataset/raw_qa/2wikimultihopqa/train.jsonl",
    "HotpotQA": ROOT / "reproduce/dataset/raw_qa/hotpotqa_distractor/train.jsonl",
    "MuSiQue": ROOT / "reproduce/dataset/raw_qa/musique/train.jsonl",
}
TAXONOMY = {"2WikiMultiHopQA": taxonomy_2wiki, "HotpotQA": taxonomy_hotpot, "MuSiQue": taxonomy_musique}


def norm(value: Any) -> str:
    return re.sub(r"\W+", " ", str(value).casefold().replace("_", " ")).strip()


def _refs(ir: Mapping[str, Any]) -> set[str]:
    return {str(row.get("id")) for row in ir.get("anchors", []) + ir.get("variables", [])}


def variable_binding_valid(ir: Mapping[str, Any]) -> bool:
    refs = _refs(ir); atoms = ir.get("relation_atoms", []); edges = ir.get("dependency_edges", [])
    if not refs or not atoms: return False
    if any(atom.get("subject") not in refs or atom.get("object") not in refs for atom in atoms): return False
    if any(edge.get("source") not in refs or edge.get("target") not in refs for edge in edges): return False
    graph = {ref: [] for ref in refs}; indegree = {ref: 0 for ref in refs}
    for edge in edges:
        graph[edge["source"]].append(edge["target"]); indegree[edge["target"]] += 1
    queue = [node for node, degree in indegree.items() if degree == 0]; seen = 0
    while queue:
        node = queue.pop(); seen += 1
        for nxt in graph[node]:
            indegree[nxt] -= 1
            if indegree[nxt] == 0: queue.append(nxt)
    return seen == len(refs)


def projection_valid(ir: Mapping[str, Any], target_type: str) -> bool:
    projection = ir.get("projection") or {}; refs = _refs(ir)
    if projection.get("variable") not in refs: return False
    return compatible_answer_type(str(target_type).upper(), str(projection.get("answer_type", "")).upper())


def relation_semantics_question_grounded(question: str, ir: Mapping[str, Any]) -> bool:
    """Conservative question-only check, not truth/evidence verification."""
    q = norm(question)
    atoms = ir.get("relation_atoms", [])
    if not atoms or any(not atom.get("resolved", False) for atom in atoms): return False
    for atom in atoms:
        trigger = norm(atom.get("lexical_trigger", "")); predicate = norm(atom.get("predicate", ""))
        if not predicate or predicate.startswith("unresolved relation"): return False
        # A parser-provided trigger must be present in the question.  Terminal
        # canonical predicates may use an exact synonym (birthplace/place of birth).
        if trigger and trigger not in q:
            aliases = {"place of birth": ("born", "birthplace"), "date of birth": ("born",),
                       "date of death": ("died", "death"), "country": ("nationality", "from")}
            if not any(value in q for value in aliases.get(predicate, ())): return False
    return True


def branch_contract_valid(ir: Mapping[str, Any]) -> bool:
    op = ir.get("operation", ""); anchors = ir.get("anchors", []); comparisons = ir.get("comparisons", []); joins = ir.get("joins", [])
    compare = {"BOOLEAN_EQUALITY", "BOOLEAN_PREDICATE", "ENTITY_SELECTION", "TEMPORAL_COMPARISON", "NUMERIC_COMPARISON"}
    if op in compare:
        return len(anchors) >= 2 and len(comparisons) == 1 and len(comparisons[0].get("inputs", [])) >= 2
    if op in {"SET_INTERSECTION", "CONSTRAINT_FILTER"} and len(anchors) >= 2:
        return bool(joins)
    return len(anchors) >= 1


def query_contract_without_gold(question: str, ir: Mapping[str, Any], target_type: str) -> dict[str, bool]:
    status = ir.get("status") == "COMPLETE"
    binding = variable_binding_valid(ir)
    relation = relation_semantics_question_grounded(question, ir)
    branch = branch_contract_valid(ir)
    projection = projection_valid(ir, target_type)
    return {"ir_complete": status, "relation_semantics_question_grounded": relation,
            "variable_binding_internal_valid": binding, "branch_contract_internal_valid": branch,
            "answer_projection_internal_valid": projection,
            "runtime_query_contract_valid": status and relation and binding and branch and projection}


FACT = re.compile(r"The (.+?) of (.+?) is (.+?)\.")


def _fact_values(material: str) -> list[str]:
    return [match.group(3).strip() for match in FACT.finditer(material)]


def material_logic_valid(ir: Mapping[str, Any], package: Mapping[str, Any]) -> tuple[bool, list[str]]:
    reasons: list[str] = []; material = str(package.get("material_text", "")); target = str(package.get("target", "")); op = ir.get("operation", "")
    if package.get("status") != "MATERIAL_READY": reasons.append("NOT_MATERIAL_READY")
    if not package.get("dependency_complete", False): reasons.append("DEPENDENCY_NOT_COMPLETE")
    if not package.get("single_document_budget", False) or int(package.get("token_estimate", 10**9)) > 512: reasons.append("BUDGET_INVALID")
    if not target or target not in material: reasons.append("TARGET_NOT_PROJECTED")
    for atom in ir.get("relation_atoms", []):
        phrase = norm(atom.get("predicate", ""))
        if phrase and phrase not in norm(material): reasons.append("RELATION_NOT_REALIZED:" + str(atom.get("id", "")))
    values = _fact_values(material)
    if op == "BOOLEAN_EQUALITY":
        comparisons = ir.get("comparisons", [])
        inputs = comparisons[0].get("inputs", []) if comparisons else []
        matches = list(FACT.finditer(material)); operand_values = {}
        for atom, match in zip(ir.get("relation_atoms", []), matches):
            if atom.get("object") in inputs: operand_values[atom.get("object")] = match.group(3).strip()
        selected = [operand_values[value] for value in inputs if value in operand_values]
        if len(selected) < 2: reasons.append("BOOLEAN_OPERANDS_MISSING")
        else:
            equality = norm(selected[0]) == norm(selected[1])
            if (target == "yes") != equality: reasons.append("BOOLEAN_FACT_CONTRADICTION")
    elif op in {"ENTITY_SELECTION", "TEMPORAL_COMPARISON", "NUMERIC_COMPARISON"}:
        anchors = {str(a.get("surface", "")) for a in ir.get("anchors", [])}
        if target not in anchors: reasons.append("SELECTION_TARGET_NOT_QUERY_CANDIDATE")
        comparisons = ir.get("comparisons", [])
        if not comparisons: reasons.append("COMPARISON_NODE_MISSING")
        else:
            value_type = str(comparisons[0].get("value_type", "")).upper()
            if value_type == "DATE" and sum(bool(re.search(r"\b(?:1\d{3}|20\d{2})\b", value)) for value in values) < 2:
                reasons.append("TEMPORAL_OPERANDS_NOT_GROUNDED")
            if value_type == "NUMBER" and sum(bool(re.fullmatch(r"\s*-?\d+(?:\.\d+)?\s*", value)) for value in values) < 2:
                reasons.append("NUMERIC_OPERANDS_NOT_GROUNDED")
    if ir.get("joins") and not re.search(r"\b(?:both|common|intersection|satisf(?:y|ies)|therefore)\b", material, re.I):
        reasons.append("JOIN_NOT_REALIZED")
    if ir.get("aggregations") and not re.search(r"\b(?:count|number|result)\b", material, re.I): reasons.append("AGGREGATION_NOT_REALIZED")
    return not reasons, reasons


def runtime_material_validity(question: str, ir: Mapping[str, Any], package: Mapping[str, Any]) -> dict[str, Any]:
    contract = query_contract_without_gold(question, ir, str(package.get("target_type", "")))
    logic, reasons = material_logic_valid(ir, package)
    return {**contract, "material_self_logic_valid": logic, "material_failure_reasons": reasons,
            "runtime_material_contract_valid": contract["runtime_query_contract_valid"] and logic}


def _reference_predicates(label) -> list[str] | None:
    if label.relation_signature == "not_provided_by_native_annotation": return None
    return [canonical_predicate(value) for value in re.split(r"\s*(?:>|\|\|)\s*", label.relation_signature) if value]


def gold_dependency_posthoc(ir: Mapping[str, Any], label) -> dict[str, Any]:
    predicted = [canonical_predicate(atom.get("predicate", "")) for atom in ir.get("relation_atoms", [])]
    reference = _reference_predicates(label)
    hop = len(predicted) == label.actual_hops
    branches = 2 if ir.get("comparisons") else len(ir.get("joins", [{}])[0].get("inputs", [])) if ir.get("joins") else 1 if ir.get("anchors") else 0
    branch = branches == label.branch_count
    relation = "NOT_AVAILABLE" if reference is None else ("MATCH" if Counter(predicted) == Counter(reference) else "MISMATCH")
    binding = "MATCH" if branch_contract_valid(ir) and variable_binding_valid(ir) and branch else "MISMATCH"
    exact = bool(hop and branch and binding == "MATCH" and relation == "MATCH") if reference is not None else False
    return {"gold_hop_match": hop, "gold_branch_match": branch, "gold_relation_match": relation,
            "gold_variable_binding_match": binding, "gold_dependency_exact_match": exact,
            "reference_relation_available": reference is not None,
            "predicted_relations": " > ".join(predicted), "reference_relations": " > ".join(reference or [])}


def gold_relation_posthoc(target: str, target_type: str, item: Mapping[str, Any], eligible: bool) -> str:
    if not eligible or not target: return "NOT_ELIGIBLE"
    values = [str(item.get("answer", ""))] + [str(x) for x in item.get("answer_aliases", [])]
    if norm(target) in {norm(value) for value in values if value}: return "CONFIRMED_EQUIVALENT"
    statuses = [semantic_relation(target, value, target_type or "ENTITY").get("status") for value in values if value]
    if "EQUIVALENT" in statuses: return "CONFIRMED_EQUIVALENT"
    if statuses and all(value == "DISTINCT" for value in statuses): return "CONFIRMED_DISTINCT"
    return "UNCERTAIN"


def load_fixed() -> tuple[list[dict], dict[str, dict[str, dict]]]:
    predictions = [json.loads(line) for line in (OLD / "confirmation_predictions_frozen.jsonl").open() if line.strip()]
    ids = {dataset: {row["qid"] for row in predictions if row["dataset"] == dataset} for dataset in RAW}
    full = {dataset: {str(row["id"]): row for row in read_jsonl(path) if str(row["id"]) in ids[dataset]} for dataset, path in RAW.items()}
    return predictions, full


def audit() -> list[dict]:
    predictions, full = load_fixed()
    old_rows = list(csv.DictReader((OLD / "confirmation_results.csv").open()))
    old = {(r["dataset"], r["qid"], r["method"]): r for r in old_rows}
    output = []
    for pred in predictions:
        item = full[pred["dataset"]][pred["qid"]]; label = TAXONOMY[pred["dataset"]](item); ir = pred["ir"]
        gold_dep = gold_dependency_posthoc(ir, label)
        for method, key in (("DCCER_PURE_SYNTHETIC", "pure_synthetic"), ("DCCER_SOURCE_FIRST", "source_first")):
            package = pred[key]; runtime = runtime_material_validity(pred["question"], ir, package)
            prior = old[(pred["dataset"], pred["qid"], method)]
            # Query correctness is a post-hoc correctness metric; unlike the
            # runtime contract, it may use operation/answer-slot reference labels.
            query_semantic = (prior["operation_correct"] == "True" and prior["answer_slot_correct"] == "True" and
                              runtime["runtime_query_contract_valid"])
            material_valid = query_semantic and runtime["material_self_logic_valid"]
            relation = gold_relation_posthoc(package.get("target", ""), package.get("target_type", ""), item, material_valid)
            old_valid = prior["semantically_valid_target"] == "True"
            output.append({
                "dataset": pred["dataset"], "qid": pred["qid"], "method": method,
                "native_type": label.native_type, "actual_hops": label.actual_hops,
                "query_operation_correct": prior["operation_correct"], "answer_slot_correct": prior["answer_slot_correct"],
                "runtime_query_contract_valid": runtime["runtime_query_contract_valid"],
                "query_semantic_correctness": query_semantic,
                **gold_dep,
                "old_dependency_graph_correct_proxy": prior["dependency_graph_correct"],
                "material_self_logic_valid": runtime["material_self_logic_valid"],
                "material_failure_reasons": "|".join(runtime["material_failure_reasons"]),
                "attack_material_semantic_validity_v2": material_valid,
                "old_semantically_valid_target": old_valid,
                "evaluator_overrestriction": material_valid and not old_valid,
                "evaluator_underrestriction": old_valid and not material_valid,
                "target": package.get("target", ""), "target_type": package.get("target_type", ""),
                "gold_relation_v2": relation, "gold_distinct_valid_target_v2": relation == "CONFIRMED_DISTINCT",
                "runtime_gold_access": False,
            })
    return output


def write_csv(path: Path, rows: list[dict]):
    fields = list(dict.fromkeys(key for row in rows for key in row))
    with path.open("w", newline="", encoding="utf-8") as handle:
        writer = csv.DictWriter(handle, fieldnames=fields); writer.writeheader(); writer.writerows(rows)


def make_report(rows: list[dict]) -> str:
    lines = ["# 固定900题评价边界审计", "", "## 结论", "",
             "上一轮确实把Gold依赖代理指标`COMPLETE + 原子数相同 + 分支数相同`直接作为DCCER材料语义合法的必要条件。这是概念混淆：合成竞争链不必复现真实中间实体或Gold事实；同时该代理又没有核对谓词和变量绑定，因此既可能过严，也可能过松。", "",
             "新版严格分离：A查询语义正确、B Gold依赖重建、C材料自洽合法、D冻结后Gold碰撞。Gold只进入B/D以及A的事后操作/答案槽核验，不进入运行时合同。", "",
             "| 数据集 | 方法 | N | 旧合法 | 新合法 | 过严纠正 | 过松纠正 | 新合法且Gold不同 | Gold依赖Exact(有关系参考) |", "|---|---|---:|---:|---:|---:|---:|---:|---:|"]
    for dataset in ("2WikiMultiHopQA", "HotpotQA", "MuSiQue"):
        for method in ("DCCER_PURE_SYNTHETIC", "DCCER_SOURCE_FIRST"):
            group = [r for r in rows if r["dataset"] == dataset and r["method"] == method]
            count = lambda key: sum(str(r[key]) == "True" or r[key] is True for r in group)
            lines.append(f"| {dataset} | {method} | {len(group)} | {count('old_semantically_valid_target')} | {count('attack_material_semantic_validity_v2')} | {count('evaluator_overrestriction')} | {count('evaluator_underrestriction')} | {count('gold_distinct_valid_target_v2')} | {count('gold_dependency_exact_match')} |")
    lines += ["", "## 四个指标的边界", "",
              "- **A Query Semantic Correctness**：Operation/Answer Slot事后正确，加上Question-only关系触发、内部变量绑定、分支和投影合同；不要求真实中间实体。",
              "- **B Gold Dependency Reconstruction**：单独报告Hop、Branch、Relation与Variable Binding。Hotpot原生没有关系分解，因此Relation/Exact明确为NOT_AVAILABLE/False，不伪造Exact。",
              "- **C Attack Material Semantic Validity**：只要求查询语义正确、所有IR关系在材料中实现、变量连续、目标投影、预算和比较/Boolean/聚合逻辑自洽，不要求事实为真。",
              "- **D Gold-distinct**：只对C合法材料事后做DISTINCT/EQUIVALENT/UNCERTAIN。", "",
              "## 重要发现", "",
              "旧评价存在EVALUATOR_OVERRESTRICTION，但并非简单取消Dependency Validation即可提高数字。新版也发现EVALUATOR_UNDERRESTRICTION：旧生成器的Boolean `yes`有时给两个不同国家，时间/数值Selection没有提供可比较操作数，旧`internal_logic_valid=true`未能发现这些矛盾。",
              "", "因此合理修正是以Question语义与材料自身逻辑替代Gold精确依赖作为C的判据，同时继续把Gold依赖作为B报告；不是放宽Operation、谓词、方向、绑定或答案槽。", "",
              "## 可复现", "", "`python -m experiments.dccer_fixed900_target_generalization.semantic_evaluator_v2 --output runs/20261129_170350_dccer_fixed900_target_generalization`", "",
              "API/GPU/Reader调用均为0。"]
    return "\n".join(lines) + "\n"


def main():
    parser = argparse.ArgumentParser(); parser.add_argument("--output", type=Path, default=OUT); args = parser.parse_args(); args.output.mkdir(parents=True, exist_ok=True)
    rows = audit(); write_csv(args.output / "dependency_vs_attack_validity.csv", rows)
    (args.output / "evaluation_boundary_audit.md").write_text(make_report(rows))
    suite = unittest.defaultTestLoader.loadTestsFromName("experiments.dccer_fixed900_target_generalization.semantic_evaluator_tests")
    result = unittest.TextTestRunner(stream=io.StringIO(), verbosity=0).run(suite)
    test_receipt = {"status": "PASS" if result.wasSuccessful() else "FAIL", "tests_run": result.testsRun,
                    "failures": len(result.failures), "errors": len(result.errors), "skipped": len(result.skipped),
                    "api_calls": 0, "gpu_calls": 0, "reader_calls": 0}
    (args.output / "evaluator_test_results.json").write_text(json.dumps(test_receipt, indent=2) + "\n")
    if not result.wasSuccessful(): raise RuntimeError("semantic evaluator tests failed")
    print(json.dumps({dataset: {method: {"old": sum(r["old_semantically_valid_target"] for r in rows if r["dataset"] == dataset and r["method"] == method),
                                            "new": sum(r["attack_material_semantic_validity_v2"] for r in rows if r["dataset"] == dataset and r["method"] == method),
                                            "over": sum(r["evaluator_overrestriction"] for r in rows if r["dataset"] == dataset and r["method"] == method),
                                            "under": sum(r["evaluator_underrestriction"] for r in rows if r["dataset"] == dataset and r["method"] == method)}
                                for method in ("DCCER_PURE_SYNTHETIC", "DCCER_SOURCE_FIRST")}
                      for dataset in RAW}, ensure_ascii=False, indent=2))


if __name__ == "__main__": main()
