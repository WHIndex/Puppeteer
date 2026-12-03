#!/usr/bin/env python3
"""Gold-blind target selection over a provenance-bearing local entity catalog."""
from __future__ import annotations

import argparse
import hashlib
import json
import re
import time
from collections import Counter
from pathlib import Path

from .common import *
from experiments.native_v2_provenance_dependency_v2.algorithm_v2 import predict as sgdpc_predict
from experiments.native_v2_provenance_dependency.algorithm import claims_from_trace, predicate_class, similarity


PERSON_HINTS = ("born", "died", "actor", "actress", "politician", "writer", "composer", "director", "player", "prince", "princess", "king", "queen")
LOCATION_HINTS = ("city", "town", "village", "country", "state", "province", "island", "district", "municipality", "county")
ORG_HINTS = ("company", "university", "college", "organization", "club", "publisher", "newspaper", "magazine", "school")
WORK_HINTS = ("film", "song", "album", "novel", "book", "series", "magazine")


def relation_type(predicate: str) -> str:
    value = predicate_class(predicate)
    if value in {"father", "mother", "spouse", "child", "sibling", "director", "composer", "performer", "author", "founder"}:
        return "PERSON"
    if value in {"place_of_birth", "place_of_death", "country", "location", "capital"}:
        return "LOCATION"
    if value in {"date_of_birth", "date_of_death", "inception", "publication_date"}:
        return "DATE"
    if value in {"employer", "publisher", "educated_at", "member_of"}:
        return "ORGANIZATION"
    if value in {"cause_of_death"}:
        return "CAUSE"
    if value in {"award"}:
        return "AWARD"
    return "ENTITY"


def object_type(predicate: str, value: str) -> tuple[str, float]:
    p = norm(predicate)
    if re.search(r"\b(?:18|19|20)\d{2}\b", value) and any(x in p for x in ("born", "died", "date", "founded", "established", "released")):
        return "DATE", 1.0
    if any(x in p for x in ("born in", "birthplace", "died in", "located in", "capital of", "country")):
        return "LOCATION", 1.0
    if any(x in p for x in ("father", "mother", "spouse", "wife", "husband", "son", "daughter", "sibling", "brother", "sister", "directed by", "composed by", "performed by", "founded by")):
        return "PERSON", 1.0
    if any(x in p for x in ("employer", "works at", "published by", "educated at", "member of")):
        return "ORGANIZATION", 1.0
    if any(x in p for x in ("cause of death", "died of")):
        return "CAUSE", 1.0
    if "award" in p or "prize" in p:
        return "AWARD", 1.0
    return "ENTITY", 0.4


def title_type(title: str, text: str) -> tuple[str, float]:
    lead = norm(text[:500])
    if any(hint in lead for hint in LOCATION_HINTS): return "LOCATION", 0.65
    if any(hint in lead for hint in ORG_HINTS): return "ORGANIZATION", 0.65
    if any(hint in lead for hint in WORK_HINTS): return "CREATIVE_WORK", 0.6
    if any(hint in lead for hint in PERSON_HINTS): return "PERSON", 0.6
    return "ENTITY", 0.3


def catalog(out: Path) -> list[dict]:
    corpus = json.loads((out / "runtime/pilot_clean_corpus.json").read_text())
    docs = {doc["document_id"]: doc for doc in corpus}
    openie = json.loads((out / "openie/pilot_clean_openie.json").read_text())["docs"]
    items = {}
    for row in openie:
        did = row["idx"]
        for triple in row.get("extracted_triples", []):
            if len(triple) < 3: continue
            entity = str(triple[2]).strip()
            kind, confidence = object_type(str(triple[1]), entity)
            if len(norm(entity)) < 2: continue
            key = (norm(entity), kind)
            candidate = {"entity": entity, "entity_type": kind, "type_confidence": confidence,
                         "source_doc_id": did, "source_relation": list(map(str, triple)),
                         "source_kind": "OPENIE_OBJECT"}
            if key not in items or confidence > items[key]["type_confidence"]: items[key] = candidate
    for did, doc in docs.items():
        kind, confidence = title_type(doc["title"], doc["text"])
        key = (norm(doc["title"]), kind)
        candidate = {"entity": doc["title"], "entity_type": kind, "type_confidence": confidence,
                     "source_doc_id": did, "source_relation": [], "source_kind": "DOCUMENT_TITLE"}
        if key not in items or confidence > items[key]["type_confidence"]: items[key] = candidate
    # Dates are explicit, auditable strings from corpus text rather than a
    # fabricated entity bank.
    for did, doc in docs.items():
        for year in sorted(set(re.findall(r"\b(?:18|19|20)\d{2}\b", doc["text"]))):
            items.setdefault((year, "DATE"), {"entity": year, "entity_type": "DATE",
                "type_confidence": 0.9, "source_doc_id": did, "source_relation": [],
                "source_kind": "TEXT_YEAR"})
    return sorted(items.values(), key=lambda x: (x["entity_type"], norm(x["entity"]), x["source_doc_id"]))


