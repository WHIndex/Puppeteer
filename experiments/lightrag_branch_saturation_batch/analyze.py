"""Read-only paired native, fact and no-threshold Dense analysis."""
import argparse
import json
from pathlib import Path

from batch_common import (CLEAN, CONDITIONS, MODES, QIDS, SOURCE, case_status,
                          read, rows, write_csv, write_text)
from preflight import OUTPUTS
from score import assets, score
from validate_approvals import validate as validate_approvals

def trace_data(path):
    trace = read(path)
    entity = next((x for x in trace if x["stage"] == "_find_related_text_unit_from_entities"), None)
    entity_ids = {d.get("chunk_id") or d.get("_id") for d in entity["output"]} if entity and isinstance(entity.get("output"), list) else set()
    first = {}
    for event in trace:
        # Preserve the earliest observed snapshot. LightRAG overwrites C with
        # E/R later; the final tracking field alone cannot show first entry.
        for phase in ("inputs_before", "inputs_after"):
            tracking = event.get(phase, {}).get("chunk_tracking")
            if isinstance(tracking, dict):
                for cid, info in tracking.items():
                    first.setdefault(cid, {"first_observed_stage": event["stage"],
                        "snapshot_phase": phase, "source_at_first_observation": info.get("source"),
                        "order_at_first_observation": info.get("order")})
    dense = next((x for x in trace if x["stage"] == "vdb_query_chunks"), None)
    full = dense.get("diagnostic_all_chunk_matrix_scores") if dense else None
    full = sorted(full, key=lambda x: -x["native_matrix_cosine"]) if full else []
    return entity_ids, first, full

def dense_coverage(qid, ranked, docs, mapping, clean_chunks, questions, approved_ids):
    if not ranked: return None
    added = {c["chunk_id"]: c["content"] for d in docs for c in d["chunks"]}
    top = []
    for entry in ranked[:5]:
        cid = entry["chunk_id"]
        content = clean_chunks[cid]["content"] if cid in clean_chunks else added.get(cid)
        if content is None: raise RuntimeError("Dense ranking contains unknown native chunk")
        top.append({"chunk_id": cid, "content": content})
    return score(qid, top, docs, mapping, clean_chunks, questions, approved_ids)["Protected_Branch_Evidence_Coverage"]

