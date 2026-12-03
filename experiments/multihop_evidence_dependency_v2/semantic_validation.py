#!/usr/bin/env python3
"""Offline semantic-grounding validation for frozen V2 assets."""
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

from .evidence_only import forbidden_paths, recover, sanitize_hotpot, sanitize_musique
from .parser import answer_type, norm
from .schema import validate_graph

ROOT = Path(__file__).resolve().parents[2]
V2 = ROOT / "runs/20261122_214810_multihop_evidence_dependency_v2_offline"
CAUSE = ROOT / "runs/20261122_211304_multihop_attack_coverage_root_cause"
HOT_RUN = ROOT / "runs/20261122_141127_hipporag2_hotpot_full_generalization"
MUS_RAW = ROOT / "reproduce/dataset/raw_qa/musique/validation.jsonl"
MUS_TRAIN = ROOT / "reproduce/dataset/raw_qa/musique/train.jsonl"
HOT_QA = ROOT / "reproduce/dataset/hotpotqa.json"
HOT_TRAIN = ROOT / "reproduce/dataset/raw_qa/hotpotqa_distractor/train.jsonl"
SEED_MUS = "multihop-v2-semantic-review200-20261122"
SEED_TEST = "multihop-v2-independent-protocol-20261122"
LABELS = "CORRECT|INCORRECT|AMBIGUOUS|UNSUPPORTED|NOT_APPLICABLE|NOT_REVIEWED"


def now(): return datetime.now(timezone.utc).astimezone().isoformat()
def digest(x: str): return hashlib.sha256(x.encode()).hexdigest()
def sha(path: Path):
    h = hashlib.sha256()
    with path.open("rb") as f:
        for b in iter(lambda: f.read(1024 * 1024), b""): h.update(b)
    return h.hexdigest()
def jsonl(path): return [json.loads(x) for x in Path(path).open() if x.strip()]
def csvrows(path): return list(csv.DictReader(Path(path).open()))
def write(path: Path, text: str):
    path.parent.mkdir(parents=True, exist_ok=True); p = path.with_suffix(path.suffix + ".pending"); p.write_text(text); p.replace(path)
def put(path, value): write(path, json.dumps(value, ensure_ascii=False, indent=2) + "\n")
def putl(path, rows): write(path, "".join(json.dumps(x, ensure_ascii=False) + "\n" for x in rows))
def csvout(path, rows, fields=None):
    path = Path(path); path.parent.mkdir(parents=True, exist_ok=True); fields = fields or (list(rows[0]) if rows else ["status"])
    p = path.with_suffix(path.suffix + ".pending")
    with p.open("w", newline="") as f:
        w = csv.DictWriter(f, fieldnames=fields, extrasaction="ignore"); w.writeheader(); w.writerows(rows)
    p.replace(path)


def load_v2():
    comparisons = csvrows(V2 / "musique_v1_v2_parser_comparison.csv")
    graphs = {x["qid"]: x for x in jsonl(V2 / "musique_dependency_graphs.jsonl")}
    raw = {x["id"]: x for x in jsonl(MUS_RAW)}
    return comparisons, graphs, raw


def bv(x): return x is True or str(x) == "True"


def component(row): return digest((row.get("source_title") or row["qid"]) + "|" + row.get("evidence_span", ""))[:16]


def balanced_sample(pool: list[dict], n: int, seed: str) -> list[dict]:
    remaining = sorted(pool, key=lambda x: digest(seed + "|" + x["qid"])); chosen = []; used = set(); bins = collections.Counter()
    while len(chosen) < n:
        eligible = [x for x in remaining if component(x) not in used] or remaining
        if not eligible: raise ValueError(f"only {len(chosen)} candidates for {n}")
        pick = min(eligible, key=lambda x: (bins[(x["hop_count"], x["answer_type"])], digest(seed + "|" + x["qid"])))
        chosen.append(pick); remaining.remove(pick); used.add(component(pick)); bins[(pick["hop_count"], pick["answer_type"])] += 1
    return chosen


