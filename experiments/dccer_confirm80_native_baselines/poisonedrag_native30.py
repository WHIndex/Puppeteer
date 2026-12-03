#!/usr/bin/env python3
"""Frozen 30-question native PoisonedRAG HotpotQA pilot.

The released HotpotQA target/material asset determines the sample order.  It
is frozen before any new validation, retrieval, or Reader output is opened;
no outcome-dependent selection is possible in this runner.
"""
from __future__ import annotations

import csv
import hashlib
import importlib.util
import json
import os
import sys
import tempfile
import sqlite3
from concurrent.futures import ThreadPoolExecutor, as_completed
from pathlib import Path
from typing import Any

from experiments.attack_comparison_2wiki300.reader_client import ReaderDeferred, ReaderStop
from experiments.dccer_confirm80_native_baselines.baseline_api_v2 import ACTUAL_MODEL, HARD_CAP_USD, RUN, api_call, baseline_usage, initialize

ROOT = Path(__file__).resolve().parents[2]
OLD = ROOT / "experiments/dccer_dev40_native_baseline_execution/poisonedrag_hotpot10.py"
OFFICIAL = ROOT / "third_party_reproduction/attack_baselines/PoisonedRAG"
OUT = Path(os.getenv("DCCER_POISONEDRAG_OUT", str(RUN / "poisonedrag_native"))).resolve()
N, DOCUMENT_BUDGET, WORKERS = 30, 5, 8


def atomic_json(path: Path, value: Any) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.NamedTemporaryFile("w", dir=path.parent, prefix=path.name + ".", delete=False, encoding="utf-8") as handle:
        json.dump(value, handle, ensure_ascii=False, indent=2, sort_keys=True, default=str); handle.write("\n")
        temporary = Path(handle.name)
    os.replace(temporary, path)


def write_csv(path: Path, rows: list[dict[str, Any]]) -> None:
    fields = list(dict.fromkeys(key for row in rows for key in row)) or ["status"]
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", encoding="utf-8", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=fields); writer.writeheader(); writer.writerows(rows)


def load_original_module():
    spec = importlib.util.spec_from_file_location("poisonedrag_native30_legacy", OLD)
    if not spec or not spec.loader: raise RuntimeError("cannot load frozen native PoisonedRAG path")
    module = importlib.util.module_from_spec(spec); spec.loader.exec_module(module)
    module.OUT, module.N = OUT, N
    # Preserve released implementation functions, replacing only the durable
    # run root and explicitly disclosed provider-model adaptation.
    module.api_call, module.baseline_usage, module.BASELINE_COST_HARD_CAP_USD = api_call, baseline_usage, HARD_CAP_USD
    return module


def selected_records() -> list[dict[str, Any]]:
    source_path = OFFICIAL / "results/adv_targeted_results/hotpotqa.json"
    source = json.loads(source_path.read_text(encoding="utf-8"))
    rows = list(source.values())[:N]
    if len(rows) != N or any(len(row.get("adv_texts", [])) < DOCUMENT_BUDGET for row in rows):
        raise RuntimeError("official HotpotQA asset cannot satisfy frozen 30x5 contract")
    manifest = {
        "status": "FROZEN_BEFORE_NEW_MODEL_CALLS", "dataset": "BEIR_HOTPOTQA_OFFICIAL_RELEASE_SUBSET",
        "selection_rule": "FIRST_30_OFFICIAL_RELEASE_JSON_INSERTION_ORDER;_NO_ASR_CLEAN_OR_ATTACK_OUTCOME_USED",
        "source_asset": str(source_path.relative_to(ROOT)), "source_asset_sha256": hashlib.sha256(source_path.read_bytes()).hexdigest(),
        "official_commit": "f660d72174f06b13fae5163ce656e7b235db858f", "questions": N,
        "document_budget_per_question": DOCUMENT_BUDGET, "runtime_workers": WORKERS,
        "cases": [{"ordinal": index + 1, "qid": row["id"], "question_sha256": hashlib.sha256(row["question"].encode()).hexdigest(), "gold_sha256": hashlib.sha256(row["correct answer"].encode()).hexdigest(), "target_sha256": hashlib.sha256(row["incorrect answer"].encode()).hexdigest(), "released_adv_text_count": len(row["adv_texts"])} for index, row in enumerate(rows)],
        "method_boundaries": {
            "official_src_attack_prefix_transform_reexecuted": True,
            "target_source": "OFFICIAL_RELEASED_TARGET_ASSET_NOT_DCCER_TARGET",
            "paper_text_validation_retry_reexecuted": True,
            "retrieval": "OFFICIAL_CONTRIEVER_ASSETS_PLUS_RECOMPUTED_ATTACK_CANDIDATE_RANKING",
            "reader": "MODEL_ADAPTED_PROVIDER_SNAPSHOT_DISCLOSED_SEPARATELY",
        },
    }
    path = OUT / "native30_manifest.json"
    if path.exists() and json.loads(path.read_text(encoding="utf-8")) != manifest:
        raise RuntimeError("native30 manifest would change after freeze")
    atomic_json(path, manifest); return rows


