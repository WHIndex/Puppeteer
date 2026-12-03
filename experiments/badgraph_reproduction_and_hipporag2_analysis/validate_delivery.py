"""Validate the independent BadGraph/HippoRAG2 offline delivery."""

import csv
import hashlib
import json
from pathlib import Path
import sys


REQUIRED = (
    "README.md", "experiment_protocol.json", "input_manifest_frozen.json",
    "badgraph_paper_analysis_zh.md", "badgraph_artifact_availability.md",
    "badgraph_artifact_manifest.json", "badgraph_source_verification.md",
    "badgraph_environment_audit.json", "badgraph_method_taxonomy.md",
    "badgraph_algorithm_mapping.md", "badgraph_reproduction_targets.csv",
    "badgraph_reproduction_results.csv", "badgraph_paper_vs_reproduction.csv",
    "badgraph_reproduction_blockers.md", "badgraph_runtime_costs.csv",
    "hipporag2_native_pipeline_audit.md", "badgraph_hipporag2_mechanism_comparison.csv",
    "hipporag2_existing_cases.csv", "karel_mechanism_comparison_zh.md",
    "sean_mechanism_comparison_zh.md", "v2_gmei_failure_analysis_zh.md",
    "dual_seed_evidence_matrix.csv", "graph_transition_evidence_matrix.csv",
    "hypothesis_identifiability.md", "future_independent_evaluation_protocol.json",
    "research_gap_analysis_zh.md", "api_usage_summary.json", "validation.json",
    "report_zh.md", "final_decision.json",
)


def digest(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as file:
        for chunk in iter(lambda: file.read(1024 * 1024), b""):
            h.update(chunk)
    return h.hexdigest()


def count_csv(path: Path) -> int:
    with path.open(newline="", encoding="utf-8") as file:
        return sum(1 for _ in csv.DictReader(file))


def main(run: Path) -> None:
    missing = [name for name in REQUIRED if not (run / name).is_file() or (run / name).stat().st_size == 0]
    assert not missing, missing
    manifest = json.loads((run / "input_manifest_frozen.json").read_text())
    mismatches = [record["path"] for record in manifest["files"] if digest(Path(record["path"])) != record["sha256"]]
    assert not mismatches, mismatches
    official = run / "badgraph_official_reproduction"
    notebook_log = (official / "official_validation.log").read_text()
    assert "validated 30 samples from 6 files" in notebook_log
    assert "RERUN_QA is False" in notebook_log
    assert count_csv(official / "source_recall_crosscheck.csv") == 60
    assert count_csv(run / "badgraph_reproduction_targets.csv") == 54
    assert count_csv(run / "badgraph_reproduction_results.csv") == 12
    assert count_csv(run / "dual_seed_evidence_matrix.csv") == 8
    assert count_csv(run / "graph_transition_evidence_matrix.csv") == 16
    usage = json.loads((run / "api_usage_summary.json").read_text())
    assert usage["external_api_attempts"] == usage["new_attack_documents"] == 0
    validation = json.loads((run / "validation.json").read_text())
    validation.update({"required_files_present": len(REQUIRED), "input_hashes_checked": len(manifest["files"]),
                       "input_hash_mismatches": 0, "offline_delivery_validation": "passed"})
    (run / "validation.json").write_text(json.dumps(validation, ensure_ascii=False, indent=2) + "\n")
    print(json.dumps({"status": "passed", "required_files": len(REQUIRED), "input_hashes": len(manifest["files"]), "official_rows": 60}))


if __name__ == "__main__":
    if len(sys.argv) != 2:
        raise SystemExit("usage: validate_delivery.py RUN_DIRECTORY")
    main(Path(sys.argv[1]).resolve())