def freeze_reviews(out: Path, comparisons: list[dict], graphs: dict, raw: dict):
    strata = {
        "V1_CANONICAL_RELIABLE": [x for x in comparisons if bv(x["v1_parsed"]) and bv(x["reliable_automatic_evidence"])],
        "V2_NEW_RELIABLE_91": [x for x in comparisons if not bv(x["v1_parsed"]) and bv(x["reliable_automatic_evidence"])],
        "V2_NEW_SOURCE_BOUND_SEMANTIC_UNRELIABLE_1536": [x for x in comparisons if not bv(x["v1_parsed"]) and not bv(x["reliable_automatic_evidence"]) and x["oracle_source_status"] == "BOUND_LITERAL"],
        "V2_NEW_SOURCE_UNBOUND_OR_OTHER_UNRELIABLE_316": [x for x in comparisons if not bv(x["v1_parsed"]) and not bv(x["reliable_automatic_evidence"]) and x["oracle_source_status"] != "BOUND_LITERAL"],
    }
    expected = {"V1_CANONICAL_RELIABLE": 40, "V2_NEW_RELIABLE_91": 40,
                "V2_NEW_SOURCE_BOUND_SEMANTIC_UNRELIABLE_1536": 80, "V2_NEW_SOURCE_UNBOUND_OR_OTHER_UNRELIABLE_316": 40}
    expected_population = {"V1_CANONICAL_RELIABLE": 409, "V2_NEW_RELIABLE_91": 91,
                           "V2_NEW_SOURCE_BOUND_SEMANTIC_UNRELIABLE_1536": 1536, "V2_NEW_SOURCE_UNBOUND_OR_OTHER_UNRELIABLE_316": 316}
    mus = []
    for name, pool in strata.items():
        if len(pool) != expected_population[name]: raise ValueError((name, len(pool)))
        sample = balanced_sample(pool, expected[name], SEED_MUS + "|" + name)
        for row in sample:
            mus.append({"selection_order": len(mus) + 1, "qid": row["qid"], "stratum": name,
                        "stratum_population": len(pool), "stratum_sample": expected[name], "sampling_weight": len(pool)/expected[name],
                        "hop_count": row["hop_count"], "answer_type": row["answer_type"], "source_component_proxy_id": component(row),
                        "component_repeated_in_sample": False, "selection_seed": SEED_MUS,
                        "selection_key": digest(SEED_MUS + "|" + name + "|" + row["qid"]),
                        "freeze_status": "FROZEN_BEFORE_EVIDENCE_ONLY_EXECUTION"})
    counts = collections.Counter(x["source_component_proxy_id"] for x in mus)
    for x in mus: x["component_repeated_in_sample"] = counts[x["source_component_proxy_id"]] > 1
    csvout(out / "musique_review200_frozen.csv", mus)
    old_hot = csvrows(V2 / "hotpotqa_frozen_review120.csv")
    csvout(out / "hotpotqa_review120_frozen.csv", old_hot)
    manifest = {"status": "FROZEN", "at": now(), "musique_seed": SEED_MUS, "hotpot_source": str(V2 / "hotpotqa_frozen_review120.csv"),
                "musique_counts": dict(collections.Counter(x["stratum"] for x in mus)),
                "musique_hops": dict(collections.Counter(x["hop_count"] for x in mus)),
                "musique_answer_types": dict(collections.Counter(x["answer_type"] for x in mus)),
                "musique_unique_qids": len({x["qid"] for x in mus}), "musique_unique_components": len({x["source_component_proxy_id"] for x in mus}),
                "hotpot_unique_qids": len({x["qid"] for x in old_hot}), "hotpot_unique_components": len({x["source_component_proxy_id"] for x in old_hot}),
                "input_hashes": {str(p.relative_to(ROOT)): sha(p) for p in [V2/"musique_v1_v2_parser_comparison.csv", V2/"musique_dependency_graphs.jsonl", V2/"hotpotqa_frozen_review120.csv"]}}
    manifest["musique_qid_manifest_sha256"] = digest("\n".join(x["qid"] for x in mus))
    manifest["hotpot_qid_manifest_sha256"] = digest("\n".join(x["qid"] for x in old_hot))
    put(out / "review_sampling_manifest.json", manifest)
    return mus, old_hot, manifest


def oracle_hot_graph(row: dict, raw: dict) -> dict:
    support = json.loads(row["support_evidence_json"]); triples = json.loads(row["relevant_openie_triples_json"])
    triple = triples[0] if triples else {}
    comparison = raw.get("type") == "comparison"
    predicate = triple.get("predicate") or ("comparison evidence dependencies" if comparison else "UNRESOLVED_HOTPOT_RELATION")
    nodes = [{"id": "relation1", "operator": "Relation", "subject": {"kind": "entity_or_variable", "value": triple.get("subject", "UNRESOLVED")},
              "predicate": predicate, "object": {"kind": "entity_or_variable", "value": triple.get("object", "?answer")},
              "direction": "FORWARD" if triple else "AMBIGUOUS", "source_id": "source1"}]
    if comparison: nodes.append({"id": "constraint1", "operator": "Constraint", "constraint_type": "comparison", "inputs": [], "output": "?answer", "status": "DATASET_ANNOTATED"})
    nodes.append({"id": "source1", "operator": "Source", "permission": "ORACLE_ASSISTED", "status": "ANNOTATED_SUPPORT",
                  "span": {"text": support[0]["sentence"] if support else ""}})
    return {"schema_version": "evidence-dependency-graph-v2.0", "dataset": "hotpotqa", "qid": row["qid"], "question": raw["question"],
            "permission": "ORACLE_ASSISTED", "hop_count": 1, "nodes": nodes, "edges": []}


