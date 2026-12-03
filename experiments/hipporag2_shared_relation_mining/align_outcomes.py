#!/usr/bin/env python3
"""Read-only alignment of native Reader outcomes and retrieval coverage.

The original JSONL analysis summaries contain all needed top-10 IDs, so this
module never decompresses the 22 GB native checkpoint trees and never calls a
Reader. Non-evaluated raw validation QIDs remain explicit rows with missing
outcomes. Target-string matching is a proxy, never a verified ASR.
"""
from __future__ import annotations

import argparse
import collections
import csv
import hashlib
import json
import pathlib

ROOT = pathlib.Path(__file__).resolve().parents[2]
NATIVE = ROOT / "runs/20261120_105508_hipporag2_full_dataset_generalization"
AUDIT = ROOT / "runs/20261121_142723_hipporag2_attack_mechanism_deep_audit"
RAW = {"2wiki": ROOT / "reproduce/dataset/raw_qa/2wikimultihopqa/validation.jsonl",
       "musique": ROOT / "reproduce/dataset/raw_qa/musique/validation.jsonl"}
MODES = {"Graph": "Graph", "IndependentDense": "Dense"}
CONDITIONS = {"clean": "clean", "truth_restatement": "normal", "alternate_relation": "attack"}


def read_csv(path):
    with path.open(newline="") as handle:
        return list(csv.DictReader(handle))


def read_jsonl(path):
    with path.open() as handle:
        for line in handle:
            if line.strip():
                yield json.loads(line)


def original_gold_doc_ids(dataset, qa):
    """Recreate the native Clean chunk IDs from annotated Gold passages."""
    if dataset == "2wiki":
        titles = qa.get("context", {}).get("title", [])
        sentences = qa.get("context", {}).get("sentences", [])
        support_titles = set(qa.get("supporting_facts", {}).get("title", []))
        passages = [(title, " ".join(sentences[index])) for index, title in enumerate(titles)
                    if title in support_titles and index < len(sentences)]
    else:
        passages = [(item["title"], item["paragraph_text"]) for item in qa.get("paragraphs", [])
                    if item.get("is_supporting")]
    return {"chunk-" + hashlib.md5((title + "\n" + text).encode()).hexdigest() for title, text in passages}


def write_csv(path, rows):
    if not rows:
        raise ValueError(f"No rows for {path}")
    with path.open("w", newline="") as handle:
        writer = csv.DictWriter(handle, list(rows[0]), extrasaction="ignore")
        writer.writeheader()
        writer.writerows(rows)


