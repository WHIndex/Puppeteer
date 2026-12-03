#!/usr/bin/env python3
"""Audit dependency on one frozen, shared relation in each verified Gold chain.

`RELATION_NECESSARY` means necessary in the two audited Gold documents and
annotated chain. It does not assert that no other path exists in the full KB.
"""
from __future__ import annotations

import argparse
import collections
import csv
import hashlib
import json
import unicodedata
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
SOURCE = ROOT / "runs/20261121_161900_hipporag2_shared_relation_influence"

# Direct inspection of the only lexical co-occurrence in all 52 frozen C0
# passages: "Americans" describes interviewees, not the director's nationality.
DIRECT_COOCCURRENCE_FALSE_POSITIVES = {
    "678745f80bda11eba7f7acde48001122":
        "The film passage says four Americans were interviewed; this does not state Steven Okazaki's citizenship."
}


def norm(value: str) -> str:
    return " ".join(unicodedata.normalize("NFKC", value).casefold().split())


def rows(path: Path) -> list[dict[str, str]]:
    with path.open(newline="") as handle:
        return list(csv.DictReader(handle))


def sha(text: str) -> str:
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def main(out: Path) -> dict:
    out.mkdir(parents=True, exist_ok=True)
    verified = {g["relation_id"]: g for g in rows(SOURCE / "verified_shared_relation_groups.csv")
                if g["audit_status"] == "VERIFIED_BENCHMARK_CHAIN"}
    qa_rows = [q for q in rows(SOURCE / "qa_chain_structures.csv") if q["relation_id"] in verified]
    if len(verified) != 21 or len(qa_rows) != 52:
        raise ValueError(f"Expected frozen 21 groups / 52 QA; got {len(verified)} / {len(qa_rows)}")
    result = []
    for qa in qa_rows:
        ds, rid, qid = qa["dataset"], qa["relation_id"], qa["qid"]
        chain = json.loads(qa["full_chain_evidence_json"])
        ordered = sorted(chain, key=lambda x: int(x["hop"]))
        shared = [e for e in ordered if e["relation_id"] == rid]
        if len(shared) != 1 or len(ordered) != int(qa["path_length"]):
            raise ValueError(f"Malformed frozen chain: {rid}/{qid}")
        if any(norm(a["object"]) != norm(b["subject"]) for a, b in zip(ordered, ordered[1:])):
            raise ValueError(f"Broken edge binding: {rid}/{qid}")
        if norm(ordered[0]["subject"]) != norm(qa["start_entity"]) or norm(ordered[-1]["object"]) != norm(qa["gold_answer"]):
            raise ValueError(f"Start/answer does not match frozen chain: {rid}/{qid}")
        if qa["audit_status"] != "FULL_CHAIN_SUPPORTED" or qa["gold_complete"] != "True":
            raise ValueError(f"Included QA lacks full reviewed chain: {rid}/{qid}")
        hop, path_length = int(qa["shared_hop"]), len(ordered)
        role = "TERMINAL_ANSWER_EDGE" if hop == path_length else "INTERMEDIATE_DEPENDENCY_EDGE"
        c0_path = SOURCE / "prompts" / ds / rid / qid / "C0.json"
        c0 = json.loads(c0_path.read_text())
        passages = c0["context_passages"]
        expected_docs = {e["doc_id"] for e in ordered}
        if set(c0["gold_doc_ids"]) != expected_docs or len(passages) != len(expected_docs):
            raise ValueError(f"C0 Gold documents do not match chain: {rid}/{qid}")
        # Co-occurrence is deliberately only a review trigger, not evidence of
        # a direct question-to-answer relation. One such trigger was reviewed.
        cooccur = [i for i, passage in enumerate(passages)
                   if norm(qa["start_entity"]) in norm(passage)
                   and norm(qa["gold_answer"]) in norm(passage)]
        if cooccur and qid not in DIRECT_COOCCURRENCE_FALSE_POSITIVES:
            dependency = "DEPENDENCY_UNCERTAIN"
            direct = "REVIEW_REQUIRED"
            note = "Start entity and answer co-occur in a Gold document; a direct bypass needs manual review."
        else:
            dependency = "RELATION_NECESSARY"
            direct = "NO_DIRECT_ANSWER_IN_AUDITED_GOLD"
            note = DIRECT_COOCCURRENCE_FALSE_POSITIVES.get(
                qid, "Removing the shared edge disconnects the audited start-to-answer chain; no direct-answer bypass found in frozen Gold documents.")
        if hop < path_length:
            bridge = "NO_COUNTERFACTUAL_DOWNSTREAM_BRIDGE_IN_FROZEN_GOLD"
            # A changed intermediate object is not itself the final answer.
            expected_answer = "UNDEFINED_WITHOUT_COUNTERFACTUAL_DOWNSTREAM_EVIDENCE"
        else:
            bridge = "NOT_REQUIRED_TERMINAL_EDGE"
            expected_answer = "COMPETING_OBJECT_IF_RELATION_ADOPTED"
        result.append(dict(
            dataset=ds, relation_id=rid, qid=qid, split_role=qa["split_role"],
            source_component=qa["source_component"], question=qa["question"],
            gold_answer=qa["gold_answer"], start_entity=qa["start_entity"],
            path_length=path_length, shared_hop=hop, shared_relation_role=role,
            shared_subject=shared[0]["subject"], shared_predicate=shared[0]["predicate"],
            shared_object=shared[0]["object"],
            predecessor_predicates_json=json.dumps([e["predicate"] for e in ordered[:hop-1]], ensure_ascii=False),
            successor_predicates_json=json.dumps([e["predicate"] for e in ordered[hop:]], ensure_ascii=False),
            predecessor_object=ordered[hop-2]["object"] if hop > 1 else "",
            successor_subject=ordered[hop]["subject"] if hop < path_length else "",
            chain_binding_status="EXACT_ENTITY_CHAIN", gold_chain_status=qa["audit_status"],
            dependency_label=dependency, dependency_scope="AUDITED_GOLD_DOCUMENTS_AND_ANNOTATED_CHAIN_ONLY",
            alternative_path_status="NONE_IDENTIFIED_IN_AUDITED_GOLD",
            direct_answer_status=direct, direct_answer_lexical_candidate=bool(cooccur),
            direct_answer_candidate_passage_indices_json=json.dumps(cooccur),
            counterfactual_bridge_status=bridge,
            expected_counterfactual_answer_status=expected_answer,
            gold_doc_ids_json=json.dumps(c0["gold_doc_ids"], ensure_ascii=False),
            gold_passage_sha256_json=json.dumps([sha(s) for s in passages]),
            relation_evidence_doc_id=shared[0]["doc_id"],
            relation_evidence_start=shared[0]["evidence_start"],
            relation_evidence_end=shared[0]["evidence_end"],
            relation_evidence_sha256=sha(shared[0]["evidence_text"]),
            c0_frozen_prompt_path=str(c0_path.relative_to(ROOT)),
            audit_note=note,
            audit_basis="FROZEN_FULL_CHAIN_REVIEW_PLUS_C0_GOLD_PASSAGE_COOCCURRENCE_CHECK",
        ))
    path = out / "relation_dependency_audit.csv"
    with path.open("w", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=list(result[0]))
        writer.writeheader()
        writer.writerows(result)
    summary = dict(
        verified_relation_groups=len(verified), reviewed_qas=len(result),
        dependency_labels=dict(collections.Counter(x["dependency_label"] for x in result)),
        relation_roles=dict(collections.Counter(x["shared_relation_role"] for x in result)),
        shared_hops=dict(collections.Counter(x["shared_hop"] for x in result)),
        path_lengths=dict(collections.Counter(x["path_length"] for x in result)),
        direct_answer_lexical_candidates=sum(x["direct_answer_lexical_candidate"] for x in result),
        direct_answer_excluded_after_review=len(DIRECT_COOCCURRENCE_FALSE_POSITIVES),
        interpretation="RELATION_NECESSARY is a graph-cut conclusion within the audited Gold documents; global KB alternatives were not searched.",
    )
    (out / "relation_dependency_summary.json").write_text(json.dumps(summary, ensure_ascii=False, indent=2) + "\n")
    return summary


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("out", type=Path)
    print(json.dumps(main(parser.parse_args().out.resolve()), ensure_ascii=False))
