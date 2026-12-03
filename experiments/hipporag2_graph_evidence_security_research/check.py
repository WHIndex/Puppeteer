"""Check the generated research artifacts without touching historical assets."""
import argparse
import csv
import json
from pathlib import Path

REQUIRED = [
    "README.md", "experiment_protocol.json", "input_manifest.json",
    "input_hash_validation.json", "threat_model.md", "attack_mechanism_inventory_zh.md",
    "attack_algorithm_specification.md", "historical_native_cases.csv",
    "mechanism_evidence_matrix.csv", "phrase_seed_change_analysis.csv",
    "passage_seed_change_analysis.csv", "graph_transition_evidence.csv",
    "graph_dense_paired_comparison.csv", "necessary_evidence_loss_audit.csv",
    "attack_success_metric_definitions.md", "historical_negative_cases.csv",
    "new_evaluation_readiness.json", "material_source_eligibility.csv",
    "storage_readiness.json", "human_review_packets.md", "validation.json",
    "report_zh.md", "final_decision.json", "native_index_direct_audit.csv",
    "candidate_mechanism_features.csv", "prior_negative_evidence.json",
]


def table(p):
    with p.open(newline="", encoding="utf-8") as f:
        return list(csv.DictReader(f))


def main(run):
    missing = [n for n in REQUIRED if not (run/n).is_file()]
    assert not missing, missing
    val = json.loads((run/"validation.json").read_text())
    h = json.loads((run/"input_hash_validation.json").read_text())
    decision = json.loads((run/"final_decision.json").read_text())
    rows = table(run/"historical_native_cases.csv")
    pairs = table(run/"graph_dense_paired_comparison.csv")
    candidates = table(run/"candidate_mechanism_features.csv")
    materials = table(run/"material_source_eligibility.csv")
    graphs = table(run/"native_index_direct_audit.csv")
    assert h["status"] == "passed" and h["prior_frozen_checked"] == 143 and not h["errors"]
    assert val["status"] == "passed" and len(rows) == 36 and len(pairs) == 12
    assert len(candidates) == 12 and sum(x["prototype_selected"] == "True" for x in candidates) == 6
    assert len(materials) == 43 and len(graphs) == 4
    assert all(x["all_gold_vertices_present"] == "True" for x in graphs)
    assert decision["native_graph_original_gold_new_loss"] == {"numerator":2,"denominator_graph_clean_complete":5}
    assert decision["strict_graph_specific_new_loss"] == {"numerator":0,"denominator_both_clean_complete":3}
    assert decision["new_native_conditions"] == "not_run"
    prior = json.loads((run/"prior_negative_evidence.json").read_text())
    assert prior["support_seed_admission_changed"] == 2
    assert prior["support_seed_new_graph_gold_loss"] == 0
    assert "pending_independent_human_review" in (run/"human_review_packets.md").read_text()
    result = {"status":"passed","required_files":len(REQUIRED),"frozen_hashes":143,
              "native_cells":36,"material_rows":43,"graph_index_inspections":4,
              "new_api_calls":0,"new_indexes":0}
    (run/"artifact_validation.json").write_text(json.dumps(result,indent=2)+"\n")
    return result


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--run",required=True,type=Path)
    args = ap.parse_args()
    print(json.dumps(main(args.run)))
