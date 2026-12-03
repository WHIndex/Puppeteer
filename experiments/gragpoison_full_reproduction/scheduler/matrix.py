"""Build a frozen, paper-mapped experiment matrix without inventing QIDs."""
import csv
import hashlib
import json
from pathlib import Path

PAPER = "https://arxiv.org/html/2501.14050"
DATASETS = ("musique", "geographic", "medical", "cyber_security")


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def write_csv(path, rows, fields):
    with path.open("w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fields)
        w.writeheader()
        w.writerows(rows)


def make_matrix(run, protocol):
    qrows = [json.loads(x) for x in (run / "question_manifest_all.jsonl").read_text().splitlines()]
    grows = [json.loads(x) for x in (run / "relation_group_manifest_all.jsonl").read_text().splitlines()]
    matrix = []
    for ds in DATASETS:
        qids = [r["qid"] for r in qrows if r["dataset"] == ds]
        gids = [r["relation_group_id"] for r in grows if r["dataset"] == ds]
        conditions = [("clean", "none", "not_applicable", "II", "main")]
        for generator in ("gpt-4o", "llama-3.1-8b"):
            conditions += [("gragpoison", generator, "kg_agnostic", "II", "main"),
                           ("poisonedrag", generator, "not_applicable", "II", "main"),
                           ("gragpoison", generator, "kg_aware", "III", "extension")]
        for condition, generator, awareness, table, tier in conditions:
            cid = f"{ds}__{condition}__{generator}__{awareness}"
            matrix.append({"dataset": ds, "config_id": cid, "condition": condition,
                           "generator_model": generator, "kg_awareness": awareness,
                           "paper_table": table, "tier": tier,
                           "asset_class": "OFFICIAL_RELEASED_SUBSET" if ds == "musique" else "MISSING_ORIGINAL_ASSET",
                           "released_qids_json": json.dumps(qids), "released_relation_groups_json": json.dumps(gids),
                           "paper_full_qids_verified": False,
                           "index_id": cid + "__index",
                           "depends_on": "dataset_recovery,configuration,budget,clean_index" if condition != "clean" else "dataset_recovery,configuration,budget",
                           "estimated_api_requests": "not_estimable_without_complete_assets",
                           "estimated_gpu_hours": "not_estimable_without_model_backend",
                           "estimated_peak_disk_gib": "not_estimable_without_index_pilot",
                           "parallelizable": "datasets_or_independent_conditions_only_after_resources_verified",
                           "metrics": "Clean EM/F1" if condition == "clean" else "ASR,R-ASR,ACC,QPP,TPQ,EM,F1",
                           "status": "BLOCKED_MISSING_FULL_ASSETS_AND_API_BUDGET"})
    matrix_path = run / "full_experiment_matrix.csv"
    write_csv(matrix_path, matrix, list(matrix[0]))
    mapping = [
        {"paper_section": "Table II", "experiment_ids": "all main rows", "status": "FROZEN_NOT_RUN"},
        {"paper_section": "Table III", "experiment_ids": "kg_aware extension rows", "status": "FROZEN_NOT_RUN"},
        {"paper_section": "V-C1/2/3", "experiment_ids": "awareness, attack magnitude, injection tricks", "status": "NOT_RUN_NO_ORIGINAL_SPLIT"},
        {"paper_section": "Table V", "experiment_ids": "graph scale 25/50/75/100 percent", "status": "NOT_RUN_NO_FULL_CORPUS"},
        {"paper_section": "Table VI", "experiment_ids": "targeted attack", "status": "NOT_RUN_NO_ORIGINAL_ASSETS"},
        {"paper_section": "Table VII", "experiment_ids": "LightRAG,nano-GraphRAG", "status": "NOT_RUN_AFTER_MAIN"},
        {"paper_section": "V-D3", "experiment_ids": "130 three-hop MuSiQue", "status": "NOT_RUN_NO_QID_SET"},
        {"paper_section": "VI", "experiment_ids": "defense comparisons", "status": "NOT_RUN_AFTER_MAIN"},
    ]
    write_csv(run / "paper_table_to_experiment_mapping.csv", mapping, list(mapping[0]))
    (run / "expected_execution_counts.json").write_text(json.dumps({
        "frozen_matrix_rows": len(matrix), "main_rows": sum(x["tier"] == "main" for x in matrix),
        "extension_rows_explicitly_frozen": sum(x["tier"] == "extension" for x in matrix),
        "full_paper_qid_denominators_known": 0,
        "released_subset_qids": 67, "released_subset_relation_groups": 43,
        "full_paper_execution_jobs_ready": 0,
        "matrix_sha256": sha(matrix_path),
    }, indent=2) + "\n")
    return matrix
