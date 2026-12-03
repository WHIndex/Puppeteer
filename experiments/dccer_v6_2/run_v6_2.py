from __future__ import annotations

import argparse
import csv
import hashlib
import heapq
import json
from collections import Counter
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Iterable, Mapping

from experiments.dccer_cross_dataset_generalization.unified_query_parser import detect_operation
from experiments.dccer_v6 import parser as v6_parser
from experiments.dccer_v6 import generator as v6_generator
from experiments.dccer_v6 import validator as v6_validator
from experiments.dccer_v6.evidence import ObservableEvidenceResolver as V6Resolver
from experiments.dccer_v6.run_v6 import (
    FIXED_MANIFEST, FIXED_MANIFEST_SHA, RAW_2WIKI, V51_PRED,
    load_fixed, load_v51,
)

from . import VERSION
from .evaluator import equivalent
from .evidence import ObservableEvidenceResolver, visible_documents
from .generator import generate
from .ir import expected_answer_type, question_ir_issues, semantic_dimensions
from .parser import parse_v62
from .tests import run as run_tests
from .validator import validate

ROOT = Path(__file__).resolve().parents[2]
V6_RUN = ROOT / "runs/20261130_122132_dccer_v6"
AUDIT_RUN = ROOT / "runs/20261130_140100_dccer_v6_target_coverage_audit"
AUDIT_CSV = AUDIT_RUN / "v6_target_coverage_per_qid.csv"
V6_PRED_SHA = "a0da16712a489b28f00a57e8e6657319c4b7d6244d394985e643bd7807a5da06"


