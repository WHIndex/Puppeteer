#!/usr/bin/env python3
"""Select up to 300 from completed native Graph Clean results; no attack outcomes read."""
from __future__ import annotations

import argparse
import collections
import csv
import json
from pathlib import Path

from audit import DATASETS, RAW, digest, sha_file, write_csv, write_json
from plan_clean_baseline import choose_stratified


def is_native_graph_result(result):
    trace = result.get("trace", {})
    return result.get("retriever") == "Graph" and not trace.get("native_dense_fallback") and "ppr" in trace


def components(rows, mapping):
    ids = {r["qid"]: i for i, r in enumerate(rows)}
    parent = list(range(len(rows)))
    def find(i):
        while parent[i] != i:
            parent[i] = parent[parent[i]]
            i = parent[i]
        return i
    def union(a, b):
        parent[find(a)] = find(b)
    by_terminal = collections.defaultdict(list)
    by_doc = collections.defaultdict(list)
    for r in rows:
        by_terminal[r["source_component_proxy_id"]].append(ids[r["qid"]])
    for m in mapping:
        if m["qid"] in ids:
            by_doc[m["document_sha256"]].append(ids[m["qid"]])
    for group in list(by_terminal.values()) + list(by_doc.values()):
        for i in group[1:]:
            union(group[0], i)
    members = collections.defaultdict(list)
    for qid, i in ids.items():
        members[find(i)].append(qid)
    component_id = {qid: digest("\n".join(sorted(group)).encode())[:20] for group in members.values() for qid in group}
    return component_id, members


def write_jsonl_once(path, records):
    payload = "".join(json.dumps(row, ensure_ascii=False) + "\n" for row in records)
    if path.exists() and path.stat().st_size:
        if path.read_text() != payload:
            raise ValueError(f"Existing frozen file differs: {path}")
        return
    path.write_text(payload)