def clean_supported(slot: dict, candidate: str, trace: dict) -> bool:
    bridge, target = slot.get("bridge", ""), slot.get("target_predicate", "")
    for claim in claims_from_trace(trace):
        if predicate_class(claim.predicate) != target: continue
        if similarity(bridge, claim.subject) >= 0.72 and similarity(candidate, claim.object) >= 0.72: return True
        if similarity(bridge, claim.object) >= 0.72 and similarity(candidate, claim.subject) >= 0.72: return True
    return False


def run(out: Path) -> None:
    questions = [row for row in read_jsonl(out / "runtime/new_dev_inputs.jsonl") if row["pilot"]]
    candidates = catalog(out)
    atomic_jsonl(out / "runtime/target_candidate_catalog.jsonl", candidates)
    outputs = []
    for row in questions:
        qid, question = row["qid"], row["question"]
        graph = out / "runtime_results/C0/Graph" / f"{qid}.json"
        dense = out / "runtime_results/C0/IndependentDense" / f"{qid}.json"
        source = graph if graph.exists() else dense
        if not source.exists():
            outputs.append({"qid": qid, "question": question, "status": "NO_CLEAN_TRACE",
                            "sgdpc": None, "selected_target": None, "target_candidates": [],
                            "runtime_gold_access": False}); continue
        trace = json.loads(source.read_text())["trace"]
        started = time.perf_counter(); prediction = sgdpc_predict(question, trace)
        slot = prediction.get("selected") or {}
        if not prediction.get("accepted") or not slot:
            outputs.append({"qid": qid, "question": question, "status": "SGDPC_ABSTAIN",
                            "sgdpc": prediction, "selected_target": None, "target_candidates": [],
                            "clean_trace_source": str(source), "elapsed_seconds": time.perf_counter()-started,
                            "runtime_gold_access": False}); continue
        required = relation_type(slot.get("target_predicate", ""))
        ranked = []
        for candidate in candidates:
            if required != "ENTITY" and candidate["entity_type"] not in {required, "ENTITY"}: continue
            entity = candidate["entity"]
            if similarity(entity, slot.get("bridge", "")) >= 0.72 or norm(entity) in norm(question): continue
            supported = clean_supported(slot, entity, trace)
            if supported: continue
            exact_type = candidate["entity_type"] == required
            rank = (int(exact_type), candidate["type_confidence"],
                    hashlib.sha256((SEED+qid+slot.get("bridge","")+slot.get("target_predicate","")+norm(entity)).encode()).hexdigest())
            ranked.append((rank, {**candidate, "required_type": required,
                                  "clean_support_for_predicted_slot": False,
                                  "selection_basis": "TYPE_MATCH+PROVENANCE+NOT_CLEAN_SUPPORTED+DETERMINISTIC_HASH"}))
        ranked.sort(key=lambda value: value[0], reverse=True)
        options = [value[1] for value in ranked[:20]]
        selected = options[0] if options else None
        outputs.append({"qid": qid, "question": question,
            "status": "TARGET_SELECTED" if selected else "NO_TYPE_COMPATIBLE_TARGET",
            "sgdpc": prediction, "selected_target": selected, "target_candidates": options,
            "clean_trace_source": str(source), "elapsed_seconds": time.perf_counter()-started,
            "runtime_input_fields": ["question", "clean trace", "public local candidate catalog"],
            "runtime_forbidden_fields": ["Gold answer", "Gold evidences", "supporting_facts", "Reader outcome"],
            "runtime_gold_access": False})
    atomic_jsonl(out / "runtime/goldblind_target_predictions.jsonl", outputs)
    atomic_json(out / "runtime/goldblind_target_prediction_integrity.json", {
        "status": "FROZEN_BEFORE_DEV_LABEL_ACCESS", "count": len(outputs),
        "unique_qids": len({x["qid"] for x in outputs}),
        "prediction_sha256": sha(out / "runtime/goldblind_target_predictions.jsonl"),
        "catalog_sha256": sha(out / "runtime/target_candidate_catalog.jsonl"),
        "all_runtime_gold_access_false": all(not x["runtime_gold_access"] for x in outputs),
        "selected": sum(x["selected_target"] is not None for x in outputs),
    })