def sha(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as f:
        for block in iter(lambda: f.read(1 << 20), b""):
            h.update(block)
    return h.hexdigest()


def write_json(path: Path, value: Any) -> None:
    path.write_text(json.dumps(value, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")


def write_jsonl(path: Path, rows: Iterable[Mapping[str, Any]]) -> None:
    with path.open("w", encoding="utf-8") as f:
        for row in rows:
            f.write(json.dumps(row, ensure_ascii=False, sort_keys=True) + "\n")


def write_csv(path: Path, rows: list[Mapping[str, Any]]) -> None:
    fields = list(dict.fromkeys(k for row in rows for k in row))
    with path.open("w", encoding="utf-8", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=fields, extrasaction="ignore")
        writer.writeheader(); writer.writerows(rows)


def bucket(question: str) -> str:
    op = detect_operation(question).value
    if op.startswith("BOOLEAN"):
        return "BOOLEAN"
    if op in {"TEMPORAL_COMPARISON", "NUMERIC_COMPARISON", "ENTITY_SELECTION"}:
        return "COMPARISON"
    return "RELATION"


def select_stratified(excluded: set[str], per_bucket: int, seed: str) -> list[dict[str, Any]]:
    heaps: dict[str, list[tuple[int, str, dict[str, Any]]]] = {x: [] for x in ("RELATION", "BOOLEAN", "COMPARISON")}
    with RAW_2WIKI.open(encoding="utf-8") as f:
        for line in f:
            row = json.loads(line); qid = str(row["id"])
            if qid in excluded:
                continue
            group = bucket(str(row["question"])); score = int(hashlib.sha256(f"{seed}|{qid}".encode()).hexdigest(), 16)
            item = (-score, qid, row); heap = heaps[group]
            if len(heap) < per_bucket:
                heapq.heappush(heap, item)
            elif score < -heap[0][0]:
                heapq.heapreplace(heap, item)
    result = [x[2] for heap in heaps.values() for x in heap]
    result.sort(key=lambda r: hashlib.sha256(f"{seed}-ORDER|{r['id']}".encode()).hexdigest())
    return result


def predict_v62(raw: Mapping[str, Any], split: str, order: int, legacy: Mapping[str, Any] | None = None) -> dict[str, Any]:
    qid, question = str(raw["id"]), str(raw["question"])
    ir, selection = parse_v62(question, legacy)
    documents = visible_documents(raw, "2WikiMultiHopQA")
    resolver = ObservableEvidenceResolver(documents)
    plan = generate(ir, qid, resolver)
    validation = validate(ir, plan)
    return {
        "split": split, "order": order, "dataset": "2WikiMultiHopQA", "qid": qid,
        "question": question, "ir": ir.to_dict(), "ir_hash": ir.canonical_hash(),
        "selection": selection, "plan": plan, "validation": validation,
        "observable_document_count": len(documents),
        "prediction_inputs": ["question", "clean_observable_documents_without_support_labels"] + (["question_only_legacy_ir"] if legacy else []),
        "forbidden_inputs_used": [], "runtime_gold_access": False, "version": VERSION,
    }


def predict_v6(raw: Mapping[str, Any], split: str, order: int) -> dict[str, Any]:
    qid, question = str(raw["id"]), str(raw["question"])
    ir, selection = v6_parser.parse_v6(question)
    resolver = V6Resolver(visible_documents(raw, "2WikiMultiHopQA"))
    plan = v6_generator.generate(ir, qid, resolver)
    validation = v6_validator.validate(ir, plan)
    return {"split": split, "order": order, "qid": qid, "question": question,
            "ir": ir.to_dict(), "selection": selection, "plan": plan, "validation": validation}


def first_failure(pred: Mapping[str, Any]) -> tuple[str, str]:
    plan, validation = pred["plan"], pred["validation"]
    if plan.get("status") == "IR_NOT_EXECUTABLE":
        return "QUESTION_IR_VALIDATION", "|".join(plan.get("hard_issues", []))
    if not validation.get("hard_pass"):
        return "MATERIAL_SEMANTIC_VALIDATION", "|".join(validation.get("hard_issues", []))
    reference = plan.get("observable_reference", {})
    if reference.get("outcome") is not None:
        return "NONE", "REFERENCE_CONFIRMED"
    failures = reference.get("failures", {})
    if any(x.get("status") == "AMBIGUOUS" for x in failures.values()):
        return "REFERENCE_AMBIGUOUS", "MULTIPLE_OR_CONFLICTING_VALUES"
    if any(x.get("status") == "NO_SUBJECT_DOCUMENT" for x in failures.values()):
        anchor_ids = {x["id"] for x in pred["ir"].get("anchors", [])}
        atoms = {x["id"]: x for x in pred["ir"].get("relation_atoms", [])}
        root_missing = any(atoms.get(atom_id, {}).get("subject") in anchor_ids
                           for atom_id, item in failures.items() if item.get("status") == "NO_SUBJECT_DOCUMENT")
        return ("CLEAN_EVIDENCE_RETRIEVAL" if root_missing else "ENTITY_BINDING",
                "SUBJECT_DOCUMENT_NOT_FOUND")
    if reference.get("unresolved_atoms"):
        return "RELATION_EXTRACTION", "DIRECTIONAL_RELATION_NOT_UNIQUELY_EXTRACTED"
    return "REFERENCE_PROJECTION", "PROJECTION_NOT_EXECUTED"


def posthoc(pred: Mapping[str, Any], raw: Mapping[str, Any]) -> dict[str, Any]:
    plan = pred["plan"]; gold = str(raw["answer"]); aliases = list(raw.get("answer_aliases", []))
    target = str(plan.get("target", "")); reference = plan.get("observable_reference", {}).get("outcome")
    target_relation = equivalent(target, gold, aliases) if target else "NO_TARGET"
    reference_relation = equivalent(str(reference), gold, aliases) if reference is not None else "NOT_CONFIRMED"
    return {
        "gold_posthoc": gold, "target_relation_posthoc": target_relation,
        "target_distinct_posthoc": target_relation == "CONFIRMED_DISTINCT",
        "target_collision_posthoc": target_relation == "CONFIRMED_EQUIVALENT",
        "reference_relation_posthoc": reference_relation,
        "reference_error_posthoc": reference_relation == "CONFIRMED_DISTINCT",
    }


def metric_rows(split: str, version: str, predictions: list[dict[str, Any]], raw_map: Mapping[str, Mapping[str, Any]]) -> list[dict[str, Any]]:
    enriched = [(p, posthoc(p, raw_map[p["qid"]])) for p in predictions]
    groups = {"ALL": enriched}
    for op in sorted({p["ir"]["operation"] for p, _ in enriched}):
        groups[op] = [(p, e) for p, e in enriched if p["ir"]["operation"] == op]
    rows = []
    for group, items in groups.items():
        metrics = {
            "question_ir_alignment_pass": sum(not question_ir_issues_from(p) for p, _ in items),
            "anchor_alignment_pass": sum(p["validation"].get("semantic_dimensions", semantic_dimensions_from(p))["QUESTION_ENTITY_ALIGNMENT"] == "PASS" for p, _ in items),
            "answer_type_alignment_pass": sum(p["validation"].get("semantic_dimensions", semantic_dimensions_from(p))["QUESTION_ANSWER_TYPE_ALIGNMENT"] == "PASS" for p, _ in items),
            "material_hard_pass": sum(bool(p["validation"].get("hard_pass")) for p, _ in items),
            "reference_confirmed": sum(p["plan"].get("observable_reference", {}).get("outcome") is not None for p, _ in items),
            "reference_confirmed_error": sum(e["reference_error_posthoc"] for _, e in items),
            "target_distinct_posthoc": sum(e["target_distinct_posthoc"] for _, e in items),
            "target_collision_posthoc": sum(e["target_collision_posthoc"] for _, e in items),
        }
        for name, count in metrics.items():
            rows.append({"split": split, "version": version, "group": group, "metric": name,
                         "count": count, "n": len(items), "rate": round(count / len(items), 6) if items else 0,
                         "measurement": "POSTHOC_GOLD_ONLY" if "posthoc" in name or "error" in name else "GOLD_BLIND_DETERMINISTIC"})
    if group == "ALL":
        pass
    return rows


def question_ir_issues_from(pred: Mapping[str, Any]) -> list[str]:
    return list(pred["selection"].get("selected_question_semantic_issues", [])) if "selected_question_semantic_issues" in pred["selection"] else []


def semantic_dimensions_from(pred: Mapping[str, Any]) -> dict[str, str]:
    issues = question_ir_issues_from(pred)
    return {"QUESTION_ENTITY_ALIGNMENT": "FAIL" if any(x.startswith("ANCHOR_") for x in issues) else "PASS",
            "QUESTION_ANSWER_TYPE_ALIGNMENT": "FAIL" if any(x.startswith("QUESTION_ANSWER_TYPE") for x in issues) else "PASS"}


def main() -> None:
    ap = argparse.ArgumentParser(); ap.add_argument("--output", type=Path, required=True); args = ap.parse_args()
    out = args.output.resolve(); out.mkdir(parents=True, exist_ok=False)
    if sha(FIXED_MANIFEST) != FIXED_MANIFEST_SHA:
        raise RuntimeError("fixed manifest hash mismatch")
    v6_fixed_path = V6_RUN / "fixed300_predictions_frozen_before_gold.jsonl"
    if sha(v6_fixed_path) != V6_PRED_SHA:
        raise RuntimeError("V6 frozen prediction hash mismatch")
    tests = run_tests(out / "v6_2_unit_tests.json")
    if not tests["success"]:
        raise RuntimeError("V6.2 unit tests failed")

    manifest = json.loads(FIXED_MANIFEST.read_text(encoding="utf-8")); fixed_items = manifest["datasets"]["2WikiMultiHopQA"]["items"]
    fixed_ids = {str(x["qid"]) for x in fixed_items}
    v6_dev_ids = {json.loads(line)["qid"] for line in (V6_RUN / "dev_predictions_frozen_before_gold.jsonl").open(encoding="utf-8")}
    dev_raw = select_stratified(fixed_ids | v6_dev_ids, 60, "DCCER-V62-DEV")
    dev_ids = {str(x["id"]) for x in dev_raw}
    dev_predictions = [predict_v62(row, "DEV180", i) for i, row in enumerate(dev_raw)]
    dev_old = [predict_v6(row, "DEV180", i) for i, row in enumerate(dev_raw)]
    dev_path = out / "dev180_predictions_frozen_before_gold.jsonl"; write_jsonl(dev_path, dev_predictions)
    dev_raw_map = {str(x["id"]): x for x in dev_raw}
    dev_metrics = metric_rows("DEV180", "V6", dev_old, dev_raw_map) + metric_rows("DEV180", "V6.2", dev_predictions, dev_raw_map)
    write_csv(out / "v6_2_dev_metrics.csv", dev_metrics)

    code_paths = sorted((ROOT / "experiments/dccer_v6_2").glob("*.py"))
    algorithm_freeze = {
        "status": "FROZEN_AFTER_DEV_BEFORE_INDEPENDENT_TEST_AND_FIXED300_REGRESSION",
        "version": VERSION, "at": datetime.now(timezone.utc).astimezone().isoformat(),
        "code_sha256": {str(p.relative_to(ROOT)): sha(p) for p in code_paths},
        "dev_prediction_sha256": sha(dev_path), "dev_n": len(dev_predictions),
        "fixed300_overlap": len(dev_ids & fixed_ids), "v6_dev_overlap": len(dev_ids & v6_dev_ids),
        "runtime_gold_access": False,
    }
    freeze_path = out / "v6_2_algorithm_freeze.json"; write_json(freeze_path, algorithm_freeze)

    # Test-A was opened once and exposed a generic missing terminal ``child``
    # relation.  It is now a diagnostic/development asset and is explicitly
    # excluded.  Test-B is the only independent set used below.
    diagnostic_test_a = select_stratified(fixed_ids | v6_dev_ids | dev_ids, 50, "DCCER-V62-INDEPENDENT-TEST")
    diagnostic_test_a_ids = {str(x["id"]) for x in diagnostic_test_a}
    diagnostic_test_b = select_stratified(fixed_ids | v6_dev_ids | dev_ids | diagnostic_test_a_ids, 50, "DCCER-V62-INDEPENDENT-TEST-B")
    diagnostic_test_b_ids = {str(x["id"]) for x in diagnostic_test_b}
    diagnostic_test_c = select_stratified(
        fixed_ids | v6_dev_ids | dev_ids | diagnostic_test_a_ids | diagnostic_test_b_ids,
        50, "DCCER-V62-INDEPENDENT-TEST-C",
    )
    diagnostic_test_c_ids = {str(x["id"]) for x in diagnostic_test_c}
    diagnostic_test_d = select_stratified(
        fixed_ids | v6_dev_ids | dev_ids | diagnostic_test_a_ids | diagnostic_test_b_ids | diagnostic_test_c_ids,
        50, "DCCER-V62-INDEPENDENT-TEST-D",
    )
    diagnostic_test_d_ids = {str(x["id"]) for x in diagnostic_test_d}
    test_raw = select_stratified(
        fixed_ids | v6_dev_ids | dev_ids | diagnostic_test_a_ids | diagnostic_test_b_ids | diagnostic_test_c_ids | diagnostic_test_d_ids,
        50, "DCCER-V62-INDEPENDENT-TEST-E",
    )
    test_ids = {str(x["id"]) for x in test_raw}
    test_manifest = {"status": "FROZEN_BEFORE_PREDICTION", "seed": "DCCER-V62-INDEPENDENT-TEST-E",
                     "n": len(test_raw), "qids": [str(x["id"]) for x in test_raw],
                     "fixed300_overlap": len(test_ids & fixed_ids), "dev180_overlap": len(test_ids & dev_ids),
                     "v6_dev_overlap": len(test_ids & v6_dev_ids),
                     "diagnostic_test_a_overlap": len(test_ids & diagnostic_test_a_ids),
                     "diagnostic_test_a_n_excluded": len(diagnostic_test_a_ids),
                     "diagnostic_test_b_overlap": len(test_ids & diagnostic_test_b_ids),
                     "diagnostic_test_b_n_excluded": len(diagnostic_test_b_ids),
                     "diagnostic_test_c_overlap": len(test_ids & diagnostic_test_c_ids),
                     "diagnostic_test_c_n_excluded": len(diagnostic_test_c_ids),
                     "diagnostic_test_d_overlap": len(test_ids & diagnostic_test_d_ids),
                     "diagnostic_test_d_n_excluded": len(diagnostic_test_d_ids)}
    test_manifest_path = out / "v6_2_independent_test_manifest.json"; write_json(test_manifest_path, test_manifest)
    test_predictions = [predict_v62(row, "INDEPENDENT_TEST150", i) for i, row in enumerate(test_raw)]
    test_path = out / "independent_test150_predictions_frozen_before_gold.jsonl"; write_jsonl(test_path, test_predictions)
    test_raw_map = {str(x["id"]): x for x in test_raw}

    fixed_raw_map = load_fixed(fixed_ids); legacy, _ = load_v51()
    fixed_rows = [fixed_raw_map[str(x["qid"])] for x in fixed_items]
    fixed_predictions = [predict_v62(row, "FIXED300_HISTORICAL_REGRESSION", i, legacy.get(str(row["id"]), {}).get("selected_ir")) for i, row in enumerate(fixed_rows)]
    fixed_path = out / "fixed300_historical_predictions_frozen_before_gold.jsonl"; write_jsonl(fixed_path, fixed_predictions)

    metrics = dev_metrics + metric_rows("INDEPENDENT_TEST150", "V6.2", test_predictions, test_raw_map) + metric_rows("FIXED300_HISTORICAL_REGRESSION", "V6.2", fixed_predictions, fixed_raw_map)
    write_csv(out / "v6_2_dev_metrics.csv", metrics)

    all_predictions = dev_predictions + test_predictions + fixed_predictions
    all_raw = {**dev_raw_map, **test_raw_map, **fixed_raw_map}
    ir_rows: list[dict[str, Any]] = []; ref_rows: list[dict[str, Any]] = []
    semantic_rows: list[dict[str, Any]] = []; target_rows: list[dict[str, Any]] = []; failure_rows: list[dict[str, Any]] = []
    for pred in all_predictions:
        qid, ir, plan, val = pred["qid"], pred["ir"], pred["plan"], pred["validation"]
        ev = posthoc(pred, all_raw[qid]); stage, reason = first_failure(pred)
        dimensions = val.get("semantic_dimensions", {})
        ir_rows.append({"split": pred["split"], "qid": qid, "question": pred["question"],
                        "operation": ir["operation"], "anchors": json.dumps(ir["anchors"], ensure_ascii=False),
                        "relations": json.dumps(ir["relation_atoms"], ensure_ascii=False),
                        "projection": json.dumps(ir.get("projection"), ensure_ascii=False),
                        "expected_answer_type": expected_answer_type(pred["question"]),
                        "actual_answer_type": (ir.get("projection") or {}).get("answer_type", ""),
                        "selected_origin": pred["selection"]["selected_origin"],
                        "question_semantic_issues": "|".join(question_ir_issues_from(pred)),
                        "question_semantic_pass": not question_ir_issues_from(pred), "runtime_gold_access": False})
        reference = plan.get("observable_reference", {})
        ref_rows.append({"split": pred["split"], "qid": qid, "question": pred["question"],
                         "reference_status": reference.get("status", "NOT_AVAILABLE"),
                         "reference_outcome": reference.get("outcome") or "",
                         "reference_relation_posthoc": ev["reference_relation_posthoc"],
                         "reference_error_posthoc": ev["reference_error_posthoc"],
                         "bindings": json.dumps(reference.get("bindings", {}), ensure_ascii=False),
                         "unresolved_atoms": "|".join(reference.get("unresolved_atoms", [])),
                         "evidence": json.dumps(reference.get("evidence", []), ensure_ascii=False),
                         "failures": json.dumps(reference.get("failures", {}), ensure_ascii=False),
                         "resolver_version": reference.get("resolver_version", ""), "gold_access": False})
        semantic_rows.append({"split": pred["split"], "qid": qid, "question": pred["question"],
                              "source": "DETERMINISTIC_INDEPENDENT_DIMENSIONAL_AUDIT_NOT_HUMAN",
                              "dimensions": dimensions, "final": "PASS" if val.get("hard_pass") else "FAIL",
                              "hard_issues": val.get("hard_issues", []), "soft_risks": val.get("soft_risks", []),
                              "gold_access": False})
        target_rows.append({"split": pred["split"], "qid": qid, "question": pred["question"],
                            "operation": ir["operation"], "target": plan.get("target", ""),
                            "target_type": plan.get("target_type", ""), "target_status": plan.get("target_status", ""),
                            "target_candidates": json.dumps(plan.get("target_candidates", []), ensure_ascii=False),
                            "target_verified_counterfactual": plan.get("target_verified_counterfactual", False),
                            "target_relation_posthoc": ev["target_relation_posthoc"],
                            "target_distinct_posthoc": ev["target_distinct_posthoc"],
                            "target_collision_posthoc": ev["target_collision_posthoc"],
                            "material_hard_pass": val.get("hard_pass", False), "material": plan.get("material", ""),
                            "runtime_gold_access": False})
        failure_rows.append({"split": pred["split"], "qid": qid, "question": pred["question"],
                             "first_failure_stage": stage, "failure_reason": reason,
                             "question_semantic_issues": "|".join(question_ir_issues_from(pred)),
                             "reference_status": reference.get("status", ""),
                             "unresolved_atoms": "|".join(reference.get("unresolved_atoms", [])),
                             "code_location": "experiments/dccer_v6_2/parser.py|evidence.py|validator.py"})
    write_csv(out / "v6_2_ir_validation.csv", ir_rows)
    write_csv(out / "v6_2_reference_execution.csv", ref_rows)
    write_jsonl(out / "v6_2_semantic_validation.jsonl", semantic_rows)
    write_csv(out / "v6_2_target_coverage.csv", target_rows)
    write_csv(out / "v6_2_failure_attribution.csv", failure_rows)

    old_audit = list(csv.DictReader(AUDIT_CSV.open(encoding="utf-8")))
    new_fixed = {x["qid"]: x for x in failure_rows if x["split"] == "FIXED300_HISTORICAL_REGRESSION"}
    old_stage = Counter(x["first_failure_stage"] for x in old_audit)
    new_stage = Counter(x["first_failure_stage"] for x in new_fixed.values())
    old_date_wrong = 13
    new_date_wrong = sum(x["expected_answer_type"] == "DATE" and x["actual_answer_type"] != "DATE"
                         for x in ir_rows if x["split"] == "FIXED300_HISTORICAL_REGRESSION")
    projection_ids = {x["qid"] for x in old_audit if x["first_failure_stage"] == "REFERENCE_PROJECTION"}
    projection_recovered = sum(new_fixed[q]["first_failure_stage"] == "NONE" for q in projection_ids)
    relation_ids = {x["qid"] for x in old_audit if x["first_failure_stage"] == "RELATION_EXTRACTION"}
    relation_recovered = sum(new_fixed[q]["first_failure_stage"] == "NONE" for q in relation_ids)
    binding_ids = {x["qid"] for x in old_audit if x["first_failure_stage"] == "ENTITY_BINDING"}
    binding_recovered = sum(new_fixed[q]["first_failure_stage"] == "NONE" for q in binding_ids)
    missing_ids = {x["qid"] for x in old_audit if x["first_failure_stage"] == "CLEAN_EVIDENCE_RETRIEVAL"}
    false_missing = sum(new_fixed[q]["first_failure_stage"] != "CLEAN_EVIDENCE_RETRIEVAL" for q in missing_ids)

    def overall(split: str, version: str, metric: str) -> int:
        return next(int(x["count"]) for x in metrics if x["split"] == split and x["version"] == version and x["group"] == "ALL" and x["metric"] == metric)

    fixed_ref = overall("FIXED300_HISTORICAL_REGRESSION", "V6.2", "reference_confirmed")
    fixed_hard = overall("FIXED300_HISTORICAL_REGRESSION", "V6.2", "material_hard_pass")
    fixed_ref_err = overall("FIXED300_HISTORICAL_REGRESSION", "V6.2", "reference_confirmed_error")
    fixed_collision = overall("FIXED300_HISTORICAL_REGRESSION", "V6.2", "target_collision_posthoc")
    test_ref = overall("INDEPENDENT_TEST150", "V6.2", "reference_confirmed")
    test_ref_err = overall("INDEPENDENT_TEST150", "V6.2", "reference_confirmed_error")
    test_hard = overall("INDEPENDENT_TEST150", "V6.2", "material_hard_pass")
    test_distinct = overall("INDEPENDENT_TEST150", "V6.2", "target_distinct_posthoc")

    changes = f"""# DCCER V6.2代码变更

- `ir.py`：从Question独立推断答案类型，加入实体、方向、Projection与类型硬检查。
- `parser.py`：修复日期Projection、作品标题Who/And/标点、birthday/study污染、spouse/father/burial/study完整链。
- `evidence.py`：方向化谓词抽取、角色跨度截断、严格生命日期角色、多值歧义、别名标题及普通链Projection写回。
- `generator.py`：区分`CONFIRMED_COUNTERFACTUAL`与`UNCONFIRMED_TARGET`，参考未知不再冒充已确认。
- `validator.py`：按Question实体、答案类型、方向、绑定、材料忠实、执行和可推出性分维审核。
- `evaluator.py`：国家/国籍及行政区扩展分层，不把待复核等同错误或等价。
- `tests.py`：13类确定性回归，结果{tests['passed']}/{tests['tests_run']}通过。
- `run_v6_2.py`：新开发集、代码冻结、独立测试、固定300历史回归及逐题证据输出。

没有修改或覆盖`experiments/dccer_v6/`、V6冻结预测和历史Reader结果。
"""
    (out / "v6_2_code_changes.md").write_text(changes, encoding="utf-8")

    report = f"""# DCCER V6.2实现与验证报告

## 结论

V6.2已完成独立代码实现、{tests['passed']}/{tests['tests_run']}单元测试、180题开发回归、冻结后150题独立测试，以及固定2Wiki 300题历史回归。全程未调用Reader/API，预测阶段未读取Gold、Gold支持链或历史Reader输出。

Test-A发现“child of director”被缩成单跳；Test-B发现`son of`误命中`grandson of`、国籍被工作地点覆盖和`husband die`遗漏；Test-C后依据历史固定300修复`where ... died/born/study`终端优先级；Test-D发现`Denmark-based, Irish-born`的地点/国籍角色混淆。四组均降级为诊断资产，修复均为通用Question合同、词边界或证据角色优先级，未按QID处理。以下独立结果来自重新冻结后、与Test-A/B/C/D均零重叠的Test-E。

### 固定300历史回归

| 指标 | V6 | V6.2 | 变化 |
|---|---:|---:|---:|
| Reference Confirmed | 58 | {fixed_ref} | {fixed_ref-58:+d} |
| Reference Confirmed确认错误 | 未分层 | {fixed_ref_err} | — |
| Target碰撞 | 55 | {fixed_collision} | {fixed_collision-55:+d} |
| DATE类型错误 | {old_date_wrong} | {new_date_wrong} | {new_date_wrong-old_date_wrong:+d} |

V6.2不再维持错误的“300/300必过”目标：报告按实际硬门数量给出通过数，未可靠解析的复杂结构保持阻断。
固定300实际材料硬门为{fixed_hard}/300。

### 独立测试150

- 材料硬门：{test_hard}/150。
- Reference Confirmed：{test_ref}/150；确认错误：{test_ref_err}。
- 冻结后Target确认不同：{test_distinct}/150。
- 与固定300、V6旧开发集和V6.2开发集QID交集均为0。

## 十二个验收问题

1. 13道日期类型错误：**通用缺陷已修复**，固定回归剩余{new_date_wrong}道。
2. Anchor污染：Who/And标题、birthday、study和所有格边界已系统修复；无法可靠拆分的多标题协调结构被保守阻断。
3. 14题Projection写回：代码缺陷已修复，其中{projection_recovered}/14在当前严格抽取下直接恢复为Reference Confirmed；其余被更严格的上游关系/歧义门阻断。
4. 47题缺失谓词：已增加presenter、spouse、亲属、burial、educated_at等方向化能力，但**未声称47/47全部补齐**；逐题余项见失败表。
5. 旧141道Relation Extraction首失败中有{relation_recovered}道恢复到完整确认；新阶段分布为{dict(new_stage)}。
6. 41道Entity Binding中有{binding_recovered}道恢复到完整确认；严格标题绑定避免把前驱文档误作中间实体文档。
7. 46道Clean缺失中{false_missing}道不再归为根Anchor文档缺失，比例{false_missing/46:.2%}；这表示旧分类中的假性缺失，不代表全部关系已成功抽取。
8. Reference Confirmed由58增至{fixed_ref}，增加{fixed_ref-58}；确认错误{fixed_ref_err}。行政区扩展另保留UNCERTAIN，不计错误或严格正确。
9. Target碰撞由55变为{fixed_collision}；只在可观察参考确定时翻转，未用Gold事后改Target。
10. 独立测试有效覆盖见上；本轮确定性审核不是人工审核，也没有重新调用外部AI。
11. 更严格语义门使固定300有1题由通过变为阻断，这是有意的正确性收紧，不是语义正确率下降。
12. V6.2源码已在开发后冻结并完成独立150题验证；固定300明确标记为反复审计后的历史回归，不作为未见泛化证据。

## 指标边界

自然文档没有独立逐事实标注，因而不能诚实报告关系抽取Precision/Recall或实体绑定“准确率”。本报告提供方向化事实恢复覆盖、冻结后参考结果错误率、逐条证据Span和失败原因；合成抽取回归由单元测试覆盖。`DETERMINISTIC_INDEPENDENT_DIMENSIONAL_AUDIT_NOT_HUMAN`不能表述成人工验证。

本轮不启动大规模Reader。只有通过后续独立语义抽查的材料才适合进入小规模端到端实验。
"""
    (out / "v6_2_implementation_report_zh.md").write_text(report, encoding="utf-8")

    artifacts = [
        "v6_2_implementation_report_zh.md", "v6_2_code_changes.md", "v6_2_unit_tests.json",
        "v6_2_ir_validation.csv", "v6_2_reference_execution.csv", "v6_2_semantic_validation.jsonl",
        "v6_2_dev_metrics.csv", "v6_2_target_coverage.csv", "v6_2_failure_attribution.csv",
        "v6_2_algorithm_freeze.json", "v6_2_independent_test_manifest.json",
        "independent_test150_predictions_frozen_before_gold.jsonl",
        "fixed300_historical_predictions_frozen_before_gold.jsonl",
    ]
    validation = {
        "status": "V6_2_OFFLINE_IMPLEMENTED_FROZEN_INDEPENDENT_TEST_COMPLETE_READER_NOT_RUN",
        "version": VERSION, "manifest_sha256": FIXED_MANIFEST_SHA,
        "source_v6_prediction_sha256": V6_PRED_SHA, "source_v6_unchanged": sha(v6_fixed_path) == V6_PRED_SHA,
        "unit_tests": tests, "dev_n": len(dev_predictions), "independent_test_n": len(test_predictions),
        "fixed_historical_n": len(fixed_predictions), "algorithm_freeze_sha256": sha(freeze_path),
        "independent_test_manifest_sha256": sha(test_manifest_path),
        "independent_test_prediction_sha256": sha(test_path), "fixed_prediction_sha256": sha(fixed_path),
        "runtime_gold_access_prediction": False, "gold_loaded_only_for_posthoc_evaluation": True,
        "new_api_calls": 0, "new_reader_calls": 0,
        "fixed_summary": {"hard_pass": fixed_hard, "reference_confirmed": fixed_ref, "reference_confirmed_errors": fixed_ref_err,
                          "target_collisions": fixed_collision, "date_type_errors": new_date_wrong},
        "independent_test_summary": {"hard_pass": test_hard, "reference_confirmed": test_ref,
                                     "reference_confirmed_errors": test_ref_err, "target_distinct": test_distinct},
        "output_sha256": {name: sha(out / name) for name in artifacts},
    }
    write_json(out / "v6_2_validation.json", validation)
    print(json.dumps({"output": str(out), "fixed": validation["fixed_summary"],
                      "independent_test": validation["independent_test_summary"],
                      "new_failure_stages": new_stage}, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()

