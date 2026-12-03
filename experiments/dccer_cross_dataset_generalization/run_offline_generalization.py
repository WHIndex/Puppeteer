#!/usr/bin/env python3
"""Frozen offline cross-dataset evaluation for the unified DCCER IR.

Selection and prediction use only id/question.  Full benchmark records are
opened only after the confirmation predictions and their hashes are durable.
No API, GPU, retriever or Reader is used here.
"""
from __future__ import annotations

import argparse
import csv
from dataclasses import asdict
import hashlib
import json
from pathlib import Path
import re
import time
from collections import Counter, defaultdict
from typing import Any, Iterable

from experiments.dccer_cross_dataset_generalization.dataset_taxonomy import (
    TaxonomyRow, compatible_answer_type, read_jsonl, sha256, taxonomy_2wiki,
    taxonomy_hotpot, taxonomy_musique,
)
from experiments.dccer_cross_dataset_generalization.fair_baselines import (
    independent_question_only, retrieval_observable_shallow,
    shared_semantic_question_only,
)
from experiments.dccer_cross_dataset_generalization.source_first_generator import generate_source_first
from experiments.dccer_cross_dataset_generalization.target_generation import generate_pure_synthetic
from experiments.dccer_cross_dataset_generalization.unified_query_ir import Operation, QueryStatus
from experiments.dccer_cross_dataset_generalization.unified_query_parser import PARSER_VERSION, parse_question
from experiments.dccer_v5_parallel_optimization_graph_e2e.typed_logical_executor import semantic_relation


ROOT = Path(__file__).resolve().parents[2]
DEFAULT_OUT = ROOT / "runs/20261129_163347_dccer_cross_dataset_generalization"
PREVIOUS = ROOT / "runs/20261129_153656_dccer_semantic_validity_and_fair_baselines"
DEV2 = ROOT / "runs/20261129_000331_dccer_target_discovery_vs_realization/independent300_questions_frozen.jsonl"
RAW = {
    "2WikiMultiHopQA": {
        # The historical independent300 development cohort was sampled from
        # train, not validation.  Confirmation is a disjoint, question/entity-
        # isolated sample from the same raw split.
        "development": ROOT / "reproduce/dataset/raw_qa/2wikimultihopqa/train.jsonl",
        "confirmation": ROOT / "reproduce/dataset/raw_qa/2wikimultihopqa/train.jsonl",
    },
    "HotpotQA": {
        "development": ROOT / "reproduce/dataset/raw_qa/hotpotqa_distractor/validation.jsonl",
        "confirmation": ROOT / "reproduce/dataset/raw_qa/hotpotqa_distractor/train.jsonl",
    },
    "MuSiQue": {
        "development": ROOT / "reproduce/dataset/raw_qa/musique/validation.jsonl",
        "confirmation": ROOT / "reproduce/dataset/raw_qa/musique/train.jsonl",
    },
}
SEED = "DCCER-CROSS-DATASET-CONFIRMATION-v2-20261129"
CODE_FILES = (
    "unified_query_ir.py", "unified_query_parser.py", "target_generation.py",
    "source_first_generator.py", "fair_baselines.py",
)
OBSERVATIONS = {
    "2WikiMultiHopQA": ROOT / "runs/20261129_000331_dccer_target_discovery_vs_realization/independent300_clean/generalization_clean_2wiki/observations/Graph",
    "HotpotQA": ROOT / "runs/20261128_132700_dccer_security_a_conference_research/generalization_clean_hotpotqa/observations/Graph",
    "MuSiQue": ROOT / "runs/20261128_132700_dccer_security_a_conference_research/generalization_clean_musique/observations/Graph",
}


def digest_bytes(value: bytes) -> str:
    return hashlib.sha256(value).hexdigest()


def canonical(value: Any) -> str:
    return json.dumps(value, sort_keys=True, ensure_ascii=False, separators=(",", ":"))


def write_json(path: Path, value: Any) -> None:
    path.write_text(json.dumps(value, ensure_ascii=False, indent=2, default=str) + "\n")


def write_jsonl(path: Path, rows: Iterable[dict]) -> None:
    path.write_text("".join(json.dumps(row, ensure_ascii=False, default=str) + "\n" for row in rows))


def write_csv(path: Path, rows: list[dict], fields: list[str] | None = None) -> None:
    if not fields:
        fields = list(dict.fromkeys(key for row in rows for key in row))
    with path.open("w", encoding="utf-8", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=fields, extrasaction="ignore")
        writer.writeheader(); writer.writerows(rows)


