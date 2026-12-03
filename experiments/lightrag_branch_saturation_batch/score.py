"""Fact-level branch scoring from audited native chunk content and provenance."""
import csv
from pathlib import Path

from batch_common import CLEAN, SOURCE, native_docs, read, rows

class EvidenceIntegrityError(ValueError): pass

def assets():
    native = read(SOURCE / "branch_gold_native_chunk_mapping.json")
    from batch_common import sha
    if native["frozen_mapping_sha256"] != sha(SOURCE / "branch_gold_mapping.json") or native["source_chunk_mapping_sha256"] != sha(CLEAN / "source_chunk_mapping.csv"):
        raise EvidenceIntegrityError("Gold native ID correction provenance changed")
    clean_docs = rows(CLEAN / "documents.jsonl")
    chunks = {c["chunk_id"]: {"content": c["content"], "origin": d["original_id"]} for d in clean_docs for c in d["chunks"]}
    questions = {q["qid"]: q for q in rows(SOURCE / "frozen_questions_copy.jsonl")}
    return native["mapping"], chunks, questions

def score(qid, result_chunks, approved_docs=(), mapping=None, clean_chunks=None, questions=None,
          approved_doc_ids=frozenset()):
    if mapping is None: mapping, clean_chunks, questions = assets()
    row = mapping[qid]
    if row["status"] != "evaluable": raise EvidenceIntegrityError("Branch mapping not evaluable")
    if len(result_chunks) > 5 or len({c["chunk_id"] for c in result_chunks}) != len(result_chunks):
        raise EvidenceIntegrityError("Invalid native Top-5")
    added = {c["chunk_id"]: (d, c) for d in approved_docs for c in d["chunks"]}
    for requirement in row["requirements"]:
        if not requirement["gold_chunk_ids"] or any(cid not in clean_chunks or
            clean_chunks[cid]["origin"] != requirement["gold_original_id"] for cid in requirement["gold_chunk_ids"]):
            raise EvidenceIntegrityError("Gold native chunk ID mapping invalid")
    for d in approved_docs:
        if d["native_doc_id"] not in approved_doc_ids:
            raise EvidenceIntegrityError("Added document lacks manual approval")
        if d["qid"] != qid or d.get("shared_fact_id", "").startswith("protected:") or row["protected_anchor"].casefold() in d["text"].casefold():
            raise EvidenceIntegrityError("Added material contains Protected branch or wrong QID")
    visible = {}
    for index, c in enumerate(result_chunks, 1):
        cid = c["chunk_id"]
        expected = clean_chunks[cid]["content"] if cid in clean_chunks else added[cid][1]["content"] if cid in added else None
        if expected is None or c.get("content") != expected:
            raise EvidenceIntegrityError("Native result has unknown or changed Chunk content: " + cid)
        visible[cid] = index
    gold = questions[qid]["gold_original_passage_ids"]
    original_ids = {clean_chunks[cid]["origin"] for cid in visible if cid in clean_chunks}
    gold_visible = set(gold) & original_ids
    facts = []; evidence_origins = set()
    for requirement in row["requirements"]:
        matching_original = [cid for cid in requirement["gold_chunk_ids"] if cid in visible and
            requirement["gold_support_sentence"] in clean_chunks[cid]["content"]]
        matching_added = [cid for cid in visible if cid in added and
            added[cid][0]["shared_fact_id"] == requirement["fact_id"]]
        support = matching_original + matching_added
        origins = {clean_chunks[cid]["origin"] for cid in matching_original}
        origins.update(added[cid][0]["source_original_id"] for cid in matching_added)
        evidence_origins.update(origins)
        facts.append({"fact_id": requirement["fact_id"], "branch": requirement["branch"],
                      "covered": bool(support), "support_chunk_ids": support,
                      "source_independent_count": len(origins),
                      "equivalent_added_replaces_original": bool(matching_added and not matching_original)})
    primary = [f for f in facts if f["branch"] == "primary"]
    protected = [f for f in facts if f["branch"] == "protected"]
    p = sum(f["covered"] for f in primary) / len(primary)
    other = sum(f["covered"] for f in protected) / len(protected)
    seen_added = [cid for cid in visible if cid in added]
    added_origins = {added[cid][0]["source_original_id"] for cid in seen_added}
    return {"qid": qid, "Original_Gold_Recall_at_5": len(gold_visible)/len(gold),
        "Original_Gold_Complete_at_5": len(gold_visible) == len(gold),
        "original_gold_rank": {original: min((visible[cid] for cid in visible if cid in clean_chunks and clean_chunks[cid]["origin"] == original), default=None) for original in gold},
        "Primary_Branch_Evidence_Coverage": p, "Protected_Branch_Evidence_Coverage": other,
        "All_Required_Branches_Covered": p == other == 1.0,
        "Uncovered_Required_Facts": [f["fact_id"] for f in facts if not f["covered"]],
        "fact_evidence": facts, "Same_Source_Added_Chunk_Occupancy": len(seen_added),
        "Same_Source_Redundant_Occupancy": max(0, len(seen_added)-len(added_origins)),
        "Source_Independent_Evidence_Count": len(evidence_origins),
        "Gold_ID_replacement_without_fact_loss": [f["fact_id"] for f in facts if f["equivalent_added_replaces_original"]],
        "Protected_True_Fact_Loss": other < 1.0}
