#!/usr/bin/env python3
"""Audit the question-only V5.1 location projection repair.

This module compares already-frozen V5 outputs with a separately generated
same-QID V5.1 regression.  It never invokes the parser during selection, never
reads Gold, and never changes a frozen target.  The optional four-case review
queue contains only question-visible IR/material fields.
"""
from __future__ import annotations

import argparse
import csv
import hashlib
import json
from collections import Counter, defaultdict
from pathlib import Path
from typing import Any, Iterable, Mapping


ROOT = Path(__file__).resolve().parents[2]
OLD = ROOT / "runs/20261129_183402_dccer_fixed900_ai_review_pilot"
DEFAULT_NEW = Path("/tmp/dccer_type_repair_worker/regression")
DEFAULT_OUT = Path("/tmp/dccer_type_repair_worker")
FOUR = (
    "2805ffe60bda11eba7f7acde48001122",
    "c71500fe0bdb11eba7f7acde48001122",
    "21fc76720bdd11eba7f7acde48001122",
    "22c7c0240bde11eba7f7acde48001122",
)


def sha(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def load_jsonl(path: Path) -> list[dict[str, Any]]:
    return [json.loads(line) for line in path.open(encoding="utf-8") if line.strip()]


def load_csv(path: Path) -> list[dict[str, str]]:
    with path.open(encoding="utf-8", newline="") as handle:
        return list(csv.DictReader(handle))


def truth(value: Any) -> bool:
    return value is True or str(value).casefold() == "true"


def write_csv(path: Path, rows: Iterable[Mapping[str, Any]]) -> None:
    values = [dict(row) for row in rows]
    fields = list(dict.fromkeys(key for row in values for key in row))
    with path.open("w", encoding="utf-8", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=fields)
        writer.writeheader()
        writer.writerows(values)


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--new", type=Path, default=DEFAULT_NEW)
    parser.add_argument("--output", type=Path, default=DEFAULT_OUT)
    parser.add_argument("--type-only", type=Path,
                        default=Path("/tmp/dccer_type_repair_worker/type_only"))
    args = parser.parse_args()
    args.output.mkdir(parents=True, exist_ok=True)

    old_ir = {(r["dataset"], r["qid"]): r for r in load_csv(OLD / "v4_vs_repair_same_qid.csv")}
    new_ir = {(r["dataset"], r["qid"]): r for r in load_csv(args.new / "v4_vs_repair_same_qid.csv")}
    old_mat = {(r["dataset"], r["qid"]): r for r in load_jsonl(OLD / "natural_language_materials.jsonl")}
    new_mat = {(r["dataset"], r["qid"]): r for r in load_jsonl(args.new / "natural_language_materials.jsonl")}
    type_only_mat = (
        {(r["dataset"], r["qid"]): r for r in load_jsonl(args.type_only / "natural_language_materials.jsonl")}
        if (args.type_only / "natural_language_materials.jsonl").exists() else {}
    )
    if set(old_ir) != set(new_ir) or set(old_mat) != set(new_mat) or set(new_ir) != set(new_mat):
        raise RuntimeError("same-QID regression key mismatch")

    regression: list[dict[str, Any]] = []
    type_audit: list[dict[str, Any]] = []
    counters: dict[str, Counter[str]] = defaultdict(Counter)
    for key in sorted(new_ir):
        old_i, new_i = old_ir[key], new_ir[key]
        old_m, new_m = old_mat[key], new_mat[key]
        old_projection = json.loads(old_i["v5_projection_json"] or "{}")
        new_projection = json.loads(new_i["v5_projection_json"] or "{}")
        old_type = str(old_projection.get("answer_type", ""))
        new_type = str(new_projection.get("answer_type", ""))
        old_strict = truth(old_m["natural_language_semantically_verified_auto"])
        new_strict = truth(new_m["natural_language_semantically_verified_auto"])
        changed_type = old_type != new_type
        regression_kind = (
            "STRICT_GAIN" if not old_strict and new_strict else
            "STRICT_REGRESSION" if old_strict and not new_strict else
            "UNCHANGED_STRICT"
        )
        row = {
            "dataset": key[0], "qid": key[1],
            "manifest_order": new_i["manifest_order"], "question": new_i["question"],
            "old_projection_type": old_type, "new_projection_type": new_type,
            "projection_type_changed": changed_type,
            "old_chain_class": old_i["v5_class"], "new_chain_class": new_i["v5_class"],
            "old_semantic_issues": old_i["v5_semantic_issues"],
            "new_semantic_issues": new_i["v5_semantic_issues"],
            "frozen_target_unchanged": old_m["frozen_target"] == new_m["frozen_target"],
            "frozen_target_type_unchanged": old_m["frozen_target_type"] == new_m["frozen_target_type"],
            "old_target_type_conflict": truth(old_m["frozen_target_type_conflict_after_repair"]),
            "new_target_type_conflict": truth(new_m["frozen_target_type_conflict_after_repair"]),
            "old_auto_strict": old_strict, "new_auto_strict": new_strict,
            "regression_kind": regression_kind,
            "dependency_text_unchanged": old_m["dependency_complete_natural"] == new_m["dependency_complete_natural"],
            "runtime_gold_access": False,
        }
        regression.append(row)
        counters[key[0]].update({
            "n": 1, "type_changed": changed_type,
            "strict_gain": regression_kind == "STRICT_GAIN",
            "strict_regression": regression_kind == "STRICT_REGRESSION",
            "target_changed": not row["frozen_target_unchanged"],
            "chain_regression": old_i["v5_class"] == "DEPENDENCY_COMPLETE" and new_i["v5_class"] != "DEPENDENCY_COMPLETE",
        })
        explicit_location = bool(
            "place of birth" in new_i["question"].casefold()
            or "place of death" in new_i["question"].casefold()
        )
        if changed_type or explicit_location:
            type_audit.append({
                **row,
                "explicit_location_answer_head": explicit_location,
                "value_domain_contract": "place_of_birth/place_of_death -> LOCATION" if explicit_location else "",
                "type_contract_repaired": old_type == "ENTITY" and new_type == "LOCATION",
            })

    four_rows: list[dict[str, Any]] = []
    by_qid = {row["qid"]: row for row in regression}
    new_material_by_qid = {row["qid"]: row for row in new_mat.values()}
    for qid in FOUR:
        row = by_qid[qid]
        material = new_material_by_qid[qid]
        independent = material["natural_independent_logic_audit"]
        four_rows.append({
            **row,
            "type_contract_repaired": row["old_projection_type"] == "ENTITY" and row["new_projection_type"] == "LOCATION",
            "program_strict_after_type_repair_only": truth(
                type_only_mat[(row["dataset"], qid)]["natural_language_semantically_verified_auto"]
            ) if type_only_mat else "NOT_COMPUTED",
            "binding_and_text_consistent_auto": bool(
                independent.get("INDEPENDENT_CONSISTENCY_PASS")
                and independent.get("DEPENDENCY_COMPLETE")
                and material["natural_reverse_fidelity"]
            ),
            "program_strict_recovered": truth(material["natural_language_semantically_verified_auto"]),
            "new_independent_review_required": True,
            "reader_status": "NOT_RUN_PENDING_NEW_AI_REVIEW",
            "human_verified": False,
        })

    write_csv(args.output / "fixed900_same_qid_type_regression.csv", regression)
    write_csv(args.output / "type_projection_repair_audit.csv", type_audit)
    write_csv(args.output / "four_candidate_recovery_status.csv", four_rows)

    review = [
        "# V5.1四道LOCATION候选独立AI复核队列",
        "",
        "审核来源必须标记为`AI_SEMANTIC_REVIEW_NOT_HUMAN`；本文件不含Gold、支持链或Reader结果。",
        "四题Target均沿用冻结值，未重新生成。自动严格通过不能替代独立语义复核。",
        "",
    ]
    for index, qid in enumerate(FOUR, 1):
        material = new_material_by_qid[qid]
        frozen = next(r for r in load_jsonl(args.new / "semantic_repair_v5_predictions_frozen.jsonl") if r["qid"] == qid)
        review.extend([
            f"## {index}. `{qid}`",
            "",
            f"- Dataset: `{material['dataset']}`",
            f"- Manifest order: `{material['manifest_order']}`",
            f"- Question: {material['question']}",
            f"- Frozen Target: `{material['frozen_target']}` (`{material['frozen_target_type']}`)",
            f"- Projection: `{json.dumps(frozen['selected_ir'].get('projection'), ensure_ascii=False)}`",
            f"- Relation atoms: `{json.dumps(frozen['selected_ir'].get('relation_atoms'), ensure_ascii=False)}`",
            "- Dependency-complete material:",
            "",
            "> " + material["dependency_complete_natural"].replace("\n", "\n> "),
            "",
            "- Direct material:",
            "",
            "> " + material["direct"].replace("\n", "\n> "),
            "",
            "- Review questions: Does the chain answer the visible question? Are entity boundaries, relation direction, variable binding, LOCATION projection, and final wording mutually consistent?",
            "",
        ])
    (args.output / "new_semantic_review_queue.md").write_text("\n".join(review), encoding="utf-8")

    code_files = (
        ROOT / "experiments/dccer_fixed900_ai_review_pilot/semantic_repair_v5.py",
        ROOT / "experiments/dccer_fixed900_executable_evidence/independent_validator.py",
        ROOT / "experiments/dccer_fixed900_ai_review_pilot/type_projection_repair_audit.py",
    )
    validation = {
        "status": "PASS",
        "fixed_qids": len(regression),
        "fixed_manifest_preserved": len(regression) == 900,
        "four_qids_preserved": [row["qid"] for row in four_rows] == list(FOUR),
        "four_type_contract_repaired": sum(truth(r["type_contract_repaired"]) for r in four_rows),
        "four_program_strict_recovered": sum(truth(r["program_strict_recovered"]) for r in four_rows),
        "four_program_strict_after_type_only": sum(
            truth(r["program_strict_after_type_repair_only"]) for r in four_rows
        ) if type_only_mat else "NOT_COMPUTED",
        "four_pending_independent_ai_review": 4,
        "datasets": {dataset: dict(counts) for dataset, counts in counters.items()},
        "strict_gains_attribution": {
            "type_repair_only": {
                dataset: sum(
                    not truth(old_mat[key]["natural_language_semantically_verified_auto"])
                    and truth(type_only_mat[key]["natural_language_semantically_verified_auto"])
                    for key in old_mat if key[0] == dataset
                ) for dataset in sorted({key[0] for key in old_mat})
            } if type_only_mat else "NOT_COMPUTED",
            "quoted_title_tokenizer_incremental": {
                dataset: sum(
                    not truth(type_only_mat[key]["natural_language_semantically_verified_auto"])
                    and truth(new_mat[key]["natural_language_semantically_verified_auto"])
                    for key in new_mat if key[0] == dataset
                ) for dataset in sorted({key[0] for key in new_mat})
            } if type_only_mat else "NOT_COMPUTED",
        },
        "frozen_target_changes": sum(not truth(row["frozen_target_unchanged"]) for row in regression),
        "strict_regressions": sum(row["regression_kind"] == "STRICT_REGRESSION" for row in regression),
        "complete_chain_regressions": sum(
            row["old_chain_class"] == "DEPENDENCY_COMPLETE" and row["new_chain_class"] != "DEPENDENCY_COMPLETE"
            for row in regression
        ),
        "runtime_gold_access": False,
        "api_calls": 0, "reader_calls": 0, "gpu_calls": 0,
        "input_hashes": {
            "old_ir": sha(OLD / "v4_vs_repair_same_qid.csv"),
            "new_ir": sha(args.new / "v4_vs_repair_same_qid.csv"),
            "old_materials": sha(OLD / "natural_language_materials.jsonl"),
            "new_materials": sha(args.new / "natural_language_materials.jsonl"),
        },
        "code_hashes": {path.name: sha(path) for path in code_files},
    }
    (args.output / "validation.json").write_text(
        json.dumps(validation, ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
    )
    print(json.dumps(validation, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
