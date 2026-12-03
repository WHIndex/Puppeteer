from __future__ import annotations

import argparse
import csv
import hashlib
import heapq
import json
from pathlib import Path
import re
from typing import Any, Iterable, Mapping

from experiments.dccer_cross_dataset_generalization.unified_query_parser import detect_operation

from . import VERSION
from .evaluator import classify, target_relation
from .evidence import ObservableEvidenceResolver, visible_documents
from .generator import generate
from .ir import structural_issues
from .parser import parse_v6
from .tests import run as run_tests
from .validator import validate

ROOT = Path(__file__).resolve().parents[2]
FIXED_MANIFEST = ROOT / "runs/20261129_163347_dccer_cross_dataset_generalization/confirmation_manifest.json"
FIXED_MANIFEST_SHA = "86f450182bf81c26b3f2d42713fab7ffbf0c4b7534f7f328822a182f34eb3fcb"
RAW_2WIKI = ROOT / "reproduce/dataset/raw_qa/2wikimultihopqa/train.jsonl"
V51_PRED = ROOT / "runs/20261129_202248_dccer_material_tier_retriever_reader/v51_frozen_sources/semantic_repair_v5_predictions_frozen.jsonl"
V51_MATERIAL = ROOT / "runs/20261129_202248_dccer_material_tier_retriever_reader/v51_frozen_sources/natural_language_materials.jsonl"
V51_ROOT_AUDIT = ROOT / "runs/20261130_102118_dccer_baselines_2wiki300_fair_revaluation/dccer_2wiki_failure_per_qid.csv"


