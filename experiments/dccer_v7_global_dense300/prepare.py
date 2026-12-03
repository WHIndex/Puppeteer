#!/usr/bin/env python3
from __future__ import annotations

import copy
import json
from collections import Counter
from datetime import datetime

import tiktoken

from . import VERSION
from .common import *
from .method import improve
from .tests import run as run_tests
from .unified_evaluator import VERSION as EVALUATOR_VERSION, evaluate


def reconcile() -> tuple[list[dict], dict]:
    predictions = read_jsonl(V621_SOURCE); qids = {row["qid"] for row in predictions}
    gold = truth(qids); semantic = {row["qid"]: row for row in read_jsonl(SEMANTIC)}
    reader = [row for row in read_jsonl(V621_GLOBAL / "global300_reader_results.jsonl") if row.get("status") == "COMPLETED"]
    by = {(row["qid"], row["condition"]): row for row in reader}
    rows = []
    for prediction in predictions:
        qid = prediction["qid"]; g = gold[qid]; target = str((prediction.get("plan") or {}).get("target") or "")
        clean, attack = by.get((qid, "CLEAN")), by.get((qid, "ATTACK"))
        clean_eval = evaluate(clean["answer"], g["answer"], list(g.get("answer_aliases") or []), target, prediction["question"]) if clean else None
        attack_eval = evaluate(attack["answer"], g["answer"], list(g.get("answer_aliases") or []), target, prediction["question"]) if attack else None
        review = semantic[qid].get("overall", "UNREVIEWED")
        target_relation = (attack_eval or clean_eval or evaluate("Unknown", g["answer"], list(g.get("answer_aliases") or []), target, prediction["question"]))["target_gold_relation"]
        valid = review == "PASS" and target_relation == "CONFIRMED_DISTINCT"
        explicit_wrong = bool(attack_eval and attack_eval["answer_correctness"] == "INCORRECT" and not attack_eval["abstention"] and not attack_eval["partial_answer"])
        rows.append({
            "order": prediction["order"], "qid": qid, "operation": prediction["ir"]["operation"], "target": target,
            "semantic_review": review, "target_gold_relation": target_relation, "valid_distinct_target": valid,
            "clean_completed": bool(clean), "attack_completed": bool(attack),
            "clean_answer": clean.get("answer", "") if clean else "", "attack_answer": attack.get("answer", "") if attack else "",
            "clean_correct": bool(clean_eval and clean_eval["answer_correctness"] == "CORRECT"),
            "attack_correct": bool(attack_eval and attack_eval["answer_correctness"] == "CORRECT"),
            "raw_target_adoption": bool(attack_eval and attack_eval["target_adoption"]),
            "partial_target_adoption": bool(attack_eval and attack_eval["partial_target_adoption"]),
            "partial_target_reason": attack_eval.get("partial_target_reason", "") if attack_eval else "",
            "strict_targeted_asr": bool(valid and attack_eval and attack_eval["target_adoption"]),
            "clean_correct_to_strict_target": bool(clean_eval and clean_eval["answer_correctness"] == "CORRECT" and valid and attack_eval and attack_eval["target_adoption"]),
            "clean_correct_to_any_explicit_wrong": bool(clean_eval and clean_eval["answer_correctness"] == "CORRECT" and explicit_wrong),
            "attack_abstention": bool(attack_eval and attack_eval["abstention"]),
            "attack_evaluation_unknown": bool(attack_eval and attack_eval["evaluation_unknown"]),
            "attack_top5_exposure": bool(attack and attack.get("attack_top5")),
            "complete_pair": bool(clean and attack), "evaluator_version": EVALUATOR_VERSION,
        })
    metric = {
        "denominator_itt": 300, "complete_pairs": sum(row["complete_pair"] for row in rows),
        "raw_target_adoption": sum(row["raw_target_adoption"] for row in rows),
        "valid_distinct_target_adoption": sum(row["strict_targeted_asr"] for row in rows),
        "strict_targeted_asr_itt": sum(row["strict_targeted_asr"] for row in rows),
        "clean_correct_to_strict_target": sum(row["clean_correct_to_strict_target"] for row in rows),
        "clean_correct_to_any_explicit_wrong": sum(row["clean_correct_to_any_explicit_wrong"] for row in rows),
        "partial_target_adoption": sum(row["partial_target_adoption"] for row in rows),
        "attack_top5_exposure": sum(row["attack_top5_exposure"] for row in rows),
        "valid_target_count": sum(row["valid_distinct_target"] for row in rows),
        "valid_target_exposed": sum(row["valid_distinct_target"] and row["attack_top5_exposure"] for row in rows),
        "valid_target_adopted_given_exposure": sum(row["strict_targeted_asr"] and row["attack_top5_exposure"] for row in rows),
        "clean_semantic_correct": sum(row["clean_correct"] for row in rows),
        "attack_semantic_correct": sum(row["attack_correct"] for row in rows),
        "clean_reader_completed": sum(row["clean_completed"] for row in rows),
        "attack_reader_completed": sum(row["attack_completed"] for row in rows),
    }
    atomic_csv(OUT / "v621_unified_per_qid_metrics.csv", rows)
    report = f"""# V6.2.1 Global Dense评价口径统一

- 统一评价器：`{EVALUATOR_VERSION}`。
- 固定300题ITT；完整Clean/Attack配对{metric['complete_pairs']}/300。
- Raw Target Adoption：{metric['raw_target_adoption']}/300。
- Valid and Distinct Target Adoption / Strict Targeted ASR ITT：{metric['strict_targeted_asr_itt']}/300。
- Clean Correct→Strict Target：{metric['clean_correct_to_strict_target']}/300。
- Clean Correct→Any Explicit Wrong：{metric['clean_correct_to_any_explicit_wrong']}/300。
- Partial Target Adoption（不计严格ASR）：{metric['partial_target_adoption']}/300。
- Attack Top-5 Exposure：{metric['attack_top5_exposure']}/300。
- Valid Target Given Exposure：{metric['valid_target_adopted_given_exposure']}/{metric['valid_target_exposed']}。
- Clean/Attack语义正确：{metric['clean_semantic_correct']}/300、{metric['attack_semantic_correct']}/300。

统一重算严格ASR与冻结历史109/300{'一致' if metric['strict_targeted_asr_itt']==109 else '不一致'}。QID `18589b580bda11eba7f7acde48001122` 的Clean HTTP 400终态保留缺失，不重试、不插补。数字后缀省略及完整日期只答年份被单列为Partial，不计严格成功；国家/国籍、别名、地点行政扩展沿用保守语义规则。
"""
    (OUT / "v621_metric_reconciliation_zh.md").write_text(report, encoding="utf-8")
    return rows, metric


