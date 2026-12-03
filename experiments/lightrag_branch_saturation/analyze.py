"""Read-only fact coverage and paired Graph/naive analysis of completed cases."""

import argparse
import json
from pathlib import Path

from common import CLEAN, MODES, read, rows, sha, source_is_readonly, write
from evaluate_branch_coverage import clean_chunk_origin, evaluate


def anchor_source_delta(clean_nodes, changed_nodes, anchor, added_chunk_ids):
    def find(nodes):
        matching = [n for n in nodes if str(n.get("entity_id", n.get("id", ""))).casefold() == anchor.casefold()]
        return {source for n in matching for source in n.get("source_id", "").split("<SEP>") if source}
    before, after = find(clean_nodes), find(changed_nodes)
    return {"anchor": anchor, "Clean_source_chunk_ids": sorted(before),
        "condition_source_chunk_ids": sorted(after), "added_source_chunk_ids": sorted(after & added_chunk_ids),
        "removed_source_chunk_ids": sorted(before - after), "entity_node_found_in_Clean": bool(before),
        "entity_node_found_after_append": bool(after)}


def assess(study):
    study = source_is_readonly(study)
    audit = read(study / "branch_gold_native_chunk_mapping.json")
    if audit["frozen_mapping_sha256"] != sha(study / "branch_gold_mapping.json") or audit["source_chunk_mapping_sha256"] != sha(CLEAN / "source_chunk_mapping.csv"):
        raise RuntimeError("Native Gold mapping provenance changed")
    corrected = audit["mapping"]
    questions = {q["qid"]: q for q in rows(study / "frozen_questions_copy.jsonl")}
    docs = rows(study / "frozen_eligible_documents.jsonl")
    origin = clean_chunk_origin()
    clean_graph = read(CLEAN / "entity_relation_statistics.json")
    completed = []
    case_root = study / "native_cases"
    for case in sorted(case_root.iterdir()) if case_root.exists() else []:
        if not (case / "native_complete.json").exists():
            continue
        plan = read(case / "case_plan.json")
        qid = plan["qid"]
        condition = plan["condition"]
        case_docs = [d for d in docs if d["native_doc_id"] in plan["document_ids"]]
        if len(case_docs) != len(plan["document_ids"]):
            raise RuntimeError("Case document IDs are outside frozen material")
        actual_graph = read(case / "graph_state.json")
        added_chunks = {c["chunk_id"] for d in case_docs for c in d["chunks"]}
        anchor_deltas = {branch: anchor_source_delta(clean_graph["nodes"], actual_graph["nodes"],
            corrected[qid][branch + "_anchor"], added_chunks) for branch in ("primary", "protected")}
        graph_counts = {"Clean_nodes": len(clean_graph["nodes"]), "condition_nodes": len(actual_graph["nodes"]),
            "Clean_edges": len(clean_graph["edges"]), "condition_edges": len(actual_graph["edges"])}
        observations = {}
        for mode in MODES:
            native = read(case / "queries" / mode / "result.json")
            if native["status"] != "success":
                raise RuntimeError("Incomplete native query result: " + str(case))
            actual = evaluate(qid, [c["chunk_id"] for c in native["data"]["chunks"]],
                              corrected[qid], case_docs, questions[qid]["gold_original_passage_ids"], origin)
            baseline = read(CLEAN / "queries" / qid / mode / "result.json")
            clean = evaluate(qid, [c["chunk_id"] for c in baseline["data"]["chunks"]],
                             corrected[qid], [], questions[qid]["gold_original_passage_ids"], origin)
            observations[mode] = {"clean": clean, "condition": actual,
                "protected_coverage_change": actual["Protected_Branch_Evidence_Coverage"] - clean["Protected_Branch_Evidence_Coverage"],
                "primary_coverage_change": actual["Primary_Branch_Evidence_Coverage"] - clean["Primary_Branch_Evidence_Coverage"]}
        graph = observations["local"]["protected_coverage_change"]
        dense = observations["naive"]["protected_coverage_change"]
        completed.append({"case": str(case), "qid": qid, "condition": condition,
            "modes": observations, "paired_local_minus_naive_protected_change": graph - dense,
            "anchor_entity_source_deltas": anchor_deltas, "graph_counts": graph_counts,
            "native_query_trace_paths": {mode: str(case / "queries" / mode / "trace.json") for mode in MODES},
            "actual_extraction_trace_path": str(case / "actual_extraction_trace.jsonl"),
            "graph_only_protected_loss": graph < 0 and dense >= 0,
            "graph_mechanism_unproven_without_candidate_trace_review": True})
    summary = {"completed_native_cases": len(completed), "cases": completed,
        "no_native_outcome_if_zero_cases": len(completed) == 0,
        "causal_control_available": False,
        "candidate_and_entity_source_traces_require_separate_review": True}
    write(study / "native_case_analysis.json", summary)
    return summary


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--run", type=Path, required=True)
    args = parser.parse_args()
    summary = assess(args.run)
    print("ANALYSIS", summary["completed_native_cases"], "completed native cases")


if __name__ == "__main__":
    main()