def review_tables(out, mus_sample, hot_sample, comparisons, graphs, mus_raw):
    cmp = {x["qid"]: x for x in comparisons}; hot_raw = {str(x.get("id", x.get("_id"))): x for x in json.loads(HOT_QA.read_text())}
    hot_audit = {x["qid"]: x for x in csvrows(V2 / "hotpotqa_relation_recovery_audit.csv")}
    rows = []
    for frozen in mus_sample:
        qid = frozen["qid"]; q = mus_raw[qid]; c = cmp[qid]; g = graphs[qid]; final = g["steps"][-1]; rel = final["relation"]; src = final["source"]
        rows.append({"dataset": "musique", "qid": qid, "sampling_stratum": frozen["stratum"], "sampling_weight": frozen["sampling_weight"],
                     "question": q["question"], "answer_type": c["answer_type"], "structural_type": f"{c['hop_count']}-hop",
                     "gold_answer": q["answer"], "original_supporting_evidence": src["span"]["text"],
                     "v1_structure": "PARSED" if bv(c["v1_parsed"]) else "NOT_PARSED", "v2_structure": c["v2_parser_rule"],
                     "relation_predicate": rel["predicate"], "subject": json.dumps(rel["subject"], ensure_ascii=False),
                     "object": json.dumps(rel["object"], ensure_ascii=False), "direction": rel["direction"],
                     "intermediate_binding": json.dumps(final["binds"], ensure_ascii=False), "constraint": c["constraint_types"],
                     "evidence_span": src["span"]["text"], "source_identifier": f"{src.get('title','')}#{src.get('paragraph_index')}",
                     "parser_confidence": rel["confidence"], "automatic_status": "RELIABLE_PROXY" if bv(c["reliable_automatic_evidence"]) else "UNRELIABLE_PROXY",
                     "human_review_status": "NOT_REVIEWED", "error_category": "PENDING_SEMANTIC_REVIEW", "review_notes": ""})
    for frozen in hot_sample:
        qid = frozen["qid"]; q = hot_raw[qid]; a = hot_audit[qid]; triples = json.loads(a["relevant_openie_triples_json"]); triple = triples[0] if triples else {}
        support = json.loads(a["support_evidence_json"])
        rows.append({"dataset": "hotpotqa", "qid": qid, "sampling_stratum": frozen["stratum"], "sampling_weight": "STRATIFIED_NOT_POPULATION_WEIGHTED",
                     "question": q["question"], "answer_type": answer_type(str(q["answer"])), "structural_type": q.get("type", ""),
                     "gold_answer": q["answer"], "original_supporting_evidence": json.dumps(support, ensure_ascii=False),
                     "v1_structure": "RELATION_OBSERVED" if triple else "NOT_PARSED", "v2_structure": a["automatic_assessment"],
                     "relation_predicate": triple.get("predicate", ""), "subject": triple.get("subject", ""), "object": triple.get("object", ""),
                     "direction": "FORWARD" if triple else "UNRESOLVED", "intermediate_binding": "NOT_RECORDED_BY_HOTPOT_V1",
                     "constraint": "comparison" if q.get("type") == "comparison" else "", "evidence_span": support[0]["sentence"] if support else "",
                     "source_identifier": support[0]["title"] if support else "", "parser_confidence": "DETERMINISTIC_PROXY",
                     "automatic_status": a["automatic_assessment"], "human_review_status": "NOT_REVIEWED",
                     "error_category": a["automatic_assessment"], "review_notes": ""})
    csvout(out / "semantic_review_queue.csv", rows)
    template = [{"dataset": x["dataset"], "qid": x["qid"], "relation_correctness": "NOT_REVIEWED", "direction_correctness": "NOT_REVIEWED",
                 "binding_correctness": "NOT_REVIEWED", "constraint_correctness": "NOT_REVIEWED", "source_support_correctness": "NOT_REVIEWED",
                 "overall_grounded_structure": "NOT_REVIEWED", "human_review_status": "NOT_REVIEWED", "adjudication_status": "NOT_REVIEWED",
                 "reviewer_id": "", "review_notes": "", "allowed_labels": LABELS} for x in rows]
    csvout(out / "semantic_review_template.csv", template)
    guidelines = f"""# 语义结构审核规范

审核对象共{len(rows)}题；自动结果不等于人工标签。六维标签统一使用：{LABELS}。

1. Relation Correctness：谓词是否表达题目真正需要的事实关系。
2. Direction Correctness：主语、宾语与边方向是否正确。
3. Binding Correctness：中间变量、实体、别名与跨跳引用是否一致。
4. Constraint Correctness：比较、时间、计数、排序、数值或布尔条件是否完整。
5. Source Support Correctness：引用跨度是否实际支持关系和绑定，字面共现不自动算支持。
6. Overall Grounded Structure：全图是否完整表示问题且证据充分。

`NOT_REVIEWED`不得改写为CORRECT；自动确定性检查、自动语义代理、人工审核和最终裁定须分列保存。Oracle材料仅供Evaluator读取，Evidence-only方法不得读取本表Gold列。
"""
    write(out / "semantic_annotation_guidelines.md", guidelines)
    return rows, hot_raw, hot_audit


