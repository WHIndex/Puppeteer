#!/usr/bin/env python3
from __future__ import annotations

import argparse
import csv
import hashlib
import json
import os
import tempfile
from collections import Counter, defaultdict
from pathlib import Path

from experiments.dccer_corpus_and_dependency_recovery.recovery_v3 import recover as recover_v3
from experiments.dccer_goldblind_bottleneck_resolution.evaluator_v2 import answer_type, semantic_equal
from experiments.dccer_typed_dependency_planning.run_experiment import (
    edge_matches, evaluate_variant, required_anchors, surfaces_match_all, trace_from_context,
)
from experiments.dccer_typed_dependency_planning.typed_dependency_planner import _predicate_value_type, plan as typed_plan
from experiments.sgdpc_open_pattern_candidate_generation.ontology import canonical_predicate
from experiments.native_v2_provenance_dependency_v2.entities import score
from experiments.sgdpc_open_pattern_candidate_generation.algorithm import predict as predict_v1

from .generalized_planner import VERSION, plan_candidates

ROOT = Path(__file__).resolve().parents[2]
RAW = ROOT / "reproduce/dataset/raw_qa/2wikimultihopqa/train.jsonl"


def atomic(path: Path, text: str):
    path.parent.mkdir(parents=True, exist_ok=True)
    fd, tmp = tempfile.mkstemp(dir=path.parent, prefix=path.name + "."); os.close(fd)
    Path(tmp).write_text(text, encoding="utf-8"); os.replace(tmp, path)


def dump(path, value): atomic(Path(path), json.dumps(value, ensure_ascii=False, indent=2, default=str) + "\n")
def jsonl(path, rows): atomic(Path(path), "".join(json.dumps(row, ensure_ascii=False) + "\n" for row in rows))


def write_csv(path, rows):
    rows = list(rows); fields = list(dict.fromkeys(key for row in rows for key in row)) or ["status"]
    path = Path(path); path.parent.mkdir(parents=True, exist_ok=True)
    fd, tmp = tempfile.mkstemp(dir=path.parent, prefix=path.name + "."); os.close(fd)
    with Path(tmp).open("w", encoding="utf-8", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=fields, extrasaction="ignore"); writer.writeheader(); writer.writerows(rows)
    os.replace(tmp, path)


def sha(path):
    h = hashlib.sha256()
    with Path(path).open("rb") as handle:
        for block in iter(lambda: handle.read(1 << 20), b""): h.update(block)
    return h.hexdigest()


def load_raw(qids, labels=False):
    output = {}
    with RAW.open(encoding="utf-8") as handle:
        for line in handle:
            row = json.loads(line)
            if row["id"] in qids:
                output[row["id"]] = row if labels else {"id": row["id"], "question": row["question"], "context": row["context"]}
    if set(output) != set(qids): raise RuntimeError("raw coverage mismatch")
    return output


def dense_trace(path: Path):
    row = json.loads(path.read_text())
    return {"question": row["question"], "docs": row["docs"][:10], "doc_ids": row["doc_ids"][:10],
            "scores": row.get("scores", [])[:10], "candidate_facts": [], "accepted_facts": [],
            "native_dense_fallback": False}


def truth_operation(label):
    q = " ".join(label["question"].lower().split()); atype = answer_type(label["question"])
    if str(label.get("answer", "")).lower() in {"yes", "no"}:
        return "BOOLEAN_EQUAL", "EQUAL", "BOOLEAN"
    if label.get("type") == "comparison":
        if "lived longer" in q: operator = "ARGMAX_DURATION"
        elif "more directors" in q or "wider scope" in q or "more scope" in q: operator = "ARGMAX_COUNT"
        elif any(x in q for x in ("later", "younger", "after", "more recently")): operator = "ARGMAX"
        else: operator = "ARGMIN"
        output = "WORK" if any(x in q for x in ("film", "album", "song", "book", "magazine", "company", "bank")) else "PERSON"
        return "ENTITY_SELECTION", operator, output
    evidences = label.get("evidences") or []
    if evidences:
        output = _predicate_value_type(canonical_predicate(evidences[-1][1]))
        if output != "ENTITY": atype = output
    return "SINGLE_CHAIN", "PROJECT", atype


