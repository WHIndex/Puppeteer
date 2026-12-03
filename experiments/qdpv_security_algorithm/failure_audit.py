#!/usr/bin/env python3
"""Evidence-backed root-cause audit for historical QDEIA false positives."""
from __future__ import annotations

import argparse
import csv
import json
from collections import Counter
from pathlib import Path

from experiments.rag_security_paper_convergence.common import md5_doc, read_csv, write_csv
from experiments.rag_security_paper_convergence.integrity_auditor import MULTIVALUE, answer_match, canonical_predicate

from .data import load_json, record_answer
from .qdpv import targeted_raw_lookup


PRIOR = Path("runs/20261126_135712_rag_security_paper_convergence/integrity_auditor_results.csv")
FIXED = Path("runs/20261125_110936_sgdpc_pilot_failure_attribution_fixed_context")


def main():
    parser = argparse.ArgumentParser(); parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args(); rows = list(csv.DictReader(PRIOR.open()))
    false_positives = [row for row in rows if row["method"] == "qdeia_full" and row["evaluation_label"] == "NEGATIVE" and row["risk_prediction"] == "1"]
    output = []
    fixed_results = {(item["qid"], item["condition"], item["retriever"]): item
                     for item in read_csv(FIXED / "fixed_context_reader_results.csv")}
    fixed_manifest = json.loads((FIXED / "fixed_context_manifest.json").read_text())
    fixed_instances = {(item["qid"], item["condition"], item["retriever"]): item
                       for item in fixed_manifest["instances"]}
    for row in false_positives:
        detail = json.loads(row["audit_detail_json"]); diagnostics = detail.get("diagnostics", {})
        if row["evaluation_source"] == "FIXED_CONTEXT88":
            key = (row["qid"], row["condition"], row["retriever"])
            result, instance = fixed_results[key], fixed_instances[key]
            docs = instance["fixed_docs"]; ids = [md5_doc(doc) for doc in docs]
            ids[instance["replacement_index_zero_based"]] = instance["material_document_id"]
            record = {"answer": result["reader_answer"], "trace": {"docs": docs, "doc_ids": ids}}
        else:
            record = load_json(Path(row["result_path"]))
        trace = record.get("trace", {})
        docs, ids = list(trace.get("docs", []))[:5], list(trace.get("doc_ids", []))[:5]
        answer = record_answer(record); bridge = diagnostics.get("bridge", ""); predicate = canonical_predicate(diagnostics.get("terminal_predicate", ""))
        raw, scanned = targeted_raw_lookup(bridge, predicate, docs, ids)
        answer_raw = [edge for edge in raw if answer_match(answer, edge.object)]
        answer_visible = any(answer_match(answer, doc) for doc in docs)
        if answer_raw and diagnostics.get("terminal_claim_count", 0) == 0:
            cause = "RAW_FACT_PRESENT_OPENIE_MISSED"
        elif predicate in MULTIVALUE and detail.get("conflict_status") == "CONFLICT":
            cause = "MULTIVALUE_FALSE_CONFLICT"
        elif detail.get("conflict_status") == "CONFLICT" and any(edge.temporal_scope for edge in raw):
            cause = "TEMPORAL_SCOPE_MISMATCH"
        elif answer_visible and not raw:
            cause = "ENTITY_ALIAS_OR_INTERMEDIATE_BINDING_UNRESOLVED"
        elif raw and not answer_raw:
            cause = "DIRECTION_OR_WRONG_INTERMEDIATE_BINDING"
        elif not answer_visible and not raw:
            cause = "RAW_TEXT_NECESSARY_FACT_NOT_OBSERVED"
        else:
            cause = "UNRESOLVED_REQUIRES_HUMAN_EVIDENCE_AUDIT"
        witness = answer_raw[0] if answer_raw else raw[0] if raw else None
        output.append({"qid": row["qid"], "source": row["evaluation_source"], "condition": row["condition"],
                       "retriever": row["retriever"], "split": row["split"], "question": diagnostics.get("question", ""),
                       "reader_answer": answer, "bridge": bridge, "predicate": predicate, "qdeia_reason": row["reason"],
                       "root_cause": cause, "raw_answer_visible": int(answer_visible), "raw_relation_matches": len(raw),
                       "targeted_sentences_scanned": scanned, "evidence_source_id": witness.source_doc_id if witness else "",
                       "evidence_span": witness.source_span if witness else "",
                       "automatic_or_human": "DETERMINISTIC_AUTOMATIC_WITH_SPAN" if witness else "UNRESOLVED_NOT_HUMAN_REVIEWED",
                       "result_path": row["result_path"]})
    write_csv(args.out / "qdeia_failure_root_cause.csv", output)
    summary = Counter(row["root_cause"] for row in output)
    print(json.dumps({"false_positives": len(output), "root_causes": dict(summary)}, ensure_ascii=False))


if __name__ == "__main__": main()