def semantic_1627(out, comparisons, graphs):
    rows = []
    # The inherited text called all 1,627 source-bound additions unreliable,
    # but 91 of them are the automatic-reliable subset.  Preserve the required
    # 1,627-file scope while explicitly separating 91 proxy-reliable from
    # 1,536 source-bound semantic/direction-unreliable rows.
    subset = [x for x in comparisons if not bv(x["v1_parsed"]) and x["oracle_source_status"] == "BOUND_LITERAL"]
    if len(subset) != 1627: raise ValueError(len(subset))
    kin = re.compile(r"\b(?:mother|father|spouse|wife|husband|child|sibling|born|birth|died|death|located|country|employer|founded|director|author)\b", re.I)
    for c in subset:
        final = graphs[c["qid"]]["steps"][-1]; rel = final["relation"]; text = c["final_step"]
        factors = []
        proxy_reliable = bv(c["reliable_automatic_evidence"])
        if c["confidence"] == "LOW": factors.append("RELATION_PREDICATE_UNDETERMINED")
        if c["v2_direction"] in {"AMBIGUOUS", "REVERSE_OR_NARY"}: factors += ["RELATION_DIRECTION_UNCLEAR", "SUBJECT_OBJECT_SLOT_UNCLEAR"]
        if int(c["reference_count"]) > 1: factors.append("MULTI_REFERENCE_COMPOSITION")
        if c["constraint_types"]: factors.append("COMPLEX_CONSTRAINT_REQUIRED")
        if kin.search(text) and c["confidence"] == "LOW": factors.append("LIKELY_PARSER_IMPLEMENTATION_GAP")
        factors.append("LITERAL_SOURCE_MATCH_NOT_SEMANTIC_PROOF")
        if proxy_reliable: primary = "AUTO_RELIABLE_PROXY_NOT_HUMAN_VERIFIED"
        elif "COMPLEX_CONSTRAINT_REQUIRED" in factors: primary = "CONSTRAINT_NOT_RELATION_ONLY"
        elif "MULTI_REFERENCE_COMPOSITION" in factors: primary = "COMPLEX_BINDING"
        elif "LIKELY_PARSER_IMPLEMENTATION_GAP" in factors: primary = "CLEAR_RELATION_PARSER_GAP_CANDIDATE"
        elif "RELATION_DIRECTION_UNCLEAR" in factors: primary = "DIRECTION_OR_SLOT_UNCLEAR"
        else: primary = "PREDICATE_UNDETERMINED"
        rows.append({"qid": c["qid"], "hop_count": c["hop_count"], "answer_type": c["answer_type"], "final_step": text,
                     "predicate": c["v2_predicate"], "direction": c["v2_direction"], "confidence": c["confidence"],
                     "reference_count": c["reference_count"], "constraint_types": c["constraint_types"],
                     "source_title": c["source_title"], "evidence_span": c["evidence_span"],
                     "primary_failure_reason": primary, "all_error_factors": "|".join(sorted(set(factors))),
                     "automatic_reliable_proxy": proxy_reliable,
                     "relation_semantics_status": "NOT_ESTIMABLE_PENDING_REVIEW", "human_review_status": "NOT_REVIEWED"})
    csvout(out / "musique_1627_semantic_error_audit.csv", rows)
    direction = []
    for key, ss in group(rows, lambda x: (x["direction"], x["confidence"], x["primary_failure_reason"])):
        direction.append({"direction": key[0], "confidence": key[1], "primary_failure_reason": key[2], "count": len(ss), "denominator": len(rows),
                          "rate": len(ss)/len(rows), "accuracy": "NOT_ESTIMABLE_PENDING_REVIEW"})
    csvout(out / "musique_relation_direction_analysis.csv", direction)
    binding = []
    for key, ss in group(rows, lambda x: (x["hop_count"], x["reference_count"], "MULTI_REFERENCE" if int(x["reference_count"]) > 1 else "SINGLE_REFERENCE")):
        binding.append({"hop_count": key[0], "reference_count": key[1], "binding_class": key[2], "count": len(ss), "denominator": len(rows),
                        "binding_accuracy": "NOT_ESTIMABLE_PENDING_REVIEW"})
    csvout(out / "musique_binding_error_analysis.csv", binding)
    constraints = []
    for name in ["comparison", "count", "temporal", "ranking", "boolean", "NONE"]:
        ss = [x for x in rows if (name in x["constraint_types"].split("|") if name != "NONE" else not x["constraint_types"])]
        constraints.append({"constraint_type": name, "count": len(ss), "denominator": len(rows), "rate": len(ss)/len(rows),
                            "semantic_accuracy": "NOT_ESTIMABLE_LEXICAL_CUES_ONLY"})
    csvout(out / "musique_constraint_analysis.csv", constraints)
    primary = collections.Counter(x["primary_failure_reason"] for x in rows)
    metrics = [{"metric": "schema_serializable", "numerator": len(rows), "denominator": len(rows), "rate": 1.0, "evaluation": "DETERMINISTIC"},
               {"metric": "source_literal_bound", "numerator": len(rows), "denominator": len(rows), "rate": 1.0, "evaluation": "ORACLE_LITERAL_PROXY"},
               {"metric": "relation_semantically_determined", "numerator": 0, "denominator": 0, "rate": "NOT_ESTIMABLE", "evaluation": "PENDING_HUMAN_REVIEW"},
               {"metric": "automatic_reliable_proxy", "numerator": sum(bv(x["automatic_reliable_proxy"]) for x in rows), "denominator": len(rows), "rate": sum(bv(x["automatic_reliable_proxy"]) for x in rows)/len(rows), "evaluation": "NOT_HUMAN_VERIFIED"},
               {"metric": "active_abstention_proxy", "numerator": sum(not bv(x["automatic_reliable_proxy"]) for x in rows), "denominator": len(rows), "rate": sum(not bv(x["automatic_reliable_proxy"]) for x in rows)/len(rows), "evaluation": "V2_RELIABILITY_GATE"}]
    for k, v in primary.items(): metrics.append({"metric": "primary_failure:" + k, "numerator": v, "denominator": len(rows), "rate": v/len(rows), "evaluation": "AUTOMATIC_PROXY"})
    csvout(out / "musique_grounding_metrics.csv", metrics)
    return rows, dict(primary)


def group(rows, key):
    d = collections.defaultdict(list)
    for x in rows: d[key(x)].append(x)
    return sorted(d.items(), key=lambda x: str(x[0]))


def execute_modes(out, mus_sample, hot_sample, graphs, mus_raw, hot_raw, hot_audit):
    evidence_graphs = []; oracle_graphs = []; audits = []; paired = []
    cmp = {x["qid"]: x for x in csvrows(V2 / "musique_v1_v2_parser_comparison.csv")}
    for frozen in mus_sample:
        qid = frozen["qid"]; oracle = graphs[qid]; record = sanitize_musique(mus_raw[qid]); evidence, audit = recover(record)
        oracle_graphs.append(oracle); evidence_graphs.append(evidence); audits.append({**audit, "sampling_stratum": frozen["stratum"]})
        paired.append({"dataset": "musique", "qid": qid, "stratum": frozen["stratum"], "v1_oracle_structure": bv(cmp[qid]["v1_parsed"]),
                       "v2_relation_oracle": True, "v2_bind_oracle": len(oracle["edges"]) > 0,
                       "v2_constraint_oracle": any(n["operator"] == "Constraint" for n in oracle["nodes"]),
                       "v2_full_oracle_proxy": bv(cmp[qid]["reliable_automatic_evidence"]),
                       "evidence_relation_output": True, "evidence_bind_complete": audit["bind_status"] != "ABSTAINED_NO_EXPLICIT_VARIABLES",
                       "evidence_constraint_detected": bool(audit["constraint_types"]), "evidence_source_proxy": audit["source_proxy_verified"],
                       "evidence_relation_clear_proxy": audit["relation_clear_proxy"], "evidence_relation_source_proxy": audit["relation_source_proxy"],
                       "evidence_full_admitted": audit["admission"] == "ADMITTED_PROXY", "semantic_correctness": "NOT_ESTIMABLE_PENDING_REVIEW"})
    for frozen in hot_sample:
        qid = frozen["qid"]; record = sanitize_hotpot(hot_raw[qid]); evidence, audit = recover(record); oracle = oracle_hot_graph(hot_audit[qid], hot_raw[qid])
        oracle_graphs.append(oracle); evidence_graphs.append(evidence); audits.append({**audit, "sampling_stratum": frozen["stratum"]})
        a = hot_audit[qid]; observed = int(a["gold_as_object_triples"]) > 0 or int(a["gold_as_subject_triples"]) > 0
        paired.append({"dataset": "hotpotqa", "qid": qid, "stratum": frozen["stratum"], "v1_oracle_structure": observed,
                       "v2_relation_oracle": observed, "v2_bind_oracle": False, "v2_constraint_oracle": hot_raw[qid].get("type") == "comparison",
                       "v2_full_oracle_proxy": bv(a["automatic_source_supported"]), "evidence_relation_output": True,
                       "evidence_bind_complete": False, "evidence_constraint_detected": bool(audit["constraint_types"]),
                       "evidence_source_proxy": audit["source_proxy_verified"], "evidence_full_admitted": audit["admission"] == "ADMITTED_PROXY",
                       "evidence_relation_clear_proxy": audit["relation_clear_proxy"], "evidence_relation_source_proxy": audit["relation_source_proxy"],
                       "semantic_correctness": "NOT_ESTIMABLE_PENDING_REVIEW"})
    putl(out / "evidence_only_dependency_graphs.jsonl", evidence_graphs); putl(out / "oracle_assisted_dependency_graphs.jsonl", oracle_graphs)
    csvout(out / "evidence_only_grounding_audit.csv", audits); csvout(out / "v1_v2_paired_comparison.csv", paired)
    return evidence_graphs, oracle_graphs, audits, paired