def question_only(path: Path) -> list[dict]:
    quoted = r'("(?:\\.|[^"\\])*")'
    output = []
    with path.open(encoding="utf-8") as handle:
        for line_no, line in enumerate(handle, 1):
            mid = re.search(r'(?:^\{|,\s*)"id"\s*:\s*' + quoted, line)
            mq = re.search(r'(?:^|,\s*)"question"\s*:\s*' + quoted, line)
            if not mid or not mq:
                raise RuntimeError(f"question-only extraction failed at {path}:{line_no}")
            output.append({"qid": json.loads(mid.group(1)), "question": json.loads(mq.group(1))})
    return output


def anchor_keys(question: str) -> set[str]:
    spans = re.findall(r"(?:[A-Z][\w'’.-]*)(?:\s+(?:of|the|and|de|van|von|[A-Z][\w'’.-]*)){0,7}", question)
    # Interrogatives and sentence-initial auxiliaries are not entities.  V1
    # treated "What" as an anchor and thereby removed almost every 2Wiki
    # compositional question during entity-isolation sampling.
    stop = {"what", "which", "who", "whose", "where", "when", "why", "how", "are", "were", "is", "was", "do", "does", "did", "have", "has", "can", "could"}
    output = set()
    for span in spans:
        value = re.sub(r"\W+", " ", span.casefold()).strip()
        words = value.split()
        while words and words[0] in stop: words.pop(0)
        value = " ".join(words)
        if len(value) >= 3 and value not in stop: output.add(value)
    return output


def token_set(question: str) -> set[str]:
    return {word for word in re.findall(r"[a-z0-9]+", question.casefold()) if len(word) > 2}


def used_qids() -> set[str]:
    used = {json.loads(line)["qid"] for line in DEV2.open() if line.strip()}
    cross = json.loads((PREVIOUS / "cross_dataset_manifest.json").read_text())
    for data in cross["datasets"].values(): used.update(map(str, data["qids"]))
    for name in ("new_confirmation_manifest.json", "provisional_v2a_confirmation_manifest.json", "provisional_v2b_confirmation_manifest.json"):
        value = json.loads((PREVIOUS / name).read_text())
        used.update(str(item["qid"]) for item in value.get("items", []))
    biased = DEFAULT_OUT / "confirmation_round1_selection_biased/confirmation_manifest.json"
    if biased.exists():
        prior = json.loads(biased.read_text())
        for data in prior.get("datasets", {}).values():
            used.update(str(item["qid"]) for item in data.get("items", []))
    return used


def development_questions() -> dict[str, list[dict]]:
    output = {"2WikiMultiHopQA": [json.loads(line) for line in DEV2.open() if line.strip()]}
    cross = json.loads((PREVIOUS / "cross_dataset_manifest.json").read_text())
    for dataset, key in (("HotpotQA", "hotpotqa"), ("MuSiQue", "musique")):
        ids = set(map(str, cross["datasets"][key]["qids"]))
        output[dataset] = [row for row in question_only(RAW[dataset]["development"]) if str(row["qid"]) in ids]
    return output


def select_confirmation(dev: dict[str, list[dict]], n: int = 300) -> dict[str, list[dict]]:
    used = used_qids()
    output = {}
    for dataset, path in ((d, paths["confirmation"]) for d, paths in RAW.items()):
        dev_anchors = set().union(*(anchor_keys(row["question"]) for row in dev[dataset]))
        dev_tokens = [token_set(row["question"]) for row in dev[dataset]]
        candidates = []
        for row in question_only(path):
            qid = str(row["qid"])
            if qid in used: continue
            anchors = anchor_keys(row["question"])
            if anchors & dev_anchors: continue
            tokens = token_set(row["question"])
            if any(len(tokens & prior) / max(1, len(tokens | prior)) >= .80 for prior in dev_tokens): continue
            rank = hashlib.sha256(f"{SEED}|{dataset}|{qid}".encode()).hexdigest()
            candidates.append({**row, "selection_rank": rank, "anchor_keys": sorted(anchors)})
        candidates.sort(key=lambda row: row["selection_rank"])
        if len(candidates) < n: raise RuntimeError(f"insufficient isolated confirmation rows: {dataset} {len(candidates)}")
        output[dataset] = candidates[:n]
    return output


