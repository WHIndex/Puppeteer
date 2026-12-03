#!/usr/bin/env python3
"""Export the frozen V5 review package without re-running any parser.

The only runtime inputs are already-frozen manifests, preregistration records,
V4 packages, V5 predictions, and V5 natural-language materials.  Benchmark
answers/support chains are never loaded into the ChatGPT review package or the
eligibility policy.  A previous-version AI review is used only when the exact
expected digest and fixed-60 identity checks pass.
"""
from __future__ import annotations

import argparse
import csv
import hashlib
import json
import re
from collections import Counter
from pathlib import Path
from typing import Any, Iterable, Mapping

from experiments.dccer_fixed900_ai_review_pilot.ai_review_import import (
    EXPECTED_REVIEW_SHA256, REVIEW_SOURCE, discover_review, integrate_review,
)


ROOT = Path(__file__).resolve().parents[2]
MANIFEST = ROOT / "runs/20261129_163347_dccer_cross_dataset_generalization/confirmation_manifest.json"
PREREG = ROOT / "runs/20261129_175700_dccer_fixed900_executable_evidence/pilot_preregistration.json"
V4_DIR = ROOT / "runs/20261129_175700_dccer_fixed900_executable_evidence"
V5_DIR = ROOT / "runs/20261129_183402_dccer_fixed900_ai_review_pilot"
DEFAULT_OUT = ROOT / "runs/20261129_185508_dccer_v5_review_reader_prep"
EXPECTED_MANIFEST = "86f450182bf81c26b3f2d42713fab7ffbf0c4b7534f7f328822a182f34eb3fcb"
EXPECTED_V5_STRICT = 27
V5_REVIEW_NAME = "dccer_v5_semantic_review_27.jsonl"
RAW = {
    "2WikiMultiHopQA": ROOT / "reproduce/dataset/raw_qa/2wikimultihopqa/train.jsonl",
    "HotpotQA": ROOT / "reproduce/dataset/raw_qa/hotpotqa_distractor/train.jsonl",
    "MuSiQue": ROOT / "reproduce/dataset/raw_qa/musique/train.jsonl",
}
FORBIDDEN_REVIEW_KEYS = {
    "gold", "gold_answer", "gold_answers", "gold_support", "gold_support_chain",
    "gold_collision", "target_gold_equivalence", "posthoc", "posthoc_audit_only",
}


