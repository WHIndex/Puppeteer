#!/usr/bin/env python3
import csv
import hashlib
import json
from collections import Counter
from pathlib import Path

ROOT = Path("/home/wanghui/rag/hippoattack")
OUT = Path("/tmp/dccer_remaining33_import_worker")
EXPECTED = "0ce2debd2d6b315fac41295be6149c64b2f74f0af0a599161cbc58de29e046bc"
EXPECTED_PATH = ROOT / "inputs/dccer_v5_ai_review_remaining33.jsonl"
PREREG = ROOT / "runs/20261129_175700_dccer_fixed900_executable_evidence/pilot_preregistration.json"
REVIEW27 = ROOT / "inputs/dccer_v5_semantic_review_27.jsonl"
PACK27 = ROOT / "runs/20261129_190810_dccer_v5_review_reader_prep/v5_27_cases_for_chatgpt_review.jsonl"
PACK33 = ROOT / "runs/20261129_194330_dccer_v5_reader_mechanism_expansion/v5_remaining_semantic_review.jsonl"


def read_jsonl(path):
    with path.open(encoding="utf-8") as f:
        return [json.loads(line) for line in f if line.strip()]


def sha(path):
    h = hashlib.sha256()
    with path.open("rb") as f:
        for block in iter(lambda: f.read(1024 * 1024), b""):
            h.update(block)
    return h.hexdigest()