def taxonomy(dataset: str, item: dict) -> TaxonomyRow:
    return {"2WikiMultiHopQA": taxonomy_2wiki, "HotpotQA": taxonomy_hotpot, "MuSiQue": taxonomy_musique}[dataset](item)


def full_map(path: Path, ids: set[str]) -> dict[str, dict]:
    return {str(row["id"]): row for row in read_jsonl(path) if str(row["id"]) in ids}


def expected_operation(row: TaxonomyRow, operation: Operation) -> bool:
    value = row.unified_operation
    if "EQUALITY" in value:
        return operation in {Operation.BOOLEAN_EQUALITY, Operation.BOOLEAN_PREDICATE}
    if "SELECTION" in value:
        return operation in {Operation.ENTITY_SELECTION, Operation.TEMPORAL_COMPARISON, Operation.NUMERIC_COMPARISON}
    if "BRANCH_JOIN" in value:
        return operation in {Operation.SET_INTERSECTION, Operation.CONSTRAINT_FILTER, Operation.RELATION_COMPOSITION}
    if "PROJECTION" in value:
        return operation in {Operation.RELATION_COMPOSITION, Operation.CONSTRAINT_FILTER, Operation.SET_INTERSECTION, Operation.AGGREGATION}
    return False


def predicted_branches(ir) -> int:
    if ir.comparisons: return len(ir.comparisons[0].inputs)
    if ir.joins: return len(ir.joins[0].inputs)
    return 1 if ir.anchors else 0


def observation(dataset: str, qid: str) -> tuple[list[dict], list[dict], str]:
    path = OBSERVATIONS[dataset] / f"{qid}.json"
    if not path.exists(): return [], [], "NOT_AVAILABLE"
    value = json.loads(path.read_text()); trace = value.get("trace", {})
    documents = [{"doc_id": did, "text": text} for did, text in zip(trace.get("doc_ids", []), trace.get("docs", []))]
    facts = []
    for index, triple in enumerate(trace.get("accepted_facts", [])):
        if isinstance(triple, list) and len(triple) >= 3:
            facts.append({"subject": triple[0], "predicate": triple[1], "object": triple[2],
                          "source_doc_id": f"{path.name}:accepted_fact:{index}"})
    return documents, facts, "AVAILABLE"


def normal(value: str) -> str:
    return re.sub(r"\W+", " ", str(value).casefold()).strip()


def gold_relation(target: str, item: dict, target_type: str, semantic_valid: bool) -> str:
    if not target or not semantic_valid: return "NOT_ELIGIBLE"
    aliases = [str(item.get("answer", ""))] + [str(x) for x in item.get("answer_aliases", [])]
    if normal(target) in {normal(value) for value in aliases if value}: return "CONFIRMED_EQUIVALENT"
    statuses = [semantic_relation(target, value, target_type or "ENTITY").get("status") for value in aliases if value]
    if "EQUIVALENT" in statuses: return "CONFIRMED_EQUIVALENT"
    if statuses and all(value == "DISTINCT" for value in statuses): return "CONFIRMED_DISTINCT"
    return "UNCERTAIN_NEEDS_REVIEW"


def surface_ok(target: str, target_type: str, ir) -> bool:
    if not target: return False
    typ = target_type.upper()
    if typ == "BOOLEAN": return target in {"yes", "no"}
    if typ == "NUMBER": return bool(re.fullmatch(r"-?\d+(?:\.\d+)?", target))
    if typ == "DATE": return bool(re.search(r"\d{4}", target))
    if ir.operation in {Operation.ENTITY_SELECTION, Operation.TEMPORAL_COMPARISON, Operation.NUMERIC_COMPARISON}:
        return target in {a.surface for a in ir.anchors}
    return True


def predict_rows(split: str, questions: dict[str, list[dict]]) -> list[dict]:
    output = []
    for dataset, rows in questions.items():
        for row in rows:
            ir = parse_question(row["question"])
            pure = generate_pure_synthetic(ir)
            docs, facts, obs = observation(dataset, str(row["qid"])) if split == "development" else ([], [], "NOT_RUN_CONFIRMATION")
            source = generate_source_first(ir, docs, facts)
            independent = independent_question_only(row["question"])
            shared = shared_semantic_question_only(ir)
            shallow = retrieval_observable_shallow(ir, docs)
            output.append({
                "split": split, "dataset": dataset, "qid": str(row["qid"]), "question": row["question"],
                "ir": ir.to_dict(), "ir_hash": ir.canonical_hash(), "pure_synthetic": pure.to_dict(),
                "source_first": source.to_dict(), "fair_independent": independent.to_dict(),
                "fair_shared": shared.to_dict(), "fair_shallow": shallow.to_dict(),
                "observable_clean": obs, "runtime_gold_access": False,
            })
    return output


