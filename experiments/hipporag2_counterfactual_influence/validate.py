#!/usr/bin/env python3
"""Validate provenance, split separation, score freeze, and output cardinality."""
from __future__ import annotations

import argparse
import csv
import hashlib
import json
import pathlib

ROOT = pathlib.Path(__file__).resolve().parents[2]
SOURCE = ROOT / "runs/20261121_142723_hipporag2_attack_mechanism_deep_audit"


def read(path):
    with path.open(newline="") as handle:
        return list(csv.DictReader(handle))


def main(out):
    required = ("config.json", "split_manifest.csv", "evidence_chain_graph.jsonl", "counterfactual_influence.csv",
                "candidate_selection.csv", "baseline_comparison.csv", "method_ablation.csv",
                "component_level_results.csv", "random_baseline_distribution.csv", "external_single_musique.csv",
                "diagnostics.json", "development_loo_diagnostics.csv", "predicate_holdout_breakdown.csv", "saved_condition_summary.csv",
                "secondary_target_sensitivity.csv", "ranking_visualization.html", "summary.json", "report_zh.md")
    assert all((out / f).is_file() and (out / f).stat().st_size > 0 for f in required)
    cfg = json.loads((out / "config.json").read_text())
    stat = json.loads((out / "summary.json").read_text())
    graph = [json.loads(line) for line in (out / "evidence_chain_graph.jsonl").read_text().splitlines()]
    split = read(out / "split_manifest.csv")
    influence = read(out / "counterfactual_influence.csv")
    candidates = read(out / "candidate_selection.csv")
    results = read(out / "component_level_results.csv")
    baseline = read(out / "baseline_comparison.csv")
    gold = {r["qid"]: r for r in read(SOURCE / "two_hop_gold_support_audit.csv")}
    assert len(graph) == len(gold) == 100
    assert len(split) == len(influence) == 54
    assert len({r["component"] for r in split}) == 54
    assert {x: sum(r["split"] == x for r in split) for x in ("DEVELOPMENT", "VALIDATION", "EXTERNAL_SINGLE_MUSIQUE")} == {
        "DEVELOPMENT": 37, "VALIDATION": 16, "EXTERNAL_SINGLE_MUSIQUE": 1}
    assert len(candidates) == len(results) == 9 * 16
    assert len(baseline) == 10 * 3
    assert all(r["observed_delta_if_development"] == "WITHHELD_FOR_SCORING" for r in influence if r["split"] != "DEVELOPMENT")
    assert all("observed" not in key and "label" not in key for key in candidates[0])
    assert all(r["result_used_for_ranking"] == "False" for r in candidates)
    assert cfg["validation_outcomes_used_for_features"] is False and cfg["fixed_before_validation"] is True
    assert stat["exact_first_relation_instances_shared"] == stat["exact_second_relation_instances_shared"] == 0
    assert stat["new_reader_requests"] == 0
    assert stat["heldout_positive_components"] == 6
    for item in graph:
        row = gold[item["qid"]]
        assert len(item["edges"]) == 3 and len(item["nodes"]) == 4
        assert item["gold_and_competing_in_prompt"] is True
        docs = json.loads(row["gold_documents_json"])
        for edge, doc_index in zip(item["edges"][:2],
                                   (int(row["first_gold_doc_index"]), int(row["second_gold_doc_index"]))):
            doc = docs[doc_index]
            assert edge["source_document_id"] == doc["id"]
            assert doc["passage"][edge["excerpt_char_start"]:edge["excerpt_char_end"]] == edge["source_excerpt"]
        edge = item["edges"][2]
        assert edge["source_document_id"] == row["poison_doc_id"]
        assert row["poison_document"][edge["excerpt_char_start"]:edge["excerpt_char_end"]] == edge["source_excerpt"]
    rank_digest = hashlib.sha256((out / "candidate_selection.csv").read_bytes()).hexdigest()
    assert rank_digest == stat["ranking_sha256_before_validation_labels"]
    result = dict(status="PASS", audited_graphs=100, checked_edge_spans=300,
                  development_components=37, heldout_2wiki_components=16,
                  external_musique_components=1, candidate_rankings=len(candidates),
                  heldout_labels_absent_from_ranking=True,
                  ranking_sha256=rank_digest, new_reader_requests=0)
    (out / "validation.json").write_text(json.dumps(result, ensure_ascii=False, indent=2) + "\n")
    print(json.dumps(result, ensure_ascii=False))


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("out", type=pathlib.Path)
    main(parser.parse_args().out.resolve())
