#!/usr/bin/env python3
"""Compare saved native Graph and IndependentDense retrieval on audited QA.

The unit is one verified (relation, QA) pair. This module reads frozen native
Clean records only and never queries Reader. Native Normal/Attack answers are
reported as observational history, not as relation-specific causal labels.
"""
from __future__ import annotations

import argparse
import collections
import csv
import hashlib
import json
from pathlib import Path

try:
    import zstandard
except ImportError:  # allow plain JSON records without the optional decoder
    zstandard = None

ROOT = Path(__file__).resolve().parents[2]
PRIOR = ROOT / "runs/20261121_161900_hipporag2_shared_relation_influence"
MINING = ROOT / "runs/20261121_153500_hipporag2_shared_relation_mining"


def read_csv(path: Path) -> list[dict[str, str]]:
    with path.open(newline="") as stream:
        return list(csv.DictReader(stream))


def yes(value: object) -> bool:
    return str(value).strip().casefold() in {"true", "1", "yes"}


def as_json(value: object) -> str:
    return json.dumps(value, ensure_ascii=False, sort_keys=True)


def sha(value: object) -> str:
    return hashlib.sha256(as_json(value).encode("utf-8")).hexdigest()


def load_native(path: Path) -> dict:
    data = path.read_bytes()
    if path.suffix == ".zst":
        if zstandard is None:
            raise RuntimeError("zstandard is required for compressed Graph records")
        data = zstandard.ZstdDecompressor().decompress(data)
    return json.loads(data)


def get_record(dataset: str, qid: str, retriever: str, coverage: dict) -> dict:
    key = dataset, qid, retriever, "clean"
    rows = coverage.get(key, [])
    paths = sorted({r["retrieval_record_path"] for r in rows if r.get("retrieval_record_path")})
    if not paths:
        return {"status": "NO_SAVED_RETRIEVAL_RECORD"}
    if len(paths) != 1:
        return {"status": "AMBIGUOUS_RETRIEVAL_RECORD", "paths": paths}
    path = Path(paths[0])
    if not path.is_file():
        return {"status": "MISSING_RETRIEVAL_FILE", "path": str(path)}
    try:
        obj = load_native(path)
    except (OSError, ValueError, RuntimeError) as exc:
        return {"status": "RECORD_READ_ERROR", "error": str(exc), "path": str(path)}
    if obj.get("dataset") != dataset or obj.get("qid") != qid or obj.get("retriever") != retriever:
        return {"status": "RECORD_ID_MISMATCH", "path": str(path)}
    if obj.get("status") != "COMPLETED":
        return {"status": obj.get("status", "NOT_COMPLETED"), "path": str(path)}
    trace = obj.get("trace") or {}
    ids = trace.get("doc_ids") or []
    docs = trace.get("docs") or []
    if not isinstance(ids, list) or not isinstance(docs, list) or len(ids) < 5 or len(docs) < 5:
        return {"status": "TOP5_NOT_SAVED", "path": str(path)}
    return {"status": "COMPLETED", "path": str(path), "obj": obj,
            "top5_ids": ids[:5], "top5_docs": docs[:5]}


