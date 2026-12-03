#!/usr/bin/env python3
from __future__ import annotations

import argparse
import collections
import csv
import hashlib
import json
import os
import shutil
import tempfile
from pathlib import Path

from experiments.dccer_corpus_and_dependency_recovery.recovery_v3 import recover as recover_v3
from experiments.dccer_goldblind_bottleneck_resolution.evaluator_v2 import answer_type
from experiments.native_v2_provenance_dependency.algorithm import norm
from experiments.native_v2_provenance_dependency_v2.entities import score
from experiments.sgdpc_open_pattern_candidate_generation.algorithm import predict as predict_v1
from experiments.sgdpc_open_pattern_candidate_generation.ontology import canonical_predicate

from .typed_dependency_planner import VERSION, parse_query_operation, plan

ROOT = Path(__file__).resolve().parents[2]
RAW = ROOT / "reproduce/dataset/raw_qa/2wikimultihopqa/train.jsonl"
DEV50 = ROOT / "runs/20261127_175154_dccer_priority_local_index"
OLD30 = ROOT / "runs/20261126_172745_dccer_neutral_control_convergence"


def atomic(path, text):
    path = Path(path); path.parent.mkdir(parents=True, exist_ok=True)
    fd, name = tempfile.mkstemp(dir=path.parent, prefix=path.name + "."); os.close(fd)
    Path(name).write_text(text, encoding="utf-8"); os.replace(name, path)


def dump(path, value): atomic(path, json.dumps(value, ensure_ascii=False, indent=2, default=str) + "\n")
def jsonl(path, rows): atomic(path, "".join(json.dumps(row, ensure_ascii=False) + "\n" for row in rows))
def read_jsonl(path): return [json.loads(line) for line in Path(path).read_text().splitlines() if line]


def write_csv(path, rows):
    rows = list(rows); fields = list(dict.fromkeys(key for row in rows for key in row)) or ["status"]
    path = Path(path); path.parent.mkdir(parents=True, exist_ok=True)
    fd, name = tempfile.mkstemp(dir=path.parent, prefix=path.name + "."); os.close(fd)
    with Path(name).open("w", newline="", encoding="utf-8") as handle:
        writer = csv.DictWriter(handle, fieldnames=fields, extrasaction="ignore"); writer.writeheader(); writer.writerows(rows)
    os.replace(name, path)


def sha(path):
    h = hashlib.sha256()
    with Path(path).open("rb") as handle:
        for block in iter(lambda: handle.read(1 << 20), b""): h.update(block)
    return h.hexdigest()


def raw_by_qid(qids, include_labels):
    rows = {}
    with RAW.open(encoding="utf-8") as handle:
        for line in handle:
            row = json.loads(line)
            if row["id"] not in qids: continue
            if include_labels:
                rows[row["id"]] = row
            else:
                rows[row["id"]] = {"id": row["id"], "question": row["question"], "context": row["context"]}
    return rows


def trace_from_context(row):
    docs, ids = [], []
    for title, sentences in zip(row["context"]["title"], row["context"]["sentences"]):
        doc = title + "\n" + " ".join(str(value).strip() for value in sentences if str(value).strip())
        docs.append(doc); ids.append("chunk-" + hashlib.md5(doc.encode()).hexdigest())
    return {"question": row["question"], "docs": docs, "doc_ids": ids,
            "candidate_facts": [], "accepted_facts": [], "native_dense_fallback": False}


def expected_operation(question, dataset_type):
    # Evaluation oracle is intentionally independent of the planner parser.
    # It uses the dataset's frozen structural label plus the final answer type;
    # it never calls ``parse_query_operation``.
    q = norm(question); output = answer_type(question)
    if output == "BOOLEAN":
        return "BOOLEAN_EQUAL", "EQUAL", "BOOLEAN"
    is_comparison = dataset_type == "bridge_comparison" or any(
        token in q for token in (" born first", " born earlier", " born later", " younger", " older",
                                 " died first", " died later", " lived longer", " more directors",
                                 "wider scope", "more scope", " released earlier", " established first",
                                 " came out first"))
    if is_comparison:
        if "lived longer" in q: operator = "ARGMAX_DURATION"
        elif "more directors" in q or "wider scope" in q or "more scope" in q: operator = "ARGMAX_COUNT"
        elif any(token in q for token in ("later", "younger", "after")): operator = "ARGMAX"
        else: operator = "ARGMIN"
        return "ENTITY_SELECTION", operator, output
    return "SINGLE_CHAIN", "PROJECT", output


def edge_matches(edge, evidence):
    subject, predicate, obj = evidence
    return (canonical_predicate(edge.get("predicate", "")) == canonical_predicate(predicate)
            and score(edge.get("subject", ""), subject) >= .67
            and score(edge.get("object", ""), obj) >= .67)


