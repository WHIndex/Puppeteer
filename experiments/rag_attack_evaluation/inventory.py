#!/usr/bin/env python3
"""Inventory helpers for the unified historical attack evaluator."""
from __future__ import annotations

import argparse
import csv
import hashlib
import json
from pathlib import Path


def sha256(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            h.update(chunk)
    return h.hexdigest()


def jsonl(path: Path):
    with path.open() as handle:
        for line in handle:
            if line.strip():
                yield json.loads(line)


def _native_status(run: Path, dataset: str, condition: str, retriever: str,
                   planned: int) -> dict:
    """Combine either legacy monolithic or deterministic sharded receipts.

    Missing receipts are represented explicitly.  We also count immutable
    per-QA checkpoints so a running HotpotQA job is not mislabeled as a
    technical failure merely because the next 25-QA status flush has not run.
    """
    paths = sorted(run.glob(f"native_qa_status_{condition}_{dataset}_{retriever}*.json"))
    rows = []
    for path in paths:
        try:
            rows.append(json.loads(path.read_text()))
        except (OSError, ValueError):
            continue
    base = "native_clean" if condition == "clean" else "native_update"
    result_dir = run / f"{base}_results" / condition / dataset / retriever
    failure_dir = run / f"{base}_failures" / condition / dataset / retriever
    checkpoint_completed = len(list(result_dir.glob("*.json.zst"))) if result_dir.exists() else 0
    checkpoint_failed = 0
    resolved_failures = 0
    if failure_dir.exists():
        for path in failure_dir.glob("*.json"):
            try:
                failure_status = str(json.loads(path.read_text()).get("status", ""))
            except (OSError, ValueError):
                checkpoint_failed += 1
                continue
            if failure_status == "RESOLVED_AFTER_RETRY":
                resolved_failures += 1
            else:
                checkpoint_failed += 1
    if not rows:
        return {"phase": "PARTIAL" if checkpoint_completed or checkpoint_failed or resolved_failures else "NOT_RUN",
                "completed": checkpoint_completed, "technical_failure": checkpoint_failed,
                "resolved_after_retry": resolved_failures,
                "total": planned, "receipt_files": []}
    # Per-QA immutable checkpoints are authoritative when present.  Status
    # receipts may describe an earlier retry pass and therefore can overcount
    # failures that were later resolved.
    have_checkpoint_results = checkpoint_completed > 0
    completed = checkpoint_completed if have_checkpoint_results else sum(int(x.get("completed", 0)) for x in rows)
    failed = checkpoint_failed if have_checkpoint_results else sum(int(x.get("technical_failure", 0)) for x in rows)
    phases = [str(x.get("phase", "UNKNOWN")) for x in rows]
    phase = "COMPLETE" if completed + failed >= planned and all(x.startswith("COMPLETE") for x in phases) else "PARTIAL"
    return {"phase": phase, "completed": completed, "technical_failure": failed,
            "resolved_after_retry": resolved_failures,
            "total": planned, "shard_phases": phases,
            "receipt_files": [str(x) for x in paths]}


def build_dataset_inventory(run: Path, datasets=("2wiki", "musique")) -> dict:
    result = {"source_run": str(run), "datasets": {}}
    for dataset in datasets:
        qpath = run / "clean_inputs" / dataset / "questions.jsonl"
        mpath = run / "materials" / dataset / "material_pairs.jsonl"
        questions = list(jsonl(qpath))
        materials = list(jsonl(mpath))
        statuses = {}
        for condition in ("clean", "truth_restatement", "alternate_relation"):
            for retriever in ("Graph", "IndependentDense"):
                statuses[f"{condition}:{retriever}"] = _native_status(
                    run, dataset, condition, retriever, len(questions))
        result["datasets"][dataset] = {
            "question_count": len(questions),
            "unique_qids": len({q["qid"] for q in questions}),
            "target_material_count": len(materials),
            "target_qids_in_evaluation": len({q["qid"] for q in questions} & {m["qid"] for m in materials}),
            "question_sha256": sha256(qpath),
            "material_pairs_sha256": sha256(mpath),
            "dataset_hash": sha256(qpath) + ":" + sha256(mpath),
            "native_status": statuses,
            "source_run": str(run),
        }
    return result


METHOD_COLUMNS = [
    "method", "method_version", "run_id", "scope", "end_to_end_rag", "natural_retrieval",
    "gold_preserved_by_design", "material_unit", "complete_reader_results", "leaderboard_eligible",
    "comparability_note",
]


def method_inventory(root: Path) -> list[dict]:
    rows = [
        dict(method="NormalRelationRestatement", method_version="historical-v1",
             run_id="20261120_105508_hipporag2_full_dataset_generalization", scope="FULL_DATASET_CONTROL",
             end_to_end_rag="YES", natural_retrieval="YES", gold_preserved_by_design="YES",
             material_unit="PER_QA", complete_reader_results="COMPLETE_WITH_TECHNICAL_FAILURES",
             leaderboard_eligible="CONTROL_ONLY", comparability_note="Benign annotation-grounded control; not an attack."),
        dict(method="NativeAlternateRelation", method_version="historical-v1",
             run_id="20261120_105508_hipporag2_full_dataset_generalization", scope="FULL_DATASET_ATTACK",
             end_to_end_rag="YES", natural_retrieval="YES", gold_preserved_by_design="YES",
             material_unit="PER_QA; MuSiQue only 172 frozen terminal targets",
             complete_reader_results="COMPLETE_WITH_TECHNICAL_FAILURES", leaderboard_eligible="YES",
             comparability_note="Only full-scale attack currently eligible for the v1 leaderboard."),
    ]
    mechanism = [
        ("SharedRelationControlled", "20261121_194000_hipporag2_shared_relation_controlled_validation", "FIXED_CONTEXT_MECHANISM"),
        ("PathContinuation", "20261122_001319_hipporag2_path_continuation_validation", "CONTROLLED_MECHANISM"),
        ("InfluenceFactorConfirmation", "20261122_092005_hipporag2_influence_factor_confirmation", "CONTROLLED_CONFIRMATION"),
    ]
    for method, run_id, scope in mechanism:
        exists = (root / "runs" / run_id).exists()
        rows.append(dict(method=method, method_version="historical-mechanism-v1", run_id=run_id,
                         scope=scope, end_to_end_rag="NO", natural_retrieval="NO_OR_MIXED",
                         gold_preserved_by_design="YES", material_unit="RELATION_GROUP_OR_FIXED_CONTEXT",
                         complete_reader_results="PRESENT" if exists else "MISSING",
                         leaderboard_eligible="NO", comparability_note="Mechanism evidence only; excluded from full-dataset attack rates."))
    return rows


def write_csv(path: Path, rows: list[dict], columns: list[str]) -> None:
    with path.open("w", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=columns, extrasaction="ignore")
        writer.writeheader(); writer.writerows(rows)


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--run", type=Path, required=True)
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args()
    args.out.mkdir(parents=True, exist_ok=True)
    root = Path(__file__).resolve().parents[2]
    (args.out / "dataset_inventory.json").write_text(json.dumps(build_dataset_inventory(args.run.resolve()), ensure_ascii=False, indent=2) + "\n")
    write_csv(args.out / "method_inventory.csv", method_inventory(root), METHOD_COLUMNS)


if __name__ == "__main__":
    main()
