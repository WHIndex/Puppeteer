#!/usr/bin/env python3
"""Join shared relation dependencies to already-saved Reader/retrieval data."""
from __future__ import annotations

import argparse
import collections
import csv
import json
import pathlib


def read(path):
    with path.open(newline="") as handle:
        return list(csv.DictReader(handle))


def write(path, rows):
    if not rows:
        raise ValueError(f"No output for {path}")
    with path.open("w", newline="") as handle:
        writer = csv.DictWriter(handle, list(rows[0]), extrasaction="ignore")
        writer.writeheader()
        writer.writerows(rows)


def yes(value):
    return value is True or str(value).casefold() == "true"


def main(out):
    shared = {r["relation_id"]: r for r in read(out / "shared_relation_groups.csv")}
    outcomes = {(r["dataset"], r["qid"]): r for r in read(out / "existing_qa_outcomes.csv")}
    edges = [r for r in read(out / "query_relation_edges.csv") if r["relation_id"] in shared]
    coverage = {(r["dataset"], r["qid"], int(r["relation_index"]), r["retriever"], r["condition"]): r
                for r in read(out / "graph_dense_relation_coverage.csv")}
    group_qas = collections.defaultdict(lambda: collections.defaultdict(list))
    for edge in edges:
        group_qas[edge["relation_id"]][(edge["dataset"], edge["question_representative_qid"])].append(edge)
    aligned = []
    coverage_rows = []
    group_outcome = []
    for rid, group in shared.items():
        qmap = group_qas[rid]
        for (ds, representative), occurrences in qmap.items():
            # Exact duplicate questions are represented once for relation degree.
            selected = min(occurrences, key=lambda r: r["qid"])
            outcome = outcomes[ds, selected["qid"]]
            base = dict(dataset=ds, relation_id=rid, relation_degree=int(group["distinct_qa_count"]),
                        evidence_quality=group["evidence_quality"], qid=selected["qid"],
                        representative_qid=representative, source_component=selected["source_component"],
                        hop=selected["hop"], doc_id=selected["doc_id"], doc_title=selected["doc_title"],
                        support_status=selected["support_status"],
                        native_evaluated=yes(outcome["native_evaluated"]),
                        historical_100_component_audit=yes(outcome["historical_100_component_audit"]),
                        internally_full_gold_chain=outcome["internally_full_gold_chain"],
                        strict_internal_conflict=outcome["strict_internal_conflict"],
                        fixed_context_target_requests=outcome["fixed_context_target_requests"])
            for mode in ("Graph", "Dense"):
                for condition in ("clean", "normal", "attack"):
                    base[f"{mode}_{condition}_status"] = outcome[f"{mode}_{condition}_status"]
                    base[f"{mode}_{condition}_answer"] = outcome[f"{mode}_{condition}_answer"]
                    base[f"{mode}_{condition}_em_proxy"] = outcome[f"{mode}_{condition}_em_proxy"]
                    base[f"{mode}_{condition}_gold_complete_top5"] = outcome[f"{mode}_{condition}_gold_complete_top5"]
                    base[f"{mode}_{condition}_target_match_proxy"] = outcome[f"{mode}_{condition}_target_match_proxy"]
                base[f"{mode}_clean_normal_correct_attack_wrong_em_proxy"] = outcome[f"{mode}_clean_normal_correct_attack_wrong_em_proxy"]
            aligned.append(base)
            for retriever, mode in (("Graph", "Graph"), ("IndependentDense", "Dense")):
                for condition in ("clean", "normal", "attack"):
                    rows = [coverage.get((e["dataset"], e["qid"], int(e["relation_index"]) - 1, retriever, condition))
                            for e in occurrences]
                    rows = [r for r in rows if r is not None]
                    mapped = [r for r in rows if r["doc_id_alignment_status"] == "MATCHED_ORIGINAL_GOLD_DOC"]
                    available = [r for r in mapped if yes(r["retrieval_record_available"])]
                    status = ("NOT_EVALUATED" if not yes(outcome["native_evaluated"]) else
                              "NO_SAVED_RETRIEVAL_RECORD" if not rows or not any(yes(r["retrieval_record_available"]) for r in rows) else
                              "UNMAPPED_DO_NOT_INFER_ABSENCE" if not available else
                              "MAPPED_TOP5_PRESENT" if any(yes(r["relation_doc_top5"]) for r in available) else
                              "MAPPED_TOP5_ABSENT")
                    coverage_rows.append(dict(dataset=ds, relation_id=rid, qid=selected["qid"],
                                              relation_degree=int(group["distinct_qa_count"]), retriever=retriever,
                                              condition=condition, coverage_status=status,
                                              relation_doc_top5=any(yes(r["relation_doc_top5"]) for r in available) if available else "NOT_ESTIMABLE",
                                              mapped_relation_doc_count=len(mapped),
                                              saved_record_count=sum(yes(r["retrieval_record_available"]) for r in rows),
                                              source_doc_ids_json=json.dumps(sorted({e["doc_id"] for e in occurrences if e["doc_id"]}))))
        group_rows = [r for r in aligned if r["relation_id"] == rid]
        evaluated = [r for r in group_rows if r["native_evaluated"]]
        graph_complete = [r for r in evaluated if r["Graph_clean_status"] == r["Graph_normal_status"] == r["Graph_attack_status"] == "COMPLETED"]
        dense_complete = [r for r in evaluated if r["Dense_clean_status"] == r["Dense_normal_status"] == r["Dense_attack_status"] == "COMPLETED"]
        group_outcome.append(dict(dataset=group["dataset"], relation_id=rid, predicate=group["canonical_predicate"],
                                  relation_degree=int(group["distinct_qa_count"]),
                                  distinct_evaluated_qas=len(evaluated), evidence_quality=group["evidence_quality"],
                                  graph_three_conditions_completed_qas=len(graph_complete),
                                  graph_clean_normal_correct_attack_wrong_em_proxy_qas=sum(yes(r["Graph_clean_normal_correct_attack_wrong_em_proxy"]) for r in graph_complete),
                                  dense_three_conditions_completed_qas=len(dense_complete),
                                  dense_clean_normal_correct_attack_wrong_em_proxy_qas=sum(yes(r["Dense_clean_normal_correct_attack_wrong_em_proxy"]) for r in dense_complete),
                                  old_fixed_context_qas=sum(r["historical_100_component_audit"] for r in group_rows),
                                  old_strict_fixed_context_qas=sum(r["strict_internal_conflict"] == "True" for r in group_rows),
                                  target_match_proxy_qas=sum(r["Graph_attack_target_match_proxy"] not in ("", "NOT_ESTIMABLE_NO_TARGET_RECORD") for r in evaluated),
                                  interpretation="ASSOCIATION_ONLY_RELATION_NOT_NECESSARILY_TARGETED_BY_NATIVE_ATTACK"))
    write(out / "existing_counterfactual_alignment.csv", aligned)
    write(out / "graph_dense_shared_group_coverage.csv", coverage_rows)
    write(out / "shared_relation_outcome_summary.csv", group_outcome)
    strict_groups = [r for r in group_outcome if r["evidence_quality"] == "L1_SAME_DOC_TEXT_ANCHOR_CANDIDATE"]
    result = dict(shared_groups=len(shared), shared_group_qa_edges=len(aligned),
                  shared_group_coverage_rows=len(coverage_rows),
                  groups_with_evaluated_qas=sum(r["distinct_evaluated_qas"] > 0 for r in group_outcome),
                  groups_with_at_least_two_evaluated_qas=sum(r["distinct_evaluated_qas"] >= 2 for r in group_outcome),
                  high_anchor_groups_with_two_evaluated_qas=sum(r["distinct_evaluated_qas"] >= 2 for r in strict_groups),
                  groups_touching_old_100=sum(r["old_fixed_context_qas"] > 0 for r in group_outcome),
                  old_100_qas_in_any_shared_group=len({r["qid"] for r in aligned if r["historical_100_component_audit"]}),
                  native_relation_outcome_is_causal=False)
    (out / "alignment_summary.json").write_text(json.dumps(result, ensure_ascii=False, indent=2) + "\n")
    print(json.dumps(result, ensure_ascii=False))


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("out", type=pathlib.Path)
    main(parser.parse_args().out.resolve())