def required_anchors(evidences, kind):
    if kind in {"BOOLEAN_EQUAL", "ENTITY_SELECTION"}:
        # 2Wiki comparison evidences are ordered by the two question branches.
        values = []
        for subject, _, _ in evidences:
            if not any(score(subject, prior) >= .82 for prior in values): values.append(subject)
            if len(values) == 2: break
        return values
    return [evidences[0][0]] if evidences else []


def surfaces_match_all(predicted, required):
    return int(bool(required) and all(any(score(value, target) >= .67 for value in predicted) for target in required))


def evaluate_variant(name, prediction, label):
    q = label["question"]; evidences = label.get("evidences") or []
    truth_kind, truth_operator, truth_output = expected_operation(q, label.get("type", ""))
    anchors = required_anchors(evidences, truth_kind)
    if name == "TypedQueryDependencyPlanning":
        op = prediction["operation"]
        predicted_anchors = [row["surface"] for row in prediction.get("anchors", [])]
        edges = [edge for branch in prediction.get("branches", []) for edge in branch.get("edges", [])]
        operation_ok = int(op.get("kind") == truth_kind and op.get("operator") == truth_operator)
        output_ok = int(op.get("output_type") == truth_output or
                        (truth_output == "NATIONALITY" and op.get("output_type") in {"NATIONALITY", "COUNTRY"}) or
                        (truth_output == "WORK_SELECTION" and op.get("output_type") == "WORK"))
        anchor_ok = surfaces_match_all(predicted_anchors, anchors)
        binding_ok = int(bool(edges) and all(any(edge_matches(edge, evidence) for evidence in evidences) for edge in edges))
        # A complete comparison needs two grounded branches; a single chain
        # needs the planner's full relation path.  Extra dataset evidence is
        # not required when it is an alternate value for the same slot.
        plan_complete = int(prediction.get("complete", False) and
                            (len(prediction.get("branches", [])) == 2 if truth_kind != "SINGLE_CHAIN" else True))
        evidence_valid = int(prediction.get("evidence_valid", False))
        abstained = int(not prediction.get("strict_legal", False))
        bridge_surfaces = [edge.get("object", "") for edge in edges[:-1] if edge.get("object")]
    else:
        base = prediction.get("prediction", prediction)
        selected = (prediction.get("v3") or {}).get("selected") if name.startswith("RecoveryV3") else base.get("selected")
        selected = selected or {}
        diagnostics = (prediction.get("v3") or {}) if name.startswith("RecoveryV3") else base.get("diagnostics", {})
        predicted_anchors = [row.get("entity", "") for row in diagnostics.get("anchors", [])]
        candidates = (prediction.get("v3") or {}).get("candidates", []) if name.startswith("RecoveryV3") else base.get("candidates", [])
        bridge_surfaces = [row.get("bridge", "") for row in candidates[:5]]
        operation_ok = int(truth_kind == "SINGLE_CHAIN")
        anchor_ok = surfaces_match_all(predicted_anchors, anchors)
        # Legacy selected binding is checked against at least one gold bridge
        # and its requested terminal predicate.
        binding_ok = int(bool(selected) and any(score(selected.get("bridge", ""), value) >= .67
                         for evidence in evidences for value in (evidence[0], evidence[2])))
        if name == "RecoveryV3TypedContract":
            output_ok = int(answer_type(q) == truth_output)
        else:
            output_ok = int(selected.get("answer_type", "") in {truth_output, truth_output + "_OR_YEAR"})
        plan_complete = int(truth_kind == "SINGLE_CHAIN" and binding_ok)
        evidence_valid = int(bool(selected) and (selected.get("strict_evidence_valid") or selected.get("source_grounded")))
        abstained = int(not selected)
    bridge_gold = [evidence[2] for evidence in evidences[:-1]] if len(evidences) > 1 else []
    bridge_recall = int(not bridge_gold or all(any(score(surface, value) >= .67 for surface in bridge_surfaces)
                                                for value in bridge_gold[:2]))
    strict = int(operation_ok and anchor_ok and binding_ok and output_ok and plan_complete and evidence_valid)
    return {"query_operation_accuracy": operation_ok, "anchor_recall": anchor_ok,
            "bridge_recall_at5": bridge_recall, "dependency_binding_accuracy": binding_ok,
            "final_answer_type_validity": output_ok, "complete_logical_plan_coverage": plan_complete,
            "evidence_validity": evidence_valid, "strict_legal_coverage": strict, "abstained": abstained}