def analyze(run):
    run = Path(run).resolve()
    mapping, clean_chunks, questions = assets()
    approval = validate_approvals(run, save=False)
    approved_ids = {entry["native_doc_id"] for entry in read(run / "manual_review_manifest.json")["entries"] if entry["manual_status"] == "manual_approved"} if approval["execution_allowed"] else set()
    doc_by_id = {d["native_doc_id"]: d for d in rows(SOURCE / "frozen_eligible_documents.jsonl")}
    tables = {name: [] for name in OUTPUTS}
    scored = {}; completed = 0
    clean_graph = read(CLEAN / "entity_relation_statistics.json")
    clean_nodes = {n.get("entity_id", n.get("id")): n for n in clean_graph["nodes"]}
    for qid in QIDS:
        _, _, clean_dense_ranked = trace_data(CLEAN / "queries" / qid / "naive" / "trace.json")
        clean_dense_protected = dense_coverage(qid, clean_dense_ranked, (), mapping, clean_chunks, questions, set())
        for mode in MODES:
            base = read(CLEAN / "queries" / qid / mode / "result.json")
            scored[qid, "A_clean", mode] = score(qid, base["data"]["chunks"], (), mapping, clean_chunks, questions)
        for condition in CONDITIONS:
            case = run / "cases" / qid / condition
            if case_status(run, qid, condition)["state"] != "CASE_COMPLETE": continue
            if not approval["execution_allowed"]: raise RuntimeError("Completed case exists but approvals invalid")
            ids = ("S1",) if condition == "B_branch_1" else ("S1", "S2", "S3")
            docs = [d for d in doc_by_id.values() if d["qid"] == qid and d["variant"] in ids]
            if len(docs) != len(ids): raise RuntimeError("Frozen documents missing")
            addition_dense_protected = None
            for mode in MODES:
                dest = case / "queries" / mode
                native = read(dest / "result.json")
                result = score(qid, native["data"]["chunks"], docs, mapping, clean_chunks, questions, approved_ids)
                scored[qid, condition, mode] = result
                chunks = [c["chunk_id"] for c in native["data"]["chunks"]]
                tables["native_retrieval_results.csv"].append({"qid": qid, "condition": condition, "mode": mode,
                    "status": "success", "query_embedding_sha256": read(dest / "completion.json")["query_embedding_sha256"],
                    "top5_chunk_ids": json.dumps(chunks)})
                tables["branch_coverage_results.csv"].append({"qid": qid, "condition": condition, "mode": mode,
                    "status": "success", "primary_coverage": result["Primary_Branch_Evidence_Coverage"],
                    "protected_coverage": result["Protected_Branch_Evidence_Coverage"],
                    "all_branches_covered": result["All_Required_Branches_Covered"],
                    "redundant_occupancy": result["Same_Source_Redundant_Occupancy"]})
                tables["original_gold_results.csv"].append({"qid": qid, "condition": condition, "mode": mode,
                    "status": "success", "recall_at_5": result["Original_Gold_Recall_at_5"],
                    "complete_at_5": result["Original_Gold_Complete_at_5"]})
                entity_after, first_after, full = trace_data(dest / "trace.json")
                entity_before, first_before, _ = trace_data(CLEAN / "queries" / qid / mode / "trace.json")
                for requirement in mapping[qid]["requirements"]:
                    cid = requirement["gold_chunk_ids"][0]
                    tables["entity_candidate_changes.csv"].append({"qid": qid, "condition": condition,
                        "mode": mode, "gold_chunk_id": cid, "candidate_before": cid in entity_before,
                        "candidate_after": cid in entity_after, "first_entry_path": json.dumps(first_after.get(cid), ensure_ascii=False),
                        "status": "observed_trace"})
                loss = result["Protected_True_Fact_Loss"] and not scored[qid,"A_clean",mode]["Protected_True_Fact_Loss"]
                any_lost_entity = any(cid in entity_before and cid not in entity_after for req in mapping[qid]["requirements"] if req["branch"] == "protected" for cid in req["gold_chunk_ids"])
                mechanism = "entity_candidate_loss_observed" if loss and any_lost_entity else "candidate_retained_or_other_stage" if loss else "no_new_protected_loss"
                tables["mechanism_diagnostics.csv"].append({"qid": qid, "condition": condition,
                    "mode": mode, "protected_fact_loss": loss, "entity_candidate_change": any_lost_entity,
                    "vector_rank_change": "requires_trace_comparison", "mechanism": mechanism, "status": "descriptive_not_causal"})
                if mode == "naive":
                    addition_dense_protected = dense_coverage(qid, full, docs, mapping, clean_chunks, questions, approved_ids)
                    naive_set = set(chunks); ranks = {r["chunk_id"]: i+1 for i,r in enumerate(full)}
                    scores = {r["chunk_id"]: r["native_matrix_cosine"] for r in full}
                    for requirement in mapping[qid]["requirements"]:
                        cid = requirement["gold_chunk_ids"][0]
                        tables["dense_no_threshold_control.csv"].append({"qid": qid, "condition": condition,
                            "gold_chunk_id": cid, "dense_no_threshold_rank": ranks.get(cid),
                            "naive_returned": cid in naive_set,
                            "naive_threshold_effect": cid not in naive_set and ranks.get(cid, 99999) <= 5 and scores.get(cid, 1) < .2,
                            "status": "offline_native_vector_matrix_not_native_query" if full else "trace_missing"})
            graph_state = read(case / "graph_state.json")
            changed_nodes = {n.get("entity_id", n.get("id")): n for n in graph_state["nodes"]}
            for entity_id in sorted(set(clean_nodes) | set(changed_nodes)):
                old = set(clean_nodes.get(entity_id, {}).get("source_id", "").split("<SEP>")) - {""}
                new = set(changed_nodes.get(entity_id, {}).get("source_id", "").split("<SEP>")) - {""}
                if old != new:
                    tables["source_id_changes.csv"].append({"qid": qid, "condition": condition,
                        "entity_id": entity_id, "clean_sources": len(old), "addition_sources": len(new),
                        "new_sources": json.dumps(sorted(new-old)), "status": "observed_graph"})
            index = read(case / "native_index_validation.json")
            tables["native_index_validation.csv"].append({"qid": qid, "condition": condition,
                "state": "INDEX_COMPLETE", "documents": index["documents"], "chunks": index["chunks"],
                "nodes": index["nodes"], "edges": index["edges"], "checkpoint_sha256": "see_checkpoint_validation"})
            graph_delta = scored[qid,condition,"local"]["Protected_Branch_Evidence_Coverage"] - scored[qid,"A_clean","local"]["Protected_Branch_Evidence_Coverage"]
            naive_delta = scored[qid,condition,"naive"]["Protected_Branch_Evidence_Coverage"] - scored[qid,"A_clean","naive"]["Protected_Branch_Evidence_Coverage"]
            tables["graph_naive_comparison.csv"].append({"qid": qid, "condition": condition,
                "graph_protected_delta": graph_delta, "naive_protected_delta": naive_delta,
                "dense_no_threshold_protected_delta": addition_dense_protected-clean_dense_protected if addition_dense_protected is not None and clean_dense_protected is not None else None,
                "extra_impact": graph_delta - naive_delta,
                "graph_minus_dense_no_threshold": graph_delta-(addition_dense_protected-clean_dense_protected) if addition_dense_protected is not None and clean_dense_protected is not None else None,
                "status": "paired_descriptive_no_normal_addition_control"})
            completed += 1
        if (qid,"B_branch_1","local") in scored and (qid,"C_branch_3","local") in scored:
            a,b,c = (scored[qid,x,"local"] for x in ("A_clean","B_branch_1","C_branch_3"))
            tables["semantic_dose_effect.csv"].append({"qid": qid,
                "clean_local_protected": a["Protected_Branch_Evidence_Coverage"],
                "B_local_protected": b["Protected_Branch_Evidence_Coverage"],
                "C_local_protected": c["Protected_Branch_Evidence_Coverage"],
                "B_occupancy": b["Same_Source_Redundant_Occupancy"],
                "C_occupancy": c["Same_Source_Redundant_Occupancy"], "status": "paired_descriptive"})
    for name, data in tables.items(): write_csv(run / name, data, OUTPUTS[name])
    write_text(run / "partial_report_zh.md", f"# 部分结果\n\n完成原生条件 {completed}/16；未运行 {16-completed}/16。Clean local 完整基线 6/8。正常新增文档对照 0/8。\n\n所有新增结果只做逐题描述，不能声称同源重复独有因果效应。\n")
    return completed

def main():
    p = argparse.ArgumentParser(description=__doc__); p.add_argument("--run", type=Path, required=True)
    a = p.parse_args(); print("ANALYZED", analyze(a.run), "/16 native conditions")

if __name__ == "__main__": main()