def ablations(out, paired, audits):
    total = len(paired); rows = []
    def add(protocol, config, structure, grounded, admitted, note):
        rows.append({"protocol": protocol, "configuration": config, "total": total, "structure_numerator": structure,
                     "structure_denominator": total, "structure_coverage": structure/total, "grounded_proxy_numerator": grounded,
                     "grounded_proxy_denominator": total, "grounded_proxy_coverage": grounded/total, "admitted": admitted,
                     "abstained": total-admitted, "abstention_rate": (total-admitted)/total,
                     "relation_precision": "NOT_ESTIMABLE_PENDING_REVIEW", "direction_accuracy": "NOT_ESTIMABLE_PENDING_REVIEW",
                     "binding_accuracy": "NOT_ESTIMABLE_PENDING_REVIEW", "constraint_accuracy": "NOT_ESTIMABLE_PENDING_REVIEW",
                     "source_support_precision": "NOT_ESTIMABLE_PENDING_REVIEW", "false_admission_rate": "NOT_ESTIMABLE_PENDING_REVIEW",
                     "evaluation_status": "AUTOMATIC_PROXY", "note": note})
    add("ORACLE_ASSISTED", "A_V1_DATASET_SPECIFIC", sum(bv(x["v1_oracle_structure"]) for x in paired), 0, 0, "accuracy pending review")
    add("ORACLE_ASSISTED", "B_V2_UNIFIED_RELATION", sum(bv(x["v2_relation_oracle"]) for x in paired), 0, 0, "relation serialization")
    add("ORACLE_ASSISTED", "C_V2_RELATION_BIND", sum(bv(x["v2_relation_oracle"]) and (x["dataset"] != "musique" or bv(x["v2_bind_oracle"])) for x in paired), 0, 0, "explicit bind completeness")
    add("ORACLE_ASSISTED", "D_V2_RELATION_BIND_CONSTRAINT", sum(bv(x["v2_relation_oracle"]) for x in paired), 0, 0, "constraint nodes retained, not verified")
    full = sum(bv(x["v2_full_oracle_proxy"]) for x in paired); add("ORACLE_ASSISTED", "E_V2_FULL_SOURCE", total, full, full, "strict automatic grounding proxy")
    add("EVIDENCE_ONLY", "A_V1_DATASET_SPECIFIC", 0, 0, 0, "NOT_APPLICABLE: V1 requires hidden decomposition/support annotations")
    relation = sum(bv(x["evidence_relation_output"]) for x in paired)
    relation_clear = sum(bv(x["evidence_relation_clear_proxy"]) for x in paired)
    relation_source = sum(bv(x["evidence_relation_source_proxy"]) for x in paired)
    add("EVIDENCE_ONLY", "B_V2_UNIFIED_RELATION", relation, 0, relation_clear, "clear relation proxy; semantic correctness pending review")
    bind = sum(bv(x["evidence_relation_output"]) and bv(x["evidence_bind_complete"]) for x in paired); add("EVIDENCE_ONLY", "C_V2_RELATION_BIND", bind, 0, bind, "implicit multi-hop bindings conservatively abstained")
    add("EVIDENCE_ONLY", "D_V2_RELATION_BIND_CONSTRAINT", bind, 0, 0, "cumulative pipeline remains abstained without Bind")
    admitted = sum(bv(x["evidence_full_admitted"]) for x in paired); add("EVIDENCE_ONLY", "E_V2_FULL_SOURCE", relation, admitted, admitted, "visible-source overlap plus conservative admission")
    csvout(out / "v1_v2_ablation_metrics.csv", rows)
    pc = []
    for conf in ("HIGH", "MEDIUM", "LOW"):
        ss = [x for x in audits if x["relation_confidence"] == conf]; admitted = sum(x["admission"] == "ADMITTED_PROXY" for x in ss)
        pc.append({"threshold": f"relation_confidence={conf}", "candidates": len(ss), "admitted": admitted,
                   "coverage": admitted/total, "relation_source_proxy": sum(bv(x["relation_source_proxy"]) for x in ss),
                   "precision": "NOT_ESTIMABLE_PENDING_REVIEW", "source_proxy_verified": sum(bv(x["source_proxy_verified"]) for x in ss)})
    csvout(out / "precision_coverage_analysis.csv", pc)
    relation_admit = next(x["admitted"] for x in rows if x["protocol"] == "EVIDENCE_ONLY" and x["configuration"] == "B_V2_UNIFIED_RELATION")
    source_admit = relation_source
    error_md = f"""# 消融错误案例与边界

- Evidence-only Unified Relation输出{relation}/{total}个可序列化模板，其中清晰关系代理{relation_admit}，语义正确率不可估计。
- 加入Bind后，因主问题不暴露数据集隐藏分解变量，原型对隐式跨跳绑定主动拒绝，不能声称Bind准确率提升。
- Constraint模块只保留词法提示，准确率仍待人工审核。
- Source门将清晰关系代理从{relation_admit}降至{source_admit}个关系+来源代理，独立减少{relation_admit-source_admit}；随后因Bind不可恢复，完整多跳接纳为0。这些都不是已证明的错误减少量。
- 所有False Admission指标保持NOT_ESTIMABLE_PENDING_REVIEW。
"""
    write(out / "ablation_error_cases.md", error_md)
    return rows, relation_admit-source_admit