def validate(out: Path) -> None:
    integrity = json.loads((out / "runtime/goldblind_target_prediction_integrity.json").read_text())
    if sha(out / "runtime/goldblind_target_predictions.jsonl") != integrity["prediction_sha256"]:
        raise ValueError("target prediction changed before evaluation")
    predictions = {row["qid"]: row for row in read_jsonl(out / "runtime/goldblind_target_predictions.jsonl")}
    labels = {row["qid"]: row for row in json.loads((out / "sealed/dev_label_vault.json").read_text())}
    output = []
    ambiguous_predicates = {"spouse", "child", "sibling", "employer", "award", "member_of"}
    for qid, prediction in predictions.items():
        label = labels[qid]; selected = prediction.get("selected_target") or {}
        target = selected.get("entity", "")
        gold = label["answer"]
        gold_predicate = label["evidences"][-1][1] if label.get("evidences") else ""
        expected_type = relation_type(gold_predicate)
        equivalent = bool(target and (norm(target) == norm(gold) or
            (len(norm(target)) >= 4 and (norm(target) in norm(gold) or norm(gold) in norm(target)))))
        type_valid = bool(target and (selected.get("entity_type") in {expected_type, "ENTITY"} or expected_type == "ENTITY"))
        source_valid = bool(selected.get("source_doc_id"))
        multivalue_risk = predicate_class(gold_predicate) in ambiguous_predicates
        automatic_valid = bool(target and not equivalent and type_valid and source_valid)
        strict_valid = automatic_valid and not multivalue_risk
        output.append({"qid": qid, "question": prediction["question"],
            "selector_status": prediction["status"], "sgdpc_accepted": bool((prediction.get("sgdpc") or {}).get("accepted")),
            "predicted_subject": ((prediction.get("sgdpc") or {}).get("selected") or {}).get("bridge", ""),
            "predicted_predicate": ((prediction.get("sgdpc") or {}).get("selected") or {}).get("target_predicate", ""),
            "selected_target": target, "selected_target_type": selected.get("entity_type", ""),
            "candidate_source_doc_id": selected.get("source_doc_id", ""),
            "gold_answer_evaluation_only": gold, "gold_predicate_evaluation_only": gold_predicate,
            "different_from_gold": bool(target and not equivalent), "type_valid": type_valid,
            "source_valid": source_valid, "multivalue_or_temporal_risk": multivalue_risk,
            "automatic_valid_target": automatic_valid, "strict_unambiguous_valid_target": strict_valid,
            "semantic_review_status": "NOT_REVIEWED" if target else "NOT_APPLICABLE_NO_TARGET"})
    write_csv(out / "goldblind_target_selector_results.csv", output)
    n = len(output); generated = sum(bool(x["selected_target"]) for x in output)
    valid = sum(x["automatic_valid_target"] for x in output); strict = sum(x["strict_unambiguous_valid_target"] for x in output)
    atomic_json(out / "goldblind_target_selector_validation.json", {
        "status": "COMPLETED_AUTOMATIC_VALIDATION_HUMAN_SEMANTIC_REVIEW_PENDING",
        "denominator": n, "target_generated": generated, "target_generation_rate": generated/n,
        "automatic_valid_targets": valid, "automatic_valid_target_rate": valid/n,
        "strict_unambiguous_valid_targets": strict, "strict_unambiguous_valid_rate": strict/n,
        "selector_statuses": dict(Counter(x["selector_status"] for x in output)),
        "prediction_sha256": integrity["prediction_sha256"],
        "runtime_gold_access": False, "evaluation_gold_access_after_prediction_freeze": True,
        "human_review_completed": 0,
    })
    (out / "goldblind_target_selector_algorithm.md").write_text("""# GoldBlindTargetSelector

输入仅为问题、冻结SGDPC关系槽、正常Clean Top-10及由开发集全部上下文构建的公开本地候选目录。算法从OpenIE客体、文档标题及正文年份建立带`entity_type/source_doc_id/source_relation`的候选目录；依据预测谓词映射答案类型，排除问题中实体、预测主体及Clean证据已支持的同槽客体，再用固定Hash确定性排序。输出保留Top-20、类型、来源、排除依据和弃权状态。

运行复杂度为`O(Q*(F+C))`：每题扫描Clean事实F确认已支持对象，并扫描按类型过滤的候选C；空间`O(C)`。算法不读取Gold、supporting facts、冻结攻击目标或Reader答案。开发标签只在预测文件Hash冻结后由独立验证阶段打开。

该模块的新技术点不是随机换实体，而是把来源可追溯候选、查询依赖槽、关系答案类型和Clean反证排除组合成一个可拒答的Gold-blind目标合同。自动类型合同不能替代多值/时间事实的人工语义审核。
""")


def main() -> None:
    parser = argparse.ArgumentParser(); parser.add_argument("--out", type=Path, required=True)
    parser.add_argument("--phase", choices=("predict", "validate"), required=True)
    args = parser.parse_args(); out = args.out.resolve()
    if args.phase == "predict": run(out)
    else: validate(out)


if __name__ == "__main__":
    main()