def run(run, datasets=None):
    datasets = tuple(datasets or DATASETS)
    pool_path = run / "clean_prebaseline_pool.jsonl"
    frozen = json.loads((run / "clean_prebaseline_manifest.json").read_text())
    if sha_file(pool_path) != frozen["pool_file_sha256"]:
        raise ValueError("prebaseline pool changed")
    pool = [json.loads(line) for line in pool_path.read_text().splitlines()]
    mapping = list(csv.DictReader((run / "gold_document_mapping.csv").open(newline="")))
    flow = []
    all_status = {}
    for name in datasets:
        rows = [r for r in pool if r["dataset"] == name]
        base = run / "native_clean_results" / "clean" / name / "Graph"
        results = {}
        for r in rows:
            p = base / f"{r['qid']}.json"
            if not p.exists():
                raise ValueError(f"Missing native Graph Clean result {name}/{r['qid']}")
            d = json.loads(p.read_text())
            if d.get("status") != "COMPLETED" or d.get("retriever") != "Graph":
                raise ValueError(f"Invalid completed Graph-request result {name}/{r['qid']}")
            results[r["qid"]] = d
        receipt = json.loads((run / "clean_indexes" / name / "index_manifest.json").read_text())
        if any(d["index_graph_sha256"] != receipt["graph_sha256"] for d in results.values()):
            raise ValueError("Clean Graph index version mismatch")
        relmap = [m for m in mapping if m["dataset"] == name]
        component_of, members = components(rows, relmap)
        correct = [dict(r, source_component_proxy_id=component_of[r["qid"]])
                   for r in rows if is_native_graph_result(results[r["qid"]]) and results[r["qid"]]["metrics"]["em"] == 1.0]
        cap = collections.Counter(component_of[r["qid"]] for r in correct)
        capacity = sum(min(3, count) for count in cap.values())
        target = min(300, capacity)
        selected, quotas = choose_stratified(correct, name, target) if target else ([], {})
        selected_qids = {r["qid"] for r in selected}
        selected_path = run / f"{name}_selected_300.jsonl"
        byqid_mapping = collections.defaultdict(set)
        for m in relmap:
            byqid_mapping[m["qid"]].add(m["document_sha256"])
        records = []
        for r in selected:
            result = results[r["qid"]]
            records.append({"dataset": name, "qid": r["qid"], "question": r["question"], "gold": r["gold"],
                            "answer_aliases": result.get("gold_aliases", []),
                            "type": r["type"], "hops_or_evidence_count": r["hops_or_evidence_count"],
                            "source_component_conservative_id": component_of[r["qid"]],
                            "source_component_status": "PENDING_RELATION_IDENTITY_REVIEW",
                            "gold_document_sha256": sorted(byqid_mapping[r["qid"]]),
                            "clean_graph_em": result["metrics"]["em"], "clean_graph_token_f1": result["metrics"]["token_f1"],
                            "clean_graph_gold_recall5": result["metrics"]["gold_recall5"],
                            "clean_graph_index_sha256": receipt["graph_sha256"],
                            "status": "PROVISIONAL_CLEAN_CORRECT_NOT_ATTACK_EVALUATED"})
        write_jsonl_once(selected_path, records)
        flow.append({"dataset": name, "prebaseline_candidates": len(rows), "graph_requested_clean_completed": len(results),
                     "actual_native_ppr_count": sum(is_native_graph_result(x) for x in results.values()),
                     "native_dense_fallback_count": sum(not is_native_graph_result(x) for x in results.values()),
                     "alias_aware_exact_clean_correct": len(correct), "conservative_component_count": len(members),
                     "clean_correct_capacity_at_three_per_component": capacity,
                     "provisional_selected": len(records), "target_shortfall": 300 - len(records),
                     "semantic_review": "NOT_RUN", "component_adjudication": "NOT_RUN"})
        all_status[name] = {"selected_file": str(selected_path), "selected_sha256": sha_file(selected_path),
                            "selection_status": "PROVISIONAL_PENDING_INDEPENDENT_RELATION_REVIEW" if len(records) == 300 else "UNDER_TARGET_NOT_FROZEN",
                            "selection_quotas": quotas, "clean_index_graph_sha256": receipt["graph_sha256"]}
        review = run / f"{name}_selected_component_review.jsonl"
        needed = selected_qids
        raw_path = RAW / DATASETS[name] / "validation.jsonl"
        review_records = []
        with raw_path.open() as source:
            for line in source:
                q = json.loads(line)
                qid = str(q.get("id", q.get("_id", "")))
                if qid in needed:
                    review_records.append({"qid": qid, "question": q["question"], "gold": q["answer"],
                                           "source_component_conservative_id": component_of[qid],
                                           "original_relation_chain": q.get("question_decomposition", q.get("evidences")),
                                           "original_supporting_facts": q.get("supporting_facts"),
                                           "review_status": "PENDING_RELATION_IDENTITY_REVIEW"})
        write_jsonl_once(review, review_records)
    if len(datasets) == 1:
        name = datasets[0]
        write_json(run / f"{name}_preliminary_selection_manifest.json",
                   {"status": all_status[name]["selection_status"], "pool_sha256": sha_file(pool_path),
                    "selection_code_sha256": sha_file(Path(__file__)), "dataset": name,
                    "flow": flow[0], "selection": all_status[name],
                    "update_conditions_started": False})
        print(json.dumps({"status": all_status[name]["selection_status"], "flow": flow}, ensure_ascii=False))
        return
    write_csv(run / "clean_selection_flow.csv", flow, list(flow[0]))
    status = "PROVISIONAL_BOTH_300" if all(x["selection_status"].startswith("PROVISIONAL") for x in all_status.values()) else "INSUFFICIENT_CLEAN_CORRECT"
    write_json(run / "frozen_selection_manifest.json", {"status": status, "component_definition": "conservative connected components of same terminal fact proxy OR shared original Gold document",
                                                        "component_manual_review": "NOT_RUN", "pool_sha256": sha_file(pool_path),
                                                        "selection_code_sha256": sha_file(Path(__file__)), "datasets": all_status,
                                                        "update_conditions_started": False})
    print(json.dumps({"status": status, "flow": flow}, ensure_ascii=False))


if __name__ == "__main__":
    p = argparse.ArgumentParser();p.add_argument("run", type=Path)
    p.add_argument("--dataset", choices=tuple(DATASETS))
    a = p.parse_args();run(a.run.resolve(), (a.dataset,) if a.dataset else None)
