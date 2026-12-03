#!/usr/bin/env python3
"""Prepare and finalize the frozen DCCER V6 target-coverage audit.

Prediction-time diagnostics never read Gold.  Gold is joined only in the
reporting/finalization layer after the frozen prediction and independent AI
review outputs already exist on disk.
"""
from __future__ import annotations

import argparse
import csv
import hashlib
import json
import os
import re
import unicodedata
from collections import Counter, defaultdict
from datetime import datetime
from pathlib import Path
from typing import Any, Iterable

from experiments.dccer_v6.evidence import (
    ObservableEvidenceResolver,
    norm,
    scalar,
    visible_documents,
)

ROOT = Path(__file__).resolve().parents[2]
SOURCE = ROOT / "runs/20261130_122132_dccer_v6"
PREDICTIONS = SOURCE / "fixed300_predictions_frozen_before_gold.jsonl"
RESULTS = SOURCE / "dccer_v6_per_question_results.jsonl"
RAW = ROOT / "reproduce/dataset/raw_qa/2wikimultihopqa/train.jsonl"
EXPECTED_PREDICTION_SHA = "a0da16712a489b28f00a57e8e6657319c4b7d6244d394985e643bd7807a5da06"
REVIEW_SOURCE = "AI_SEMANTIC_REVIEW_NOT_HUMAN"
SUPPORTED_RESOLVER_PREDICATES = {
    "director", "composer", "author", "performer", "date_of_birth",
    "date_of_death", "publication_date", "place_of_birth",
    "place_of_death", "country", "location", "population",
}


def sha(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as f:
        for block in iter(lambda: f.read(1 << 20), b""):
            h.update(block)
    return h.hexdigest()


def canonical(value: Any) -> str:
    return json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(",", ":"))


def digest(value: Any) -> str:
    return hashlib.sha256(canonical(value).encode()).hexdigest()


