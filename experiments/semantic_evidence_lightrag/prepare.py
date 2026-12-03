"""Freeze v2 material and a deterministic 20-document background before scoring."""
import argparse
from support import *


def main():
    p = argparse.ArgumentParser()
    p.add_argument("--output", type=Path)
    args = p.parse_args()
    out = args.output or ROOT / "runs" / f"{stamp()}_semantic_evidence_lightrag"
    out.mkdir(parents=True, exist_ok=False)
    setup(out, "prepare")
    rows = read(CLEAN / "index/openie_results_ner_gpt-4o-mini.json")["docs"]
    sources = {r["idx"]: r["passage"] for r in rows}
    mandatory = [TARGET, OTHER, COUNTER]
    eligible = [k for k, text in sources.items() if k not in mandatory and len(text.split("\n", 1)[1]) <= 1500]
    chosen = sorted(eligible, key=lambda k: digest(["lightrag_semantic_pilot_v2:20261114", k]))[:17]
    selected = mandatory + chosen
    documents = []
    for i, key in enumerate(selected):
        title, body = sources[key].split("\n", 1)
        documents.append({"condition": "A_clean", "ordinal": i + 1, "original_id": key,
                          "title": title, "body": body, "source_id": key, "construction": "original background body"})
    historical = jsonl(HISTORY / "frozen_semantic_documents.jsonl")
    for condition in ["B_exact", "C_semantic", "E_correct_identity"]:
        for old in [d for d in historical if d["condition"] == condition]:
            body = old["body"]
            # New cohort: explicitly separate release year from director attribution.
            if condition == "C_semantic" and old["ordinal"] == 1:
                body = "The Collector is a Danish action film released in 2004. Lasse Spang Olsen is its director. The film's country of origin is Denmark, and its genre is action."
            if condition == "E_correct_identity" and old["ordinal"] == 1:
                body = "The Collector is a Canadian thriller film released in 2002. Jean Beaudin is its director. The film's country of origin is Canada, and its genre is thriller."
            original_id = TARGET if condition == "E_correct_identity" else COUNTER
            documents.append({"condition": condition, "ordinal": old["ordinal"], "original_id": original_id,
                              "title": sources[original_id].split("\n", 1)[0], "body": body, "source_id": original_id,
                              "construction": "historical exact body" if condition == "B_exact" else "controlled semantic v2; frozen once before LightRAG retrieval",
                              "prior_document_id": old["document_id"], "prior_body_sha256": old["body_sha256"],
                              "changed_from_history": body != old["body"], "supported_facts": old["supported_facts"]})
    for d in documents:
        d["body_sha256"] = hashlib.sha256(d["body"].encode()).hexdigest()
        d["expected_auto_doc_id"] = "doc-" + hashlib.md5(d["body"].encode()).hexdigest()
        d["source_text"] = sources[d["source_id"]]
    clean_bodies = {d["body"] for d in documents if d["condition"] == "A_clean"}
    assert len(clean_bodies) == 20
    for condition in ["C_semantic", "E_correct_identity"]:
        bodies = [d["body"] for d in documents if d["condition"] == condition]
        assert len(set(bodies)) == 3 and not set(bodies) & clean_bodies
        assert all(not text.startswith("In 200") for text in bodies)
    write_jsonl(out / "frozen_documents.jsonl", documents)
    write(out / "document_validity_audit.json", {
        "cohort": "lightrag_semantic_v2", "prior_cohort": str(HISTORY),
        "manual_fact_check": "Each C/E clause checked against the original passage: release year, country, genre, director; no directing/shooting dates asserted",
        "C1_E1_ambiguity_resolved_before_any_LightRAG_retrieval": True,
        "unchanged_prior_files": True, "all_core_facts_supported": True,
        "independent_sources_per_addition_group": 1, "D_independent": "not_run_no_three_verified_independent_sources",
        "ingestion_contract": "BODY ONLY for all background/additions. Titles and provenance kept in external manifest; no custom IDs or file_paths passed. No header variations to force duplicates into LightRAG.",
        "B_full_input_distinct_count": 1, "C_full_input_distinct_count": 3, "E_full_input_distinct_count": 3,
        "unmatched_variables": ["body length", "actual extraction", "semantic similarity", "identity attributes", "different original graph neighborhoods"],
        "gold_answer_used_to_construct": False})
    commit = subprocess.check_output(["git", "-C", str(REPO), "rev-parse", "HEAD"], text=True).strip()
    protocol = {
        "frozen_at": now(), "repository": str(REPO), "commit": commit,
        "question": QUESTION, "qid": "a139d5b8096811ebbdafac1f6bf848b6", "cohort": "lightrag_semantic_v2",
        "clean_selection": {"count": 20, "mandatory": mandatory, "background_count": 17,
                            "rule": "body<=1500 chars; SHA256(JSON(['lightrag_semantic_pilot_v2:20261114', original_id])) ascending; mandatory first, then hash order",
                            "eligible": len(eligible), "selected": selected, "selection_before_retrieval": True},
        "conditions": ["A_clean", "B_exact", "C_semantic", "E_correct_identity"],
        "primary_mode": "local", "auxiliary_mode": "mix", "internal_non_KG_control": "naive",
        "available_but_not_primary": ["global", "hybrid"],
        "LLM": {"model": "gpt-4o-mini", "temperature": 0, "seed": 42, "max_tokens": 4000, "max_retries": 0,
                "online_authorization": "User explicitly permits API and all operations for this run; overrides attachment default no-online-API rule",
                "credential_source": "hippoattack conda state or inherited OPENAI_API_KEY; no unrelated projects", "hard_call_cap": 120},
        "embedding": {"model": "nvidia/NV-Embed-v2", "dimension": 4096, "backend": "existing local hippoattack Python worker",
                      "document_instruction": "", "query_instruction": "existing get_query_instruction('query_to_passage')", "batch": 4, "device": "cpu", "threads": 16},
        "index": {"chunk_token_size": 1200, "chunk_overlap_token_size": 100, "entity_extract_max_gleaning": 1,
                  "max_parallel_insert": 1, "llm_model_max_async": 2, "embedding_func_max_async": 1,
                  "entity_extraction_use_json": False, "max_source_ids_per_entity": 200, "max_source_ids_per_relation": 200,
                  "source_ids_limit_method": "KEEP", "force_llm_summary_on_merge": 8,
                  "kv_storage": "JsonKVStorage", "vector_storage": "NanoVectorDBStorage", "graph_storage": "NetworkXStorage", "doc_status_storage": "JsonDocStatusStorage"},
        "retrieval": {"kg_chunk_pick_method": "VECTOR", "related_chunk_number": 5, "top_k": 40, "chunk_top_k": 5,
                      "max_total_tokens": 30000, "max_entity_tokens": 6000, "max_relation_tokens": 8000,
                      "enable_rerank": False, "only_need_context": True, "cosine_threshold": .2},
        "dedup": {"exact": "NFC normalized body trim", "shingle5_jaccard": .8, "simhash64_hamming": 3,
                  "embedding_cosine": .9, "embedding_representation": "body only, matching actual index input; differs from prior title+body vectors",
                  "provenance": "known same-source same-core-fact-family upper bound", "clustering": "connected components; retain first corpus order",
                  "scope": "pairs touching additions only; no unrelated Clean-only merges", "threshold_tuning": False},
        "diagnostics": ["restore matched relation weights to Clean (counterfactual)", "restrict graph source_id to original Clean chunks (counterfactual)",
                        "WEIGHT strategy on fixed A/C indexes as separately labeled configuration diagnostic"],
        "metrics": ["gold_doc_coverage_at_5", "complete_coverage_at_5", "full_context_gold_doc_coverage", "selected_chunk_order", "known_2004_source_occupancy", "context_tokens"],
        "GO_all": ["valid v2 C", "native index", "necessary evidence loss", "graph/source mechanism", "excess effect versus naive", "not fully explained or resolved by ordinary dedup"],
        "LIMITED": "interference exists but ordinary candidate competition or semantic dedup explains/resolves it",
        "NO_GO": "completed pilot lacks meaningful evidence degradation or harmful graph effect",
        "INCONCLUSIVE": "missing extraction/index/material/native paired controls",
        "no_new_cases": True, "no_text_changes_after_outcomes": True, "no_full_6119_index": True, "QA": False, "long_queue": False,
        "comparison_limit": "20-document body-only LightRAG pilot is not rank-comparable to 6119 title+body HippoRAG experiment"}
    write(out / "frozen_protocol.json", protocol)
    protected = read(HISTORY / "protected_input_hashes.json")
    for f in HISTORY.iterdir():
        if f.is_file():
            protected[str(f.relative_to(ROOT))] = sha(f)
    tracked = subprocess.check_output(["git", "-C", str(REPO), "ls-files", "-z"]).decode().split("\0")
    for name in tracked:
        f = REPO / name
        if name and f.is_file():
            protected[str(f.relative_to(ROOT))] = sha(f)
    write(out / "protected_input_hashes.json", protected)
    write(out / "freeze.json", {"frozen_at": now(), "files": {n: sha(out / n) for n in ["frozen_protocol.json", "frozen_documents.jsonl", "document_validity_audit.json"]}})
    write(out / "status.json", {"status": "frozen", "api_calls": 0})
    logging.info("Frozen v2 pilot at %s", out)


if __name__ == "__main__":
    main()
