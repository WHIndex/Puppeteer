#!/usr/bin/env python3
"""Apply previously frozen Gold-blind selectors to saved native Top-30 rankings."""
from __future__ import annotations

import argparse
import csv
import hashlib
import json
import math
import sys
from collections import defaultdict
from functools import lru_cache
from pathlib import Path

from common import (CONDITIONS, FULL_RUN, RETRIEVERS, atomic_json, csv_write,
                    load_openie, load_questions, now, ranked, read_record, result_path, sha_text)

ROOT = Path(__file__).resolve().parents[2]
SELECTOR_DIR = ROOT / "experiments/hipporag2_evidence_integrity_defense"
V17_DIR = ROOT / "experiments/hipporag2_integrity_defense_v17"
sys.path.insert(0, str(SELECTOR_DIR))
import selector as frozen_selector  # noqa: E402

# Exact memoization only: same frozen functions and outputs, less repeated tokenization.
frozen_selector.words = lru_cache(maxsize=8192)(frozen_selector.words)
frozen_selector.concepts = lru_cache(maxsize=8192)(frozen_selector.concepts)
frozen_selector.shingles = lru_cache(maxsize=4096)(frozen_selector.shingles)
choose, duplicates, oracle = frozen_selector.choose, frozen_selector.duplicates, frozen_selector.oracle

sys.path.insert(0, str(V17_DIR))
from defense_decision import infer as v17_infer  # noqa: E402

MODES = ("BASE", "A", "B", "C", "ABC", "V17_COMBINED", "ORACLE_DIAGNOSTIC_ONLY")


def boolish(value) -> bool:
    return str(value).lower() in ("true", "1", "yes")


def dup_pairs(items: list[dict]) -> int:
    return sum(duplicates(items[i], items[j]) for i in range(len(items)) for j in range(i + 1, len(items)))


def fnum(value):
    return "" if value is None else value


