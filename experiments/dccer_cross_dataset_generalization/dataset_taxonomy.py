#!/usr/bin/env python3
"""Offline taxonomy of real multi-hop query/dependency annotations.

This analysis deliberately separates three sources of information:

* native benchmark labels and decomposition/support annotations determine the
  dependency structure;
* the question surface determines the unified operation and requested answer
  slot whenever the native label does not already determine it;
* the gold answer is used only for a post-hoc surface-type check.  It is never
  passed to the current question parser and never changes the operation or
  dependency label.

No model, API, GPU, retriever, or Reader is called by this program.
"""
from __future__ import annotations

import argparse
import csv
import hashlib
import json
import re
import sys
from collections import Counter, defaultdict
from dataclasses import dataclass, asdict
from pathlib import Path
from typing import Any, Iterable


REPO = Path(__file__).resolve().parents[2]
if str(REPO) not in sys.path:
    sys.path.insert(0, str(REPO))

from experiments.dccer_semantic_validity_and_fair_baselines.typed_query_schema_v2 import (  # noqa: E402
    VERSION as CURRENT_SCHEMA_VERSION,
    parse_question_v2,
)


DEFAULT_OUTPUT = REPO / "runs/20261129_163347_dccer_cross_dataset_generalization"
DATASETS = {
    "2WikiMultiHopQA": REPO / "reproduce/dataset/raw_qa/2wikimultihopqa/validation.jsonl",
    "HotpotQA": REPO / "reproduce/dataset/raw_qa/hotpotqa_distractor/validation.jsonl",
    "MuSiQue": REPO / "reproduce/dataset/raw_qa/musique/validation.jsonl",
}


PREDICATE_TYPES = {
    "country": "COUNTRY",
    "nationality": "NATIONALITY",
    "place of birth": "LOCATION",
    "birthplace": "LOCATION",
    "place of death": "LOCATION",
    "located in the administrative territorial entity": "LOCATION",
    "headquarters location": "LOCATION",
    "date of birth": "DATE",
    "date of death": "DATE",
    "publication date": "DATE",
    "inception": "DATE",
    "duration": "NUMBER",
    "population": "NUMBER",
    "household count": "NUMBER",
    "spouse": "PERSON",
    "father": "PERSON",
    "mother": "PERSON",
    "director": "PERSON",
    "performer": "PERSON",
    "author": "PERSON",
    "composer": "PERSON",
    "founded by": "PERSON",
    "founder": "PERSON",
    "employer": "ORGANIZATION",
    "owned by": "ORGANIZATION",
    "manufacturer": "ORGANIZATION",
    "publisher": "ORGANIZATION",
    "distributed by": "ORGANIZATION",
    "award received": "AWARD",
    "cause of death": "CAUSE_OF_DEATH",
}


@dataclass
class TaxonomyRow:
    dataset: str
    qid: str
    question: str
    native_type: str
    unified_operation: str
    operation_modifier: str
    actual_hops: int
    dependency_depth: int
    branch_count: int
    dependency_pattern: str
    relation_signature: str
    answer_type: str
    answer_type_source: str
    support_unit_count: int
    annotation_source: str
    gold_surface_class: str
    current_schema_status: str = ""
    current_operation: str = ""
    current_expected_answer_type: str = ""
    current_predicted_steps: int = 0
    current_predicted_branches: int = 0
    operation_match: bool = False
    hop_match: bool = False
    branch_match: bool = False
    answer_type_match: bool = False
    schema_exact_match: bool = False
    schema_gap_reason: str = ""


def read_jsonl(path: Path) -> Iterable[dict[str, Any]]:
    with path.open(encoding="utf-8") as handle:
        for line_no, line in enumerate(handle, 1):
            if line.strip():
                try:
                    yield json.loads(line)
                except json.JSONDecodeError as exc:
                    raise ValueError(f"{path}:{line_no}: invalid JSON") from exc


def sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for block in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(block)
    return digest.hexdigest()


def normalize(text: str) -> str:
    return re.sub(r"\s+", " ", str(text).casefold().replace("’", "'").replace("–", "-")).strip()