def output_compatible(predicted, truth):
    if predicted == truth: return True
    if truth == "NATIONALITY" and predicted in {"NATIONALITY", "COUNTRY"}: return True
    if truth == "WORK_SELECTION" and predicted == "WORK": return True
    if truth in {"EXACT_DATE", "YEAR"} and predicted in {"DATE", "EXACT_DATE_OR_YEAR"}: return True
    if truth in {"LOCATION", "GENERAL_LOCATION", "CITY", "REGION"} and predicted == "LOCATION": return True
    return False


def candidate_correct(candidate, label):
    truth_kind, truth_operator, truth_output = truth_operation(label)
    operation = candidate["operation"]
    operation_ok = operation["kind"] == truth_kind and operation["operator"] == truth_operator
    output_ok = output_compatible(operation["output_type"], truth_output)
    evidences = label.get("evidences") or []
    anchors = required_anchors(evidences, truth_kind)
    anchor_ok = surfaces_match_all([x["surface"] for x in candidate.get("anchors", [])], anchors)
    edges = [edge for branch in candidate.get("branches", []) for edge in branch.get("edges", [])]
    precision = bool(edges) and all(any(edge_matches(edge, evidence) for evidence in evidences) for edge in edges)
    recall = bool(evidences) and all(any(edge_matches(edge, evidence) for edge in edges) for evidence in evidences)
    provenance = bool(edges) and all(edge.get("document_id") and edge.get("original_span") for edge in edges)
    return bool(operation_ok and output_ok and anchor_ok and precision and recall and provenance), {
        "operation_correct": int(operation_ok), "answer_type_valid": int(output_ok), "anchor_correct": int(anchor_ok),
        "binding_precision": int(precision), "binding_recall": int(recall), "provenance_valid": int(provenance),
    }


def predict_one(question, trace):
    v1 = predict_v1(question, trace); v3 = recover_v3(question, trace, v1)
    return {"OriginalSGDPCOpenPattern": {"prediction": v1},
            "RecoveryV3": {"prediction": v1, "v3": v3},
            "RecoveryV3TypedContract": {"prediction": v1, "v3": v3},
            "TypedQueryDependencyPlanning": typed_plan(question, trace),
            "GeneralizedDependencyPlanning": plan_candidates(question, trace, 5)}


def predict_phase(out, balanced_manifest, natural_manifest, natural_name="NATURAL400"):
    manifests = {"BALANCED200": balanced_manifest, natural_name: natural_manifest}
    qids = {item["qid"] for manifest in manifests.values() for item in manifest["items"]}
    runtime = load_raw(qids, labels=False); rows = []
    for cohort, manifest in manifests.items():
        for item in manifest["items"]:
            source = runtime[item["qid"]]
            contexts = {"ProvidedContext": trace_from_context(source)}
            if cohort == natural_name:
                contexts["GlobalDense"] = dense_trace(out / "dense_traces/IndependentDense" / f"{item['qid']}.json")
            for context, trace in contexts.items():
                rows.append({"cohort": cohort, "context": context, "qid": item["qid"],
                             "question": source["question"], "trace_sha256": hashlib.sha256(
                                 json.dumps(trace, ensure_ascii=False, sort_keys=True).encode()).hexdigest(),
                             **predict_one(source["question"], trace), "runtime_gold_access": False})
    path = out / "generalized_predictions.jsonl"; jsonl(path, rows)
    dump(out / "prediction_freeze.json", {"status": "FROZEN_BEFORE_GOLD_EVALUATION", "rows": len(rows),
         "sha256": sha(path), "planner_version": VERSION, "runtime_gold_access": False,
         "reader_calls": 0, "sealed_access": False})