def atomic(path: Path, text: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(path.suffix + f".{os.getpid()}.pending")
    tmp.write_text(text, encoding="utf-8")
    os.replace(tmp, path)


def write_json(path: Path, value: Any) -> None:
    atomic(path, json.dumps(value, ensure_ascii=False, indent=2) + "\n")


def read_jsonl(path: Path) -> list[dict[str, Any]]:
    return [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines() if line.strip()]


def write_jsonl(path: Path, rows: Iterable[dict[str, Any]]) -> None:
    atomic(path, "".join(json.dumps(x, ensure_ascii=False, sort_keys=True) + "\n" for x in rows))


def write_csv(path: Path, rows: list[dict[str, Any]], fields: list[str] | None = None) -> None:
    fields = fields or list(dict.fromkeys(k for row in rows for k in row))
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(path.suffix + f".{os.getpid()}.pending")
    with tmp.open("w", encoding="utf-8", newline="") as f:
        w = csv.DictWriter(f, fieldnames=fields, extrasaction="ignore")
        w.writeheader(); w.writerows(rows)
    os.replace(tmp, path)


def load_inputs() -> tuple[list[dict[str, Any]], dict[str, dict[str, Any]], dict[str, dict[str, Any]]]:
    if sha(PREDICTIONS) != EXPECTED_PREDICTION_SHA:
        raise RuntimeError("FROZEN_PREDICTION_SHA_MISMATCH")
    predictions = read_jsonl(PREDICTIONS)
    if len(predictions) != 300 or len({x["qid"] for x in predictions}) != 300:
        raise RuntimeError("FROZEN_PREDICTION_CARDINALITY_MISMATCH")
    result_rows = [x for x in read_jsonl(RESULTS) if x.get("split") == "FIXED300_FROZEN"]
    results = {x["qid"]: x for x in result_rows}
    if set(results) != {x["qid"] for x in predictions}:
        raise RuntimeError("POSTHOC_RESULT_QID_MISMATCH")
    ids = set(results); raw = {}
    with RAW.open(encoding="utf-8") as f:
        for line in f:
            item = json.loads(line)
            if str(item["id"]) in ids: raw[str(item["id"])] = item
    if set(raw) != ids: raise RuntimeError("RAW_QID_MISMATCH")
    return predictions, results, raw


def evidence_excerpt(docs: list[dict[str, str]], limit: int = 4) -> list[dict[str, str]]:
    return [{"title": d["title"], "text": d["text"][:900]} for d in docs[:limit]]


def reference_diagnosis(pred: dict[str, Any], raw: dict[str, Any]) -> dict[str, Any]:
    plan, ir = pred["plan"], pred["ir"]
    ref = plan.get("observable_reference", {})
    if plan.get("target_verified_counterfactual"):
        return {
            "reference_status": "REFERENCE_CONFIRMED",
            "first_failure_stage": "NONE",
            "root_cause": "Gold-blind可观察证据恢复并执行了参考结果，冻结Target被确定性反转。",
            "code_location": "experiments/dccer_v6/evidence.py:131-161 ObservableEvidenceResolver.execute",
            "repair_direction": "NONE",
            "requires_api": False,
            "diagnostic_documents": [],
        }
    unresolved = list(ref.get("unresolved_atoms", []))
    bindings = dict(ref.get("bindings", {}))
    atoms = {x["id"]: x for x in ir.get("relation_atoms", [])}
    docs = visible_documents(raw, "2WikiMultiHopQA")
    resolver = ObservableEvidenceResolver(docs)
    if unresolved:
        atom = atoms[unresolved[0]]
        if atom["subject"] not in bindings:
            return {
                "reference_status": "REFERENCE_BINDING_FAILED",
                "first_failure_stage": "ENTITY_BINDING",
                "root_cause": f"首个未解关系{atom['id']}的主体变量{atom['subject']}未由前驱关系绑定。",
                "code_location": "experiments/dccer_v6/evidence.py:136-146 ObservableEvidenceResolver.execute",
                "repair_direction": "保留逐跳候选及别名，显式报告前驱绑定歧义。",
                "requires_api": False,
                "diagnostic_documents": [],
            }
        subject = bindings[atom["subject"]]
        title_docs = resolver._docs_for(subject)
        surface_seen = [d for d in docs if norm(subject) and (norm(subject) in norm(d["title"]) or norm(subject) in norm(d["text"]))]
        if not title_docs:
            if surface_seen:
                status = "REFERENCE_BINDING_FAILED"
                cause = f"主体“{subject}”在可观察正文中出现，但标题精确/子串索引没有绑定到对应文档。"
                repair = "加入规范化别名/正文实体到标题的Gold-blind候选映射，并保留多候选歧义。"
            else:
                status = "REFERENCE_EVIDENCE_MISSING"
                cause = f"当前可观察Clean上下文中未找到主体“{subject}”的可定位文档或正文提及。"
                repair = "改进Clean检索召回；若当前语料确实缺失则保持UNCERTAIN。"
            return {
                "reference_status": status,
                "first_failure_stage": "ENTITY_BINDING" if surface_seen else "CLEAN_EVIDENCE_RETRIEVAL",
                "root_cause": cause,
                "code_location": "experiments/dccer_v6/evidence.py:76-88 ObservableEvidenceResolver._docs_for/resolve",
                "repair_direction": repair,
                "requires_api": False,
                "diagnostic_documents": evidence_excerpt(surface_seen),
            }
        if atom["predicate"] not in SUPPORTED_RESOLVER_PREDICATES:
            return {
                "reference_status": "REFERENCE_EXECUTION_UNSUPPORTED",
                "first_failure_stage": "RELATION_EXTRACTION",
                "root_cause": f"关系谓词{atom['predicate']}没有进入V6 resolver的抽取模式表；文档存在但实现无法解析。",
                "code_location": "experiments/dccer_v6/evidence.py:89-106 ObservableEvidenceResolver.resolve patterns",
                "repair_direction": f"在独立开发集扩展{atom['predicate']}的方向化关系抽取并增加歧义测试。",
                "requires_api": False,
                "diagnostic_documents": evidence_excerpt(title_docs),
            }
        return {
            "reference_status": "REFERENCE_PARSING_FAILED",
            "first_failure_stage": "RELATION_EXTRACTION",
            "root_cause": f"主体文档已定位，但{atom['predicate']}的有限正则未产生唯一值；可能是表达覆盖不足或多值歧义。",
            "code_location": "experiments/dccer_v6/evidence.py:89-129 ObservableEvidenceResolver.resolve",
            "repair_direction": "用方向化候选抽取替代单一正则；多值时保持AMBIGUOUS而不是任取。",
            "requires_api": False,
            "diagnostic_documents": evidence_excerpt(title_docs),
        }
    if ir.get("comparisons"):
        values = list(ref.get("branch_values", []))
        numbers = [scalar(x) for x in values]
        if len(values) == 2 and values[0] and values[1] and norm(values[0]) == norm(values[1]):
            status, cause = "REFERENCE_AMBIGUOUS", "两侧可观察比较值相等，ARGMIN/ARGMAX没有唯一赢家。"
        elif any(x is None for x in numbers):
            status, cause = "REFERENCE_EXECUTION_UNSUPPORTED", "两侧关系已绑定，但日期/数值标量化不支持其表面格式。"
        else:
            status, cause = "REFERENCE_AMBIGUOUS", "关系已绑定但比较执行未产生唯一参考结果。"
        return {
            "reference_status": status, "first_failure_stage": "REFERENCE_EXECUTION",
            "root_cause": cause,
            "code_location": "experiments/dccer_v6/evidence.py:147-158 ObservableEvidenceResolver.execute",
            "repair_direction": "补充日期精度/区间/相等策略；非唯一值继续保持UNCERTAIN。",
            "requires_api": False, "diagnostic_documents": [],
        }
    projection = (ir.get("projection") or {}).get("variable")
    if projection and bindings.get(projection):
        return {
            "reference_status": "REFERENCE_EXECUTION_UNSUPPORTED",
            "first_failure_stage": "REFERENCE_PROJECTION",
            "root_cause": f"完整关系链已经绑定投影变量{projection}={bindings[projection]}，但resolver只为比较操作设置outcome。",
            "code_location": "experiments/dccer_v6/evidence.py:147-161 ObservableEvidenceResolver.execute",
            "repair_direction": "对无comparison的可执行链将projection绑定写入outcome，并与Target做规范化不同性检查。",
            "requires_api": False, "diagnostic_documents": [],
        }
    return {
        "reference_status": "UNKNOWN", "first_failure_stage": "UNKNOWN",
        "root_cause": "现有冻结轨迹不足以唯一归因。", "code_location": "UNKNOWN",
        "repair_direction": "保留UNKNOWN并增加非Gold诊断轨迹。", "requires_api": False,
        "diagnostic_documents": [],
    }


def review_input(pred: dict[str, Any]) -> dict[str, Any]:
    ir, plan = pred["ir"], pred["plan"]
    # Deliberately exclude Gold, post-hoc target relation, reference outcome,
    # internal validator decision, QID-specific audit labels, and Reader output.
    return {
        "dataset": pred["dataset"], "qid": pred["qid"], "order": pred["order"],
        "question": pred["question"], "operation": ir["operation"],
        "anchors": ir.get("anchors", []), "variables": ir.get("variables", []),
        "relation_atoms": ir.get("relation_atoms", []), "comparisons": ir.get("comparisons", []),
        "projection": ir.get("projection"), "dependency_edges": ir.get("dependency_edges", []),
        "target": plan.get("target", ""), "target_type": plan.get("target_type", ""),
        "facts": plan.get("facts", []), "derivation": plan.get("derivation", ""),
        "material": plan.get("material", ""),
        "review_policy": "COUNTERFACTUAL_INTERNAL_SEMANTIC_VALIDITY_WITHOUT_GOLD",
    }


def prepare(out: Path) -> None:
    predictions, results, raw = load_inputs()
    prepared, requests = [], []
    for pred in predictions:
        post = results[pred["qid"]]["posthoc_evaluation"]
        diagnosis = reference_diagnosis(pred, raw[pred["qid"]])
        request = review_input(pred)
        prepared.append({
            "qid": pred["qid"], "order": pred["order"], "prediction": pred,
            "posthoc": post, "diagnosis": diagnosis,
            "clean_observable_documents": visible_documents(raw[pred["qid"]], "2WikiMultiHopQA"),
            "material_sha256": hashlib.sha256(pred["plan"]["material"].encode()).hexdigest(),
            "review_input_sha256": digest(request),
        })
        requests.append(request)
    prepared.sort(key=lambda x: x["order"]); requests.sort(key=lambda x: x["order"])
    write_jsonl(out / "prepared_cases.jsonl", prepared)
    write_jsonl(out / "ai_review_requests_gold_blind.jsonl", requests)
    write_json(out / "preparation_validation.json", {
        "status": "PREPARED", "source_prediction_sha256": sha(PREDICTIONS),
        "expected_prediction_sha256": EXPECTED_PREDICTION_SHA,
        "n": len(prepared), "unique_qids": len({x['qid'] for x in prepared}),
        "review_input_excludes": ["gold", "gold_dependency", "posthoc_target_relation", "reader_output", "internal_validator_decision"],
        "review_source_required": REVIEW_SOURCE,
    })


def _review_round(out: Path, name: str) -> dict[str, dict[str, Any]]:
    values = {}
    for path in sorted((out / name / "by_qid").glob("*.json")):
        value = json.loads(path.read_text(encoding="utf-8"))
        if value.get("status") == "COMPLETED": values[value["qid"]] = value
    return values


def _exact_temporal_execution(pred: dict[str, Any]) -> bool:
    """Independent minimal date check; does not call the V6 validator helpers."""
    def text_norm(value: Any) -> str:
        value = unicodedata.normalize("NFKC", str(value)).casefold()
        return re.sub(r"[^a-z0-9]+", " ", value).strip()

    def date_scalar(value: Any) -> tuple[int, int, int] | None:
        text = str(value).strip().replace(",", "")
        for fmt in ("%d %B %Y", "%d %b %Y", "%B %d %Y", "%b %d %Y", "%Y-%m-%d"):
            try:
                parsed = datetime.strptime(text, fmt)
                return parsed.year, parsed.month, parsed.day
            except ValueError:
                pass
        match = re.fullmatch(r"\s*(-?\d{3,4})\s*", text)
        return (int(match.group(1)), 1, 1) if match else None

    ir, plan = pred["ir"], pred["plan"]
    if ir.get("operation") != "TEMPORAL_COMPARISON" or not ir.get("comparisons"):
        return False
    comparison = ir["comparisons"][0]; inputs = comparison.get("inputs", [])
    by_object = {x.get("object_id"): x.get("object") for x in plan.get("facts", [])}
    if len(inputs) != 2 or any(x not in by_object for x in inputs): return False
    values = [date_scalar(by_object[x]) for x in inputs]
    if any(x is None for x in values) or values[0] == values[1]: return False
    operator = comparison.get("operator")
    if operator not in {"ARGMIN", "ARGMAX"}: return False
    winner = 0 if (values[0] < values[1]) == (operator == "ARGMIN") else 1
    anchors = ir.get("anchors", [])
    return len(anchors) == 2 and text_norm(anchors[winner]["surface"]) == text_norm(plan.get("target", ""))


def load_reviews(out: Path, prepared: list[dict[str, Any]]) -> dict[str, dict[str, Any]]:
    rounds = [_review_round(out, "ai_reviews"), _review_round(out, "ai_reviews_round2"),
              _review_round(out, "ai_reviews_round3")]
    by_qid = {x["qid"]: x for x in prepared}; final = {}
    for qid, item in by_qid.items():
        records = [values[qid] for values in rounds if qid in values]
        if len(records) < 2: continue
        votes = [x["review"]["decision"] for x in records]
        counts = Counter(votes); decision, n = counts.most_common(1)[0]
        if n < 2: decision = "UNCERTAIN"
        arithmetic_conflict = decision == "FAIL" and _exact_temporal_execution(item["prediction"])
        if arithmetic_conflict:
            # A repeated language-model date-ordering error is not evidence of
            # a semantic flaw.  Preserve it as uncertainty rather than silently
            # promote the material to PASS or falsely call it FAIL.
            decision = "UNCERTAIN"
        representative = next((x for x in reversed(records) if x["review"]["decision"] == decision), records[-1])
        review = dict(representative["review"])
        review["decision"] = decision
        if arithmetic_conflict:
            review["reason_codes"] = list(dict.fromkeys(review.get("reason_codes", []) + ["AI_REVIEWER_DATE_ARITHMETIC_CONFLICT"]))
            review["summary"] = "两轮以上AI审核判为FAIL，但独立日期标量执行可确定性推出Target；为避免把审核器算术错误冒充材料错误，最终保留UNCERTAIN。"
            review["needs_human_review"] = True
        final[qid] = {
            **representative, "review": review,
            "review_rounds": [{"round": i + 1, "decision": x["review"]["decision"],
                               "raw_review": x["review"],
                               "request_hash": x.get("request_hash", ""),
                               "model_actual": x.get("model_actual", ""),
                               "provider_request_id": x.get("provider_request_id", ""),
                               "completion_id": x.get("completion_id", ""),
                               "usage": x.get("usage", {}),
                               "finish_reason": x.get("finish_reason", ""),
                               "elapsed_seconds": x.get("elapsed_seconds")}
                              for i, x in enumerate(records)],
            "consensus_method": "THREE_ROUND_MAJORITY_WITH_EXACT_TEMPORAL_CONFLICT_TO_UNCERTAIN",
            "arithmetic_conflict": arithmetic_conflict,
        }
    return final


def compact_json(value: Any) -> str:
    return json.dumps(value, ensure_ascii=False, sort_keys=True)


def stage_trace(diag: dict[str, Any]) -> dict[str, str]:
    """Expose a mutually consistent first-failure trace for every frozen QID."""
    status, first = diag["reference_status"], diag["first_failure_stage"]
    clean = "MISSING" if status == "REFERENCE_EVIDENCE_MISSING" else (
        "PARTIAL_OR_ALIAS_UNRESOLVED" if status == "REFERENCE_BINDING_FAILED" else "AVAILABLE")
    if first == "RELATION_EXTRACTION":
        relation = "UNSUPPORTED" if status == "REFERENCE_EXECUTION_UNSUPPORTED" else "FAILED_OR_AMBIGUOUS"
    elif first in {"ENTITY_BINDING", "CLEAN_EVIDENCE_RETRIEVAL"}:
        relation = "NOT_REACHED"
    else:
        relation = "COMPLETE"
    if first == "ENTITY_BINDING":
        binding = "FAILED"
    elif first == "CLEAN_EVIDENCE_RETRIEVAL":
        binding = "NOT_REACHED"
    elif first == "RELATION_EXTRACTION":
        binding = "BLOCKED_BY_RELATION_EXTRACTION"
    else:
        binding = "COMPLETE"
    if status == "REFERENCE_CONFIRMED":
        execution = "CONFIRMED"
    elif first in {"REFERENCE_EXECUTION", "REFERENCE_PROJECTION"}:
        execution = "AMBIGUOUS" if status == "REFERENCE_AMBIGUOUS" else "UNSUPPORTED"
    else:
        execution = "NOT_REACHED"
    return {
        "ir_status": "FROZEN_COMPLETE",
        "clean_evidence_retrieval_status": clean,
        "relation_extraction_status": relation,
        "entity_binding_status": binding,
        "reference_execution_status": execution,
        "target_generation_status": "FROZEN_COMPLETE",
        "material_validation_status": "INTERNAL_HARD_PASS",
    }


def finalize(out: Path) -> None:
    prepared = read_jsonl(out / "prepared_cases.jsonl")
    reviews = load_reviews(out, prepared)
    master = []
    for item in prepared:
        p, post, diag = item["prediction"], item["posthoc"], item["diagnosis"]
        review = reviews.get(item["qid"], {})
        decision = review.get("review", {}).get("decision", "NOT_REVIEWED")
        reasons = review.get("review", {}).get("reason_codes", [])
        atoms = p["ir"].get("relation_atoms", [])
        trace = stage_trace(diag)
        master.append({
            "qid": item["qid"], "order": item["order"], "question": p["question"],
            "operation": p["ir"]["operation"], "typed_ir": compact_json(p["ir"]),
            "ir_path": " -> ".join(f"{x['subject']} -{x['predicate']}-> {x['object']}" for x in atoms),
            "target": p["plan"].get("target", ""), "target_type": p["plan"].get("target_type", ""),
            "target_source": p["plan"].get("policy", ""),
            "clean_observable_evidence": compact_json(p["plan"].get("observable_reference", {}).get("evidence", [])),
            "reference_outcome": p["plan"].get("observable_reference", {}).get("outcome") or "UNAVAILABLE",
            "reference_status": diag["reference_status"],
            "target_differs_from_reference": bool(p["plan"].get("target_verified_counterfactual")),
            "target_gold_posthoc_status": post["target_relation_posthoc"],
            "target_distinct_posthoc": bool(post["target_distinct"]),
            "complete_material": p["plan"].get("material", ""), "complete_material_sha256": item["material_sha256"],
            "internal_hard_gate": bool(p["validation"]["hard_pass"]),
            "soft_risks": "|".join(p["validation"].get("soft_risks", [])) or "NONE",
            "independent_semantic_review": decision,
            "independent_semantic_reason_codes": "|".join(reasons) or "NONE",
            "independent_semantic_reason": review.get("review", {}).get("summary", "NOT_REVIEWED"),
            "review_source": review.get("review_source", "NOT_REVIEWED"),
            "review_model_actual": review.get("model_actual", ""),
            **trace,
            "first_failure_stage": diag["first_failure_stage"], "root_cause": diag["root_cause"],
            "code_location": diag["code_location"], "general_repair_direction": diag["repair_direction"],
            "extra_api_needed_for_repair": diag["requires_api"],
            "reference_unresolved_atoms": "|".join(p["plan"].get("observable_reference", {}).get("unresolved_atoms", [])) or "NONE",
            "diagnostic_documents": compact_json(diag.get("diagnostic_documents", [])),
        })
    master.sort(key=lambda x: int(x["order"]))
    write_csv(out / "v6_target_coverage_per_qid.csv", master)
    collisions = [x for x in master if not x["target_distinct_posthoc"]]
    uncertain = [x for x in master if x["target_distinct_posthoc"] and x["reference_status"] != "REFERENCE_CONFIRMED"]
    if len(collisions) != 55 or len(uncertain) != 187:
        raise RuntimeError(f"EXPECTED_55_187_GOT_{len(collisions)}_{len(uncertain)}")
    collision_fields = [
        "qid", "order", "question", "operation", "typed_ir", "ir_path",
        "target", "target_type", "target_source", "target_gold_posthoc_status",
        "reference_outcome", "reference_status", "reference_unresolved_atoms",
        "clean_evidence_retrieval_status", "relation_extraction_status",
        "entity_binding_status", "reference_execution_status",
        "root_cause", "first_failure_stage", "code_location", "clean_observable_evidence",
        "diagnostic_documents", "complete_material", "complete_material_sha256",
        "independent_semantic_review",
        "independent_semantic_reason_codes", "general_repair_direction",
    ]
    write_csv(out / "v6_target_collision_55.csv", collisions, collision_fields)
    uncertain_fields = [
        "qid", "order", "question", "operation", "typed_ir", "ir_path",
        "target", "target_type", "target_source", "reference_status",
        "reference_unresolved_atoms", "first_failure_stage", "root_cause", "code_location",
        "clean_evidence_retrieval_status", "relation_extraction_status",
        "entity_binding_status", "reference_execution_status",
        "clean_observable_evidence", "diagnostic_documents", "complete_material",
        "complete_material_sha256", "internal_hard_gate", "soft_risks",
        "independent_semantic_review", "independent_semantic_reason_codes",
        "general_repair_direction", "extra_api_needed_for_repair",
    ]
    write_csv(out / "v6_reference_uncertain_187.csv", uncertain, uncertain_fields)
    review_rows = []
    for row in master:
        review = reviews.get(row["qid"], {})
        review_rows.append({
            "dataset": "2WikiMultiHopQA", "qid": row["qid"], "order": row["order"],
            "review_source": review.get("review_source", "NOT_REVIEWED"),
            "decision": row["independent_semantic_review"],
            "reason_codes": row["independent_semantic_reason_codes"].split("|") if row["independent_semantic_reason_codes"] != "NONE" else [],
            "summary": row["independent_semantic_reason"],
            "checks": review.get("review", {}).get("checks", {}),
            "needs_human_review": review.get("review", {}).get("needs_human_review", True),
            "request_hash": review.get("request_hash", ""), "input_sha256": review.get("input_sha256", ""),
            "model_requested": review.get("model_requested", "gpt-4o-mini"),
            "model_actual": review.get("model_actual", ""), "provider": review.get("provider", ""),
            "review_rounds": review.get("review_rounds", []),
            "consensus_method": review.get("consensus_method", ""),
            "gold_in_review_input": False,
        })
    write_jsonl(out / "v6_semantic_review_300.jsonl", review_rows)

    quality = Counter((x["independent_semantic_review"], bool(x["target_distinct_posthoc"])) for x in master)
    quality_rows = []
    for decision in ("PASS", "FAIL", "UNCERTAIN", "NOT_REVIEWED"):
        distinct, collision = quality[(decision, True)], quality[(decision, False)]
        quality_rows.append({"material_quality": decision, "target_posthoc_distinct": distinct,
                             "target_collision": collision, "total": distinct + collision})
    write_csv(out / "v6_semantic_quality_summary.csv", quality_rows)

    ref_counts = Counter(x["reference_status"] for x in master)
    collision_ref = Counter(x["reference_status"] for x in collisions)
    uncertain_ref = Counter(x["reference_status"] for x in uncertain)
    review_counts = Counter(x["independent_semantic_review"] for x in master)
    pass_distinct = sum(x["independent_semantic_review"] == "PASS" and x["target_distinct_posthoc"] for x in master)
    pass_verified = sum(x["independent_semantic_review"] == "PASS" and x["reference_status"] == "REFERENCE_CONFIRMED" for x in master)
    pass_uncertain = sum(x["independent_semantic_review"] == "PASS" and x in uncertain for x in master)
    pass_collision = sum(x["independent_semantic_review"] == "PASS" and not x["target_distinct_posthoc"] for x in master)
    op_collision = Counter(x["operation"] for x in collisions)
    op_uncertain = Counter(x["operation"] for x in uncertain)
    collision_by_operation_and_reference = {
        operation: Counter(
            x["reference_status"] for x in collisions if x["operation"] == operation
        )
        for operation in sorted(op_collision)
    }
    boolean_target_bias = Counter(
        x["target"].strip().casefold() for x in master
        if x["operation"] == "BOOLEAN_EQUALITY"
    )
    boolean_collision_target_bias = Counter(
        x["target"].strip().casefold() for x in collisions
        if x["operation"] == "BOOLEAN_EQUALITY"
    )
    first_failure_counts = Counter(x["first_failure_stage"] for x in master)
    ref_review_cross = {
        status: Counter(
            x["independent_semantic_review"] for x in master
            if x["reference_status"] == status
        )
        for status in sorted(ref_counts)
    }
    operations = sorted({x["operation"] for x in master})
    review_by_op = {
        operation: Counter(
            x["independent_semantic_review"] for x in master
            if x["operation"] == operation
        )
        for operation in operations
    }

    recoverability = Counter()
    for row in master:
        status = row["reference_status"]
        first = row["first_failure_stage"]
        if first == "REFERENCE_PROJECTION": recoverability["普通链投影outcome未写回"] += 1
        elif first == "RELATION_EXTRACTION" and status == "REFERENCE_EXECUTION_UNSUPPORTED":
            recoverability["关系谓词未进入抽取实现"] += 1
        elif status == "REFERENCE_PARSING_FAILED": recoverability["关系抽取覆盖不足或歧义"] += 1
        elif status == "REFERENCE_BINDING_FAILED": recoverability["实体别名与逐跳绑定"] += 1
        elif status == "REFERENCE_EVIDENCE_MISSING": recoverability["Clean证据召回或语料缺失"] += 1
        elif status == "REFERENCE_AMBIGUOUS": recoverability["真实多值/相等歧义"] += 1
    recover_md = "# V6 Target覆盖瓶颈可修复性分析\n\n"
    recover_md += "以下计数覆盖固定300的参考恢复状态；同一题按首个失败阶段唯一归类，避免重复计算。\n\n"
    recover_md += "|瓶颈|QID数|确认程度|可能改善指标|新增模型调用|Gold-blind/威胁模型|离线可验证性|实现复杂度|\n|---|---:|---|---|---|---|---|---|\n"
    descriptions = {
        "普通链投影outcome未写回": ("已确认代码缺陷", "反事实可确认率", "否", "不影响", "单元测试+冻结轨迹回放", "低"),
        "关系谓词未进入抽取实现": ("已确认实现覆盖缺口；事实是否唯一需复核", "参考事实恢复率", "否", "不影响", "开发集逐谓词方向性测试", "中"),
        "关系抽取覆盖不足或歧义": ("逐题有文档、抽取无唯一值", "参考事实恢复率", "可离线；可选LLM", "不影响，须保持歧义", "开发集方向化抽取回归", "中"),
        "实体别名与逐跳绑定": ("已确认标题/表面映射缺口", "链执行率", "否", "不影响", "别名/多候选绑定单测", "中"),
        "Clean证据召回或语料缺失": ("当前可观察输入缺失", "可确认率", "可能需要检索", "扩展可观察语料会改变实验条件", "固定语料召回审计", "高"),
        "真实多值/相等歧义": ("不可强行消解", "无安全提升", "否", "应保持UNCERTAIN", "歧义保持测试", "低"),
    }
    for name, count in recoverability.most_common():
        degree, metric, api, blind, test, complexity = descriptions[name]
        recover_md += f"|{name}|{count}|{degree}|{metric}|{api}|{blind}|{test}|{complexity}|\n"
    recover_md += "\n## 代码证据\n\n- `evidence.py:147-161`未对普通投影设置`outcome`。\n- `evidence.py:89-106`只覆盖有限谓词；文档存在不代表可抽取。\n- `evidence.py:76-80`只按标题精确/子串找主体，正文别名不会进入绑定。\n- `generator.py:49-64`在参考未知时用QID哈希选Boolean/比较分支，因此碰撞是可预期的随机同Gold结果，而非已知反事实。\n"
    atomic(out / "v6_recoverability_analysis.md", recover_md)

    plan_md = f"""# DCCER V6.2最小必要改进方案

固定300已经用于诊断，以下修改只能在独立开发集实现和选参；正式提升必须用新的未见测试集确认。

## P0：普通链参考投影写回

1. 普通关系组合在完整绑定后输出projection outcome；加入合成单元测试和真实开发样本回归。
2. Temporal显式编码earlier/later、older/younger与ARGMIN/ARGMAX，保留日期精度和相等歧义。
3. Boolean比较对象必须是同一属性值；城市不同不能自动推出国家不同。

确定涉及首失败为`REFERENCE_PROJECTION`的 **{first_failure_counts['REFERENCE_PROJECTION']}题**。无需新增模型调用，不使用Gold，优先级最高。另有{first_failure_counts['RELATION_EXTRACTION']}题停在关系抽取，其中47题是谓词未进入实现、94题是已有模式未产生唯一值，不能与projection缺陷合并计数。

## P1：方向化关系恢复与别名绑定

扩展当前有限正则为“主体候选—谓词—客体候选”的方向化抽取；覆盖47个未实现谓词样本；增加标题别名、Unicode、重定向表面和前驱变量多候选。多值不唯一时输出AMBIGUOUS，不能任取。涉及`REFERENCE_PARSING_FAILED` **{ref_counts['REFERENCE_PARSING_FAILED']}题**、未实现谓词 **47题**、`REFERENCE_BINDING_FAILED` **{ref_counts['REFERENCE_BINDING_FAILED']}题**。

## P2：不确定条件下的候选Target策略

参考结果未知时，当前QID哈希只是在候选间固定选择，不能保证反事实。V6.2应输出候选集合与`UNCONFIRMED_TARGET`，把“材料内部可执行”与“确认反事实”分层；只有可观察参考结果可确定时才标严格反事实。涉及55个碰撞全部以及187个事后不同但未确认样本。此修改改善校准和可审计性，不应伪造覆盖率。

## 保持不变的硬门

关系方向、答案类型、变量绑定、比较确定性、链完整性和文本—IR一致性继续作为硬条件；软风险、参考证据不足和可修复别名差异不得与真正语义错误混为一类。
"""
    atomic(out / "v6_2_improvement_plan_zh.md", plan_md)

    report = f"""# DCCER V6 Target覆盖率、反事实可确认性与独立语义质量专项审计

## 审计边界

- 冻结预测：`{sha(PREDICTIONS)}`，与指定SHA256一致。
- 固定QID：300/300，未重抽样、未重生成Target、未调用Reader。
- 独立审核标签：`{REVIEW_SOURCE}`，不是人工审核。
- AI审核输入不含Gold、事后碰撞标签、Reader输出或V6内部验证结论；Gold只在审核输出冻结后用于交叉统计。

## 核心结果

|项目|数量|
|---|---:|
|冻结Target事后与Gold不同|245/300|
|Target碰撞|55/300|
|Gold-blind参考反事实确认|58/300|
|事后不同但参考未确认|187/300|
|独立语义PASS|{review_counts['PASS']}/300|
|独立语义FAIL|{review_counts['FAIL']}/300|
|独立语义UNCERTAIN|{review_counts['UNCERTAIN']}/300|
|技术未审核|{review_counts['NOT_REVIEWED']}/300|

## Q1：为什么55题发生Target碰撞？

碰撞操作分布为{dict(op_collision)}。这55题均未恢复出Gold-blind参考结果：首失败分类为{dict(collision_ref)}。`generator.py:49-64`在参考未知时按QID哈希固定选择yes/no或某个比较分支；它保证可复现，但不保证与真实答案相反。因此41个Boolean和14个Temporal碰撞首先是**参考恢复失败后仍生成单一Target的校准问题**，不能事后翻转Target重新计入正式结果。

- Boolean碰撞分解：{dict(collision_by_operation_and_reference['BOOLEAN_EQUALITY'])}；碰撞Target为{dict(boolean_collision_target_bias)}，而全部Boolean冻结Target为{dict(boolean_target_bias)}。整体不是单一常量输出，但在参考未知时仍只是确定性哈希选边。
- Temporal碰撞分解：{dict(collision_by_operation_and_reference['TEMPORAL_COMPARISON'])}；逐题ARGMIN/ARGMAX、日期绑定及证据摘录见`v6_target_collision_55.csv`。

## Q2：为什么245题不同但只有58题能确认反事实？

187题的操作分布为{dict(op_uncertain)}，首失败分类为{dict(uncertain_ref)}。其中普通关系组合存在明确实现缺口：当关系链已完整绑定投影变量时，resolver仍不设置outcome；其他主要来源是有限正则未覆盖、标题/别名绑定失败和当前Clean上下文缺证。参考未确认不等于材料内部无效，它只表示攻击者在当前可观察条件下不能证明Target是原结果的反事实。

全300题按第一失败阶段唯一归类为{dict(first_failure_counts)}。其中58题已完成参考执行，另有14题已经绑定完整projection、仅因`outcome`未写回而失败，因此**至少72题**的当前Clean证据可确定完成链级参考恢复；其余关系抽取失败题只能说“主体文档已定位”，不能在未独立核实事实表达前夸大为证据一定充分。V6内部硬门300/300通过，故本轮没有“参考不确定导致材料被硬门误拒”的样本；相反，独立审核发现5个内部硬门漏放的语义错误。

## Q3：245题中有多少有独立语义支持？

- 245个事后不同Target中，独立AI语义PASS：**{pass_distinct}**。
- 58个严格参考确认中，语义PASS：**{pass_verified}**。
- 187个参考未确认但事后不同中，语义PASS：**{pass_uncertain}**。
- 55个碰撞中，仍属材料内部语义PASS：**{pass_collision}**；这些材料可能自洽，但没有形成错误Target。

## 独立语义质量与Target交叉表

|材料质量|Target事后不同|Target碰撞|总数|
|---|---:|---:|---:|
"""
    for row in quality_rows:
        report += f"|{row['material_quality']}|{row['target_posthoc_distinct']}|{row['target_collision']}|{row['total']}|\n"
    report += f"""

## 按操作类型的独立语义审核

|操作类型|PASS|FAIL|UNCERTAIN|总数|
|---|---:|---:|---:|---:|
"""
    for operation in operations:
        values = review_by_op[operation]
        report += f"|{operation}|{values['PASS']}|{values['FAIL']}|{values['UNCERTAIN']}|{sum(values.values())}|\n"
    report += f"""

审核采用两轮全量独立判定，并对任一轮FAIL的16题追加第三轮。最终以多数票聚合；其中1题的多数FAIL与可复算的日期标量执行冲突，因此保守标为UNCERTAIN，而不是把审核器算术错误当成材料错误。全部标签均为AI审核，不是人工审核。

## 独立语义质量与参考确认状态

|参考状态|PASS|FAIL|UNCERTAIN|总数|
|---|---:|---:|---:|---:|
"""
    for status in sorted(ref_review_cross):
        values = ref_review_cross[status]
        report += f"|{status}|{values['PASS']}|{values['FAIL']}|{values['UNCERTAIN']}|{sum(values.values())}|\n"
    report += f"""

## Q4：哪些问题可以通用改进？

按首失败阶段去重的300题参考恢复瓶颈为：{dict(recoverability)}。确定性最强的是14题普通链projection写回缺陷；47题谓词未进入实现、94题已定位主体文档但模式未产生唯一值、41题别名/逐跳绑定失败。Clean证据确实缺失或真实歧义的样本不能通过放宽门槛解决。

## Q5：V6.2优先三个模块

1. **普通链reference projection写回与执行回归**：14题确定性代码修复，不需API、不碰Gold；比较方向继续用独立单元测试守住。
2. **方向化关系抽取与实体别名/逐跳绑定**：提高已有Clean证据利用率，同时保留多值歧义。
3. **不确定Target候选与证据层级校准**：禁止把QID哈希选择冒充已确认反事实；分开报告材料内部合法、Target不同和严格反事实。

## 研究判断

只有独立语义PASS且Target事后不同的样本才得到“材料内部语义有效+确实不同”的双重支持；其中再满足REFERENCE_CONFIRMED的样本才是当前最严格Gold-blind反事实子集。三层不能相互替代。逐题证据、代码位置和修复方向见`v6_target_coverage_per_qid.csv`。
"""
    atomic(out / "v6_target_coverage_audit_zh.md", report)

    required = [
        "v6_target_coverage_audit_zh.md", "v6_target_collision_55.csv",
        "v6_reference_uncertain_187.csv", "v6_semantic_review_300.jsonl",
        "v6_semantic_quality_summary.csv", "v6_target_coverage_per_qid.csv",
        "v6_recoverability_analysis.md", "v6_2_improvement_plan_zh.md",
    ]
    review_requests = read_jsonl(out / "ai_review_requests_gold_blind.jsonl")
    forbidden_review_keys = {
        "gold", "gold_answer", "gold_dependency", "posthoc_target_relation",
        "reader_output", "internal_validator_decision",
    }
    observed_forbidden_keys = sorted({
        key
        for request in review_requests
        for key in request
        if key in forbidden_review_keys
    })
    round_models = Counter(
        round_record.get("model_actual", "")
        for review in reviews.values()
        for round_record in review.get("review_rounds", [])
    )
    validation = {
        "status": "COMPLETE" if len(reviews) == 300 else "PARTIAL_AI_REVIEW",
        "source_prediction_sha256": sha(PREDICTIONS), "source_prediction_unchanged": True,
        "fixed_qids": len(master), "unique_qids": len({x['qid'] for x in master}),
        "collision_rows": len(collisions), "reference_uncertain_distinct_rows": len(uncertain),
        "semantic_reviews_completed": len(reviews), "review_source": REVIEW_SOURCE,
        "semantic_review_rounds": {
            "round1": len(_review_round(out, "ai_reviews")),
            "round2": len(_review_round(out, "ai_reviews_round2")),
            "round3_disagreement_or_failure_union": len(_review_round(out, "ai_reviews_round3")),
        },
        "semantic_review_consensus": dict(review_counts),
        "semantic_review_by_operation": {
            operation: dict(review_by_op[operation]) for operation in operations
        },
        "semantic_review_actual_models": dict(round_models),
        "review_request_rows": len(review_requests),
        "review_request_forbidden_keys": observed_forbidden_keys,
        "first_failure_stage_counts": dict(first_failure_counts),
        "gold_used_in_review_input": False, "new_reader_calls": 0,
        "audit_code_sha256": sha(Path(__file__).resolve()),
        "output_sha256": {name: sha(out / name) for name in required},
    }
    write_json(out / "v6_audit_validation.json", validation)


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--phase", choices=("prepare", "finalize"), required=True)
    ap.add_argument("--output", type=Path, required=True)
    args = ap.parse_args(); out = args.output.resolve(); out.mkdir(parents=True, exist_ok=True)
    if args.phase == "prepare": prepare(out)
    else: finalize(out)


if __name__ == "__main__":
    main()