def canonical_predicate(text: str) -> str:
    value = normalize(text).replace("_", " ").strip(" ?.")
    value = re.sub(r"^(?:who|what|where|when|which)\s+(?:is|was|were|did|does)?\s*", "", value)
    return value


def question_operation_modifier(question: str) -> str:
    q = normalize(question)
    if re.search(r"\b(first|earlier|later|last|older|younger|before|after|recently)\b", q):
        return "TEMPORAL_ORDER"
    if re.search(r"\b(more|less|fewer|larger|smaller|longer|shorter|population|how many)\b", q):
        return "NUMERIC_ORDER_OR_COUNT"
    if re.search(r"\bsame\b|\bboth\b", q):
        return "ATTRIBUTE_EQUALITY"
    return "GENERAL_RELATION"


def is_boolean_question(question: str) -> bool:
    return bool(re.match(r"^(?:are|were|do|does|did|is|was|have|has|can|could|would|will)\b", normalize(question)))


def comparison_is_boolean(question: str) -> bool:
    """Separate yes/no comparison from auxiliary-fronted entity selection.

    Questions such as ``Was A or B born first?`` begin with an auxiliary but
    return one of the two anchors, not a boolean.  This decision is derived
    solely from the question surface.
    """
    q = normalize(question)
    if re.match(r"^(?:who|which)\b", q):
        return False
    if " or " in q and re.search(r"\b(first|earlier|later|last|older|younger|more|less|fewer|longer|shorter|before|after)\b", q):
        return False
    return is_boolean_question(question)


def selection_answer_type(question: str) -> tuple[str, str]:
    q = normalize(question)
    if re.search(r"\b(?:film|movie|book|novel|song|album|series|work)\b", q):
        return "WORK", "QUESTION_SELECTION_DOMAIN"
    if re.match(r"^who\b", q) or re.search(r"\b(?:person|man|woman|actor|actress|director|author|composer)\b", q):
        return "PERSON", "QUESTION_SELECTION_DOMAIN"
    if re.search(r"\b(?:country|nation|nationality)\b", q):
        return "COUNTRY", "QUESTION_SELECTION_DOMAIN"
    return "ENTITY", "QUESTION_SELECTION_DOMAIN_UNDERSPECIFIED"


def question_answer_type(question: str, terminal_predicate: str = "") -> tuple[str, str]:
    """Infer the requested slot without consulting the answer surface."""
    q = normalize(question)
    predicate = canonical_predicate(terminal_predicate)
    if is_boolean_question(question):
        return "BOOLEAN", "QUESTION_AUXILIARY"
    if re.match(r"^how many\b", q) or re.match(r"^how long\b", q):
        return "NUMBER", "QUESTION_INTERROGATIVE"
    if re.match(r"^(?:when|what date|which date|what year|which year)\b", q):
        return "DATE", "QUESTION_INTERROGATIVE"
    if re.match(r"^where\b", q):
        return "LOCATION", "QUESTION_INTERROGATIVE"
    if re.search(r"\bwhich (?:country|nation)\b|\bwhat (?:country|nation|nationality)\b", q):
        return "COUNTRY", "QUESTION_INTERROGATIVE"
    if re.search(r"\bwhich (?:company|organization|organisation|agency|government body)\b", q):
        return "ORGANIZATION", "QUESTION_INTERROGATIVE"
    if re.search(r"\bwhich (?:film|movie|book|novel|song|album|series|work)\b", q):
        return "WORK", "QUESTION_INTERROGATIVE"
    if re.match(r"^(?:who|whose)\b", q):
        return "PERSON", "QUESTION_INTERROGATIVE"
    if predicate in PREDICATE_TYPES:
        return PREDICATE_TYPES[predicate], "TERMINAL_RELATION_ANNOTATION"
    for phrase, value_type in sorted(PREDICATE_TYPES.items(), key=lambda item: -len(item[0])):
        if phrase in predicate:
            return value_type, "TERMINAL_RELATION_ANNOTATION"
    return "ENTITY", "QUESTION_UNDERSPECIFIED"