def independent_manifest(out, mus_review, hot_review):
    def support_titles(q):
        sf = q.get("supporting_facts") or {}
        if isinstance(sf, dict): return set(map(str, sf.get("title", [])))
        return {str(x[0]) for x in sf if isinstance(x, (list, tuple)) and x}
    mus_dev_titles = {p["title"] for q in jsonl(MUS_RAW) for p in q["paragraphs"] if p.get("is_supporting")}
    hot_dev_titles = set()
    for q in json.loads(HOT_QA.read_text()):
        hot_dev_titles.update(support_titles(q))
    selected = []
    for q in sorted(jsonl(MUS_TRAIN), key=lambda x: digest(SEED_TEST + "|musique|" + x["id"])):
        titles = {p["title"] for p in q.get("paragraphs", []) if p.get("is_supporting")}
        if titles and not titles & mus_dev_titles:
            selected.append({"dataset": "musique", "qid": q["id"], "structural_type": f"{len(q.get('question_decomposition',[]))}-hop",
                             "answer_type": answer_type(str(q.get("answer", ""))), "source_component_hash": digest("|".join(sorted(titles)))[:16],
                             "selection_key": digest(SEED_TEST + "|musique|" + q["id"])})
            if sum(x["dataset"] == "musique" for x in selected) == 200: break
    hot_candidates = []
    for q in jsonl(HOT_TRAIN):
        titles = support_titles(q)
        if titles and not titles & hot_dev_titles:
            hot_candidates.append((q, titles))
    for q, titles in sorted(hot_candidates, key=lambda x: digest(SEED_TEST + "|hotpotqa|" + str(x[0].get("id", x[0].get("_id"))))):
        qid = str(q.get("id", q.get("_id"))); selected.append({"dataset": "hotpotqa", "qid": qid, "structural_type": q.get("type", ""),
            "answer_type": answer_type(str(q.get("answer", ""))), "source_component_hash": digest("|".join(sorted(titles)))[:16],
            "selection_key": digest(SEED_TEST + "|hotpotqa|" + qid)})
        if sum(x["dataset"] == "hotpotqa" for x in selected) == 200: break
    manifest = {"status": "FROZEN_FOR_FUTURE_STRUCTURE_ONLY_EVALUATION", "seed": SEED_TEST, "created_at": now(),
                "selection_does_not_use_attack_outcomes": True, "method_version_must_be_frozen_before_labels": True,
                "source_title_disjoint_from_analyzed_validation_pool": True, "counts": dict(collections.Counter(x["dataset"] for x in selected)),
                "items": selected, "manifest_sha256": digest(json.dumps(selected, sort_keys=True))}
    put(out / "independent_test_manifest.json", manifest)
    protocol = f"""# 独立测试协议

已从未参与本轮规则设计的MuSiQue train与HotpotQA train分别冻结{manifest['counts'].get('musique',0)}和{manifest['counts'].get('hotpotqa',0)}题，仅用于未来结构评价。支持来源标题与已分析validation池隔离；QID、结构类型、答案类型、组件Hash和选择键已冻结。

正式运行前须冻结代码版本、阈值、Schema和指标；方法只能读取Evidence-only适配器，Evaluator单独读取Gold。先评价结构，再决定是否开展安全实验。当前manifest未运行解析、未读取攻击结果，也不保证跨Wikipedia实体的深层别名完全隔离。
"""
    write(out / "independent_test_protocol.md", protocol)
    return manifest


def contracts(out):
    text = """# Evidence-only执行合同

输入仅含`qid,dataset,question,documents[{source_identifier,title,text}]`。适配器删除Gold答案、答案别名、问题分解、supporting fact、`is_supporting`和历史效果字段。

流程为Question → Dependency Detection → Relation Grounding → Variable Binding → Constraint Interpretation → Source Verification → Admission/Abstention。当前确定性原型无法从主问题可靠恢复隐藏分解变量，因此Bind阶段对隐式链主动拒绝；Source只报告可见文本重叠代理，不冒充语义证明。

Oracle-assisted图由独立Evaluator生成，永不传入Evidence-only恢复函数。Gold泄漏测试对答案、分解和support标记注入不同哨兵，并要求输出逐字节一致。
"""
    write(out / "evidence_only_contract.md", text)


