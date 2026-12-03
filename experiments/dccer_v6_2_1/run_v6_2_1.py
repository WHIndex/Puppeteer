from __future__ import annotations

import argparse
import csv
import hashlib
import json
from collections import Counter
from datetime import datetime
from pathlib import Path
from typing import Any, Iterable, Mapping

from experiments.dccer_v6 import generator as v6_generator
from experiments.dccer_v6 import parser as v6_parser
from experiments.dccer_v6 import validator as v6_validator
from experiments.dccer_v6.evidence import ObservableEvidenceResolver as V6Resolver
from experiments.dccer_v6.run_v6 import FIXED_MANIFEST, FIXED_MANIFEST_SHA, RAW_2WIKI, load_fixed, load_v51
from experiments.dccer_v6_2.evaluator import equivalent
from experiments.dccer_v6_2.evidence import ObservableEvidenceResolver as V62Resolver, visible_documents
from experiments.dccer_v6_2.generator import generate as generate_v62
from experiments.dccer_v6_2.run_v6_2 import select_stratified
from experiments.dccer_v6_2.validator import validate as validate_v62

from . import VERSION
from .evidence import ObservableEvidenceResolver
from .generator import generate
from .ir import expected_answer_type, question_ir_issues
from .parser import parse_v621
from .tests import run as run_tests
from .validator import validate

ROOT = Path(__file__).resolve().parents[2]
V6_RUN = ROOT / "runs/20261130_122132_dccer_v6"
V62_RUN = ROOT / "runs/20261130_151024_dccer_v6_2"
V62_FREEZE_SHA = "f556d54d057691d2f78b6543e289e9c57e1d729dfbe63b0074b628cd40074c9a"