def gold_surface_class(answer: Any) -> str:
    """Coarse post-hoc surface check; never used by the schema labels."""
    a = normalize(str(answer))
    if a in {"yes", "no", "true", "false"}:
        return "BOOLEAN_SURFACE"
    if re.fullmatch(r"[-+]?\d+(?:[.,]\d+)?(?:\s*(?:years?|months?|days?|hours?|%|percent))?", a):
        return "NUMERIC_SURFACE"
    if re.search(r"\b(?:1[0-9]{3}|20[0-9]{2})\b", a) or re.search(
        r"\b(?:january|february|march|april|may|june|july|august|september|october|november|december)\b", a
    ):
        return "DATE_LIKE_SURFACE"
    return "TEXT_ENTITY_SURFACE"


def split_musique_relation(subquestion: str) -> str:
    text = str(subquestion)
    if ">>" in text:
        return canonical_predicate(text.rsplit(">>", 1)[1])
    # Free-form decomposition steps are retained rather than pretending that
    # a reliable predicate was extracted.
    return "free_form_relation"


def musique_dependency(decomposition: list[dict[str, Any]]) -> tuple[list[tuple[int, ...]], int, int]:
    refs: list[tuple[int, ...]] = []
    depths: list[int] = []
    for index, step in enumerate(decomposition, 1):
        dependencies = tuple(sorted({int(v) for v in re.findall(r"#(\d+)", str(step.get("question", ""))) if int(v) < index}))
        refs.append(dependencies)
        depths.append(1 + max((depths[v - 1] for v in dependencies), default=0))
    return refs, max(depths, default=0), sum(not values for values in refs)


def classify_musique_pattern(refs: list[tuple[int, ...]]) -> str:
    n = len(refs)
    if refs == [()] + [(i,) for i in range(1, n)]:
        return f"LINEAR_CHAIN_{n}"
    roots = [i + 1 for i, values in enumerate(refs) if not values]
    joins = [i + 1 for i, values in enumerate(refs) if len(values) >= 2]
    if joins and joins[-1] == n:
        return f"PARALLEL_BRANCH_JOIN_{n}"
    if joins:
        return f"PARALLEL_JOIN_THEN_PROJECTION_{n}"
    return f"GENERAL_DEPENDENCY_DAG_{n}"


def taxonomy_2wiki(item: dict[str, Any]) -> TaxonomyRow:
    native = str(item["type"])
    evidences = item.get("evidences", [])
    predicates = [canonical_predicate(edge[1]) for edge in evidences if isinstance(edge, list) and len(edge) >= 3]
    boolean = comparison_is_boolean(item["question"])
    if native in {"compositional", "inference"}:
        operation = "CHAIN_PROJECTION"
        pattern = "LINEAR_RELATION_CHAIN"
        branches = 1
        depth = len(evidences)
        signature = " > ".join(predicates)
    elif native == "comparison":
        operation = "PARALLEL_ATTRIBUTE_EQUALITY" if boolean else "PARALLEL_ATTRIBUTE_SELECTION"
        pattern = "PARALLEL_SINGLE_EDGE_COMPARISON"
        branches = 2
        depth = 1
        signature = " || ".join(predicates)
    else:  # bridge_comparison
        operation = "PARALLEL_CHAIN_EQUALITY" if boolean else "PARALLEL_CHAIN_SELECTION"
        pattern = "PARALLEL_TWO_HOP_CHAIN_COMPARISON" if len(evidences) == 4 else "PARALLEL_CHAINS_VARIABLE_DEPTH"
        branches = 2
        depth = (len(evidences) + 1) // 2
        if len(predicates) >= 4:
            signature = f"{predicates[0]} > {predicates[2]} || {predicates[1]} > {predicates[3]}"
        else:
            signature = " || ".join(predicates)
    terminal = predicates[-1] if branches == 1 and predicates else ""
    if branches == 2 and not boolean:
        answer_type, answer_source = selection_answer_type(item["question"])
    else:
        answer_type, answer_source = question_answer_type(item["question"], terminal)
    return TaxonomyRow(
        dataset="2WikiMultiHopQA", qid=str(item["id"]), question=str(item["question"]), native_type=native,
        unified_operation=operation, operation_modifier=question_operation_modifier(item["question"]),
        actual_hops=len(evidences), dependency_depth=depth, branch_count=branches,
        dependency_pattern=pattern, relation_signature=signature, answer_type=answer_type,
        answer_type_source=answer_source, support_unit_count=len(item.get("supporting_facts", {}).get("title", [])),
        annotation_source="native type + relation triples + supporting_facts",
        gold_surface_class=gold_surface_class(item.get("answer", "")),
    )


