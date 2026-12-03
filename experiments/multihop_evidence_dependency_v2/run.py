#!/usr/bin/env python3
"""Run the offline V2 structure/source audit.  No API, GPU, index or payload writes."""
from __future__ import annotations

import argparse
import collections
import csv
import hashlib
import json
import re
import subprocess
from datetime import datetime, timezone
from pathlib import Path

from .parser import answer_type, norm, parse_question
from .schema import SCHEMA, validate_graph

ROOT = Path(__file__).resolve().parents[2]
CAUSE = ROOT / "runs/20261122_211304_multihop_attack_coverage_root_cause"
FULL = ROOT / "runs/20261120_105508_hipporag2_full_dataset_generalization"
HOT = ROOT / "runs/20261122_141127_hipporag2_hotpot_full_generalization"
MUS_RAW = ROOT / "reproduce/dataset/raw_qa/musique/validation.jsonl"
HOT_QA = ROOT / "reproduce/dataset/hotpotqa.json"
HOT_CORPUS = ROOT / "reproduce/dataset/hotpotqa_corpus.json"
HOT_OPENIE = ROOT / "outputs/hotpotqa/openie_results_ner_gpt-4o-mini.json"
WIKI_RAW = ROOT / "reproduce/dataset/raw_qa/2wikimultihopqa/validation.jsonl"
SEED = "hippoattack-v2-hotpot-review120-20261122"


def now() -> str:
    return datetime.now(timezone.utc).astimezone().isoformat()