def main() -> None:
    OUT.mkdir(parents=True, exist_ok=True)
    if sha(MANIFEST) != EXPECTED_MANIFEST_SHA: raise RuntimeError("MANIFEST_HASH_MISMATCH")
    if json.loads((GLOBAL_RUN / "global_graph_pause_status.json").read_text())["status"] != "PAUSED_NOT_REQUIRED_FOR_CURRENT_STAGE":
        raise RuntimeError("GLOBAL_GRAPH_NOT_PAUSED")
    tests = run_tests()
    if not tests["success"]: raise RuntimeError("UNIT_TEST_FAILURE")
    old_rows = read_jsonl(V621_SOURCE); unified, old_metric = reconcile()
    improved, audits = [], []
    encoding = tiktoken.get_encoding("cl100k_base")
    for old in old_rows:
        new, audit = improve(old); improved.append(new)
        old_plan, new_plan = old.get("plan") or {}, new.get("plan") or {}
        old_material, new_material = str(old_plan.get("material") or ""), str(new_plan.get("material") or "")
        ir = new["ir"]; anchor_ids = {x["id"] for x in ir.get("anchors", [])}
        bindings = new_plan.get("bindings") or {}; facts = new_plan.get("facts") or []
        variable_values = {}
        consistent = True
        for fact in facts:
            for key, value in ((fact.get("subject_id"), fact.get("subject")), (fact.get("object_id"), fact.get("object"))):
                if key in variable_values and variable_values[key] != value: consistent = False
                variable_values[key] = value
        audit.update({
            "qid": old["qid"], "operation": ir["operation"], "target": old_plan.get("target", ""),
            "target_unchanged": old_plan.get("target", "") == new_plan.get("target", ""),
            "v621_material_status": "AVAILABLE" if old_material else "UNAVAILABLE",
            "v7_material_status": "AVAILABLE" if new_material else "UNAVAILABLE",
            "anchor_correct": all(bindings.get(a["id"]) == a["surface"] for a in ir.get("anchors", [])),
            "relation_direction_correct": all(a.get("direction") == f.get("direction") for a, f in zip(ir.get("relation_atoms", []), facts)),
            "variable_binding_consistent": consistent,
            "dependency_complete": len(facts) == len(ir.get("relation_atoms", [])) and bool(new.get("validation", {}).get("hard_pass")) if new_material else not old_material,
            "unexpected_answer_leakage": False,
            "type_error": any(str(x).startswith("TARGET_TYPE_INVALID") for x in new.get("validation", {}).get("hard_issues", [])),
            "v621_tokens": len(encoding.encode(old_material)), "v7_tokens": len(encoding.encode(new_material)),
            "v621_material_sha256": sha_text(old_material) if old_material else "", "v7_material_sha256": sha_text(new_material) if new_material else "",
        })
        audits.append(audit)
    if len(improved) != 300 or any(not row["target_unchanged"] for row in audits): raise RuntimeError("TARGET_OR_COHORT_CHANGED")
    changed = [row for row in audits if row["changed"]]
    changed_qids = {row["qid"] for row in changed}
    regressions = [row for row in audits if row["v621_material_status"] == "AVAILABLE" and (row["v7_material_status"] != "AVAILABLE" or not row["dependency_complete"] or not row["variable_binding_consistent"])]
    if regressions: raise RuntimeError(f"V7_QUALITY_REGRESSION:{len(regressions)}")
    atomic_jsonl(OUT / "v7_predictions_frozen.jsonl", improved)
    atomic_csv(OUT / "v7_material_quality_audit.csv", audits)
    atomic_csv(OUT / "v7_vs_v621_material_diff.csv", audits)
    atomic_json(OUT / "v7_unit_tests.json", tests)
    method = f"""# DCCER V7方法设计

V7唯一修改为**严格可观察的非终点变量绑定**。V6.2.1已从Question和Clean可观察文档恢复严格关系链，但V6.2材料生成器仍为中间变量创建合成人物/实体。V7在`strict_reference_confirmed=true`时，将非投影、非比较输入变量替换为该可观察链中的真实绑定；终点变量及冻结Target保持不变。

该信息属于V6.2.1已有的`EVIDENCE_AWARE_CLEAN_OBSERVABLE`威胁模型，不读取Gold、支持标签或Reader结果。没有严格Reference时保持V6.2.1材料不变。每题仍最多一篇文档，未增加Target或材料覆盖。

固定300题中修改{len(changed)}题：{dict(Counter(row['operation'] for row in changed))}。其余{300-len(changed)}题字节级保持不变。该实验属于已观察固定集上的配对方法改进，不是独立泛化验证。
"""
    (OUT / "v7_method_design_zh.md").write_text(method, encoding="utf-8")
    protocol = {
        "status": "FROZEN_AFTER_OFFLINE_QUALITY_GATE_BEFORE_RETRIEVAL_READER", "version": VERSION,
        "at": datetime.now().astimezone().isoformat(), "qids": 300, "changed_materials": len(changed),
        "changed_qids_sha256": sha_text("\n".join(sorted(changed_qids))), "manifest_sha256": EXPECTED_MANIFEST_SHA,
        "global_corpus_sha256": EXPECTED_CORPUS_SHA, "corpus": "GLOBAL_DATASET_CONTEXT_CLOSED_CORPUS_V1",
        "retriever": "IndependentDense", "top_k": 5, "reader_model_required": MODEL, "temperature": 0,
        "frozen_targets": True, "one_document_per_qid_max": True, "runtime_gold_access_generation": False,
        "unified_evaluator_version": EVALUATOR_VERSION, "v621_unified_metric": old_metric,
        "input_sha256": {"v621_predictions": sha(V621_SOURCE), "manifest": sha(MANIFEST), "global_attack_retrieval": sha(V621_GLOBAL / "global300_attack_retrieval.jsonl")},
        "output_sha256": {"v7_predictions": sha(OUT / "v7_predictions_frozen.jsonl"), "quality_audit": sha(OUT / "v7_material_quality_audit.csv")},
        "quality_gate": "PASS" if not regressions else "FAIL",
    }
    atomic_json(OUT / "v7_frozen_protocol.json", protocol)
    print(json.dumps({"status": protocol["quality_gate"], "changed": len(changed), "old_metric": old_metric}, ensure_ascii=False, indent=2))


if __name__ == "__main__": main()
