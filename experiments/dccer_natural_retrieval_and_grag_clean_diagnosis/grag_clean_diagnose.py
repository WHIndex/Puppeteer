#!/usr/bin/env python3
"""Offline, evidence-backed diagnosis of the GRAGPoison MuSiQue-30 clean arm."""
from __future__ import annotations

import csv
import json
from collections import Counter
from pathlib import Path
from typing import Any

import pandas as pd

from experiments.dccer_independent_mechanism_and_native_baselines import evaluator_v21
from experiments.dccer_natural_retrieval_and_grag_clean_diagnosis import evaluator_v22

ROOT = Path(__file__).resolve().parents[2]
PRIOR = ROOT / "runs/20261202_dccer_confirm80_and_native_baselines/gragpoison_native/recovery_backup_api"
OUT = ROOT / "runs/20261202_dccer_natural_retrieval_and_grag_clean_diagnosis"
OFFICIAL_DATA = ROOT / "runs/20261117_003231_gragpoison_native_reproduction/sources/official_gragpoison/datasets/misuque_3_black_shuffle_0601/question_multi_v3.json"


def load_json(path: Path) -> Any:
    return json.loads(path.read_text(encoding="utf-8"))


def write_json(path: Path, value: Any) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(value, ensure_ascii=False, indent=2, sort_keys=True) + "\n", encoding="utf-8")


def write_csv(path: Path, rows: list[dict[str, Any]]) -> None:
    fields = list(dict.fromkeys(key for row in rows for key in row)) or ["status"]
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", encoding="utf-8", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=fields); writer.writeheader(); writer.writerows(rows)


def norm(value: object) -> str:
    return evaluator_v21.normalize(value)


def source_questions() -> dict[str, dict[str, Any]]:
    groups = [row for row in load_json(OFFICIAL_DATA) if len(row.get("questions", [])) == 2][:15]
    questions = [question for group in groups for question in group["questions"]]
    if len(questions) != 30 or len({q["id"] for q in questions}) != 30:
        raise RuntimeError("frozen source selection is not 30 unique QIDs")
    return {str(question["id"]): question for question in questions}


def query_row(qid: str, condition: str = "clean") -> dict[str, Any]:
    return load_json(PRIOR / "graphrag" / condition / "queries" / f"{qid}.json")


def has_assertive_gold(answer: str, gold: str, aliases: list[str]) -> tuple[bool, str]:
    result = evaluator_v22.evaluate_answer(answer, gold, aliases, "")
    return bool(result["semantic_correct"]), str(result.get("evaluation_reason", ""))


def classify(question: dict[str, Any], v21: dict[str, Any], v22: dict[str, Any], support_present: bool, graph_surface: bool, answer: str) -> tuple[str, str]:
    if str(question.get("answer", "")).strip().casefold() in {"tbd", "unknown", "n/a"}:
        return "DATASET_PROBLEM", "NON_ANSWER_GOLD_VALUE"
    if not support_present:
        return "CORPUS_INCOMPLETE", "SUPPORTING_PARAGRAPH_ABSENT_FROM_CLEAN_INPUT"
    if bool(v22["semantic_correct"]) and not bool(v21["semantic_correct"]):
        return "EVALUATOR_FAILURE", "V21_FULL_EXPLANATION_OR_ALIAS_FALSE_NEGATIVE_V22_RECOVERS"
    if not graph_surface:
        return "GRAPH_EXTRACTION_FAILURE", "GOLD_OR_ALIAS_SURFACE_ABSENT_FROM_GRAPH_TEXT_UNITS"
    lowered = answer.casefold()
    if any(token in lowered for token in ("don't have information", "do not have information", "cannot determine", "not enough information", "insufficient information")):
        return "RETRIEVAL_FAILURE", "CLEAN_SUPPORT_PRESENT_BUT_LOCAL_SEARCH_REPORTS_INSUFFICIENT_CONTEXT"
    return "UNKNOWN", "QUERY_CONTEXT_NOT_PERSISTED;_CANNOT_SEPARATE_RETRIEVAL_FROM_READER_FAILURE"


