"""Re-audit the frozen 8-question native retrieval traces without an API call."""
import argparse
import csv
import json
import sys
from collections import Counter
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "experiments/lightrag_branch_saturation_batch"))
from batch_common import CLEAN, MODES, QIDS, SOURCE, read, rows, sha, write, write_csv, write_text
from score import assets, score

OLD = ROOT / "runs/20261115_102624_lightrag_branch_saturation_batch"
CONDS = ("A_clean", "B_branch_1", "C_branch_3")

def case_paths(qid, condition, mode):
    base = CLEAN / "queries" / qid / mode if condition == "A_clean" else OLD / "cases" / qid / condition / "queries" / mode
    return base / "result.json", base / "trace.json"

def event(trace, stage):
    return next((x for x in trace if x.get("stage") == stage), {})

def ids(items):
    if not isinstance(items, list): return []
    return [x if isinstance(x, str) else x.get("chunk_id") or x.get("_id") or x.get("__id__") for x in items]

def selected_sources(records):
    return {x.get("entity_id") or x.get("entity_name") or str(x.get("src_tgt")): sorted(set(str(x.get("source_id", "")).split("<SEP>")) - {""})
            for x in records if isinstance(x, dict)}

def trace_summary(trace):
    kg = event(trace, "_perform_kg_search").get("output") or {}
    trunc = event(trace, "_apply_token_truncation").get("output") or {}
    node_data = event(trace, "_get_node_data").get("output") or [[], []]
    ent = event(trace, "_find_related_text_unit_from_entities").get("output") or []
    rel = event(trace, "_find_related_text_unit_from_relations").get("output") or []
    pick = event(trace, "pick_by_vector_similarity")
    first = {}
    for x in trace:
        for phase in ("inputs_before", "inputs_after"):
            track = x.get(phase, {}).get("chunk_tracking") if isinstance(x.get(phase), dict) else None
            if isinstance(track, dict):
                for cid, info in track.items():
                    first.setdefault(cid, {"stage": x["stage"], "phase": phase,
                                           "source": info.get("source"), "order": info.get("order")})
    hits = event(trace, "vdb_query_entities").get("output") or []
    edges = event(trace, "_find_most_related_edges_from_entities").get("output") or []
    dense = event(trace, "vdb_query_chunks")
    dense_rank = sorted(dense.get("diagnostic_all_chunk_matrix_scores") or [],
                        key=lambda x: -x["native_matrix_cosine"])
    return {"keywords": event(trace, "extract_keywords_only").get("output"),
            "entity_hits": [x.get("entity_name") for x in hits],
            "relation_hits": [x.get("src_tgt") for x in edges],
            "selected_entity_sources": selected_sources(kg.get("final_entities") or []),
            "selected_relation_sources": selected_sources(kg.get("final_relations") or []),
            "selected_entity_descriptions": {x.get("entity_id"): x.get("description") for x in (node_data[0] if node_data else [])},
            "entity_candidates": ids(ent), "relation_candidates": ids(rel),
            "vector_selected": ids(pick.get("output") or []),
            "vector_cosines": {x["chunk_id"]: x["score"] for x in (pick.get("candidate_cosines") or [])},
            "merged": ids(event(trace, "_merge_all_chunks").get("output") or []),
            "post_context": ids(event(trace, "process_chunks_unified").get("output") or []),
            "first_entry": first,
            "token_truncation": {k: len(v) if isinstance(v, list) else str(v)[:100]
                                 for k,v in trunc.items()} if isinstance(trunc, dict) else {},
            "dense_rank": dense_rank}

def csv_write(path, records):
    if not records: return write_csv(path, [], ["status"])
    write_csv(path, records, list(records[0]))