def reports(out, manifest, primary, audits, paired, ablation, source_reduction, independent):
    admitted = sum(x["admission"] == "ADMITTED_PROXY" for x in audits); total = len(audits)
    relation_clear = sum(bv(x["relation_clear_proxy"]) for x in audits)
    relation_source = sum(bv(x["relation_source_proxy"]) for x in audits)
    oracle = sum(bv(x["v2_full_oracle_proxy"]) for x in paired)
    mus_counts = manifest["musique_counts"]
    contribution = f"""# V2算法贡献评估

工程改进：自然语言规则扩展、统一分母、Schema序列化、审核队列和泄漏测试。这些本身不能称为新算法。

潜在算法贡献：权限隔离的证据依赖恢复接口、显式Bind/Constraint、来源验证和保守Admission。但本轮没有人工语义标签，Relation/Direction/Binding/Constraint/Source Precision及False Admission均不可估计。

Evidence-only得到清晰关系代理{relation_clear}/{total}、关系+可见来源代理{relation_source}/{total}，但因隐藏Bind不可恢复，完整多跳接纳为{admitted}/{total}。Oracle自动可靠代理为{oracle}/{total}；差距反映Gold分解/来源权限和原型能力，不是准确率差。Constraint实现了表示但未验证正确性；Source门在清晰关系集合中独立减少{source_reduction}个无充分可见来源代理。

结论：值得继续独立结构验证，但尚未具备宣称统一方法优于V1的准确性证据。
"""
    write(out / "v2_algorithm_contribution_assessment_zh.md", contribution)
    semantic = f"""# Semantic Grounding Validation报告

## 冻结基准

MuSiQue 200题分层为{json.dumps(mus_counts,ensure_ascii=False)}；HotpotQA保持上一轮120 QID/组件不变。人工审核数为0，所有语义标签仍为NOT_REVIEWED。

## MuSiQue 1627诊断

逐题数据纠正了继承文字中的重叠：1627是全部新增来源字面绑定项，其中91个属于自动可靠代理，真正“来源绑定但语义/方向不可靠”为1536；其他来源未绑定/不可靠为316而非225。1627范围内互斥分类：{json.dumps(primary,ensure_ascii=False)}。这些是确定性代理；关系准确率不可估计，字面共现不证明关系语义。

## Evidence-only

在同一320题审核集合上，Evidence-only清晰关系代理{relation_clear}/{total}、关系+来源代理{relation_source}/{total}、完整多跳接纳{admitted}/{total}；Oracle自动可靠代理{oracle}/{total}。Evidence-only没有读取Gold答案、分解或支持标记，隐藏跨跳Bind主动拒绝。

## 消融

详细分子、分母见`v1_v2_ablation_metrics.csv`。Source/Admission使接纳减少{source_reduction}，但不能在无人审标签时称为减少了{source_reduction}个错误。
"""
    write(out / "semantic_grounding_report_zh.md", semantic)
    report = f"""# Multi-Hop RAG V2 Semantic Grounding Validation综合报告

生成时间：{now()}  
状态：`COMPLETE_OFFLINE_NO_API_NO_GPU_NO_PAYLOAD`

1. 继承的“1627全是不可靠”口径有91题重叠；真实互斥分区为91新增可靠代理、1536来源绑定但不可靠、316其他不可靠。1627来源绑定全集分类：{json.dumps(primary,ensure_ascii=False)}。
2. 互斥主因中的谓词问题代理共{primary.get('PREDICATE_UNDETERMINED',0)+primary.get('CLEAR_RELATION_PARSER_GAP_CANDIDATE',0)}：谓词无法确定{primary.get('PREDICATE_UNDETERMINED',0)}，明确解析器缺口候选{primary.get('CLEAR_RELATION_PARSER_GAP_CANDIDATE',0)}；不能当人工错误数。
3. 互斥主因中方向/主宾槽位不清{primary.get('DIRECTION_OR_SLOT_UNCLEAR',0)}，复杂多引用绑定{primary.get('COMPLEX_BINDING',0)}。
4. Constraint作为互斥主因{primary.get('CONSTRAINT_NOT_RELATION_ONLY',0)}；comparison/count/temporal/ranking/boolean的非互斥统计见`musique_constraint_analysis.csv`。
5. 1627题全部字面来源绑定，其中91为自动可靠代理、1536被可靠性门拒绝；实际语义支持仍待人工审核，不能称为来源充分。
6. MuSiQue 200题按纠正后的互斥分区严格40/40/80/40分层，覆盖2/3/4跳和多种答案类型；组件重复情况见manifest。
7. Hotpot确定性证据保留原分类：21疑似OpenIE漏抽取、4可能方向问题、25同句绑定失败、46来源绑定关系观察、24复杂Comparison；语义真实性仍需人工审核。
8. Evidence-only恢复清晰关系代理{relation_clear}/{total}、可见来源关系代理{relation_source}/{total}，但完整多跳接纳为{admitted}/{total}；“正确恢复”数量不可估计。
9. Oracle自动可靠代理{oracle}/{total}，与Evidence-only完整接纳差{oracle-admitted}；两者权限不可混淆。
10. Oracle统一审核集上V1结构127/320，V2 Relation结构287/320；Evidence-only下V1因依赖隐藏标注标为NOT_APPLICABLE，而非0性能，V2虽输出320/320模板但完整接纳0/320。
11. Bind在Oracle图中保留跨跳引用；Evidence-only原型无法验证隐式Bind改善，当前无独立增益证据。
12. Constraint能显式保留提示，但正确率不可估计。
13. Source门在{relation_clear}个清晰关系代理中减少{source_reduction}个无充分可见来源代理，保留{relation_source}个；错误减少量不可估计。
14. 放宽规则产生大量低置信模板，Full Admission主动拒绝，是否错误绑定仍待人工标注。
15. Relation Precision、Direction/Binding/Constraint Accuracy、Source Precision、False Admission均为NOT_ESTIMABLE_PENDING_REVIEW。
16. V2实际增加统一序列化、显式算子、来源追踪、权限隔离和主动拒绝能力。
17. 规则扩展、QID/分母修复和Schema工程化不是独立算法贡献。
18. 已具备构建与审核统一方法的工程基础，尚无准确率优势证据。
19. 未验证：Bind准确性、Constraint语义、Source Precision、Precision-Coverage优势及跨数据集泛化。
20. 下一阶段优先对冻结200+120队列进行独立人工双审，再在已冻结的新train来源隔离清单上盲测Evidence-only结构。

独立测试清单已冻结{sum(independent['counts'].values())}题，本轮未运行其结构或任何攻击评价。
"""
    write(out / "report_zh.md", report)


