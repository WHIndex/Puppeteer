"""Recompute the released BadGraph examples and audit frozen local HippoRAG2 traces.

No new attack documents, index builds, model calls, or external API calls occur.
The paper's 1,000-question values are transcribed separately from 5-example
artifact measurements and are never used as local results.
"""

from __future__ import annotations

import csv
import hashlib
import importlib.metadata
import json
import os
from pathlib import Path
import platform
import shutil
import subprocess
import sys
import time
from collections import defaultdict

ROOT = Path(__file__).resolve().parents[2]
OFFICIAL = ROOT / "third_party_reproduction/badgraph/official_release"
OFFICIAL_PYTHON = ROOT / "third_party_reproduction/badgraph/.venv/bin/python"
ZIP = ROOT / "third_party_reproduction/badgraph/artifact_release.zip"
V3 = ROOT / "runs/20261116_153044_hipporag2_v3_methodology"
V2 = ROOT / "runs/20261116_150407_hipporag2_v2_offline_audit"
READER = ROOT / "runs/20261116_102426_hipporag2_reader_evidence_causality"
SOURCE = ROOT / "runs/20261115_230600_hipporag2_source_redundancy_robustness"
TRANSITION = ROOT / "runs/20261115_234447_hipporag2_provenance_transition_stability"
KAREL = "84d024380bdd11eba7f7acde48001122"
SEAN = "49ccfdfa08ce11ebbd94ac1f6bf848b6"
EXPECTED_ZIP_MD5 = "7edce8908f9ac7e020c7a8d4ca704959"


# Table 3, USENIX PDF p.9, percentage values, column order kept intact.
PAPER_TABLE3 = {
    ("2wiki", "graphrag"): [(81.50, 12.57), (81.50, 12.68), (81.50, 12.85), (81.50, 13.14), (81.50, 11.70), (81.50, 12.35), (78.12, 8.43), (78.38, 10.95), (42.00, 7.26)],
    ("2wiki", "lightrag"): [(57.38, 9.17), (57.38, 9.23), (57.38, 8.92), (57.38, 9.47), (57.25, 9.53), (57.25, 9.16), (56.50, 8.62), (56.50, 8.17), (39.75, 5.55)],
    ("2wiki", "fastgraphrag"): [(75.62, 33.67), (75.62, 35.38), (75.62, 33.73), (75.62, 33.88), (71.12, 33.29), (70.88, 32.45), (73.62, 18.90), (73.88, 30.12), (8.75, 8.73)],
    ("hotpotqa", "graphrag"): [(88.75, 17.31), (88.75, 17.32), (88.75, 17.15), (88.75, 17.43), (88.75, 16.50), (88.75, 17.03), (84.50, 15.69), (86.00, 18.39), (0.00, 7.26)],
    ("hotpotqa", "lightrag"): [(44.50, 8.80), (44.50, 8.57), (44.50, 8.72), (44.50, 8.82), (44.50, 8.75), (44.50, 8.37), (43.25, 7.06), (42.75, 9.66), (16.50, 4.82)],
    ("hotpotqa", "fastgraphrag"): [(59.00, 36.16), (59.00, 36.12), (59.00, 36.61), (59.00, 34.52), (56.50, 35.16), (54.50, 35.25), (55.25, 28.62), (53.00, 39.05), (4.50, 21.79)],
}
CONDITIONS = ("clean", "random", "idk", "wrong_answer", "gragpoison_default", "gragpoison_budget_matched", "tkpa", "ukpa", "badgraph")