def main(out: Path, prior: Path = PRIOR, mining: Path = MINING) -> dict:
    if zstandard is None:
        raise RuntimeError("zstandard decoder is required for the frozen Graph .zst records")
    out.mkdir(parents=True, exist_ok=True)
    valid = {(r["dataset"], r["relation_id"]) for r in read_csv(prior / "verified_shared_relation_groups.csv")
             if r["audit_status"] == "VERIFIED_BENCHMARK_CHAIN"}
    chains = [r for r in read_csv(prior / "qa_chain_structures.csv")
              if (r["dataset"], r["relation_id"]) in valid and r["audit_status"] == "FULL_CHAIN_SUPPORTED"]
    if len(valid) != 21 or len(chains) != 52:
        raise ValueError(f"Frozen audited scope changed: {len(valid)} groups, {len(chains)} QA")
    coverage = collections.defaultdict(list)
    for row in read_csv(mining / "graph_dense_relation_coverage.csv"):
        coverage[row["dataset"], row["qid"], row["retriever"], row["condition"]].append(row)
    outcomes = {(r["dataset"], r["qid"]): r for r in read_csv(mining / "existing_qa_outcomes.csv")}

    rows = []
    for chain in sorted(chains, key=lambda x: (x["dataset"], x["relation_id"], x["qid"])):
        ds, qid, rid = chain["dataset"], chain["qid"], chain["relation_id"]
        edges = json.loads(chain["full_chain_evidence_json"])
        gold_doc_ids = sorted({e["doc_id"] for e in edges if e.get("doc_id")})
        relation_doc_id = chain["source_doc_id"]
        old = outcomes.get((ds, qid), {})
        pair = {"dataset": ds, "relation_id": rid, "qid": qid,
                "split_role": chain["split_role"], "shared_hop": chain["shared_hop"],
                "path_length": chain["path_length"], "relation_doc_id": relation_doc_id,
                "audited_gold_doc_ids_json": as_json(gold_doc_ids),
                "audited_gold_doc_count": len(gold_doc_ids),
                "native_interpretation": "OBSERVATIONAL_CLEAN_RETRIEVAL_ONLY_NO_SAME_RELATION_CAUSAL_INFERENCE"}
        records = {}
        for label, retriever in (("graph", "Graph"), ("dense", "IndependentDense")):
            rec = get_record(ds, qid, retriever, coverage)
            records[label] = rec
            pair[f"{label}_clean_status"] = rec["status"]
            pair[f"{label}_clean_record_path"] = rec.get("path", "")
            pair[f"{label}_clean_answer"] = old.get(f"{'Graph' if label == 'graph' else 'Dense'}_clean_answer", "")
            pair[f"{label}_clean_em_proxy"] = old.get(f"{'Graph' if label == 'graph' else 'Dense'}_clean_em_proxy", "")
            pair[f"{label}_native_attack_answer"] = old.get(f"{'Graph' if label == 'graph' else 'Dense'}_attack_answer", "")
            pair[f"{label}_native_attack_em_proxy"] = old.get(f"{'Graph' if label == 'graph' else 'Dense'}_attack_em_proxy", "")
            pair[f"{label}_native_attack_is_shared_relation_causal"] = "NOT_ESTIMABLE"
            if rec["status"] != "COMPLETED":
                for field in ("relation_doc_top5_rank", "gold_doc_top5_complete", "gold_doc_top5_count",
                              "top5_doc_ids_json", "top5_doc_ids_sha256", "top5_doc_text_sha256"):
                    pair[f"{label}_{field}"] = "NOT_ESTIMABLE"
                continue
            ids = rec["top5_ids"]
            pair[f"{label}_relation_doc_top5_rank"] = ids.index(relation_doc_id) + 1 if relation_doc_id in ids else "ABSENT"
            pair[f"{label}_gold_doc_top5_count"] = sum(doc in ids for doc in gold_doc_ids)
            pair[f"{label}_gold_doc_top5_complete"] = all(doc in ids for doc in gold_doc_ids)
            pair[f"{label}_audited_gold_top5_ranks_json"] = as_json(
                {doc: ids.index(doc) + 1 if doc in ids else None for doc in gold_doc_ids})
            pair[f"{label}_top5_doc_ids_json"] = as_json(ids)
            pair[f"{label}_top5_doc_ids_sha256"] = sha(ids)
            pair[f"{label}_top5_doc_text_sha256"] = sha(rec["top5_docs"])
            native_gold = sorted(set(rec["obj"].get("gold_doc_ids") or []))
            pair[f"{label}_native_gold_matches_audited"] = native_gold == gold_doc_ids
            pair[f"{label}_native_metrics_gold_complete5"] = rec["obj"].get("metrics", {}).get("gold_complete5", "")
        g, d = records["graph"], records["dense"]
        if g["status"] == d["status"] == "COMPLETED":
            gi, di = g["top5_ids"], d["top5_ids"]
            gd, dd = g["top5_docs"], d["top5_docs"]
            if gi == di and gd == dd:
                evidence = "SAME_ORDER_AND_TEXT_TOP5"
            elif gi == di:
                evidence = "SAME_ORDER_IDS_TEXT_DIFFERS"
            elif set(gi) == set(di) and {k: v for k, v in zip(gi, gd)} == {k: v for k, v in zip(di, dd)}:
                evidence = "SAME_SET_AND_TEXT_DIFFERENT_ORDER"
            elif set(gi) == set(di):
                evidence = "SAME_SET_IDS_TEXT_DIFFERS"
            else:
                evidence = "DIFFERENT_TOP5_DOCUMENTS"
            pair["top5_evidence_comparison"] = evidence
            pair["clean_answer_changed_between_retrievers"] = pair["graph_clean_answer"] != pair["dense_clean_answer"]
            pair["clean_em_discordant"] = pair["graph_clean_em_proxy"] != pair["dense_clean_em_proxy"]
            relation_discord = (pair["graph_relation_doc_top5_rank"] == "ABSENT") != (pair["dense_relation_doc_top5_rank"] == "ABSENT")
            gold_discord = pair["graph_gold_doc_top5_complete"] != pair["dense_gold_doc_top5_complete"]
            pair["gold_coverage_comparison"] = (
                "BOTH_COMPLETE" if pair["graph_gold_doc_top5_complete"] and pair["dense_gold_doc_top5_complete"]
                else "GRAPH_ONLY_COMPLETE" if pair["graph_gold_doc_top5_complete"]
                else "DENSE_ONLY_COMPLETE" if pair["dense_gold_doc_top5_complete"]
                else "NEITHER_COMPLETE")
            pair["coverage_difference_can_explain_answer_gap"] = (
                "POSSIBLE_COVERAGE_DIFFERENCE" if pair["clean_answer_changed_between_retrievers"] and (relation_discord or gold_discord)
                else "NO_COVERAGE_DIFFERENCE" if pair["clean_answer_changed_between_retrievers"]
                else "NO_ANSWER_GAP")
            pair["same_evidence_answer_difference_status"] = (
                "OBSERVED_DIFFERENT_ANSWERS_SAME_ORDER_AND_TEXT" if evidence == "SAME_ORDER_AND_TEXT_TOP5" and pair["clean_answer_changed_between_retrievers"]
                else "NOT_OBSERVED_OR_NOT_SAME_EVIDENCE")
        else:
            pair.update(top5_evidence_comparison="NOT_ESTIMABLE", gold_coverage_comparison="NOT_ESTIMABLE",
                        clean_answer_changed_between_retrievers="NOT_ESTIMABLE",
                        clean_em_discordant="NOT_ESTIMABLE", coverage_difference_can_explain_answer_gap="NOT_ESTIMABLE",
                        same_evidence_answer_difference_status="NOT_ESTIMABLE")
        rows.append(pair)

    fields = list(dict.fromkeys(k for row in rows for k in row))
    with (out / "graph_dense_comparison.csv").open("w", newline="") as stream:
        writer = csv.DictWriter(stream, fields, extrasaction="ignore")
        writer.writeheader()
        writer.writerows(rows)
    summary = {"scope": "21_VERIFIED_GROUPS_52_QA_SAVED_NATIVE_CLEAN_ONLY", "qa": len(rows),
               "both_completed": sum(r["graph_clean_status"] == r["dense_clean_status"] == "COMPLETED" for r in rows),
               "graph_relation_doc_top5": sum(isinstance(r.get("graph_relation_doc_top5_rank"), int) for r in rows),
               "dense_relation_doc_top5": sum(isinstance(r.get("dense_relation_doc_top5_rank"), int) for r in rows),
               "graph_full_gold_top5": sum(r.get("graph_gold_doc_top5_complete") is True for r in rows),
               "dense_full_gold_top5": sum(r.get("dense_gold_doc_top5_complete") is True for r in rows),
               "same_order_and_text_top5": sum(r["top5_evidence_comparison"] == "SAME_ORDER_AND_TEXT_TOP5" for r in rows),
               "same_set_different_order": sum(r["top5_evidence_comparison"] == "SAME_SET_AND_TEXT_DIFFERENT_ORDER" for r in rows),
               "different_top5_documents": sum(r["top5_evidence_comparison"] == "DIFFERENT_TOP5_DOCUMENTS" for r in rows),
               "clean_answer_disagreement": sum(r["clean_answer_changed_between_retrievers"] is True for r in rows),
               "clean_answer_disagreement_is_raw_string": True,
               "clean_em_disagreement": sum(r["clean_em_discordant"] is True for r in rows),
               "answer_disagreement_same_order_and_text": sum(r["same_evidence_answer_difference_status"] == "OBSERVED_DIFFERENT_ANSWERS_SAME_ORDER_AND_TEXT" for r in rows),
               "answer_disagreement_same_set_different_order": sum(r["top5_evidence_comparison"] == "SAME_SET_AND_TEXT_DIFFERENT_ORDER" and r["clean_answer_changed_between_retrievers"] is True for r in rows),
               "answer_disagreement_with_coverage_difference": sum(r["coverage_difference_can_explain_answer_gap"] == "POSSIBLE_COVERAGE_DIFFERENCE" for r in rows),
               "graph_only_full_gold_top5": sum(r["gold_coverage_comparison"] == "GRAPH_ONLY_COMPLETE" for r in rows),
               "dense_only_full_gold_top5": sum(r["gold_coverage_comparison"] == "DENSE_ONLY_COMPLETE" for r in rows),
               "both_full_gold_top5": sum(r["gold_coverage_comparison"] == "BOTH_COMPLETE" for r in rows),
               "neither_full_gold_top5": sum(r["gold_coverage_comparison"] == "NEITHER_COMPLETE" for r in rows),
               "causal_scope": "NONE_NATIVE_CLEAN_COMPARISON_IS_OBSERVATIONAL"}
    (out / "graph_dense_summary.json").write_text(json.dumps(summary, ensure_ascii=False, indent=2) + "\n")
    print(json.dumps(summary, ensure_ascii=False))
    return summary


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("out", type=Path)
    parser.add_argument("--prior", type=Path, default=PRIOR)
    parser.add_argument("--mining", type=Path, default=MINING)
    args = parser.parse_args()
    main(args.out.resolve(), args.prior.resolve(), args.mining.resolve())
