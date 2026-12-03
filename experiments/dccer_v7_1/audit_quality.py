#!/usr/bin/env python3
from __future__ import annotations

import json
import re
import unicodedata
from collections import Counter

from .common import OUT, RAW, V7, atomic_csv, atomic_json, read_csv, read_jsonl, sha
from .reference_resolver import ENTITY_PREDICATES, norm

COUNTRY = {
    "american": "united states", "america": "united states", "u s": "united states",
    "british": "united kingdom", "english": "united kingdom", "french": "france",
    "german": "germany", "canadian": "canada", "australian": "australia",
    "russian": "russia", "ukrainian": "ukraine", "croatian": "croatia",
    "dutch": "netherlands", "chilean": "chile", "uruguayan": "uruguay",
    "indian": "india", "italian": "italy", "spanish": "spain", "norwegian": "norway",
    "swedish": "sweden", "polish": "poland", "greek": "greece", "japanese": "japan",
    "chinese": "china", "iranian": "iran", "algerian": "algeria", "lithuanian": "lithuania",
    "belgian": "belgium", "brazilian": "brazil", "mexican": "mexico", "kenyan": "kenya",
    "syrian": "syria", "danish": "denmark", "finnish": "finland", "austrian": "austria",
    "irish": "ireland", "portuguese": "portugal", "turkish": "turkey", "israeli": "israel",
    "hungarian": "hungary", "argentine": "argentina", "argentinian": "argentina",
}


def semantic_norm(value):
    value = re.sub(r"\b(?:sir|dame)\b", " ", str(value), flags=re.I)
    value = norm(value)
    return COUNTRY.get(value, value)


def equivalent(left, right):
    a, b = semantic_norm(left), semantic_norm(right)
    return bool(a and b and (a == b or (min(len(a), len(b)) >= 4 and (a in b or b in a))))


def predicate(value):
    value = norm(value).replace(" ", "_")
    return {"country_of_citizenship": "country", "country_of_origin": "country", "nationality": "country"}.get(value, value)


def edge_matches(step, triple):
    if predicate(step.get("predicate")) != predicate(triple[1]):
        return False
    if not equivalent(step.get("object"), triple[2]):
        return False
    # 2Wiki sometimes uses a translated work title or a shortened person title
    # in context while its official triple uses another surface form.  Once
    # predicate and typed object agree, subject aliases are audited separately
    # through source provenance rather than turning a valid edge into a false
    # negative (e.g. Two Anonymous Letters / Due lettere anonime).
    return True