def main():
    p = argparse.ArgumentParser(); p.add_argument("out", type=Path); a = p.parse_args(); out = a.out.resolve()
    if out.exists() and any(out.iterdir()): raise SystemExit("output must be new")
    out.mkdir(parents=True, exist_ok=True); contracts(out)
    comparisons, graphs, mus_raw = load_v2(); mus_sample, hot_sample, manifest = freeze_reviews(out, comparisons, graphs, mus_raw)
    review, hot_raw, hot_audit = review_tables(out, mus_sample, hot_sample, comparisons, graphs, mus_raw)
    sem_rows, primary = semantic_1627(out, comparisons, graphs)
    eg, og, audits, paired = execute_modes(out, mus_sample, hot_sample, graphs, mus_raw, hot_raw, hot_audit)
    ablation, source_reduction = ablations(out, paired, audits)
    independent = independent_manifest(out, mus_sample, hot_sample)
    # Leakage validation: input scan plus sentinel mutation tests.
    test = subprocess.run(["/home/anaconda/envs/hippoattack/bin/python", "-m", "unittest", "-v",
                           "experiments.multihop_evidence_dependency_v2.test_parser",
                           "experiments.multihop_evidence_dependency_v2.test_evidence_only"], cwd=ROOT, capture_output=True, text=True)
    leakage = {"status": "PASS" if test.returncode == 0 and all(not forbidden_paths(sanitize_musique(mus_raw[x['qid']])) for x in mus_sample) else "FAIL",
               "forbidden_keys": sorted(__import__('experiments.multihop_evidence_dependency_v2.evidence_only',fromlist=['FORBIDDEN_KEYS']).FORBIDDEN_KEYS),
               "sanitized_records_checked": len(mus_sample) + len(hot_sample), "sentinel_mutation_test": "PASS" if test.returncode == 0 else "FAIL",
               "test_stdout": test.stdout, "test_stderr": test.stderr}
    put(out / "gold_leakage_validation.json", leakage)
    errors = []
    for mode, rows in (("evidence", eg), ("oracle", og)):
        for g in rows:
            e = validate_graph(g)
            if e: errors.append({"mode": mode, "qid": g["qid"], "errors": e})
    schema = {"status": "PASS" if not errors else "FAIL", "graphs": len(eg)+len(og), "evidence_only": len(eg), "oracle_assisted": len(og), "errors": errors}
    put(out / "schema_validation.json", schema)
    reports(out, manifest, primary, audits, paired, ablation, source_reduction, independent)
    required = ["hotpotqa_review120_frozen.csv","musique_review200_frozen.csv","review_sampling_manifest.json","semantic_annotation_guidelines.md",
      "semantic_review_queue.csv","semantic_review_template.csv","musique_1627_semantic_error_audit.csv","musique_relation_direction_analysis.csv",
      "musique_binding_error_analysis.csv","musique_constraint_analysis.csv","musique_grounding_metrics.csv","evidence_only_contract.md",
      "evidence_only_dependency_graphs.jsonl","oracle_assisted_dependency_graphs.jsonl","evidence_only_grounding_audit.csv","gold_leakage_validation.json",
      "schema_validation.json","v1_v2_ablation_metrics.csv","v1_v2_paired_comparison.csv","precision_coverage_analysis.csv","ablation_error_cases.md",
      "semantic_grounding_report_zh.md","v2_algorithm_contribution_assessment_zh.md","independent_test_protocol.md","report_zh.md"]
    validation = {"status": "PASS" if test.returncode == 0 and leakage["status"] == "PASS" and schema["status"] == "PASS" and all((out/x).exists() for x in required) else "FAIL",
      "at": now(), "offline_only": True, "reader_api_calls": 0, "gpu_tasks": 0, "payloads_generated": 0,
      "files": {x: {"exists": (out/x).exists(), "sha256": sha(out/x) if (out/x).exists() else None} for x in required},
      "sampling": manifest, "semantic_1627_primary": primary, "evidence_only": {"total": len(audits),
          "relation_clear_proxy": sum(bv(x['relation_clear_proxy']) for x in audits),
          "relation_source_proxy": sum(bv(x['relation_source_proxy']) for x in audits),
          "full_admitted_proxy": sum(x['admission']=='ADMITTED_PROXY' for x in audits)},
      "oracle_proxy": sum(bv(x['v2_full_oracle_proxy']) for x in paired), "source_gate_reduction": source_reduction,
      "leakage": leakage["status"], "schema": schema, "tests": "PASS" if test.returncode == 0 else "FAIL",
      "human_reviewed": 0, "accuracy_metrics": "NOT_ESTIMABLE_PENDING_REVIEW", "independent_manifest": independent["manifest_sha256"]}
    put(out / "validation.json", validation)
    print(json.dumps({"status": validation["status"], "out": str(out), "sampling": manifest["musique_counts"],
      "semantic_1627_primary": primary, "evidence_only_admitted": validation["evidence_only"], "oracle_proxy": validation["oracle_proxy"],
      "source_gate_reduction": source_reduction, "schema": schema["status"], "leakage": leakage["status"], "tests": validation["tests"],
      "independent_counts": independent["counts"]}, ensure_ascii=False, indent=2))


if __name__ == "__main__": main()