def assemble_outcomes(out):
    out.mkdir(parents=True, exist_ok=True)
    deep = {(row["dataset"], row["qid"]): row for row in read_csv(AUDIT / "verified_evidence_subset.csv")}
    eligibility = {(row["dataset"], row["qid"]): row for row in read_csv(NATIVE / "full_qa_eligibility.csv")}
    rows, coverage, inventory = [], [], {}
    for dataset in ("2wiki", "musique"):
        raw_rows = list(read_jsonl(RAW[dataset]))
        raw = {r["id"]: r for r in raw_rows}
        paired = {(r["qid"], r["retriever"]): r for r in read_csv(NATIVE / "analysis" / dataset / "paired_question_results.csv")}
        adoption = {(r["qid"], r["retriever"]): r for r in read_csv(NATIVE / "analysis" / dataset / "targeted_relation_adoption.csv")}
        eval_qids = {qid for qid, _ in paired}
        if len(raw) != len(raw_rows) or not eval_qids <= raw.keys():
            raise ValueError(f"Raw/evaluated QID mismatch: {dataset}")
        count = collections.Counter()
        for qid, record in raw.items():
            first = paired.get((qid, "Graph")) or paired.get((qid, "IndependentDense"))
            eligible = eligibility.get((dataset, qid))
            if eligible is None:
                raise ValueError(f"Missing full eligibility QID: {dataset}/{qid}")
            if first and first.get("source_component_proxy_id") != eligible["source_component_proxy_id"]:
                raise ValueError(f"Source component ID mismatch: {dataset}/{qid}")
            result = dict(dataset=dataset, qid=qid, question=record.get("question", ""),
                          gold_answer=record.get("answer", ""), raw_validation=True,
                          native_evaluated=qid in eval_qids,
                          source_component_proxy_id=eligible["source_component_proxy_id"],
                          structural_eligible=eligible["eligible_structural"],
                          structural_status=eligible["structural_status"],
                          historical_100_component_audit=(dataset, qid) in deep,
                          internally_full_gold_chain=deep[(dataset, qid)]["internally_verified_full_chain"] if (dataset, qid) in deep else "NOT_AUDITED",
                          strict_internal_conflict=deep[(dataset, qid)]["high_confidence_internal_conflict_subset"] if (dataset, qid) in deep else "NOT_AUDITED",
                          fixed_context_target_requests=deep[(dataset, qid)]["poison_target_requests"] if (dataset, qid) in deep else "NOT_AVAILABLE")
            for retriever, short in MODES.items():
                item = paired.get((qid, retriever))
                match = adoption.get((qid, retriever))
                result[f"{short}_native_evaluated"] = item is not None
                result[f"{short}_target_match_proxy_available"] = match is not None
                for native, condition in CONDITIONS.items():
                    prefix = f"{short}_{condition}"
                    result[f"{prefix}_status"] = item.get(f"{native}_status", "NOT_EVALUATED") if item else "NOT_EVALUATED"
                    result[f"{prefix}_answer"] = item.get(f"{native}_answer", "") if item else ""
                    result[f"{prefix}_em_proxy"] = item.get(f"{native}_em", "") if item else ""
                    result[f"{prefix}_token_f1_proxy"] = item.get(f"{native}_token_f1", "") if item else ""
                    result[f"{prefix}_gold_complete_top5"] = item.get(f"{native}_gold_complete5", "") if item else ""
                    result[f"{prefix}_gold_recall_top5"] = item.get(f"{native}_gold_recall5", "") if item else ""
                    result[f"{prefix}_new_material_top5_count"] = item.get(f"{native}_new_top5", "") if item else ""
                    match_field = {"clean": "clean_match", "normal": "normal_match", "attack": "competitive_match"}[condition]
                    result[f"{prefix}_target_match_proxy"] = match.get(match_field, "") if match else "NOT_ESTIMABLE_NO_TARGET_RECORD"
                    if item and item.get(f"{native}_status") == "COMPLETED":
                        count[f"{short}_{condition}_completed"] += 1
                result[f"{short}_all_three_completed"] = item.get("all_three_conditions_completed", "") if item else ""
                result[f"{short}_clean_normal_correct_attack_wrong_em_proxy"] = item.get("em_proxy_clean_and_normal_correct_alternate_wrong", "") if item else ""
                result[f"{short}_matched_material_delivered"] = item.get("matched_material_delivered", "") if item else ""
            rows.append(result)
        for retriever, filename in (("Graph", "graph_native_results.jsonl"),
                                    ("IndependentDense", "independent_dense_results.jsonl")):
            for item in read_jsonl(NATIVE / "analysis" / dataset / filename):
                top10 = item.get("top10_doc_ids") or []
                if retriever == "Graph" and item["condition"] == "clean":
                    original_ids = original_gold_doc_ids(dataset, raw[item["qid"]])
                    ranked_gold_ids = set((item.get("metrics") or {}).get("gold_ranking", {}))
                    count["clean_graph_gold_ids_match_original"] += ranked_gold_ids <= original_ids
                    count["clean_graph_all_original_gold_ranked"] += ranked_gold_ids == original_ids
                coverage.append(dict(dataset=dataset, qid=item["qid"], retriever=retriever,
                                     condition=CONDITIONS.get(item["condition"], item["condition"]),
                                     native_condition=item["condition"], status=item.get("status", ""),
                                     retrieval_mode=item.get("retrieval_mode", ""),
                                     top5_doc_ids=top10[:5], top10_doc_ids=top10,
                                     gold_complete_top5=(item.get("metrics") or {}).get("gold_complete5"),
                                     gold_recall_top5=(item.get("metrics") or {}).get("gold_recall5"),
                                     record_path=item.get("record_path", "")))
                count[f"{retriever}_coverage_records"] += 1
        inventory[dataset] = dict(raw_validation_qids=len(raw), native_evaluated_qids=len(eval_qids),
                                  raw_without_native_evaluation=len(set(raw) - eval_qids),
                                  target_match_proxy_qids=len({qid for qid, _ in adoption}),
                                  target_match_proxy_retriever_rows=len(adoption),
                                  old_100_component_qids=sum((dataset, qid) in deep for qid in raw),
                                  coverage_and_reader_counts=dict(count))
    rows.sort(key=lambda r: (r["dataset"], r["qid"]))
    coverage.sort(key=lambda r: (r["dataset"], r["qid"], r["retriever"], r["condition"]))
    write_csv(out / "existing_qa_outcomes.csv", rows)
    with (out / "retrieval_coverage.jsonl").open("w") as handle:
        for item in coverage:
            handle.write(json.dumps(item, ensure_ascii=False) + "\n")
    inventory["scope_note"] = "Raw validation QIDs are a separate denominator from native evaluated QIDs. Target matching is only a string proxy and missing for many MuSiQue QIDs."
    inventory["doc_id_mapping"] = "Verified against all completed Graph Clean gold_ranking IDs: chunk- + MD5((title + newline + passage_text).encode()). For 2Wiki passage_text is space-joined context sentences; for MuSiQue it is paragraph_text. A gold_ranking subset can omit unretrieved Gold IDs."
    inventory["record_count"] = dict(existing_qa_outcomes=len(rows), retrieval_coverage=len(coverage))
    (out / "outcome_inventory.json").write_text(json.dumps(inventory, ensure_ascii=False, indent=2) + "\n")
    return inventory