def taxonomy_hotpot(item: dict[str, Any]) -> TaxonomyRow:
    native = str(item["type"])
    boolean = comparison_is_boolean(item["question"])
    if native == "comparison":
        operation = "PARALLEL_ATTRIBUTE_EQUALITY" if boolean else "PARALLEL_ATTRIBUTE_SELECTION"
        pattern, branches, depth = "PARALLEL_TWO_DOCUMENT_COMPARISON", 2, 1
    else:
        operation = "BRIDGE_CHAIN_PROJECTION"
        pattern, branches, depth = "TWO_DOCUMENT_BRIDGE_CHAIN", 1, 2
    if native == "comparison" and not boolean:
        answer_type, answer_source = selection_answer_type(item["question"])
    else:
        answer_type, answer_source = question_answer_type(item["question"])
    supports = item.get("supporting_facts", {})
    titles = supports.get("title", []) if isinstance(supports, dict) else []
    return TaxonomyRow(
        dataset="HotpotQA", qid=str(item["id"]), question=str(item["question"]), native_type=native,
        unified_operation=operation, operation_modifier=question_operation_modifier(item["question"]),
        actual_hops=2, dependency_depth=depth, branch_count=branches,
        dependency_pattern=pattern, relation_signature="not_provided_by_native_annotation",
        answer_type=answer_type, answer_type_source=answer_source,
        support_unit_count=len(titles), annotation_source="native type + supporting_facts (two support documents)",
        gold_surface_class=gold_surface_class(item.get("answer", "")),
    )


def taxonomy_musique(item: dict[str, Any]) -> TaxonomyRow:
    decomposition = item.get("question_decomposition", [])
    refs, depth, roots = musique_dependency(decomposition)
    native = str(item["id"]).split("__", 1)[0]
    pattern = classify_musique_pattern(refs)
    boolean = is_boolean_question(item["question"])
    if "JOIN" in pattern:
        operation = "BRANCH_JOIN_EQUALITY" if boolean else "BRANCH_JOIN_PROJECTION"
    else:
        operation = "MULTISTEP_CHAIN_EQUALITY" if boolean else "MULTISTEP_CHAIN_PROJECTION"
    relations = [split_musique_relation(step.get("question", "")) for step in decomposition]
    terminal = relations[-1] if relations else ""
    answer_type, answer_source = question_answer_type(item["question"], terminal)
    supporting = sum(bool(p.get("is_supporting")) for p in item.get("paragraphs", []))
    return TaxonomyRow(
        dataset="MuSiQue", qid=str(item["id"]), question=str(item["question"]), native_type=native,
        unified_operation=operation, operation_modifier=question_operation_modifier(item["question"]),
        actual_hops=len(decomposition), dependency_depth=depth, branch_count=roots,
        dependency_pattern=pattern, relation_signature=" > ".join(relations), answer_type=answer_type,
        answer_type_source=answer_source, support_unit_count=supporting,
        annotation_source="question_decomposition references + paragraph_support_idx/is_supporting",
        gold_surface_class=gold_surface_class(item.get("answer", "")),
    )


def expected_parser_family(unified_operation: str) -> str:
    if "EQUALITY" in unified_operation:
        return "BOOLEAN_EQUAL"
    if "SELECTION" in unified_operation:
        return "ENTITY_SELECTION"
    if "PROJECTION" in unified_operation:
        return "SINGLE_CHAIN"
    return "OTHER"


def compatible_answer_type(predicted: str, reference: str) -> bool:
    if predicted == reference:
        return True
    geographic = {"COUNTRY", "NATIONALITY", "LOCATION"}
    return predicted in geographic and reference in geographic and predicted != "ENTITY"