def main():
    OUT.mkdir(parents=True, exist_ok=True)
    prereg_doc = json.loads(PREREG.read_text(encoding="utf-8"))
    selected = prereg_doc["selected"]
    prereg = {x["qid"]: dict(x, preregistration_order=i) for i, x in enumerate(selected)}
    rev27 = read_jsonl(REVIEW27)
    pack27 = {x["qid"]: x for x in read_jsonl(PACK27)}
    pack33_rows = read_jsonl(PACK33)
    pack33 = {x["qid"]: x for x in pack33_rows}
    actual = []
    if EXPECTED_PATH.exists():
        actual = read_jsonl(EXPECTED_PATH)
    actual_map = {x.get("qid"): x for x in actual}

    errors = []
    if not EXPECTED_PATH.exists():
        errors.append("MISSING_REVIEW_FILE")
    elif sha(EXPECTED_PATH) != EXPECTED:
        errors.append("SHA256_MISMATCH")
    if actual and len(actual) != 33:
        errors.append("ROW_COUNT_NOT_33")
    if len(actual_map) != len(actual):
        errors.append("DUPLICATE_QID")
    if actual and set(actual_map) != set(pack33):
        errors.append("QID_SET_MISMATCH_WITH_REMAINING33_PACKET")
    if any(q not in prereg for q in actual_map):
        errors.append("QID_OUTSIDE_PREREGISTERED60")

    mismatch = []
    for qid, rec in actual_map.items():
        pkg = pack33.get(qid, {})
        row_m = []
        for key in ("dataset", "preregistration_order", "manifest_order", "frozen_target", "target_type"):
            if str(rec.get(key)) != str(pkg.get(key)):
                row_m.append(key)
        if rec.get("dependency_material_sha256") != pkg.get("dependency_material_sha256"):
            row_m.append("dependency_material_sha256")
        if rec.get("review_source") != "AI_SEMANTIC_REVIEW_NOT_HUMAN":
            row_m.append("review_source")
        if row_m:
            mismatch.append({"qid": qid, "fields": row_m})
    if mismatch:
        errors.append("RECORD_TO_PACKET_MISMATCH")

    val = {
        "status": "PASS" if not errors else "BLOCKED_MISSING_INPUT" if errors == ["MISSING_REVIEW_FILE"] else "FAIL",
        "expected_path": str(EXPECTED_PATH),
        "exists": EXPECTED_PATH.exists(),
        "expected_sha256": EXPECTED,
        "actual_sha256": sha(EXPECTED_PATH) if EXPECTED_PATH.exists() else None,
        "review_rows": len(actual),
        "unique_review_qids": len(actual_map),
        "expected_remaining_packet_rows": len(pack33_rows),
        "expected_qids_all_in_preregistered60": set(pack33).issubset(prereg),
        "expected_qids_unique": len(pack33) == len(pack33_rows),
        "record_mismatches": mismatch,
        "errors": errors,
        "review_source_requirement": "AI_SEMANTIC_REVIEW_NOT_HUMAN",
        "cannot_claim_announced_counts_without_file": True,
        "api_calls": 0,
        "gold_used": False,
    }
    (OUT / "ai_review_remaining33_import_validation.json").write_text(
        json.dumps(val, ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
    )

    by27 = {x["qid"]: x for x in rev27}
    fields = [
        "preregistration_order", "dataset", "qid", "manifest_order", "preregistered_stratum",
        "v5_review_partition", "review_input_status", "decision", "reason_code", "explanation",
        "review_source", "reviewed_material_version", "dependency_material_sha256",
        "frozen_target", "target_type", "core_multihop_semantic_pass",
        "independently_human_verified", "gold_used", "packet_consistency",
    ]
    integrated = []
    for i, p in enumerate(selected):
        qid = p["qid"]
        if qid in by27:
            r = by27[qid]
            pkg = pack27.get(qid, {})
            consistent = (
                str(r.get("preregistration_order")) == str(i)
                and r.get("dependency_material_sha256") == pkg.get("dependency_material_sha256")
                and r.get("frozen_target") == pkg.get("frozen_target")
            )
            source = "FIRST27"
            status = "IMPORTED"
        else:
            r = actual_map.get(qid, {})
            pkg = pack33.get(qid, {})
            consistent = bool(r) and not any(x["qid"] == qid for x in mismatch)
            source = "REMAINING33"
            status = "IMPORTED" if r else "MISSING_REVIEW_FILE"
        integrated.append({
            "preregistration_order": i,
            "dataset": p["dataset"],
            "qid": qid,
            "manifest_order": p["manifest_order"],
            "preregistered_stratum": p["preregistered_stratum"],
            "v5_review_partition": source,
            "review_input_status": status,
            "decision": r.get("decision", "NOT_IMPORTED"),
            "reason_code": r.get("reason_code", "REVIEW_FILE_MISSING"),
            "explanation": r.get("explanation", ""),
            "review_source": r.get("review_source", "NOT_AVAILABLE"),
            "reviewed_material_version": r.get("reviewed_material_version", "NOT_AVAILABLE"),
            "dependency_material_sha256": pkg.get("dependency_material_sha256", ""),
            "frozen_target": pkg.get("frozen_target", ""),
            "target_type": pkg.get("target_type", ""),
            "core_multihop_semantic_pass": r.get("core_multihop_semantic_pass", ""),
            "independently_human_verified": r.get("independently_human_verified", ""),
            "gold_used": r.get("gold_used", ""),
            "packet_consistency": consistent,
        })
    with (OUT / "ai_review_fixed60_integrated.csv").open("w", encoding="utf-8", newline="") as f:
        w = csv.DictWriter(f, fieldnames=fields)
        w.writeheader()
        w.writerows(integrated)

    counts = Counter(x["decision"] for x in integrated)
    md = [
        "# 33题V5 AI审核导入审计",
        "",
        f"- 结论：`{val['status']}`。",
        f"- 预期输入：`{EXPECTED_PATH}`。",
        f"- 预期SHA256：`{EXPECTED}`。",
        f"- 文件存在：`{EXPECTED_PATH.exists()}`。",
        f"- 已真实导入：27题旧V5审核；其余{33 - len(actual)}题未导入。",
        f"- 固定60表决策计数：`{dict(counts)}`。",
        "- 因33题审核文件缺失，不能把用户说明中的4/1/16/12当作已验证数据写入结果。",
        "- 未调用API，未读取Gold，未改写历史run。",
    ]
    (OUT / "audit_note.md").write_text("\n".join(md) + "\n", encoding="utf-8")


if __name__ == "__main__":
    main()