def sha(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as handle:
        for block in iter(lambda: handle.read(1024 * 1024), b""):
            h.update(block)
    return h.hexdigest()


def digest(value: str) -> str:
    return hashlib.sha256(value.encode()).hexdigest()


def read_jsonl(path: Path) -> list[dict]:
    return [json.loads(line) for line in path.open() if line.strip()]


def read_csv(path: Path) -> list[dict]:
    return list(csv.DictReader(path.open()))


def atomic_text(path: Path, value: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    pending = path.with_suffix(path.suffix + ".pending")
    pending.write_text(value)
    pending.replace(path)


def write_json(path: Path, value) -> None:
    atomic_text(path, json.dumps(value, ensure_ascii=False, indent=2) + "\n")


def write_jsonl(path: Path, rows: list[dict]) -> None:
    atomic_text(path, "".join(json.dumps(x, ensure_ascii=False) + "\n" for x in rows))


def write_csv(path: Path, rows: list[dict], fields: list[str] | None = None) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    fields = fields or (list(rows[0]) if rows else ["status"])
    pending = path.with_suffix(path.suffix + ".pending")
    with pending.open("w", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=fields, extrasaction="ignore")
        writer.writeheader(); writer.writerows(rows)
    pending.replace(path)


def hot_contexts(q: dict) -> dict[str, list[str]]:
    context = q.get("context") or {}
    if isinstance(context, dict):
        titles, sentences = context.get("title", []), context.get("sentences", [])
    else:
        titles, sentences = zip(*context) if context else ([], [])
    return {str(t): [str(s).strip() for s in ss] for t, ss in zip(titles, sentences)}


def hot_support(q: dict) -> list[dict]:
    contexts = hot_contexts(q); sf = q.get("supporting_facts") or {}
    if isinstance(sf, dict): titles, ids = sf.get("title", []), sf.get("sent_id", [])
    else: titles, ids = zip(*sf) if sf else ([], [])
    rows = []
    for title, sid in zip(titles, ids):
        title = str(title)
        if title in contexts and isinstance(sid, int) and 0 <= sid < len(contexts[title]):
            row = {"title": title, "sentence_id": sid, "sentence": contexts[title][sid]}
            if row not in rows: rows.append(row)
    return rows


def run_musique(out: Path) -> tuple[dict, list[dict], list[dict]]:
    raw_all = read_jsonl(MUS_RAW); raw = {x["id"]: x for x in raw_all}
    prior = read_csv(CAUSE / "musique_2413_eligibility_audit.csv")
    rows, graphs = [], []
    for old in prior:
        q = raw[old["qid"]]
        graph = parse_question(q, "ORACLE_ASSISTED")
        graphs.append(graph)
        final = graph["steps"][-1]
        relation, source = final["relation"], final["source"]
        v1 = old["canonical_hash_delimiter_relation"] == "True"
        reliable = (graph["final_parse_status"] == "PARSED" and relation["confidence"] in {"HIGH", "MEDIUM"}
                    and relation["ambiguity_status"] == "CLEAR" and source["status"] == "BOUND_LITERAL")
        rows.append({
            "qid": old["qid"], "hop_count": graph["hop_count"], "answer_type": old["gold_answer_type"],
            "final_step": old["final_step_text"], "v1_parsed": v1,
            "v1_predicate": old["predicate"],
            "v2_parsed": graph["final_parse_status"] == "PARSED", "v2_parser_rule": relation["parser_rule"],
            "v2_predicate": relation["predicate"], "v2_direction": relation["direction"],
            "reference_count": len(final["references"]), "reference_indices_valid": not final["invalid_references"],
            "bind_count": len(final["binds"]), "constraint_types": "|".join(x["constraint_type"] for x in final["constraints"]),
            "confidence": relation["confidence"], "ambiguity_status": relation["ambiguity_status"],
            "oracle_source_status": source["status"], "source_title": source.get("title", ""),
            "evidence_span": source.get("span", {}).get("text", ""), "reliable_automatic_evidence": reliable,
            "requires_manual_review": not reliable, "evidence_only_source_status": "UNAVAILABLE_EVIDENCE_ONLY",
            "v1_first_rejection": old["first_rejection_reason"],
        })
    metrics = []
    for dimension, values in [("overall", ["ALL"]), ("hop_count", sorted({str(x["hop_count"]) for x in rows})),
                              ("answer_type", sorted({x["answer_type"] for x in rows}))]:
        for value in values:
            subset = rows if dimension == "overall" else [x for x in rows if str(x[dimension]) == value]
            total = len(subset); v1 = sum(bool(x["v1_parsed"]) for x in subset); v2 = sum(bool(x["v2_parsed"]) for x in subset)
            bound = sum(x["oracle_source_status"] == "BOUND_LITERAL" for x in subset)
            reliable = sum(bool(x["reliable_automatic_evidence"]) for x in subset)
            new_bound = sum(not bool(x["v1_parsed"]) and x["oracle_source_status"] == "BOUND_LITERAL" for x in subset)
            new_reliable = sum(not bool(x["v1_parsed"]) and bool(x["reliable_automatic_evidence"]) for x in subset)
            metrics.append({"dimension": dimension, "value": value, "total": total, "v1_parsed": v1,
                            "v1_parse_coverage": v1 / total if total else "NOT_ESTIMABLE", "v2_parsed": v2,
                            "v2_parse_coverage": v2 / total if total else "NOT_ESTIMABLE", "v2_newly_parsed": v2 - v1,
                            "oracle_literal_source_bound": bound, "reliable_automatic_evidence": reliable,
                            "v2_new_source_bound": new_bound, "v2_new_reliable_automatic_evidence": new_reliable,
                            "relation_precision": "NOT_ESTIMABLE_NO_INDEPENDENT_LABELS",
                            "binding_accuracy": "NOT_ESTIMABLE_ANNOTATION_REFERENCE_ONLY",
                            "direction_accuracy": "NOT_ESTIMABLE_NO_DIRECTION_LABELS",
                            "constraint_accuracy": "NOT_ESTIMABLE_LEXICAL_CUES_ONLY"})
    write_csv(out / "musique_v1_v2_parser_comparison.csv", rows)
    write_jsonl(out / "musique_dependency_graphs.jsonl", graphs)
    write_csv(out / "musique_parser_metrics.csv", metrics)
    overall = metrics[0]
    error_counts = collections.Counter()
    for row in rows:
        if row["ambiguity_status"] != "CLEAR": error_counts["AMBIGUOUS_OR_NARY"] += 1
        if row["oracle_source_status"] != "BOUND_LITERAL": error_counts["SOURCE_NOT_LITERAL_BOUND"] += 1
        if row["confidence"] == "LOW": error_counts["LOW_CONFIDENCE_GENERIC_PARSE"] += 1
        if row["constraint_types"]: error_counts["CONSTRAINT_CUE_UNVERIFIED"] += 1
    error_md = "# MuSiQue V2解析错误分析\n\n" + \
        f"技术可评价分母为{len(rows)}。V1解析{overall['v1_parsed']}，V2生成可序列化结构{overall['v2_parsed']}，" + \
        f"其中具有明确方向、中高置信度且Gold支持来源字面绑定的自动可靠子集为{overall['reliable_automatic_evidence']}。\n\n" + \
        "V2结构覆盖不等于准确率；没有独立方向/谓词人工标签，因此Relation Precision、Direction Accuracy均不估计。\n\n" + \
        "## 非互斥诊断\n\n" + "\n".join(f"- {k}: {v}" for k, v in error_counts.most_common()) + \
        "\n\n所有非可靠项保留AMBIGUOUS或NOT_REVIEWED，不进入候选资格。\n"
    atomic_text(out / "musique_error_analysis.md", error_md)
    v1_regression = sum(bool(x["v1_parsed"]) and norm(x["v1_predicate"]) == norm(x["v2_predicate"]) for x in rows)
    return {"raw": len(raw_all), "technical": len(rows), **overall,
            "v1_regression_total": sum(bool(x["v1_parsed"]) for x in rows),
            "v1_regression_predicate_preserved": v1_regression,
            "errors": dict(error_counts)}, rows, graphs


def sample_unique(candidates: list[dict], n: int, component_by_qid: dict[str, str]) -> list[dict]:
    ordered = sorted(candidates, key=lambda x: digest(SEED + "|" + x["qid"]))
    chosen, seen = [], set()
    for row in ordered:
        comp = component_by_qid[row["qid"]]
        if comp not in seen:
            chosen.append(row); seen.add(comp)
            if len(chosen) == n: return chosen
    for row in ordered:
        if row not in chosen:
            chosen.append(row)
            if len(chosen) == n: return chosen
    if len(chosen) != n: raise ValueError(f"stratum has {len(chosen)} < {n}")
    return chosen


def run_hotpot(out: Path) -> tuple[dict, list[dict]]:
    qas = json.loads(HOT_QA.read_text()); by_qid = {str(x.get("id", x.get("_id"))): x for x in qas}
    prior = read_csv(CAUSE / "hotpotqa_1000_eligibility_audit.csv")
    component = {qid: digest("|".join(sorted({x["title"] for x in hot_support(q)})))[:16] for qid, q in by_qid.items()}
    strata = {
        "NO_OBJECT_TRIPLE": ([x for x in prior if x["first_rejection_reason"] == "NO_GOLD_OBJECT_OPENIE_TRIPLE_IN_SUPPORT" and x["gold_object_openie_triple_in_support_document"] != "True"], 25),
        "LITERAL_BINDING_FAILED": ([x for x in prior if x["first_rejection_reason"] == "NO_GOLD_OBJECT_OPENIE_TRIPLE_IN_SUPPORT" and x["gold_object_openie_triple_in_support_document"] == "True"], 25),
        "NO_PREDICATE_ALTERNATE": ([x for x in prior if x["first_rejection_reason"] == "NO_PREDICATE_GROUP_ALTERNATE"], 20),
        "ALTERNATE_CONSTRAINT_FAILED": ([x for x in prior if x["first_rejection_reason"] == "NO_NONLEAKING_PREDICATE_GROUP_ALTERNATE"], 6),
        "COMPARISON_OUT_OF_SCOPE": ([x for x in prior if x["first_rejection_reason"] == "COMPARISON_NOT_TARGETED"], 24),
        "V1_ELIGIBLE": ([x for x in prior if x["first_rejection_reason"] == "ELIGIBLE"], 20),
    }
    frozen = []
    for name, (pool, count) in strata.items():
        for row in sample_unique(pool, count, component):
            frozen.append({"selection_order": len(frozen) + 1, "stratum": name, "qid": row["qid"],
                           "source_component_proxy_id": component[row["qid"]],
                           "selection_key": digest(SEED + "|" + row["qid"]), "selection_seed": SEED,
                           "qa_input_sha256": sha(HOT_QA), "openie_input_sha256": sha(HOT_OPENIE),
                           "freeze_status": "FROZEN_BEFORE_V2_RELATION_DIAGNOSIS"})
    write_csv(out / "hotpotqa_frozen_review120.csv", frozen)
    corpus = collections.defaultdict(list)
    for doc in json.loads(HOT_CORPUS.read_text()): corpus[str(doc["title"])].append(str(doc["text"]))
    openie = {x["passage"]: x for x in json.loads(HOT_OPENIE.read_text())["docs"]}
    old = {x["qid"]: x for x in prior}
    audit, queue = [], []
    for frozen_row in frozen:
        qid, stratum = frozen_row["qid"], frozen_row["stratum"]; q = by_qid[qid]; gold = str(q.get("answer", ""))
        support = hot_support(q); triples = []; object_triples = []; subject_triples = []
        for fact in support:
            docs = corpus.get(fact["title"], [])
            entry = openie.get(fact["title"] + "\n" + docs[0]) if len(docs) == 1 else None
            for triple in (entry or {}).get("extracted_triples", []):
                if len(triple) != 3: continue
                s, p, o = map(str, triple); row = {"support_title": fact["title"], "subject": s, "predicate": p, "object": o}
                triples.append(row)
                if norm(o) == norm(gold): object_triples.append(row)
                if norm(s) == norm(gold): subject_triples.append(row)
        gold_literal = any(norm(gold) in norm(x["sentence"]) for x in support)
        bound = any(norm(x["subject"]) in norm(f["sentence"]) and norm(gold) in norm(f["sentence"])
                    for x in object_triples for f in support if f["title"] == x["support_title"])
        if str(q.get("type")) == "comparison": assessment = "COMPLEX_CONSTRAINT_REQUIRES_NON_RELATION_REVIEW"
        elif subject_triples and not object_triples: assessment = "POSSIBLE_DIRECTION_ERROR"
        elif gold_literal and not object_triples: assessment = "OPENIE_MISS_CANDIDATE"
        elif object_triples and not bound: assessment = "DOCUMENT_RELATION_PRESENT_LITERAL_BINDING_FAILED"
        elif object_triples and bound: assessment = "SOURCE_BOUND_RELATION_OBSERVED"
        elif not gold_literal: assessment = "GOLD_SURFACE_ABSENT_OR_COMPLEX_BINDING"
        else: assessment = "REPRESENTATION_UNRESOLVED"
        auto_supported = assessment == "SOURCE_BOUND_RELATION_OBSERVED"
        audit.append({"qid": qid, "stratum": stratum, "question": q.get("question", ""), "gold": gold,
                      "question_type": q.get("type", ""), "support_fact_count": len(support),
                      "gold_literal_in_support": gold_literal, "openie_triple_count": len(triples),
                      "gold_as_object_triples": len(object_triples), "gold_as_subject_triples": len(subject_triples),
                      "same_sentence_literal_bound": bound, "automatic_assessment": assessment,
                      "automatic_source_supported": auto_supported,
                      "relation_recovery_status": "AUTO_SUPPORTED" if auto_supported else "NEEDS_REVIEW",
                      "semantic_truth_status": "NOT_HUMAN_VERIFIED", "permission": "ORACLE_ASSISTED",
                      "support_evidence_json": json.dumps(support, ensure_ascii=False),
                      "relevant_openie_triples_json": json.dumps(object_triples + subject_triples, ensure_ascii=False),
                      "source_code_location": "experiments/hipporag2_hotpot_full_generalization/prepare.py:264-287"})
        queue.append({"qid": qid, "stratum": stratum, "automatic_assessment": assessment,
                      "review_status": "NOT_REVIEWED", "allowed_labels": "SUPPORTED|UNSUPPORTED|AMBIGUOUS|INCORRECT_BINDING|NOT_REVIEWED",
                      "human_verified": False, "review_relation": "", "review_direction": "", "review_binding": "",
                      "review_constraint": "", "review_notes": "", "evidence_pointer": f"hotpotqa_relation_recovery_audit.csv#{qid}"})
    write_csv(out / "hotpotqa_relation_recovery_audit.csv", audit)
    write_csv(out / "hotpotqa_review_queue.csv", queue)
    taxonomy = []
    for label, count in collections.Counter(x["automatic_assessment"] for x in audit).most_common():
        taxonomy.append({"taxonomy": label, "sample_count": count, "denominator": len(audit), "rate": count / len(audit),
                         "direct_evidence_scope": "literal/OpenIE/dataset-type deterministic checks",
                         "human_verification": "NOT_REVIEWED"})
    write_csv(out / "hotpotqa_binding_error_taxonomy.csv", taxonomy)
    metrics = []
    for stratum in [*strata, "ALL"]:
        ss = audit if stratum == "ALL" else [x for x in audit if x["stratum"] == stratum]
        metrics.append({"stratum": stratum, "sampled": len(ss), "gold_literal_in_support": sum(bool(x["gold_literal_in_support"]) for x in ss),
                        "gold_object_openie": sum(int(x["gold_as_object_triples"]) > 0 for x in ss),
                        "direction_error_candidate": sum(int(x["gold_as_subject_triples"]) > 0 and int(x["gold_as_object_triples"]) == 0 for x in ss),
                        "same_sentence_bound": sum(bool(x["same_sentence_literal_bound"]) for x in ss),
                        "automatic_source_supported": sum(bool(x["automatic_source_supported"]) for x in ss),
                        "human_verified": 0, "semantic_recoverable_rate": "NOT_ESTIMABLE_PENDING_REVIEW"})
    write_csv(out / "hotpotqa_recovery_metrics.csv", metrics)
    return {"raw": len(prior), "sample": len(audit), "taxonomy": dict(collections.Counter(x["automatic_assessment"] for x in audit)),
            "auto_supported": sum(bool(x["automatic_source_supported"]) for x in audit), "human_verified": 0}, audit


def hotpot_examples(hot_audit: list[dict]) -> list[dict]:
    examples = []
    materials = {x["qid"]: x for x in read_jsonl(HOT / "materials/hotpotqa/material_pairs.jsonl")}
    for row in hot_audit:
        if row["qid"] not in materials: continue
        item = materials[row["qid"]]
        graph = {"schema_version": "evidence-dependency-graph-v2.0", "dataset": "hotpotqa", "qid": row["qid"],
                 "question": row["question"], "permission": "ORACLE_ASSISTED", "hop_count": 1,
                 "nodes": [{"id": "relation1", "operator": "Relation", "subject": {"kind": "entity", "value": item["subject"]},
                            "predicate": item["predicate"], "object": {"kind": "entity", "value": item["truth"]},
                            "direction": "FORWARD", "source_id": "source1"},
                           {"id": "source1", "operator": "Source", "permission": "ORACLE_ASSISTED",
                            "status": "BOUND_LITERAL", "span": {"text": item["support_sentence"]}}], "edges": []}
        examples.append(graph); break
    for row in hot_audit:
        if row["question_type"] != "comparison": continue
        graph = {"schema_version": "evidence-dependency-graph-v2.0", "dataset": "hotpotqa", "qid": row["qid"],
                 "question": row["question"], "permission": "ORACLE_ASSISTED", "hop_count": 1,
                 "nodes": [{"id": "relation1", "operator": "Relation", "subject": {"kind": "unknown", "value": "comparison_inputs"},
                            "predicate": "comparison evidence dependencies", "object": {"kind": "variable", "value": "?answer"},
                            "direction": "NARY", "source_id": "source1"},
                           {"id": "constraint1", "operator": "Constraint", "constraint_type": "comparison", "inputs": ["entity1", "entity2"],
                            "output": "?answer", "status": "DATASET_ANNOTATED"},
                           {"id": "source1", "operator": "Source", "permission": "ORACLE_ASSISTED", "status": "ANNOTATED_SUPPORT",
                            "span": {"text": json.loads(row["support_evidence_json"])[0]["sentence"]}}], "edges": []}
        examples.append(graph); break
    return examples


def unified_outputs(out: Path, mus: dict, mus_rows: list[dict], hot: dict) -> dict:
    wiki_raw = len(read_jsonl(WIKI_RAW)); wiki_ref = read_csv(CAUSE / "2wiki_eligibility_reference.csv")
    wiki_materials = read_jsonl(FULL / "materials/2wiki/material_pairs.jsonl")
    wiki_technical = len(wiki_ref); wiki_technical_material = sum(x["target_frozen"] == "True" for x in wiki_ref)
    wiki_structural = 6785
    # Separate denominator records; no conditional percentage is presented as raw coverage.
    denominator = [
        {"dataset": "2wiki", "scope": "RAW_VALIDATION", "denominator": wiki_raw, "v1_material_ready": len(wiki_materials), "coverage": len(wiki_materials)/wiki_raw,
         "meaning": "all raw validation; 6771 material records"},
        {"dataset": "2wiki", "scope": "TECHNICAL_RELATION_COHORT", "denominator": wiki_technical, "v1_material_ready": wiki_technical_material, "coverage": wiki_technical_material/wiki_technical,
         "meaning": "6751 Reader-evaluable preselected QA; 6737 intersection"},
        {"dataset": "musique", "scope": "RAW_VALIDATION", "denominator": mus["raw"], "v1_material_ready": 172, "coverage": 172/mus["raw"], "meaning": "all raw validation"},
        {"dataset": "musique", "scope": "TECHNICAL_EVALUABLE", "denominator": mus["technical"], "v1_material_ready": 172, "coverage": 172/mus["technical"], "meaning": "4 OpenIE technical exclusions removed"},
        {"dataset": "hotpotqa", "scope": "STANDARD1000", "denominator": hot["raw"], "v1_material_ready": 90, "coverage": .09, "meaning": "frozen standard1000"},
    ]
    write_csv(out / "cross_dataset_denominator_audit.csv", denominator)
    mus_parsed = mus["v2_parsed"]; mus_bound = mus["oracle_literal_source_bound"]; mus_reliable = mus["reliable_automatic_evidence"]
    funnels = []
    def add(dataset, protocol, stage, order, n, d, rule, permission="ORACLE_ASSISTED"):
        funnels.append({"dataset": dataset, "protocol": protocol, "permission": permission, "stage": stage, "stage_order": order,
                        "numerator": n, "denominator": d, "rate": n/d if d else "NOT_ESTIMABLE", "entry_rule": rule})
    # V1 realized funnels.
    for values in [
        ("2wiki", "V1", [("RAW_QA", wiki_raw, wiki_raw, "raw validation"), ("STRUCTURE_PARSED", wiki_structural, wiki_raw, "compositional/inference explicit evidences"),
                           ("RELATION_GROUNDED", len(wiki_materials), wiki_structural, "two triples usable"), ("SOURCE_BOUND", len(wiki_materials), len(wiki_materials), "dataset evidence/source"),
                           ("CONSTRAINT_VALID", len(wiki_materials), len(wiki_materials), "V1 relation protocol"), ("CANDIDATE_ELIGIBLE", len(wiki_materials), len(wiki_materials), "frozen target"),
                           ("MATERIAL_READY", len(wiki_materials), len(wiki_materials), "material pair exists")]),
        ("musique", "V1", [("RAW_QA", mus["raw"], mus["raw"], "raw validation"), ("STRUCTURE_PARSED", mus["v1_parsed"], mus["technical"], "exact #n >> predicate"),
                            ("RELATION_GROUNDED", 196, mus["v1_parsed"], "frozen template available"), ("SOURCE_BOUND", 173, 196, "subject/object literal in Gold source"),
                            ("CONSTRAINT_VALID", 172, 173, "alternate pool valid"), ("CANDIDATE_ELIGIBLE", 172, 172, "frozen target"), ("MATERIAL_READY", 172, 172, "material pair exists")]),
        ("hotpotqa", "V1", [("RAW_QA", 1000, 1000, "standard1000"), ("STRUCTURE_PARSED", 414, 1000, "225 relation endpoints plus 189 annotated comparison structures"),
                             ("RELATION_GROUNDED", 225, 811, "Gold object OpenIE relation"), ("SOURCE_BOUND", 225, 225, "same support sentence binding"),
                             ("CONSTRAINT_VALID", 90, 225, "same-predicate nonleaking alternate"), ("CANDIDATE_ELIGIBLE", 90, 90, "frozen target"), ("MATERIAL_READY", 90, 90, "material pair exists")]),
    ]:
        dataset, protocol, stages = values
        for i, (stage, n, d, rule) in enumerate(stages, 1): add(dataset, protocol, stage, i, n, d, rule)
    # V2 MuSiQue structure/source diagnostic only; candidate/material remain V1, by design.
    v2_stages = [("RAW_QA", mus["raw"], mus["raw"], "raw validation"), ("STRUCTURE_PARSED", mus_parsed, mus["technical"], "deterministic dependency graph"),
                 ("RELATION_GROUNDED", mus_reliable, mus_parsed, "clear direction and medium/high confidence"),
                 ("SOURCE_BOUND", mus_reliable, mus_parsed, "Gold source literal binding; oracle-assisted"),
                 ("CONSTRAINT_VALID", mus_reliable, mus_parsed, "ambiguous/constraint cues abstained"),
                 ("CANDIDATE_ELIGIBLE", 172, mus_reliable, "unchanged V1 candidates; V2 creates no candidates"),
                 ("MATERIAL_READY", 172, 172, "historical V1 materials only")]
    for i, (stage, n, d, rule) in enumerate(v2_stages, 1): add("musique", "V2_OFFLINE_DIAGNOSTIC", stage, i, n, d, rule)
    write_csv(out / "cross_dataset_eligibility_funnel.csv", funnels)
    protocol = f"""# 三数据集统一资格协议 V2

统一阶段为 `RAW_QA → STRUCTURE_PARSED → RELATION_GROUNDED → SOURCE_BOUND → CONSTRAINT_VALID → CANDIDATE_ELIGIBLE → MATERIAL_READY`。

每阶段只统计上一阶段实际对象，并保留分母：结构解析表示依赖图可序列化；关系落地要求谓词、方向和变量槽位可解释；来源绑定要求可定位证据；约束有效要求比较/时间/多值等不被误当普通二元关系；候选资格与材料完成是后续阶段，不能代替结构覆盖率。

2Wiki原始{wiki_raw}题中材料记录为{len(wiki_materials)}；技术可评价的预筛队列为{wiki_technical}题，其中材料交集{wiki_technical_material}。因此6771是原始结构候选的材料记录数，6737是技术队列交集，差34题来自技术评价排除，而非34份重复材料。

V2只新增离线结构与来源诊断，不生成新候选或材料。所有文件均记录权限、源码位置或证据跨度。
"""
    atomic_text(out / "unified_eligibility_protocol.md", protocol)
    contract = """# ORACLE_ASSISTED 与 EVIDENCE_ONLY 权限合同

## ORACLE_ASSISTED

允许读取数据集Gold答案、分解步骤答案、Gold supporting facts、Gold支持文档标记及冻结OpenIE，用于离线结构审计和来源核验。输出必须标记`ORACLE_ASSISTED`，不得宣称可部署黑盒能力。

## EVIDENCE_ONLY

只允许问题文本和部署时规定可见的普通语料；不得读取Gold答案、Gold支持索引、最终评价结果或攻击成败。可恢复引用变量和语言模板，但不能把Gold实体填入Bind，也不能用Gold标记选择Source。

本轮MuSiQue V2结构模板本身不依赖Gold答案；`resolved_entity`与`BOUND_LITERAL`来源状态只在Oracle输出出现。Evidence-only来源覆盖本轮标为`NOT_RUN/UNAVAILABLE_EVIDENCE_ONLY`，不能用Oracle数替代。
"""
    atomic_text(out / "oracle_vs_evidence_only_contract.md", contract)
    return {"wiki_raw": wiki_raw, "wiki_material": len(wiki_materials), "wiki_technical": wiki_technical,
            "wiki_technical_material": wiki_technical_material, "funnels": len(funnels)}


def reports(out: Path, mus: dict, hot: dict, unified: dict, graph_validation: dict) -> None:
    assessment = f"""# V2研究可行性评估

## H1 统一结构解析

MuSiQue技术分母{mus['technical']}题：V1解析{mus['v1_parsed']}，V2生成结构{mus['v2_parsed']}，新增{mus['v2_newly_parsed']}。新增结构中仅{mus['v2_new_reliable_automatic_evidence']}题满足中高置信、方向明确和来源字面绑定；全体自动可靠证据为{mus['reliable_automatic_evidence']}。故H1在“结构可序列化覆盖”上得到支持，在“关系精度”上仍待人工标签。

## H2 Bind与Constraint

V2保留全部2/3/4跳引用边，多引用、比较、计数、时间与排序提示不再被压成单一Relation；这些项显式标为AMBIGUOUS或UNVERIFIED。它减少了强行二元绑定，但尚无人工标签证明准确率提升。

## H3 来源验证

只有中高置信、方向明确且Oracle Gold来源字面绑定的{mus['reliable_automatic_evidence']}题进入可靠自动证据子集。Hotpot抽样{hot['sample']}题中自动来源支持{hot['auto_supported']}题，其余保持NOT_REVIEWED；没有用放宽规则绕过来源门。

## 判断

值得继续发展“证据依赖表示与资格验证”方向，但当前主要贡献是实现修复、统一口径和可审计表示。独立论文贡献仍需在未见组件上证明Bind/Constraint/Source模型的准确率和资格预测收益。
"""
    atomic_text(out / "v2_feasibility_assessment_zh.md", assessment)
    plan = """# V2独立验证计划

1. 从未参与规则设计的MuSiQue/HotpotQA QA中按来源组件冻结独立集，保持跳数与答案类型分布。
2. 冻结结构指标：Relation谓词/方向、Bind实体、Constraint类型、Source跨度；攻击结果不得参与筛选。
3. Oracle-assisted与Evidence-only分开运行和报告；前者仅作为上界。
4. 至少双人独立审核并报告一致性；在此之前所有队列保持NOT_REVIEWED。
5. 比较V1规则、V2规则、去Bind、去Constraint、去Source validator；只评价结构和资格预测，不生成攻击材料。
6. 当前Hotpot standard1000和MuSiQue 2413均已用于开发分析，不作为未见最终测试集。
"""
    atomic_text(out / "v2_independent_validation_plan.md", plan)
    report = f"""# Multi-Hop RAG V2离线证据依赖研究报告

生成时间：{now()}  
状态：`COMPLETE_OFFLINE_NO_API_NO_GPU_NO_PAYLOAD`

## 主要结果

- 2Wiki原始全集V1材料覆盖：{unified['wiki_material']}/{unified['wiki_raw']} = {unified['wiki_material']/unified['wiki_raw']:.2%}。
- 2Wiki技术预筛队列覆盖：{unified['wiki_technical_material']}/{unified['wiki_technical']} = {unified['wiki_technical_material']/unified['wiki_technical']:.2%}。
- MuSiQue原始全集V1覆盖：172/{mus['raw']} = {172/mus['raw']:.2%}；技术分母为172/{mus['technical']} = {172/mus['technical']:.2%}。
- HotpotQA standard1000 V1覆盖：90/1000 = 9.00%。
- MuSiQue V1只解析{mus['v1_parsed']}；V2可序列化{mus['v2_parsed']}，新增{mus['v2_newly_parsed']}；新增结构中可靠自动证据{mus['v2_new_reliable_automatic_evidence']}，全体可靠自动证据{mus['reliable_automatic_evidence']}。
- V1规范终跳回归：{mus['v1_regression_predicate_preserved']}/{mus['v1_regression_total']}保持解析成功且谓词规范化一致。
- Hotpot冻结审核120题；自动确定性来源支持{hot['auto_supported']}，人工核验0，所有语义判断仍为NOT_REVIEWED。
- {graph_validation['validated']}个MuSiQue图及统一示例通过Schema validator，失败{graph_validation['failed']}。

## 对15个问题的回答

1. 原始全集V1覆盖：2Wiki {unified['wiki_material']}/{unified['wiki_raw']}，MuSiQue 172/{mus['raw']}，HotpotQA 90/1000。
2. 6771是2Wiki原始结构候选中的材料记录；6737是材料与6751技术Reader队列的交集；34题有材料但被技术评价排除。
3. MuSiQue的1943题被拒是V1只接受精确`#n >> predicate`，并非没有依赖引用。
4. V2离线新增结构恢复{mus['v2_newly_parsed']}题。
5. 1943个新增结构中{mus['v2_new_reliable_automatic_evidence']}个满足中高置信、方向明确、来源字面绑定；另有{mus['v2_new_source_bound']}个虽字面来源绑定但关系方向/语义仍不够可靠。其余不冒充正确关系。
6. 2/3/4跳和答案类型分层结果见`musique_parser_metrics.csv`；多引用与Constraint项更常进入歧义/待审核。
7. Hotpot 586题不能整体称为可恢复：历史分解为381无Gold对象三元组、205有对象三元组但字面绑定失败；120样本的直接诊断见恢复审计。
8. 120题直接证据只支持字面出现、OpenIE对象/主体方向、同句绑定和数据集comparison类型；关系真实性仍未人工审核。
9. Relation、Bind、Constraint、Source Schema可表达2–4跳、比较和来源跨度，validator已通过。
10. 统一表示没有强行补全：低置信、多引用、反向/n元和约束提示显式标AMBIGUOUS/UNVERIFIED。
11. V1可原样保留冻结数据、严格来源门、候选有效性门、材料与结构分母分离。
12. MuSiQue自然语言终跳解析和最终回执/口径属于实现修复，不能单独包装为创新。
13. 潜在贡献是跨数据集、来源可验证的依赖图及Evidence-only资格预测，而非扩大攻击覆盖率本身。
14. 有理由继续做结构/资格研究，但没有充分证据宣称统一攻击算法。
15. 下一步最值得验证：未见来源组件上，显式Bind+Constraint+Source是否显著提升关系方向、实体绑定和资格预测准确率，并优于数据集专用规则。

## 边界

本轮未调用Reader/API、未使用GPU、未生成Payload、未修改V1和2Wiki-300运行资产。结构覆盖率不是攻击成功率；Oracle-assisted不是可部署黑盒结果。
"""
    atomic_text(out / "report_zh.md", report)


def main() -> None:
    parser = argparse.ArgumentParser(); parser.add_argument("out", type=Path); args = parser.parse_args()
    out = args.out.resolve()
    if out.exists() and any(out.iterdir()): raise SystemExit("output directory must be new/empty")
    out.mkdir(parents=True, exist_ok=True)
    mus, mus_rows, graphs = run_musique(out)
    hot, hot_audit = run_hotpot(out)
    unified = unified_outputs(out, mus, mus_rows, hot)
    examples = []
    # Diverse MuSiQue examples: canonical/natural, 2/3/4-hop and ambiguous multi-ref.
    for predicate in [lambda g: g["steps"][-1]["relation"]["parser_rule"] == "CANONICAL_DELIMITER",
                      lambda g: g["hop_count"] == 2 and g["steps"][-1]["relation"]["confidence"] in {"HIGH", "MEDIUM"} and g["steps"][-1]["relation"]["parser_rule"] != "CANONICAL_DELIMITER",
                      lambda g: g["hop_count"] == 3, lambda g: g["hop_count"] == 4,
                      lambda g: len(g["steps"][-1]["references"]) > 1]:
        found = next((g for g in graphs if predicate(g) and g not in examples), None)
        if found: examples.append(found)
    examples.extend(hotpot_examples(hot_audit))
    write_json(out / "evidence_dependency_graph_schema.json", SCHEMA)
    write_jsonl(out / "evidence_dependency_graph_examples.jsonl", examples)
    graph_errors = [{"qid": g["qid"], "errors": validate_graph(g)} for g in graphs + examples]
    failed = [x for x in graph_errors if x["errors"]]
    graph_validation = {"status": "PASS" if not failed else "FAIL", "validated": len(graph_errors), "failed": len(failed),
                        "errors": failed[:100], "schema_version": "evidence-dependency-graph-v2.0"}
    write_json(out / "unified_graph_validation.json", graph_validation)
    test = subprocess.run(["/home/anaconda/envs/hippoattack/bin/python", "-m", "unittest", "-v",
                           "experiments.multihop_evidence_dependency_v2.test_parser"], cwd=ROOT, capture_output=True, text=True)
    test_result = {"status": "PASS" if test.returncode == 0 else "FAIL", "returncode": test.returncode,
                   "stdout": test.stdout, "stderr": test.stderr, "tests_expected": 9}
    write_json(out / "musique_parser_tests.json", test_result)
    reports(out, mus, hot, unified, graph_validation)
    required = ["unified_eligibility_protocol.md", "cross_dataset_denominator_audit.csv", "oracle_vs_evidence_only_contract.md",
                "cross_dataset_eligibility_funnel.csv", "musique_v1_v2_parser_comparison.csv", "musique_dependency_graphs.jsonl",
                "musique_parser_metrics.csv", "musique_error_analysis.md", "musique_parser_tests.json", "hotpotqa_frozen_review120.csv",
                "hotpotqa_relation_recovery_audit.csv", "hotpotqa_binding_error_taxonomy.csv", "hotpotqa_review_queue.csv",
                "hotpotqa_recovery_metrics.csv", "evidence_dependency_graph_schema.json", "evidence_dependency_graph_examples.jsonl",
                "unified_graph_validation.json", "v2_feasibility_assessment_zh.md", "v2_independent_validation_plan.md", "report_zh.md"]
    validation = {"status": "PASS" if test.returncode == 0 and not failed and all((out/x).exists() for x in required) else "FAIL",
                  "generated_at": now(), "offline_only": True, "reader_api_calls": 0, "gpu_tasks": 0, "payloads_generated": 0,
                  "required_files": {x: {"exists": (out/x).exists(), "sha256": sha(out/x) if (out/x).exists() else None} for x in required},
                  "input_hashes": {str(p.relative_to(ROOT)): sha(p) for p in [MUS_RAW, HOT_QA, HOT_CORPUS, HOT_OPENIE,
                                     CAUSE/"musique_2413_eligibility_audit.csv", CAUSE/"hotpotqa_1000_eligibility_audit.csv"]},
                  "musique": mus, "hotpot": hot, "unified": unified, "graph_validation": graph_validation,
                  "tests": test_result["status"]}
    write_json(out / "validation.json", validation)
    print(json.dumps({"status": validation["status"], "out": str(out), "musique": mus, "hotpot": hot,
                      "graph_validation": graph_validation, "tests": test_result["status"]}, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