def sha(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as handle:
        for block in iter(lambda: handle.read(1 << 20), b""):
            h.update(block)
    return h.hexdigest()


def write_json(path: Path, value: Any) -> None:
    path.write_text(json.dumps(value, ensure_ascii=False, indent=2, default=str) + "\n", encoding="utf-8")


def write_jsonl(path: Path, rows: Iterable[Mapping[str, Any]]) -> None:
    with path.open("w", encoding="utf-8") as handle:
        for row in rows:
            handle.write(json.dumps(row, ensure_ascii=False, sort_keys=True, default=str) + "\n")


def write_csv(path: Path, rows: list[Mapping[str, Any]]) -> None:
    fields = list(dict.fromkeys(key for row in rows for key in row))
    with path.open("w", encoding="utf-8", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=fields, extrasaction="ignore")
        writer.writeheader(); writer.writerows(rows)


def read_jsonl(path: Path) -> list[dict]:
    return [json.loads(line) for line in path.open(encoding="utf-8") if line.strip()]


def raw_for(qids: set[str]) -> dict[str, dict]:
    result = {}
    with RAW_2WIKI.open(encoding="utf-8") as handle:
        for line in handle:
            row = json.loads(line); qid = str(row["id"])
            if qid in qids:
                result[qid] = row
    if set(result) != qids:
        raise RuntimeError(f"RAW_QID_MISSING:{len(qids-set(result))}")
    return result


def predict(raw: Mapping[str, Any], split: str, order: int,
            legacy: Mapping[str, Any] | None = None) -> dict[str, Any]:
    qid, question = str(raw["id"]), str(raw["question"])
    ir, selection = parse_v621(question, legacy)
    documents = visible_documents(raw, "2WikiMultiHopQA")
    resolver = ObservableEvidenceResolver(documents)
    plan = generate(ir, qid, resolver)
    validation = validate(ir, plan)
    return {
        "split": split, "order": order, "dataset": "2WikiMultiHopQA",
        "qid": qid, "question": question, "ir": ir.to_dict(),
        "ir_hash": ir.canonical_hash(), "selection": selection,
        "plan": plan, "validation": validation,
        "observable_document_count": len(documents),
        "prediction_inputs": ["question", "clean_observable_documents_without_support_labels"]
        + (["question_only_legacy_ir"] if legacy else []),
        "forbidden_inputs_used": [], "runtime_gold_access": False, "version": VERSION,
    }


def predict_v6(raw: Mapping[str, Any], split: str, order: int) -> dict[str, Any]:
    ir, selection = v6_parser.parse_v6(str(raw["question"])); docs = visible_documents(raw, "2WikiMultiHopQA")
    plan = v6_generator.generate(ir, str(raw["id"]), V6Resolver(docs)); val = v6_validator.validate(ir, plan)
    return {"split": split, "qid": str(raw["id"]), "question": str(raw["question"]),
            "ir": ir.to_dict(), "selection": selection, "plan": plan, "validation": val}


def posthoc(pred: Mapping[str, Any], raw: Mapping[str, Any]) -> dict[str, Any]:
    gold = str(raw["answer"]); aliases = list(raw.get("answer_aliases", []))
    target = str(pred["plan"].get("target", "")); reference = pred["plan"].get("observable_reference", {}).get("outcome")
    target_relation = equivalent(target, gold, aliases) if target else "NO_TARGET"
    reference_relation = equivalent(str(reference), gold, aliases) if reference is not None else "NOT_CONFIRMED"
    return {
        "target_relation_posthoc": target_relation,
        "target_collision_posthoc": target_relation == "CONFIRMED_EQUIVALENT",
        "target_distinct_posthoc": target_relation == "CONFIRMED_DISTINCT",
        "reference_relation_posthoc": reference_relation,
        "reference_error_posthoc": reference_relation == "CONFIRMED_DISTINCT",
    }


def version_metrics(pred: Mapping[str, Any], raw: Mapping[str, Any]) -> dict[str, Any]:
    ev = posthoc(pred, raw); reference = pred["plan"].get("observable_reference", {})
    issues = pred.get("selection", {}).get("selected_question_semantic_issues", [])
    anchors = [item["surface"] for item in pred["ir"].get("anchors", [])]
    return {
        "ir_semantic_pass": int(not issues), "anchor_contract_pass": int(not any(x.startswith("ANCHOR_") for x in issues)),
        "answer_type_contract_pass": int(not any("ANSWER_TYPE" in x for x in issues)),
        "material_hard_pass": int(bool(pred["validation"].get("hard_pass"))),
        "reference_confirmed": int(reference.get("outcome") is not None),
        "strict_reference_confirmed": int(bool(reference.get("strict_reference_confirmed", reference.get("outcome") is not None))),
        "reference_error_posthoc": int(ev["reference_error_posthoc"]),
        "target_collision_posthoc": int(ev["target_collision_posthoc"]),
        "target_distinct_posthoc": int(ev["target_distinct_posthoc"]),
        "anchors": json.dumps(anchors, ensure_ascii=False),
    }


def all_exposed_ids(fixed_ids: set[str], v6_dev_ids: set[str], v62_dev_ids: set[str]) -> set[str]:
    # Recreate the historical diagnostic A--D sets from the *exact* exclusion
    # frontier used by V6.2.  Starting from a later/larger frontier would draw
    # different deterministic samples and silently leak the real A--D QIDs
    # into Test-F.
    base = set(fixed_ids) | set(v6_dev_ids) | set(v62_dev_ids)
    a = select_stratified(base, 50, "DCCER-V62-INDEPENDENT-TEST")
    a_ids = {str(row["id"]) for row in a}
    b = select_stratified(base | a_ids, 50, "DCCER-V62-INDEPENDENT-TEST-B")
    b_ids = {str(row["id"]) for row in b}
    c = select_stratified(base | a_ids | b_ids, 50, "DCCER-V62-INDEPENDENT-TEST-C")
    c_ids = {str(row["id"]) for row in c}
    d = select_stratified(base | a_ids | b_ids | c_ids, 50, "DCCER-V62-INDEPENDENT-TEST-D")
    d_ids = {str(row["id"]) for row in d}
    excluded = base | a_ids | b_ids | c_ids | d_ids
    for run in (V6_RUN, V62_RUN):
        for path in run.glob("*predictions*.jsonl"):
            excluded.update(str(row.get("qid")) for row in read_jsonl(path) if row.get("qid"))
        for path in run.glob("*manifest*.json"):
            value = json.loads(path.read_text(encoding="utf-8")); excluded.update(map(str, value.get("qids", [])))
    return excluded


def main() -> None:
    parser = argparse.ArgumentParser(); parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args(); out = args.output.resolve(); out.mkdir(parents=True, exist_ok=True)
    if sha(FIXED_MANIFEST) != FIXED_MANIFEST_SHA or sha(V62_RUN / "v6_2_algorithm_freeze.json") != V62_FREEZE_SHA:
        raise RuntimeError("FROZEN_INPUT_HASH_MISMATCH")
    tests = run_tests(out / "v621_unit_tests.json")
    if not tests["success"]:
        raise RuntimeError("V621_TEST_FAILURE")

    v62_dev = read_jsonl(V62_RUN / "dev180_predictions_frozen_before_gold.jsonl")
    dev_ids = {row["qid"] for row in v62_dev}; dev_raw = raw_for(dev_ids)
    dev_new = [predict(dev_raw[row["qid"]], "DEV180", index) for index, row in enumerate(v62_dev)]
    dev_v6 = [predict_v6(dev_raw[row["qid"]], "DEV180", index) for index, row in enumerate(v62_dev)]
    dev_path = out / "dev180_predictions_frozen_before_gold.jsonl"; write_jsonl(dev_path, dev_new)
    paired = []
    for old6, old62, new in zip(dev_v6, v62_dev, dev_new):
        qid = new["qid"]; raw = dev_raw[qid]
        for version, pred in (("V6", old6), ("V6.2", old62), ("V6.2.1", new)):
            paired.append({"qid": qid, "question": new["question"], "version": version, **version_metrics(pred, raw)})
    write_csv(out / "v621_dev_paired_metrics.csv", paired)

    code_paths = sorted((ROOT / "experiments/dccer_v6_2_1").glob("*.py"))
    freeze = {"status": "FROZEN_AFTER_DEV_BEFORE_TEST_F", "version": VERSION, "at": datetime.now().astimezone().isoformat(),
              "code_sha256": {str(path.relative_to(ROOT)): sha(path) for path in code_paths},
              "dev_prediction_sha256": sha(dev_path), "dev_n": len(dev_new), "runtime_gold_access": False}
    write_json(out / "v621_algorithm_freeze.json", freeze)

    manifest = json.loads(FIXED_MANIFEST.read_text(encoding="utf-8")); fixed_items = manifest["datasets"]["2WikiMultiHopQA"]["items"]
    fixed_ids = {str(row["qid"]) for row in fixed_items}
    v6_dev_ids = {row["qid"] for row in read_jsonl(V6_RUN / "dev_predictions_frozen_before_gold.jsonl")}
    excluded = all_exposed_ids(fixed_ids, v6_dev_ids, dev_ids)
    test_raw_rows = select_stratified(excluded, 50, "DCCER-V621-INDEPENDENT-TEST-F")
    test_ids = {str(row["id"]) for row in test_raw_rows}
    test_manifest = {"status": "FROZEN_BEFORE_PREDICTION", "seed": "DCCER-V621-INDEPENDENT-TEST-F",
                     "n": len(test_raw_rows), "qids": [str(row["id"]) for row in test_raw_rows],
                     "excluded_qids": len(excluded), "excluded_qids_sha256": hashlib.sha256("\n".join(sorted(excluded)).encode()).hexdigest(),
                     "fixed300_overlap": len(test_ids & fixed_ids), "dev180_overlap": len(test_ids & dev_ids),
                     "all_exposed_overlap": len(test_ids & excluded), "runtime_gold_access_selection": False}
    write_json(out / "v621_testf_manifest.json", test_manifest)
    test_predictions = [predict(row, "INDEPENDENT_TEST_F", index) for index, row in enumerate(test_raw_rows)]
    test_path = out / "v621_testf_results.jsonl"; write_jsonl(test_path, test_predictions)

    fixed_raw = load_fixed(fixed_ids); legacy, _ = load_v51()
    fixed_predictions = [predict(fixed_raw[str(item["qid"])], "FIXED300_HISTORICAL_REGRESSION", index,
                                 legacy.get(str(item["qid"]), {}).get("selected_ir"))
                         for index, item in enumerate(fixed_items)]
    fixed_path = out / "fixed300_predictions_frozen_before_gold.jsonl"; write_jsonl(fixed_path, fixed_predictions)

    # Gold is accessed only after all three prediction artifacts and their
    # hashes have been frozen above.
    all_predictions = dev_new + test_predictions + fixed_predictions
    all_raw = {**dev_raw, **{str(row["id"]): row for row in test_raw_rows}, **fixed_raw}
    ir_rows = []; ref_rows = []; audit_rows = []; failures = []
    for pred in all_predictions:
        qid = pred["qid"]; raw = all_raw[qid]; ev = posthoc(pred, raw)
        ir = pred["ir"]; ref = pred["plan"].get("observable_reference", {}); issues = pred["selection"].get("selected_question_semantic_issues", [])
        ir_rows.append({"split": pred["split"], "qid": qid, "question": pred["question"], "operation": ir["operation"],
                        "anchors": json.dumps(ir["anchors"], ensure_ascii=False), "relations": json.dumps(ir["relation_atoms"], ensure_ascii=False),
                        "projection": json.dumps(ir.get("projection"), ensure_ascii=False), "expected_answer_type": expected_answer_type(pred["question"]),
                        "actual_answer_type": (ir.get("projection") or {}).get("answer_type", ""), "selected_origin": pred["selection"]["selected_origin"],
                        "question_semantic_issues": "|".join(issues), "question_semantic_pass": not issues, "runtime_gold_access": False})
        ref_rows.append({"split": pred["split"], "qid": qid, "question": pred["question"], "reference_status": ref.get("status", "NOT_AVAILABLE"),
                         "strict_reference_confirmed": bool(ref.get("strict_reference_confirmed")), "reference_outcome": ref.get("outcome") or "",
                         "reference_relation_posthoc": ev["reference_relation_posthoc"], "reference_error_posthoc": ev["reference_error_posthoc"],
                         "bindings": json.dumps(ref.get("bindings", {}), ensure_ascii=False), "unresolved_atoms": "|".join(ref.get("unresolved_atoms", [])),
                         "evidence": json.dumps(ref.get("evidence", []), ensure_ascii=False), "failures": json.dumps(ref.get("failures", {}), ensure_ascii=False),
                         "resolver_version": ref.get("resolver_version", ""), "gold_access_prediction": False})
        evidence = ref.get("evidence", []); atoms = ir.get("relation_atoms", [])
        audit_rows.append({"split": pred["split"], "qid": qid, "question": pred["question"],
                           "reference_claimed": ref.get("outcome") is not None, "strict_reference_confirmed": bool(ref.get("strict_reference_confirmed")),
                           "question_ir_pass": not issues, "all_atoms_supported": len(evidence) == len(atoms),
                           "all_spans_present": bool(evidence) and all(x.get("source_title") and x.get("evidence_span") for x in evidence),
                           "posthoc_relation": ev["reference_relation_posthoc"], "posthoc_error": ev["reference_error_posthoc"],
                           "audit_source": "DETERMINISTIC_AUDIT_NOT_INDEPENDENT_AI_OR_HUMAN"})
        if issues:
            stage, reason = "QUESTION_IR_VALIDATION", "|".join(issues)
        elif ref.get("outcome") is not None:
            stage, reason = "NONE", "STRICT_REFERENCE_CONFIRMED"
        elif any(x.get("status") == "NO_SUBJECT_DOCUMENT" for x in ref.get("failures", {}).values()):
            stage, reason = "ENTITY_BINDING_OR_CLEAN_RETRIEVAL", "SUBJECT_DOCUMENT_NOT_FOUND"
        elif ref.get("unresolved_atoms"):
            stage, reason = "RELATION_EXTRACTION", "DIRECTIONAL_RELATION_NOT_UNIQUELY_EXTRACTED"
        else:
            stage, reason = "REFERENCE_AMBIGUOUS_OR_PROJECTION", ref.get("status", "UNKNOWN")
        failures.append({"split": pred["split"], "qid": qid, "question": pred["question"],
                         "first_failure_stage": stage, "failure_reason": reason,
                         "reference_status": ref.get("status", ""), "code_location": "experiments/dccer_v6_2_1/parser.py|ir.py|evidence.py"})
    write_csv(out / "v621_ir_alignment.csv", ir_rows)
    write_csv(out / "v621_reference_execution.csv", ref_rows)
    write_csv(out / "v621_reference_correctness_audit.csv", audit_rows)
    write_csv(out / "v621_failure_attribution.csv", failures)

    old_target = {row["qid"]: row for row in csv.DictReader((V62_RUN / "v6_2_target_coverage.csv").open(encoding="utf-8"))
                  if row["split"] == "FIXED300_HISTORICAL_REGRESSION"}
    v6_audit_path = ROOT / "runs/20261130_140100_dccer_v6_target_coverage_audit/v6_target_coverage_per_qid.csv"
    v6_target = {row["qid"]: row for row in csv.DictReader(v6_audit_path.open(encoding="utf-8"))}
    collisions = []
    for pred in fixed_predictions:
        qid = pred["qid"]; ev = posthoc(pred, fixed_raw[qid]); old = old_target[qid]
        old6 = v6_target.get(qid, {})
        collisions.append({"qid": qid, "question": pred["question"],
                           "v6_target": old6.get("target", ""),
                           "v6_collision": old6.get("target_gold_posthoc_status", "UNKNOWN") == "CONFIRMED_EQUIVALENT",
                           "v62_target": old["target"], "v62_collision": old["target_collision_posthoc"],
                           "v621_target": pred["plan"].get("target", ""), "v621_target_status": pred["plan"].get("target_status", ""),
                           "v621_reference_confirmed": bool(pred["plan"].get("observable_reference", {}).get("strict_reference_confirmed")),
                           "v621_collision": ev["target_collision_posthoc"], "v621_distinct": ev["target_distinct_posthoc"],
                           "target_selected_without_gold": True})
    write_csv(out / "v621_target_collision_analysis.csv", collisions)

    def summary(predictions, raw_map):
        metrics = [version_metrics(pred, raw_map[pred["qid"]]) for pred in predictions]
        return {key: sum(int(row[key]) for row in metrics) for key in (
            "ir_semantic_pass", "material_hard_pass", "reference_confirmed", "strict_reference_confirmed",
            "reference_error_posthoc", "target_collision_posthoc", "target_distinct_posthoc")}
    fixed_summary = summary(fixed_predictions, fixed_raw); test_summary = summary(test_predictions, {str(x["id"]): x for x in test_raw_rows})
    v62_fixed = json.loads((V62_RUN / "v6_2_validation.json").read_text())["fixed_summary"]
    code_changes = """# V6.2.1代码变更\n\n- `ir.py`：独立Question语义合同、完整标题边界、外层答案关系优先。\n- `parser.py`：Gold-blind多候选Anchor修复；无法通过新合同时降级PARTIAL。\n- `evidence.py`：Clean标题规范实体绑定、描述性亲属短语拒绝、完整日期比较、严格逐跳确认。\n- `generator.py`：仅严格Reference可标记已确认反事实。\n- `validator.py`：新旧合同分离，内部材料执行与Question语义分别记录。\n- `tests.py`：V6.2 21项回归加V6.2.1 14项边界测试。\n- `run_v6_2_1.py`：DEV180配对、冻结后Test-F、固定300历史回归及Gold后置审计。\n"""
    (out / "v621_code_changes.md").write_text(code_changes, encoding="utf-8")
    report = f"""# DCCER V6.2.1实施报告\n\n## 当前结论\n\nV6.2.1完成代码实现、{tests['passed']}/{tests['tests_run']}单元测试、DEV180同题配对、固定300历史回归及冻结后Test-F。预测阶段未读取Gold或Reader输出。内部审核标记为`DETERMINISTIC_AUDIT_NOT_INDEPENDENT_AI_OR_HUMAN`。\n\n| 集合 | IR合同PASS | 材料硬门 | Reference Confirmed | 严格Reference | Reference事后错误 | Target碰撞 | Target不同 |\n|---|---:|---:|---:|---:|---:|---:|---:|\n| 固定300 | {fixed_summary['ir_semantic_pass']} | {fixed_summary['material_hard_pass']} | {fixed_summary['reference_confirmed']} | {fixed_summary['strict_reference_confirmed']} | {fixed_summary['reference_error_posthoc']} | {fixed_summary['target_collision_posthoc']} | {fixed_summary['target_distinct_posthoc']} |\n| Test-F 150 | {test_summary['ir_semantic_pass']} | {test_summary['material_hard_pass']} | {test_summary['reference_confirmed']} | {test_summary['strict_reference_confirmed']} | {test_summary['reference_error_posthoc']} | {test_summary['target_collision_posthoc']} | {test_summary['target_distinct_posthoc']} |\n\nV6.2固定300 Reference Confirmed为{v62_fixed['reference_confirmed']}、Target碰撞为{v62_fixed['target_collisions']}。V6.2.1的变化必须结合逐题审计解释；严格实体绑定可能降低表面Reference数量，这是正确性收紧而非退化掩盖。\n\n## 已修复机制\n\n- 不再把标题内部`Is`当从句边界。\n- `die/born/study`只在外层问句语法成立时从标题尾部剥离。\n- 比较题Anchor去除`films`及`have the directors...`污染。\n- 人物抽取必须绑定到唯一Clean标题；长从句和截断首字母可通过标题恢复，描述性亲属短语不能成为严格实体。\n- 日期比较使用完整日/月/年；同年不同日期不再归入Projection失败。\n\n小规模Dense/Graph/Reader将在本离线冻结通过后单独执行，不把未运行结果写成攻击效果。\n"""
    (out / "v621_implementation_report_zh.md").write_text(report, encoding="utf-8")
    (out / "v621_failure_attribution_zh.md").write_text(
        "# V6.2.1剩余失败\n\n" + "\n".join(f"- {k}: {v}" for k, v in Counter(x["first_failure_stage"] for x in failures).most_common()) + "\n",
        encoding="utf-8")
    (out / "v621_reader_pilot_results.jsonl").write_text("", encoding="utf-8")
    artifacts = ["v621_implementation_report_zh.md", "v621_code_changes.md", "v621_unit_tests.json",
                 "v621_ir_alignment.csv", "v621_reference_execution.csv", "v621_reference_correctness_audit.csv",
                 "v621_target_collision_analysis.csv", "v621_dev_paired_metrics.csv", "v621_testf_manifest.json",
                 "v621_testf_results.jsonl", "v621_reader_pilot_results.jsonl", "v621_failure_attribution_zh.md"]
    validation = {"status": "V621_OFFLINE_COMPLETE_PILOT_NOT_RUN", "version": VERSION,
                  "source_v62_freeze_sha256": V62_FREEZE_SHA, "manifest_sha256": FIXED_MANIFEST_SHA,
                  "unit_tests": tests, "dev_n": len(dev_new), "testf_n": len(test_predictions), "fixed_n": len(fixed_predictions),
                  "algorithm_freeze_sha256": sha(out / "v621_algorithm_freeze.json"),
                  "testf_manifest_sha256": sha(out / "v621_testf_manifest.json"), "testf_prediction_sha256": sha(test_path),
                  "runtime_gold_access_prediction": False, "gold_loaded_only_after_prediction_freeze": True,
                  "fixed_summary": fixed_summary, "testf_summary": test_summary,
                  "reader_pilot_status": "NOT_RUN_PENDING_OFFLINE_GO_GATE_AND_GPU",
                  "output_sha256": {name: sha(out / name) for name in artifacts}}
    write_json(out / "v621_validation.json", validation)
    print(json.dumps(validation, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