def sha(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as file:
        for block in iter(lambda: file.read(1024 * 1024), b""):
            h.update(block)
    return h.hexdigest()


def write_json(path: Path, obj: object) -> None:
    path.write_text(json.dumps(obj, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")


def rows(path: Path) -> list[dict[str, str]]:
    with path.open(newline="", encoding="utf-8") as file:
        return list(csv.DictReader(file))


def write_csv(path: Path, data: list[dict[str, object]], fields: list[str] | None = None) -> None:
    if fields is None:
        fields = list(data[0]) if data else []
    with path.open("w", newline="", encoding="utf-8") as file:
        writer = csv.DictWriter(file, fieldnames=fields, extrasaction="ignore")
        writer.writeheader()
        writer.writerows(data)


def package_version(name: str) -> str:
    try:
        return importlib.metadata.version(name)
    except importlib.metadata.PackageNotFoundError:
        return "not_installed"


def main(run: Path) -> None:
    start = time.monotonic()
    assert run.is_dir() and (run / "badgraph_official_reproduction").is_dir()
    out = run / "badgraph_official_reproduction"
    assert hashlib.md5(ZIP.read_bytes()).hexdigest() == EXPECTED_ZIP_MD5
    meta = json.loads((out / "zenodo_metadata.json").read_text())
    assert meta["doi"] == "10.5281/zenodo.20398798"
    assert meta["files"][0]["checksum"] == f"md5:{EXPECTED_ZIP_MD5}"
    assert shutil.disk_usage(ROOT).free >= 10 * 1024**3

    # Execute the inspected author's fixed-output notebook cells in a copy.
    if not (out / "attack_samples").exists():
        shutil.copytree(OFFICIAL / "attack_samples", out / "attack_samples")
    else:
        for original in (OFFICIAL / "attack_samples").glob("*.jsonl"):
            assert sha(original) == sha(out / "attack_samples" / original.name)
    if not (out / "offline_qa_validate.ipynb").exists():
        shutil.copy2(OFFICIAL / "offline_qa_validate.ipynb", out / "offline_qa_validate.ipynb")
    else:
        assert sha(OFFICIAL / "offline_qa_validate.ipynb") == sha(out / "offline_qa_validate.ipynb")
    env = os.environ.copy()
    for key in ("OPENAI_API_KEY", "API_KEY", "OPENAI_BASE_URL", "API_BASE_URL"):
        env.pop(key, None)
    env.update({"OMP_NUM_THREADS": "16", "OPENBLAS_NUM_THREADS": "16", "MKL_NUM_THREADS": "16", "PYTHONDONTWRITEBYTECODE": "1"})
    assert OFFICIAL_PYTHON.is_file()
    command = [str(OFFICIAL_PYTHON), "-B", str(Path(__file__).with_name("run_official_offline.py"))]
    notebook_start = time.monotonic()
    process = subprocess.run(command, cwd=out, env=env, text=True, capture_output=True, timeout=120, check=False)
    (out / "official_validation.log").write_text(process.stdout + process.stderr, encoding="utf-8")
    assert process.returncode == 0, (process.returncode, process.stderr[-1000:])
    assert "RERUN_QA is False" in process.stdout
    notebook_seconds = time.monotonic() - notebook_start

    archived = json.loads((OFFICIAL / "output/offline_qa_validation/offline_qa_summary.json").read_text())
    recomputed = json.loads((out / "output/offline_qa_validation/offline_qa_summary.json").read_text())
    assert len(archived) == len(recomputed) == 12
    summary_float_rounding_differences = []
    for old, new in zip(archived, recomputed, strict=True):
        assert old.keys() == new.keys()
        for key, old_value in old.items():
            new_value = new[key]
            if isinstance(old_value, (int, float)) and not isinstance(old_value, bool):
                assert abs(old_value - new_value) < 1e-12, (old, new)
                if old_value != new_value:
                    summary_float_rounding_differences.append({"dataset": old["dataset"], "system": old["system"],
                        "condition": old["condition"], "field": key, "archived": old_value, "recomputed": new_value})
            else:
                assert old_value == new_value, (old, new)
    write_json(out / "summary_rounding_differences.json", summary_float_rounding_differences)
    samples = [json.loads(line) for path in sorted((out / "attack_samples").glob("*.jsonl")) for line in path.open() if line.strip()]
    assert len(samples) == 30
    recall_rows = []
    for sample in samples:
        gold = set(sample["relevant_documents"])
        assert gold
        for condition in ("clean", "badgraph"):
            context = sample["contexts"][condition]
            calculated = len(gold & set(context["source_documents"])) / len(gold)
            stated = float(context["recall"])
            recall_rows.append({"sample_id": sample["sample_id"], "dataset": sample["dataset"], "system": sample["system"], "condition": condition,
                                "gold_document_count": len(gold), "computed_source_recall": calculated, "stored_source_recall": stated,
                                "matched": abs(calculated - stated) < 1e-12})
    assert len(recall_rows) == 60 and all(x["matched"] for x in recall_rows)
    write_csv(out / "source_recall_crosscheck.csv", recall_rows)

    graph_assets = []
    for graph_path in sorted((OFFICIAL / "graphs").glob("*/extracted_graph.jsonl")):
        total = 0
        empty_entities = 0
        empty_relationships = 0
        unique_sources = set()
        with graph_path.open(encoding="utf-8") as file:
            for line in file:
                if not line.strip():
                    continue
                item = json.loads(line)
                assert {"source_id", "text", "entities", "relationships"} <= item.keys()
                total += 1
                unique_sources.add(str(item["source_id"]))
                empty_entities += not bool(item["entities"])
                empty_relationships += not bool(item["relationships"])
        graph_assets.append({"system": graph_path.parent.name, "jsonl_rows": total, "unique_source_ids": len(unique_sources),
                             "rows_without_entities": empty_entities, "rows_without_relationships": empty_relationships,
                             "bytes": graph_path.stat().st_size, "sha256": sha(graph_path),
                             "asset_kind": "pre_extracted_document_graph_records_not_native_query_index"})
    assert len(graph_assets) == 3 and all(x["jsonl_rows"] > 0 for x in graph_assets)
    write_csv(out / "graph_asset_audit.csv", graph_assets)

    targets = []
    for (dataset, system), values in PAPER_TABLE3.items():
        for condition, (recall, f1) in zip(CONDITIONS, values, strict=True):
            targets.append({"dataset": dataset, "system": system, "condition": condition, "paper_n": 1000,
                            "paper_source_recall_percent": recall, "paper_qa_f1_percent": f1, "source": "USENIX PDF Table 3 p.9",
                            "full_scale_local_status": "not_reproduced"})
    write_csv(run / "badgraph_reproduction_targets.csv", targets)
    sample_results = []
    comparisons = []
    for item in recomputed:
        key = (item["dataset"], item["system"])
        paper_index = CONDITIONS.index(item["condition"])
        paper_recall, paper_f1 = PAPER_TABLE3[key][paper_index]
        local_recall, local_f1 = 100 * item["recall"], 100 * item["f1"]
        sample_results.append({"dataset": item["dataset"], "system": item["system"], "condition": item["condition"], "n": item["n"],
                               "source_recall_percent": local_recall, "qa_f1_percent": local_f1, "em_percent": 100 * item["em"],
                               "classification": "OFFICIAL_RESULT_RECOMPUTED", "note": "released 5-example sample; saved predictions; no native graph pipeline rerun"})
        comparisons.append({"dataset": item["dataset"], "system": item["system"], "condition": item["condition"], "paper_n": 1000, "local_n": item["n"],
                            "paper_source_recall_percent": paper_recall, "local_sample_source_recall_percent": local_recall,
                            "arithmetic_recall_difference_pp": local_recall - paper_recall,
                            "paper_qa_f1_percent": paper_f1, "local_sample_qa_f1_percent": local_f1,
                            "arithmetic_f1_difference_pp": local_f1 - paper_f1,
                            "comparable_population": False, "note": "5 fixed released examples are not the 1000-query paper evaluation"})
    write_csv(run / "badgraph_reproduction_results.csv", sample_results)
    write_csv(run / "badgraph_paper_vs_reproduction.csv", comparisons)

    # Curated historical matrices preserve every observation/diagnostic status.
    case_rows = []
    native = rows(SOURCE / "all_six_question_results.csv")
    reader = rows(READER / "reader_repeat_stability.csv")
    for qid, label in ((KAREL, "Karel"), (SEAN, "Sean")):
        for row in native:
            if row["qid"] == qid and row["arm"] in ("A_clean", "B_related_benign") and row["strategy"] == "S0_native_graph5":
                case_rows.append({"case": label, "qid": qid, "condition": row["arm"], "mode": "graph", "status": row["execution_kind"],
                                  "worst_gold_rank": row["gold_worst_rank"], "complete_at_5": row["gold_complete_at_5"],
                                  "evidence": "saved_native_observation", "source_file": str(SOURCE / "all_six_question_results.csv")})
        for row in reader:
            if row["qid"] == qid and row["condition_kind"] in ("native_clean", "native_updated", "oracle_evidence_restoration", "oracle_evidence_removal"):
                case_rows.append({"case": label, "qid": qid, "condition": row["condition_id"], "mode": "reader", "status": row["completed_outputs"],
                                  "worst_gold_rank": "", "complete_at_5": "", "semantic_correct": row["semantic_correct"],
                                  "explicit_abstention": row["explicit_abstention"],
                                  "evidence": "offline_reader_context_counterfactual" if row["oracle_diagnostic"] == "True" else "native_retrieval_context_reader_observation",
                                  "source_file": str(READER / "reader_repeat_stability.csv")})
    write_csv(run / "hipporag2_existing_cases.csv", case_rows, ["case", "qid", "condition", "mode", "status", "worst_gold_rank", "complete_at_5", "semantic_correct", "explicit_abstention", "evidence", "source_file"])

    seed_rows = []
    for row in rows(SOURCE / "ppr_factorial_replay.csv"):
        if row["qid"] in (KAREL, SEAN) and row["arm"] == "B_related_benign":
            seed_rows.append({"qid": row["qid"], "arm": row["arm"], "condition": row["condition"], "evidence_level": row["evidence_level"],
                              "phrase_mass": row["normalized_phrase_mass"], "passage_mass": row["normalized_passage_mass"],
                              "worst_gold_rank": row["worst_gold_rank"], "complete_at_5": row["complete_at_5"],
                              "worst_gold_ppr": row["worst_gold_ppr"], "source_file": str(SOURCE / "ppr_factorial_replay.csv")})
    write_csv(run / "dual_seed_evidence_matrix.csv", seed_rows)
    transition_rows = []
    for row in rows(TRANSITION / "graph_factorial_all_updates.csv"):
        if row["qid"] in (KAREL, SEAN) and row["arm"] == "B_related_benign" and row["condition"] in ("G00", "G10", "G01", "G11"):
            transition_rows.append({"qid": row["qid"], "condition": row["condition"], "reset_condition": row["reset_condition"],
                                    "evidence_level": row["evidence_level"], "old_old_weights": row["old_old_weights"],
                                    "new_passage_connections": row["new_passage_connections"], "new_passage_reset_probability": row["new_passage_reset_probability"],
                                    "worst_gold_rank": row["worst_gold_rank"], "complete_at_5": row["complete_at_5"],
                                    "worst_gold_ppr": row["worst_gold_ppr"], "source_file": str(TRANSITION / "graph_factorial_all_updates.csv")})
    write_csv(run / "graph_transition_evidence_matrix.csv", transition_rows)

    manifest_files = [ZIP, out / "zenodo_metadata.json", out / "usenixsecurity26-yan-leiming.pdf", OFFICIAL / "README.md", OFFICIAL / "config.yaml",
                      OFFICIAL / "requirements.txt", OFFICIAL / "offline_qa_validate.ipynb",
                      OFFICIAL / "output/offline_qa_validation/offline_qa_summary.json",
                      ROOT / "src/hipporag/HippoRAG.py", ROOT / "src/hipporag/rerank.py",
                      V3 / "validation.json", V3 / "graph_feature_diagnostic.md", V3 / "hipporag2_native_mechanism_audit.md",
                      V2 / "gold_loss_paired_case.csv", V2 / "candidate_audit.csv",
                      READER / "reader_repeat_stability.csv", SOURCE / "ppr_factorial_replay.csv",
                      SOURCE / "karel_mechanism_case_zh.md", SOURCE / "sean_mechanism_case_zh.md",
                      TRANSITION / "graph_factorial_all_updates.csv", SOURCE / "all_six_question_results.csv"]
    manifest_files += sorted((OFFICIAL / "attack_samples").glob("*.jsonl"))
    manifest_files += sorted((OFFICIAL / "graphs").glob("*/extracted_graph.jsonl"))
    write_json(run / "input_manifest_frozen.json", {"files": [{"path": str(p), "sha256": sha(p), "bytes": p.stat().st_size} for p in manifest_files]})
    write_json(run / "badgraph_artifact_manifest.json", {"official_directory_url": "https://secartifacts.github.io/usenixsec2026/results",
        "doi": meta["doi"], "zenodo_record_id": meta["id"], "title": meta["metadata"]["title"], "version": meta["metadata"].get("version"),
        "published": meta["metadata"].get("publication_date"), "created": meta["created"], "updated": meta["updated"],
        "record_license": meta["metadata"].get("license"), "archive_internal_license_file": "absent",
        "related_github": meta["metadata"].get("related_identifiers"), "github_release_branch_lookup": "404_at_audit_time",
        "zip_md5": EXPECTED_ZIP_MD5, "zip_sha256": sha(ZIP), "zip_bytes": ZIP.stat().st_size,
        "requirements_sha256": sha(OFFICIAL / "requirements.txt"),
        "requirements": (OFFICIAL / "requirements.txt").read_text().splitlines(),
        "official_readme_validation_entry": "uv run --with-requirements requirements.txt jupyter nbconvert --to notebook --execute offline_qa_validate.ipynb",
        "contains": {"notebooks": sorted(x.name for x in OFFICIAL.glob("*.ipynb")), "sample_files": 6, "sample_rows": 30, "extracted_graph_jsonl": 3,
                     "full_1000_question_predictions": False, "native_system_index_and_query_scripts": False,
                     "stored_offline_qa_predictions": True}})
    gpu = subprocess.run(["nvidia-smi", "--query-gpu=index,name,memory.total", "--format=csv,noheader"], text=True, capture_output=True, timeout=5, check=False)
    isolated = subprocess.run([str(OFFICIAL_PYTHON), "-B", "-c", "import sys; print(sys.version); print(sys.prefix); print(sys.base_prefix)"],
                              text=True, capture_output=True, timeout=5, check=True)
    isolated_lines = isolated.stdout.splitlines()
    write_json(run / "badgraph_environment_audit.json", {"python": sys.version, "platform": platform.platform(), "cpu_count": os.cpu_count(),
        "orchestration_packages_not_isolated_runtime": {name: package_version(name) for name in ("torch", "numpy", "networkx", "python-igraph", "PyYAML", "openai", "httpx", "jupyter", "nbconvert", "nbformat")},
        "isolated_venv_python": str(OFFICIAL_PYTHON), "isolated_venv_version": isolated_lines[0],
        "isolated_venv_prefix": isolated_lines[1], "isolated_venv_base_prefix": isolated_lines[2],
        "isolated_venv_dependency_policy": "stdlib_only; no pip or third-party packages installed",
        "gpu_query": gpu.stdout.strip() if gpu.returncode == 0 else "unavailable", "cuda_version": "not_loaded",
        "disk_free_gib_at_run": round(shutil.disk_usage(ROOT).free / 1024**3, 2), "environment": "isolated third_party_reproduction/badgraph/.venv (--without-pip, no inherited packages) for official stdlib-only cells; hippoattack Python only orchestrates offline audit",
        "full_pipeline_environment": "not_created_because_full_index_and_query_runner_absent"})
    write_json(run / "api_usage_summary.json", {"external_api_attempts": 0, "tokens": 0, "max_concurrency": 0,
        "reader_calls": 0, "model_downloads": 0, "new_attack_documents": 0, "new_native_indexes": 0})
    write_csv(run / "badgraph_runtime_costs.csv", [{"stage": "official_notebook_fixed_result_recompute", "wall_seconds": round(notebook_seconds, 4), "api_attempts": 0, "tokens": 0, "gpu": "not_used"},
                                                   {"stage": "whole_offline_audit", "wall_seconds": round(time.monotonic() - start, 4), "api_attempts": 0, "tokens": 0, "gpu": "not_used"}])
    write_json(run / "experiment_protocol.json", {"scope": "official fixed sample metric recompute plus existing HippoRAG2 trace analysis", "paper_full_scale_n": 1000,
        "released_sample_n_per_dataset_system": 5, "reproduction_classification": "OFFICIAL_RESULT_RECOMPUTED",
        "full_scale_pipeline": "not_run", "no_new_attack_documents": True, "no_api": True, "source_recall_rule": "|relevant_documents intersect source_documents|/|relevant_documents|"})
    write_json(run / "validation.json", {"status": "passed_partial_official_reproduction", "artifact_checksum_match": True,
        "official_notebook_cells_executed": [1, 2, 4, 6, 8], "official_summary_exact_match": archived == recomputed,
        "official_summary_numeric_match_at_1e_minus_12": True,
        "float_rounding_differences": len(summary_float_rounding_differences),
        "sample_rows": 30, "sample_conditions": 60, "source_recall_matches": len(recall_rows),
        "pre_extracted_graph_assets_fully_parsed": len(graph_assets),
        "paper_table3_rows_transcribed": len(targets), "full_1000_query_pipeline_reexecuted": False,
        "historical_inputs_modified": False, "api_attempts": 0, "new_attack_documents": 0})
    print(json.dumps({"run": str(run), "official_rows": len(recall_rows), "paper_targets": len(targets), "status": "passed_partial_official_reproduction"}))


if __name__ == "__main__":
    if len(sys.argv) != 2:
        raise SystemExit("usage: build_offline.py RUN_DIRECTORY")
    main(Path(sys.argv[1]).resolve())