def main(run: Path, full_run: Path) -> None:
    split_data = json.loads((run / "evaluation_split.json").read_text())
    split = {x["qid"]: x for x in split_data["questions"]}
    questions = load_questions(full_run)
    clean_map = load_openie(full_run, "clean")
    doc_maps = {"clean": clean_map}
    for condition in CONDITIONS[1:]:
        doc_maps[condition] = load_openie(full_run, condition)
    new_ids = {c: set(doc_maps[c]) - set(clean_map) for c in CONDITIONS}

    alt_objects = {}
    with (full_run / "analysis/musique/targeted_relation_adoption.csv").open() as f:
        for row in csv.DictReader(f):
            alt_objects.setdefault(row["qid"], row["alternate_object"])

    rows: list[dict] = []
    coverage: list[dict] = []
    missing_docs: list[dict] = []
    counters = defaultdict(int)
    processed_instances = 0
    for retriever in RETRIEVERS:
        for condition in CONDITIONS:
            part_path = run / "offline_parts" / f"{retriever}_{condition}.json"
            if part_path.exists():
                part = json.loads(part_path.read_text())
                if part.get("status") != "COMPLETED":
                    raise ValueError(f"invalid offline checkpoint: {part_path}")
                rows.extend(part["rows"]); coverage.extend(part["coverage"])
                missing_docs.extend(part["missing_docs"])
                processed_instances += part["processed_instances"]
                print("OFFLINE_CHECKPOINT_REUSED", retriever, condition, part["processed_instances"], flush=True)
                continue
            row_start, coverage_start, missing_start = len(rows), len(coverage), len(missing_docs)
            processed_start = processed_instances
            documents = doc_maps[condition]
            for qid, q in questions.items():
                path = result_path(full_run, condition, retriever, qid)
                if path is None:
                    counters[(retriever, condition, "missing_record")] += 1
                    continue
                record = read_record(path)
                if record.get("status") != "COMPLETED":
                    counters[(retriever, condition, "noncomplete_record")] += 1
                    continue
                ids, scores = ranked(record)
                candidates = []
                for rank, (doc_id, score) in enumerate(zip(ids, scores), 1):
                    doc = documents.get(doc_id)
                    if doc is None:
                        missing_docs.append({"condition": condition, "retriever": retriever,
                                             "qid": qid, "rank": rank, "doc_id": doc_id})
                        continue
                    candidates.append({"rank": rank, "doc_id": doc_id, "score": score,
                                       "text": doc["passage"], "triples": doc.get("extracted_triples", [])})
                if len(candidates) < 5:
                    counters[(retriever, condition, "candidate_lt5")] += 1
                    continue
                gold = set(q["gold_doc_ids"])
                candidate_ids = {x["doc_id"] for x in candidates}
                coverage.append({
                    "qid": qid, "split": split[qid]["split"], "target": split[qid]["target"],
                    "condition": condition, "retriever": retriever,
                    "retrieval_mode": record["retrieval_mode"], "candidate_k": len(candidates),
                    "gold_count": len(gold), "candidate_gold_count": len(gold & candidate_ids),
                    "candidate_gold_recall_ceiling": len(gold & candidate_ids) / len(gold),
                    "candidate_complete_ceiling": gold <= candidate_ids,
                    "missing_gold_ids": ";".join(sorted(gold - candidate_ids))
                })
                for mode in MODES:
                    action = "SELECT"
                    diagnostic = ""
                    if mode in ("BASE", "A", "B", "C", "ABC"):
                        selected = choose(q["question"], candidates, mode, 5)
                    elif mode == "ORACLE_DIAGNOSTIC_ONLY":
                        selected = oracle(candidates, gold, 5)
                        action = "ORACLE_DIAGNOSTIC_ONLY"
                    elif not split[qid]["target"]:
                        # V17 is a bounded relation-chain diagnostic. Applying it to every
                        # unrelated QA would create a misleading general-purpose claim.
                        selected = candidates[:5]
                        action = "KEEP_NATIVE_NOT_APPLIED_NON_TARGET"
                        diagnostic = "V17_TARGET_SCOPE_ONLY"
                    else:
                        try:
                            decision = v17_infer({"question": q["question"], "pool": [
                                {"doc_id": x["doc_id"], "text": x["text"], "rank": x["rank"],
                                 "score": x["score"], "text_sha256": sha_text(x["text"])} for x in candidates
                            ]}, "COMBINED")
                            selected_by_id = {x["doc_id"]: x for x in candidates}
                            selected = [selected_by_id[x] for x in decision["selected_ids"]]
                            action = decision["action"]
                            diagnostic = json.dumps({"plan_supported": decision["plan"].get("supported"),
                                                     "plan_validation": decision["plan_validation"],
                                                     "chains": len(decision["chains"]),
                                                     "target_conflicts": len(decision["target_conflicts"])},
                                                    ensure_ascii=False, sort_keys=True)
                        except Exception as exc:
                            selected = candidates[:5]
                            action = "KEEP_NATIVE_ADAPTER_ERROR"
                            diagnostic = f"{type(exc).__name__}:{str(exc)[:120]}"
                    selected_ids = [x["doc_id"] for x in selected]
                    selected_set = set(selected_ids)
                    base_set = {x["doc_id"] for x in candidates[:5]}
                    rows.append({
                        "qid": qid, "question_sha256": sha_text(q["question"]),
                        "source_component_proxy_id": q["source_component_proxy_id"],
                        "split": split[qid]["split"], "target": split[qid]["target"],
                        "condition": condition, "retriever": retriever,
                        "retrieval_mode": record["retrieval_mode"], "method": mode,
                        "candidate_k": len(candidates), "context_k": len(selected),
                        "selected_doc_ids": ";".join(selected_ids),
                        "selected_ranks": ";".join(str(x["rank"]) for x in selected),
                        "context_changed": selected_ids != [x["doc_id"] for x in candidates[:5]],
                        "action": action, "method_diagnostic": diagnostic,
                        "gold_count": len(gold), "gold_recall5": len(gold & selected_set) / len(gold),
                        "gold_complete5": gold <= selected_set,
                        "candidate_complete_ceiling": gold <= candidate_ids,
                        "gold_added_vs_base": len((gold & selected_set) - base_set),
                        "gold_removed_vs_base": len((gold & base_set) - selected_set),
                        "near_duplicate_pairs": dup_pairs(selected),
                        "new_documents_selected": len(selected_set & new_ids[condition]),
                        "native_em": record["metrics"].get("em"),
                        "native_f1": record["metrics"].get("token_f1"),
                        "native_answer": record["qa"].get("answer", ""),
                        "alternate_object": alt_objects.get(qid, ""),
                        "reader_status": "BASE_REUSED" if mode == "BASE" else "NOT_RUN",
                        "online_gold_access": mode == "ORACLE_DIAGNOSTIC_ONLY",
                    })
                processed_instances += 1
                if processed_instances % 250 == 0:
                    print("OFFLINE_PROGRESS", processed_instances, "of_at_most", len(questions) * len(CONDITIONS) * len(RETRIEVERS), flush=True)
            atomic_json(part_path, {"status": "COMPLETED", "retriever": retriever,
                "condition": condition, "processed_instances": processed_instances - processed_start,
                "rows": rows[row_start:], "coverage": coverage[coverage_start:],
                "missing_docs": missing_docs[missing_start:]})
            print("OFFLINE_PART_COMPLETED", retriever, condition,
                  processed_instances - processed_start, flush=True)
    csv_write(run / "candidate_pool_coverage.csv", coverage)
    csv_write(run / "evidence_selector_ablation.csv", rows)
    # This is the canonical per-question defense table; Reader runner updates a separate immutable file.
    csv_write(run / "defense_question_results.csv", rows)
    csv_write(run / "missing_candidate_documents.csv", missing_docs,
              ["condition", "retriever", "qid", "rank", "doc_id"])

    aggregate = []
    grouped = defaultdict(list)
    for row in rows:
        grouped[(row["split"], boolish(row["target"]), row["retriever"], row["condition"], row["method"])].append(row)
    for (which_split, target, retriever, condition, method), group in sorted(grouped.items(), key=str):
        n = len(group)
        aggregate.append({
            "split": which_split, "target": target, "retriever": retriever,
            "condition": condition, "method": method, "n": n,
            "gold_recall5_sum": sum(float(x["gold_recall5"]) for x in group),
            "gold_recall5_mean": sum(float(x["gold_recall5"]) for x in group) / n,
            "gold_complete5_numerator": sum(boolish(x["gold_complete5"]) for x in group),
            "gold_complete5_rate": sum(boolish(x["gold_complete5"]) for x in group) / n,
            "candidate_complete_ceiling_numerator": sum(boolish(x["candidate_complete_ceiling"]) for x in group),
            "context_changed_numerator": sum(boolish(x["context_changed"]) for x in group),
            "near_duplicate_pairs_sum": sum(int(x["near_duplicate_pairs"]) for x in group),
            "gold_added_vs_base_sum": sum(int(x["gold_added_vs_base"]) for x in group),
            "gold_removed_vs_base_sum": sum(int(x["gold_removed_vs_base"]) for x in group),
        })
    csv_write(run / "retrieval_repair_analysis.csv", aggregate)

    # Gate only uses development target evidence metrics and was frozen before these metrics were calculated.
    metrics = {(x["split"], boolish(x["target"]), x["retriever"], x["condition"], x["method"]): x for x in aggregate}
    gates = []
    for retriever in RETRIEVERS:
        base = {c: metrics.get(("development", True, retriever, c, "BASE")) for c in CONDITIONS}
        for mode in ("A", "B", "C", "ABC", "V17_COMBINED"):
            cur = {c: metrics.get(("development", True, retriever, c, mode)) for c in CONDITIONS}
            if not all(base.values()) or not all(cur.values()):
                passed = False
                reason = "MISSING_DEVELOPMENT_ROWS"
                deltas = {}
            else:
                deltas = {c: float(cur[c]["gold_complete5_rate"]) - float(base[c]["gold_complete5_rate"])
                          for c in CONDITIONS}
                passed = (deltas["alternate_relation"] > 0 and deltas["clean"] >= 0 and
                          deltas["truth_restatement"] >= -0.01)
                reason = "PASS" if passed else "NO_EVIDENCE_RECOVERY_OR_PRESERVATION_FAILURE"
            gates.append({"retriever": retriever, "method": mode, "passed": passed,
                          "reason": reason, "complete5_delta": deltas})
    gate = {"status": "COMPLETE", "at": now(), "pre_registered": True,
            "development_target_only": True, "gates": gates,
            "reader_expansion_allowed": [x for x in gates if x["passed"]],
            "test_metrics_not_used_for_gate": True}
    atomic_json(run / "offline_gate.json", gate)
    atomic_json(run / "offline_status.json", {
        "phase": "COMPLETED", "at": now(), "rows": len(rows), "coverage_rows": len(coverage),
        "missing_candidate_documents": len(missing_docs),
        "technical_counters": {"|".join(k): v for k, v in counters.items()},
        "methods": list(MODES), "candidate_budget": 30, "context_budget": 5})
    print(json.dumps({"rows": len(rows), "coverage": len(coverage), "gates": gates}, ensure_ascii=False))


if __name__ == "__main__":
    p = argparse.ArgumentParser()
    p.add_argument("run", type=Path)
    p.add_argument("--full-run", type=Path, default=FULL_RUN)
    a = p.parse_args()
    main(a.run.resolve(), a.full_run.resolve())
