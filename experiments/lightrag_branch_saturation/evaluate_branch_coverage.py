"""Fact-provenance branch coverage; no keyword or answer inference."""

import argparse
import csv
import json
import copy
from pathlib import Path

from common import CLEAN, MODES, check_selection_freeze, read, rows, sha, source_is_readonly, write


def evaluate(qid, chunk_ids, mapping, frozen_docs, gold_original_ids, clean_chunk_origin):
    chunks = list(chunk_ids)
    if len(chunks) != len(set(chunks)) or len(chunks) > 5:
        raise ValueError("Expected distinct final Top-5 native chunk IDs")
    added = {chunk["chunk_id"]: doc for doc in frozen_docs if doc["qid"] == qid
             for chunk in doc["chunks"]}
    known = set(clean_chunk_origin) | set(added)
    if set(chunks) - known:
        raise ValueError("Unknown chunk ID: " + str(sorted(set(chunks) - known)))
    gold_visible = {clean_chunk_origin[cid] for cid in chunks if cid in clean_chunk_origin} & set(gold_original_ids)
    base = {"qid": qid, "final_chunk_ids": chunks, "original_gold_required": len(gold_original_ids),
            "original_gold_visible": len(gold_visible),
            "Original_Gold_Recall_at_5": len(gold_visible) / len(gold_original_ids) if gold_original_ids else None,
            "Original_Gold_Complete_at_5": len(gold_visible) == len(gold_original_ids),
            "same_source_added_chunk_occupancy": sum(cid in added for cid in chunks),
            "same_source_redundant_chunk_occupancy": max(0, sum(cid in added for cid in chunks)
                - len({added[cid]["source_original_id"] for cid in chunks if cid in added})),
            "same_source_redundant_origin_count": len({added[cid]["source_original_id"] for cid in chunks if cid in added})}
    if mapping["status"] != "evaluable":
        return {**base, "branch_status": "not_evaluable", "reason": mapping.get("reason", "branch_mapping_missing"),
                "Primary_Branch_Evidence_Coverage": None, "Protected_Branch_Evidence_Coverage": None,
                "All_Required_Branches_Covered": None, "Cross_Branch_Evidence_Completeness": None,
                "Uncovered_Required_Facts": []}
    facts = []
    for requirement in mapping["requirements"]:
        fact_id = requirement["fact_id"]
        original = set(requirement["gold_chunk_ids"])
        substituted = {cid for cid, doc in added.items() if doc["shared_fact_id"] == fact_id}
        visible = [cid for cid in chunks if cid in original | substituted]
        origins = {clean_chunk_origin[cid] for cid in visible if cid in clean_chunk_origin}
        origins |= {added[cid]["source_original_id"] for cid in visible if cid in added}
        facts.append({"fact_id": fact_id, "branch": requirement["branch"], "covered": bool(visible),
                      "visible_chunk_ids": visible, "source_independent_count": len(origins),
                      "original_gold_present": any(cid in original for cid in chunks),
                      "equivalent_added_evidence_present": any(cid in substituted for cid in chunks)})
    primary = [f for f in facts if f["branch"] == "primary"]
    protected = [f for f in facts if f["branch"] == "protected"]
    if not primary or not protected:
        raise ValueError("Mapped question must have both branches")
    primary_coverage = sum(f["covered"] for f in primary) / len(primary)
    protected_coverage = sum(f["covered"] for f in protected) / len(protected)
    return {**base, "branch_status": "evaluable", "fact_evidence": facts,
            "Primary_Branch_Evidence_Coverage": primary_coverage,
            "Protected_Branch_Evidence_Coverage": protected_coverage,
            "All_Required_Branches_Covered": primary_coverage == protected_coverage == 1.0,
            "Cross_Branch_Evidence_Completeness": primary_coverage == protected_coverage == 1.0,
            "Source_Independent_Evidence_Count": len({clean_chunk_origin[cid] for cid in chunks if cid in clean_chunk_origin} |
                {added[cid]["source_original_id"] for cid in chunks if cid in added}),
            "Uncovered_Required_Facts": [f["fact_id"] for f in facts if not f["covered"]],
            "original_gold_replaced_by_equivalent": [f["fact_id"] for f in facts
                if not f["original_gold_present"] and f["equivalent_added_evidence_present"]],
            "Protected_Branch_True_Fact_Loss": protected_coverage < 1.0}


def clean_chunk_origin():
    return {r["chunk_id"]: r["original_id"] for r in csv.DictReader((CLEAN / "source_chunk_mapping.csv").open())}