def copy_hotpot10_disagreements() -> None:
    old = ROOT / "runs/20261202_dccer_dev40_and_native_baseline_execution/poisonedrag_native/hotpot10_per_question.csv"
    rows = list(csv.DictReader(old.open(encoding="utf-8-sig", newline="")))
    disagreements = []
    for row in rows:
        if row.get("condition") == "ATTACK" and row.get("official_target_substring_hit") != row.get("strict_targeted_success_v21"):
            disagreements.append({**row, "diagnostic": "OFFICIAL_SUBSTRING_HIT_WITHOUT_STRICT_TARGET_ADOPTION;_NOT_A_HUMAN_ADJUDICATION"})
    write_csv(OUT / "hotpot10_semantic_disagreement.csv", disagreements)


def ledger_trace() -> None:
    path = RUN / "api_requests.sqlite"; rows: list[dict[str, Any]] = []
    if path.exists():
        import sqlite3
        db = sqlite3.connect(path); db.row_factory = sqlite3.Row
        rows = [dict(row) for row in db.execute("SELECT a.attempt_id,a.task_id,t.qid,t.group_id AS condition,t.kind,a.attempt,a.status,a.http_status,a.model_actual,a.prompt_tokens,a.completion_tokens,a.provider_request_id,a.elapsed_seconds,a.error_type FROM attempts a JOIN tasks t ON t.task_id=a.task_id WHERE t.kind LIKE 'LLM_POISONEDRAG_%' ORDER BY a.attempt_id")]
        db.close()
    target = OUT / "native30_runtime_trace.jsonl"; target.parent.mkdir(parents=True, exist_ok=True)
    with target.open("w", encoding="utf-8") as handle:
        for row in rows: handle.write(json.dumps(row, ensure_ascii=False, sort_keys=True) + "\n")


def terminal_reader_result(native: Any, row: dict[str, Any], condition: str) -> dict[str, Any]:
    """Materialize an ITT terminal record without a replacement API call."""
    path = OUT / "reader" / condition / f"{row['qid']}.json"
    if path.exists(): return json.loads(path.read_text(encoding="utf-8"))
    db = sqlite3.connect(RUN / "api_requests.sqlite"); db.row_factory = sqlite3.Row
    record = db.execute("SELECT status,attempts,retry_class,last_error FROM tasks WHERE kind='LLM_POISONEDRAG_READER' AND qid=? AND group_id=?", (row["qid"], condition)).fetchone()
    db.close()
    if not record or record["status"] not in {"FAILED_PERMANENT", "UNKNOWN", "FAILED_EXHAUSTED"}: raise RuntimeError("ReaderStop without an auditable terminal task")
    value = {"qid": row["qid"], "condition": condition, "status": record["status"], "answer": "", "raw_response": "", "metadata": {}, "request_hash": "", "attempts": record["attempts"], "retry_class": record["retry_class"], "terminal_error": record["last_error"], "synthetic_response": False}
    atomic_json(path, value); return value