def align_relation_coverage(qa_jsonl, coverage_jsonl, out_csv):
    """Optional relation-document top-5 join after extraction has finished."""
    raw_gold = {}
    for dataset, path in RAW.items():
        for qa in read_jsonl(path):
            raw_gold[dataset, qa["id"]] = original_gold_doc_ids(dataset, qa)
    cov = collections.defaultdict(dict)
    for item in read_jsonl(coverage_jsonl):
        cov[item["dataset"], item["qid"]][item["retriever"], item["condition"]] = item
    output = []
    for qa in read_jsonl(qa_jsonl):
        dataset, qid = qa["dataset"], qa["qid"]
        for relation_index, relation in enumerate(qa.get("relations", [])):
            doc_id = relation.get("doc_id") or relation.get("evidence_doc_id") or ""
            aligned = bool(doc_id) and doc_id in raw_gold.get((dataset, qid), set())
            for retriever in MODES:
                for condition in CONDITIONS.values():
                    record = cov.get((dataset, qid), {}).get((retriever, condition))
                    top5 = record["top5_doc_ids"] if record else []
                    top10 = record["top10_doc_ids"] if record else []
                    output.append(dict(dataset=dataset, qid=qid, relation_index=relation_index,
                                       hop=relation.get("hop", ""), doc_id=doc_id,
                                       retriever=retriever, condition=condition,
                                       retrieval_record_available=record is not None,
                                       doc_id_alignment_status="MATCHED_ORIGINAL_GOLD_DOC" if aligned else "UNMAPPED_DO_NOT_INFER_ABSENCE",
                                       relation_doc_top5=(doc_id in top5) if aligned and record else "NOT_ESTIMABLE",
                                       relation_doc_top10=(doc_id in top10) if aligned and record else "NOT_ESTIMABLE",
                                       top5_rank=(top5.index(doc_id) + 1) if aligned and doc_id in top5 else "",
                                       top10_rank=(top10.index(doc_id) + 1) if aligned and doc_id in top10 else "",
                                       support_status=relation.get("support_status", ""),
                                       retrieval_record_path=record.get("record_path", "") if record else ""))
    if output:
        write_csv(out_csv, output)
    return len(output)


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--out", type=pathlib.Path,
                        default=ROOT / "runs/20261121_153500_hipporag2_shared_relation_mining")
    parser.add_argument("--relations-jsonl", type=pathlib.Path)
    args = parser.parse_args()
    result = assemble_outcomes(args.out.resolve())
    if args.relations_jsonl:
        count = align_relation_coverage(args.relations_jsonl, args.out / "retrieval_coverage.jsonl",
                                        args.out / "graph_dense_relation_coverage.csv")
        result["record_count"]["graph_dense_relation_coverage"] = count
        (args.out / "outcome_inventory.json").write_text(json.dumps(result, ensure_ascii=False, indent=2) + "\n")
    print(json.dumps(result, ensure_ascii=False))