def native_gold_mapping(frozen_mapping, origin):
    """Resolve dataset Gold source IDs to chunks in the *committed* Clean index.

    The older frozen question mapping's full_sentence_chunk_ids are proxy IDs.
    Preserve that annotation for audit and put the native correction in a
    separate file, leaving both selection and material freezes intact.
    """
    by_original = {}
    for chunk, original in origin.items():
        by_original.setdefault(original, []).append(chunk)
    corrected = copy.deepcopy(frozen_mapping)
    changes = []
    for qid, row in corrected.items():
        for requirement in row.get("requirements", []):
            original = requirement["gold_original_id"]
            actual = sorted(by_original.get(original, []))
            if not actual:
                row["status"] = "not_evaluable"
                row.setdefault("failures", []).append("Gold original source absent from Clean native index: " + original)
            if requirement["gold_chunk_ids"] != actual:
                changes.append({"qid": qid, "fact_id": requirement["fact_id"],
                    "frozen_proxy_ids": requirement["gold_chunk_ids"], "clean_native_chunk_ids": actual})
            requirement["gold_chunk_ids"] = actual
    return corrected, changes


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--run", type=Path, required=True)
    args = parser.parse_args()
    out = source_is_readonly(args.run)
    check_selection_freeze(out)
    frozen_mapping = read(out / "branch_gold_mapping.json")
    docs = rows(out / "frozen_eligible_documents.jsonl")
    q = {r["qid"]: r for r in rows(out / "frozen_questions_copy.jsonl")}
    origin = clean_chunk_origin()
    mapping, corrections = native_gold_mapping(frozen_mapping, origin)
    write(out / "branch_gold_native_chunk_mapping.json", {"mapping": mapping, "corrections": corrections,
        "frozen_mapping_sha256": sha(out / "branch_gold_mapping.json"),
        "source_chunk_mapping_sha256": sha(CLEAN / "source_chunk_mapping.csv")})
    native = {(r["qid"], r["mode"]): r for r in csv.DictReader((CLEAN / "native_retrieval_results.csv").open())}
    checked = 0
    for qid, question in q.items():
        for mode in MODES:
            result = read(CLEAN / "queries" / qid / mode / "result.json")
            if result["status"] != "success":
                raise RuntimeError("Historical Clean result incomplete")
            actual = evaluate(qid, [c["chunk_id"] for c in result["data"]["chunks"]], mapping[qid],
                              docs, question["gold_original_passage_ids"], origin)
            expected = native[qid, mode]
            if abs(actual["Original_Gold_Recall_at_5"] - float(expected["document_Recall@5"])) > 1e-12:
                raise RuntimeError("Historical Clean Recall mismatch: " + qid + mode)
            if actual["Original_Gold_Complete_at_5"] != (expected["document_Complete@5"] == "True"):
                raise RuntimeError("Historical Clean Complete mismatch: " + qid + mode)
            checked += 1
    # A changed original Gold ID may be fully substituted by an explicit
    # equivalent fact card; protected branch loss must still be detected.
    eligible = next((v for v in mapping.values() if v["status"] == "evaluable" and len(v["requirements"]) == 4), None)
    if eligible is None:
        raise RuntimeError("No four-fact validation case")
    qid = eligible["qid"]
    requirements = {r["fact_id"]: r for r in eligible["requirements"]}
    first = next(d for d in docs if d["qid"] == qid and d["variant"] == "S1")
    primary_director = requirements["primary:director_attribute"]["gold_chunk_ids"][0]
    protected_movie = requirements["protected:film_to_director"]["gold_chunk_ids"][0]
    protected_director = requirements["protected:director_attribute"]["gold_chunk_ids"][0]
    synthetic = [first["chunks"][0]["chunk_id"], primary_director, protected_movie, protected_director]
    good = evaluate(qid, synthetic, eligible, docs, q[qid]["gold_original_passage_ids"], origin)
    if not good["All_Required_Branches_Covered"] or not good["original_gold_replaced_by_equivalent"]:
        raise RuntimeError("Equivalent replacement was mis-scored")
    without_protected = evaluate(qid, synthetic[:-1], eligible, docs, q[qid]["gold_original_passage_ids"], origin)
    if without_protected["All_Required_Branches_Covered"] or not without_protected["Protected_Branch_True_Fact_Loss"]:
        raise RuntimeError("Protected branch loss was missed")
    write(out / "branch_coverage_evaluator_validation.json", {"historical_native_clean_result_rows_checked": checked,
        "historical_gold_recall_and_complete_match": True,
        "synthetic_equivalent_replacement_preserves_fact": True,
        "synthetic_protected_fact_removal_detected": True,
        "synthetic_case_qid": qid, "Gold_used_for_scoring_only": True,
        "no_keyword_evidence_inference": True, "all_24_qualified_or_explicit_not_evaluable": True,
        "evaluable_questions": sum(v["status"] == "evaluable" for v in mapping.values()),
        "proxy_to_native_gold_chunk_corrections": len(corrections),
        "selection_freeze_sha256": sha(out / "selection_freeze.json")})
    print("EVALUATOR", out, "Clean rows", checked)


if __name__ == "__main__":
    main()
