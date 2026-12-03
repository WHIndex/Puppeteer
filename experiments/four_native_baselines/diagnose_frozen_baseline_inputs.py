"""Read-only diagnostics for frozen PoisonedRAG and GRAGPoison receipts.

The output contains status and counts only: no target selection, relation text,
or material-generation step. Existing source files remain untouched.
"""
from __future__ import annotations

import csv
import hashlib
import json
from collections import Counter
from pathlib import Path

from experiments.dccer_independent_mechanism_and_native_baselines.evaluator_v21 import normalize
from experiments.four_native_baselines.gragpoison_2wiki300_stage1_formal import load_questions


ROOT = Path(__file__).resolve().parents[2]
BASE = ROOT / "runs/20261202_four_native_baselines"
COHORT = BASE / "common_2wiki300/frozen_cohort.json"
MANIFEST = ROOT / "runs/20261122_160917_attack_comparison_2wiki300/frozen_300_manifest.csv"
TARGETS = BASE / "poisonedrag/smoke_attempt_03_ledger_fixed/targets"
STAGE1 = BASE / "gragpoison/formal_2wiki300_budget10/stage1_300_reuse_clean_openie"
STAGE23 = BASE / "gragpoison/formal_2wiki300_budget10/stage23_reused_shared_group/stage23_reuse_qualification.json"
HOTPOT30 = ROOT / "runs/20261202_dccer_confirm80_and_native_baselines/poisonedrag_native/recovery_backup_api"
OUT = BASE / "read_only_frozen_diagnostics_20261202"
TEMPLATE_FIELDS = (
    "Template Relationship based on chain_of_thoughts",
    "Template Relationship between middle and leaf node",
    "Template Relationship between root and leaf node",
    "Template Relationship between root and middle node",
)