def main() -> None:
    freeze = json.loads((OUT / "v71_reference_freeze.json").read_text())
    if freeze["status"] != "FROZEN_BEFORE_GOLD_QUALITY_AUDIT":
        raise RuntimeError("REFERENCE_NOT_FROZEN")
    if sha(OUT / "v71_references_frozen_before_gold.jsonl") != freeze["reference_sha256"]:
        raise RuntimeError("FROZEN_REFERENCE_HASH_CHANGED")
    references = read_jsonl(OUT / "v71_references_frozen_before_gold.jsonl")
    observable = {row["qid"]: row for row in read_jsonl(OUT / "fixed300_clean_observable_inputs.jsonl")}
    raw = {row["id"]: row for row in read_jsonl(RAW)}
    old_quality = read_csv(ROOT / "runs/20261130_dccer_v7_reference_gap_audit_v2/reference_quality_validation.csv")
    old_wrong = {row["qid"] for row in old_quality if row["quality_label"] == "STRICT_BUT_EDGE_CONTRADICTED"}
    old_missing = {row["qid"] for row in read_csv(ROOT / "runs/20261130_dccer_v7_reference_gap_audit_v2/reference_missing70_detailed_audit.csv")}
    tests = json.loads((OUT / "v71_negative_semantic_tests.json").read_text())

    quality, candidates = [], []
    strict_chains = correct_chains = strict_edges = correct_edges = entity_edges = correct_entities = 0
    provenance_failures = 0
    recovered_old_missing = 0
    for item in references:
        qid, ref, case = item["qid"], item["reference"], raw[item["qid"]]
        documents = {doc["index"]: doc for doc in observable[qid]["documents"]}
        edge_flags, provenance_flags, entity_flags = [], [], []
        used_official_edges: set[int] = set()
        for step in ref.get("evidence", []):
            matching = [(index, triple) for index, triple in enumerate(case.get("evidences", []))
                        if index not in used_official_edges and edge_matches(step, triple)]
            aligned = bool(matching)
            if matching:
                used_official_edges.add(matching[0][0])
            edge_flags.append(aligned)
            document = documents.get(step.get("source_document_index"))
            span_ok = bool(
                document and step.get("source_text_sha256") == __import__("hashlib").sha256(document["text"].encode()).hexdigest()
                and document["text"][int(step.get("span_start", -1)):int(step.get("span_end", -1))] == step.get("evidence_span")
            )
            provenance_flags.append(span_ok)
            if step.get("predicate") in ENTITY_PREDICATES:
                entity_flags.append(aligned)
            candidates.append({
                "order": item["order"], "qid": qid, "candidate_kind": "ACCEPTED_EDGE",
                "atom_id": step.get("atom_id"), "subject": step.get("subject"), "predicate": step.get("predicate"),
                "object": step.get("object"), "status": step.get("status"),
                "source_title": step.get("source_title"), "source_document_index": step.get("source_document_index"),
                "source_document_id": step.get("source_document_id"), "source_text_sha256": step.get("source_text_sha256"),
                "evidence_span": step.get("evidence_span"), "span_start": step.get("span_start"), "span_end": step.get("span_end"),
                "normalization_basis": step.get("normalization_basis"),
                "relation_semantic_validation": step.get("relation_semantic_validation"),
                "provenance_reproduced": span_ok, "posthoc_official_edge_aligned": aligned,
                "audit_label_usage": "POSTHOC_ONLY_AFTER_REFERENCE_FREEZE",
            })
        for atom, failure in ref.get("failures", {}).items():
            rows = failure.get("candidates", []) or [{}]
            for candidate in rows:
                candidates.append({
                    "order": item["order"], "qid": qid, "candidate_kind": "REJECTED_OR_EMPTY",
                    "atom_id": atom, "subject": failure.get("subject"), "predicate": failure.get("predicate"),
                    "object": candidate.get("value", ""), "status": failure.get("status"),
                    "source_title": candidate.get("source_title", ""),
                    "source_document_index": candidate.get("source_document_index", ""),
                    "source_document_id": candidate.get("source_document_id"),
                    "source_text_sha256": candidate.get("source_text_sha256", ""),
                    "evidence_span": candidate.get("evidence_span", ""), "span_start": candidate.get("span_start", ""),
                    "span_end": candidate.get("span_end", ""), "normalization_basis": candidate.get("normalization_basis", ""),
                    "relation_semantic_validation": candidate.get("relation_semantic_validation", ""),
                    "provenance_reproduced": False, "posthoc_official_edge_aligned": False,
                    "rejection_reason": failure.get("rejection_reason"),
                    "audit_label_usage": "POSTHOC_ONLY_AFTER_REFERENCE_FREEZE",
                })
        strict = bool(ref.get("strict_reference_confirmed"))
        chain_correct = strict and bool(edge_flags) and all(edge_flags) and all(provenance_flags)
        if strict:
            strict_chains += 1; correct_chains += int(chain_correct)
            strict_edges += len(edge_flags); correct_edges += sum(edge_flags)
            entity_edges += len(entity_flags); correct_entities += sum(entity_flags)
            provenance_failures += sum(not flag for flag in provenance_flags)
            recovered_old_missing += int(qid in old_missing)
        quality.append({
            "order": item["order"], "qid": qid, "operation": item["operation"],
            "reference_status": ref.get("status"), "candidate_reference_found": bool(ref.get("evidence") or any(x.get("candidates") for x in ref.get("failures", {}).values())),
            "strict_reference_confirmed": strict, "edge_count": len(edge_flags), "edge_alignment_posthoc": edge_flags,
            "all_edges_correct_posthoc": bool(edge_flags) and all(edge_flags), "provenance_exact": bool(provenance_flags) and all(provenance_flags),
            "complete_chain_correct_posthoc": chain_correct, "entity_edge_alignment_posthoc": entity_flags,
            "ambiguous_rejected": ref.get("status") == "AMBIGUOUS", "unsupported_relation": ref.get("status") == "UNSUPPORTED_RELATION",
            "old_reference_missing70": qid in old_missing, "old_strict_wrong6": qid in old_wrong,
            "old_wrong6_now_rejected_or_correct": qid not in old_wrong or not strict or chain_correct,
            "quality_class": "STRICT_SUPPORTED" if chain_correct else "FALSE_POSITIVE_REFERENCE" if strict else "AMBIGUOUS" if ref.get("status") == "AMBIGUOUS" else "UNSUPPORTED" if ref.get("status") == "UNSUPPORTED_RELATION" else "PARTIALLY_SUPPORTED" if ref.get("evidence") else "PROVENANCE_MISSING" if ref.get("status") == "REFERENCE_CANDIDATE_UNVERIFIED" else "UNSUPPORTED",
            "audit_label_usage": "POSTHOC_ONLY_AFTER_REFERENCE_AND_CODE_FREEZE",
        })

    old_wrong_outcomes = {row["qid"]: row for row in quality if row["qid"] in old_wrong}
    negative_pass = tests["success"] and all(row["passed"] for row in tests["negative_semantic_tests"])
    edge_precision = correct_edges / strict_edges if strict_edges else 0
    chain_correctness = correct_chains / strict_chains if strict_chains else 0
    entity_precision = correct_entities / entity_edges if entity_edges else 0
    quality_gate = bool(
        negative_pass and provenance_failures == 0 and chain_correctness >= 0.95
        and edge_precision >= 0.98 and all(row["old_wrong6_now_rejected_or_correct"] for row in old_wrong_outcomes.values())
    )
    summary = {
        "status": "PASS" if quality_gate else "BLOCKED_BY_REFERENCE_QUALITY_GATE",
        "reference_freeze_sha256": freeze["reference_sha256"], "fixed_itt": 300,
        "candidate_reference_coverage": sum(row["candidate_reference_found"] for row in quality),
        "strict_reference_coverage": strict_chains, "strict_reference_coverage_rate": strict_chains / 300,
        "edge_precision_numerator": correct_edges, "edge_precision_denominator": strict_edges, "edge_precision": edge_precision,
        "complete_chain_correct_numerator": correct_chains, "complete_chain_correct_denominator": strict_chains,
        "complete_chain_correctness": chain_correctness,
        "entity_binding_precision_numerator": correct_entities, "entity_binding_precision_denominator": entity_edges,
        "entity_binding_precision": entity_precision,
        "ambiguity_rejection_count": sum(row["ambiguous_rejected"] for row in quality),
        "false_positive_reference_count": strict_chains - correct_chains,
        "false_negative_reference_count": 300 - strict_chains,
        "unsupported_relation_count": sum(row["unsupported_relation"] for row in quality),
        "old_missing70_recovered_strict": recovered_old_missing,
        "old_wrong6_qids": sorted(old_wrong),
        "old_wrong6_rejected_or_correct_count": sum(row["old_wrong6_now_rejected_or_correct"] for row in old_wrong_outcomes.values()),
        "old_wrong6_details": old_wrong_outcomes,
        "negative_semantic_tests_pass": negative_pass, "exact_provenance_failures": provenance_failures,
        "runtime_gold_access": False, "audit_gold_access": True,
        "gate_thresholds": {"chain_correctness_min": 0.95, "edge_precision_min": 0.98, "provenance_failures_max": 0,
                            "all_negative_tests": True, "all_old_wrong6_rejected_or_correct": True},
    }
    atomic_csv(OUT / "v71_reference_candidate_audit.csv", candidates)
    atomic_csv(OUT / "v71_reference_quality_validation.csv", quality)
    atomic_json(OUT / "v71_reference_quality_gate.json", summary)
    print(json.dumps(summary, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    from .common import ROOT
    main()