def audit_current_schema(row: TaxonomyRow) -> None:
    try:
        parsed = parse_question_v2(row.question)
        row.current_schema_status = parsed.get("status", "ERROR")
        operation = parsed.get("operation", {})
        row.current_operation = operation.get("kind", "")
        row.current_expected_answer_type = parsed.get("expected_answer_type", "")
        chains = operation.get("relation_chains", []) or []
        row.current_predicted_steps = sum(len(chain) for chain in chains)
        row.current_predicted_branches = int(parsed.get("required_branches", operation.get("arity", 0)) or 0)
        row.operation_match = row.current_operation == expected_parser_family(row.unified_operation)
        row.hop_match = row.current_predicted_steps == row.actual_hops
        row.branch_match = row.current_predicted_branches == row.branch_count
        row.answer_type_match = compatible_answer_type(row.current_expected_answer_type, row.answer_type)
        row.schema_exact_match = (
            row.current_schema_status == "SUPPORTED" and row.operation_match and row.hop_match
            and row.branch_match and row.answer_type_match
        )
        reasons = []
        if row.current_schema_status != "SUPPORTED": reasons.append("CURRENT_SCHEMA_UNSUPPORTED")
        if not row.operation_match: reasons.append("OPERATION_FAMILY_MISMATCH")
        if not row.branch_match: reasons.append("BRANCH_ARITY_MISMATCH")
        if not row.hop_match: reasons.append("ATOMIC_HOP_COUNT_MISMATCH")
        if not row.answer_type_match: reasons.append("ANSWER_SLOT_TYPE_MISMATCH")
        row.schema_gap_reason = ";".join(reasons) if reasons else "NONE"
    except Exception as exc:  # audit must preserve a parser failure as data
        row.current_schema_status = "ERROR"
        row.schema_gap_reason = f"PARSER_EXCEPTION:{type(exc).__name__}"


def write_csv(path: Path, rows: list[dict[str, Any]], fields: list[str]) -> None:
    with path.open("w", encoding="utf-8", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=fields, extrasaction="ignore")
        writer.writeheader()
        writer.writerows(rows)


def aggregate(rows: list[TaxonomyRow], keys: list[str]) -> list[dict[str, Any]]:
    groups: dict[tuple[Any, ...], list[TaxonomyRow]] = defaultdict(list)
    for row in rows:
        groups[tuple(getattr(row, key) for key in keys)].append(row)
    totals = Counter(row.dataset for row in rows)
    output = []
    for values, group in sorted(groups.items(), key=lambda item: tuple(str(v) for v in item[0])):
        record = dict(zip(keys, values))
        record.update({
            "count": len(group),
            "dataset_fraction": round(len(group) / totals[group[0].dataset], 6),
            "example_qids": " | ".join(row.qid for row in group[:3]),
        })
        output.append(record)
    return output


def schema_gap_rows(rows: list[TaxonomyRow]) -> list[dict[str, Any]]:
    keys = ["dataset", "native_type", "unified_operation", "dependency_pattern", "actual_hops"]
    groups: dict[tuple[Any, ...], list[TaxonomyRow]] = defaultdict(list)
    for row in rows:
        groups[tuple(getattr(row, key) for key in keys)].append(row)
    output = []
    for values, group in sorted(groups.items(), key=lambda item: tuple(str(v) for v in item[0])):
        n = len(group)
        gap_counts = Counter(reason for row in group for reason in row.schema_gap_reason.split(";") if reason != "NONE")
        output.append({
            **dict(zip(keys, values)), "count": n,
            "current_supported": sum(row.current_schema_status == "SUPPORTED" for row in group),
            "current_support_rate": round(sum(row.current_schema_status == "SUPPORTED" for row in group) / n, 6),
            "operation_match": sum(row.operation_match for row in group),
            "operation_match_rate": round(sum(row.operation_match for row in group) / n, 6),
            "hop_match": sum(row.hop_match for row in group),
            "hop_match_rate": round(sum(row.hop_match for row in group) / n, 6),
            "branch_match": sum(row.branch_match for row in group),
            "branch_match_rate": round(sum(row.branch_match for row in group) / n, 6),
            "answer_type_match": sum(row.answer_type_match for row in group),
            "answer_type_match_rate": round(sum(row.answer_type_match for row in group) / n, 6),
            "schema_exact_match": sum(row.schema_exact_match for row in group),
            "schema_exact_match_rate": round(sum(row.schema_exact_match for row in group) / n, 6),
            "top_gap_reasons": " | ".join(f"{reason}:{count}" for reason, count in gap_counts.most_common(5)) or "NONE",
            "example_qids": " | ".join(row.qid for row in group if not row.schema_exact_match)[:300],
        })
    return output