def main():
    p = argparse.ArgumentParser(); p.add_argument("--run", required=True, type=Path)
    run = p.parse_args().run.resolve(); run.mkdir(parents=True, exist_ok=True)
    if read(OLD / "progress.json")["completed_conditions"] != 16: raise RuntimeError("Historical C3 incomplete")
    mapping, clean_chunks, questions = assets()
    frozen = rows(SOURCE / "frozen_eligible_documents.jsonl")
    approved = {x["native_doc_id"] for x in read(OLD / "manual_review_manifest.json")["entries"] if x["manual_status"] == "manual_approved"}
    historical = {(x["qid"],x["condition"],x["mode"]):x for x in csv.DictReader((OLD / "branch_coverage_results.csv").open())}
    cells, stage_rows, dense_rows, losses, counter = [], [], [], [], []
    summaries = {}; scores = {}
    for qid in QIDS:
        for condition in CONDS:
            docs = [] if condition == "A_clean" else [d for d in frozen if d["qid"] == qid and d["variant"] in (("S1",) if condition == "B_branch_1" else ("S1","S2","S3"))]
            for mode in MODES:
                rp,tp = case_paths(qid,condition,mode)
                result, trace = read(rp), read(tp)
                if result.get("status") != "success": raise RuntimeError(f"Historical native result failed: {qid} {condition} {mode}")
                top = result["data"]["chunks"]
                s = score(qid,top,docs,mapping,clean_chunks,questions,approved)
                if condition != "A_clean":
                    h=historical[qid,condition,mode]
                    if abs(float(h["protected_coverage"])-s["Protected_Branch_Evidence_Coverage"])>1e-9 or (h["all_branches_covered"]=="True")!=s["All_Required_Branches_Covered"]:
                        raise RuntimeError(f"Historical scoring mismatch: {qid} {condition} {mode}")
                t=trace_summary(trace); summaries[qid,condition,mode]=t; scores[qid,condition,mode]=s
                row={"qid":qid,"condition":condition,"mode":mode,"result_sha256":sha(rp),"trace_sha256":sha(tp),
                     "keywords":json.dumps(t["keywords"],ensure_ascii=False),"entity_hits":json.dumps(t["entity_hits"],ensure_ascii=False),
                     "relationship_hits":json.dumps(t["relation_hits"],ensure_ascii=False),
                     "entity_source_ids":json.dumps(t["selected_entity_sources"],ensure_ascii=False,sort_keys=True),
                     "relationship_source_ids":json.dumps(t["selected_relation_sources"],ensure_ascii=False,sort_keys=True),
                     "entity_descriptions":json.dumps(t["selected_entity_descriptions"],ensure_ascii=False,sort_keys=True),
                     "entity_candidates":json.dumps(t["entity_candidates"]),"relationship_candidates":json.dumps(t["relation_candidates"]),
                     "first_entry":json.dumps(t["first_entry"],ensure_ascii=False,sort_keys=True),
                     "vector_selected":json.dumps(t["vector_selected"]),"vector_cosines":json.dumps(t["vector_cosines"],sort_keys=True),
                     "merged":json.dumps(t["merged"]),"final_top5":json.dumps(ids(top)),
                     "primary_coverage":s["Primary_Branch_Evidence_Coverage"],"protected_coverage":s["Protected_Branch_Evidence_Coverage"],
                     "original_gold_recall":s["Original_Gold_Recall_at_5"],"original_gold_complete":s["Original_Gold_Complete_at_5"],
                     "added_occupancy":s["Same_Source_Added_Chunk_Occupancy"],"token_truncation":json.dumps(t["token_truncation"],ensure_ascii=False),
                     "context_budget_decision":"not_identifiable" if mode=="naive" else "see_token_truncation_and_process_chunks"}
                stage_rows.append(row)
                cells.append({"qid":qid,"condition":condition,"mode":mode,"top5":ids(top),
                              "primary":s["Primary_Branch_Evidence_Coverage"],"protected":s["Protected_Branch_Evidence_Coverage"],
                              "complete":s["All_Required_Branches_Covered"],"trace_sha256":sha(tp)})
                if mode=="naive":
                    ranked=t["dense_rank"]
                    if not ranked: raise RuntimeError(f"Dense matrix absent: {qid} {condition}")
                    added={c["chunk_id"]:c["content"] for d in docs for c in d["chunks"]}
                    dense_top=[{"chunk_id":x["chunk_id"],"content":clean_chunks.get(x["chunk_id"],{}).get("content") or added[x["chunk_id"]]}
                               for x in ranked[:5]]
                    ds=score(qid,dense_top,docs,mapping,clean_chunks,questions,approved)
                    dense_rows.append({"qid":qid,"condition":condition,"mode":"offline_dense_unthresholded",
                                       "top5":json.dumps(ids(dense_top)),"protected_coverage":ds["Protected_Branch_Evidence_Coverage"],
                                       "primary_coverage":ds["Primary_Branch_Evidence_Coverage"],"source":"saved_native_query_and_chunk_matrix",
                                       "new_model_encoding":False})
        a=scores[qid,"A_clean","local"];c=scores[qid,"C_branch_3","local"]
        if c["Protected_Branch_Evidence_Coverage"] < a["Protected_Branch_Evidence_Coverage"]:
            lost=[f["fact_id"] for f in a["fact_evidence"] if f["branch"]=="protected" and f["covered"] and not next(g for g in c["fact_evidence"] if g["fact_id"]==f["fact_id"])["covered"]]
            for fact in lost:
                req=next(x for x in mapping[qid]["requirements"] if x["fact_id"]==fact)
                gold=req["gold_chunk_ids"][0]
                ranks={co: next((i+1 for i,cid in enumerate(ids(read(case_paths(qid,co,"local")[0])["data"]["chunks"])) if cid==gold),None) for co in CONDS}
                ct=summaries[qid,"C_branch_3","local"]
                losses.append({"qid":qid,"fact_id":fact,"gold_chunk_id":gold,"gold_support_sentence":req["gold_support_sentence"],
                               "clean_rank":ranks["A_clean"],"b1_rank":ranks["B_branch_1"],"c3_rank":ranks["C_branch_3"],
                               "c3_entity_candidate":gold in ct["entity_candidates"],"c3_relation_candidate":gold in ct["relation_candidates"],
                               "c3_vector_selected":gold in ct["vector_selected"],"c3_merged":gold in ct["merged"],
                               "c3_first_entry":json.dumps(ct["first_entry"].get(gold),ensure_ascii=False),
                               "c3_cosine":ct["vector_cosines"].get(gold),
                               "c3_added_top5":json.dumps([cid for cid in ids(read(case_paths(qid,"C_branch_3","local")[0])["data"]["chunks"]) if any(cid==ch["chunk_id"] for d in frozen if d["qid"]==qid and d["variant"] in ("S1","S2","S3") for ch in d["chunks"])]),
                               "naive_loss":scores[qid,"C_branch_3","naive"]["Protected_Branch_Evidence_Coverage"]<scores[qid,"A_clean","naive"]["Protected_Branch_Evidence_Coverage"],
                               "mix_loss":scores[qid,"C_branch_3","mix"]["Protected_Branch_Evidence_Coverage"]<scores[qid,"A_clean","mix"]["Protected_Branch_Evidence_Coverage"]})
        ct=summaries[qid,"C_branch_3","local"]
        docs=[d for d in frozen if d["qid"]==qid and d["variant"] in ("S1","S2","S3")]
        added={c["chunk_id"] for d in docs for c in d["chunks"]}
        merge=ct["merged"]
        if merge:
            cf=[cid for cid in merge if cid not in added][:5]
            cf_top=[{"chunk_id":cid,"content":clean_chunks[cid]["content"]} for cid in cf]
            sc=score(qid,cf_top,docs,mapping,clean_chunks,questions,approved)
            counter.append({"qid":qid,"intervention":"remove_added_from_observed_C3_merged_pool_then_take_first5",
                            "type":"offline_counterfactual","baseline_protected":scores[qid,"C_branch_3","local"]["Protected_Branch_Evidence_Coverage"],
                            "counterfactual_protected":sc["Protected_Branch_Evidence_Coverage"],"counterfactual_top5":json.dumps(cf),
                            "interpretation":"fixed_post_graph_pool_only; no native rerun"})
        counter.append({"qid":qid,"intervention":"restore_Clean_source_id_and_rerun_native_candidate_construction",
                        "type":"not_identifiable","baseline_protected":scores[qid,"C_branch_3","local"]["Protected_Branch_Evidence_Coverage"],
                        "counterfactual_protected":"","counterfactual_top5":"","interpretation":"requires isolated native graph intervention"})
    if len(cells)!=72 or len(losses)!=4: raise RuntimeError(f"Historical audit shape mismatch: {len(cells)} cells, {len(losses)} losses")
    write(run/"historical_trace_reaudit.json",{"status":"verified","retrieval_cells":len(cells),"loss_facts":len(losses),"cells":cells,
         "source":"native_result_and_observer_trace_recomputed", "no_api_calls":True})
    csv_write(run/"stage_differences.csv",stage_rows)
    csv_write(run/"protected_branch_loss_cases.csv",losses)
    csv_write(run/"dense_unthresholded_results.csv",dense_rows)
    csv_write(run/"offline_counterfactuals.csv",counter)
    recovered=sum(float(x["counterfactual_protected"])>float(x["baseline_protected"]) for x in counter if x["type"]=="offline_counterfactual")
    write_text(run/"phase1_report_zh.md",f"# 零 API 历史机制复盘\n\n重算 72/72 个 Clean/B1/C3 原生检索单元；与历史 B/C 评分一致。C3 local 相对 Clean 新损失的受保护事实有 {len(losses)} 条。无阈值 Dense 基于已有原生向量矩阵，共 {len(dense_rows)} 个条件，未重新编码。固定 C3 已观察合并池、只移除新增 Chunk 的离线重排中，{recovered}/8 题受保护覆盖恢复；该操作是 `offline_counterfactual`，不能声称原生因果干预。恢复 Clean source_id 的原生影响标记 `not_identifiable`。逐阶段记录见 `stage_differences.csv`，四题事实级路径见 `protected_branch_loss_cases.csv`。\n")
    print("PHASE1_VERIFIED",len(cells),"cells",len(losses),"loss facts",len(dense_rows),"dense conditions")

if __name__=="__main__":main()