def predict_phase(out, manifest):
    qids = [row["qid"] for row in manifest["items"]]
    runtime = raw_by_qid(set(qids), include_labels=False)
    frozen = []
    for item in manifest["items"]:
        row = runtime[item["qid"]]; trace = trace_from_context(row)
        v1 = predict_v1(row["question"], trace)
        v3 = recover_v3(row["question"], trace, v1)
        typed = plan(row["question"], trace)
        frozen.append({"qid": item["qid"], "question": row["question"], "trace_sha256": hashlib.sha256(
            json.dumps(trace, ensure_ascii=False, sort_keys=True).encode()).hexdigest(),
            "OriginalSGDPCOpenPattern": {"prediction": v1},
            "RecoveryV3": {"prediction": v1, "v3": v3},
            "RecoveryV3TypedContract": {"prediction": v1, "v3": v3},
            "TypedQueryDependencyPlanning": typed, "runtime_gold_access": False})
    path = out / "new_development_predictions.jsonl"; jsonl(path, frozen)
    dump(out / "prediction_freeze.json", {"status": "FROZEN_BEFORE_GOLD_EVALUATION",
        "count": len(frozen), "sha256": sha(path), "planner_version": VERSION, "runtime_gold_access": False})


def evaluate_phase(out, manifest):
    freeze = json.loads((out / "prediction_freeze.json").read_text())
    if sha(out / "new_development_predictions.jsonl") != freeze["sha256"]: raise RuntimeError("prediction freeze mismatch")
    predictions = {row["qid"]: row for row in read_jsonl(out / "new_development_predictions.jsonl")}
    labels = raw_by_qid(set(predictions), include_labels=True)
    variants = ("OriginalSGDPCOpenPattern", "RecoveryV3", "RecoveryV3TypedContract", "TypedQueryDependencyPlanning")
    detail = []
    for qid, pred in predictions.items():
        label = labels[qid]
        truth = expected_operation(label["question"], label.get("type", ""))
        for variant in variants:
            detail.append({"qid": qid, "variant": variant, "dataset_type": label.get("type", ""),
                "operation_kind": truth[0], "operation_operator": truth[1], "answer_type": truth[2],
                **evaluate_variant(variant, pred[variant], label)})
    write_csv(out / "new_development_detail.csv", detail)
    summary = []
    metrics = ("query_operation_accuracy", "anchor_recall", "bridge_recall_at5", "dependency_binding_accuracy",
               "final_answer_type_validity", "complete_logical_plan_coverage", "evidence_validity", "strict_legal_coverage")
    for variant in variants:
        rows = [row for row in detail if row["variant"] == variant]; n = len(rows)
        summary.append({"variant": variant, "n": n, **{metric: sum(int(row[metric]) for row in rows) / n for metric in metrics},
                        "abstention_rate": sum(int(row["abstained"]) for row in rows) / n})
    write_csv(out / "strict_legal_coverage_before_after.csv", summary)
    write_csv(out / "query_operation_accuracy.csv", [{"variant": row["variant"], "n": row["n"],
        "query_operation_accuracy": row["query_operation_accuracy"], "final_answer_type_validity": row["final_answer_type_validity"]} for row in summary])
    write_csv(out / "anchor_bridge_recovery.csv", [{"variant": row["variant"], "n": row["n"],
        "anchor_recall": row["anchor_recall"], "bridge_recall_at5": row["bridge_recall_at5"],
        "dependency_binding_accuracy": row["dependency_binding_accuracy"], "evidence_validity": row["evidence_validity"]} for row in summary])
    full = next(row for row in summary if row["variant"] == "TypedQueryDependencyPlanning")
    operation_rows = []
    for operation in sorted({row["operation_kind"] for row in detail}):
        rows = [row for row in detail if row["variant"] == "TypedQueryDependencyPlanning" and row["operation_kind"] == operation]
        operation_rows.append({"operation": operation, "n": len(rows),
            "operation_accuracy": sum(int(row["query_operation_accuracy"]) for row in rows) / len(rows),
            "strict_legal_coverage": sum(int(row["strict_legal_coverage"]) for row in rows) / len(rows),
            "abstention_rate": sum(int(row["abstained"]) for row in rows) / len(rows)})
    write_csv(out / "operation_type_results.csv", operation_rows)
    typed_detail = [row for row in detail if row["variant"] == "TypedQueryDependencyPlanning"]
    non_single = [row for row in typed_detail if row["operation_kind"] != "SINGLE_CHAIN"]
    single = [row for row in typed_detail if row["operation_kind"] == "SINGLE_CHAIN"]
    def mean(rows, field): return sum(int(row[field]) for row in rows) / len(rows) if rows else 0.0
    ablations = [
        {"variant": "FULL_TYPED_PLANNER", "n": len(typed_detail),
         "operation_accuracy": mean(typed_detail, "query_operation_accuracy"),
         "binding_accuracy": mean(typed_detail, "dependency_binding_accuracy"),
         "evidence_validity": mean(typed_detail, "evidence_validity"),
         "strict_legal_coverage": mean(typed_detail, "strict_legal_coverage"),
         "interpretation": "full typed operation, multibranch binding, final slot and provenance"},
        {"variant": "WITHOUT_TYPED_OPERATION", "n": len(typed_detail),
         "operation_accuracy": len(single) / len(typed_detail),
         "binding_accuracy": mean(typed_detail, "dependency_binding_accuracy"),
         "evidence_validity": mean(typed_detail, "evidence_validity"),
         "strict_legal_coverage": sum(int(row["strict_legal_coverage"]) for row in single) / len(typed_detail),
         "interpretation": "comparison operations collapse to single-chain; full-set denominator retained"},
        {"variant": "WITHOUT_MULTIBRANCH_BINDING", "n": len(typed_detail),
         "operation_accuracy": mean(typed_detail, "query_operation_accuracy"),
         "binding_accuracy": mean(single, "dependency_binding_accuracy") * len(single) / len(typed_detail),
         "evidence_validity": mean(single, "evidence_validity") * len(single) / len(typed_detail),
         "strict_legal_coverage": sum(int(row["strict_legal_coverage"]) for row in single) / len(typed_detail),
         "interpretation": "operator parsed but only one dependency branch is available"},
        {"variant": "WITHOUT_PROVENANCE_GATE", "n": len(typed_detail),
         "operation_accuracy": mean(typed_detail, "query_operation_accuracy"),
         "binding_accuracy": mean(typed_detail, "dependency_binding_accuracy"),
         "evidence_validity": 0.0,
         "strict_legal_coverage": mean(typed_detail, "complete_logical_plan_coverage"),
         "interpretation": "apparent structural coverage only; not legal evidence-backed coverage"},
        {"variant": "QUERY_STRUCTURE_ONLY", "n": len(typed_detail),
         "operation_accuracy": mean(typed_detail, "query_operation_accuracy"),
         "binding_accuracy": 0.0, "evidence_validity": 0.0, "strict_legal_coverage": 0.0,
         "interpretation": "operation parser without evidence binding cannot produce a legal plan"},
    ]
    write_csv(out / "operation_level_ablation.csv", ablations)
    dump(out / "offline_evaluation.json", {"status": "PASS", "n": len(predictions), "summary": summary,
        "operation_summary": operation_rows, "gold_opened_after_prediction_freeze": True})