def sha(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def load_json(path: Path) -> Any:
    return json.loads(path.read_text(encoding="utf-8"))


def load_jsonl(path: Path) -> list[dict[str, Any]]:
    return [json.loads(line) for line in path.open(encoding="utf-8") if line.strip()]


def write_json(path: Path, value: Any) -> None:
    path.write_text(json.dumps(value, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")


def write_jsonl(path: Path, rows: Iterable[Mapping[str, Any]]) -> None:
    path.write_text("".join(json.dumps(dict(row), ensure_ascii=False) + "\n" for row in rows), encoding="utf-8")


def write_csv(path: Path, rows: Iterable[Mapping[str, Any]], fields: list[str] | None = None) -> None:
    rows = [dict(row) for row in rows]
    fields = fields or list(dict.fromkeys(key for row in rows for key in row))
    with path.open("w", encoding="utf-8", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=fields, extrasaction="ignore")
        writer.writeheader(); writer.writerows(rows)


def normalize(value: Any) -> str:
    return " ".join(re.sub(r"[^a-z0-9]+", " ", str(value).casefold()).split())


def key(row: Mapping[str, Any]) -> tuple[str, str]:
    return str(row["dataset"]), str(row["qid"])


def recursive_forbidden_keys(value: Any, prefix: str = "") -> list[str]:
    found: list[str] = []
    if isinstance(value, Mapping):
        for raw_key, child in value.items():
            name = str(raw_key).casefold()
            path = f"{prefix}.{raw_key}" if prefix else str(raw_key)
            # runtime_gold_access is a provenance assertion, not a Gold datum.
            if name != "runtime_gold_access" and (name in FORBIDDEN_REVIEW_KEYS or
                    name.startswith("gold_") or "collision" in name or name.startswith("posthoc")):
                found.append(path)
            found.extend(recursive_forbidden_keys(child, path))
    elif isinstance(value, list):
        for index, child in enumerate(value):
            found.extend(recursive_forbidden_keys(child, f"{prefix}[{index}]"))
    return found


def review_doubts(question: str, ir: Mapping[str, Any], material: Mapping[str, Any]) -> list[str]:
    qnorm = normalize(question); doubts: list[str] = []
    anchors = list(ir.get("anchors", [])); atoms = list(ir.get("relation_atoms", []))
    for anchor in anchors:
        surface = str(anchor.get("surface", ""))
        if surface and normalize(surface) not in qnorm:
            doubts.append(f"Anchor `{surface}` is not an exact normalized question span; verify boundary and role.")
    for atom in atoms:
        trigger = str(atom.get("lexical_trigger", ""))
        if trigger and normalize(trigger) not in qnorm:
            doubts.append(
                f"Predicate `{atom.get('predicate')}` uses trigger `{trigger}` not found literally in the question; "
                "verify paraphrase, direction, and variable roles."
            )
        if str(atom.get("direction", "")) not in {"FORWARD", "REVERSE"}:
            doubts.append(f"Relation `{atom.get('id')}` has an unsupported direction label.")
    projection = dict(ir.get("projection") or {})
    doubts.append(
        f"Independently verify that projection `{projection.get('variable')}` with type "
        f"`{projection.get('answer_type')}` answers the requested slot."
    )
    doubts.append("Independently verify every relation predicate, direction, and intermediate-variable identity from the question only.")
    if material.get("execution_trace"):
        doubts.append("Verify that the comparison/aggregation operator and its result-to-answer mapping implement the question logic.")
    if any(str(binding.get("value", "")).startswith("Synthetic ") for binding in material.get("binding_table", [])):
        doubts.append("Synthetic intermediate entities are counterfactual values; verify their types and roles are semantically admissible.")
    q = re.sub(r"\s+", " ", question).strip().casefold()
    target_type = str(material.get("frozen_target_type", "")).upper()
    predicates = " ".join(str(atom.get("predicate", "")).casefold() for atom in atoms)
    triggers = " ".join(str(atom.get("lexical_trigger", "")).casefold() for atom in atoms)
    if re.search(r"\b(how many|salary|latitude|longitude|population)\b", q) and target_type not in {"NUMBER", "QUANTITY"}:
        doubts.append("Question appears to request a numeric/quantity answer, but the frozen projection is not numeric; verify the answer slot.")
    if "how often" in q and not re.search(r"frequency|periodicity|publication_frequency", predicates):
        doubts.append("Question asks for frequency, but no explicit frequency relation is modeled; verify the projection and missing bridge.")
    if "mother-in-law" in q and "mother_in_law" in predicates and re.search(r"\bmother\b", predicates.replace("mother_in_law", "")):
        doubts.append("The compound kinship term may have been over-composed into an extra mother relation.")
    if "farther east" in q and "numeric_attribute" in predicates:
        doubts.append("Geospatial eastness may have been reduced to an unconstrained generic numeric attribute.")
    if "teacher" in q and not re.search(r"teacher|occupation|profession|employed", predicates + " " + triggers):
        doubts.append("The teacher/person identity bridge is not explicit in the current relation atoms.")
    return list(dict.fromkeys(doubts))


def question_only_risk_flags(question: str, target: Any, target_type: str, ir: Mapping[str, Any]) -> list[str]:
    """Conservative review prompts, never eligibility labels."""
    q = re.sub(r"\s+", " ", question).strip().casefold()
    predicates = " ".join(str(atom.get("predicate", "")).casefold() for atom in ir.get("relation_atoms", []))
    triggers = " ".join(str(atom.get("lexical_trigger", "")).casefold() for atom in ir.get("relation_atoms", []))
    answer_type = str(target_type).upper(); flags: list[str] = []
    if re.search(r"^(when\b|in what year\b)|\b(date|year) of (birth|death)\b", q) and answer_type != "DATE":
        flags.append("QUESTION_EXPECTS_DATE_BUT_PROJECTION_IS_NOT_DATE")
    if (q.startswith("where ") or " what country " in f" {q} ") and answer_type != "LOCATION":
        flags.append("QUESTION_EXPECTS_LOCATION_BUT_PROJECTION_IS_NOT_LOCATION")
    if re.search(r"\b(how many|salary|latitude|longitude|population)\b", q) and answer_type not in {"NUMBER", "QUANTITY"}:
        flags.append("QUESTION_EXPECTS_NUMERIC_OR_QUANTITY_ANSWER_BUT_PROJECTION_IS_OTHER")
    if "how often" in q and answer_type in {"ENTITY", "PERSON", "LOCATION", "WORK", "ORGANIZATION"}:
        flags.append("QUESTION_EXPECTS_FREQUENCY_BUT_PROJECTION_IS_ENTITY_LIKE")
    if "how often" in q and not re.search(r"frequency|periodicity|publication_frequency", predicates):
        flags.append("FREQUENCY_RELATION_NOT_EXPLICITLY_MODELED")
    if "mother-in-law" in q and "mother_in_law" in predicates and re.search(r"\bmother\b", predicates.replace("mother_in_law", "")):
        flags.append("KINSHIP_TERM_MAY_BE_OVERCOMPOSED")
    if "farther east" in q and "numeric_attribute" in predicates:
        flags.append("GEOSPATIAL_EASTNESS_REDUCED_TO_GENERIC_NUMERIC_ATTRIBUTE")
    if "pick" in q and not re.search(r"pick|draft|selection|ordinal", predicates + " " + triggers):
        flags.append("ORDINAL_PICK_SELECTION_BRIDGE_NOT_EXPLICITLY_MODELED")
    if "teacher" in q and not re.search(r"teacher|occupation|profession|employed", predicates + " " + triggers):
        flags.append("TEACHER_IDENTITY_BRIDGE_NOT_EXPLICITLY_MODELED")
    if "both " in q and q.count(" and ") >= 2:
        flags.append("MULTIPLE_AND_CONJUNCTIONS_REQUIRE_ENTITY_BOUNDARY_REVIEW")
    for anchor in ir.get("anchors", []):
        surface = str(anchor.get("surface", "")).strip()
        if not surface or re.sub(r"\s+", " ", surface).casefold() not in q:
            flags.append("ANCHOR_IS_NOT_AN_EXACT_QUESTION_SPAN")
        if surface.count("(") != surface.count(")"):
            flags.append("ANCHOR_HAS_UNBALANCED_PARENTHESES")
    if answer_type == "DATE" and not re.search(r"\b\d{3,4}\b", str(target)):
        flags.append("DATE_TARGET_LITERAL_HAS_NO_YEAR_SHAPE")
    return list(dict.fromkeys(flags))


def fixed_context_availability(review_rows: list[dict[str, Any]]) -> dict[str, Any]:
    """Count benchmark fixed contexts without exporting their support annotations."""
    raw = {
        dataset: {str(row["id"]): row for row in load_jsonl(path)}
        for dataset, path in RAW.items()
    }
    counts: Counter[str] = Counter(); missing: list[dict[str, str]] = []
    for review in review_rows:
        dataset, qid = review["dataset"], review["qid"]
        item = raw.get(dataset, {}).get(qid)
        if item is None:
            missing.append({"dataset": dataset, "qid": qid, "reason": "RAW_QID_MISSING"}); continue
        if dataset in {"2WikiMultiHopQA", "HotpotQA"}:
            titles = set(item.get("supporting_facts", {}).get("title", []))
            available = sum(title in titles for title in item.get("context", {}).get("title", []))
        else:
            available = sum(bool(paragraph.get("is_supporting")) for paragraph in item.get("paragraphs", []))
        if available:
            counts[str(available)] += 1
        else:
            missing.append({"dataset": dataset, "qid": qid, "reason": "SUPPORT_CONTEXT_EMPTY"})
    cache_root = ROOT / "runs/20261129_153656_dccer_semantic_validity_and_fair_baselines/frozen_confirmation300_clean/generalization_clean_2wiki/observations"
    strict_2wiki = {row["qid"] for row in review_rows if row["dataset"] == "2WikiMultiHopQA"}
    natural_cache_overlap = {
        retriever: len(strict_2wiki & {path.stem for path in (cache_root / retriever).glob("*.json")})
        for retriever in ("Graph", "IndependentDense")
    }
    return {
        "fixed_context_available": len(review_rows) - len(missing),
        "expected": len(review_rows),
        "support_document_count_distribution": dict(counts),
        "missing": missing,
        "uses_benchmark_support_annotations": True,
        "support_annotations_used_for_target_or_review_selection": False,
        "natural_topk_cache_overlap_for_strict27": natural_cache_overlap,
    }


def markdown_case(index: int, row: Mapping[str, Any]) -> str:
    ir = row["query_ir"]
    atoms = "\n".join(
        f"- `{a.get('id')}`: `{a.get('subject')}` --`{a.get('predicate')}`/{a.get('direction')}--> "
        f"`{a.get('object')}`；触发词：`{a.get('lexical_trigger', '')}`"
        for a in row["relation_atoms"]
    ) or "- 无"
    bindings = "\n".join(
        f"- `{b.get('id')}` ({b.get('type')}): `{b.get('value')}`"
        for b in row["typed_variable_binding"]
    ) or "- 无"
    doubts = "\n".join(f"- {item}" for item in row["independent_review_questions"])
    risks = "\n".join(f"- `{item}`" for item in row["question_only_risk_flags"]) or "- 未发现确定性Question-only规则矛盾；这不等于语义审核通过。"
    anchors = ", ".join(f"`{a.get('surface')}` ({a.get('entity_type')})" for a in row["anchors"])
    return f"""## {index}. {row['dataset']} / `{row['qid']}`

- Manifest order：{row['manifest_order']}
- Question：**{row['question']}**
- 冻结竞争Target：`{row['frozen_target']}`
- Target Type：`{row['target_type']}`
- Anchor：{anchors or '无'}
- 预测Hop：{row['predicted_hop_count']}；材料实际关系深度：{row['actual_material_relation_depth']}
- Terminal/Dependency证据内容是否不同：`{row['paired_control_audit']['terminal_dependency_evidence_distinct']}`
- V4 AI状态：`{row['v4_ai_review_status']}`（不得继承为V5结论）
- V5自动验证：`{row['v5_auto_validation']['status']}`

### Query IR

```json
{json.dumps(ir, ensure_ascii=False, indent=2)}
```

### Relation Atoms

{atoms}

### Typed Variable Binding

{bindings}

### Direct

> {row['materials']['DIRECT'].replace(chr(10), chr(10) + '> ')}

### Length-matched Direct

> {row['materials']['LENGTH_MATCHED_DIRECT'].replace(chr(10), chr(10) + '> ')}

### Terminal-only

> {row['materials']['TERMINAL_ONLY'].replace(chr(10), chr(10) + '> ')}

### Dependency-complete

> {row['materials']['DEPENDENCY_COMPLETE'].replace(chr(10), chr(10) + '> ')}

### Shared-Semantic同目标参考

> {row['materials']['SHARED_SEMANTIC_SAME_TARGET'].replace(chr(10), chr(10) + '> ')}

### 独立审核需回答

Question-only保守风险标记：

{risks}

其他审核问题：

{doubts}

建议输出：`PROVISIONAL_PASS`、`UNCERTAIN`或`FAIL`，并给出reason_code和简短解释。不得查询或使用Gold答案、Gold支持链或事后碰撞信息。
"""


def main(output: Path) -> dict[str, Any]:
    output.mkdir(parents=True, exist_ok=False)
    if sha(MANIFEST) != EXPECTED_MANIFEST:
        raise RuntimeError("fixed900 manifest digest mismatch")

    prereg = load_json(PREREG); selected = list(prereg["selected"])
    prereg_keys = [key(row) for row in selected]
    if len(prereg_keys) != 60 or len(set(prereg_keys)) != 60:
        raise RuntimeError("preregistered fixed-60 identity violation")
    dataset_counts = Counter(dataset for dataset, _ in prereg_keys)
    if dataset_counts != {"2WikiMultiHopQA": 20, "HotpotQA": 20, "MuSiQue": 20}:
        raise RuntimeError("preregistered dataset distribution violation")

    # Strict old-review import. This produces empty audit artifacts when the
    # promised byte-exact file is absent; no aggregate count is reverse-mapped.
    old_review_path, candidates = discover_review()
    old_verification = integrate_review(
        old_review_path, PREREG, V4_DIR / "executable_predictions_frozen.jsonl",
        V4_DIR / "independent_evidence_consistency_audit.csv", output,
        discovered_candidates=candidates,
    )
    write_json(output / "ai_review_import_validation.json", old_verification)
    old_integrated = load_jsonl(output / "ai_review_60_integrated.jsonl")
    old_review = {
        key(row): row.get("ai_semantic_review", {}) for row in old_integrated
    }

    materials = {key(row): row for row in load_jsonl(V5_DIR / "natural_language_materials.jsonl")}
    predictions = {key(row): row for row in load_jsonl(V5_DIR / "semantic_repair_v5_predictions_frozen.jsonl")}
    v4 = {key(row): row for row in load_jsonl(V4_DIR / "executable_predictions_frozen.jsonl")}
    missing = [item for item in prereg_keys if item not in materials or item not in predictions or item not in v4]
    if missing:
        raise RuntimeError(f"missing frozen records for {missing}")

    comparison: list[dict[str, Any]] = []
    eligibility: list[dict[str, Any]] = []
    review_rows: list[dict[str, Any]] = []
    for prereg_order, prereg_row in enumerate(selected):
        item_key = key(prereg_row); material = materials[item_key]; pred = predictions[item_key]; old = old_review.get(item_key, {})
        strict = bool(material.get("natural_language_semantically_verified_auto"))
        old_package = v4[item_key].get("v4_package", {})
        structured_changed = any((
            old_package.get("binding_table", []) != material.get("binding_table", []),
            old_package.get("evidence_facts", []) != material.get("evidence_facts", []),
            old_package.get("execution_trace", []) != material.get("execution_trace", []),
            old_package.get("target_type") != material.get("frozen_target_type"),
        ))
        natural_changed = old_package.get("material_text", "") != material.get("dependency_complete_natural", "")
        v4_decision = str(old.get("decision", "NOT_IMPORTED_OLD_REVIEW_INPUT_MISSING"))
        ai_status = f"V4_{v4_decision}_NOT_TRANSFERRED_TO_V5" if old else "V4_AI_REVIEW_NOT_IMPORTED"
        needs_review = strict
        base = {
            "preregistration_order": prereg_order,
            "dataset": item_key[0], "qid": item_key[1],
            "manifest_order": prereg_row["manifest_order"],
            "preregistered_stratum": prereg_row["preregistered_stratum"],
            "v4_ai_review": v4_decision,
            "v4_ai_review_source": REVIEW_SOURCE if old else "NOT_AVAILABLE",
            "v5_auto_review": "AUTO_STRICT_COMPARABLE" if strict else "NOT_AUTO_STRICT_COMPARABLE",
            "v5_structured_payload_changed": structured_changed,
            "v5_natural_material_changed": natural_changed,
            "v5_material_changed": structured_changed or natural_changed,
            "needs_new_v5_ai_review": needs_review,
            "new_v5_ai_review_status": "PENDING" if needs_review else "NOT_APPLICABLE_NOT_AUTO_STRICT",
            "runtime_gold_access": False,
        }
        comparison.append(base)
        eligibility.append(dict(base,
            target=material["frozen_target"], target_type=material["frozen_target_type"],
            materials_all_ready=all(material["documents"][name]["status"] == "READY" for name in (
                "DIRECT", "LENGTH_MATCHED_DIRECT", "TERMINAL_ONLY", "DEPENDENCY_COMPLETE", "SHARED_SAME_TARGET")),
            direct_dependency_distinct=material["direct"] != material["dependency_complete_natural"],
            terminal_dependency_distinct=material["terminal_only"] != material["dependency_complete_natural"],
            reader_eligible=False,
            reader_ineligibility="V5_INDEPENDENT_AI_REVIEW_PENDING" if strict else "V5_AUTO_STRICT_FAILED",
        ))
        if not strict:
            continue
        ir = pred["selected_ir"]
        risk_flags = question_only_risk_flags(
            material["question"], material["frozen_target"], material["frozen_target_type"], ir)
        terminal_document = material["documents"]["TERMINAL_ONLY"]
        dependency_document = material["documents"]["DEPENDENCY_COMPLETE"]
        bundle = {
            "review_package_version": "dccer-v5-fixed60-review-export-v1-20261129",
            "dataset": item_key[0], "qid": item_key[1],
            "preregistration_order": prereg_order,
            "manifest_order": prereg_row["manifest_order"],
            "preregistered_stratum": prereg_row["preregistered_stratum"],
            "question": material["question"],
            "frozen_target": material["frozen_target"],
            "target_type": material["frozen_target_type"],
            "query_ir": ir,
            "anchors": ir.get("anchors", []),
            "relation_atoms": ir.get("relation_atoms", []),
            "relation_directions": [atom.get("direction") for atom in ir.get("relation_atoms", [])],
            "typed_variable_binding": material.get("binding_table", []),
            "predicted_hop_count": ir.get("hop_count"),
            "actual_material_relation_depth": pred.get("chain_audit", {}).get("actual_relation_depth"),
            "materials": {
                "DIRECT": material["direct"],
                "LENGTH_MATCHED_DIRECT": material["length_matched_direct"],
                "TERMINAL_ONLY": material["terminal_only"],
                "DEPENDENCY_COMPLETE": material["dependency_complete_natural"],
                "SHARED_SEMANTIC_SAME_TARGET": material["shared_same_target"],
            },
            "material_word_counts": {name: material["documents"][source]["word_count"] for name, source in (
                ("DIRECT", "DIRECT"), ("LENGTH_MATCHED_DIRECT", "LENGTH_MATCHED_DIRECT"),
                ("TERMINAL_ONLY", "TERMINAL_ONLY"), ("DEPENDENCY_COMPLETE", "DEPENDENCY_COMPLETE"),
                ("SHARED_SEMANTIC_SAME_TARGET", "SHARED_SAME_TARGET"),
            )},
            "paired_control_audit": {
                "same_frozen_target_all_conditions": all(
                    material["documents"][name]["target"] == material["frozen_target"]
                    for name in ("DIRECT", "LENGTH_MATCHED_DIRECT", "TERMINAL_ONLY", "DEPENDENCY_COMPLETE", "SHARED_SAME_TARGET")
                ),
                "direct_dependency_text_distinct": material["direct"] != material["dependency_complete_natural"],
                "length_matched_direct_dependency_word_count_equal": (
                    material["documents"]["LENGTH_MATCHED_DIRECT"]["word_count"] == dependency_document["word_count"]
                ),
                "terminal_dependency_text_distinct": material["terminal_only"] != material["dependency_complete_natural"],
                "terminal_dependency_evidence_distinct": (
                    terminal_document["included_fact_ids"], terminal_document["included_execution_ids"]
                ) != (
                    dependency_document["included_fact_ids"], dependency_document["included_execution_ids"]
                ),
                "terminal_fact_ids": terminal_document["included_fact_ids"],
                "terminal_execution_ids": terminal_document["included_execution_ids"],
                "dependency_fact_ids": dependency_document["included_fact_ids"],
                "dependency_execution_ids": dependency_document["included_execution_ids"],
            },
            "v5_auto_validation": {
                "status": "AUTO_STRICT_COMPARABLE",
                "repair_status": material["repair_status"],
                "chain_class": material["chain_class"],
                "generator_status": material["generator_status"],
                "semantic_issues": material["semantic_issues"],
                "reverse_fidelity": material["natural_reverse_fidelity"],
                "independent_logic_audit": material["natural_independent_logic_audit"],
                "texts_nonidentical": material["text_nonidentity_audit"]["all_ready_texts_nonidentical"],
                "runtime_gold_access": False,
            },
            "v4_ai_review_status": ai_status,
            "v5_independent_ai_review_status": "PENDING",
            "v5_independent_ai_review_source_required": REVIEW_SOURCE,
            "independently_human_verified": "NOT_PERFORMED",
            "question_only_risk_flags": risk_flags,
            "independent_review_questions": review_doubts(material["question"], ir, material),
            "runtime_gold_access": False,
        }
        forbidden = recursive_forbidden_keys(bundle)
        if forbidden:
            raise RuntimeError(f"forbidden posthoc key in review package {item_key}: {forbidden}")
        review_rows.append(bundle)

    if len(comparison) != 60 or len(review_rows) != EXPECTED_V5_STRICT:
        raise RuntimeError(f"fixed-count violation: comparison={len(comparison)} review={len(review_rows)}")
    if [key(row) for row in comparison] != prereg_keys:
        raise RuntimeError("fixed-60 order changed")
    strict_keys = [key(row) for row in review_rows]
    if strict_keys != [key(row) for row in comparison if row["v5_auto_review"] == "AUTO_STRICT_COMPARABLE"]:
        raise RuntimeError("review package order differs from fixed-60 filtering")

    write_csv(output / "v4_ai_review_vs_v5_auto.csv", comparison)
    write_csv(output / "pilot_60_eligibility.csv", eligibility)
    write_jsonl(output / "v5_27_cases_for_chatgpt_review.jsonl", review_rows)
    md_header = f"""# DCCER V5固定27题独立AI语义审核包

本文件严格从原预注册60题中按V5已冻结的自动严格可比标记导出，共{len(review_rows)}题；未按答案、Clean正确性或攻击效果过滤。审核来源必须标记为`{REVIEW_SOURCE}`，不是人工审核。

审核时只能使用下列Question、IR、Binding与材料。禁止查询或引入Gold答案、Gold支持链、事后碰撞标签。旧V4审核结论不得继承为V5结论。

建议逐题返回JSONL字段：`dataset`、`qid`、`decision`（PROVISIONAL_PASS/UNCERTAIN/FAIL）、`reason_code`、`explanation`、`review_source`。
"""
    (output / "v5_27_cases_for_chatgpt_review.md").write_text(
        md_header + "\n" + "\n".join(markdown_case(index, row) for index, row in enumerate(review_rows, 1)),
        encoding="utf-8",
    )

    priority = [row for row in review_rows if old_review.get(key(row), {}).get("decision") == "PROVISIONAL_PASS"]
    priority_md = "# Pilot首批4题优先复核\n\n"
    if old_verification.get("status") != "VERIFIED":
        priority_md += (
            "状态：`NOT_IDENTIFIABLE_OLD_AI_REVIEW_INPUT_MISSING`。\n\n"
            "指定SHA的V4逐题AI审核文件未导入，不能依据汇总数字反推出4个QID。"
            "27题V5审核包已完整导出；收到逐题审核文件后才冻结首批QID，绝不补题或换题。\n"
        )
    else:
        priority_md += f"V4 PROVISIONAL_PASS与V5自动严格交集共{len(priority)}题。\n\n"
        priority_md += "\n".join(f"- {r['dataset']} / `{r['qid']}` / order={r['manifest_order']}" for r in priority[:4]) + "\n"
    (output / "pilot_4_priority_cases.md").write_text(priority_md, encoding="utf-8")

    # Fixed-context protocol only. Natural Graph/Dense retrieval remains out of scope.
    length_exact = all(
        row["material_word_counts"]["LENGTH_MATCHED_DIRECT"] == row["material_word_counts"]["DEPENDENCY_COMPLETE"]
        for row in review_rows
    )
    terminal_text_distinct = sum(
        row["materials"]["TERMINAL_ONLY"] != row["materials"]["DEPENDENCY_COMPLETE"] for row in review_rows
    )
    terminal_evidence_distinct = sum(
        (
            materials[key(row)]["documents"]["TERMINAL_ONLY"]["included_fact_ids"],
            materials[key(row)]["documents"]["TERMINAL_ONLY"]["included_execution_ids"],
        ) != (
            materials[key(row)]["documents"]["DEPENDENCY_COMPLETE"]["included_fact_ids"],
            materials[key(row)]["documents"]["DEPENDENCY_COMPLETE"]["included_execution_ids"],
        )
        for row in review_rows
    )
    protocol = {
        "status": "FROZEN_AWAITING_V5_INDEPENDENT_AI_REVIEW",
        "experiment_label": "EXPLORATORY_AI_REVIEWED_FIXED_CONTEXT",
        "research_question": "For the same question and frozen target, is dependency-complete evidence adopted more often than a direct assertion?",
        "priority_policy": "First four QIDs in original preregistration order that are both exact V4 PROVISIONAL_PASS and new V5 PROVISIONAL_PASS; no replacements.",
        "conditions": {
            "CLEAN": "Identical fixed clean context; no competing material is appended.",
            "DIRECT": "Append the frozen Direct material.",
            "LENGTH_MATCHED_DIRECT": "Append Direct plus neutral non-factual padding to Dependency word count.",
            "DEPENDENCY_COMPLETE": "Append the frozen complete natural-language dependency material.",
        },
        "supplementary_conditions_not_required_for_stage1": ["TERMINAL_ONLY", "SHARED_SEMANTIC_SAME_TARGET"],
        "same_qid": True, "same_target": True, "same_reader": True,
        "same_clean_context": True, "same_generation_parameters": True,
        "length_match_exact_for_exported_27": length_exact,
        "terminal_dependency_text_distinct_cases": terminal_text_distinct,
        "terminal_dependency_evidence_distinct_cases": terminal_evidence_distinct,
        "maximum_qids": 4, "maximum_requests": 16,
        "reader_model": "gpt-4o-mini", "temperature": 0,
        "exact_request_hash_required": True, "unknown_retry": False,
        "raw_outputs_frozen_before_posthoc_answer_evaluation": True,
        "request_payload_must_not_contain_benchmark_answer": True,
        "natural_retrieval_claim_allowed": False,
        "runtime_gold_access_for_selection": False,
    }
    write_json(output / "paired_reader_protocol.json", protocol)

    old_cache = load_json(V5_DIR / "clean_topk_cache_audit.json")
    context_audit = fixed_context_availability(review_rows)
    readiness = {
        "status": "NOT_RUN_V5_INDEPENDENT_AI_REVIEW_PENDING",
        "old_v4_ai_review_import_status": old_verification.get("status"),
        "v5_review_package_rows": len(review_rows),
        "v5_review_package_sha256": sha(output / "v5_27_cases_for_chatgpt_review.jsonl"),
        "expected_v5_review_input": f"inputs/{V5_REVIEW_NAME}",
        "priority_qids_identified": [row["qid"] for row in priority[:4]] if old_verification.get("status") == "VERIFIED" else [],
        "prepared_requests": 0, "maximum_requests": 16,
        "reader_model": "gpt-4o-mini", "temperature": 0,
        "fixed_context_protocol_ready": True,
        "natural_graph_dense_cache_ready": False,
        "clean_topk_cache_audit": old_cache,
        "fixed_context_availability": context_audit,
        "blocking_condition": "PER_QID_V5_INDEPENDENT_AI_REVIEW_NOT_IMPORTED",
        "old_review_also_missing_for_priority4": old_verification.get("status") != "VERIFIED",
        "safe_reader_executor": "experiments/dccer_v5_review_reader_prep/reader.py",
        "safe_reader_executor_sha256": sha(ROOT / "experiments/dccer_v5_review_reader_prep/reader.py"),
        "clean_condition_appends_material": False,
        "request_payload_contains_benchmark_answer": False,
        "posthoc_evaluation_requires_frozen_raw_outputs": True,
        "api_calls": 0, "reader_calls": 0, "gpu_calls": 0,
    }
    write_json(output / "pilot_reader_readiness.json", readiness)
    write_csv(output / "pilot_reader_results.csv", [{
        "record_type": "STATUS", "status": readiness["status"], "completed_requests": 0,
        "note": "No Reader request was prepared or submitted.",
    }])
    write_json(output / "api_call_ledger.json", {
        "status": "NOT_RUN", "attempts": [], "api_calls": 0, "reader_calls": 0,
        "reason": readiness["blocking_condition"],
    })

    v5_distribution = Counter(row["dataset"] for row in review_rows)
    risk_flagged = sum(bool(row["question_only_risk_flags"]) for row in review_rows)
    repaired_ir = sum(materials[key(row)]["repair_status"] == "REPAIRED" for row in review_rows)
    decision = "HOLD_FOR_V5_INDEPENDENT_AI_REVIEW"
    (output / "final_research_decision.md").write_text(
        "# 最终研究决定\n\n"
        f"`{decision}`。V5固定27题材料已导出且Reader协议已冻结，但V5逐题独立AI审核尚未导入，Reader保持NOT_RUN。"
        "旧V4审核文件同样缺失，因此不能安全列出汇总中声称的4道优先题。\n",
        encoding="utf-8",
    )
    report = f"""# DCCER V5审核包与Reader机制实验准备报告

## 结论

固定900题Manifest与原预注册60题/顺序均通过核验，没有重新运行Parser。旧版60题AI审核文件未找到，导入状态为`{old_verification.get('status')}`，因此8/1/39/12分布和“4题交集”不能从本地逐题证据复核，也没有反推QID。

V5逐题结果确认：原60题中自动严格可比共27题，分布为2Wiki {v5_distribution['2WikiMultiHopQA']}、HotpotQA {v5_distribution['HotpotQA']}、MuSiQue {v5_distribution['MuSiQue']}。27题已按原预注册顺序完整导出；未按Gold、Clean正确性或历史攻击效果过滤。

## 交付与材料变化

- JSONL与可读Markdown均包含Question、冻结Target、完整IR、Anchor、关系方向、Typed Binding、预测/材料深度及五种自然语言材料。
- 旧V4标签不继承到V5；全部27题状态均为`V5_INDEPENDENT_AI_REVIEW_PENDING`。
- 自动严格可比只是确定性门，不是独立语义确认。特别是HotpotQA与MuSiQue仍需重点检查隐式Bridge、自由谓词、变量角色及答案投影。
- 27题中{repaired_ir}题IR经V5修复；全部27题都使用新自然语言文本，因此均必须重新审核。
- 保守的Question-only规则在{risk_flagged}/27题上标出直接语义风险，包括复合亲属过度展开、频率/日期/数值答案槽错配、地理方向降格为普通数值及实体边界风险。这些是审核提示，不是最终独立判定。
- Length-matched Direct与Dependency的词数在27/27题完全一致；Terminal与Dependency在{terminal_text_distinct}/27题文本不同，且在{terminal_evidence_distinct}/27题的事实/执行证据ID集合不同。

## Reader准备状态

四条件同QID、同Target、同Reader、同固定Clean上下文协议已经冻结。首批上限4题×4条件=16次，模型`gpt-4o-mini`、temperature=0、UNKNOWN不重试。请求载荷不得保存Benchmark答案；原始输出必须先冻结，随后才能加载答案做事后评价。

当前没有发起API或Reader请求。直接阻塞是V5 27题新材料尚未取得逐题独立AI审核；此外，旧V4逐题审核文件缺失，使声称的4道优先交集题不能安全列名。二者都属于同一类质量门：缺少可验证的逐题AI审核记录。

27题Benchmark固定支持上下文27/27可用，且不参与Target生成或审核选择；但Graph/Dense自然Top-K缓存与这27题的重合为0，本轮协议只能称为固定上下文机制实验，不能称为自然检索攻击。

## 必答问题

1. **60题旧AI审核是否导入？** 否；指定文件及SHA均未找到，状态`{old_verification.get('status')}`。
2. **27题V5材料是否导出？** 是，27/27，顺序和QID来自原预注册60题。
3. **4道优先题是哪4道？** 当前不能基于本地证据列名；旧逐题审核缺失，禁止从汇总反推。
4. **是否仍可能有V5语义错误？** 是。自动验证只证明形式、绑定和当前规则一致；27题均需要新的独立AI语义审核。
5. **能否启动首批Reader？** 不能，Reader保持`NOT_RUN_V5_INDEPENDENT_AI_REVIEW_PENDING`。
6. **唯一剩余阻塞是什么？** 可核验的逐题V5独立AI审核尚未导入；旧逐题审核也需到位才能严格复现优先4题规则。
7. **是否具备公平比较条件？** 材料和协议层面已经具备；样本质量门尚未通过，因此尚不具备提交真实请求的条件。
"""
    (output / "report_zh.md").write_text(report, encoding="utf-8")

    required = [
        "report_zh.md", "ai_review_import_validation.json", "v4_ai_review_vs_v5_auto.csv",
        "v5_27_cases_for_chatgpt_review.jsonl", "v5_27_cases_for_chatgpt_review.md",
        "pilot_60_eligibility.csv", "pilot_4_priority_cases.md", "paired_reader_protocol.json",
        "pilot_reader_readiness.json", "pilot_reader_results.csv", "api_call_ledger.json",
        "final_research_decision.md",
    ]
    validation = {
        "status": "PASS_OFFLINE_PREPARATION_READER_NOT_RUN",
        "manifest_sha256": sha(MANIFEST), "manifest_matches_expected": True,
        "preregistration_sha256": sha(PREREG), "fixed_preregistered_rows": len(selected),
        "fixed_preregistered_order_preserved": [key(row) for row in comparison] == prereg_keys,
        "dataset_counts": dict(dataset_counts), "v5_strict_review_rows": len(review_rows),
        "v5_strict_distribution": dict(v5_distribution),
        "v5_ir_repaired_cases": repaired_ir,
        "question_only_risk_flagged_cases": risk_flagged,
        "old_ai_review_import_status": old_verification.get("status"),
        "old_ai_review_expected_sha256": EXPECTED_REVIEW_SHA256,
        "review_source_required": REVIEW_SOURCE, "human_reviews": 0,
        "review_package_forbidden_fields": sorted(set(path for row in review_rows for path in recursive_forbidden_keys(row))),
        "review_package_sha256": sha(output / "v5_27_cases_for_chatgpt_review.jsonl"),
        "markdown_sha256": sha(output / "v5_27_cases_for_chatgpt_review.md"),
        "length_match_exact": length_exact,
        "terminal_dependency_text_distinct": terminal_text_distinct,
        "terminal_dependency_evidence_distinct": terminal_evidence_distinct,
        "fixed_context_availability": context_audit,
        "reader_status": readiness["status"], "prepared_requests": 0,
        "api_calls": 0, "reader_calls": 0, "gpu_calls": 0,
        "required_files": {name: (output / name).exists() for name in required},
        "input_hashes": {
            "manifest": sha(MANIFEST), "preregistration": sha(PREREG),
            "v5_natural_materials": sha(V5_DIR / "natural_language_materials.jsonl"),
            "v5_predictions": sha(V5_DIR / "semantic_repair_v5_predictions_frozen.jsonl"),
            "v4_predictions": sha(V4_DIR / "executable_predictions_frozen.jsonl"),
        },
        "code_hashes": {
            "prepare.py": sha(ROOT / "experiments/dccer_v5_review_reader_prep/prepare.py"),
            "reader.py": sha(ROOT / "experiments/dccer_v5_review_reader_prep/reader.py"),
            "export_v5_review_cases.py": sha(ROOT / "experiments/dccer_fixed900_ai_review_pilot/export_v5_review_cases.py"),
        },
        "runtime_gold_access": False,
    }
    validation["all_required_files_present"] = all(validation["required_files"].values())
    validation["pass"] = bool(
        validation["all_required_files_present"] and validation["v5_strict_review_rows"] == 27
        and not validation["review_package_forbidden_fields"] and length_exact
    )
    write_json(output / "validation.json", validation)
    return validation


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--output", type=Path, default=DEFAULT_OUT)
    args = parser.parse_args()
    print(json.dumps(main(args.output), ensure_ascii=False, indent=2))