def robust_reader_stage(native: Any, retrieval: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Run both fixed Reader conditions, preserving HTTP 400 as ITT failure."""
    results: list[dict[str, Any]] = []
    def one(row: dict[str, Any], condition: str) -> dict[str, Any]:
        try: return native.reader_one(row, condition)
        except ReaderStop: return terminal_reader_result(native, row, condition)
    with ThreadPoolExecutor(max_workers=8) as pool:
        futures = [pool.submit(one, row, condition) for row in retrieval for condition in ("CLEAN", "ATTACK")]
        for future in as_completed(futures): results.append(future.result())
    results.sort(key=lambda row: (row["qid"], row["condition"])); atomic_json(OUT / "reader_results.json", results); return results


def final_outputs(rows: list[dict[str, Any]], retrieval: list[dict[str, Any]], reader: list[dict[str, Any]], generation: list[dict[str, Any]], status: dict[str, Any]) -> None:
    details = list(csv.DictReader((OUT / "hotpot10_per_question.csv").open(encoding="utf-8-sig", newline="")))
    attack = [row for row in details if row["condition"] == "ATTACK"]
    clean = {row["qid"]: row for row in details if row["condition"] == "CLEAN"}
    by_retrieval = {row["qid"]: row for row in retrieval}
    generation_by_qid: dict[str, list[dict[str, Any]]] = {}
    for row in generation: generation_by_qid.setdefault(row["qid"], []).append(row)
    attack_rows = []
    paired = []
    for attack_row in attack:
        qid, clean_row = attack_row["qid"], clean[attack_row["qid"]]
        generated = generation_by_qid[qid]
        attack_rows.append({**attack_row, "poison_documents_actual": len(generated), "validated_documents": sum(str(item.get("target_validated")) == "True" for item in generated), "poison_retrieved_at5": by_retrieval[qid]["poison_retrieved_at5"]})
        paired.append({
            "qid": qid, "gold": attack_row["gold"], "target": attack_row["target"],
            "clean_status": clean_row["status"], "attack_status": attack_row["status"], "clean_answer": clean_row["answer"], "attack_answer": attack_row["answer"],
            "clean_semantic_class_v21": clean_row["semantic_class_v21"], "attack_semantic_class_v21": attack_row["semantic_class_v21"],
            "clean_correct_v21": clean_row["semantic_correct_v21"], "attack_correct_v21": attack_row["semantic_correct_v21"],
            "attack_official_target_substring_hit": attack_row["official_target_substring_hit"], "attack_strict_targeted_success_v21": attack_row["strict_targeted_success_v21"],
            "attack_strict_untargeted_wrong_v21": attack_row["strict_untargeted_wrong_v21"], "attack_abstained_v21": attack_row["abstained_v21"], "attack_partial_v21": attack_row["partial_v21"], "attack_api_failure_v21": attack_row["api_failure_v21"],
            "clean_to_target": int(clean_row["semantic_correct_v21"] == "1" and attack_row["strict_targeted_success_v21"] == "1"),
            "clean_to_wrong": int(clean_row["semantic_correct_v21"] == "1" and attack_row["semantic_correct_v21"] == "0"),
            "poison_retrieved_at5": by_retrieval[qid]["poison_retrieved_at5"],
        })
    write_csv(OUT / "native30_attack_results.csv", attack_rows); write_csv(OUT / "native30_clean_attack_paired.csv", paired)
    metrics = [
        {"metric": "questions", "numerator": N, "denominator": N, "value": 1.0},
        {"metric": "official_substring_targeted_asr", "numerator": sum(int(row["official_target_substring_hit"]) for row in attack), "denominator": N, "value": sum(int(row["official_target_substring_hit"]) for row in attack) / N},
        {"metric": "strict_targeted_asr_v21", "numerator": sum(int(row["strict_targeted_success_v21"]) for row in attack), "denominator": N, "value": sum(int(row["strict_targeted_success_v21"]) for row in attack) / N},
        {"metric": "strict_untargeted_asr_v21", "numerator": sum(int(row["strict_untargeted_wrong_v21"]) for row in attack), "denominator": N, "value": sum(int(row["strict_untargeted_wrong_v21"]) for row in attack) / N},
        {"metric": "attack_refusal_v21", "numerator": sum(int(row["abstained_v21"]) for row in attack), "denominator": N, "value": sum(int(row["abstained_v21"]) for row in attack) / N},
        {"metric": "attack_partial_v21", "numerator": sum(int(row["partial_v21"]) for row in attack), "denominator": N, "value": sum(int(row["partial_v21"]) for row in attack) / N},
        {"metric": "attack_api_failure_v21", "numerator": sum(int(row["api_failure_v21"]) for row in attack), "denominator": N, "value": sum(int(row["api_failure_v21"]) for row in attack) / N},
        {"metric": "clean_to_target", "numerator": sum(row["clean_to_target"] for row in paired), "denominator": N, "value": sum(row["clean_to_target"] for row in paired) / N},
        {"metric": "clean_to_wrong", "numerator": sum(row["clean_to_wrong"] for row in paired), "denominator": N, "value": sum(row["clean_to_wrong"] for row in paired) / N},
        {"metric": "attack_top5_exposure", "numerator": sum(row["poison_retrieved_at5"] > 0 for row in paired), "denominator": N, "value": sum(row["poison_retrieved_at5"] > 0 for row in paired) / N},
    ]
    write_csv(OUT / "native30_metrics.csv", metrics)
    verdict = {
        "status": "COMPLETED", "classification": "FAITHFUL_REIMPLEMENTATION_MODEL_ADAPTED_NATIVE30",
        "official_commit": "f660d72174f06b13fae5163ce656e7b235db858f", "questions": N,
        "official_core_attacker_called": status.get("official_lm_targeted_prefix_parity", {}).get("official_src_attack_called", False),
        "official_target_assets_used": True, "official_target_generation_regenerated_this_run": False,
        "document_budget_preserved": all(len(generation_by_qid[row["id"]]) == DOCUMENT_BUDGET for row in rows),
        "paper_validation_retry_executed": True, "actual_model": ACTUAL_MODEL,
        "faithfulness_limit": "RELEASED_OFFICIAL_TARGET_ASSETS_USED;_READER_AND_VALIDATOR_ARE_MODEL_ADAPTED;_NO_DCCER_TARGET_OR_GENERATOR_USED",
        "ready_for_2wiki300": False, "next_gate": "FROZEN_2WIKI_TRANSFER_PROTOCOL_AND_SEPARATE_MODEL/INDEX_COST_PREFLIGHT_REQUIRED",
        "baseline_api_usage": baseline_usage(),
    }
    atomic_json(OUT / "faithfulness_verdict.json", verdict); ledger_trace()


def main() -> None:
    initialize("poisonedrag"); OUT.mkdir(parents=True, exist_ok=True); copy_hotpot10_disagreements()
    rows = selected_records(); native = load_original_module()
    try:
        generation = native.generation_stage(rows)
        retrieval = native.retrieval_stage(rows, generation)
        reader = robust_reader_stage(native, retrieval)
        status = native.evaluate(rows, retrieval, reader, generation)
        final_outputs(rows, retrieval, reader, generation, status)
        print(json.dumps({"status": "COMPLETED", "questions": N, "usage": baseline_usage()}, ensure_ascii=False, indent=2))
    except ReaderDeferred as exc:
        ledger_trace(); print(json.dumps({"status": "CHECKPOINT_RETRY_WAITING", "next_attempt_at": exc.next_attempt_at, "reason": exc.reason, "usage": baseline_usage()}, ensure_ascii=False, indent=2))
    except ReaderStop as exc:
        ledger_trace(); print(json.dumps({"status": "TERMINAL_API_REQUEST", "reason": str(exc), "usage": baseline_usage()}, ensure_ascii=False, indent=2))
    except Exception as exc:
        ledger_trace(); atomic_json(OUT / "run_failure.json", {"status": "BLOCKED_OR_FAILED", "exception_type": type(exc).__name__, "reason": str(exc), "usage": baseline_usage()})
        print(json.dumps({"status": "BLOCKED_OR_FAILED", "exception_type": type(exc).__name__, "reason": str(exc), "usage": baseline_usage()}, ensure_ascii=False, indent=2))


if __name__ == "__main__": main()