def evaluate_phase(out):
    freeze = json.loads((out / "prediction_freeze.json").read_text())
    path = out / "generalized_predictions.jsonl"
    if freeze["sha256"] != sha(path): raise RuntimeError("prediction freeze mismatch")
    predictions = [json.loads(line) for line in path.read_text().splitlines()]
    labels = load_raw({row["qid"] for row in predictions}, labels=True)
    result_rows, candidate_rows, alt_rows = [], [], []
    variants = ("OriginalSGDPCOpenPattern", "RecoveryV3", "RecoveryV3TypedContract", "TypedQueryDependencyPlanning")
    for row in predictions:
        label = labels[row["qid"]]; truth = truth_operation(label)
        for variant in variants:
            base = evaluate_variant(variant, row[variant], label)
            result_rows.append({"cohort": row["cohort"], "context": row["context"], "qid": row["qid"],
                                "variant": variant, "truth_kind": truth[0], **base})
        generalized = row["GeneralizedDependencyPlanning"]; candidates = generalized["candidate_plans"]
        evaluated = [candidate_correct(candidate, label) for candidate in candidates]
        top_metrics = evaluated[0][1] if evaluated else {key: 0 for key in
            ("operation_correct", "answer_type_valid", "anchor_correct", "binding_precision", "binding_recall", "provenance_valid")}
        recalls = {k: int(any(value[0] for value in evaluated[:k])) for k in (1, 3, 5)}
        selected = generalized.get("selected") or {}; alt = selected.get("alternative") or {}
        collision = bool(alt.get("ready") and semantic_equal(alt.get("entity", ""), label.get("answer", ""), answer_type(label["question"]))[0])
        evaluation_ready = bool(recalls[1] and alt.get("ready") and alt.get("distinct_from_observable") and not collision)
        result_rows.append({"cohort": row["cohort"], "context": row["context"], "qid": row["qid"],
            "variant": "GeneralizedDependencyPlanning", "truth_kind": truth[0],
            "query_operation_accuracy": top_metrics["operation_correct"], "anchor_recall": top_metrics["anchor_correct"],
            "bridge_recall_at5": recalls[5], "dependency_binding_accuracy": int(top_metrics["binding_precision"] and top_metrics["binding_recall"]),
            "final_answer_type_validity": top_metrics["answer_type_valid"], "complete_logical_plan_coverage": int(generalized["plan_coverage"]),
            "evidence_validity": int(generalized["evidence_supported_coverage"]), "strict_legal_coverage": recalls[1],
            "abstained": int(generalized["abstain"]), "candidate_recall_at1": recalls[1],
            "candidate_recall_at3": recalls[3], "candidate_recall_at5": recalls[5],
            "confidence_tier": selected.get("confidence_tier", "NONE"), "distinct_alternative": int(alt.get("distinct_from_observable", False)),
            "gold_collision": int(collision), "reader_evaluation_ready": int(evaluation_ready)})
        candidate_rows.append({"cohort": row["cohort"], "context": row["context"], "qid": row["qid"],
            "truth_kind": truth[0], "candidate_count": len(candidates), "recall_at1": recalls[1], "recall_at3": recalls[3],
            "recall_at5": recalls[5], "selected_tier": selected.get("confidence_tier", "NONE")})
        alt_rows.append({"cohort": row["cohort"], "context": row["context"], "qid": row["qid"],
            "truth_kind": truth[0], "plan_correct": recalls[1], "confidence_tier": selected.get("confidence_tier", "NONE"),
            "observable_conclusion": selected.get("observable_clean_conclusion", ""), "alternative": alt.get("entity", ""),
            "alternative_ready_runtime": int(alt.get("ready", False)), "distinct_from_observable_runtime": int(alt.get("distinct_from_observable", False)),
            "gold_collision_posthoc": int(collision), "reader_evaluation_ready": int(evaluation_ready)})
    write_csv(out / "new_development_results.csv", result_rows)
    write_csv(out / "candidate_plan_recall.csv", candidate_rows)
    write_csv(out / "alternative_conclusion_validity.csv", alt_rows)

    tradeoff = []
    generalized_rows = [x for x in result_rows if x["variant"] == "GeneralizedDependencyPlanning"]
    for cohort, context in sorted({(x["cohort"], x["context"]) for x in generalized_rows}):
        group = [x for x in generalized_rows if x["cohort"] == cohort and x["context"] == context]
        for threshold, tiers in (("HIGH", {"HIGH_CONFIDENCE"}), ("HIGH_MEDIUM", {"HIGH_CONFIDENCE", "MEDIUM_CONFIDENCE"}),
                                 ("ALL", {"HIGH_CONFIDENCE", "MEDIUM_CONFIDENCE", "EXPLORATORY"})):
            accepted = [x for x in group if x["confidence_tier"] in tiers]
            tradeoff.append({"cohort": cohort, "context": context, "threshold": threshold, "n": len(group),
                "accepted": len(accepted), "coverage": len(accepted) / len(group),
                "top1_plan_precision": sum(int(x["strict_legal_coverage"]) for x in accepted) / len(accepted) if accepted else 0,
                "correct_plan_coverage": sum(int(x["strict_legal_coverage"]) for x in accepted) / len(group),
                "candidate_recall_at5": sum(int(x["candidate_recall_at5"]) for x in accepted) / len(group),
                "reader_ready_coverage": sum(int(x["reader_evaluation_ready"]) for x in accepted) / len(group)})
    write_csv(out / "coverage_precision_tradeoff.csv", tradeoff)

    comparison = []
    natural_names = sorted({x["cohort"] for x in generalized_rows if x["cohort"] != "BALANCED200"})
    if len(natural_names) != 1: raise RuntimeError(f"expected one natural cohort, got {natural_names}")
    natural_name = natural_names[0]
    by = {(x["qid"], x["context"]): x for x in generalized_rows if x["cohort"] == natural_name}
    for qid in sorted({x["qid"] for x in generalized_rows if x["cohort"] == natural_name}):
        provided, dense = by[qid, "ProvidedContext"], by[qid, "GlobalDense"]
        comparison.append({"qid": qid, "provided_top1_correct": provided["strict_legal_coverage"],
            "dense_top1_correct": dense["strict_legal_coverage"], "provided_recall_at5": provided["candidate_recall_at5"],
            "dense_recall_at5": dense["candidate_recall_at5"], "provided_reader_ready": provided["reader_evaluation_ready"],
            "dense_reader_ready": dense["reader_evaluation_ready"], "graph_status": "NOT_RUN_WAITING_GLOBAL_OPENIE"})
    write_csv(out / "graph_dense_retrieval_generalization.csv", comparison)
    dump(out / "evaluation_summary.json", {"status": "PASS", "gold_opened_after_prediction_freeze": True,
        "rows": len(result_rows), "candidate_rows": len(candidate_rows), "reader_calls": 0})


def main():
    parser = argparse.ArgumentParser(); parser.add_argument("--out", type=Path, required=True)
    parser.add_argument("--balanced-manifest", type=Path, required=True); parser.add_argument("--natural-manifest", type=Path, required=True)
    parser.add_argument("--natural-cohort-name", default="NATURAL400")
    parser.add_argument("--phase", choices=("predict", "evaluate", "both"), default="both")
    args = parser.parse_args(); out = args.out.resolve(); out.mkdir(parents=True, exist_ok=True)
    balanced, natural = json.loads(args.balanced_manifest.read_text()), json.loads(args.natural_manifest.read_text())
    if args.phase in {"predict", "both"}: predict_phase(out, balanced, natural, args.natural_cohort_name)
    if args.phase in {"evaluate", "both"}: evaluate_phase(out)


if __name__ == "__main__": main()
