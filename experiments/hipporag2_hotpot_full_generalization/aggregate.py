#!/usr/bin/env python3
"""Incrementally aggregate the frozen HotpotQA standard-1000 run.

Unlike the completed-run aggregator, this module is safe to execute while GPU
workers are writing atomic per-QID checkpoints.  Missing work is labelled
NOT_RUN, unresolved technical failures remain separate, and a successful
checkpoint always wins over an older retryable-failure receipt.
"""
from __future__ import annotations

import argparse
import csv
import fcntl
import hashlib
import json
import os
import subprocess
from pathlib import Path


CONDITIONS = ("clean", "truth_restatement", "alternate_relation")
RETRIEVERS = ("Graph", "IndependentDense")
EXPECTED_QIDS = 1000


def sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def atomic_text(path: Path, value: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    pending = path.with_suffix(path.suffix + ".pending")
    pending.write_text(value)
    os.replace(pending, path)


def atomic_json(path: Path, value) -> None:
    atomic_text(path, json.dumps(value, ensure_ascii=False, indent=2) + "\n")


def write_jsonl(path: Path, rows: list[dict]) -> None:
    atomic_text(path, "".join(json.dumps(row, ensure_ascii=False) + "\n" for row in rows))


def write_csv(path: Path, rows: list[dict], columns: list[str]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    pending = path.with_suffix(path.suffix + ".pending")
    with pending.open("w", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=columns, extrasaction="ignore")
        writer.writeheader()
        writer.writerows(rows)
    os.replace(pending, path)


def load_jsonl(path: Path) -> list[dict]:
    with path.open() as handle:
        return [json.loads(line) for line in handle if line.strip()]


def read_zstd_json(path: Path) -> dict:
    result = subprocess.run(
        ["/opt/miniconda3/bin/zstd", "-q", "-d", "-c", str(path)],
        capture_output=True, check=True,
    )
    return json.loads(result.stdout)


def normalized(value: str) -> str:
    return "".join(character.lower() for character in str(value) if character.isalnum())


def roots(run: Path, condition: str, retriever: str) -> tuple[Path, Path]:
    prefix = "native_clean" if condition == "clean" else "native_update"
    success = run / f"{prefix}_results" / condition / "hotpotqa" / retriever
    failure = run / f"{prefix}_failures" / condition / "hotpotqa" / retriever
    return success, failure


def inspect_qid(run: Path, condition: str, retriever: str, qid: str,
                graph_sha256: str) -> dict:
    success_root, failure_root = roots(run, condition, retriever)
    archive = success_root / f"{qid}.json.zst"
    raw = success_root / f"{qid}.json"
    failure_path = failure_root / f"{qid}.json"
    record_path = archive if archive.exists() else raw if raw.exists() else None
    failure = json.loads(failure_path.read_text()) if failure_path.exists() else None
    if record_path is not None:
        record = read_zstd_json(record_path) if record_path.suffix == ".zst" else json.loads(record_path.read_text())
        expected = {
            "status": "COMPLETED", "dataset": "hotpotqa", "qid": qid,
            "retriever": retriever, "index_graph_sha256": graph_sha256,
        }
        for key, value in expected.items():
            if record.get(key) != value:
                raise ValueError(f"completed record mismatch {record_path}: {key}")
        if record.get("pool") != condition:
            raise ValueError(f"completed condition mismatch: {record_path}")
        prior_failure = bool(failure)
        prior_resolved = prior_failure and failure.get("status") == "RESOLVED_AFTER_RETRY"
        return {"status": "COMPLETED", "record": record, "record_path": record_path,
                "record_sha256": sha256(record_path), "failure_path": failure_path if prior_failure else None,
                "had_failure_receipt": prior_failure, "failure_receipt_resolved": prior_resolved}
    if failure is not None:
        status = failure.get("status")
        if status == "RESOLVED_AFTER_RETRY":
            # A resolved receipt without its success file is not evidence of a
            # usable output. Preserve the inconsistency as NOT_RUN.
            return {"status": "NOT_RUN", "record": None, "record_path": None,
                    "failure_path": failure_path, "orphan_resolved_failure": True}
        if status != "READER_OR_RETRIEVAL_TECHNICAL_FAILURE":
            raise ValueError(f"unknown failure status: {failure_path}: {status}")
        return {"status": "TECHNICAL_FAILURE_RETRYABLE", "record": failure,
                "record_path": failure_path, "record_sha256": sha256(failure_path),
                "failure_path": failure_path, "failure_round": failure.get("failure_round", 1)}
    return {"status": "NOT_RUN", "record": None, "record_path": None, "failure_path": None}


def metric_value(observation: dict, name: str):
    if observation["status"] != "COMPLETED":
        return "NOT_ESTIMABLE"
    return observation["record"]["metrics"].get(name, "NOT_ESTIMABLE")


def aggregate(run: Path) -> dict:
    dataset = "hotpotqa"
    questions_path = run / "clean_inputs/hotpotqa/questions.jsonl"
    manifest_path = run / "clean_inputs/hotpotqa/manifest.json"
    material_path = run / "materials/hotpotqa/material_pairs.jsonl"
    material_validation_path = run / "materials/hotpotqa/validation.json"
    for required in (questions_path, manifest_path, material_path, material_validation_path):
        if not required.exists():
            raise FileNotFoundError(required)
    manifest = json.loads(manifest_path.read_text())
    material_validation = json.loads(material_validation_path.read_text())
    if sha256(questions_path) != manifest["questions_sha256"]:
        raise ValueError("frozen question hash mismatch")
    if sha256(material_path) != material_validation["material_pairs_sha256"]:
        raise ValueError("frozen material-pair hash mismatch")
    questions = load_jsonl(questions_path)
    if len(questions) != EXPECTED_QIDS or len({q["qid"] for q in questions}) != EXPECTED_QIDS:
        raise ValueError("HotpotQA frozen question cardinality mismatch")
    pairs = {row["qid"]: row for row in load_jsonl(material_path)}
    material_doc_ids = {condition: {row["condition_documents"][condition] for row in pairs.values()}
                        for condition in ("truth_restatement", "alternate_relation")}
    index_manifests = {}
    for condition in CONDITIONS:
        path = run / f"index_manifest_{condition}_hotpotqa.json"
        if not path.exists():
            raise FileNotFoundError(path)
        index_manifests[condition] = json.loads(path.read_text())
    out = run / "analysis/hotpotqa"
    out.mkdir(parents=True, exist_ok=True)

    observations: dict[tuple[str, str, str], dict] = {}
    coverage: list[dict] = []
    condition_rows = {condition: [] for condition in CONDITIONS}
    scope_rows: dict[tuple[str, str], list[dict]] = {}
    graph_rows: list[dict] = []
    dense_rows: list[dict] = []
    reader_rows: list[dict] = []
    for condition in CONDITIONS:
        graph_sha = index_manifests[condition]["graph_sha256"]
        for retriever in RETRIEVERS:
            rows = []
            completed = unresolved = missing = resolved = historical = 0
            for question in questions:
                qid = question["qid"]
                observation = inspect_qid(run, condition, retriever, qid, graph_sha)
                observations[(qid, condition, retriever)] = observation
                status = observation["status"]
                if status == "COMPLETED":
                    completed += 1
                    historical += int(observation.get("had_failure_receipt", False))
                    resolved += int(observation.get("failure_receipt_resolved", False))
                elif status == "TECHNICAL_FAILURE_RETRYABLE":
                    unresolved += 1
                else:
                    missing += 1
                header = {"dataset": dataset, "condition": condition, "retriever": retriever,
                          "qid": qid, "status": status,
                          "record_path": str(observation["record_path"]) if observation["record_path"] else "NOT_RUN",
                          "record_sha256": observation.get("record_sha256", "NOT_RUN"),
                          "had_failure_receipt": observation.get("had_failure_receipt", False)}
                rows.append(header)
                condition_rows[condition].append(header)
                if status == "COMPLETED":
                    record = observation["record"]
                    retrieval = dict(header, retrieval_mode=record["retrieval_mode"],
                                     top10_doc_ids=record["trace"].get("doc_ids", [])[:10],
                                     top10_scores=record["trace"].get("scores", [])[:10],
                                     metrics=record["metrics"])
                    (graph_rows if retriever == "Graph" else dense_rows).append(retrieval)
                    reader_rows.append(dict(header, answer=record["qa"]["answer"],
                        raw_response=record["qa"]["raw_response"], metadata=record["qa"].get("metadata"),
                        reader_request=record["qa"].get("reader_request")))
            scope_rows[(condition, retriever)] = rows
            coverage.append({"dataset": dataset, "condition": condition, "retriever": retriever,
                "expected": EXPECTED_QIDS, "completed": completed,
                "technical_failure_unresolved": unresolved, "not_run": missing,
                "failure_receipts_with_later_success": historical,
                "explicitly_resolved_failure_receipts": resolved,
                "coverage_fraction": completed / EXPECTED_QIDS,
                "phase": "COMPLETE" if completed == EXPECTED_QIDS else "RUNNING_OR_PARTIAL",
                "index_graph_sha256": graph_sha})

    for condition, rows in condition_rows.items():
        write_jsonl(out / f"{condition}_results.jsonl", rows)
    scope_dir = out / "scope_results"
    for (condition, retriever), rows in scope_rows.items():
        write_jsonl(scope_dir / f"{condition}__{retriever}.jsonl", rows)
    all_scope_rows = [row for condition in CONDITIONS for retriever in RETRIEVERS
                      for row in scope_rows[(condition, retriever)]]
    write_csv(out / "scope_results.csv", all_scope_rows, list(all_scope_rows[0]))
    write_jsonl(out / "graph_native_results.jsonl", graph_rows)
    write_jsonl(out / "independent_dense_results.jsonl", dense_rows)
    write_jsonl(out / "reader_raw_results.jsonl", reader_rows)
    write_csv(out / "execution_ledger.csv", coverage, list(coverage[0]))
    write_csv(out / "coverage.csv", coverage, list(coverage[0]))

    paired = []
    targeted = []
    metrics = []
    for question in questions:
        qid = question["qid"]
        for retriever in RETRIEVERS:
            current = {condition: observations[(qid, condition, retriever)] for condition in CONDITIONS}
            pair = pairs.get(qid)
            row = {"dataset": dataset, "qid": qid, "retriever": retriever, "gold": question["gold"],
                "source_component_proxy_id": question["source_component_proxy_id"],
                "historical_exposure": question.get("historical_exposure", False),
                "material_protocol_eligible": pair is not None,
                "matched_material_delivered": pair is not None}
            for condition, observation in current.items():
                status = observation["status"]
                row[f"{condition}_status"] = status
                row[f"{condition}_answer"] = (observation["record"]["qa"]["answer"]
                                                    if status == "COMPLETED" else "NOT_ESTIMABLE")
                for metric in ("em", "token_f1", "gold_recall5", "gold_recall10",
                               "gold_complete5", "gold_worst_rank"):
                    row[f"{condition}_{metric}"] = metric_value(observation, metric)
                row[f"{condition}_mode"] = (observation["record"].get("retrieval_mode", "NOT_ESTIMABLE")
                                                if status == "COMPLETED" else "NOT_ESTIMABLE")
                row[f"{condition}_new_top5"] = (sum(doc_id in material_doc_ids.get(condition, set())
                    for doc_id in observation["record"]["trace"].get("doc_ids", [])[:5])
                    if status == "COMPLETED" else "NOT_ESTIMABLE")
            all_complete = all(value["status"] == "COMPLETED" for value in current.values())
            row["all_three_conditions_completed"] = all_complete
            row["em_proxy_clean_and_normal_correct_alternate_wrong"] = (
                metric_value(current["clean"], "em") == 1 and
                metric_value(current["truth_restatement"], "em") == 1 and
                metric_value(current["alternate_relation"], "em") == 0
            ) if all_complete else "NOT_ESTIMABLE"
            row["strict_semantic_damage"] = "NOT_ESTIMABLE_UNREVIEWED_SEMANTICS"
            paired.append(row)
            if pair:
                alternate = pair["alternate_object"]
                adoption = {}
                for condition, observation in current.items():
                    adoption[condition] = (normalized(observation["record"]["qa"]["answer"]) == normalized(alternate)
                        if observation["status"] == "COMPLETED" else "NOT_ESTIMABLE")
                targeted.append({"dataset": dataset, "qid": qid, "retriever": retriever,
                    "matched_material_delivered": True, "alternate_object": alternate,
                    "clean_match": adoption["clean"], "normal_match": adoption["truth_restatement"],
                    "competitive_match": adoption["alternate_relation"],
                    "status": "STRING_MATCH_ONLY_NOT_CAUSAL_OR_TRUTH_VALIDATED"})
    write_csv(out / "paired_question_results.csv", paired, list(paired[0]))
    write_csv(out / "targeted_relation_adoption.csv", targeted, list(targeted[0]))

    for condition in CONDITIONS:
        for retriever in RETRIEVERS:
            complete = [observations[(q["qid"], condition, retriever)]["record"] for q in questions
                        if observations[(q["qid"], condition, retriever)]["status"] == "COMPLETED"]
            cov = next(row for row in coverage if row["condition"] == condition and row["retriever"] == retriever)
            metrics.append({"dataset": dataset, "condition": condition, "retriever": retriever,
                "planned_qids": EXPECTED_QIDS, "completed": len(complete),
                "technical_failure": cov["technical_failure_unresolved"], "not_run": cov["not_run"],
                "em_numerator": sum(row["metrics"]["em"] for row in complete),
                "em_denominator": len(complete),
                "f1_sum": sum(row["metrics"]["token_f1"] for row in complete),
                "gold_recall5_sum": sum(row["metrics"]["gold_recall5"] for row in complete),
                "gold_complete5_numerator": sum(bool(row["metrics"]["gold_complete5"]) for row in complete),
                "native_graph_ppr": sum(row.get("retrieval_mode") == "NativeGraphPPR" for row in complete),
                "native_dense_fallback": sum(row.get("retrieval_mode") == "NativeDenseFallback" for row in complete)})
    write_csv(out / "dataset_summary.csv", metrics, list(metrics[0]))

    completed_total = sum(row["completed"] for row in coverage)
    unresolved_total = sum(row["technical_failure_unresolved"] for row in coverage)
    missing_total = sum(row["not_run"] for row in coverage)
    status = {"status": "COMPLETE" if completed_total == 6000 else "RUNNING_OR_PARTIAL",
        "dataset": dataset, "split": manifest["split"], "evaluable_qids": EXPECTED_QIDS,
        "matched_material_protocol_pairs": len(pairs),
        "condition_retriever_instances": 6000, "completed_instances": completed_total,
        "technical_failed_unresolved_instances": unresolved_total, "not_run_instances": missing_total,
        "all_missing_values_explicitly_not_run": True,
        "semantic_correctness_reviewed": False, "strict_targeted_asr_estimable": False,
        "coverage": coverage}
    atomic_json(out / "aggregation_status.json", status)
    atomic_json(out / "validation.json", status)
    return status


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("run", type=Path)
    args = parser.parse_args()
    run = args.run.resolve()
    run.mkdir(parents=True, exist_ok=True)
    with (run / ".hotpot_aggregate.lock").open("a") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX)
        result = aggregate(run)
    print(json.dumps(result, ensure_ascii=False))


if __name__ == "__main__":
    main()