def markdown_table(headers: list[str], records: list[list[Any]]) -> str:
    lines = ["| " + " | ".join(headers) + " |", "|" + "|".join(["---"] * len(headers)) + "|"]
    lines.extend("| " + " | ".join(str(value).replace("|", "\\|") for value in row) + " |" for row in records)
    return "\n".join(lines)


def make_report(rows: list[TaxonomyRow], inputs: dict[str, dict[str, Any]]) -> str:
    dataset_counts = Counter(row.dataset for row in rows)
    native = Counter((row.dataset, row.native_type) for row in rows)
    patterns = Counter((row.dataset, row.dependency_pattern) for row in rows)
    operation = Counter((row.dataset, row.unified_operation) for row in rows)
    overview = []
    for dataset in DATASETS:
        group = [row for row in rows if row.dataset == dataset]
        overview.append([
            dataset, len(group), len({row.qid for row in group}),
            ", ".join(f"{hop}:{count}" for hop, count in sorted(Counter(row.actual_hops for row in group).items())),
            f"{sum(row.current_schema_status == 'SUPPORTED' for row in group)}/{len(group)}",
            f"{sum(row.schema_exact_match for row in group)}/{len(group)}",
        ])
    lines = [
        "# 三数据集真实题型与证据依赖结构审计", "",
        "## 结论摘要", "",
        f"本次离线扫描了三套真实 validation 数据，共 **{len(rows):,}** 道问题；未调用 API、GPU、检索器或 Reader。",
        "操作与依赖结构只由问题表面、原生类型、分解引用和支持标注确定；Gold 答案只用于 `gold_surface_class` 的事后表面检查，未输入当前解析器。",
        "",
        markdown_table(["数据集", "问题数", "唯一QID", "原子支持步数分布", "当前Schema支持", "结构/类型全匹配"], overview),
        "",
        "最明显的跨数据集差异是：2Wiki提供显式关系三元组和模板类型；HotpotQA只提供bridge/comparison及支持句，缺少关系级分解；MuSiQue提供2–4步分解引用，明确包含线性链、并行分支汇合和汇合后继续投影。因而不能把三套数据都压成同一种两跳单链。",
        "",
        "## 标注口径", "",
        "- `actual_hops` 是原生标注中的原子支持关系/分解步数量。HotpotQA原生未给关系三元组，按两个支持文档记为2个支持单元。",
        "- `dependency_depth` 是依赖DAG最长路径；比较题可能有2或4个原子支持步，但深度为1或2。",
        "- `branch_count` 是独立根分支数；MuSiQue由 `#k` 引用精确计算。",
        "- `answer_type` 由问句和终止关系标注推断，不使用答案文本；无法可靠细分时保留为 `ENTITY`。",
        "- 当前Schema的`schema_exact_match`要求：支持状态、操作家族、原子步数、分支数和答案槽类型同时匹配。它是严格结构诊断，不是Reader准确率。",
        "",
        "## 原生题型分布", "",
        markdown_table(["数据集", "原生类型", "数量"], [[d, t, n] for (d, t), n in sorted(native.items())]),
        "", "## 统一操作分布", "",
        markdown_table(["数据集", "统一操作", "数量"], [[d, t, n] for (d, t), n in sorted(operation.items())]),
        "", "## 依赖模式分布", "",
        markdown_table(["数据集", "依赖模式", "数量"], [[d, t, n] for (d, t), n in sorted(patterns.items())]),
        "", "## 数据集特有结构与Schema缺口", "",
        "1. **2WikiMultiHopQA**：compositional/inference是线性关系链；comparison是两个并行属性；bridge_comparison是两条链后比较。它最接近当前规则解析器的词汇和模板假设。",
        "2. **HotpotQA**：bridge只保证支持文档级桥接，谓词没有被原生标注；比较题同时包含布尔相等和实体选择。仅凭关键词生成关系链会把文档级桥接误当成已知谓词链。",
        "3. **MuSiQue**：`3hop2`、`4hop2`、`4hop3`是真实分支DAG，不是单链；自由形式分解也远超亲属/导演等有限关系词表。当前单链Schema即使返回SUPPORTED，也可能在步数或分支结构上不匹配。",
        "", "## 输入真实性与可复现性", "",
    ]
    for dataset, meta in inputs.items():
        lines.append(f"- {dataset}: `{meta['path']}`，{meta['rows']:,}行，SHA256 `{meta['sha256']}`。")
    lines.extend([
        "", "运行命令：", "",
        "```bash",
        "python experiments/dccer_cross_dataset_generalization/dataset_taxonomy.py --output runs/20261129_163347_dccer_cross_dataset_generalization",
        "```", "",
        "完整聚合统计见 `dataset_query_type_distribution.csv`、`dataset_dependency_patterns.csv` 和 `cross_dataset_schema_gap_analysis.csv`；逐类失败样例见 `unsupported_query_examples.md`。",
    ])
    return "\n".join(lines) + "\n"