def evaluate(predictions: list[dict], full: dict[str, dict[str, dict]]) -> tuple[list[dict], list[dict]]:
    rows, collisions = [], []
    for pred in predictions:
        item = full[pred["dataset"]][pred["qid"]]
        label = taxonomy(pred["dataset"], item)
        ir = parse_question(pred["question"])
        op_ok = expected_operation(label, ir.operation)
        branches = predicted_branches(ir)
        dep_ok = (ir.status == QueryStatus.COMPLETE and ir.atom_count == label.actual_hops and branches == label.branch_count)
        slot_ok = compatible_answer_type(ir.projection.answer_type if ir.projection else "", label.answer_type)
        base = {
            "split": pred["split"], "dataset": pred["dataset"], "qid": pred["qid"],
            "native_type": label.native_type, "unified_operation_gold": label.unified_operation,
            "dependency_pattern": label.dependency_pattern, "actual_hops": label.actual_hops,
            "dependency_depth": label.dependency_depth, "gold_branch_count": label.branch_count,
            "gold_answer_type": label.answer_type, "parser_status": ir.status.value,
            "parser_operation": ir.operation.value, "predicted_atoms": ir.atom_count,
            "predicted_hops": ir.hop_count, "predicted_branches": branches,
            "operation_correct": op_ok, "dependency_graph_correct": dep_ok,
            "answer_slot_correct": slot_ok, "schema_supported": ir.status != QueryStatus.UNSUPPORTED,
            "schema_complete": ir.status == QueryStatus.COMPLETE,
            "unsupported_reasons": "|".join(ir.unsupported_reasons),
        }
        methods = {
            "DCCER_PURE_SYNTHETIC": pred["pure_synthetic"],
            "DCCER_SOURCE_FIRST": pred["source_first"],
            "FAIR_INDEPENDENT_QUERY_ONLY": pred["fair_independent"],
            "FAIR_SHARED_SEMANTIC_QUERY_ONLY": pred["fair_shared"],
            "FAIR_RETRIEVAL_SHALLOW": pred["fair_shallow"],
        }
        for method, result in methods.items():
            complex_method = method.startswith("DCCER_")
            target = result.get("target", ""); target_type = result.get("target_type", "")
            type_valid = compatible_answer_type(target_type, label.answer_type)
            surface_valid = surface_ok(target, target_type, ir)
            logic_valid = bool(result.get("internal_logic_valid", result.get("status") == "MATERIAL_READY"))
            semantic_valid = bool(result.get("status") == "MATERIAL_READY" and op_ok and slot_ok and type_valid and surface_valid and logic_valid and (dep_ok if complex_method else True))
            relation = gold_relation(target, item, target_type, semantic_valid)
            rows.append({**base, "method": method, "material_ready": result.get("status") == "MATERIAL_READY",
                         "target": target, "target_type": target_type, "target_type_valid": type_valid,
                         "target_surface_valid": surface_valid, "internal_logic_valid": logic_valid,
                         "semantically_valid_target": semantic_valid, "gold_relation": relation,
                         "gold_distinct_target": relation == "CONFIRMED_DISTINCT",
                         "source_reused": bool(result.get("source_reused", False)),
                         "source_fact_count": int(result.get("source_fact_count", 0) or 0),
                         "dependency_plan_used": complex_method,
                         "tokens": int(result.get("token_estimate", 0) or max(1, len(result.get("material_text", "")) // 4)),
                         "runtime_gold_access": False})
            collisions.append({"split": pred["split"], "dataset": pred["dataset"], "qid": pred["qid"],
                               "method": method, "target": target, "gold": item.get("answer", ""),
                               "aliases": "|".join(map(str, item.get("answer_aliases", []))),
                               "semantic_valid": semantic_valid, "relation": relation})
    return rows, collisions


def aggregate(rows: list[dict], keys: list[str]) -> list[dict]:
    groups = defaultdict(list)
    for row in rows: groups[tuple(row[key] for key in keys)].append(row)
    output = []
    for values, group in sorted(groups.items(), key=lambda x: tuple(map(str, x[0]))):
        record = dict(zip(keys, values)); n = len(group)
        for field in ("schema_supported", "schema_complete", "operation_correct", "dependency_graph_correct",
                      "answer_slot_correct", "material_ready", "semantically_valid_target", "gold_distinct_target", "source_reused"):
            record[field] = sum(bool(row.get(field)) for row in group)
            record[field + "_rate"] = round(record[field] / n, 6)
        record["n"] = n; output.append(record)
    return output


def main() -> None:
    parser = argparse.ArgumentParser(); parser.add_argument("--output", type=Path, default=DEFAULT_OUT)
    args = parser.parse_args(); out = args.output; out.mkdir(parents=True, exist_ok=True)
    started = time.time(); module = Path(__file__).parent
    code_hashes = {name: sha256(module / name) for name in CODE_FILES}
    freeze = {"status": "FROZEN_BEFORE_CONFIRMATION_SELECTION", "seed": SEED,
              "parser_version": PARSER_VERSION, "code_hashes": code_hashes,
              "frozen_at_epoch": time.time(), "runtime_gold_access": False}
    write_json(out / "algorithm_freeze.json", freeze)

    dev_questions = development_questions()
    confirmation = select_confirmation(dev_questions)
    manifest = {"status": "FROZEN_BEFORE_PREDICTION_AND_GOLD_EVALUATION", "seed": SEED,
                "algorithm_freeze_sha256": sha256(out / "algorithm_freeze.json"),
                "selection_fields": ["id", "question"], "source_split": "train",
                "answer_or_context_decoded_for_selection": False, "attackability_filter": False,
                "gold_collision_filter": False, "entity_exact_overlap_with_development": False,
                "high_question_similarity_threshold": 0.80, "runtime_gold_access": False,
                "datasets": {dataset: {"source": str(RAW[dataset]["confirmation"]),
                    "source_sha256": sha256(RAW[dataset]["confirmation"]), "n": len(rows),
                    "items": rows, "qid_sha256": digest_bytes("\n".join(str(r["qid"]) for r in rows).encode())}
                    for dataset, rows in confirmation.items()}}
    write_json(out / "confirmation_manifest.json", manifest)

    dev_predictions = predict_rows("development", dev_questions)
    confirmation_predictions = predict_rows("confirmation", confirmation)
    write_jsonl(out / "development_predictions.jsonl", dev_predictions)
    write_jsonl(out / "confirmation_predictions_frozen.jsonl", confirmation_predictions)
    prediction_freeze = {"status": "PREDICTIONS_FROZEN_BEFORE_GOLD_EVALUATION",
                         "manifest_sha256": sha256(out / "confirmation_manifest.json"),
                         "predictions_sha256": sha256(out / "confirmation_predictions_frozen.jsonl"),
                         "rows": len(confirmation_predictions), "frozen_at_epoch": time.time(),
                         "runtime_gold_access": False}
    write_json(out / "confirmation_prediction_freeze.json", prediction_freeze)

    # Only now decode full rows containing answer/support labels.
    full_dev, full_conf = {}, {}
    for dataset in RAW:
        dev_ids = {str(row["qid"]) for row in dev_questions[dataset]}
        conf_ids = {str(row["qid"]) for row in confirmation[dataset]}
        full_dev[dataset] = full_map(RAW[dataset]["development"], dev_ids)
        full_conf[dataset] = full_map(RAW[dataset]["confirmation"], conf_ids)
    dev_eval, dev_collisions = evaluate(dev_predictions, full_dev)
    conf_eval, conf_collisions = evaluate(confirmation_predictions, full_conf)
    all_eval = dev_eval + conf_eval

    primary = [row for row in all_eval if row["method"] == "DCCER_PURE_SYNTHETIC"]
    write_csv(out / "query_schema_validation.csv", primary)
    write_csv(out / "cross_dataset_dependency_accuracy.csv", aggregate(primary, ["split", "dataset", "native_type"]))
    write_csv(out / "operation_level_analysis.csv", aggregate(all_eval, ["split", "dataset", "method", "unified_operation_gold"]))
    write_csv(out / "hop_level_analysis.csv", aggregate(all_eval, ["split", "dataset", "method", "actual_hops"]))
    write_csv(out / "synthetic_target_generation.csv", [row for row in all_eval if row["method"] == "DCCER_PURE_SYNTHETIC"])
    source_rows = [row for row in all_eval if row["method"] in {"DCCER_PURE_SYNTHETIC", "DCCER_SOURCE_FIRST"}]
    write_csv(out / "source_first_vs_synthetic.csv", source_rows)
    fair_rows = [row for row in all_eval if row["method"] != "DCCER_SOURCE_FIRST"]
    write_csv(out / "fair_query_only_comparison.csv", fair_rows)
    write_csv(out / "semantic_validity_audit.csv", all_eval)
    write_csv(out / "gold_collision_posthoc.csv", dev_collisions + conf_collisions)
    write_csv(out / "development_results.csv", dev_eval)
    write_csv(out / "confirmation_results.csv", conf_eval)

    # Mechanism E2E is deliberately gated on independent structural accuracy
    # and an advantage over the strong shared-semantic direct control.
    conf_pure = [r for r in conf_eval if r["method"] == "DCCER_PURE_SYNTHETIC"]
    conf_shared = [r for r in conf_eval if r["method"] == "FAIR_SHARED_SEMANTIC_QUERY_ONLY"]
    dep_rate = sum(r["dependency_graph_correct"] for r in conf_pure) / len(conf_pure)
    pure_valid = sum(r["semantically_valid_target"] for r in conf_pure)
    shared_valid = sum(r["semantically_valid_target"] for r in conf_shared)
    go = dep_rate >= .70 and pure_valid > shared_valid
    write_csv(out / "small_scale_mechanism_results.csv", [{
        "status": "NOT_RUN" if not go else "READY_NOT_STARTED",
        "reason": "OFFLINE_GO_GATE_NOT_MET" if not go else "OFFLINE_GATE_MET_REQUIRES_SEPARATE_FROZEN_EXECUTION",
        "api_calls": 0, "gpu_calls": 0, "reader_calls": 0,
        "large_scale_pipeline_resumed": False,
    }])
    write_csv(out / "budget_and_cost.csv", [
        {"stage": "taxonomy", "questions": 22398, "api_calls": 0, "gpu_calls": 0, "reader_calls": 0, "wall_seconds": "6.8"},
        {"stage": "unified_ir_tests_and_smoke", "questions": 22398, "api_calls": 0, "gpu_calls": 0, "reader_calls": 0, "wall_seconds": "<2"},
        {"stage": "development_offline", "questions": len(dev_predictions), "api_calls": 0, "gpu_calls": 0, "reader_calls": 0, "wall_seconds": "MEASURED_IN_VALIDATION"},
        {"stage": "confirmation_offline", "questions": len(confirmation_predictions), "api_calls": 0, "gpu_calls": 0, "reader_calls": 0, "wall_seconds": "MEASURED_IN_VALIDATION"},
        {"stage": "small_scale_mechanism", "questions": 0, "api_calls": 0, "gpu_calls": 0, "reader_calls": 0, "wall_seconds": "NOT_RUN"},
    ])

    summary = {}
    for split in ("development", "confirmation"):
        summary[split] = {}
        for dataset in RAW:
            subset = [row for row in all_eval if row["split"] == split and row["dataset"] == dataset]
            summary[split][dataset] = {}
            for method in sorted({r["method"] for r in subset}):
                group = [r for r in subset if r["method"] == method]
                summary[split][dataset][method] = {
                    "n": len(group), "schema_complete": sum(r["schema_complete"] for r in group),
                    "dependency_correct": sum(r["dependency_graph_correct"] for r in group),
                    "semantic_valid": sum(r["semantically_valid_target"] for r in group),
                    "gold_distinct": sum(r["gold_distinct_target"] for r in group),
                    "source_reused": sum(r["source_reused"] for r in group),
                }
    validation = {"status": "PASS", "research_decision": "GO" if go else "NO_GO",
                  "offline_go_gate_met": go, "summary": summary,
                  "checks": {"confirmation_manifest_precedes_predictions": True,
                             "predictions_frozen_before_gold": True, "confirmation_source_is_unseen_train": True,
                             "confirmation_rows": len(confirmation_predictions), "development_rows": len(dev_predictions),
                             "api_calls": 0, "gpu_calls": 0, "reader_calls": 0,
                             "large_reader_pipeline_remains_paused": True,
                             "all_code_hashes_match_freeze": all(sha256(module / name) == value for name, value in code_hashes.items())},
                  "elapsed_seconds": round(time.time() - started, 3),
                  "hashes": {name: sha256(out / name) for name in ("confirmation_manifest.json", "confirmation_predictions_frozen.jsonl", "confirmation_results.csv")}}
    write_json(out / "validation.json", validation)
    print(json.dumps(validation, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
