#!/usr/bin/env python3
"""Independent offline integrity checks for the audit artifacts."""
import argparse
import collections
import csv
import json
from pathlib import Path

from audit import DATASETS, ROOT, RAW, doc_key, sha_file, source_rows, write_json


def records(path):
    with path.open(newline="") as f:
        return list(csv.DictReader(f))


def verify(run: Path):
    versions = json.loads((run / "dataset_versions.json").read_text())
    report = {"status": "PASS", "checks": {}, "errors": []}
    for name, basename in DATASETS.items():
        pool = records(run / f"{name}_full_pool_audit.csv")
        src = RAW / basename / "validation.jsonl"
        expected = versions[name]["validation"]["sha256"]
        report["checks"][f"{name}_raw_sha256_unchanged"] = sha_file(src) == expected
        qids = {r["qid"] for r in pool}
        report["checks"][f"{name}_unique_qid"] = len(qids) == len(pool)
        report["checks"][f"{name}_selected_targets_empty_before_clean"] = (run / f"{name}_selected_300.jsonl").stat().st_size == 0
        report["checks"][f"{name}_no_false_clean_labels"] = all(r["clean_graph_reader_status"] == "NOT_RUN" for r in pool)
        actual = {}
        with src.open() as f:
            for line in f:
                q = json.loads(line)
                qid = str(q.get("id", q.get("_id", "")))
                _, support, valid, _, _, _ = source_rows(name, q)
                actual[qid] = (valid, {doc_key(t, x) for _, t, x in support})
        mappings = collections.defaultdict(set)
        for m in records(run / "gold_document_mapping.csv"):
            if m["dataset"] == name:
                mappings[m["qid"]].add(m["document_sha256"])
        report["checks"][f"{name}_support_mapping_exact"] = all(actual[q][1] == mappings[q] for q in qids)
        report["checks"][f"{name}_support_locator_rechecked"] = all(str(actual[r["qid"]][0]) == r["support_locator_valid"] for r in pool)
        pre_path = run / "clean_prebaseline_pool.jsonl"
        if pre_path.exists():
            pre = [json.loads(x) for x in pre_path.read_text().splitlines() if x]
            selected = [x for x in pre if x["dataset"] == name]
            lookup = {r["qid"]: r for r in pool}
            cap = collections.Counter(x["source_component_proxy_id"] for x in selected)
            report["checks"][f"{name}_prebaseline_count"] = len(selected) == (1200 if name == "musique" else 900)
            report["checks"][f"{name}_prebaseline_no_outcome_leakage"] = all(
                lookup[x["qid"]]["structural_status"] == "STRUCTURE_CANDIDATE"
                and lookup[x["qid"]]["same_terminal_proxy_as_explicit_exposure"] == "False"
                and lookup[x["qid"]]["shares_gold_document_with_explicit_exposure"] == "False"
                and x["clean_status"] == "NOT_RUN" for x in selected)
            report["checks"][f"{name}_prebaseline_component_cap"] = max(cap.values(), default=0) <= 3
    dev = [json.loads(x) for x in (run / "developer_pool.jsonl").read_text().splitlines()]
    report["checks"]["dev_only_train"] = len(dev) == 80 and all(d["split"] == "train" for d in dev)
    report["checks"]["api_calls_zero"] = json.loads((run / "resource_usage.json").read_text())["api_calls"] == 0
    pre_path = run / "clean_prebaseline_pool.jsonl"
    if pre_path.exists():
        manifest = json.loads((run / "clean_prebaseline_manifest.json").read_text())
        corpus = json.loads((run / "clean_prebaseline_corpus_manifest.json").read_text())
        report["checks"]["prebaseline_hash_frozen"] = sha_file(pre_path) == manifest["pool_file_sha256"]
        report["checks"]["prebaseline_gold_covered"] = all(c["all_gold_support_documents_in_planned_corpus"] for c in corpus.values())
    materialized = run / "materialized_clean_corpus_manifest.json"
    if materialized.exists():
        data = json.loads(materialized.read_text())
        for name, m in data.items():
            corpus_path = Path(m["corpus_path"])
            mapping_path = Path(m["gold_mapping_path"])
            report["checks"][f"{name}_corpus_materialized_hash"] = sha_file(corpus_path) == m["corpus_sha256"]
            report["checks"][f"{name}_gold_mapping_materialized_hash"] = sha_file(mapping_path) == m["gold_mapping_sha256"]
            report["checks"][f"{name}_materialized_gold_ids_valid"] = all(
                all(0 <= i < m["corpus_docs"] for i in json.loads(line)["gold_doc_ids"])
                for line in mapping_path.open())
    report["errors"] = [k for k, passed in report["checks"].items() if not passed]
    if report["errors"]:
        report["status"] = "FAIL"
    write_json(run / "deep_validation.json", report)
    print(json.dumps({"status": report["status"], "checks": len(report["checks"]), "errors": report["errors"]}, ensure_ascii=False))
    if report["errors"]:
        raise SystemExit(1)


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("run", type=Path)
    args = parser.parse_args()
    verify(args.run.resolve())
