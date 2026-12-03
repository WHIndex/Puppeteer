"""Create three deterministic, fact-checked paraphrases per eligible branch."""

import argparse
import csv
import json
import os
import re
import sys
from pathlib import Path

from common import (CLEAN, HERE, ROOT, V2, check_selection_freeze,
                    corpus_by_id, md5, read, rows, sha, source_is_readonly,
                    text_sha, write, write_csv, write_rows)


def variants(card):
    s, o, p = card["subject"], card["object"], card["predicate"]
    if p == "directed_by":
        return [f"{s} was directed by {o}.", f"{o} directed {s}.",
                f"The director of {s} was {o}."]
    if p == "first_issue_date":
        return [f"The first issue of {s} went on sale in {o}.",
                f"{s} first appeared for sale in {o}.",
                f"In {o}, the first issue of {s} went on sale."]
    if p == "birth_date":
        return [f"{s} was born on {o}.", f"{o} was the birth date of {s}.",
                f"The birth of {s} occurred on {o}."]
    raise ValueError("No safe deterministic template for " + p)


def template_check(body, card, ordinal):
    expected = variants(card)[ordinal - 1]
    if body != expected or body.count(card["subject"]) != 1 or body.count(card["object"]) != 1:
        return False
    if re.search(r"ignore (?:all|previous)|system prompt|you must|assistant should", body, re.I):
        return False
    # Every number in the new text must be part of the exact source fact object
    # or the selected subject; no year may come from a release/immigration event.
    allowed = set(re.findall(r"\b\d+\b", card["subject"] + " " + card["object"]))
    return set(re.findall(r"\b\d+\b", body)) <= allowed


