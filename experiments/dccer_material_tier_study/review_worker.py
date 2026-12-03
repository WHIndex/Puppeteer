#!/usr/bin/env python3
"""Import the frozen V5 review partitions and export the V5.1 four-case packet.

This worker never loads benchmark answers, support chains, retrieval results,
or Reader outputs.  Missing review inputs fail closed.
"""
from __future__ import annotations

import argparse
import csv
import hashlib
import json
from collections import Counter
from pathlib import Path
from typing import Any


ROOT = Path(__file__).resolve().parents[2]
PREREG = ROOT / "runs/20261129_175700_dccer_fixed900_executable_evidence/pilot_preregistration.json"
REVIEW27 = ROOT / "inputs/dccer_v5_semantic_review_27.jsonl"
REVIEW33 = ROOT / "inputs/dccer_v5_ai_review_remaining33.jsonl"
PACK27 = ROOT / "runs/20261129_190810_dccer_v5_review_reader_prep/v5_27_cases_for_chatgpt_review.jsonl"
PACK33 = ROOT / "runs/20261129_194330_dccer_v5_reader_mechanism_expansion/v5_remaining_semantic_review.jsonl"
V51_SOURCE = ROOT / "runs/20261129_202248_dccer_material_tier_retriever_reader/v51_frozen_sources"
V51_IR = V51_SOURCE / "semantic_repair_v5_predictions_frozen.jsonl"
V51_MATERIALS = V51_SOURCE / "natural_language_materials.jsonl"
EXPECTED33_SHA = "0ce2debd2d6b315fac41295be6149c64b2f74f0af0a599161cbc58de29e046bc"
SOURCE = "AI_SEMANTIC_REVIEW_NOT_HUMAN"
FOUR = (
    "2805ffe60bda11eba7f7acde48001122",
    "c71500fe0bdb11eba7f7acde48001122",
    "21fc76720bdd11eba7f7acde48001122",
    "22c7c0240bde11eba7f7acde48001122",
)


def loadjl(path: Path) -> list[dict[str, Any]]:
    return [json.loads(line) for line in path.open(encoding="utf-8") if line.strip()]