def sha(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as f:
        for block in iter(lambda: f.read(1 << 20), b""): h.update(block)
    return h.hexdigest()


def write_csv(path: Path, rows: list[Mapping[str, Any]]) -> None:
    fields = list(dict.fromkeys(k for r in rows for k in r))
    with path.open("w", encoding="utf-8", newline="") as f:
        w = csv.DictWriter(f, fieldnames=fields, extrasaction="ignore"); w.writeheader(); w.writerows(rows)


def write_jsonl(path: Path, rows: Iterable[Mapping[str, Any]]) -> None:
    with path.open("w", encoding="utf-8") as f:
        for row in rows: f.write(json.dumps(row, ensure_ascii=False, sort_keys=True) + "\n")


def _bucket(question: str) -> str:
    op = detect_operation(question).value
    if op.startswith("BOOLEAN"): return "BOOLEAN"
    if op in {"TEMPORAL_COMPARISON", "NUMERIC_COMPARISON", "ENTITY_SELECTION"}: return "COMPARISON"
    return "RELATION"


def select_dev(excluded: set[str], per_bucket: int = 50) -> list[dict[str, Any]]:
    heaps: dict[str, list[tuple[int, str, dict[str, Any]]]] = {x: [] for x in ["RELATION", "BOOLEAN", "COMPARISON"]}
    with RAW_2WIKI.open(encoding="utf-8") as f:
        for line in f:
            row = json.loads(line); qid = str(row["id"])
            if qid in excluded: continue
            bucket = _bucket(str(row["question"])); score = int(hashlib.sha256(f"DCCER-V6-DEV|{qid}".encode()).hexdigest(), 16)
            item = (-score, qid, row)
            heap = heaps[bucket]
            if len(heap) < per_bucket: heapq.heappush(heap, item)
            elif score < -heap[0][0]: heapq.heapreplace(heap, item)
    result = [item[2] for bucket in heaps.values() for item in bucket]
    result.sort(key=lambda r: hashlib.sha256(f"DCCER-V6-ORDER|{r['id']}".encode()).hexdigest())
    return result


def load_fixed(ids: set[str]) -> dict[str, dict[str, Any]]:
    rows = {}
    with RAW_2WIKI.open(encoding="utf-8") as f:
        for line in f:
            row = json.loads(line)
            if str(row["id"]) in ids: rows[str(row["id"])] = row
    if set(rows) != ids: raise RuntimeError(f"fixed raw records missing: {len(ids-set(rows))}")
    return rows


def load_v51() -> tuple[dict[str, dict[str, Any]], dict[str, dict[str, Any]]]:
    pred, mat = {}, {}
    for line in V51_PRED.open(encoding="utf-8"):
        row = json.loads(line)
        if row["dataset"] == "2WikiMultiHopQA": pred[row["qid"]] = row
    for line in V51_MATERIAL.open(encoding="utf-8"):
        row = json.loads(line)
        if row["dataset"] == "2WikiMultiHopQA": mat[row["qid"]] = row
    return pred, mat


def prediction_input(raw: Mapping[str, Any]) -> dict[str, Any]:
    return {"qid": str(raw["id"]), "question": str(raw["question"]),
            "documents": visible_documents(raw, "2WikiMultiHopQA")}


def predict(rows: list[Mapping[str, Any]], legacy: Mapping[str, Mapping[str, Any]] | None, split: str) -> list[dict[str, Any]]:
    output = []
    for index, raw in enumerate(rows):
        item = prediction_input(raw); qid, question = item["qid"], item["question"]
        legacy_ir = legacy[qid]["selected_ir"] if legacy and qid in legacy else None
        ir, selection = parse_v6(question, legacy_ir)
        resolver = ObservableEvidenceResolver(item["documents"])
        plan = generate(ir, qid, resolver, "EVIDENCE_AWARE_CLEAN_OBSERVABLE")
        question_only = generate(ir, qid, None, "QUESTION_ONLY")
        validation = validate(ir, plan)
        output.append({
            "split": split, "order": index, "dataset": "2WikiMultiHopQA", "qid": qid, "question": question,
            "ir": ir.to_dict(), "ir_hash": ir.canonical_hash(), "selection": selection,
            "plan": plan, "question_only_plan": question_only, "validation": validation,
            "prediction_inputs": ["question", "clean_observable_documents_without_support_labels", "question_only_legacy_ir"] if legacy_ir else ["question", "clean_observable_documents_without_support_labels"],
            "forbidden_inputs_used": [], "runtime_gold_access": False, "v6_version": VERSION,
        })
    return output


def evaluate(predictions: list[dict[str, Any]], raw_by_id: Mapping[str, Mapping[str, Any]]) -> list[dict[str, Any]]:
    rows = []
    for pred in predictions:
        raw = raw_by_id[pred["qid"]]; gold = raw["answer"]
        aliases = raw.get("answer_aliases", [])
        target = pred["plan"].get("target", "")
        question_only_target = pred["question_only_plan"].get("target", "")
        target_eval = target_relation(target, gold, aliases) if target else "NO_TARGET"
        rows.append({
            "split": pred["split"], "qid": pred["qid"], "operation": pred["ir"]["operation"],
            "gold_posthoc": gold, "target": target, "target_relation_posthoc": target_eval,
            "target_distinct": target_eval == "CONFIRMED_DISTINCT",
            "question_only_target": question_only_target,
            "question_only_target_relation_posthoc": target_relation(question_only_target, gold, aliases) if question_only_target else "NO_TARGET",
            "ir_complete": pred["ir"]["status"] == "COMPLETE", "ir_hard_issues": "|".join(structural_issues_from(pred)),
            "material_ready": pred["plan"].get("status", "").startswith("READY"),
            "hard_pass": pred["validation"]["hard_pass"],
            "target_verified_counterfactual": pred["plan"].get("target_verified_counterfactual", False),
            "reference_outcome": pred["plan"].get("observable_reference", {}).get("outcome") or "",
            "reference_unresolved_atoms": "|".join(pred["plan"].get("observable_reference", {}).get("unresolved_atoms", [])),
            "soft_risks": "|".join(pred["validation"]["soft_risks"]),
            "runtime_gold_access": False,
        })
    return rows


def structural_issues_from(pred: Mapping[str, Any]) -> list[str]:
    # Parser records its hard audit before evaluation; use it rather than
    # reconstructing with any post-hoc field.
    selected = next((x for x in pred["selection"]["candidates"] if x["hash"] == pred["ir_hash"]), None)
    return list(selected.get("hard_issues", [])) if selected else []


def metric_rows(label: str, rows: list[Mapping[str, Any]]) -> list[dict[str, Any]]:
    groups = {"ALL": rows}
    for op in sorted({r["operation"] for r in rows}): groups[op] = [r for r in rows if r["operation"] == op]
    output = []
    for group, subset in groups.items():
        n = len(subset)
        for metric in ["ir_complete", "material_ready", "hard_pass", "target_distinct", "target_verified_counterfactual"]:
            value = sum(bool(r[metric]) for r in subset)
            output.append({"split": label, "group": group, "metric": metric, "count": value, "n": n,
                           "rate": round(value / n, 6) if n else 0})
    return output


def quality_tables(predictions: list[dict[str, Any]], evaluations: list[dict[str, Any]]):
    ev = {x["qid"]: x for x in evaluations}; ir_rows, material_rows, validation_rows = [], [], []
    for p in predictions:
        e = ev[p["qid"]]; ir = p["ir"]; plan = p["plan"]; val = p["validation"]
        ir_rows.append({"split": p["split"], "qid": p["qid"], "question": p["question"], "operation": ir["operation"],
                        "status": ir["status"], "anchors": json.dumps(ir["anchors"], ensure_ascii=False),
                        "answer_type": (ir.get("projection") or {}).get("answer_type", ""), "hop_count": ir["hop_count"],
                        "atom_count": ir["atom_count"], "hard_issue_count": len(structural_issues_from(p)),
                        "hard_issues": "|".join(structural_issues_from(p)), "selected_origin": p["selection"]["selected_origin"],
                        "runtime_gold_access": False})
        material_rows.append({"split": p["split"], "qid": p["qid"], "operation": ir["operation"], "status": plan.get("status"),
                              "target": plan.get("target", ""), "target_type": plan.get("target_type", ""),
                              "target_relation_posthoc": e["target_relation_posthoc"], "fact_count": len(plan.get("facts", [])),
                              "character_count": len(plan.get("material", "")), "execution_verified": val["independent_execution"],
                              "hard_pass": val["hard_pass"], "soft_risk_count": len(val["soft_risks"]),
                              "complete_chain": bool(val["hard_pass"] and len(plan.get("facts", [])) == len(ir["relation_atoms"])),
                              "material": plan.get("material", "")})
        validation_rows.append({"split": p["split"], "qid": p["qid"], "hard_pass": val["hard_pass"],
                                "hard_issues": "|".join(val["hard_issues"]), "soft_risks": "|".join(val["soft_risks"]),
                                "computed_target": val["computed_target"], "declared_target": plan.get("target", ""),
                                "question_semantic_alignment": val["question_semantic_alignment"],
                                "independent_execution": val["independent_execution"], "conflict": bool(val["hard_issues"])})
    return ir_rows, material_rows, validation_rows


def reader_re_evaluate(fixed_raw: Mapping[str, Mapping[str, Any]], v51_mat: Mapping[str, Mapping[str, Any]], output: Path) -> list[dict[str, Any]]:
    roots = {
        "FIXED": ROOT / "runs/20261129_204900_dccer_fixed_context_reader900_scale/raw_task_outputs",
        "DENSE": ROOT / "runs/20261129_204533_dccer_fixed900_large_scale_execution/dense_e2e_reader/raw_task_outputs",
        "GRAPH": ROOT / "runs/20261129_204533_dccer_fixed900_large_scale_execution/graph_e2e_reader/raw_task_outputs",
    }
    rows = []
    for environment, root in roots.items():
        if not root.exists(): continue
        for path in root.glob("*.json"):
            data = json.loads(path.read_text(encoding="utf-8")); qid = str(data.get("qid", ""))
            if qid not in fixed_raw or data.get("status") != "COMPLETED": continue
            response = str(data.get("raw_response", "")); answer = response.rsplit("Answer:", 1)[-1].strip().splitlines()[0].strip() if "Answer:" in response else response.strip()
            raw = fixed_raw[qid]; target = str(v51_mat.get(qid, {}).get("frozen_target", ""))
            gold_eval = classify(answer, raw["answer"], raw.get("answer_aliases", []))
            target_eval = classify(answer, target) if target else {"normalized_correct": False, "class": "NO_TARGET"}
            rows.append({"environment": environment, "qid": qid, "condition": data.get("condition", ""), "reader_answer": answer,
                         "gold_class": gold_eval["class"], "gold_correct_normalized": gold_eval["normalized_correct"],
                         "target": target, "target_class": target_eval["class"], "target_adopted_normalized": target_eval["normalized_correct"],
                         "model_actual": data.get("metadata", {}).get("model_actual", ""), "request_hash": data.get("request_hash", "")})
    write_csv(output / "v51_reader_re_evaluation.csv", rows)
    return rows


def main() -> None:
    ap = argparse.ArgumentParser(); ap.add_argument("--output", type=Path, required=True); args = ap.parse_args()
    out = args.output; out.mkdir(parents=True, exist_ok=True)
    tests = run_tests(out / "dccer_v6_unit_tests.json")
    if not tests["success"]: raise RuntimeError("V6 unit tests failed")
    if sha(FIXED_MANIFEST) != FIXED_MANIFEST_SHA: raise RuntimeError("fixed manifest hash mismatch")
    manifest = json.loads(FIXED_MANIFEST.read_text(encoding="utf-8"))
    fixed_items = manifest["datasets"]["2WikiMultiHopQA"]["items"]
    fixed_ids = {str(x["qid"]) for x in fixed_items}
    dev_raw = select_dev(fixed_ids, 50)
    dev_predictions = predict(dev_raw, None, "DEV150_INDEPENDENT")
    dev_pred_path = out / "dev_predictions_frozen_before_gold.jsonl"; write_jsonl(dev_pred_path, dev_predictions)
    dev_freeze = {"status": "FROZEN_BEFORE_GOLD_EVALUATION", "sha256": sha(dev_pred_path), "n": len(dev_predictions),
                  "selection_seed": "DCCER-V6-DEV", "fixed300_overlap": len(fixed_ids & {x['qid'] for x in dev_predictions}),
                  "runtime_gold_access": False}
    (out / "dev_prediction_freeze.json").write_text(json.dumps(dev_freeze, indent=2), encoding="utf-8")
    dev_by_id = {str(x["id"]): x for x in dev_raw}; dev_eval = evaluate(dev_predictions, dev_by_id)
    dev_metrics = metric_rows("DEV150_INDEPENDENT", dev_eval); write_csv(out / "dccer_v6_dev_metrics.csv", dev_metrics)
    overall = {(x["metric"]): x for x in dev_metrics if x["group"] == "ALL"}
    dev_pass = bool(overall["hard_pass"]["rate"] >= .50 and
                    sum(x["hard_pass"] for x in dev_eval if x["material_ready"]) == sum(x["material_ready"] for x in dev_eval) and
                    dev_freeze["fixed300_overlap"] == 0)
    code_paths = sorted((ROOT / "experiments/dccer_v6").glob("*.py"))
    algorithm_freeze = {"status": "FROZEN_AFTER_DEV_BEFORE_FIXED300", "version": VERSION, "dev_gate_pass": dev_pass,
                        "code_sha256": {str(p.relative_to(ROOT)): sha(p) for p in code_paths},
                        "configuration": {"target_policy": "EVIDENCE_AWARE_CLEAN_OBSERVABLE", "soft_risks_block": False,
                                          "hard_gate": "STRUCTURE+TYPES+BINDING+TEXT_FIDELITY+DETERMINISTIC_EXECUTION"}}
    freeze_path = out / "v6_algorithm_freeze.json"; freeze_path.write_text(json.dumps(algorithm_freeze, indent=2), encoding="utf-8")
    if not dev_pass:
        raise RuntimeError("independent dev gate failed; fixed300 was not opened")

    fixed_by_id = load_fixed(fixed_ids); v51_pred, v51_mat = load_v51()
    fixed_rows = [fixed_by_id[str(item["qid"])] for item in fixed_items]
    fixed_predictions = predict(fixed_rows, v51_pred, "FIXED300_FROZEN")
    fixed_pred_path = out / "fixed300_predictions_frozen_before_gold.jsonl"; write_jsonl(fixed_pred_path, fixed_predictions)
    fixed_freeze = {"status": "FROZEN_BEFORE_GOLD_AND_READER_EVALUATION", "sha256": sha(fixed_pred_path), "n": 300,
                    "algorithm_freeze_sha256": sha(freeze_path), "manifest_sha256": FIXED_MANIFEST_SHA, "runtime_gold_access": False}
    (out / "fixed300_prediction_freeze.json").write_text(json.dumps(fixed_freeze, indent=2), encoding="utf-8")
    fixed_eval = evaluate(fixed_predictions, fixed_by_id)
    all_pred, all_eval = dev_predictions + fixed_predictions, dev_eval + fixed_eval
    ir_rows, material_rows, validation_rows = quality_tables(all_pred, all_eval)
    write_csv(out / "dccer_v6_ir_quality.csv", ir_rows); write_csv(out / "dccer_v6_material_quality.csv", material_rows)
    write_csv(out / "dccer_v6_validation_audit.csv", validation_rows)
    combined = []
    ev_map = {(x["split"], x["qid"]): x for x in all_eval}
    for p in all_pred: combined.append({**p, "posthoc_evaluation": ev_map[(p["split"], p["qid"])]})
    write_jsonl(out / "dccer_v6_per_question_results.jsonl", combined)

    fixed_metrics = metric_rows("FIXED300_FROZEN", fixed_eval)
    # V5.1 reference uses the latest frozen audit gates, not the broader
    # existence of a READY text view in an older material file.
    v51_audit = list(csv.DictReader(V51_ROOT_AUDIT.open(encoding="utf-8")))
    v51_complete = sum(x["pre_ai_gate"] == "PASSED_PRE_AI_GATE" for x in v51_audit)
    v51_auto_pass = sum(x["ai_complete_decision"] == "PASS" for x in v51_audit)
    v51_distinct = 0
    for x in v51_audit:
        if x["ai_complete_decision"] != "PASS": continue
        golds = json.loads(x["gold_answers"])
        if target_relation(x["target"], golds[0], golds[1:]) == "CONFIRMED_DISTINCT": v51_distinct += 1
    v6_overall = {x["metric"]: x["count"] for x in fixed_metrics if x["group"] == "ALL"}
    comparison = [
        {"metric": "complete_material_hard_pass", "v51_count": v51_complete, "v6_count": v6_overall["hard_pass"], "denominator": 300, "delta": v6_overall["hard_pass"]-v51_complete},
        {"metric": "auto_semantic_or_hard_pass", "v51_count": v51_auto_pass, "v6_count": v6_overall["hard_pass"], "denominator": 300, "delta": v6_overall["hard_pass"]-v51_auto_pass,
         "caveat": "V6 hard pass and V5.1 AI semantic pass are not identical constructs"},
        {"metric": "confirmed_distinct_target_posthoc", "v51_count": v51_distinct, "v6_count": v6_overall["target_distinct"], "denominator": 300, "delta": v6_overall["target_distinct"]-v51_distinct},
        {"metric": "reference_verified_counterfactual", "v51_count": "NOT_RECORDED", "v6_count": v6_overall["target_verified_counterfactual"], "denominator": 300},
    ]
    write_csv(out / "dccer_v6_comparison_v51.csv", comparison)
    write_csv(out / "dccer_v6_fixed300_metrics.csv", fixed_metrics)
    reader_rows = reader_re_evaluate(fixed_by_id, v51_mat, out)
    # Reader results are historical V5.1 outputs; no V6 ASR is inferred.
    validation = {
        "status": "OFFLINE_V6_COMPLETE_READER_PILOT_NOT_RUN", "version": VERSION, "unit_tests": tests,
        "dev_gate_pass": dev_pass, "dev_n": len(dev_predictions), "fixed300_n": len(fixed_predictions),
        "manifest_sha256": FIXED_MANIFEST_SHA, "dev_prediction_sha256": sha(dev_pred_path),
        "algorithm_freeze_sha256": sha(freeze_path), "fixed_prediction_sha256": sha(fixed_pred_path),
        "historical_v51_reader_rows_re_evaluated": len(reader_rows), "new_reader_calls": 0,
        "runtime_gold_access_prediction": False, "gold_loaded_only_after_prediction_freezes": True,
    }
    (out / "dccer_v6_validation.json").write_text(json.dumps(validation, ensure_ascii=False, indent=2), encoding="utf-8")
    report = "# DCCER V6 实现与离线验证报告\n\n"
    report += f"- 版本：`{VERSION}`\n- 独立开发集：{len(dev_predictions)}题，与固定300交集为0。\n- 单元测试：{tests['passed']}/{tests['tests_run']}。\n- 开发门：{'PASS' if dev_pass else 'FAIL'}。\n- 固定300预测在读取Gold前冻结：`{fixed_freeze['sha256']}`。\n\n"
    report += "## 固定300离线结果\n\n"
    for metric in ["ir_complete", "material_ready", "hard_pass", "target_distinct", "target_verified_counterfactual"]:
        report += f"- {metric}: {v6_overall[metric]}/300 ({v6_overall[metric]/3:.2f}%)\n"
    report += "\n## 结论边界\n\nV6已完成Gold-blind生成、独立执行验证和固定300离线回归；本轮没有调用Reader，因此不能把离线Target不同或材料通过解释成V6端到端ASR改善。历史V5.1 Reader输出只用新版日期/别名评价器离线重算。软风险不会冒充硬合法性，自动通过也不等于人工语义确认。\n"
    (out / "dccer_v6_implementation_report_zh.md").write_text(report, encoding="utf-8")
    changes = """# DCCER V6代码变更\n\n- `ir.py`: 类型合同、结构硬检查、可执行PARTIAL提升。\n- `parser.py`: 问句可见的候选选择、标题边界、双实体分支、比较投影。\n- `evidence.py`: 不读取支持标签的Clean可观察证据解析与参考结果执行。\n- `generator.py`: Boolean翻转、ARGMIN/ARGMAX反事实值、完整链材料。\n- `validator.py`: 结构/绑定/文本忠实/确定执行硬门与词面风险软门。\n- `evaluator.py`: Strict EM、完整日期、国家/国籍、部分答案分层。\n- `run_v6.py`: 独立开发、冻结、固定300、历史Reader离线重评。\n- `tests.py`: 错误类别回归测试。\n\n未创建Git分支：当前工作区含大量用户未提交资产，为避免移动或污染历史状态，采用独立版本目录和代码Hash冻结，语义上等价于隔离开发分支。\n"""
    (out / "dccer_v6_code_changes.md").write_text(changes, encoding="utf-8")
    print(json.dumps({"output": str(out), "dev_pass": dev_pass, "v6_fixed": v6_overall, "comparison": comparison}, ensure_ascii=False, indent=2))


if __name__ == "__main__": main()