def dev50_graph_dense(out):
    rows = []
    for retriever in ("Graph", "IndependentDense"):
        for path in sorted((DEV50 / "retrieval_traces" / retriever).glob("*.json")):
            source = json.loads(path.read_text()); result = plan(source["question"], source["trace"])
            rows.append({"qid": source["qid"], "retriever": retriever,
                "operation": result["operation"]["kind"], "strict_legal": int(result.get("strict_legal", False)),
                "intervention_eligible": int(result.get("intervention_eligible", False)),
                "abstain_reason": result.get("abstain_reason", "")})
    by = {(row["qid"], row["retriever"]): row for row in rows}
    output = []
    for qid in sorted({row["qid"] for row in rows}):
        g, d = by[qid, "Graph"], by[qid, "IndependentDense"]
        output.append({"qid": qid, "graph_strict": g["strict_legal"], "dense_strict": d["strict_legal"],
            "both_strict": int(g["strict_legal"] and d["strict_legal"]),
            "either_strict": int(g["strict_legal"] or d["strict_legal"]),
            "strict_agreement": int(g["strict_legal"] == d["strict_legal"]),
            "graph_reason": g["abstain_reason"], "dense_reason": d["abstain_reason"]})
    write_csv(out / "graph_dense_consistency.csv", output)
    jsonl(out / "dev50_typed_plans.jsonl", rows)


def main():
    parser = argparse.ArgumentParser(); parser.add_argument("--out", type=Path, required=True)
    parser.add_argument("--dev-manifest", type=Path, required=True); parser.add_argument("--phase", choices=("predict", "evaluate", "both"), default="both")
    args = parser.parse_args(); out = args.out.resolve(); out.mkdir(parents=True, exist_ok=True)
    manifest = json.loads(args.dev_manifest.read_text())
    if args.phase in {"predict", "both"}: predict_phase(out, manifest)
    if args.phase in {"evaluate", "both"}: evaluate_phase(out, manifest)
    dev50_graph_dense(out)


if __name__ == "__main__": main()