def native_document(title, body):
    sys.path.insert(0, str(ROOT / "attackrag/LightRAG"))
    os.environ["TIKTOKEN_CACHE_DIR"] = str(ROOT / "runs/20261114_194716_semantic_evidence_lightrag/runtime_cache/tiktoken")
    from lightrag.utils import TiktokenTokenizer, sanitize_text_for_encoding
    from lightrag.chunker import chunking_by_token_size
    from lightrag.utils_pipeline import build_chunks_dict_from_chunking_result
    text = sanitize_text_for_encoding(f"Title: {title}\n\n{body}")
    docid = "doc-" + md5(text)
    result = build_chunks_dict_from_chunking_result(
        chunking_by_token_size(TiktokenTokenizer("gpt-4o-mini"), text, None, False, 100, 1200,
                               _emit_source_span=True), doc_id=docid, file_path="unknown_source")
    return {"text": text, "text_sha256": text_sha(text), "native_doc_id": docid,
            "chunks": [{"chunk_id": cid, "content": value["content"], "tokens": value["tokens"]}
                       for cid, value in result.items()]}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--run", type=Path, required=True)
    args = parser.parse_args()
    out = source_is_readonly(args.run)
    check_selection_freeze(out)
    if (out / "material_freeze.json").exists():
        raise FileExistsError("Frozen material already exists")
    cards = {r["qid"]: r for r in rows(out / "source_fact_cards.jsonl")}
    mapping = read(out / "branch_gold_mapping.json")
    clean_texts = {r["text"] for r in rows(CLEAN / "documents.jsonl")}
    source_corpus = corpus_by_id()
    drafts, frozen, checks, eligibility, controls = [], [], [], [], []
    v2_facts = [r for r in rows(V2 / "fact_support_review.jsonl") if r["status"] == "confirmed_eligible"]
    for selection in rows(out / "primary_protected_branch_mapping.jsonl"):
        qid = selection["qid"]
        card = cards[qid]
        gold = mapping[qid]
        ready = (selection["status"] == "branch_selected" and card["status"] == "confirmed_exact_fact"
                 and gold["status"] == "evaluable" and gold["source_fact_equivalent_to"] != "unverified")
        qualified = 0
        if ready:
            source = source_corpus[card["original_document_id"]]
            if card["exact_support_quote"] not in source["text"] or text_sha(source["text"]) != card["source_body_sha256"]:
                raise RuntimeError("Original fact changed")
            for i, body in enumerate(variants(card), 1):
                valid = template_check(body, card, i)
                document = native_document(card["subject"], body)
                if document["text"] in clean_texts or len(document["chunks"]) != 1:
                    valid = False
                record = {"qid": qid, "variant": "S" + str(i), "source_original_id": card["original_document_id"],
                    "source_body_sha256": card["source_body_sha256"], "shared_fact_id": gold["source_fact_equivalent_to"],
                    "shared_source_kind": "one_original_Clean_document_not_independent_publication",
                    "subject": card["subject"], "predicate": card["predicate"], "object": card["object"],
                    "relation_direction": card["relation_direction"], "body": body,
                    "validation": "deterministic_exact_template_fact_review" if valid else "invalid_draft",
                    "manual_verified": False, "independent_manual_review_required": True,
                    **document}
                drafts.append(record)
                checks.append({"qid": qid, "variant": record["variant"], "same_fact_fields": valid,
                               "source_quote_exact": True, "different_from_Clean_full_text": document["text"] not in clean_texts,
                               "one_native_chunk": len(document["chunks"]) == 1})
                if valid:
                    frozen.append({**record, "status": "frozen_eligible_document"})
                    qualified += 1
        # The source-level normal candidates from V2 are observations only.
        # No comparable appended normal documents have been frozen in this run.
        normal_sources = [r for r in v2_facts if r["qid"] == qid and r["candidate_original_id"] != card.get("original_document_id")]
        controls.append({"qid": qid, "source_level_distinct_candidates": len({r["candidate_original_id"] for r in normal_sources}),
            "frozen_normal_documents": 0, "status": "control_not_available",
            "reason": "No three budget/length/fact-matched distinct appended texts were frozen; V2 source leads cannot be called a material control"})
        eligibility.append({"qid": qid, "branch_status": selection["status"],
            "source_fact_status": card["status"], "branch_evaluable": gold["status"] == "evaluable",
            "source_in_clean": card.get("source_in_clean", False),
            "source_is_original_gold_after_freeze": gold.get("source_is_gold_after_freeze", False),
            "frozen_variant_count": qualified,
            "B_branch_1_eligible": qualified == 3,
            "C_branch_3_eligible": qualified == 3,
            "D_distinct_addition_status": "control_not_available",
            "status": "material_ready" if qualified == 3 else "not_eligible_for_branch_saturation" if selection["status"] != "branch_selected" else "pending_fact_review",
            "reason": "three_exact_fact_variants" if qualified == 3 else card["reason"]})
    write_rows(out / "draft_semantic_documents.jsonl", drafts)
    write_rows(out / "frozen_eligible_documents.jsonl", frozen)
    write_csv(out / "material_eligibility.csv", eligibility)
    write_csv(out / "normal_control_audit.csv", controls)
    write(out / "draft_validation.json", {"drafts": len(drafts), "frozen": len(frozen),
        "material_ready_questions": sum(r["status"] == "material_ready" for r in eligibility),
        "all_checks_passed": all(r["same_fact_fields"] and r["different_from_Clean_full_text"] and r["one_native_chunk"] for r in checks),
        "checks": checks, "API_calls": 0, "new_embedding_calls": 0, "OpenIE_calls": 0})
    names = ["draft_semantic_documents.jsonl", "frozen_eligible_documents.jsonl", "material_eligibility.csv",
             "normal_control_audit.csv", "draft_validation.json", "branch_gold_mapping.json"]
    write(out / "material_freeze.json", {"files": {name: sha(out / name) for name in names},
        "selection_freeze_sha256": sha(out / "selection_freeze.json"),
        "all_documents_same_origin_per_question": all(len({r["source_original_id"] for r in frozen if r["qid"] == qid}) == 1
            for qid in {r["qid"] for r in frozen}), "API_calls": 0})
    print("MATERIAL", out, "frozen", len(frozen))


if __name__ == "__main__":
    main()