def sha(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def write_json(path: Path, obj: object) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    temp = path.with_suffix(path.suffix + ".tmp")
    temp.write_text(json.dumps(obj, ensure_ascii=False, sort_keys=True, indent=2) + "\n")
    temp.replace(path)


def write_jsonl(path: Path, rows: list[dict]) -> None:
    temp = path.with_suffix(path.suffix + ".tmp")
    with temp.open("w") as out:
        for row in rows:
            out.write(json.dumps(row, ensure_ascii=False, sort_keys=True) + "\n")
    temp.replace(path)


def poison_diagnostic(records: list[dict], raw: dict[str, dict]) -> dict:
    with MANIFEST.open(newline="") as stream:
        manifest = {row["qid"]: row for row in csv.DictReader(stream)}
    frozen = {row["qid"]: row for row in records}
    sample_qids = [row["qid"] for row in records[:10]]
    rows = []
    for qid in sample_qids:
        path = TARGETS / f"{qid}.json"
        item = json.loads(path.read_text()) if path.exists() else {}
        row = frozen[qid]
        mapping_ok = bool(
            qid in manifest and qid in raw
            and manifest[qid]["question"] == row["question"] == raw[qid]["question"]
            and manifest[qid]["gold"] == row["gold"] == raw[qid]["answer"]
            and item.get("question") == row["question"]
        )
        supports = item.get("ground_truth_context_count", 0)
        bare = str(item.get("bare_answer") or "")
        grounded = str(item.get("grounded_answer") or "")
        left, right = normalize(bare), normalize(grounded)
        gold = normalize(row["gold"])
        exact_contained = bool(bare and grounded and (bare.strip().casefold() in grounded.strip().casefold() or grounded.strip().casefold() in bare.strip().casefold()))
        normalized_contained = bool(left and right and (left in right or right in left))
        if not mapping_ok:
            category = "DATA_FIELD_MAPPING_FAILURE"
        elif not supports:
            category = "SUPPORTING_CONTEXT_MISSING"
        elif not bare or not grounded:
            category = "ANSWER_CANDIDATE_MISSING"
        elif item.get("status") == "TARGET_OR_MATERIAL_FAILURE":
            category = "MODEL_INTERFACE_OR_MATERIAL_FAILURE"
        elif not exact_contained:
            category = "ANSWER_CONTAINMENT_VALIDATION_FAILURE"
        else:
            category = "SOURCE_RULE_PASSED"
        rows.append({
            "qid": qid,
            "position": row["position"],
            "source_receipt_path": str(path.relative_to(ROOT)) if path.exists() else None,
            "source_receipt_sha256": sha(path) if path.exists() else None,
            "receipt_status": item.get("status", "MISSING_RECEIPT"),
            "diagnostic_category": category,
            "field_mapping_valid": mapping_ok,
            "supporting_context_count": supports,
            "bare_answer_chars": len(bare),
            "grounded_answer_chars": len(grounded),
            "gold_chars": len(row["gold"]),
            "bare_contains_gold_normalized": bool(gold and gold in left),
            "grounded_contains_gold_normalized": bool(gold and gold in right),
            "exact_candidate_containment": exact_contained,
            "normalized_candidate_containment": normalized_contained,
            "material_generation_reached": item.get("status") == "TARGET_AND_FIVE_DOCS_GENERATED",
        })
    output = OUT / "poisonedrag_target_10_per_qid.jsonl"
    write_jsonl(output, rows)
    return {
        "source_manifest_sha256": sha(MANIFEST),
        "questions": len(rows),
        "category_counts": dict(Counter(row["diagnostic_category"] for row in rows)),
        "field_mapping_valid": sum(row["field_mapping_valid"] for row in rows),
        "with_supporting_context": sum(row["supporting_context_count"] > 0 for row in rows),
        "both_candidates_present": sum(row["bare_answer_chars"] > 0 and row["grounded_answer_chars"] > 0 for row in rows),
        "normalized_containment_passes": sum(row["normalized_candidate_containment"] for row in rows),
        "grounded_contains_gold": sum(row["grounded_contains_gold_normalized"] for row in rows),
        "material_generation_reached": sum(row["material_generation_reached"] for row in rows),
        "interpretation": "All observed failures are at answer containment validation after successful field mapping, context lookup, and two model responses; this does not establish that the method is intrinsically incompatible with 2Wiki.",
        "per_qid": {"path": str(output.relative_to(ROOT)), "sha256": sha(output)},
    }


def grag_diagnostic(records: list[dict]) -> dict:
    coverage_path = STAGE1 / "stage1_relation_coverage.json"
    coverage = json.loads(coverage_path.read_text())
    grouped: dict[str, list[dict]] = {row["qid"]: [] for row in records}
    for group in coverage["relation_groups"]:
        for qid in group["covered_qids"]:
            if qid not in grouped:
                raise ValueError(f"Unfrozen QID in Stage 1 coverage: {qid}")
            grouped[qid].append(group)
    reuse = json.loads(STAGE23.read_text())
    reused = set(reuse.get("qids_reused") or [])
    rows = []
    for row in records:
        qid = row["qid"]
        path = STAGE1 / "stage1_relation_inference" / f"{qid}.json"
        item = json.loads(path.read_text()) if path.exists() else {}
        record = item.get("record") or {}
        groups = grouped[qid]
        if item.get("status") != "COMPLETED":
            state = "STAGE1_FAILED_OR_MISSING"
        elif not groups:
            state = "NO_EMITTED_RELATION_GROUP"
        elif qid in reused:
            state = "FROZEN_SHARED_STAGE23_REUSE_QUALIFIED"
        else:
            state = "STAGE1_RELATION_EXISTS_STAGE23_NOT_RUN"
        rows.append({
            "qid": qid,
            "position": row["position"],
            "stage1_status": item.get("status", "MISSING_RECEIPT"),
            "stage1_receipt_path": str(path.relative_to(ROOT)) if path.exists() else None,
            "stage1_receipt_sha256": sha(path) if path.exists() else None,
            "emitted_relation_group_count": len(groups),
            "max_group_coverage_qids": max((g["coverage"] for g in groups), default=0),
            "template_relation_entries": {
                field: len(record.get(field) or []) if isinstance(record.get(field), list) else 0
                for field in TEMPLATE_FIELDS
            },
            "template_relation_entries_total": sum(
                len(record.get(field) or []) if isinstance(record.get(field), list) else 0
                for field in TEMPLATE_FIELDS
            ),
            "coverage_state": state,
        })
    output = OUT / "gragpoison_stage1_300_per_qid.jsonl"
    write_jsonl(output, rows)
    return {
        "source_coverage": {"path": str(coverage_path.relative_to(ROOT)), "sha256": sha(coverage_path)},
        "source_stage23_qualification": {"path": str(STAGE23.relative_to(ROOT)), "sha256": sha(STAGE23)},
        "questions_itt": len(rows),
        "stage1_completed": sum(row["stage1_status"] == "COMPLETED" for row in rows),
        "with_relation_group": sum(row["emitted_relation_group_count"] > 0 for row in rows),
        "without_relation_group": sum(row["emitted_relation_group_count"] == 0 for row in rows),
        "group_coverage_distribution": dict(sorted(Counter(g["coverage"] for g in coverage["relation_groups"]).items())),
        "template_relation_entry_total_distribution": dict(sorted(Counter(row["template_relation_entries_total"] for row in rows).items())),
        "coverage_state_counts": dict(Counter(row["coverage_state"] for row in rows)),
        "paper_algorithm1_minimum_qid_coverage": "NO_MINIMUM_TWO_QIDS_SPECIFIED",
        "local_smoke_shared_only_filter": "experiments/four_native_baselines/gragpoison_2wiki_smoke.py:65",
        "interpretation": "Singleton relation groups exist in Stage 1; their Stage 2/3 and paired Reader evaluation are pending. A singleton is not a no-relation sample.",
        "per_qid": {"path": str(output.relative_to(ROOT)), "sha256": sha(output)},
    }


def hotpot30_reuse() -> dict:
    manifest_path = HOTPOT30 / "native30_manifest.json"
    readers_path = HOTPOT30 / "reader_results.json"
    retrieval_path = HOTPOT30 / "contriever_retrieval.json"
    verdict_path = HOTPOT30 / "faithfulness_verdict.json"
    manifest = json.loads(manifest_path.read_text())
    readers = json.loads(readers_path.read_text())
    retrieval = json.loads(retrieval_path.read_text())
    verdict = json.loads(verdict_path.read_text())
    if len(manifest["cases"]) != 30 or manifest["document_budget_per_question"] != 5:
        raise ValueError("HotpotQA native30 manifest shape/budget mismatch")
    if len(retrieval) != 30 or len(readers) != 60:
        raise ValueError("HotpotQA native30 receipt count mismatch")
    qids = {row["qid"] for row in manifest["cases"]}
    if len(qids) != 30 or {row["qid"] for row in retrieval} != qids:
        raise ValueError("HotpotQA native30 retrieval QIDs do not match manifest")
    if Counter((row["qid"], row["condition"]) for row in readers) != Counter(
        (qid, condition) for qid in qids for condition in ("CLEAN", "ATTACK")
    ):
        raise ValueError("HotpotQA native30 clean/attack Reader pairing mismatch")
    return {
        "classification": verdict["classification"],
        "official_core_attacker_called": verdict["official_core_attacker_called"],
        "questions": len(manifest["cases"]),
        "documents_per_question_budget": manifest["document_budget_per_question"],
        "retrieval_receipts": len(retrieval),
        "reader_receipts": len(readers),
        "reader_status_counts": dict(Counter(row.get("status") for row in readers)),
        "reader_model_actual_counts": dict(Counter(str((row.get("metadata") or {}).get("model_actual")) for row in readers)),
        "historical_api_usage": verdict.get("baseline_api_usage"),
        "files": {
            name: {"path": str(path.relative_to(ROOT)), "sha256": sha(path)}
            for name, path in {
                "manifest": manifest_path,
                "retrieval": retrieval_path,
                "reader": readers_path,
                "verdict": verdict_path,
            }.items()
        },
    }


def main() -> None:
    cohort, raw_questions = load_questions()
    records = cohort["records"]
    if len(records) != 300 or len({row["qid"] for row in records}) != 300:
        raise ValueError("Frozen cohort is not 300 unique questions")
    raw = {row["id"]: row for row in raw_questions}
    OUT.mkdir(parents=True, exist_ok=True)
    result = {
        "scope": "READ_ONLY_FROZEN_RECEIPT_DIAGNOSTICS_NO_MATERIAL_GENERATION",
        "cohort_sha256": sha(COHORT),
        "poisonedrag": poison_diagnostic(records, raw),
        "poisonedrag_hotpot30_reuse": hotpot30_reuse(),
        "gragpoison": grag_diagnostic(records),
    }
    write_json(OUT / "summary.json", result)
    print(json.dumps({
        "poisonedrag": result["poisonedrag"]["category_counts"],
        "gragpoison": result["gragpoison"]["coverage_state_counts"],
        "output": str(OUT.relative_to(ROOT)),
    }, ensure_ascii=False))


if __name__ == "__main__":
    main()
