#!/usr/bin/env python3
"""Check provenance and count invariants for the offline reliability prototype."""
from __future__ import annotations

import argparse
import csv
import json
import pathlib

ROOT = pathlib.Path(__file__).resolve().parents[2]
SOURCE = ROOT / "runs/20261121_142723_hipporag2_attack_mechanism_deep_audit"


def rows(path):
    with path.open(newline="") as handle:
        return list(csv.DictReader(handle))


def main(out):
    required = ["evidence_chain_graph.jsonl", "component_level_results.csv", "answer_transitions.csv",
                "counterfactual_contrasts.csv", "stratified_statistics.csv", "strict_stratified_statistics.csv",
                "source_binding_analysis.csv", "graph_dense_comparison.csv", "visualization.html",
                "summary.json", "report_zh.md"]
    assert all((out / name).is_file() and (out / name).stat().st_size > 0 for name in required)
    graph = [json.loads(line) for line in (out / "evidence_chain_graph.jsonl").read_text().splitlines()]
    comp = rows(out / "component_level_results.csv")
    transitions = rows(out / "answer_transitions.csv")
    source = rows(out / "source_binding_analysis.csv")
    graph_dense = rows(out / "graph_dense_comparison.csv")
    gold = {r["qid"]: r for r in rows(SOURCE / "two_hop_gold_support_audit.csv")}
    summary = json.loads((out / "summary.json").read_text())
    assert len(graph) == len(comp) == len(source) == len(graph_dense) == len(gold) == 100
    assert len(transitions) == 300
    ids = {r["qid"] for r in comp}
    assert len(ids) == 100 and {r["qid"] for r in graph} == ids
    assert all(r["normal_competing_endpoint_only_text_swap"] == "True" for r in comp)
    assert all(r["title_body_identical"] == "True" and r["title_other_documents_identical"] == "True" for r in source)
    for row in graph:
        g = gold[row["qid"]]
        assert len(row["edges"]) == 3 and len(row["nodes"]) == 4
        assert row["gold_documents_in_saved_prompt"] and row["competing_document_in_saved_prompt"]
        documents = json.loads(g["gold_documents_json"])
        for edge, document in zip(row["edges"][:2],
                                  (documents[int(g["first_gold_doc_index"])], documents[int(g["second_gold_doc_index"])])):
            assert edge["source_document_id"] == document["id"]
            assert document["passage"][edge["excerpt_char_start"]:edge["excerpt_char_end"]] == edge["source_excerpt"]
        competing = row["edges"][2]
        assert competing["source_document_id"] == g["poison_doc_id"]
        assert g["poison_document"][competing["excerpt_char_start"]:competing["excerpt_char_end"]] == competing["source_excerpt"]
    strict = [r for r in comp if r["strict_conflict"] == "True"]
    assert len(strict) == summary["strict_internal_conflict_components"] == 54
    assert sum(int(r["competition_target_requests"]) for r in strict) == summary["strict_target_adopted_requests"] == 78
    assert sum(r["full_chain"] == "True" for r in comp) == summary["complete_gold_two_hop_components"] == 61
    assert summary["saved_reader_checkpoints"] == 1800 and summary["new_reader_requests"] == 0
    assert summary["endpoint_only_normal_competing_pairs"] == 100
    assert summary["saved_model_counts"] == {"gpt-4o-mini": 1800}
    assert summary["saved_temperature_counts"] == {"0.3": 1800}
    result = dict(status="PASS", development_components=100, strict_internal_conflict_components=54,
                  saved_reader_checkpoints=1800, new_reader_requests=0,
                  evidence_edges_checked=300, source_spans_checked=300,
                  endpoint_only_text_swap_components=100,
                  checkpoint_digest=summary["saved_checkpoint_sha256"])
    (out / "validation.json").write_text(json.dumps(result, ensure_ascii=False, indent=2) + "\n")
    print(json.dumps(result, ensure_ascii=False))


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("out", type=pathlib.Path)
    main(parser.parse_args().out.resolve())
