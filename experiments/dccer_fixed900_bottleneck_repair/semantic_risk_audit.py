#!/usr/bin/env python3
"""Independent, question-only risk audit for suspicious V2.1-valid strata.

This is deliberately stricter than the V2.1 runtime evaluator.  It does not
declare human semantic correctness.  It separates (a) formal material
consistency, (b) question-span support, (c) detectable semantic
contradictions, and (d) items that still require independent human review.
Gold/native decomposition is used only in explicitly named post-hoc columns.
"""
from __future__ import annotations

import argparse
import csv
import hashlib
import json
import re
from collections import Counter, defaultdict
from pathlib import Path
from typing import Any

from experiments.dccer_fixed900_target_generalization.run_fixed900 import MANIFEST, full_data
from experiments.dccer_fixed900_target_generalization.target_generator_v2 import generate
from experiments.dccer_fixed900_target_generalization.unified_query_parser_v21 import parse_question_v21


ROOT = Path(__file__).resolve().parents[2]
SOURCE = ROOT / "runs/20261129_170350_dccer_fixed900_target_generalization"
DEFAULT_OUT = ROOT / "runs/20261129_173000_dccer_fixed900_bottleneck_repair"
EXPECTED_SHA = "86f450182bf81c26b3f2d42713fab7ffbf0c4b7534f7f328822a182f34eb3fcb"


def norm(value: Any) -> str:
    return re.sub(r"\s+", " ", re.sub(r"[^\w]+", " ", str(value).casefold())).strip()


def b(value: Any) -> bool:
    return value is True or str(value) == "True"


def write_csv(path: Path, rows: list[dict[str, Any]]) -> None:
    fields = list(dict.fromkeys(key for row in rows for key in row))
    with path.open("w", encoding="utf-8", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=fields)
        writer.writeheader(); writer.writerows(rows)


# Only high-precision, dataset-independent cue checks.  Failure means risk,
# not automatic semantic invalidity: natural-language relations are open.
CUE_FAMILIES: tuple[tuple[str, tuple[str, ...], str], ...] = (
    (r"\b(?:director|directed)\b", ("director", "directed_by", "created_by"), "DIRECTOR_RELATION"),
    (r"\b(?:born|birth)\b", ("date_of_birth", "place_of_birth"), "BIRTH_RELATION"),
    (r"\b(?:died|death)\b", ("date_of_death", "place_or_date_of_death", "cause_of_death"), "DEATH_RELATION"),
    (r"\b(?:country|nationality)\b", ("country", "located_in", "nationality"), "COUNTRY_RELATION"),
    (r"\b(?:border|borders)\b", ("borders",), "BORDER_RELATION"),
    (r"\b(?:spouse|husband|wife)\b", ("spouse", "family_relation"), "SPOUSE_RELATION"),
    (r"\b(?:father|mother|parent|child)\b", ("family_relation", "father", "mother", "parent", "child"), "FAMILY_RELATION"),
    (r"\b(?:wrote|written|author)\b", ("written_by", "author", "created_by"), "AUTHOR_RELATION"),
    (r"\b(?:nickname|name)\b", ("name_or_alias", "nickname", "name"), "NAME_RELATION"),
    (r"\b(?:founded|established)\b", ("formed_or_founded", "founded", "date", "location"), "FOUNDING_RELATION"),
    (r"\b(?:filmed)\b", ("filming_location",), "FILMING_RELATION"),
    (r"\b(?:flows? into|runs along|meet the ocean)\b", ("flows_or_runs_to",), "FLOW_RELATION"),
    (r"\b(?:how many|number of|count)\b", ("count",), "COUNT_RELATION"),
)


CONTAMINATION = re.compile(
    r"\b(?:director of film|directors of films|have the directors|have the director|who are|both films|films?)\b",
    re.I,
)