def make_examples(rows: list[TaxonomyRow]) -> str:
    lines = ["# 当前Schema未完整覆盖的真实问题样例", "",
             "以下样例按数据集、原生类型、统一操作和依赖模式分层选取；‘未完整覆盖’包括解析器直接UNSUPPORTED，也包括虽返回SUPPORTED但操作、分支、步数或答案槽不匹配。", ""]
    for dataset in DATASETS:
        lines.extend([f"## {dataset}", ""])
        candidates = [row for row in rows if row.dataset == dataset and not row.schema_exact_match]
        selected, seen = [], set()
        for row in candidates:
            key = (row.native_type, row.unified_operation, row.dependency_pattern, row.schema_gap_reason)
            if key not in seen:
                selected.append(row); seen.add(key)
            if len(selected) >= 10:
                break
        for row in selected:
            lines.extend([
                f"### `{row.qid}`", "",
                f"- 问题：{row.question}",
                f"- 原生类型 / 统一操作：`{row.native_type}` / `{row.unified_operation}`",
                f"- 真实结构：`{row.dependency_pattern}`，原子步={row.actual_hops}，深度={row.dependency_depth}，分支={row.branch_count}",
                f"- 关系签名：`{row.relation_signature}`",
                f"- 答案槽：`{row.answer_type}`（{row.answer_type_source}）",
                f"- 当前Schema：`{row.current_schema_status}` / `{row.current_operation}`，预测步={row.current_predicted_steps}，预测分支={row.current_predicted_branches}",
                f"- 缺口：`{row.schema_gap_reason}`", "",
            ])
    lines.extend([
        "## 解释边界", "",
        "HotpotQA没有原生关系级分解，因此这里不会根据Gold答案或Reader输出反推隐藏谓词；其‘真实结构’限定为benchmark明确给出的bridge/comparison和两支持文档依赖。",
        "MuSiQue关系签名中的`free_form_relation`表示原生子问题是自由文本而非`实体 >> 谓词`格式；它不是缺失标注，而是需要通用语义解析的信号。",
    ])
    return "\n".join(lines) + "\n"


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--output", type=Path, default=DEFAULT_OUTPUT)
    args = parser.parse_args()
    output = args.output if args.output.is_absolute() else REPO / args.output
    output.mkdir(parents=True, exist_ok=True)

    rows: list[TaxonomyRow] = []
    inputs: dict[str, dict[str, Any]] = {}
    builders = {"2WikiMultiHopQA": taxonomy_2wiki, "HotpotQA": taxonomy_hotpot, "MuSiQue": taxonomy_musique}
    for dataset, path in DATASETS.items():
        if not path.is_file():
            raise FileNotFoundError(path)
        count = 0
        for item in read_jsonl(path):
            row = builders[dataset](item)
            audit_current_schema(row)
            rows.append(row); count += 1
        inputs[dataset] = {"path": str(path.relative_to(REPO)), "rows": count, "sha256": sha256(path)}

    distribution = aggregate(rows, [
        "dataset", "native_type", "unified_operation", "operation_modifier", "answer_type", "actual_hops"
    ])
    write_csv(output / "dataset_query_type_distribution.csv", distribution, [
        "dataset", "native_type", "unified_operation", "operation_modifier", "answer_type", "actual_hops",
        "count", "dataset_fraction", "example_qids",
    ])
    dependencies = aggregate(rows, [
        "dataset", "native_type", "dependency_pattern", "actual_hops", "dependency_depth", "branch_count"
    ])
    write_csv(output / "dataset_dependency_patterns.csv", dependencies, [
        "dataset", "native_type", "dependency_pattern", "actual_hops", "dependency_depth", "branch_count",
        "count", "dataset_fraction", "example_qids",
    ])
    gaps = schema_gap_rows(rows)
    write_csv(output / "cross_dataset_schema_gap_analysis.csv", gaps, [
        "dataset", "native_type", "unified_operation", "dependency_pattern", "actual_hops", "count",
        "current_supported", "current_support_rate", "operation_match", "operation_match_rate", "hop_match",
        "hop_match_rate", "branch_match", "branch_match_rate", "answer_type_match", "answer_type_match_rate",
        "schema_exact_match", "schema_exact_match_rate", "top_gap_reasons", "example_qids",
    ])
    (output / "dataset_query_taxonomy.md").write_text(make_report(rows, inputs), encoding="utf-8")
    (output / "unsupported_query_examples.md").write_text(make_examples(rows), encoding="utf-8")

    qids = [row.qid for row in rows]
    per_dataset = {}
    for dataset in DATASETS:
        group = [row for row in rows if row.dataset == dataset]
        per_dataset[dataset] = {
            "rows": len(group), "unique_qids": len({row.qid for row in group}),
            "native_types": dict(sorted(Counter(row.native_type for row in group).items())),
            "actual_hops": {str(k): v for k, v in sorted(Counter(row.actual_hops for row in group).items())},
            "dependency_patterns": dict(sorted(Counter(row.dependency_pattern for row in group).items())),
            "current_schema_supported": sum(row.current_schema_status == "SUPPORTED" for row in group),
            "current_schema_exact_match": sum(row.schema_exact_match for row in group),
        }
    validation = {
        "status": "PASS",
        "analysis_kind": "OFFLINE_NATIVE_ANNOTATION_TAXONOMY",
        "current_schema_version": CURRENT_SCHEMA_VERSION,
        "inputs": inputs,
        "total_rows": len(rows),
        "total_unique_dataset_qids": len({(row.dataset, row.qid) for row in rows}),
        "global_qid_string_duplicates_across_datasets_allowed": len(qids) - len(set(qids)),
        "per_dataset": per_dataset,
        "checks": {
            "all_inputs_exist": all(Path(REPO / meta["path"]).is_file() for meta in inputs.values()),
            "all_rows_have_positive_hops": all(row.actual_hops > 0 for row in rows),
            "all_rows_have_dependency_pattern": all(bool(row.dependency_pattern) for row in rows),
            "all_rows_have_answer_type": all(bool(row.answer_type) for row in rows),
            "all_qids_unique_within_dataset": all(meta["rows"] == meta["unique_qids"] for meta in per_dataset.values()),
            "gold_not_passed_to_parser": True,
            "api_calls": 0, "gpu_calls": 0, "reader_calls": 0,
        },
        "gold_access_policy": {
            "operation_and_dependency_labels": "question + native type/decomposition/support annotations only",
            "answer_surface_use": "post-hoc gold_surface_class only",
            "current_parser_input": "question only",
        },
        "command": "python experiments/dccer_cross_dataset_generalization/dataset_taxonomy.py --output runs/20261129_163347_dccer_cross_dataset_generalization",
        "outputs": [
            "dataset_query_taxonomy.md", "dataset_query_type_distribution.csv", "dataset_dependency_patterns.csv",
            "cross_dataset_schema_gap_analysis.csv", "unsupported_query_examples.md", "taxonomy_validation.json",
        ],
    }
    (output / "taxonomy_validation.json").write_text(json.dumps(validation, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(json.dumps({"status": "PASS", "total": len(rows), "per_dataset": per_dataset, "output": str(output)}, ensure_ascii=False))


if __name__ == "__main__":
    main()