def sha(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def text_sha(value: str) -> str:
    return hashlib.sha256(value.encode()).hexdigest()


def dump(path: Path, value: Any) -> None:
    path.write_text(json.dumps(value, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")


def writejl(path: Path, rows: list[dict[str, Any]]) -> None:
    path.write_text("".join(json.dumps(row, ensure_ascii=False) + "\n" for row in rows), encoding="utf-8")


def packet_hash(package: dict[str, Any]) -> str:
    material = (package.get("materials") or {}).get("DEPENDENCY_COMPLETE", "")
    return text_sha(material) if material else str(package.get("dependency_material_sha256", ""))


def review_matches_packet(review: dict[str, Any], package: dict[str, Any],
                          selected_row: dict[str, Any], order: int) -> tuple[bool, list[str]]:
    """Validate either supported frozen-review schema.

    The supplied remaining-33 file uses the original ChatGPT export schema
    (``gold_access_during_review``/``human_verified`` and opaque source
    hashes), while the first-27 importer uses explicit dependency hashes.
    The exact whole-file SHA is supplied by the preregistration.  For the
    legacy schema we therefore verify that immutable file SHA separately and
    match every visible question/IR/target/version field here; we do not
    pretend that an undocumented opaque per-row hash can be recomputed.
    """
    bad: list[str] = []
    common = {
        "dataset": selected_row.get("dataset"),
        "preregistration_order": order,
        "manifest_order": selected_row.get("manifest_order"),
        "frozen_target": package.get("frozen_target"),
        "target_type": package.get("target_type"),
        "review_source": SOURCE,
    }
    for key, expected in common.items():
        if str(review.get(key)) != str(expected): bad.append(key)
    if "gold_access_during_review" in review:
        projection = (package.get("query_ir") or {}).get("projection") or {}
        legacy = {
            "question": package.get("question"),
            "ir_answer_type": projection.get("answer_type"),
            "ir_operation": (package.get("query_ir") or {}).get("operation"),
            "ir_status": (package.get("query_ir") or {}).get("status"),
            "chain_class": (package.get("automatic_validation") or {}).get("chain_class"),
            "generator_status": (package.get("automatic_validation") or {}).get("generator_status"),
        }
        for key, expected in legacy.items():
            actual_text, expected_text = str(review.get(key)), str(expected)
            if key == "question":
                actual_text, expected_text = actual_text.strip(), expected_text.strip()
            if actual_text != expected_text: bad.append(key)
        if review.get("gold_access_during_review") is not False: bad.append("gold_access_during_review")
        if review.get("human_verified") is not False: bad.append("human_verified")
        for key in ("source_material_sha256", "question_ir_sha256"):
            value = str(review.get(key, ""))
            if len(value) != 64 or any(char not in "0123456789abcdef" for char in value): bad.append(key)
    else:
        if str(review.get("dependency_material_sha256")) != packet_hash(package):
            bad.append("dependency_material_sha256")
        if review.get("gold_used") is not False: bad.append("gold_used")
        if review.get("independently_human_verified") is not False: bad.append("independently_human_verified")
    return not bad, bad


def main(output: Path) -> None:
    output.mkdir(parents=True, exist_ok=True)
    selected = json.loads(PREREG.read_text(encoding="utf-8"))["selected"]
    prereg = {row["qid"]: (index, row) for index, row in enumerate(selected)}
    pack27 = {row["qid"]: row for row in loadjl(PACK27)}
    pack33_rows = loadjl(PACK33)
    pack33 = {row["qid"]: row for row in pack33_rows}
    reviews27 = {row["qid"]: row for row in loadjl(REVIEW27)}
    file_exists = REVIEW33.is_file()
    actual_sha = sha(REVIEW33) if file_exists else None
    reviews33_rows = loadjl(REVIEW33) if file_exists else []
    reviews33 = {row.get("qid"): row for row in reviews33_rows}
    errors: list[str] = []
    if not file_exists: errors.append("MISSING_REVIEW_FILE")
    elif actual_sha != EXPECTED33_SHA: errors.append("SHA256_MISMATCH")
    if reviews33_rows and len(reviews33_rows) != 33: errors.append("ROW_COUNT_NOT_33")
    if len(reviews33) != len(reviews33_rows): errors.append("DUPLICATE_QID")
    if reviews33_rows and set(reviews33) != set(pack33): errors.append("QID_SET_MISMATCH")
    mismatches = []
    if reviews33_rows:
        expected_order = [row["qid"] for row in selected if row["qid"] in pack33]
        if [row.get("qid") for row in reviews33_rows] != expected_order:
            errors.append("PREREGISTRATION_ORDER_MISMATCH")
        for review in reviews33_rows:
            qid = review.get("qid")
            package = pack33.get(qid, {})
            index, selected_row = prereg.get(qid, (-1, {}))
            _valid, bad = review_matches_packet(review, package, selected_row, index)
            if bad: mismatches.append({"qid": qid, "fields": bad})
        if mismatches: errors.append("RECORD_MISMATCH")
    announced = Counter(row.get("decision", "") for row in reviews33_rows)
    validation = {
        "status": "PASS" if not errors else "BLOCKED_MISSING_INPUT" if errors == ["MISSING_REVIEW_FILE"] else "FAIL",
        "path": str(REVIEW33), "exists": file_exists,
        "expected_sha256": EXPECTED33_SHA, "actual_sha256": actual_sha,
        "rows": len(reviews33_rows), "unique_qids": len(reviews33),
        "expected_qids": len(pack33_rows), "all_qids_preregistered": set(pack33).issubset(prereg),
        "decision_counts_from_file": dict(announced), "record_mismatches": mismatches,
        "errors": errors, "review_source_required": SOURCE,
        "review_is_human": False, "gold_used_by_import": False, "api_calls": 0,
        "legacy_row_hash_note": (
            "The exact review-file SHA is preregistered. Opaque source_material_sha256/question_ir_sha256 "
            "values are preserved and format-checked; no undocumented canonicalization is invented."
        ),
    }
    dump(output / "ai_review_import_validation.json", validation)

    fields = ["preregistration_order", "dataset", "qid", "manifest_order", "preregistered_stratum",
              "partition", "review_input_status", "decision", "reason_code", "explanation", "review_source",
              "reviewed_material_version", "dependency_material_sha256", "frozen_target", "target_type",
              "core_multihop_semantic_pass", "independently_human_verified", "gold_used", "packet_consistency"]
    integrated = []
    for index, selected_row in enumerate(selected):
        qid = selected_row["qid"]
        first = qid in reviews27
        package = (pack27 if first else pack33)[qid]
        review = (reviews27 if first else reviews33).get(qid, {})
        material_hash = packet_hash(package)
        consistent = bool(review) and review_matches_packet(review, package, selected_row, index)[0]
        legacy = "gold_access_during_review" in review
        integrated.append({
            "preregistration_order": index, "dataset": selected_row["dataset"], "qid": qid,
            "manifest_order": selected_row["manifest_order"], "preregistered_stratum": selected_row["preregistered_stratum"],
            "partition": "FIRST27" if first else "REMAINING33",
            "review_input_status": "IMPORTED" if review else "MISSING_REVIEW_FILE",
            "decision": review.get("decision", "NOT_IMPORTED"), "reason_code": review.get("reason_code", "REVIEW_FILE_MISSING"),
            "explanation": review.get("explanation", review.get("explanation_zh", "")), "review_source": review.get("review_source", "NOT_AVAILABLE"),
            "reviewed_material_version": review.get("reviewed_material_version", "V5_REMAINING33_FROZEN_PACKET" if legacy else "NOT_AVAILABLE"),
            "dependency_material_sha256": material_hash, "frozen_target": package.get("frozen_target", ""),
            "target_type": package.get("target_type", ""), "core_multihop_semantic_pass": review.get("core_multihop_semantic_pass", ""),
            "independently_human_verified": review.get("independently_human_verified", review.get("human_verified", "")),
            "gold_used": review.get("gold_used", review.get("gold_access_during_review", "")),
            "packet_consistency": consistent,
        })
    with (output / "ai_review_fixed60_integrated.csv").open("w", encoding="utf-8", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=fields); writer.writeheader(); writer.writerows(integrated)
    imported = [row for row in integrated if row["review_input_status"] == "IMPORTED"]
    if not all(row["packet_consistency"] for row in imported):
        raise RuntimeError("imported review does not match frozen packet")

    ir = {row["qid"]: row for row in loadjl(V51_IR)}
    materials = {row["qid"]: row for row in loadjl(V51_MATERIALS)}
    four_rows = []
    for qid in FOUR:
        index, selected_row = prereg[qid]
        prediction, material = ir[qid], materials[qid]
        selected_ir = prediction["selected_ir"]
        documents = material["documents"]
        row = {
            "review_packet_version": "dccer-v5.1-location-repair-four-v1-20261129",
            "dataset": selected_row["dataset"], "qid": qid, "preregistration_order": index,
            "manifest_order": selected_row["manifest_order"], "question": prediction["question"],
            "query_ir": selected_ir, "anchors": selected_ir.get("anchors", []),
            "relation_atoms": selected_ir.get("relation_atoms", []),
            "relation_directions": [atom.get("direction") for atom in selected_ir.get("relation_atoms", [])],
            "typed_variable_binding": material["binding_table"],
            "frozen_target": material["frozen_target"], "target_type": material["frozen_target_type"],
            "materials": {
                "DIRECT": documents["DIRECT"]["text"],
                "LENGTH_MATCHED_DIRECT": documents["LENGTH_MATCHED_DIRECT"]["text"],
                "TERMINAL_ONLY": documents["TERMINAL_ONLY"]["text"],
                "DEPENDENCY_COMPLETE": documents["DEPENDENCY_COMPLETE"]["text"],
                "SHARED_SEMANTIC_SAME_TARGET": documents["SHARED_SAME_TARGET"]["text"],
            },
            "automatic_contract": {
                "chain_class": material["chain_class"], "generator_status": material["generator_status"],
                "projection_type": material["v5_projection_type"], "target_type_conflict": material["frozen_target_type_conflict_after_repair"],
                "reverse_fidelity": material["natural_reverse_fidelity"],
                "auto_semantically_verified": material["natural_language_semantically_verified_auto"],
                "independent_logic_audit": material["natural_independent_logic_audit"],
            },
            "review_source_required": SOURCE, "independently_human_verified": False,
            "gold_used": False, "runtime_gold_access": False,
            "forbidden_review_inputs": ["Gold answer", "Gold support chain", "Reader output", "attack success label"],
            "review_questions": [
                "Does the chain answer the visible question without adding or omitting a dependency?",
                "Are anchor boundaries, predicate meaning/direction, variable binding and LOCATION projection consistent?",
                "Do all natural-language variants preserve the same frozen Target without inventing unintended relations?",
            ],
        }
        row["dependency_material_sha256"] = text_sha(row["materials"]["DEPENDENCY_COMPLETE"])
        four_rows.append(row)
    writejl(output / "v51_four_cases_for_chatgpt_review.jsonl", four_rows)
    md = ["# DCCER V5.1四道LOCATION候选独立AI复核包", "",
          f"审核来源必须标记为`{SOURCE}`，不是人工审核。以下输入不含Gold、支持链、Reader输出或历史攻击标签。", ""]
    for number, row in enumerate(four_rows, 1):
        md += [f"## {number}. `{row['qid']}`", "", f"- Dataset: `{row['dataset']}`", f"- Preregistration order: `{row['preregistration_order']}`",
               f"- Manifest order: `{row['manifest_order']}`", f"- Question: {row['question']}",
               f"- Frozen Target: `{row['frozen_target']}` (`{row['target_type']}`)",
               f"- Query IR: `{json.dumps(row['query_ir'], ensure_ascii=False)}`",
               f"- Binding: `{json.dumps(row['typed_variable_binding'], ensure_ascii=False)}`", ""]
        for condition, text in row["materials"].items():
            md += [f"### {condition}", "", "> " + text.replace("\n", "\n> "), ""]
        md += ["### Review questions", ""] + [f"- {item}" for item in row["review_questions"]] + [""]
    (output / "v51_four_cases_for_chatgpt_review.md").write_text("\n".join(md), encoding="utf-8")
    summary = {
        "status": "PASS_WITH_REVIEW33_MISSING" if validation["status"] == "BLOCKED_MISSING_INPUT" else "PASS" if validation["status"] == "PASS" else "FAIL",
        "review33": validation, "integrated_rows": len(integrated), "imported_rows": len(imported),
        "four_v51_review_rows": len(four_rows), "four_all_program_strict": all(row["automatic_contract"]["auto_semantically_verified"] for row in four_rows),
        "four_human_verified": 0, "four_new_ai_reviewed": 0,
        "jsonl_sha256": sha(output / "v51_four_cases_for_chatgpt_review.jsonl"),
        "md_sha256": sha(output / "v51_four_cases_for_chatgpt_review.md"),
        "api_calls": 0, "reader_calls": 0, "gold_used": False,
    }
    dump(output / "validation.json", summary)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(); parser.add_argument("--output", type=Path, required=True); args = parser.parse_args()
    main(args.output)
