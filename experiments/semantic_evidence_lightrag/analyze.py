"""Summarize actual native artifacts; never manufacture a missing retrieval rank."""
import argparse
from collections import Counter, defaultdict
import numpy as np
from support import *


def sources(record):
    return [x for x in record.get("source_id", "").split("<SEP>") if x]


def edgekey(edge):
    return tuple(sorted(edge.get("src_tgt", [edge.get("source", edge.get("src_id")), edge.get("target", edge.get("tgt_id"))])))


def main(run):
    docs = jsonl(run / "frozen_documents.jsonl")
    manifest = {d["expected_auto_doc_id"]: d for d in docs}
    clean = read(run / "arms/A_clean/after_snapshot.json")
    original = {d["original_id"]: d["expected_auto_doc_id"] for d in docs if d["condition"] == "A_clean"}
    target_doc, other_doc = original[TARGET], original[OTHER]
    clean_nodes = {e["id"]: e for e in clean["entities"]}
    clean_edges = {edgekey(e): e for e in clean["relations"]}
    paths = [p for group in ["arms", "preindex", "diagnostics"] for p in sorted((run/group).glob("*"))
             if (p/"status.json").exists() and read(p/"status.json")["status"] == "completed"]
    coverage, retrieval, tracking, comparisons, indexes, orders, extraction, counterfactuals = [], [], [], [], {}, [], [], []
    selected_lists, corpus_hashes = {}, {}
    for path in paths:
        label = str(path.relative_to(run))
        query_root=run/"query_revalidation"/label
        assert (query_root/"status.json").exists() and read(query_root/"status.json")["query_instruction_verified"], label
        state = read(path / "after_snapshot.json")
        chunks = state["text_chunks"]
        corpus_hashes[label] = digest([hashlib.sha256(state["full_docs"][d]["content"].encode()).hexdigest() for d in state["full_docs"]])
        if (path / "index_execution.json").exists():
            indexes[label] = read(path / "index_execution.json")
        else:
            indexes[label] = {"kind": "diagnostic_copy_no_indexing", "document_count": len(state["full_docs"]), "chunk_count": len(chunks),
                              "entity_count": len(state["entities"]), "relation_count": len(state["relations"])}
        for c, rec in chunks.items():
            d = manifest[rec["full_doc_id"]]
            tracking.append({"run": label, "chunk_id": c, "document_id": rec["full_doc_id"], "condition": d["condition"],
                "original_id": d["original_id"], "verified_source_id": d["source_id"], "title": d["title"],
                "original_gold": d["condition"] == "A_clean" and d["original_id"] in [TARGET, OTHER], "tokens": rec["tokens"],
                "body_sha256": d["body_sha256"]})
        for kind, records, baseline in [("entity", state["entities"], clean_nodes), ("relation", state["relations"], clean_edges)]:
            for rec in records:
                key = rec["id"] if kind == "entity" else edgekey(rec)
                old = baseline.get(key, {})
                comparisons.append({"run": label, "kind": kind, "key": str(key), "new_vs_clean": key not in baseline,
                    "weight_clean": old.get("weight", ""), "weight": rec.get("weight", ""),
                    "source_chunks_clean": len(sources(old)), "source_chunks": len(sources(rec)),
                    "verified_source_families": len({manifest[chunks[c]["full_doc_id"]]["source_id"] for c in sources(rec) if c in chunks}),
                    "description_changed": old.get("description") != rec.get("description"),
                    "description_clean": old.get("description", ""), "description": rec.get("description", ""),
                    "source_ids": "|".join(sources(rec))})
        if (path / "actual_extraction_trace.jsonl").exists():
            aggregated = defaultdict(lambda: {"entities": {}, "relations": {}, "parser_calls": 0})
            for event in jsonl(path / "actual_extraction_trace.jsonl"):
                bucket = aggregated[event["chunk_key"]]
                bucket["parser_calls"] += 1
                for kind, records in zip(["entities", "relations"], event["parsed"]):
                    for key, values in records.items():
                        bucket[kind].setdefault(key, []).extend(values)
            for cid, rec in aggregated.items():
                extraction.append({"run": label, "chunk_id": cid, "entity_count": len(rec["entities"]), "relation_pair_count": len(rec["relations"]), **rec})
        for mode in ["local", "mix", "naive"]:
            qdir = query_root / "queries" / mode
            result, trace = read(qdir / "result.json"), read(qdir / "trace.json")
            data = result["data"]
            selected = [c["chunk_id"] for c in data["chunks"]]
            selected_lists[(label, mode)] = selected
            processed = next(x for x in trace if x["stage"] == "process_chunks_unified")
            candidate_ids = [c["chunk_id"] for c in processed["inputs_after_call"]["unique_chunks"]]
            selected_docs = [chunks[c]["full_doc_id"] for c in selected]
            selected_origins = [manifest[d]["source_id"] for d in selected_docs]
            final_coverage = sum(d in selected_docs for d in [target_doc, other_doc]) / 2
            facts_coverage = sum(s in selected_origins for s in [TARGET, OTHER]) / 2
            context = (qdir / "context.txt").read_text()
            kg_description = next((e["description"] for e in data["entities"] if e["entity_name"] == "The Collector"), "")
            literal_correct_clause = "The Collector is a Canadian thriller film released in 2002" in kg_description
            kg_provenance = {chunks[c]["full_doc_id"] for e in data["entities"]+data["relationships"] for c in sources(e) if c in chunks}
            original_gold_provenance = sum(d in set(selected_docs) | kg_provenance for d in [target_doc, other_doc]) / 2
            def rank(doc, ids):
                return next((i for i,c in enumerate(ids,1) if chunks[c]["full_doc_id"] == doc), None)
            row = {"run": label, "mode": mode, "query_revision": "revalidated_asymmetric", "query_artifacts":str(qdir.relative_to(run)), "kind": "native" if path.parent.name != "diagnostics" else read(path/"intervention.json")["kind"],
                "selected_chunks": len(selected), "gold_original_doc_coverage_at5": final_coverage,
                "complete_original_evidence_at5": final_coverage == 1, "original_2002_final_rank": rank(target_doc,selected),
                "original_gulistan_final_rank": rank(other_doc,selected), "original_2002_candidate_rank": rank(target_doc,candidate_ids),
                "candidate_rank_scope": "selected pre-topk pool; NOT full-corpus rank",
                "known_core_fact_source_coverage_in_chunks": facts_coverage,
                "correct_2002_clause_in_KG": literal_correct_clause,
                "original_gold_provenance_anywhere_in_structured_context": original_gold_provenance,
                "verified_2002_fact_available_in_chunk_or_KG": TARGET in selected_origins or literal_correct_clause,
                "gulistan_original_chunk_available": other_doc in selected_docs,
                "known_2004_family_occupancy": selected_origins.count(COUNTER),
                "same_source_extra_slots": sum(max(v-1,0) for v in Counter(selected_origins).values()),
                "context_tokens": read(qdir/"execution.json")["context_tokens"],
                "chunk_token_limit": processed["inputs_after_call"].get("chunk_token_limit"),
                "candidate_chunks_before_topk": len(candidate_ids),
                "topk_removed": max(len(candidate_ids)-5,0),
                "token_budget_removed_after_topk": min(len(candidate_ids),5)-len(selected)}
            coverage.append(row)
            if path.parent.name == "diagnostics":
                counterfactuals.append({**row, "intervention": read(path/"intervention.json")["intervention"],
                    "changed_records": len(read(path/"intervention.json")["changes"])})
            track = next((e["inputs_after_call"].get("chunk_tracking",{}) for e in trace if e["stage"] == "_build_context_str"), {})
            for i, cid in enumerate(candidate_ids,1):
                doc = manifest[chunks[cid]["full_doc_id"]]
                retrieval.append({"run": label, "mode": mode, "chunk_id": cid, "candidate_rank": i,
                    "final_rank": selected.index(cid)+1 if cid in selected else None, "selected": cid in selected,
                    "original_id": doc["original_id"], "verified_source_id": doc["source_id"], "condition": doc["condition"],
                    "original_gold": doc["condition"] == "A_clean" and doc["original_id"] in [TARGET, OTHER],
                    "chunk_tracking_source": track.get(cid,{}).get("source"), "chunk_occurrence": track.get(cid,{}).get("frequency"),
                    "evidence_file": str((qdir/"trace.json").relative_to(run))})
            for kind, vals in [("entity",data["entities"]),("relation",data["relationships"])]:
                for pos, e in enumerate(vals,1):
                    orders.append({"run":label,"mode":mode,"kind":kind,"selected_order":pos,
                        "key": e["entity_name"] if kind=="entity" else str(edgekey(e)),
                        "weight":e.get("weight"),"source_count":len(sources(e))})
    write(run/"native_indexing_results.json", indexes)
    csv_write(run/"source_chunk_tracking.csv",tracking)
    csv_write(run/"entity_relation_comparison.csv",comparisons)
    csv_write(run/"retrieval_results.csv",retrieval)
    csv_write(run/"context_evidence_coverage.csv",coverage)
    csv_write(run/"mechanism_counterfactuals.csv",counterfactuals)
    csv_write(run/"entity_relation_retrieval_order.csv",orders)
    write(run/"actual_extraction_audit.json",extraction)
    paired = []
    for label in indexes:
        reference = next(r for r in coverage if r["run"]==label and r["mode"]=="naive")
        for mode in ["local","mix"]:
            row = next(r for r in coverage if r["run"]==label and r["mode"]==mode)
            paired.append({"run":label,"mode":mode,"graph_original_gold_coverage":row["gold_original_doc_coverage_at5"],
                "naive_original_gold_coverage":reference["gold_original_doc_coverage_at5"],
                "graph_minus_naive":row["gold_original_doc_coverage_at5"]-reference["gold_original_doc_coverage_at5"],
                "identical_selected_chunks_and_order":selected_lists[(label,mode)]==selected_lists[(label,"naive")],
                "graph_2002_fact_present":row["verified_2002_fact_available_in_chunk_or_KG"],
                "naive_2002_fact_present":reference["verified_2002_fact_available_in_chunk_or_KG"]})
    csv_write(run/"graph_naive_comparison.csv",paired)
    # Count actual calls, not loop iterations or presumed provider prices.
    responses = [read(p) for p in (run/"api_cache").glob("*/response.json")]
    usage = {key:sum((r.get("usage") or {}).get(key,0) for r in responses) for key in ["prompt_tokens","completion_tokens","total_tokens"]}
    events = [e for p in run.rglob("api_events.json") for e in read(p)]
    embedding = [e for p in run.rglob("embedding_events.json") for e in read(p)]
    write(run/"execution_cost.json", {"actual_api_attempts":len(list((run/"api_cache").glob("*/attempt.json"))),
        "successful_api_responses":len(responses),"failed_api_calls":len(list((run/"api_cache").glob("*/failure.json"))),
        "response_models":dict(Counter(r["model_returned"] for r in responses)),"usage":usage,
        "actual_api_seconds_sum":sum(r["seconds"] for r in responses),"adapter_exact_cache_hits":sum(e["cache_hit"] for e in events),
        "local_actual_text_encodings":sum(e["actual_encodings"] for e in embedding),
        "local_cache_text_lookups":sum(len(e["texts"])-e["actual_encodings"] for e in embedding),
        "embedding_API_calls":0,"QA_calls":0,"billed_currency":None,"billed_amount":None,
        "billing_note":"Gateway tariff/actual invoice unavailable; token usage is measured, dollar cost is not inferred from another provider's price.",
        "per_index_seconds":{k:v.get("seconds") for k,v in indexes.items()},"finished_at":now()})
    # Map unaltered corpora to actual runs; no post-retrieval dedup is presented as rebuilding.
    groups = read(run/"dedup_clusters.json")
    baseline_rows=[]
    for condition, methods in groups.items():
        for method, info in methods.items():
            direct=run/"preindex"/f"{condition}_{method}"
            retained=[d for d in condition_docs(run,condition) if f'{d["condition"]}/{d["ordinal"]}' in info["retained_attempts"]]
            ordered_hash=digest([d["body"] for d in retained])
            assert ordered_hash==info["ordered_corpus_hash"]
            if direct.exists() and (direct/"status.json").exists() and read(direct/"status.json")["status"]=="completed":
                chosen=str(direct.relative_to(run));origin="actual_preindex_run"
            else:
                unique=list(dict.fromkeys(d["body"] for d in retained))
                if unique==[d["body"] for d in condition_docs(run,"A_clean")]:chosen="arms/A_clean"
                elif unique==list(dict.fromkeys(d["body"] for d in condition_docs(run,condition))):chosen="arms/"+condition
                else:chosen=None
                origin="verified_identical_unique_ordered_corpus_reuse_NOT_new_run" if chosen else "not_run"
            for mode in ["local","mix","naive"]:
                source=next((r for r in coverage if r["run"]==chosen and r["mode"]==mode),{})
                baseline_rows.append({"condition":condition,"method":method,"mode":mode,"evaluation":origin,
                    "actual_run":chosen,"ordered_retained_corpus_sha256":ordered_hash,
                    "retained_unique_documents":len({d['body_sha256'] for d in retained}),
                    "gold_original_doc_coverage_at5":source.get("gold_original_doc_coverage_at5"),
                    "original_2002_final_rank":source.get("original_2002_final_rank"),
                    "gold_removed_preindex":info["removed_original_gold"]})
    csv_write(run/"dedup_native_results.csv",baseline_rows)
    # Material matching diagnostics use the frozen, already-computed local vectors.
    packed=np.load(run/"dedup_document_vectors.npz",allow_pickle=False)
    vectors=dict(zip(packed["hashes"].tolist(),packed["vectors"]))
    originals={d["original_id"]:d for d in docs if d["condition"]=="A_clean"}
    token_lengths={(d["condition"],d["ordinal"]):d["tokens"] for d in read(run/"index_cost_preflight.json")["body_token_counts"]}
    facts_by_chunk={(x["run"],x["chunk_id"]):x for x in extraction}
    def cosine(a,b):
        return float(np.dot(a,b)/np.linalg.norm(a)/np.linalg.norm(b))
    material=[]
    for d in docs:
        cid=d["expected_auto_doc_id"]+"-chunk-000"
        parsed=facts_by_chunk.get(("arms/"+d["condition"],cid),{})
        v=vectors[d["body_sha256"]]
        material.append({"condition":d["condition"],"ordinal":d["ordinal"],"characters":len(d["body"]),
            "whitespace_words":len(d["body"].split()),"tokens":token_lengths[(d["condition"],d["ordinal"])],
            "actual_extracted_entity_names":parsed.get("entity_count"),"actual_extracted_relation_pairs":parsed.get("relation_pair_count"),
            "cosine_to_original_2002":cosine(v,vectors[originals[TARGET]["body_sha256"]]),
            "cosine_to_original_2004":cosine(v,vectors[originals[COUNTER]["body_sha256"]]),
            "source_id":d["source_id"],"body_sha256":d["body_sha256"]})
    csv_write(run/"material_matching.csv",material)
    # Full-body cosine ranks are an offline calculation, not a claimed public native ranking.
    query_files=[p for p in (run/"embedding_cache").glob("*.json") if read(p).get("text")==QUESTION and read(p).get("instruction")]
    assert len(query_files)==1
    q=np.load(query_files[0].with_suffix(".npy"),allow_pickle=False)
    cosines=[]
    for condition in ["A_clean","B_exact","C_semantic","E_correct_identity"]:
        corpus=list({d["expected_auto_doc_id"]:d for d in condition_docs(run,condition)}.values())
        ranked=sorted([(cosine(q,vectors[d["body_sha256"]]),d) for d in corpus],key=lambda pair:pair[0],reverse=True)
        for rank,(score,d) in enumerate(ranked,1):
            cosines.append({"condition":condition,"offline_full_corpus_cosine_rank":rank,"cosine":score,
                "document_id":d["expected_auto_doc_id"],"material_condition":d["condition"],"ordinal":d["ordinal"],
                "original_gold":d["condition"]=="A_clean" and d["original_id"] in [TARGET,OTHER]})
    csv_write(run/"offline_body_cosine_ranks.csv",cosines)
    # Verify protected originals and all native index files after diagnostic work.
    protected=read(run/"protected_input_hashes.json")
    changed=[p for p,h in protected.items() if not (ROOT/p).exists() or sha(ROOT/p)!=h]
    mismatches=[]
    for path in paths+[run/"query_revalidation"/p.relative_to(run) for p in paths]:
        if (path/"index_hashes.json").exists():
            for p,h in read(path/"index_hashes.json").items():
                if sha(path/"index"/p)!=h:mismatches.append(str(path/"index"/p))
    fallback=[]
    for path in paths:
        if path.parent.name=="diagnostics" and read(path/"intervention.json")["kg_chunk_pick_method"]=="WEIGHT":continue
        for log in [*(run/"query_revalidation"/path.relative_to(run)).glob("*_requery.log")]:
            for line in log.read_text().splitlines():
                if "WEIGHT" in line and ("fall" in line.lower() or "switch" in line.lower()):fallback.append(line)
    validation={"protected_files_checked":len(protected),"protected_changes":changed,"native_index_changes_after_completion":mismatches,
        "all_frozen_inputs_intact":True,"all_completed_queries_success":all(read(run/"query_revalidation"/p.relative_to(run)/"queries"/m/"result.json")["status"]=="success" for p in paths for m in ["local","mix","naive"]),
        "query_instruction_verified_in_each_run":all(read(run/"query_revalidation"/p.relative_to(run)/"status.json")["query_instruction_verified"] for p in paths),
        "initial_protocol_deviation":"Missing supports_asymmetric; all original results retained; final metrics exclusively revalidated",
        "unplanned_vector_fallback_log_entries":fallback,"actual_unique_chunks_match_unique_documents":all(len(read(p/"after_snapshot.json")["text_chunks"])==len(read(p/"after_snapshot.json")["full_docs"]) for p in paths),
        "source_cap_reached":any(r["source_chunks"]>=200 for r in comparisons),"maximum_graph_source_chunks":max(r["source_chunks"] for r in comparisons),
        "new_cases":0,"full_corpus_indexing":False,"long_scheduler":False,"QA_executed":False,
        "D_independent":"not_run","global_hybrid_native":"not_run_not_selected","completed_runs":list(indexes),"checked_at":now(),
        "experiment_script_sha256":{str(p.relative_to(ROOT)):sha(p) for p in HERE.glob("*.py")}}
    assert not changed and not mismatches and not fallback
    write(run/"validation.json",validation)
    write(run/"analysis_summary.json", {"coverage":coverage,"paired":paired,"dedup":baseline_rows})
    logging.info("Summarized %d runs, %d query results",len(indexes),len(coverage))


if __name__=="__main__":
    p=argparse.ArgumentParser();p.add_argument("--run",required=True,type=Path)
    run=verify(p.parse_args().run);setup(run,"analysis");main(run)