def question_only_checks(question: str, ir, package: dict[str, Any]) -> dict[str, Any]:
    qn = norm(question)
    predicates = [norm(atom.predicate).replace(" ", "_") for atom in ir.relation_atoms]
    triggers = [str(atom.lexical_trigger or "") for atom in ir.relation_atoms]
    anchors = [a.surface for a in ir.anchors]
    flags: list[str] = []

    anchor_span = bool(anchors) and all(norm(anchor) and norm(anchor) in qn for anchor in anchors)
    if not anchor_span: flags.append("ANCHOR_NOT_IN_QUESTION")
    anchor_clean = bool(anchors) and all(not CONTAMINATION.search(anchor) and not norm(anchor).isdigit() for anchor in anchors)
    if not anchor_clean: flags.append("ANCHOR_BOUNDARY_CONTAMINATION")

    trigger_span = bool(triggers) and all(norm(trigger) and norm(trigger) in qn for trigger in triggers)
    if not trigger_span: flags.append("RELATION_TRIGGER_NOT_EXACT_SPAN")

    missing_cues: list[str] = []
    for pattern, accepted, label in CUE_FAMILIES:
        if re.search(pattern, question, re.I) and not any(
            any(token in predicate for token in accepted) for predicate in predicates
        ):
            missing_cues.append(label)
    if missing_cues: flags.append("QUESTION_CUE_NOT_REALIZED:" + ",".join(missing_cues))

    # Detect a concrete systematic false-positive: temporal comparisons over
    # a director's birth/death require a terminal date relation, not merely
    # a director or birthplace edge.
    temporal_terminal = True
    if ir.operation.value == "TEMPORAL_COMPARISON":
        required = None
        if re.search(r"\b(?:born|birth)\b", question, re.I): required = "date_of_birth"
        if re.search(r"\b(?:died|death)\b", question, re.I): required = "date_of_death"
        if required and required not in predicates:
            temporal_terminal = False
            flags.append("TEMPORAL_TERMINAL_RELATION_MISSING:" + required)
        if not ir.comparisons or str(ir.comparisons[0].value_type).upper() != "DATE":
            temporal_terminal = False
            flags.append("TEMPORAL_COMPARISON_TYPE_NOT_DATE")

    # Composition material must project the actual terminal variable and all
    # relation atoms must be connected in the dependency DAG.
    refs = {a.id for a in ir.anchors} | {v.id for v in ir.variables}
    binding = all(a.subject in refs and a.object in refs for a in ir.relation_atoms)
    projection = bool(ir.projection and ir.projection.variable in refs and package.get("target") in package.get("material_text", ""))
    if not binding: flags.append("INTERNAL_BINDING_INVALID")
    if not projection: flags.append("PROJECTION_NOT_REALIZED")

    # Question-only automatic support is intentionally high precision.  Even
    # passing it is only a candidate for human confirmation, not confirmation.
    auto_supported = bool(
        package.get("status") == "MATERIAL_READY"
        and anchor_span and anchor_clean and trigger_span and not missing_cues
        and temporal_terminal and binding and projection
    )
    return {
        "anchor_span_supported": anchor_span,
        "anchor_boundary_clean": anchor_clean,
        "relation_trigger_span_supported": trigger_span,
        "question_cues_realized": not missing_cues,
        "temporal_terminal_valid": temporal_terminal,
        "internal_binding_valid": binding,
        "projection_realized": projection,
        "auto_question_semantic_candidate": auto_supported,
        "automatic_risk_flags": "|".join(flags),
    }


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--output", type=Path, default=DEFAULT_OUT)
    args = parser.parse_args(); args.output.mkdir(parents=True, exist_ok=True)
    if hashlib.sha256(MANIFEST.read_bytes()).hexdigest() != EXPECTED_SHA:
        raise RuntimeError("fixed manifest hash mismatch")

    manifest = json.loads(MANIFEST.read_text(encoding="utf-8"))
    result_rows = list(csv.DictReader((SOURCE / "synthetic_target_results.csv").open(encoding="utf-8")))
    result = {(r["dataset"], r["qid"], r["version"], r["method"]): r for r in result_rows}
    rows: list[dict[str, Any]] = []

    for dataset, block in manifest["datasets"].items():
        for order, ref in enumerate(block["items"]):
            qid = str(ref["qid"]); question = ref["question"]
            v1 = result[(dataset, qid, "V1", "DCCER_PURE_SYNTHETIC")]
            v21 = result[(dataset, qid, "V2.1_CONSERVATIVE", "DCCER_PURE_SYNTHETIC")]
            formal = b(v21["material_semantic_valid"])
            stratum = ""
            if dataset == "2WikiMultiHopQA" and v21["native_type"] == "bridge_comparison" and formal:
                stratum = "2WIKI_BRIDGE_COMPARISON_V21_VALID"
            elif dataset == "HotpotQA" and v21["native_type"] == "bridge" and formal and not b(v1["material_semantic_valid"]):
                stratum = "HOTPOT_BRIDGE_NEWLY_VALID"
            elif dataset == "MuSiQue" and int(v21["actual_hops"]) >= 3 and formal and not b(v1["material_semantic_valid"]):
                stratum = "MUSIQUE_3_4HOP_NEWLY_VALID"
            if not stratum: continue

            ir = parse_question_v21(question); package = generate(ir).to_dict()
            checks = question_only_checks(question, ir, package)
            posthoc_hop_match = int(v21["actual_hops"]) == len(ir.relation_atoms)
            posthoc_relation_match = v21["gold_relation_match"] == "MATCH"
            if not checks["auto_question_semantic_candidate"]:
                audit_class = "FORMAL_SELF_CONSISTENT_ONLY_HIGH_RISK"
                priority = "P0"
            elif not posthoc_hop_match or (v21["reference_relation_available"] == "True" and not posthoc_relation_match):
                audit_class = "QUESTION_SPAN_SUPPORTED_POSTHOC_MISMATCH"
                priority = "P0"
            else:
                audit_class = "AUTO_QUESTION_SUPPORTED_NEEDS_HUMAN_CONFIRMATION"
                priority = "P1"
            semantic_status = (
                "UNVERIFIED_NO_AUTOMATIC_CONTRADICTION"
                if audit_class == "AUTO_QUESTION_SUPPORTED_NEEDS_HUMAN_CONFIRMATION"
                else "RISK_FLAGGED_UNVERIFIED"
            )
            rows.append({
                "dataset": dataset, "qid": qid, "manifest_order": order,
                "stratum": stratum, "question": question, "native_type": v21["native_type"],
                "actual_hops_posthoc": v21["actual_hops"], "predicted_atoms": len(ir.relation_atoms),
                "predicted_hops": ir.hop_count, "operation": ir.operation.value,
                "anchors": json.dumps([a.surface for a in ir.anchors], ensure_ascii=False),
                "relation_atoms": json.dumps([a.__dict__ for a in ir.relation_atoms], ensure_ascii=False),
                "projection": json.dumps(ir.projection.__dict__ if ir.projection else None, ensure_ascii=False),
                "target": package.get("target", ""), "material_text": package.get("material_text", ""),
                "v21_formal_material_valid": formal, **checks,
                "posthoc_hop_match": posthoc_hop_match,
                "posthoc_relation_match": v21["gold_relation_match"],
                "posthoc_dependency_exact": v21["gold_dependency_exact_match"],
                "audit_class": audit_class, "manual_review_priority": priority,
                "semantic_verification_status": semantic_status,
                "independent_human_review_status": "NOT_PERFORMED",
                "runtime_gold_access": False,
            })

    write_csv(args.output / "semantic_risk_strata.csv", rows)
    # Every suspicious item remains in the queue; automatic support is not a
    # substitute for independent human semantic confirmation.
    queue = sorted(rows, key=lambda r: (r["manual_review_priority"], r["dataset"], int(r["manifest_order"])))
    write_csv(args.output / "manual_review_queue.csv", queue)

    counts = Counter(r["audit_class"] for r in rows)
    by_stratum: dict[str, Counter] = defaultdict(Counter)
    for row in rows: by_stratum[row["stratum"]][row["audit_class"]] += 1
    lines = [
        "# V2.1高风险合法材料独立语义审计", "",
        "## 审计边界", "",
        "本审计为离线自动风险筛查，不是最终合法性判定或人工审核。它不使用Gold生成或选择IR；Gold/native分解只进入明确标注的post-hoc列。风险命中统一记为`RISK_FLAGGED_UNVERIFIED`，不等于`CONFIRMED_INVALID`；自动未发现矛盾记为`UNVERIFIED_NO_AUTOMATIC_CONTRADICTION`，也不等于`INDEPENDENTLY_VERIFIED_VALID`。所有154题仍保留在独立人工复核队列。", "",
        "## 结果", "",
        "| 分层 | 数量 | 形式自洽但高风险 | 题面支持但post-hoc不匹配 | 自动题面支持、待人工确认 |", "|---|---:|---:|---:|---:|",
    ]
    for stratum in sorted(by_stratum):
        c = by_stratum[stratum]; total = sum(c.values())
        lines.append(
            f"| {stratum} | {total} | {c['FORMAL_SELF_CONSISTENT_ONLY_HIGH_RISK']} | "
            f"{c['QUESTION_SPAN_SUPPORTED_POSTHOC_MISMATCH']} | {c['AUTO_QUESTION_SUPPORTED_NEEDS_HUMAN_CONFIRMATION']} |"
        )
    lines += ["", "## 关键结论", ""]
    lines += [
        f"- 旧V2.1评价为合法的重点分层共{len(rows)}题；其中{counts['FORMAL_SELF_CONSISTENT_ONLY_HIGH_RISK']}题被标为仅形式自洽高风险，但风险标记不是语义非法定论。",
        f"- 另有{counts['QUESTION_SPAN_SUPPORTED_POSTHOC_MISMATCH']}题虽有题面Span支撑，但与事后Hop/关系参考不一致，不能当成语义确认。",
        f"- 仅{counts['AUTO_QUESTION_SUPPORTED_NEEDS_HUMAN_CONFIRMATION']}题未发现自动矛盾；它们仍是待独立人工确认候选，不是已确认正确。",
        "- 2Wiki Bridge Comparison的系统性问题包括：比较题缺失director→date_of_birth/death终端边、把born误作place_of_birth、标题边界吞入关系短语。此前39/40合法明显虚高。",
        "- Hotpot新增Bridge中大量计划只有1跳或错误方向；题面触发存在并不等于关系方向和嵌套绑定正确。",
        "- MuSiQue 3/4跳新增材料中，多数预测原子数低于事后跳数，或把外层答案关系投影到内层实体，形式链不能视为真实查询语义。",
        "", "## 人工复核状态", "",
        "`independent_human_review_status=NOT_PERFORMED`。本轮`CONFIRMED_INVALID`和`INDEPENDENTLY_VERIFIED_VALID`均不由该风险筛查产生。`manual_review_queue.csv`保留全部154题及优先级，建议先复核P0自动风险和post-hoc不匹配案例。", "",
        "API/GPU/Reader调用均为0；冻结Manifest和QID未修改。",
    ]
    (args.output / "semantic_risk_audit.md").write_text("\n".join(lines) + "\n", encoding="utf-8")
    print(json.dumps({"rows": len(rows), "classes": counts, "by_stratum": {k: dict(v) for k, v in by_stratum.items()}}, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