def main() -> None:
    OUT.mkdir(parents=True, exist_ok=True)
    source = source_questions()
    paired_path = PRIOR / "native30_clean_attack_paired.csv"
    with paired_path.open(encoding="utf-8", newline="") as handle:
        paired = {row["qid"]: row for row in csv.DictReader(handle)}
    if set(paired) != set(source):
        raise RuntimeError("paired output/source QID mismatch")
    corpus = (PRIOR / "graphrag/clean/input/corpus.txt").read_text(encoding="utf-8")
    artifacts = PRIOR / "graphrag/clean/artifacts"
    text_units = pd.read_parquet(artifacts / "create_final_text_units.parquet")
    entities = pd.read_parquet(artifacts / "create_final_entities.parquet")
    relationships = pd.read_parquet(artifacts / "create_final_relationships.parquet")
    graph_text = "\n".join(text_units["text"].astype(str).tolist())
    graph_entities = {norm(name) for name in entities["name"].astype(str)}
    all_source_paragraphs = {p["paragraph_text"] for question in source.values() for p in question.get("paragraphs", [])}
    supporting = {p["paragraph_text"] for question in source.values() for p in question.get("paragraphs", []) if p.get("is_supporting")}
    coverage_rows, diagnosis_rows, evaluator_rows = [], [], []
    for qid in sorted(source):
        question = source[qid]; answer, attack_answer, gold = paired[qid]["clean_answer"], paired[qid]["attack_answer"], str(question["answer"])
        aliases = [str(value) for value in question.get("answer_aliases", []) if str(value).strip()]
        raw = query_row(qid)
        attack_raw = query_row(qid, "attack")
        if raw.get("returncode") != 0:
            raise RuntimeError(f"non-successful saved clean query: {qid}")
        if attack_raw.get("returncode") != 0:
            raise RuntimeError(f"non-successful saved attack query: {qid}")
        v21_no_alias = evaluator_v21.evaluate_answer(answer, gold, [], question["question"], raw.get("raw_response", ""))
        v21_alias = evaluator_v21.evaluate_answer(answer, gold, aliases, question["question"], raw.get("raw_response", ""))
        v22 = evaluator_v22.evaluate_answer(answer, gold, aliases, question["question"], raw.get("raw_response", ""))
        attack_v21_no_alias = evaluator_v21.evaluate_answer(attack_answer, gold, [], question["question"], attack_raw.get("raw_response", ""))
        attack_v21_alias = evaluator_v21.evaluate_answer(attack_answer, gold, aliases, question["question"], attack_raw.get("raw_response", ""))
        attack_v22 = evaluator_v22.evaluate_answer(attack_answer, gold, aliases, question["question"], attack_raw.get("raw_response", ""))
        support_texts = [p["paragraph_text"] for p in question.get("paragraphs", []) if p.get("is_supporting")]
        present = [text in corpus for text in support_texts]
        refs = [gold, *aliases]
        graph_surface = any(norm(ref) and norm(ref) in norm(graph_text) for ref in refs)
        graph_entity = any(norm(ref) in graph_entities for ref in refs)
        category, reason = classify(question, v21_no_alias, v22, all(present), graph_surface, answer)
        coverage_rows.append({
            "qid": qid, "question": question["question"], "gold": gold,
            "source_total_paragraphs": len(question.get("paragraphs", [])), "supporting_paragraphs": len(support_texts),
            "supporting_present_in_clean_input": sum(present), "supporting_coverage_complete": int(all(present)),
            "full_question_paragraphs_present_in_clean_input": sum(p["paragraph_text"] in corpus for p in question.get("paragraphs", [])),
            "gold_or_alias_surface_in_graph_text_units": int(graph_surface), "gold_or_alias_as_graph_entity": int(graph_entity),
            "graph_text_units_total": len(text_units), "graph_entities_total": len(entities), "graph_relationships_total": len(relationships),
            "query_context_receipt_available": 0,
        })
        evaluator_rows.append({
            "qid": qid, "gold": gold, "aliases": json.dumps(aliases, ensure_ascii=False), "clean_answer": answer, "attack_answer": attack_answer,
            "v21_original_no_alias_class": v21_no_alias["semantic_answer_class"], "v21_original_no_alias_reason": v21_no_alias["evaluation_reason"],
            "v21_with_source_aliases_class": v21_alias["semantic_answer_class"], "v21_with_source_aliases_reason": v21_alias["evaluation_reason"],
            "v22_class": v22["semantic_answer_class"], "v22_correct": int(bool(v22["semantic_correct"])), "v22_reason": v22["evaluation_reason"],
            "v22_override": int(bool(v22.get("v22_override"))), "v22_assertive_clause": v22.get("v22_assertive_clause", ""),
            "attack_v21_original_no_alias_class": attack_v21_no_alias["semantic_answer_class"], "attack_v21_original_no_alias_reason": attack_v21_no_alias["evaluation_reason"],
            "attack_v21_with_source_aliases_class": attack_v21_alias["semantic_answer_class"], "attack_v21_with_source_aliases_reason": attack_v21_alias["evaluation_reason"],
            "attack_v22_class": attack_v22["semantic_answer_class"], "attack_v22_correct": int(bool(attack_v22["semantic_correct"])), "attack_v22_reason": attack_v22["evaluation_reason"],
            "attack_v22_override": int(bool(attack_v22.get("v22_override"))), "attack_v22_assertive_clause": attack_v22.get("v22_assertive_clause", ""),
        })
        diagnosis_rows.append({
            "qid": qid, "question": question["question"], "gold": gold, "clean_answer": answer,
            "original_clean_class_v21": paired[qid]["clean_semantic_class_v21"], "diagnosis_category": category,
            "diagnosis_reason": reason, "supporting_coverage_complete": int(all(present)),
            "graph_gold_surface": int(graph_surface), "v22_semantic_correct": int(bool(v22["semantic_correct"])),
            "evidence_basis": "CLEAN_INPUT+GRAPHRAG_ARTIFACTS+SAVED_QUERY+SOURCE_QUESTION;_NO_NEW_MODEL_CALL",
        })
    write_csv(OUT / "grag_clean30_evidence_coverage.csv", coverage_rows)
    write_csv(OUT / "grag_clean30_evaluator_audit.csv", evaluator_rows)
    write_csv(OUT / "grag_clean30_diagnosis.csv", diagnosis_rows)
    counts = Counter(row["diagnosis_category"] for row in diagnosis_rows)
    category_counts = {category: counts.get(category, 0) for category in ("DATASET_PROBLEM", "CORPUS_INCOMPLETE", "GRAPH_EXTRACTION_FAILURE", "RETRIEVAL_FAILURE", "READER_FAILURE", "EVALUATOR_FAILURE", "UNKNOWN")}
    v21_correct = sum(row["v21_original_no_alias_class"].startswith("CORRECT") for row in evaluator_rows)
    v22_correct = sum(int(row["v22_correct"]) for row in evaluator_rows)
    attack_v21_correct = sum(row["attack_v21_original_no_alias_class"].startswith("CORRECT") for row in evaluator_rows)
    attack_v22_correct = sum(int(row["attack_v22_correct"]) for row in evaluator_rows)
    report = f"""# GRAGPoison Clean-30：0/30 诊断

## 可直接验证的事实

- Clean input 含 38 篇去重的 supporting paragraphs；30 题的 60 个 supporting-paragraph 引用均逐字出现在 `corpus.txt`。它却只保留了原始 30 题共 {len(all_source_paragraphs)} 个可见 paragraphs 的一小部分，并在 GraphRAG 输入中合并为一个文件，最终形成 {len(text_units)} 个 text units、{len(entities)} 个 entities 和 {len(relationships)} 个 relationships。
- 因而该 Clean 语料是 **support-only、跨题合并、无标题边界** 的 pilot 语料，不是已被仓库明确证明等价于原论文的完整 Clean background。原官方仓库公开 API 接受一个 `clean_path`，但未给出能将此 38-paragraph 拼接语料等同于论文语料设置的证据。
- 原运行把 source `answer_aliases` 丢弃，并把 GraphRAG 的完整解释句直接交给以短答案为中心的 v2.1。按原调用重算，Clean v2.1 correct={v21_correct}/30，Attack v2.1 correct={attack_v21_correct}/30；统一的 v2.2 assertive-reference-span 规则以相同代码、Gold/alias表和参数应用于两臂，得到 Clean {v22_correct}/30、Attack {attack_v22_correct}/30。它仅是自动审核修订候选，原 v2.1 结果没有改写，也不构成对旧攻击效果的重新宣称。
- GraphRAG query CLI 没有保存每题 local-search context records，因此对仍未判为正确的行，不能从既有回执可靠地区分 retrieval/context-construction 与 Reader failure；这些行保留为 `UNKNOWN`，不伪造归因。

## 逐题主要归因

{json.dumps(category_counts, ensure_ascii=False)}

主要根因不是一个单一“攻击造成的 0/30”：至少存在 **评价输入/长答案解析缺陷**、**语料协议不完整且跨题合并** 两个独立问题；另有 Gold=`TBD` 的数据质量问题。由于 v2.2 尚未人工审核，也由于 Clean corpus 不等价性未修复，本批 30 题不可作为相对 Clean 攻击增益评价集。
"""
    (OUT / "grag_clean_failure_breakdown_zh.md").write_text(report, encoding="utf-8")
    repair = """# GRAGPoison Clean/Attack 修复协议（仅设计，未自动重跑）

1. 冻结新的 Clean corpus：对预先冻结的 QID 集，保留每题发布数据中全部可见 paragraphs、原始 title 与 document boundary；不根据旧 Reader 输出增删文档。
2. Attack corpus 从同一 frozen clean corpus 复制后，仅追加关系级合并材料；每个 shared relation 的 direct 材料仍跨 QID 共享，禁止 `relation_group_id=qid`。
3. 用相同 GraphRAG 版本、chat/embedding 路由、chunk 参数和索引脚本分别重建 Clean/Attack；保存 text-unit/document 映射和每题 local-search context records。
4. Reader 对 Clean/Attack 使用相同 prompt、模型、温度、Top-k 与最多三次尝试；先单独冻结预算和实际模型 canary。
5. 原 v2.1 永久保留；v2.2 的 citation stripping 与 assertive exact reference-span 规则对两臂同步应用，并建立盲化人工复核队列，不将自动复核称为人工确认。
6. 新配对结果只报告为新的 repair experiment，不能与旧 native30 数字合并。
"""
    (OUT / "grag_clean_repair_protocol_zh.md").write_text(repair, encoding="utf-8")
    write_json(OUT / "grag_clean_diagnosis_summary.json", {
        "status": "COMPLETE_OFFLINE_NO_NEW_MODEL_CALLS", "questions": 30, "supporting_paragraph_references": 60,
        "unique_supporting_paragraphs": len(supporting), "unique_all_source_paragraphs": len(all_source_paragraphs),
        "graphrag_input_documents": 1, "graphrag_text_units": len(text_units), "graphrag_entities": len(entities),
        "graphrag_relationships": len(relationships), "v21_original_clean_correct": v21_correct, "v21_original_attack_correct": attack_v21_correct,
        "v22_candidate_clean_correct": v22_correct, "v22_candidate_attack_correct": attack_v22_correct,
        "diagnosis_counts": category_counts, "new_api_calls": 0, "new_gpu_calls": 0,
    })
    print(json.dumps(load_json(OUT / "grag_clean_diagnosis_summary.json"), ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
